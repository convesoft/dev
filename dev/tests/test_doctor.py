"""Checks `dev doctor` with programs that write a file if they start."""
import os
import pathlib
import subprocess

from support import DevTest


class Doctor(DevTest):
    def setUp(self):
        self.root = os.path.join(os.path.realpath(self.dir.name), "repository")
        self.repository(self.root, "format = 1\n")
        for name in ("tools/shared", "outer/own", "scripts/here"):
            file = pathlib.Path(self.root, name)
            file.parent.mkdir(exist_ok=True)
            file.write_text(f"#!/bin/sh\n: >'{self.root}/started'\n")
            file.chmod(0o755)
        pathlib.Path("scripts/closed").write_text("")
        os.makedirs("sub/deep", exist_ok=True)

    def doctor(self, text, *words, cwd="."):
        """How `dev doctor` ended for `text`, with only `outer` on the PATH of `dev`. No program may start."""
        pathlib.Path("dev.toml").write_text("format = 1\n" + text)
        ran = self.call("doctor", *words, cwd=cwd, env={"PATH": os.path.join(self.root, "outer")})
        self.assertFalse(os.path.exists("started"))
        return ran.returncode, ran.stdout, ran.stderr

    # @mara verifies REQ-DOCTOR
    def test_every_program_is_there(self):
        for cwd in (".", "sub/deep"):
            with self.subTest(cwd):
                status, shown, said = self.doctor('[doctor]\nprograms = ["own", "scripts/here", "./scripts/here", "/bin/sh"]\n', cwd=cwd)
                self.assertEqual((status, said), (0, ""))
                self.assertIn("every program", shown)

    # @mara verifies REQ-DOCTOR
    def test_names_every_missing_program(self):
        status, shown, said = self.doctor('[doctor]\nprograms = ["gone", "own", "here", "scripts/closed", "scripts/gone"]\n')
        self.assertEqual((status, shown), (1, ""))
        self.assertEqual(said.splitlines(), [f"dev: cannot find the program {name}" for name in ("gone", "here", "scripts/closed", "scripts/gone")])
        # The programs do show a start, also without a PATH.
        subprocess.run(["outer/own"], env={}, check=True)
        self.assertTrue(os.path.exists("started"))
        os.remove("started")

    # @mara verifies REQ-DOCTOR
    def test_looks_on_the_shared_path(self):
        for path in (f"{self.root}/tools", "tools"):
            with self.subTest(path):
                text = f'[env]\nPATH = "{path}"\n[task]\nshared = "shared"\n[doctor]\nprograms = '
                self.assertEqual(self.doctor(text + '["shared"]\n', cwd="sub/deep")[0], 0)
                self.assertEqual(self.doctor(text + '["shared", "own"]\n')[::2], (1, "dev: cannot find the program own\n"))

    # @mara verifies REQ-DOCTOR
    def test_path_of_one_task_does_not_count(self):
        text = f'[task.shared]\nrun = "shared"\nenv = {{ PATH = "{self.root}/tools" }}\n[doctor]\nprograms = ["shared"]\n'
        self.assertEqual(self.doctor(text)[::2], (1, "dev: cannot find the program shared\n"))

    # @mara verifies REQ-DOCTOR
    def test_only_validates_without_a_section(self):
        self.assertEqual(self.doctor('[task]\nx = "no-such-program"\n'), (0, "dev.toml is valid\n", ""))

    # @mara verifies REQ-DOCTOR
    def test_wrong_file(self):
        for text, place in (('[doctor]\nprograms = ["gone", ""]\n', "doctor.programs"), ('[doctor]\nother = 1\n', "other"), ('[task]\nx = ""\n', "task.x")):
            with self.subTest(text):
                status, shown, said = self.doctor(text)
                self.assertEqual((status, shown), (2, ""))
                self.assertIn(place, said)
                self.assertNotIn("cannot find", said)

    # @mara verifies REQ-DOCTOR
    def test_takes_no_arguments(self):
        for words in (["own"], ["--variant", "x"], ["--", "own"]):
            with self.subTest(words):
                status, shown, said = self.doctor("", *words)
                self.assertEqual((status, shown), (2, ""))
                self.assertIn("doctor takes no arguments", said)
