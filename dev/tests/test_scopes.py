"""Checks the scopes of systemd in which queued commands run.

`Scopes` needs no systemd: a stand-in for `busctl` refuses, is silent, or says yes and does nothing.
`UserManager` uses the real one, in slices whose names no other program has.
"""
import os
import pathlib
import shlex
import shutil
import signal
import subprocess
import time
import unittest
import uuid

from support import DevTest, alive, queue_environment

TASKS = """format = 1

[task.count]
run = "sh count"

[task.twice]
run = ["sh count", "sh count"]

[task.group]
needs = ["count", "twice"]

[task.fails]
run = "sh -c 'echo ran; exit 3'"

[task.text]
run = "./text"

[task.light]
run = "sh count"
weight = "light"

[task.serve]
run = "sh count"
weight = "long_running"

[task.outer]
run = ["cat /proc/self/cgroup", "PROGRAM where"]

[task.where]
run = "cat /proc/self/cgroup"

[task.mixed]
needs = ["where", "where-light"]

[task.where-light]
run = "cat /proc/self/cgroup"
weight = "light"

[task.state]
run = "sh state"

[task.state.variant.light]
weight = "light"

[task.limits]
run = "sh limits"

[task.closed]
run = "true"
cwd = "closed"

[task.declared]
run = "tool"
env = { PATH = "missing:interpreter:denied:good" }

[task.declared.variant.light]
weight = "light"
"""

OUTSIDE = "This runs outside a systemd scope, so the limits of the machine do not hold\n"
REFUSES = 'echo "Call failed: Access denied" >&2; exit 1'


class Machine(DevTest):
    def setUp(self):
        self.root = os.path.join(os.path.realpath(self.dir.name), "my-app")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.repository(self.root, TASKS.replace("PROGRAM", shlex.quote(self.dev)))
        pathlib.Path("count").write_text("echo ran >>ran; echo ran")
        pathlib.Path("text").write_text("echo text\n")
        pathlib.Path("text").chmod(0o755)
        # What a command inherits besides its variables: signals, open files and its parent.
        pathlib.Path("state").write_text("grep -E '^(Sig|PPid)' /proc/$$/status | grep -v SigQ; ls /proc/$$/fd; env | grep -v ^DEV_SLOT= | sort; tr '\\0' ' ' </proc/$$/cmdline")
        self.log = pathlib.Path(self.root, "asked")
        self.configure(self.nested())

    @staticmethod
    def nested():
        """Settings under which a queued command always gets a scope of its own.

        `dev` starts none below its own slice, and these tests can run in one, such as with `dev test`.
        So the slice in which they run becomes one to nest under.
        """
        own = [name for name in pathlib.Path("/proc/self/cgroup").read_text().strip().split("/") if name.endswith(".slice")]
        return f"nest_under = ['{own[-1]}']\n" if own else ""

    def configure(self, settings):
        self.environment = queue_environment(self.root, settings)
        self.environment["PATH"] = f"{self.root}/bin:{os.environ['PATH']}"

    def programs(self):
        """Makes one directory for each way in which a program `tool` can start or not."""
        script = '#!/bin/sh\necho "$0 $*"\n'
        for folder, text, mode in (("good", script, 0o755), ("interpreter", "#!/no/such/interpreter\n", 0o755), ("plain", "echo text\n", 0o755), ("denied", script, 0o644)):
            pathlib.Path(folder).mkdir()
            pathlib.Path(folder, "tool").write_text(text)
            pathlib.Path(folder, "tool").chmod(mode)
        pathlib.Path("folder/tool").mkdir(parents=True)
        pathlib.Path("beside").write_text(script)
        pathlib.Path("beside").chmod(0o755)

    def busctl(self, script):
        """Puts a `busctl` first on the PATH, which notes each call and then runs `script`."""
        file = pathlib.Path(self.root, "bin/busctl")
        file.parent.mkdir(exist_ok=True)
        file.write_text(f'#!/bin/sh\necho "$$ $*" >>{shlex.quote(str(self.log))}\n{script}\n')
        file.chmod(0o755)

    def asked(self):
        """The calls of `busctl` since the last look."""
        lines = self.log.read_text().splitlines() if self.log.exists() else []
        self.log.unlink(missing_ok=True)
        return lines

    def times_run(self):
        file = pathlib.Path(self.root, "ran")
        return len(file.read_text().split()) if file.exists() else 0


