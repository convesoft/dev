"""What the tests share. Each test gets the built `dev` in the variable DEV."""
import datetime
import os
import pathlib
import pty
import re
import select
import signal
import subprocess
import tempfile
import time
import unittest

SIGNALS = (signal.SIGHUP, signal.SIGINT, signal.SIGQUIT, signal.SIGTERM)
# Git would otherwise tidy up in the background after a commit, while a test compares files.
QUIET = ("-c", "maintenance.auto=false", "-c", "gc.auto=0", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "protocol.file.allow=always", "-c", "init.defaultBranch=main")


def git(*words, cwd="."):
    """What `git` prints, without the user's own configuration."""
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    return subprocess.run(["git", *QUIET, *words], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout.strip()


def path_without(program):
    """The PATH without the folders that hold `program`, which the user can have installed."""
    return os.pathsep.join(folder for folder in os.environ["PATH"].split(os.pathsep)
                           if not os.path.lexists(os.path.join(folder, program)))


def commit(message, cwd="."):
    git("add", "-A", cwd=cwd)
    git("commit", "-qm", message, cwd=cwd)
    return git("rev-parse", "HEAD", cwd=cwd)


def title(version, id="HEAD", cwd="."):
    """The title of the notes of `version` if the commit `id` is released."""
    seconds = int(git("show", "-s", "--format=%ct", id, cwd=cwd))
    return f"## {version} ({datetime.datetime.fromtimestamp(seconds, datetime.timezone.utc):%Y-%m-%d})"


def queue_environment(folder, settings):
    """The environment of a machine of its own, whose settings file says `settings` and whose queue is in `folder`."""
    file = pathlib.Path(folder, "config/dev/config.toml")
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(settings)
    return {**os.environ, "XDG_CONFIG_HOME": os.path.join(folder, "config"), "DEV_RUNTIME_DIR": os.path.join(folder, "runtime")}


def scoped(text):
    """`text` without the line in which a call says that it reached no systemd, as in most tests."""
    return re.sub(r"dev: [^\n]* This runs outside a systemd scope, so the limits of the machine do not hold\n", "", text, count=1)


def alive(pid):
    try:
        stat = pathlib.Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return False
    fields = stat.rsplit(")", 1)[1].split()
    # A process whose first thread ended looks like a zombie while its other threads run.
    return fields[0] not in "ZX" or int(fields[17]) > 1


class DevTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dev = os.environ["DEV"]
        cls.dir = tempfile.TemporaryDirectory(prefix="dev-test.")
        cls.addClassCleanup(cls.dir.cleanup)
        cls.addClassCleanup(os.chdir, os.getcwd())
        # A background job of a script starts with SIGINT and SIGQUIT ignored, and `dev` keeps that.
        for number in SIGNALS:
            signal.signal(number, signal.SIG_DFL)

    @classmethod
    def repository(cls, path, tasks):
        """Makes `path` a repository with `tasks` and enters it, so that every command starts there."""
        os.makedirs(os.path.join(path, ".git"), exist_ok=True)
        pathlib.Path(path, "dev.toml").write_text(tasks)
        os.chdir(path)

    def call(self, *words, **options):
        """Runs `dev` to its end and returns its status and output."""
        return subprocess.run([self.dev, *words], capture_output=True, text=True, timeout=30, **options)

    def terminal(self, command, keys, when=b"ready", ready=None, delay=0, limit=10):
        """Runs `command` in a new terminal and types `keys` once it printed `when` or `ready()` is true.

        With `delay`, `command` itself is suspended for that time while its children get the keys.
        """
        pid, terminal = pty.fork()
        if pid == 0:
            os.execvp(command[0], command)
        shown, status, typed, end = b"", None, False, time.time() + limit
        while status is None and time.time() < end:
            if select.select([terminal], [], [], 0.02)[0]:
                try:
                    shown += os.read(terminal, 9999)
                except OSError:
                    pass
            if not typed and (ready() if ready else when in shown):
                time.sleep(0.1)
                if delay:
                    os.kill(pid, signal.SIGSTOP)
                os.write(terminal, keys)
                if delay:
                    time.sleep(delay)
                    os.kill(pid, signal.SIGCONT)
                typed = True
            ended, code = os.waitpid(pid, os.WNOHANG)
            if ended:
                status = os.waitstatus_to_exitcode(code)
        if status is None:
            os.killpg(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
        try:
            while select.select([terminal], [], [], 0.05)[0]:
                shown += os.read(terminal, 9999)
        except OSError:
            pass
        os.close(terminal)
        self.assertIsNotNone(status, f"the command hangs: {shown}")
        return status, shown
