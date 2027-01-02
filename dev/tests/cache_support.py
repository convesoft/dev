"""A declared check with observable executions and inputs outside its own control files."""
import json
import os
import pathlib
import sys

from support import DevTest, commit, git


class CacheTest(DevTest):
    def setUp(self):
        self.base = pathlib.Path(self.dir.name, self._testMethodName).resolve()
        self.repo = self.base / "repo"
        self.tools = self.base / "tools"
        self.tools.mkdir(parents=True)
        (self.repo / "src").mkdir(parents=True)
        git("init", "-q", cwd=self.repo)
        (self.repo / "src/input").write_text("one")
        (self.repo / "dev.toml").write_text(
            'format = 1\n[task.check]\nextension = "fixture"\nweight = "light"\n'
        )
        self.origin = commit("feat: fixture", cwd=self.repo)
        self.log = self.base / "runs"
        self.reply = self.base / "reply"
        self.program = self.tools / "dev-fixture"
        self.helper = self.tools / "dev-fixture.inputs-v1"
        self.env = {k: v for k, v in os.environ.items()
                    if k not in ("CI", "DEV_CACHE") and not k.startswith(("GITHUB_", "GITLAB_", "GIT_"))}
        self.env.update(PATH=f"{self.tools}:/usr/bin:/bin",
                        RUNS=str(self.log), REPLY=str(self.reply))
        self.describe()
        self.script(self.helper, 'import os, sys\nsys.stdin.read()\nprint(open(os.environ["REPLY"]).read())\n')
        self.task()

    def script(self, path, body):
        path.write_text(f"#!{sys.executable}\n" + body)
        path.chmod(0o755)

    def task(self, body=""):
        self.script(self.program, 'import os, sys\nwith open(os.environ["RUNS"], "a") as f:\n    f.write("run\\n")\n' + body)

    def describe(self, **changes):
        inputs = dict(files=["dev.toml"], trees=["src"], env=["MODE"],
                      tools=["compiler 1"], consumes=[], outputs=[])
        inputs.update(changes)
        self.reply.write_text(json.dumps(dict(version=1, inputs=inputs)))

    def check(self, *args, cwd=None, env=None, status=0):
        result = self.call("check", *args, cwd=cwd or self.repo, env=self.env if env is None else env)
        self.assertEqual(result.returncode, status, result.stderr)
        return result

    def runs(self):
        return len(self.log.read_text().splitlines()) if self.log.exists() else 0
