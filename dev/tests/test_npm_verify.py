"""Checks `dev-npm` with the real npm and pnpm, against a registry on this machine."""
import io
import json
import os
import pathlib
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest

from npm_registry import Registry
from support import DevTest, alive

# Runs the real client, and names the registry of the test in the place of that of npm.
CLIENT = """#!{python} -IS
import os, sys
os.execv({program!r}, [{program!r}, *(word.replace("https://registry.npmjs.org/", {url!r}) for word in sys.argv[1:])])
"""
# Works, but leaves a process that needs a moment to end after SIGTERM.
LEAVES = """#!/bin/sh
if [ "$1" = helper ]; then
	trap 'echo $$ >"$FAKE/held"; sleep 1; exit' TERM
	: >"$FAKE/ready"
	while :; do sleep 0.05; done
fi
"$0" helper >/dev/null 2>&1 &
while ! [ -e "$FAKE/ready" ]; do sleep 0.01; done
echo 1.2.3
"""
HANGS = "#!/bin/sh\necho $$ >\"$FAKE/held\"\nsleep 60 & wait\n"


def prints(text):
    return f"#!/bin/sh\necho '{text}'\n"


class Verify(DevTest):
    def setUp(self):
        self.folder = pathlib.Path(tempfile.mkdtemp(dir=self.dir.name))
        self.registry, self.wrong = Registry(), Registry()
        self.addCleanup(self.registry.close)
        self.addCleanup(self.wrong.close)
        for name in ("bin", "temporary", "repository/.git", "home"):
            (self.folder / name).mkdir(parents=True)
        for client in ("npm", "pnpm"):
            program = shutil.which(client)
            if program:
                file = self.folder / "bin" / client
                file.write_text(CLIENT.format(python=sys.executable, program=program, url=self.registry.url))
                file.chmod(0o755)
        # The user has settings that would break everything, and a login.
        host = self.registry.url.removeprefix("http:")
        (self.folder / "home/.npmrc").write_text(
            f"registry={self.wrong.url}\n@me:registry={self.wrong.url}\nignore-scripts=true\nbin-links=false\nomit=optional\n"
            f"dry-run=true\nprefix={self.folder}/prefix\ncache={self.folder}/cache\n{host}:_authToken=secret\n"
        )
        self.environment = {
            **{name: value for name, value in os.environ.items() if not name.lower().startswith(("npm_", "pnpm_"))},
            "PATH": f"{self.folder / 'bin'}:{os.environ['PATH']}",
            "TMPDIR": str(self.folder / "temporary"),
            "FAKE": str(self.folder),
            "npm_config_userconfig": str(self.folder / "home/.npmrc"),
            "PNPM_CONFIG_NPMRC_AUTH_FILE": str(self.folder / "home/.npmrc"),
            "npm_config_ignore_scripts": "true",
            "npm_config_registry": self.wrong.url,
            f"npm_config_{host}:_authToken": "secret",
        }

    def settings(self, text):
        (self.folder / "repository/dev.toml").write_text(f"format = 1\n[extension.npm]\n{text}")

    def start(self, *words):
        return subprocess.Popen(
            [os.environ["DEV_NPM"], "verify", *words], cwd=self.folder / "repository", env=self.environment,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True,
        )

    def verify(self, *words, status=0):
        """Runs `dev-npm verify` to its end. Returns its output, and its errors."""
        process = self.start(*words)
        out, err = process.communicate(timeout=60)
        self.assertEqual(process.returncode, status, out + err)
        self.assert_nothing_is_left()
        return out, err

    def temporary(self):
        """The folders of the program. Node keeps a cache of its own code beside them."""
        return [name for name in os.listdir(self.folder / "temporary") if name != "node-compile-cache"]

    def assert_nothing_is_left(self):
        self.assertEqual(self.temporary(), [])
        self.assertFalse((self.folder / "cache").exists())
        self.assertFalse((self.folder / "prefix").exists())
        self.assertEqual((self.wrong.asked, self.registry.logins), ([], []))

    def put_tool(self, **options):
        """A package whose own install script makes the program, with a dependency whose script must not run."""
        self.registry.put("part", "2.0.0", scripts={"postinstall": 'touch "$FAKE/part-ran"'}, dependencies={"@me/tool": "1.0.0"})
        self.registry.put("@me/tool", "1.0.0", scripts={"postinstall": 'touch "$FAKE/part-ran"'})
        self.registry.put("@me/tool-other", "1.2.3", os=["aix"])
        self.registry.put(
            "@me/tool", "1.2.3", files={"tool": "#!/bin/sh\nexit 9\n"}, bin="tool", dependencies={"part": "^2.0.0"},
            optionalDependencies={"@me/tool-other": "1.2.3"}, scripts={"postinstall": "printf '#!/bin/sh\\necho tool 1.2.3\\n' >tool"}, **options,
        )

    def put_library(self, name, code):
        self.registry.put(name, "1.2.3", files={"index.js": code})

    def check_all_kinds(self):
        self.put_tool()
        self.put_library("library", "setInterval(() => {}, 1000)")
        self.registry.put("texts", "1.2.3", files={"a.txt": "text"})
        out, err = self.verify("1.2.3", "@me/tool", "library", "texts")
        self.assertEqual(err, "")
        self.assertEqual(out.splitlines(), [
            "ok @me/tool@1.2.3: tool --version printed the version",
            "ok library@1.2.3: Node can import it",
            "ok texts@1.2.3: installed. It has no command and no entry point for Node, so nothing ran",
        ])
        self.assertFalse((self.folder / "part-ran").exists())

    # @mara verifies REQ-NPM-VERIFY
    def test_each_kind_of_package_is_tried_with_npm(self):
        self.check_all_kinds()

    # @mara verifies REQ-NPM-VERIFY
    @unittest.skipUnless(shutil.which("pnpm"), "pnpm is not installed")
    def test_each_kind_of_package_is_tried_with_pnpm(self):
        self.settings('client = "pnpm"\n')
        self.check_all_kinds()
        self.assertIn("FAILED library@9.9.9: ", self.broken_registry("library", "9.9.9"))

    # @mara verifies REQ-NPM-ASK
    # @mara verifies REQ-NPM-CLIENT
    # @mara verifies REQ-NPM-PUBLISH
    @unittest.skipUnless(shutil.which("pnpm"), "pnpm is not installed")
    def test_pnpm_publishes_from_a_workflow(self):
        self.settings('client = "pnpm"\n')
        # Only Trusted Publishing may give a login.
        (self.folder / "home/.npmrc").write_text("")
        self.environment = {name: value for name, value in self.environment.items() if not name.endswith("_authToken")}
        self.environment.update(self.registry.workflow())
        self.put_library("library", "")
        (self.folder / "tarballs").mkdir()
        content = json.dumps({"name": "library", "version": "1.2.4"}).encode()
        with tarfile.open(self.folder / "tarballs/a.tgz", "w:gz") as tar:
            entry = tarfile.TarInfo("package/package.json")
            entry.size = len(content)
            tar.addfile(entry, io.BytesIO(content))
        for words, exchanged, shown in (
            (("check", "library"), [], ""),
            (("publish", "1.2.4", self.folder / "tarballs"), ["library"], "published library@1.2.4 as latest\n"),
            (("verify", "1.2.3", "library"), [], "ok library@1.2.3: Node can import it\n"),
        ):
            with self.subTest(words[0]):
                self.registry.exchanged.clear()
                ran = subprocess.run([os.environ["DEV_NPM"], *words], cwd=self.folder / "repository", env=self.environment, capture_output=True, text=True, timeout=60)
                self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
                self.assertTrue(ran.stdout.endswith(shown), ran.stdout)
                self.assertEqual(self.registry.exchanged, exchanged)
        self.assertIn("1.2.4", self.registry.manifests["library"])

    # @mara verifies REQ-NPM-CLIENT
    @unittest.skipUnless(shutil.which("pnpm"), "pnpm is not installed")
    def test_pnpm_uses_binary_on_path_not_package_manager(self):
        self.settings('client = "pnpm"\n')
        repo = self.folder / "repository"
        (repo / "package.json").write_text(json.dumps({"name": "repo", "version": "0.0.0", "packageManager": "pnpm@12.2.0"}))
        (repo / "pnpm-workspace.yaml").write_text("pmOnFail: error\n")
        (self.folder / "home/.npmrc").write_text("")
        isolated = self.folder / "isolated"
        isolated.mkdir()
        (isolated / "home").mkdir()
        env = {
            **{name: value for name, value in self.environment.items() if not name.endswith("_authToken")},
            **self.registry.workflow(),
            "HOME": str(isolated / "home"),
            "XDG_DATA_HOME": str(isolated / "data"),
            "XDG_CACHE_HOME": str(isolated / "cache"),
            "XDG_CONFIG_HOME": str(isolated / "config"),
            "XDG_STATE_HOME": str(isolated / "state"),
            "COREPACK_ENABLE_PROJECT_SPEC": "1",
            "COREPACK_ENABLE_AUTO_PIN": "1",
        }
        self.put_library("library", "")
        (self.folder / "tarballs").mkdir()
        content = json.dumps({"name": "library", "version": "1.2.4"}).encode()
        with tarfile.open(self.folder / "tarballs/a.tgz", "w:gz") as tar:
            entry = tarfile.TarInfo("package/package.json")
            entry.size = len(content)
            tar.addfile(entry, io.BytesIO(content))
        for words in (("check", "library"), ("publish", "1.2.4", self.folder / "tarballs"), ("verify", "1.2.3", "library")):
            with self.subTest(words[0]):
                ran = subprocess.run([os.environ["DEV_NPM"], *words], cwd=repo, env=env, capture_output=True, text=True, timeout=60)
                self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
                self.assertFalse((repo / "pnpm-lock.yaml").exists(), f"{words[0]} wrote pnpm-lock.yaml")
                self.assertFalse((isolated / "data/pnpm/package-manager-store").exists(), f"{words[0]} downloaded another pnpm")

    def broken_registry(self, name, version):
        self.registry.broken = True
        return self.verify(version, name, status=1)[1]

    def check_failures(self, *messages):
        """Verifies the packages in the registry, of which only the last one works."""
        *names, good = self.registry.manifests
        out, err = self.verify("1.2.3", *names, good, status=1)
        # The others are still checked.
        self.assertEqual(out, f"ok {good}@1.2.3: Node can import it\n")
        for message in messages:
            self.assertIn(message, err)
        self.assertTrue(err.endswith(f"dev-npm: {len(names)} of {len(names) + 1} packages failed: {' '.join(f'{name}@1.2.3' for name in names)}\n"), err)

    # These are two tests, because npm needs a while for each package on a slow machine.
    # @mara verifies REQ-NPM-VERIFY
    def test_every_failure_of_a_command_is_named(self):
        self.registry.put("wrong", "1.2.3", files={"a": prints("wrong 1.2.30")}, bin={"wrong": "a"})
        self.registry.put("silent", "1.2.3", files={"a": "#!/bin/sh\n"}, bin={"silent": "a"})
        self.registry.put("fails", "1.2.3", files={"a": prints("1.2.3") + "echo reason >&2\nexit 3\n"}, bin={"fine": "b", "fails": "a"}, inside={"bin": {"fails": "a"}})
        self.put_library("good", "")
        self.check_failures(
            "FAILED wrong@1.2.3: wrong --version does not print 1.2.3, but:\nwrong 1.2.30\n",
            "FAILED silent@1.2.3: silent --version does not print 1.2.3. It wrote nothing.\n",
            "FAILED fails@1.2.3: fails --version ended with status 3:\n1.2.3\nreason\n",
        )

    # @mara verifies REQ-NPM-VERIFY
    def test_every_failure_of_an_installation_is_named(self):
        self.registry.put("newer", "1.2.3", inside={"version": "1.2.4"})
        self.put_library("library", "throw new Error('no luck')")
        self.registry.put("script", "1.2.3", scripts={"postinstall": "echo script broke; exit 4"})
        self.put_library("good", "")
        self.check_failures(
            'FAILED newer@1.2.3: the installed package.json has the version "1.2.4".\n',
            "FAILED library@1.2.3: node ended with status 1:\n",
            "Error: no luck",
            "FAILED script@1.2.3: npm rebuild ended with status 4:\n",
            "script broke",
        )

    # @mara verifies REQ-NPM-VERIFY
    def test_refusal_of_the_registry_is_reported(self):
        self.put_library("library", "")
        self.assertIn("FAILED library@1.2.3: Cannot read library on npm: it answered with 403.\n", self.broken_registry("library", "1.2.3"))
        self.assertEqual(len(self.registry.asked), 2)

    # @mara verifies REQ-NPM-VERIFY
    def test_version_that_appears_late_is_waited_for(self):
        self.registry.put("late", "1.0.0")
        self.registry.put("part", "1.2.3", files={"a": prints("part 1.2.3")}, hidden=[True])
        self.registry.put("late", "1.2.3", files={"a": prints("late v1.2.3")}, bin={"late": "a"}, optionalDependencies={"part": "1.2.3"}, hidden=[True])
        out, _ = self.verify("1.2.3", "late")
        self.assertEqual(out, "waiting until npm shows late@1.2.3\nwaiting until npm shows part@1.2.3\nok late@1.2.3: late --version printed the version\n")

    # @mara verifies REQ-NPM-VERIFY
    def test_version_that_npm_hides_again_is_no_failure(self):
        # npm asks twice, then leaves out the optional package without a word, and the command does not work.
        self.registry.put("part", "1.2.3", hidden=[False, True, True])
        self.registry.put("tool", "1.2.3", files={"a": '#!/bin/sh\n[ -d "${0%/*}/../part" ] || exit 5\necho 1.2.3\n'}, bin={"tool": "a"}, optionalDependencies={"part": "1.2.3"})
        # And here the install fails.
        self.registry.put("needed", "1.2.3", hidden=[False, True, True])
        self.registry.put("other", "1.2.3", files={"a": prints("1.2.3")}, bin={"other": "a"}, dependencies={"needed": "1.2.3"})
        out, err = self.verify("1.2.3", "tool", "other")
        self.assertEqual(out, "ok tool@1.2.3: tool --version printed the version\nok other@1.2.3: other --version printed the version\n")
        self.assertEqual(len(err.splitlines()), 2, err)
        self.assertIn("tool@1.2.3 failed and is tried once more: tool --version ended with status 5", err)

    # @mara verifies REQ-NPM-VERIFY
    def test_dev_toml_names_the_packages(self):
        self.assertIn("dev.toml names no package.", self.verify("1.2.3", status=1)[1])
        self.settings('[[extension.npm.package]]\nname = "@me/tool"\nplatforms = ["linux-x64"]\n[[extension.npm.package]]\nname = "library"\n')
        self.put_tool()
        self.put_library("library", "")
        self.assertEqual([line.split(":")[0] for line in self.verify("1.2.3")[0].splitlines()], ["ok @me/tool@1.2.3", "ok library@1.2.3"])
        for words, message in (((), "verify needs VERSION."), (("1.2",), "Not a version: 1.2"), (("1.2.3", "a/b"), "Not the name of a package: a/b"), (("1.2.3", "--dry-run"), "verify has no --dry-run.")):
            self.assertIn(message, self.verify(*words, status=2)[1])

    # @mara verifies REQ-NPM-VERIFY
    def test_signal_ends_it_and_removes_the_folder(self):
        self.registry.put("hangs", "1.2.3", files={"a": HANGS}, bin={"hangs": "a"})
        # The second one hangs in its install script, so while npm runs.
        self.registry.put("installs", "1.2.3", files={"a.sh": HANGS}, scripts={"postinstall": "./a.sh"})
        # The last one is done and only its rest is being stopped. Nothing follows that would notice the signal.
        self.registry.put("leaves", "1.2.3", files={"a": LEAVES}, bin={"leaves": "a"})
        held = self.folder / "held"
        for name, number, status in (("hangs", signal.SIGTERM, 128 + signal.SIGTERM), ("installs", signal.SIGINT, -signal.SIGINT), ("leaves", signal.SIGTERM, 128 + signal.SIGTERM)):
            with self.subTest(name):
                held.unlink(missing_ok=True)
                process = self.start("1.2.3", name, *([] if name == "leaves" else ["never"]))
                self.addCleanup(process.communicate)
                self.addCleanup(process.kill)
                end = time.monotonic() + 30
                while not (held.exists() and held.read_text().endswith("\n")):
                    self.assertLess(time.monotonic(), end)
                    time.sleep(0.01)
                self.assertEqual(len(self.temporary()), 1)
                if number == signal.SIGINT:
                    # As a terminal does it.
                    os.killpg(process.pid, number)
                else:
                    process.send_signal(number)
                self.assertEqual(process.wait(timeout=20), status)
                self.assertFalse(alive(int(held.read_text())))
                self.assert_nothing_is_left()
                self.assertNotIn("never", self.registry.asked)


if __name__ == "__main__":
    unittest.main()