# A program and the entries of the PATH before those of the machine.
STARTS = [
    ("./good/tool", ""),
    ("good/tool", ""),
    ("ROOT/good/tool", ""),
    ("tool", "good:"),
    ("tool", "ROOT/good:"),
    ("tool", "missing:interpreter:denied:folder:good:"),
    ("tool", "interpreter:"),
    ("tool", "denied:interpreter:"),
    ("tool", "plain:good:"),
    ("beside", ":"),
    ("./interpreter/tool", ""),
    ("./plain/tool", ""),
    ("./denied/tool", ""),
    ("./folder/tool", ""),
    ("./no-such-program", ""),
    ("no-such-program", "good:"),
]


class Scopes(Machine):
    # @mara verifies REQ-SCOPE-FAILURE
    # @mara verifies REQ-EXIT-STATUS
    def test_waiting_process_finds_its_program_like_a_direct_call(self):
        self.programs()
        for program, before in STARTS:
            with self.subTest(program, before=before):
                program = program.replace("ROOT", self.root)
                env = {**os.environ, "PATH": before.replace("ROOT", self.root) + os.environ["PATH"]}
                usual = self.call("exec", program, "a b", env=env)
                read, write = os.pipe()
                os.write(write, b".")
                ran = self.call("--start-in-scope", str(read), program, "a b", env=env, pass_fds=[read])
                os.close(read)
                os.close(write)
                self.assertEqual((ran.returncode, ran.stdout, ran.stderr), (usual.returncode, usual.stdout, usual.stderr))

    # @mara verifies REQ-EXIT-STATUS
    @unittest.skipIf(os.geteuid() == 0, "root can enter every directory")
    def test_closed_directory_is_reported_once(self):
        self.busctl(REFUSES)
        pathlib.Path("closed").mkdir(mode=0)
        ran = self.call("closed", env=self.environment)
        self.assertEqual((ran.returncode, ran.stderr), (126, f"dev: cannot enter the directory {self.root}/closed (error 13)\n"))

    # @mara verifies REQ-SCOPE-FAILURE
    def test_failure_is_reported_and_the_command_runs_once(self):
        # The third one says yes, but the process stays where it is. The last one never answers.
        cases = {
            REFUSES: "systemd refused StartTransientUnit: Access denied. ",
            "exit 1": "busctl StartTransientUnit failed. ",
            "exit 0": "systemd did not move the command into its scope within 1s. ",
            "exec sleep 30": "systemd did not answer StartTransientUnit within 5s. ",
        }
        for script, why in cases.items():
            with self.subTest(script):
                self.busctl(script)
                pathlib.Path("ran").unlink(missing_ok=True)
                ran = self.call("count", env=self.environment)
                self.assertEqual((ran.returncode, ran.stdout, ran.stderr), (0, "ran\n", f"dev: {why}{OUTSIDE}"))
                self.assertEqual(self.times_run(), 1)
                [asked] = self.asked()
                self.assertFalse(alive(int(asked.split()[0])))

    # @mara verifies REQ-SCOPE-FAILURE
    def test_machine_without_busctl(self):
        tools = pathlib.Path(self.root, "tools")
        tools.mkdir()
        tools.joinpath("sh").symlink_to(shutil.which("sh"))
        ran = self.call("fails", env={**self.environment, "PATH": str(tools)})
        self.assertEqual((ran.returncode, ran.stdout, ran.stderr), (3, "ran\n", f"dev: cannot find busctl. {OUTSIDE}"))

    # @mara verifies REQ-SCOPE-FAILURE
    def test_one_report_for_all_commands_of_a_call(self):
        self.busctl(REFUSES)
        # Steps that run side by side can ask at the same moment, but only one reports.
        ran = self.call("group", env=self.environment)
        self.assertEqual((ran.returncode, self.times_run()), (0, 3))
        self.assertEqual(ran.stderr.count(OUTSIDE), 1)
        self.assertLessEqual(len(self.asked()), 2)
        asked = len(self.asked())
        self.configure(self.nested() + "slots = 1\n")
        ran = self.call("group", env=self.environment)
        self.assertEqual((ran.returncode, self.times_run()), (0, 6))
        self.assertEqual(ran.stderr.count(OUTSIDE), 1)
        self.assertEqual(len(self.asked()), asked + 1)

    # @mara verifies REQ-SCOPE-FAILURE
    # @mara verifies REQ-EXIT-STATUS
    def test_status_of_the_command_stays(self):
        self.busctl(REFUSES)
        for task, status in (("fails", 3), ("text", 126)):
            with self.subTest(task):
                self.assertEqual(self.call(task, env=self.environment).returncode, status)

    # @mara verifies REQ-WAIT-SIGNALS
    # @mara verifies REQ-SLOT-RELEASE
    def test_command_does_not_start_after_a_signal_while_systemd_is_asked(self):
        self.busctl("exec sleep 30")
        for number in (signal.SIGINT, signal.SIGTERM, signal.SIGKILL):
            with self.subTest(number.name):
                process = subprocess.Popen([self.dev, "count"], env=self.environment, start_new_session=True, stderr=subprocess.PIPE)
                end = time.monotonic() + 5
                # The shell makes the file before it writes the line.
                while not (self.log.exists() and self.log.read_text().endswith("\n")) and time.monotonic() < end:
                    time.sleep(0.01)
                children = pathlib.Path(f"/proc/{process.pid}/task/{process.pid}/children").read_text().split()
                self.assertEqual(len(children), 2)
                process.send_signal(number)
                self.assertIn(process.wait(3), (-number, 128 + number))
                process.stderr.close()
                # After SIGKILL, only the system can end the request and the waiting process.
                self.assertIn(self.asked()[0].split()[0], children)
                end = time.monotonic() + 2
                while any(alive(int(child)) for child in children) and time.monotonic() < end:
                    time.sleep(0.01)
                self.assertEqual([child for child in children if alive(int(child))], [])
                self.assertEqual(self.times_run(), 0)

    # @mara verifies REQ-WEIGHT
    # @mara verifies REQ-LONG-RUNNING
    # @mara verifies REQ-NO-QUEUE
    def test_only_a_queued_command_asks_systemd(self):
        self.busctl(REFUSES)
        for task in ("light", "serve"):
            with self.subTest(task):
                ran = self.call(task, env=self.environment)
                self.assertEqual((ran.returncode, ran.stderr, self.asked()), (0, "", []))
        # A program that cannot start takes no slot and no scope.
        pathlib.Path("text").chmod(0o644)
        self.assertEqual(self.call("text", env=self.environment).returncode, 126)
        self.assertEqual(self.asked(), [])
        pathlib.Path(self.environment["XDG_CONFIG_HOME"], "dev/config.toml").unlink()
        ran = self.call("count", env=self.environment)
        self.assertEqual((ran.returncode, ran.stderr, self.asked()), (0, "", []))


