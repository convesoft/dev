"""A repository with `[merge]` and a bare repository on disk that stands for its remote."""
import json
import os
import pathlib
import shutil
import signal
import subprocess
import time

from support import DevTest, alive, commit, git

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
[ -z "$DEV_MERGE_BATCH" ] || echo "$*" >>"%(control)s/told"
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


# The check number N goes on once `control/goN` exists.
GATE = """n=$(wc -l <"%(control)s/checked" | tr -d ' ')
i=0
until [ -e "%(control)s/go$n" ]; do i=$((i + 1)); [ $i -lt 1000 ] || exit 99; sleep 0.02; done
"""


class QueuedMergeTest(MergeTest):
    """Calls of `dev merge` that wait for one another, and checks that wait for the test."""

    def setUp(self):
        super().setUp()
        self.calls = []
        self.during(GATE % {"control": self.control})

    def tearDown(self):
        for process in self.calls:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGKILL)
            process.wait()

    def worker(self, name, file=None, text="new\n"):
        """A linked worktree with one commit on top of the first one."""
        path = self.base / name
        git("worktree", "add", "-q", "-b", name, str(path), self.first, cwd=self.repo)
        (path / (file or name)).write_text(text)
        commit(f"feat: {name}", cwd=path)
        return path

    def once(self, word, text):
        """Runs `text` in the next `git` call with `word`, before Git itself."""
        file = self.control / f"at-{word}"
        file.write_text(f'rm "{file}"\n{text}')

    def begin(self, path, *words):
        # Files, because a check that outlives a killed call would keep a pipe open.
        outputs = [self.control / f"{name}{len(self.calls)}" for name in ("out", "err")]
        with outputs[0].open("w") as out, outputs[1].open("w") as err:
            process = subprocess.Popen([self.dev, "merge", *words], cwd=path, env=self.env, stdout=out, stderr=err, start_new_session=True)
        process.outputs = outputs
        self.calls.append(process)
        return process

    def until(self, condition, what):
        end = time.monotonic() + 20
        while not condition():
            self.assertLess(time.monotonic(), end, what)
            time.sleep(0.02)

    def merges(self):
        ran = self.call("status", "--json", cwd=self.base, env=self.env)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        return json.loads(ran.stdout)["merges"]

    def until_checks(self, count):
        self.until(lambda: len(self.lines("checked")) == count, f"no check {count}: {self.lines('checked')}")

    def queued(self, *paths):
        """Starts a call in each of `paths`, in this order."""
        out = []
        for path in paths:
            count = len(self.merges())
            out.append(self.begin(path))
            self.until(lambda: len(self.merges()) == count + 1, "not in the queue")
            if count == 0:
                # Until then, the next call could still become a part of its batch.
                self.until(lambda: self.merges()[0]["state"] == "checking", "no batch")
        return out

    def go(self, *numbers):
        for number in numbers:
            (self.control / f"go{number}").touch()

    def checks_so_far(self):
        """The number of the last check. Every later one waits again, also if an earlier case let it go on."""
        for file in self.control.glob("go*"):
            file.unlink()
        return len(self.lines("checked"))

    def end(self, process, status=0):
        process.wait(timeout=20)
        out, err = (file.read_text() for file in process.outputs)
        self.assertEqual(process.returncode, status, out + err)
        return out, err

    def assert_idle(self):
        """Nothing is left of any call."""
        self.assertEqual(self.merges(), [])
        # A hook of Git could call `dev`, which must not speak for the batch.
        self.assertEqual(self.lines("told"), [])
        self.assertEqual([file.name for file in (self.base / "runtime/merge").glob("*/*")], ["lock"])
        self.assert_no_candidate()
        for entry in pathlib.Path("/proc").glob("[0-9]*"):
            try:
                words = (entry / "cmdline").read_bytes()
            except OSError:
                continue
            self.assertFalse(str(self.base).encode() in words and alive(entry.name), words)

    def head(self, path):
        return git("rev-parse", "HEAD", cwd=path)

    def published(self, id, branch="main"):
        return f"published {id} to {branch} of origin\n"
