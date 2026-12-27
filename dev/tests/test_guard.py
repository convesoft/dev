"""Checks the hook that agents call, and its installer, with settings of its own for every agent."""
import json
import os
import pathlib
import shutil
import subprocess

from support import DevTest

TASKS = """format = 1

[guard]
refuse = ["tool build", "tool fetch", "tool", "scripts/slow.sh", "one.sh", "other"]

[setup]
run = "tool fetch --all"

[task.build]
run = "tool build --locked"

[task.build.variant.release]
args = ["--release"]

[task.test]
run = "timeout 60 tool test {args}"

[task.deploy]
run = "tool run deploy"

[task.many]
run = ["tool make", "other thing"]

[task.many.variant.fast]
run = "tool make"

[task.below]
run = "tool make"
cwd = "sub"

[task.publish]
run = ["tool prepare", "tool twice {args}", "tool twice again {args}"]

[task.middle]
run = "tool middle {args} last"

[task.shell]
run = "sh -c 'tool shell && tool publish'"

[task.moved]
run = "env -C sub ./one.sh"

[task.one]
run = "./one.sh"

[task.glob]
run = "tool glob '*.x'"

[task.bare]
run = "other"

[task.slow]
run = "scripts/slow.sh"
"""


class Guard(DevTest):
    def setUp(self):
        self.top = os.path.realpath(self.dir.name)
        self.home = os.path.join(self.top, "home")
        self.root = os.path.join(self.top, "repository")
        os.makedirs(self.home, exist_ok=True)
        self.repository(self.root, TASKS)
        os.makedirs("sub", exist_ok=True)

    def hook(self, agent, event):
        """What the hook prints for `event`. It must succeed and say nothing else, whatever happens."""
        text = event if isinstance(event, str) else json.dumps(event)
        # Agents start the hook anywhere, and it may start no process, so it gets no PATH.
        ran = self.call("hook", agent, input=text, cwd=self.top, env={"HOME": self.home})
        self.assertEqual((ran.returncode, ran.stderr), (0, ""), event)
        return json.loads(ran.stdout) if ran.stdout else None

    def reason(self, line, cwd=None, agent="claude"):
        """Why the hook refuses `line`, or `None`."""
        answer = self.hook(agent, {"tool_name": "Bash", "tool_input": {"command": line}, "cwd": cwd or self.root})
        if answer is None:
            return None
        said = answer["hookSpecificOutput"]
        self.assertEqual((said["hookEventName"], said["permissionDecision"]), ("PreToolUse", "deny"))
        self.assertEqual((len(answer), len(said)), (1, 3))
        return said["permissionDecisionReason"]