class UserManager(Machine):
    """Runs `dev` inside a slice of the test, so that the slices of `dev` lie in it and bear its name."""

    def setUp(self):
        runtime = f"/run/user/{os.getuid()}"
        self.manager = {**os.environ, "XDG_RUNTIME_DIR": runtime, "DBUS_SESSION_BUS_ADDRESS": f"unix:path={runtime}/bus"}
        if not all(shutil.which(name) for name in ("busctl", "systemctl", "systemd-run")) or self.systemctl("show", "--property=Version").returncode:
            self.skipTest("this machine has no systemd manager for its user")
        super().setUp()
        self.host = f"devtest{uuid.uuid4().hex[:12]}"
        self.addCleanup(self.clean)
        # Whatever `dev` does wrong, no other slice can change.
        self.busctl(f'case "$*" in *{self.host}*) exec {shutil.which("busctl")} "$@" ;; esac\n{REFUSES}')
        self.limit("")

    def systemctl(self, *words):
        return subprocess.run(["systemctl", "--user", *words], env=self.manager, capture_output=True, text=True, timeout=20)

    def clean(self):
        slices = [f"{self.host}.slice", f"{self.host}-dev.slice", f"{self.host}-dev-my\\x2dapp.slice"]
        self.systemctl("stop", slices[0])
        self.systemctl("revert", *slices)
        left = self.systemctl("list-units", "--all", "--plain", "--no-legend", f"{self.host}*").stdout
        control = pathlib.Path(self.manager["XDG_RUNTIME_DIR"], "systemd/user.control")
        self.assertEqual((left, list(control.glob(f"{self.host}*"))), ("", []))

    def limit(self, settings):
        self.configure(f'nest_under = ["{self.host}.slice"]\n{settings}')
        self.environment["DBUS_SESSION_BUS_ADDRESS"] = self.manager["DBUS_SESSION_BUS_ADDRESS"]

    def inside(self, *words):
        """Runs `dev` with `words` in the slice of the test. `systemd-run` needs the real XDG_RUNTIME_DIR."""
        start = ["systemd-run", "--user", "--scope", "--quiet", "--collect", f"--slice={self.host}.slice", "--"]
        own = ["env", f"XDG_RUNTIME_DIR={self.root}/runtime", self.dev, *words]
        return subprocess.run([*start, *own], env={**self.environment, "XDG_RUNTIME_DIR": self.manager["XDG_RUNTIME_DIR"]}, capture_output=True, text=True, timeout=30)

    def values(self):
        """The CPU weight and soft ceiling of the project, and both ceilings of all queued commands."""
        parent = next(pathlib.Path("/sys/fs/cgroup").glob(f"user.slice/user-*.slice/user@*.service/{self.host}.slice/{self.host}-dev.slice"))
        project = parent / f"{self.host}-dev-my\\x2dapp.slice"
        files = (project / "cpu.weight", project / "memory.high", parent / "memory.high", parent / "memory.max")
        return " ".join(file.read_text().strip() for file in files)

    def until_values(self, expected):
        # systemd answers shortly before it writes the files.
        end = time.monotonic() + 3
        while self.values() != expected and time.monotonic() < end:
            time.sleep(0.01)
        self.assertEqual(self.values(), expected)

    # @mara verifies REQ-SCOPE-FAILURE
    # @mara verifies REQ-NESTED-SLOT
    # @mara verifies REQ-WEIGHT
    def test_only_a_queued_command_moves_and_a_nested_call_stays(self):
        slices = rf"/{self.host}\.slice/{self.host}-dev\.slice/{self.host}-dev-my\\x2dapp\.slice/dev-\d+-\d+\.scope"
        ran = self.inside("outer")
        self.assertEqual((ran.returncode, ran.stderr), (0, ""))
        # Two commands have two scopes, and the nested call is the second command.
        first, second = ran.stdout.splitlines()
        self.assertRegex(first, slices + "$")
        self.assertRegex(second, slices + "$")
        self.assertNotEqual(first, second)
        self.assertEqual(len([line for line in self.asked() if "StartTransientUnit" in line]), 2)
        # `dev` itself does not move, so a light command after a queued one has no scope.
        ran = self.inside("mixed")
        light, queued = sorted(ran.stdout.splitlines(), key=lambda line: "-dev" in line)
        self.assertRegex(queued, slices + "$")
        self.assertNotIn("-dev", light)

    # @mara verifies REQ-SCOPE-FAILURE
    # @mara verifies REQ-EXIT-STATUS
    def test_command_in_a_scope_is_like_any_other(self):
        queued, light = (self.inside("state", *words).stdout for words in ((), ("--variant", "light")))
        hidden = ("PPid", "INVOCATION_ID=", "SYSTEMD_EXEC_PID=")
        kept = [[line for line in text.splitlines() if not line.startswith(hidden)] for text in (queued, light)]
        self.assertIn("sh state ", kept[0])
        self.assertEqual(*kept)
        for task, status in (("fails", 3), ("text", 126)):
            with self.subTest(task):
                ran = self.inside(task)
                self.assertEqual(ran.returncode, status)
                self.assertNotIn("scope", ran.stderr)

    # @mara verifies REQ-SCOPE-FAILURE
    # @mara verifies REQ-EXIT-STATUS
    # @mara verifies REQ-EXEC
    def test_program_in_a_scope_is_found_like_any_other(self):
        self.programs()
        path = self.environment["PATH"]
        calls = [(("exec", program.replace("ROOT", self.root), "a b"), before) for program, before in STARTS]
        for words, before in [*calls, (("declared",), "")]:
            with self.subTest(words, before=before):
                self.environment["PATH"] = before.replace("ROOT", self.root) + path
                ran = self.inside(*words)
                moved = any("StartTransientUnit" in line for line in self.asked())
                self.assertEqual(moved, ran.returncode != 127 and not any(name in words[-2:][0] for name in ("denied/", "folder/")))
                if words[0] == "declared":
                    usual = self.inside(*words, "--variant", "light")
                else:
                    usual = self.call(*words, env={**self.environment, "XDG_CONFIG_HOME": self.root})
                self.assertEqual((ran.returncode, ran.stdout, ran.stderr), (usual.returncode, usual.stdout, usual.stderr))

    # @mara verifies REQ-EXEC
    def test_exec_gets_a_scope(self):
        ran = self.inside("exec", "cat", "/proc/self/cgroup")
        self.assertEqual((ran.returncode, ran.stderr), (0, ""))
        self.assertRegex(ran.stdout, rf"/{self.host}-dev-my\\x2dapp\.slice/dev-\d+-\d+\.scope$")

    # @mara verifies REQ-SLICE-LIMITS
    def test_limits_follow_the_settings(self):
        size = 1 << 30
        self.limit('memory_high = "2G"\nmemory_max = "3G"\n[project.default]\ncpu_weight = 20\n[project.my-app]\ncpu_weight = 300\nmemory_high = "1G"\n')
        # The first command already runs with them. It looks itself, because a later look proves less.
        expected = f"300 {size} {2 * size} {3 * size}"
        pathlib.Path("limits").write_text(
            f"""own=/sys/fs/cgroup$(sed -n s/^0:://p /proc/self/cgroup); own=${{own%/*}}
            for _ in $(seq 100); do
                now=$(cat "$own/cpu.weight" "$own/memory.high" "$own/../memory.high" "$own/../memory.max" | xargs)
                [ "$now" = "{expected}" ] && break
                sleep .02
            done
            echo $now"""
        )
        ran = self.inside("limits")
        self.assertEqual((ran.returncode, ran.stdout, ran.stderr), (0, f"{expected}\n", ""))
        self.assertEqual(len(self.asked()), 5)
        # What is set already is not set again.
        self.inside("count")
        [asked] = self.asked()
        self.assertIn("StartTransientUnit", asked)
        # A value that is gone from the settings has the default of systemd again.
        self.limit('memory_max = "4G"\n')
        self.inside("count")
        self.until_values(f"100 max max {4 * size}")
        host = self.systemctl("show", f"{self.host}.slice", "--property=CPUWeight,MemoryHigh,MemoryMax").stdout.splitlines()
        self.assertEqual(sorted(host), ["CPUWeight=[not set]", "MemoryHigh=infinity", "MemoryMax=infinity"])

    # @mara verifies REQ-SLICE-LIMITS
    def test_refused_limit_is_reported_once(self):
        # systemd accepts no hard ceiling of 0.
        self.limit('memory_high = "2G"\nmemory_max = "0"\n[project.my-app]\ncpu_weight = 300\n')
        ran = self.inside("twice")
        self.assertEqual((ran.returncode, self.times_run()), (0, 2))
        self.assertRegex(ran.stderr, rf"\Adev: some limits are not set: MemoryMax of {self.host}-dev\.slice: systemd refused SetUnitProperties: [^\n]+\n\Z")
        self.until_values(f"300 max {2 << 30} max")
        self.assertIn("-dev.slice/", self.inside("where").stdout)

    # @mara verifies REQ-LIMITS-MEASURED
    # @mara verifies REQ-LIMITS-CHECKED
    def test_doctor_counts_the_limits_around_dev_but_not_its_own(self):
        def doctor(name):
            start = ["systemd-run", "--user", "--scope", "--quiet", "--collect", f"--slice={name}", "--"]
            ran = subprocess.run([*start, self.dev, "doctor"], env={**self.environment, "XDG_RUNTIME_DIR": self.manager["XDG_RUNTIME_DIR"]}, capture_output=True, text=True, timeout=30)
            self.assertEqual(ran.returncode, 0)
            return ran.stdout, ran.stderr

        own = f"{self.host}-dev.slice"
        for name, high, size in ((f"{self.host}.slice", "400M", "500M"), (own, "200M", "300M")):
            self.assertEqual(self.systemctl("set-property", "--runtime", name, f"MemoryHigh={high}", f"MemoryMax={size}").returncode, 0)
        file = pathlib.Path(self.environment["XDG_CONFIG_HOME"], "dev/config.toml")
        self.limit('slots = 1\nmemory_high = "401M"\nmemory_max = "100%"\n')
        for name in (f"{self.host}.slice", own):
            with self.subTest(name):
                shown, said = doctor(name)
                self.assertEqual(shown, "dev.toml is valid\n")
                self.assertEqual(said.splitlines(), [
                    f'dev: {file}: memory_high is "401M", but a control group around dev allows only 400M. Write memory_high = "400M".',
                    f'dev: {file}: memory_max is "100%", but a control group around dev allows only 500M. Write memory_max = "500M".',
                ])
        self.limit('slots = 1\nmemory_high = "400M"\nmemory_max = "500M"\n')
        self.assertEqual(doctor(own)[1], "")
        file.unlink()
        self.assertIn('\nmemory_high = "400M"\nmemory_max = "500M"\n', doctor(f"{self.host}.slice")[0])
        self.assertEqual(self.asked(), [])
