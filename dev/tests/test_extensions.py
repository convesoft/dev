"""Checks how `dev NAME` becomes the program `dev-NAME`."""
import json
import os
import pathlib
import signal
import subprocess
import sys

from support import DevTest, queue_environment

# Prints what the kernel gave to the program, as JSON. A process keeps its ID when it becomes another program.
SHOW = f"""#!{sys.executable}
import json, os, sys
status = dict(line.split(":\\t", 1) for line in open("/proc/self/status") if ":\\t" in line)
print(json.dumps({{
    "words": [os.fsencode(word).hex() for word in sys.argv[1:]],
    "pid": os.getpid(),
    "cwd": os.getcwd(),
    "environment": open("/proc/self/environ", "rb").read().hex(),
    "signals": [status[key].strip() for key in ("SigBlk", "SigIgn")],
    "files": sorted(os.listdir("/proc/self/fd")),
    "limits": open("/proc/self/limits").read(),
}}))
"""

TASKS = """format = 1

[env]
SHARED = "from dev.toml"

[task]
tool = "echo the task"
"""


class Extensions(DevTest):
    def setUp(self):
        self.root = os.path.realpath(self.dir.name)
        # Git finds no repository above it, so neither does `dev`.
        self.outside = os.path.join(self.root, "outside")
        self.programs = os.path.join(self.root, "programs")
        for folder in (os.path.join(self.outside, ".git"), self.programs):
            os.makedirs(folder, exist_ok=True)
        self.repository(os.path.join(self.root, "repository"), TASKS)
        os.makedirs("sub", exist_ok=True)
        self.program("dev-show", SHOW)
        self.path = {**queue_environment(self.root, "slots = 1\n"), "PATH": f"{self.programs}:/usr/bin:/bin"}

    def program(self, name, text, mode=0o755):
        file = pathlib.Path(self.programs, name)
        file.write_text(text)
        file.chmod(mode)
        self.addCleanup(file.unlink)

    def extension(self, *words, **options):
        return self.call(*words, **{"env": self.path, **options})

    def shown(self, *words, **options):
        ran = self.extension(*words, **options)
        self.assertEqual((ran.returncode, ran.stderr), (0, ""))
        return json.loads(ran.stdout)

    # @mara verifies REQ-EXTENSION
    def test_every_word_arrives_unchanged(self):
        cases = (
            [],
            ["publish", "1.2.3", "dist/npm"],
            ["--help"],
            ["--plan", "--json", "--variant", "a,b", "--affected", "--base", "--", "--", "--version"],
            ["", "a b", "*", "$HOME", "{args}", "it's", "line\nbreak", b"file-\xff"],
        )
        for words in cases:
            with self.subTest(words):
                self.assertEqual([bytes.fromhex(word) for word in self.shown("show", *words)["words"]], [os.fsencode(word) for word in words])

    # @mara verifies REQ-EXTENSION-SETTINGS
    def test_settings_of_an_extension_do_not_concern_dev(self):
        self.repository(os.path.join(self.root, "settings"), TASKS + "\n[extension.show]\nany = 1\n\n[extension.missing]\n")
        self.assertEqual(self.shown("show", "a")["words"], [b"a".hex()])
        ran = self.extension("tool")
        self.assertEqual((ran.returncode, ran.stdout), (0, "the task\n"))

    # @mara verifies REQ-EXTENSION
    def test_it_is_as_if_the_caller_had_started_it(self):
        env = {**{os.fsencode(key): os.fsencode(value) for key, value in self.path.items()}, b"DEV_BYTES": b"a\xffb"}

        def ignore():
            signal.signal(signal.SIGHUP, signal.SIG_IGN)
            signal.pthread_sigmask(signal.SIG_BLOCK, [signal.SIGUSR1])

        results = []
        for command in ([self.dev, "show"], [os.path.join(self.programs, "dev-show")]):
            with subprocess.Popen(command, cwd="sub", env=env, stdout=subprocess.PIPE, preexec_fn=ignore) as started:
                shown = json.loads(started.stdout.read())
            self.assertEqual(shown.pop("pid"), started.pid)
            results.append(shown)
        self.assertEqual(*results)
        self.assertEqual(results[0]["cwd"], os.path.join(self.root, "repository", "sub"))

    # @mara verifies REQ-EXTENSION
    def test_streams_and_terminal(self):
        self.program("dev-ask", "#!/bin/sh\n[ -t 0 ] && [ -t 1 ] && echo ready && read -r answer && echo \"got $answer\"\n")
        os.environ["PATH"] = self.path["PATH"]
        status, shown = self.terminal([self.dev, "ask"], b"yes\n")
        self.assertEqual((status, b"got yes" in shown), (0, True), shown)
        self.program("dev-copy", "#!/bin/sh\ncat; echo problem >&2\n")
        ran = self.extension("copy", input="text")
        self.assertEqual((ran.returncode, ran.stdout, ran.stderr), (0, "text", "problem\n"))

    # @mara verifies REQ-EXTENSION
    def test_it_does_not_wait_in_the_queue(self):
        queue = pathlib.Path(self.root, "runtime", "queue")
        self.shown("show")
        self.assertFalse(queue.exists())
        self.assertEqual(self.extension("tool").stdout, "the task\n")
        self.assertTrue(queue.exists())

    # @mara verifies REQ-EXTENSION
    def test_status_and_signal(self):
        self.program("dev-fail", "#!/bin/sh\nexit 7\n")
        self.assertEqual(self.extension("fail").returncode, 7)
        self.program("dev-die", "#!/bin/sh\nkill -TERM $$\n")
        self.assertEqual(self.extension("die").returncode, -signal.SIGTERM)
        self.program("dev-wait", "#!/bin/sh\ntrap 'echo stopped; exit 5' TERM\necho ready\nwhile :; do sleep 0.05; done\n")
        with subprocess.Popen([self.dev, "wait"], env=self.path, stdout=subprocess.PIPE, text=True) as started:
            self.assertEqual(started.stdout.readline(), "ready\n")
            started.send_signal(signal.SIGTERM)
            self.assertEqual((started.stdout.read(), started.wait(10)), ("stopped\n", 5))

    # @mara verifies REQ-EXTENSION
    # @mara verifies REQ-RUN-TASK
    def test_tasks_and_commands_of_dev_win(self):
        names = ("tool", "list", "setup", "cleanup", "doctor", "release", "init", "status", "exec")
        for name in names:
            self.program(f"dev-{name}", "#!/bin/sh\necho the program ran\n")
        for name in names:
            for flag in ([], ["--help"], ["--plan"]):
                with self.subTest([name, *flag]):
                    # The program is there, so only the rule keeps it from running.
                    self.assertNotIn("the program ran", self.extension(name, *flag).stdout)
        self.assertIn("the task", self.extension("tool", "--plan").stdout)
        # A reserved name that is no command yet is not free for a program either.
        self.assertIn("there is no task init", self.extension("init").stderr)

    # @mara verifies REQ-EXTENSION
    def test_list_shows_only_what_is_declared(self):
        for flags in ([], ["--json"]):
            shown = self.extension("list", *flags).stdout
            self.assertIn("tool", shown)
            self.assertNotIn("show", shown)

    # @mara verifies REQ-EXTENSION
    # @mara verifies REQ-RUN-TASK
    def test_without_a_program_nothing_changes(self):
        self.program("dev-closed", "#!/bin/sh\necho extension\n", mode=0o644)
        for name in ("missing", "closed"):
            ran = self.extension(name, "word")
            self.assertEqual((ran.returncode, ran.stdout, ran.stderr), (2, "", f"dev: there is no task {name}. Tasks: tool\n"))
        ran = self.extension("missing", cwd=self.outside)
        self.assertEqual((ran.returncode, ran.stdout), (2, ""))
        self.assertIn("no dev.toml", ran.stderr)

    # @mara verifies REQ-EXTENSION
    def test_missing_npm_extension_says_how_to_install_it(self):
        for folder in (".", self.outside):
            ran = self.extension("npm", "publish", cwd=folder, env={**self.path, "PATH": self.programs})
            self.assertEqual((ran.returncode, ran.stdout), (2, ""))
            self.assertIn("npm install --global @convesoft/dev-npm", ran.stderr)
        self.repository(os.path.join(self.root, "named"), 'format = 1\n[task]\nnpm = "echo the task"\n')
        self.assertIn("the task", self.extension("npm", "--plan").stdout)

    # @mara verifies REQ-EXTENSION
    def test_no_path_can_be_built_from_the_name(self):
        os.makedirs(os.path.join(self.programs, "dev-a"), exist_ok=True)
        self.program("dev-a/b", "#!/bin/sh\necho extension\n")
        self.program("dev-x,y", "#!/bin/sh\necho extension\n")
        self.program("dev-x y", "#!/bin/sh\necho extension\n")
        self.program("dev-", "#!/bin/sh\necho extension\n")
        for name in ("a/b", "a/../dev-show", "x,y", "x y", "", "--show"):
            with self.subTest(name):
                ran = self.extension(name, cwd=self.programs)
                self.assertEqual((ran.returncode, ran.stdout), (2, ""))

    # @mara verifies REQ-EXTENSION
    def test_outside_a_repository(self):
        self.assertEqual(self.shown("show", cwd=self.outside)["cwd"], self.outside)

    # @mara verifies REQ-EXTENSION
    def test_relative_directory_on_the_path(self):
        for path in ("programs", ""):
            with self.subTest(path):
                shown = self.shown("show", cwd=self.programs if not path else self.root, env={**self.path, "PATH": path + ":/usr/bin"})
                self.assertEqual(shown["words"], [])

    # @mara verifies REQ-EXTENSION
    def test_a_file_that_is_not_valid_starts_nothing(self):
        file = pathlib.Path("dev.toml")

        def dangling():
            file.unlink()
            file.symlink_to("nowhere")

        cases = (
            (lambda: file.write_text(TASKS + "colour = 1\n"), "colour"),
            (lambda: file.write_text("["), "dev.toml"),
            (lambda: file.write_bytes(b"\xff"), "UTF-8"),
            (dangling, "cannot read the file"),
        )
        for change, message in cases:
            with self.subTest(message):
                change()
                for start in (".", "sub"):
                    ran = self.extension("show", cwd=start)
                    self.assertEqual((ran.returncode, ran.stdout), (2, ""))
                    self.assertIn(message, ran.stderr)
        file.unlink()

    # @mara verifies REQ-EXTENSION
    def test_program_that_cannot_start(self):
        self.program("dev-old", "#!/no/such/interpreter\n")
        self.program("dev-odd", "no program\n")
        for name, message in (("old", "interpreter"), ("odd", "cannot start dev-odd")):
            ran = self.extension(name)
            self.assertEqual((ran.returncode, ran.stdout), (126, ""))
            self.assertIn(message, ran.stderr)

    # @mara verifies REQ-HELP
    def test_help_names_extensions(self):
        self.assertIn("dev-NAME", self.extension("--help").stdout)