class Hook(Guard):
    # @mara verifies REQ-GUARD-REFUSE
    def test_names_the_closest_call(self):
        for line, call in (
            ("tool build --locked", "Run `dev build` instead. If no task fits"),
            ("tool build --locked --fast", "Run `dev build` instead. Put the arguments that it does not have itself after `--`"),
            ("tool build --locked --release", "Run `dev build --variant release` instead"),
            ("tool test one", "after `--`. If no task fits (see `dev list`), put `dev exec` in front"),
            ("bash scripts/slow.sh", "Run `dev slow` instead"),
            ("./scripts/slow.sh", "Run `dev slow` instead"),
            ("tool fetch --all", "Run `dev setup` instead. If no task fits"),
            ("tool make -j2", "Run `dev many --variant fast` instead. Put the arguments"),
            ("cd sub && tool make", "Run `dev below` instead"),
            ("cd sub && ./one.sh", "Run `dev moved` instead"),
            ("bash one.sh", "Run `dev one` instead"),
        ):
            with self.subTest(line):
                self.assertIn(call, self.reason(line) or "")

    # @mara verifies REQ-GUARD-REFUSE
    def test_names_no_task_that_does_something_else(self):
        os.makedirs(os.path.join(self.top, "elsewhere/nested"))
        os.symlink("../elsewhere/nested", "link")
        for line in (
            "tool build",  # The task adds an option.
            "tool fetch",
            "tool fetch --all --locked",  # `dev setup` takes no arguments.
            "tool --quiet build --locked",
            "tool run",  # Only the start of a task.
            "tool prepare",  # The task runs more.
            "tool twice one",  # Both commands would get the argument.
            "tool middle one",  # The argument would come before the last word.
            "tool shell",
            "cd sub && tool build --locked",
            "sub/scripts/slow.sh",
            "/opt/tool build --locked",
            f"cd sub && {self.root}/one.sh",  # The task runs `sub/one.sh`.
            "link/../one.sh",  # It is `elsewhere/one.sh`.
            "tool glob *.x",  # The task gets no file names.
            "bash other",  # A file here, not the program of the task.
        ):
            with self.subTest(line):
                said = self.reason(line) or ""
                self.assertIn("Look in `dev list` for a task that does the same. If there is none, put `dev exec` in front", said)
                self.assertNotIn("Run `", said)
        self.assertIn("`dev exec other ...`", self.reason("other one") or "")

    # @mara verifies REQ-GUARD-REFUSE
    def test_finds_the_repository_of_the_command(self):
        for line, cwd in (
            ("cd repository && tool build --locked", self.top),
            (f"cd {self.root}/sub/..; A=1 timeout 9 tool build --locked | tail", "/"),
            ("sh -c 'cd . && tool build --locked'", None),
        ):
            with self.subTest(line):
                self.assertIn("dev build", self.reason(line, cwd) or "")
        self.assertIn("runs `tool build` through dev", self.reason("cd sub && /opt/tool build") or "")
        for line, cwd in ((f"cd {self.top} && tool build", None), ("[ -f gone ] && cd repository; tool build", self.top), ("if cd .. && false; then :; else tool build; fi", None)):
            with self.subTest(line):
                self.assertIsNone(self.reason(line, cwd))

    # @mara verifies REQ-GUARD-REFUSE
    def test_lets_other_commands_run(self):
        for line in ("dev build", "dev test -- tool build", "dev exec tool build", "dev exec --exclusive tool build", "timeout 60 dev build", "toolbox build", "echo tool build", "command -pv tool build", "cat <<E\ntool build\nE", "git commit -m 'x; tool build'"):
            with self.subTest(line):
                self.assertIsNone(self.reason(line))

    # @mara verifies REQ-GUARD-REFUSE
    def test_refuses_nothing_without_a_list(self):
        pathlib.Path("dev.toml").write_text(TASKS.replace('[guard]\nrefuse = ["tool build", "tool fetch", "tool", "scripts/slow.sh", "one.sh", "other"]\n', ""))
        self.assertEqual(self.call("list").returncode, 0)
        self.assertIsNone(self.reason("tool build"))

    # @mara verifies REQ-GUARD-REFUSE
    def test_speaks_the_format_of_each_agent(self):
        self.assertIn("dev build", self.reason("tool build --locked", agent="codex"))

        def event(cwd, own, **more):
            args = {"CommandLine": "tool build --locked", **({"Cwd": own} if own else {})}
            return {"hookEventName": "PreToolUse", "toolCall": {"name": "run_command", "args": args}, **({"cwd": cwd} if cwd else {}), **more}

        for case in (event(self.root, None), event(self.top, "repository"), event(None, self.root), event(None, None, workspacePaths=[self.root])):
            with self.subTest(case):
                answer = self.hook("antigravity", case)
                self.assertEqual((answer["decision"], len(answer)), ("deny", 2))
                self.assertIn("dev build", answer["reason"])
        for case in (event(self.top, None), event(None, None), {**event(self.root, None), "hookEventName": "SessionStart"}):
            with self.subTest(case):
                self.assertIsNone(self.hook("antigravity", case))

    # @mara verifies REQ-GUARD-OPEN
    def test_a_failure_lets_the_command_run(self):
        good = {"tool_name": "Bash", "tool_input": {"command": "tool build"}, "cwd": self.root}
        self.assertIsNotNone(self.hook("claude", good))
        for agent, event in (
            ("claude", ""),
            ("claude", "{"),
            ("claude", "[]"),
            ("claude", {**good, "tool_name": "Write"}),
            ("claude", {**good, "tool_input": {"command": 7}}),
            ("claude", {**good, "tool_input": None}),
            ("claude", {**good, "cwd": os.path.join(self.top, "gone")}),
            ("claude", {**good, "tool_input": {"command": "tool build '"}}),
            ("unknown", good),
            ("antigravity", good),
        ):
            with self.subTest(agent=agent, event=event):
                self.assertIsNone(self.hook(agent, event))
        for text in (None, "format = 1\n[guard\n", TASKS + "[wrong]\n", TASKS.replace("format = 1", "format = 2")):
            with self.subTest(text):
                pathlib.Path("dev.toml").unlink()
                if text:
                    pathlib.Path("dev.toml").write_text(text)
                else:
                    os.symlink("gone", "dev.toml")
                self.assertIsNone(self.hook("claude", good))


