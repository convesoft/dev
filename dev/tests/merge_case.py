"""A repository with `[merge]` and a bare repository on disk that stands for its remote."""
import os
import pathlib
import shutil

from support import DevTest, commit, git

CONFIG = """format = 1

[task.check]
run = "sh ../../../control/check"
weight = "light"

[verify]
checks = ["check"]

[merge]
branch = "main"
"""

# What each check sees. `control/during`, if it exists, then acts in the candidate.
CHECK = """#!/bin/sh
git rev-parse HEAD >>"%(control)s/checked"
pwd >>"%(control)s/places"
[ ! -e "%(control)s/during" ] || . "%(control)s/during"
"""

# Git as `dev` finds it. It notes every contact with the remote, and `control/push` can replace a push.
GIT = """#!/bin/sh
for word; do
	case "$word" in fetch | cherry-pick) [ ! -e "%(control)s/at-$word" ] || . "%(control)s/at-$word" ;; esac
	case "$word" in
	push | fetch | cherry-pick) [ ! -e "%(control)s/slow-$word" ] || { "%(control)s/linger" & echo $! >"%(control)s/child"; wait; } ;;
	esac
	case "$word" in
	push) echo push >>"%(control)s/calls"; [ ! -e "%(control)s/push" ] || . "%(control)s/push" ;;
	ls-remote | fetch)
		echo "$word" >>"%(control)s/calls"
		if [ -e "%(control)s/offline" ]; then echo "fatal: no network" >&2; exit 128; fi
		;;
	esac
done
exec "%(git)s" "$@"
"""


class MergeTest(DevTest):
    def setUp(self):
        self.base = pathlib.Path(self.dir.name, self._testMethodName).resolve()
        self.control, self.remote, self.repo, self.state = (self.base / name for name in ("control", "remote.git", "repo", "state"))
        tools = self.base / "tools"
        for folder in (self.control, tools):
            folder.mkdir(parents=True)
        values = {"control": self.control, "git": shutil.which("git")}
        (self.control / "check").write_text(CHECK % values)
        (tools / "git").write_text(GIT % values)
        (tools / "git").chmod(0o755)

        (self.control / "linger").write_text("#!/bin/sh\nexec sleep 30\n")
        (self.control / "linger").chmod(0o755)
        git("init", "-q", "--bare", "-b", "main", str(self.remote), cwd=self.base)
        hook = self.remote / "hooks/post-receive"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text(f'#!/bin/sh\ncat >>"{self.control}/updates"\n')
        hook.chmod(0o755)
        git("init", "-q", "-b", "main", str(self.repo), cwd=self.base)
        for key, value in (("user.name", "Test"), ("user.email", "test@example.com")):
            git("config", key, value, cwd=self.repo)
        self.configure(CONFIG)
        (self.repo / "file").write_text("one\n")
        self.first = commit("feat: first", cwd=self.repo)
        git("remote", "add", "origin", str(self.remote), cwd=self.repo)
        git("push", "-q", "origin", "main", cwd=self.repo)
        (self.control / "updates").unlink()
        git("switch", "-q", "-c", "work", cwd=self.repo)
        (self.repo / "new").write_text("new\n")
        self.change = commit("feat: change", cwd=self.repo)
        self.env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
        self.env.update(PATH=f"{tools}{os.pathsep}{os.environ['PATH']}", XDG_STATE_HOME=str(self.state), DEV_RUNTIME_DIR=str(self.base / "runtime"),
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")

    def configure(self, text):
        (self.repo / "dev.toml").write_text(text.replace("../../../control/check", str(self.control / "check")))

    def during(self, text):
        (self.control / "during").write_text(text)

    def merge(self, *words, status=0):
        ran = self.call("merge", *words, cwd=self.repo, env=self.env)
        self.assertEqual(ran.returncode, status, ran.stdout + ran.stderr)
        self.assert_no_candidate()
        return ran

    def assert_no_candidate(self):
        self.assertNotIn(str(self.state), git("worktree", "list", "--porcelain", cwd=self.repo))
        self.assertEqual(list((self.state / "dev/merge").glob("*")), [])

    def lines(self, name):
        file = self.control / name
        return file.read_text().splitlines() if file.exists() else []

    def tip(self):
        return git("rev-parse", "refs/heads/main", cwd=self.remote)

    def parents(self, id):
        return git("rev-list", "--parents", "-1", id, cwd=self.remote).split()[1:]

    def assert_nothing_published(self, base=None):
        self.assertEqual(self.tip(), base or self.first)
        self.assertEqual(self.lines("updates"), [])

    def another(self, name="other"):
        """A commit on `main` that someone else can push at any time."""
        git("switch", "-q", "--detach", self.first, cwd=self.repo)
        (self.repo / name).write_text(name)
        id = commit(f"feat: {name}", cwd=self.repo)
        git("switch", "-q", "work", cwd=self.repo)
        return id
