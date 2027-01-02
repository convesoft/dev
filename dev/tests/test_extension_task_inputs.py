"""Checks the optional `dev-NAME.inputs-v1` description protocol for extension tasks."""
import json
import os
import pathlib

from support import DevTest, git

# Records every call and request, makes noise on standard error, then prints the prepared reply.
HELPER = """#!/bin/sh
printf '===CALL===\\n' >> "${INPUTS_LOG:?}"
cat >> "${INPUTS_LOG:?}"
printf '\\n' >> "${INPUTS_LOG:?}"
printf 'helper\\n' >> "${EVENTS:?}"
printf 'helper-noise\\n' >&2
cat "${INPUTS_REPLY:?}"
exit "${INPUTS_EXIT:-0}"
"""

# Logs its arguments, marks the order, prints a token and exits with the chosen status.
TASK = """#!/bin/sh
printf 'task %s\\n' "$*" >> "${TASK_LOG:?}"
printf 'task\\n' >> "${EVENTS:?}"
printf 'task-token\\n'
exit "${TASK_EXIT:-0}"
"""

TOKEN = "task-token\n"
MARKER = "helper-secret-marker"
TASKS = """format = 1

[task.build]
extension = "x"
"""


class ExtensionTaskInputsTest(DevTest):
    def setUp(self):
        self.root = pathlib.Path(self.dir.name).resolve() / self._testMethodName
        self.repo = pathlib.Path(self.root, "repo")
        self.tools = pathlib.Path(self.root, "tools")
        self.control = pathlib.Path(self.root, "control")
        for folder in (self.repo, self.tools, self.control):
            folder.mkdir(parents=True)
        (self.repo / "dev.toml").write_text(TASKS)
        self.program(self.tools / "dev-x", TASK)
        self.program(self.tools / "dev-x.inputs-v1", HELPER)
        (self.repo / "real").mkdir()
        os.symlink("real", self.repo / "link")
        os.symlink("missing-target", self.repo / "dangling")
        git("init", "-q", cwd=self.repo)
        self.reply = self.control / "reply"
        self.calls = self.control / "calls"
        self.task_log = self.control / "task.log"
        self.events = self.control / "events"

    @staticmethod
    def program(path, text):
        path.write_text(text)
        path.chmod(0o755)

    def description(self, **changes):
        inputs = {
            "files": ["dev.toml"],
            "trees": [],
            "tools": [MARKER],
            "env": ["MODE"],
            "consumes": [],
            "outputs": ["out/result"],
        }
        inputs.update(changes)
        return {"version": 1, "inputs": inputs}

    # @mara verifies REQ-EXTENSION-INPUTS
    # @mara verifies REQ-TASK-CWD
    def test_missing_task_directory_reports_only_the_directory_error(self):
        (self.repo / "dev.toml").write_text(TASKS + 'cwd = "missing"\n')
        env = {**os.environ, "PATH": f"{self.tools}:/usr/bin:/bin"}
        ran = self.call("build", cwd=self.repo, env=env)
        self.assertEqual(ran.returncode, 127)
        self.assertEqual(ran.stderr, f"dev: the directory {self.repo / 'missing'} does not exist\n")

    def assert_case(self, reply, *, ignoring, helper_status=0, task_status=0):
        for file in (self.calls, self.task_log, self.events):
            file.unlink(missing_ok=True)
        self.reply.write_text(reply)
        env = {
            **os.environ,
            "PATH": f"{self.tools}:/usr/bin:/bin",
            "INPUTS_REPLY": str(self.reply),
            "INPUTS_LOG": str(self.calls),
            "INPUTS_EXIT": str(helper_status),
            "TASK_LOG": str(self.task_log),
            "TASK_EXIT": str(task_status),
            "EVENTS": str(self.events),
        }
        ran = self.call("build", "--", "--label", "two words", cwd=self.repo, env=env)

        # The task's output and status are preserved, and no helper output leaks.
        self.assertEqual(ran.returncode, task_status, ran.stderr)
        self.assertEqual(ran.stdout, TOKEN)
        self.assertNotIn("helper-noise", ran.stderr)
        self.assertNotIn(MARKER, ran.stdout + ran.stderr)
        if ignoring:
            self.assertIn("ignoring", ran.stderr)
        else:
            self.assertNotIn("ignoring", ran.stderr)

        # The helper runs once, before the task, with the documented request.
        calls = self.calls.read_text() if self.calls.exists() else ""
        parts = calls.split("===CALL===\n")
        self.assertEqual(len(parts), 2, calls)
        self.assertEqual(
            json.loads(parts[1]),
            {
                "version": 1,
                "root": str(self.repo),
                "cwd": str(self.repo),
                "project": None,
                "task": "build",
                "variant": None,
                "argv": ["dev-x", "build", "--label", "two words"],
                "passed": [],
            },
        )
        self.assertEqual(self.task_log.read_text().splitlines(), ["task build --label two words"])
        self.assertEqual(self.events.read_text().splitlines(), ["helper", "task"])

    # @mara verifies REQ-EXTENSION-INPUTS
    def test_valid_v1_and_declined_descriptions_leave_no_ignoring_diagnostic(self):
        valid = json.dumps(self.description(trees=["."], outputs=["out/result"]))
        for name, reply, task_status in (
            ("valid v1 with tree '.' and an output not yet created", valid, 0),
            ("valid v1 keeps a nonzero task status", valid, 7),
            ("declined with inputs null", json.dumps({"version": 1, "inputs": None}), 0),
        ):
            with self.subTest(name):
                self.assert_case(reply, ignoring=False, task_status=task_status)

    # @mara verifies REQ-EXTENSION-INPUTS
    def test_the_request_names_the_commands_of_direct_prerequisites(self):
        settings = self.repo / "dev.toml"
        before = settings.read_text()
        (self.repo / "sub").mkdir(exist_ok=True)
        settings.write_text("""format = 1

[task.first]
run = "true first"

[task.second]
run = ["true 'two words'", "true last"]
cwd = "sub"
needs = ["first"]

[task.group]
needs = ["first"]

[task.build]
extension = "x"
needs = ["second", "group"]
""")
        self.calls.unlink(missing_ok=True)
        self.reply.write_text(json.dumps({"version": 1, "inputs": None}))
        env = {**os.environ, "PATH": f"{self.tools}:/usr/bin:/bin", "INPUTS_REPLY": str(self.reply), "INPUTS_LOG": str(self.calls),
               "INPUTS_EXIT": "0", "TASK_LOG": str(self.task_log), "TASK_EXIT": "0", "EVENTS": str(self.events)}
        ran = self.call("build", cwd=self.repo, env=env)
        settings.write_text(before)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        request = json.loads(self.calls.read_text().split("===CALL===\n")[1])
        sub = str(self.repo / "sub")
        self.assertEqual(request["passed"], [{"cwd": sub, "argv": ["true", "two words"]}, {"cwd": sub, "argv": ["true", "last"]}])

    # @mara verifies REQ-EXTENSION-INPUTS
    def test_invalid_descriptions_are_ignored_and_the_task_still_runs(self):
        partial = self.description()
        del partial["inputs"]["outputs"]
        oversized_inputs = {
            **self.description()["inputs"],
            "tools": [MARKER + "x" * (1024 * 1024 + 1)],
        }
        invalid = [
            ("missing inputs", '{"version":1}', 0),
            ("duplicate version", '{"version":2,"version":1,"inputs":null}', 0),
            ("extra field", '{"version":1,"inputs":null,"more":true}', 0),
            ("trailing garbage", '{"version":1,"inputs":null}junk', 0),
            ("unknown version", json.dumps({"version": 2, "inputs": self.description()["inputs"]}), 0),
            ("malformed JSON", "{not json " + MARKER, 0),
            ("partial fields", json.dumps(partial), 0),
            ("nonzero helper status", json.dumps(self.description()), 1),
            ("oversized output", json.dumps({"version": 1, "inputs": oversized_inputs}), 0),
            ("invalid env name", json.dumps(self.description(env=["BAD=NAME"])), 0),
            ("output escaping root", json.dumps(self.description(outputs=["../outside"])), 0),
            ("output under .git", json.dumps(self.description(outputs=[".git/config"])), 0),
            ("absolute output", json.dumps(self.description(outputs=["/outside/result"])), 0),
            ("blank output", json.dumps(self.description(outputs=[""])), 0),
            ("duplicate outputs", json.dumps(self.description(outputs=["out/a", "out/a"])), 0),
            ("file ancestor with intervening name", json.dumps(self.description(outputs=["a", "a-b", "a/b"])), 0),
            ("output names existing directory", json.dumps(self.description(outputs=["real"])), 0),
            ("output below a regular file", json.dumps(self.description(outputs=["dev.toml/file"])), 0),
            ("consumed path escapes checkout", json.dumps(self.description(consumes=["../obj"])), 0),
            ("tree under .git", json.dumps(self.description(trees=[".git/objects"])), 0),
            ("empty file component", json.dumps(self.description(files=["a//b"])), 0),
            ("overlapping outputs", json.dumps(self.description(outputs=["out/a", "out/a/b"])), 0),
            ("output crossing an existing symlink parent", json.dumps(self.description(outputs=["link/out"])), 0),
            ("output with a dangling symlink leaf", json.dumps(self.description(outputs=["dangling"])), 0),
        ]
        for name, reply, helper_status in invalid:
            with self.subTest(name):
                self.assert_case(reply, ignoring=True, helper_status=helper_status)
