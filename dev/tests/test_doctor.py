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


class Limits(DevTest):
    def setUp(self):
        self.root = os.path.join(os.path.realpath(self.dir.name), self.id().rsplit(".", 1)[1])
        self.repository(self.root, "format = 1\n")
        self.home = {"HOME": os.path.join(self.root, "home"), "PATH": "/usr/bin:/bin"}
        self.file = pathlib.Path(self.home["HOME"], ".config/dev/config.toml")

    def doctor(self, settings=None, **variables):
        if settings is not None:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            self.file.write_text(settings)
        ran = self.call("doctor", env={**self.home, **variables})
        return ran.returncode, ran.stdout, ran.stderr

    # @mara verifies REQ-LIMITS-SUGGESTED
    def test_suggested_file_works_as_it_is(self):
        status, shown, said = self.doctor()
        self.assertEqual((status, said), (0, ""))
        valid, about, file = shown.split("\n\n", 2)
        self.assertEqual(valid, "dev.toml is valid")
        self.assertIn(str(self.file), about)
        self.assertIn("turns the queue on", about)
        lines = [line for line in file.splitlines() if line and not line.startswith("#")]
        self.assertEqual([line.split(" = ")[0] for line in lines], ["slots", "memory_high", "memory_max", "[project.default]", "memory_high"])
        # It is only printed.
        self.assertFalse(os.path.exists(self.home["HOME"]))
        # The printed file is valid and has no limit that is too high.
        self.assertEqual(self.doctor(file), (0, "dev.toml is valid\n", ""))

    # @mara verifies REQ-LIMITS-SUGGESTED
    def test_path_of_the_suggestion(self):
        config = os.path.join(self.root, "config")
        shown = self.doctor(XDG_CONFIG_HOME=config)[1]
        self.assertIn(f"{config}/dev/config.toml", shown)
        self.assertFalse(os.path.exists(config))
        self.assertIn(str(self.file), self.doctor(XDG_CONFIG_HOME="config")[1])
        self.assertEqual(self.doctor(HOME="")[1], "dev.toml is valid\n")

    # @mara verifies REQ-LIMITS-SUGGESTED
    def test_suggestion_does_not_hide_a_missing_program(self):
        pathlib.Path("dev.toml").write_text('format = 1\n[doctor]\nprograms = ["no-such-program"]\n')
        status, shown, said = self.doctor()
        self.assertEqual((status, said), (1, "dev: cannot find the program no-such-program\n"))
        self.assertNotIn("dev.toml is valid", shown)
        self.assertIn("slots = ", shown)

    # @mara verifies REQ-LIMITS-CHECKED
    def test_limits_that_are_too_high(self):
        status, shown, said = self.doctor('slots = 1000000\nmemory_high = "900000G"\nmemory_max = "800000G"\n[project.site]\nmemory_high = "700000G"\n')
        self.assertEqual((status, shown), (0, "dev.toml is valid\n"))
        lines = said.splitlines()
        self.assertEqual(len(lines), 4)
        for line, start, better in zip(lines, ("slots is 1000000,", 'memory_high is "900000G",', 'memory_max is "800000G",', 'in [project.site], memory_high is "700000G",'), (r"slots = \d+", *[rf'{key} = "\d+M"' for key in ("memory_high", "memory_max", "memory_high")])):
            with self.subTest(line):
                self.assertTrue(line.startswith(f"dev: {self.file}: {start} but "))
                self.assertRegex(line, rf" Write {better}\.$")

    # @mara verifies REQ-LIMITS-SUGGESTED
    def test_broken_file_gets_no_suggestion(self):
        self.assertEqual(self.doctor("slots = 0\n")[:2], (1, ""))
