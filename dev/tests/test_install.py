"""Checks how `dev` is installed."""
import os
import pathlib
import shutil
import subprocess

from support import DevTest

SCRIPTS = pathlib.Path(__file__).resolve().parents[2] / "scripts"
INSTALL = SCRIPTS / "install.sh"


class Install(DevTest):
    def install(self, directory="bin", **options):
        return subprocess.run([INSTALL, directory], capture_output=True, text=True, **options)

    # @mara verifies ADR-BLOOD-BINARY
    # @mara verifies ADR-ONE-INSTALLED-VERSION
    def test_install_replaces_the_binary_and_needs_no_blood(self):
        self.repository(self.dir.name, "format = 1\n[task]\nhello = '/bin/echo hello'\nwait = '/bin/sleep 30'\n")
        installed = pathlib.Path("bin/dev").absolute()
        for _ in range(2):
            ran = self.install()
            self.assertEqual(ran.returncode, 0, ran.stderr)
            alone = {"PATH": "/nowhere"}
            self.assertRegex(subprocess.check_output([installed, "--version"], env=alone, text=True), r"^dev \d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?\n$")
            self.assertEqual(subprocess.check_output([installed, "hello"], env=alone, text=True), "hello\n")
            # The second time, an old `dev` still runs.
            running = subprocess.Popen([installed, "wait"], start_new_session=True)
            self.addCleanup(running.wait)
            self.addCleanup(running.terminate)

        # A directory with that name is not `dev`, and stays as it is.
        pathlib.Path("occupied/dev").mkdir(parents=True)
        ran = self.install("occupied")
        self.assertNotEqual(ran.returncode, 0)
        self.assertNotIn("installed", ran.stdout)
        self.assertEqual((os.listdir("occupied"), os.listdir("occupied/dev")), (["dev"], []))

        # A failed build leaves the old one in place, and nothing else.
        before = installed.read_bytes()
        broken = pathlib.Path(".blood/bin/blood")
        broken.parent.mkdir(parents=True)
        broken.write_text("#!/bin/sh\nexit 1\n")
        broken.chmod(0o755)
        self.assertNotEqual(self.install(env={**os.environ, "HOME": os.getcwd()}).returncode, 0)
        self.assertEqual((os.listdir("bin"), installed.read_bytes()), (["dev"], before))

    def test_version_script_reads_and_writes_the_version(self):
        folder = pathlib.Path(self.dir.name) / "source"
        shutil.copytree(SCRIPTS, folder / "scripts")
        (folder / "dev").mkdir()
        file = folder / "dev/help.blood"
        shutil.copy(SCRIPTS.parent / "dev/help.blood", file)

        def version(*words):
            return subprocess.run([folder / "scripts/version.sh", *words], capture_output=True, text=True)

        old = version().stdout.strip()
        self.assertEqual(f"dev {old}\n", subprocess.check_output([self.dev, "--version"], text=True))
        before = file.read_text()
        for new in ("9.10.11", "10.0.0-rc.1"):
            self.assertEqual((version(new).returncode, version().stdout), (0, f"{new}\n"))
            self.assertEqual(file.read_text().replace(f'"{new}"', f'"{old}"'), before)
        self.assertEqual((version("1.2").returncode, version().stdout), (2, "10.0.0-rc.1\n"))
        file.write_text("")
        self.assertEqual((version().returncode, version().stdout), (1, ""))

    def test_scripts_run_in_their_own_repository(self):
        """CDPATH must not lead `cd` elsewhere. test_npm.py checks the scripts for npm."""
        folder = pathlib.Path(self.dir.name).resolve()
        repository, elsewhere, tools = folder / "repository", folder / "elsewhere", folder / ".blood/bin"
        shutil.copytree(SCRIPTS, repository / "scripts")
        (elsewhere / "scripts").mkdir(parents=True)
        tools.mkdir(parents=True)
        # The first program that a script calls writes down where it runs, and ends the script.
        for name in ("blood", "zban"):
            (tools / name).write_text(f"#!/bin/sh\npwd -P >'{folder}/place'\nexit 1\n")
            (tools / name).chmod(0o755)
        environment = {**os.environ, "HOME": str(folder), "PATH": f"{tools}:{os.environ['PATH']}", "CDPATH": str(elsewhere)}
        for name, *words in (["build", folder / "out"], ["install", folder / "out"], ["check"], ["check-assumptions"], ["test"]):
            with self.subTest(name):
                (folder / "place").write_text("nowhere")
                ran = subprocess.run([f"scripts/{name}.sh", *words], cwd=repository, env=environment, capture_output=True, text=True, timeout=30)
                self.assertNotEqual(ran.returncode, 0)
                self.assertEqual((folder / "place").read_text(), f"{repository}\n", ran.stderr)