class Install(Guard):
    def setUp(self):
        super().setUp()
        for name in (".claude", ".codex", ".gemini", ".t3/userdata/providers/antigravity/one/config"):
            os.makedirs(os.path.join(self.home, name))
        self.settings = pathlib.Path(self.home, ".claude/settings.json")
        self.settings.write_text('{\n\t"model": "x",\n\t"list": [1,2]\n}\n')
        self.settings.chmod(0o640)

    def set_up(self, *words, status=0, **env):
        ran = self.call("hook", *words, env={"HOME": self.home, **env})
        self.assertEqual(ran.returncode, status, ran.stderr)
        return ran.stdout + ran.stderr

    def files(self):
        """Everything in the home directory, with the target of each link."""
        found = {}
        for path in pathlib.Path(self.home).rglob("*"):
            if path.is_symlink():
                found[str(path.relative_to(self.home))] = os.readlink(path)
            elif path.is_file():
                found[str(path.relative_to(self.home))] = path.read_bytes()
        return found

    # @mara verifies REQ-GUARD-INSTALL
    def test_installs_for_every_agent_and_removes_it_again(self):
        before = self.files()
        said = self.set_up("install", "--dry-run")
        self.assertIn("would add", said)
        self.assertEqual(self.files(), before)
        self.assertIn("/hooks", self.set_up("install"))
        after = self.files()
        names = {".claude/settings.json": "claude", ".codex/hooks.json": "codex", ".gemini/config/hooks.json": "antigravity", ".t3/userdata/providers/antigravity/one/config/hooks.json": "antigravity"}
        self.assertEqual(set(after), set(names))
        self.assertEqual(self.settings.stat().st_mode & 0o777, 0o640)
        shell = {"tool_name": "Bash", "tool_input": {"command": "tool build"}, "cwd": self.root}
        other = {"hookEventName": "PreToolUse", "toolCall": {"name": "run_command", "args": {"CommandLine": "tool build"}}, "cwd": self.root}
        for name, agent in names.items():
            with self.subTest(name):
                [group] = json.loads(after[name])["dev" if agent == "antigravity" else "hooks"]["PreToolUse"]
                self.assertEqual(group["matcher"], "run_command" if agent == "antigravity" else "Bash")
                [handler] = group["hooks"]
                self.assertEqual(handler["type"], "command")
                # The agents run it with a shell.
                ran = subprocess.run(["/bin/sh", "-c", handler["command"]], input=json.dumps(other if agent == "antigravity" else shell), capture_output=True, text=True, timeout=30)
                self.assertEqual(ran.returncode, 0)
                self.assertEqual(list(json.loads(ran.stdout)), ["decision", "reason"] if agent == "antigravity" else ["hookSpecificOutput"])
        self.assertIn("already", self.set_up("install"))
        self.assertEqual(self.files(), after)
        self.set_up("uninstall", "--dry-run")
        self.assertEqual(self.files(), after)
        self.set_up("uninstall")
        self.assertEqual(self.files()[".claude/settings.json"], before[".claude/settings.json"])
        self.assertEqual({json.dumps(json.loads(text)) for name, text in self.files().items() if name not in before}, {"{}"})
        gone = self.files()
        self.assertIn("no hook", self.set_up("uninstall"))
        self.assertEqual(self.files(), gone)

    # @mara verifies REQ-GUARD-OPEN
    def test_a_dev_that_is_gone_or_too_old_lets_the_command_run(self):
        program = pathlib.Path(self.top, "own/dev")
        program.parent.mkdir()
        shutil.copy2(self.dev, program)
        ran = subprocess.run([program, "hook", "install"], env={"HOME": self.home, "PATH": os.environ["PATH"]}, capture_output=True, text=True, timeout=30)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        [group] = json.loads(self.settings.read_text())["hooks"]["PreToolUse"]
        command = group["hooks"][0]["command"]
        self.assertIn(str(program), command)
        event = json.dumps({"tool_name": "Bash", "tool_input": {"command": "tool build"}, "cwd": self.root})

        def answer():
            ran = subprocess.run(["/bin/sh", "-c", command], input=event, capture_output=True, text=True, timeout=30)
            return ran.returncode, "deny" in ran.stdout

        self.assertEqual(answer(), (0, True))
        # Version 0.4.0 does not know the command and fails like this.
        program.unlink()
        program.write_text("#!/bin/sh\necho 'dev: there is no task hook' >&2\nexit 2\n")
        program.chmod(0o755)
        self.assertEqual(answer(), (0, False))
        program.unlink()
        self.assertEqual(answer(), (0, False))

    # @mara verifies REQ-GUARD-INSTALL
    def test_keeps_links_and_reads_the_variables_of_the_agents(self):
        os.makedirs(os.path.join(self.home, "own"))
        dotfile = pathlib.Path(self.home, "dotfile.json")
        dotfile.write_text("{}")
        os.symlink("../dotfile.json", os.path.join(self.home, "own/settings.json"))
        before = self.files()
        # Antigravity itself does not read GEMINI_HOME, which T3 Code sets.
        self.set_up("install", CLAUDE_CONFIG_DIR=os.path.join(self.home, "own"), GEMINI_HOME=os.path.join(self.home, "own"))
        after = self.files()
        self.assertIn(b"hook antigravity", after[".gemini/config/hooks.json"])
        self.assertEqual(after["own/settings.json"], "../dotfile.json")
        self.assertIn(b"hook claude", after["dotfile.json"])
        self.assertEqual(after[".claude/settings.json"], before[".claude/settings.json"])

    # @mara verifies REQ-GUARD-INSTALL
    def test_leaves_a_file_that_it_cannot_read(self):
        self.settings.write_text("{ // mine\n}")
        os.symlink("gone", os.path.join(self.home, ".codex/hooks.json"))
        before = self.files()
        for action in ("install", "uninstall"):
            said = self.set_up(action, status=1)
            self.assertIn("settings.json is not valid JSON", said)
            self.assertIn("hooks.json is a broken link", said)
        after = self.files()
        self.assertEqual({name: after[name] for name in before}, before)
        # The others were changed.
        self.assertIn(".gemini/config/hooks.json", after)

    # @mara verifies REQ-GUARD-INSTALL
    def test_skips_agents_that_are_not_there(self):
        empty = os.path.join(self.top, "empty")
        os.makedirs(empty)
        ran = self.call("hook", "install", env={"HOME": empty})
        self.assertEqual((ran.returncode, ran.stdout), (0, ""))
        self.assertIn("found no settings", ran.stderr)
        self.assertEqual(os.listdir(empty), [])

    # @mara verifies REQ-GUARD-INSTALL
    def test_a_packaged_program_installs_its_command_on_the_path(self):
        version = self.call("--version").stdout.split()[1]
        program = os.path.join(self.top, f"lib/node_modules/@convesoft/dev-linux-x64/{version}/dev")
        os.makedirs(os.path.dirname(program))
        shutil.copy2(self.dev, program)
        # The commands of package managers are links or scripts, and lead to the program in any way.
        folders = {}
        for name, text in (("_npx/1", f'exec "{program}" "$@"'), ("other", "echo dev 0.0.1"), (f"installs/{version}", f'exec "{program}" "$@"'), ("shims", f'exec "{program}" "$@"')):
            folders[name] = os.path.join(self.top, name)
            os.makedirs(folders[name])
            command = pathlib.Path(folders[name], "dev")
            command.write_text(f"#!/bin/sh\n{text}\n")
            command.chmod(0o755)
        npx, other, versioned, stable = folders.values()
        renamed = os.path.join(self.top, "dev-local")
        shutil.copy2(self.dev, renamed)
        ran = subprocess.run([renamed, "hook", "install"], env={"HOME": self.home}, capture_output=True, text=True, timeout=30)
        self.assertEqual((ran.returncode, ran.stdout), (2, ""))

        def install(*path):
            env = {"HOME": self.home, "PATH": ":".join(path)}
            return subprocess.run([program, "hook", "install"], env=env, capture_output=True, text=True, timeout=30)

        ran = install(npx, other)
        self.assertEqual((ran.returncode, ran.stdout), (2, ""))
        self.assertIn("Install dev first", ran.stderr)
        # The path with a version is gone after an update, so it is the second choice.
        for path, found in (((npx, other, versioned), versioned), ((npx, other, versioned, stable), stable)):
            with self.subTest(found):
                ran = install(*path)
                self.assertEqual(ran.returncode, 0, ran.stderr)
                self.assertIn(f'"{found}/dev hook claude || true"', self.settings.read_text())
