"""Checks which programs scripts/build.sh builds again after a change, with the tasks of this repository."""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tomllib

from support import DevTest, commit, git, path_without

ROOT = pathlib.Path(__file__).resolve().parents[2]
PROGRAMS = {"dev": "dev", "npm": "dev-npm", "cargo": "dev-cargo"}

# The real compiler for this machine. Tests need no installed musl, so it builds for the usual target
# of the machine instead, and the log keeps the one that was asked for.
WRAPPER = """#!%(python)s
import json
import os
import sys

words = sys.argv[1:]
if words[:1] in (["build"], ["check"]):
    with open(%(log)r, "a") as out:
        out.write(json.dumps(words) + "\\n")
if words == ["--version"] and "FAKE_VERSION" in os.environ:
    print("blood", os.environ["FAKE_VERSION"])
    sys.exit()
if "--target" in words:
    at = words.index("--target")
    del words[at:at + 2]
    os.environ.pop("BLOOD_CPU", None)
os.execv(%(blood)r, [%(blood)r, *words])
"""

TOOL = """#!/bin/sh
if [ "$*" = --version ] && [ -n "$%(variable)s" ]; then echo "$%(variable)s"; exit; fi
exec "%(real)s" "$@"
"""
# Clang looks beside the C library first, so the runtime of GCC can stand there for any target.
LINKED = ("crt1.o", "crti.o", "crtbeginT.o", "crtend.o", "crtn.o", "libc.a", "libm.a", "libgcc.a", "libgcc_eh.a")

MAIN = """namespace {name}

pub fn main() -> u8 {{
    provide {{ std.sys.Host }} {{
        std.sys.Stdio.write_out("{name} ${{{value}}}\\n") catch {{ std.sys.IoError {{ .. }} => return 1 }}
        0
    }}
}}
"""


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def tasks():
    """The tasks of this repository that build programs, as a `dev.toml` of their own."""
    text = (ROOT / "dev.toml").read_text()
    parts = re.split(r"(?m)^(?=\[)", text)
    kept = [part for part in parts if re.match(r"\[task\.(build|check\.variant\.blood)[.\]]", part)]
    found = tomllib.loads("".join(kept))["task"]
    assert set(found["build"]["variant"]) == set(PROGRAMS) and "blood" in found["check"]["variant"]
    return "format = 1\n" + "".join(kept)


class BloodReuseTest(DevTest):
    def setUp(self):
        base = pathlib.Path(self.dir.name, self._testMethodName).resolve()
        self.repo, self.linked, self.tools, self.musl = (base / name for name in ("repo", "linked", "tools", "musl"))
        self.tools.mkdir(parents=True)
        self.log = base / "blood.log"

        write(self.repo / "dev.toml", tasks())
        write(self.repo / ".gitignore", "/dist/\n.blood/\n")
        (self.repo / "scripts").mkdir()
        for name in ("scripts/build.sh", "LICENSE-APACHE", "LICENSE-MIT"):
            shutil.copy(ROOT / name, self.repo / name)
        version = re.search(r'toolchain: "(.+)"', (ROOT / "workspace.blood").read_text())[1]
        write(self.repo / "workspace.blood",
              f'Workspace {{\n    members: ["dev", "npm", "cargo", "other"]\n    toolchain: "{version}"\n}}\n')
        shutil.copy(ROOT / "package.blood", self.repo)
        write(self.repo / "package.lock", "Lock {\n  deps: []\n}\n")
        for name in (*PROGRAMS, "other"):
            deps = "" if name == "dev" else ', deps: [Dep { name: "dev" }]'
            write(self.repo / name / "package.blood", f'Package {{ name: "{name}", entry: "{name}.main"{deps} }}\n')
            write(self.repo / name / "main.blood", MAIN.format(name=name, value="dev.shared.number()"))
        write(self.repo / "dev/shared.blood", "namespace dev.shared\n\npub fn number() -> u64 { 1 }\n")

        for cpu in ("x86_64", "aarch64"):
            for name in LINKED:
                write(base / "real" / name, "one")
                link = self.musl / f"usr/lib/{cpu}-linux-musl" / name
                link.parent.mkdir(parents=True, exist_ok=True)
                link.symlink_to(base / "real" / name)
        self.copyright = self.musl / "usr/share/doc/musl-dev/copyright"
        write(self.copyright, "the first licence of musl\n")

        # The script puts ~/.blood/bin first on PATH, so the counted compiler stands there.
        home = base / "home"
        real = os.path.abspath(shutil.which("blood"))
        blood = home / ".blood/bin/blood"
        write(blood, WRAPPER % {"python": sys.executable, "log": str(self.log), "blood": real})
        blood.chmod(0o755)
        for name in ("LICENSE", "THIRD-PARTY-NOTICES.md", "UNICODE-LICENSE.txt"):
            write(home / f".blood/toolchains/v{version}" / name, f"{name} of Blood\n")
            write(home / ".blood/toolchains/v9.9.9" / name, f"{name} of Blood\n")
        self.real = base / "real"
        for name, variable in (("clang", "FAKE_CLANG"), ("ld.lld", "FAKE_LINKER")):
            write(self.tools / name, TOOL % {"real": shutil.which(name), "variable": variable})
            (self.tools / name).chmod(0o755)
        os.symlink(self.dev, self.tools / "dev")
        self.extension = [self.tools / "dev-blood", self.tools / "dev-blood.inputs-v1"]
        for link in self.extension:
            os.symlink(os.environ["DEV_BLOOD"], link)

        git("init", "-q", cwd=self.repo)
        commit("feat: fixture", cwd=self.repo)
        git("worktree", "add", "-q", "--detach", str(self.linked), cwd=self.repo)
        self.env = {name: value for name, value in os.environ.items()
                    if name not in ("CI", "DEV_CACHE") and not name.startswith(("BLOOD_", "GITHUB_", "GITLAB_", "GIT_"))}
        self.env.update(HOME=str(home), PATH=f"{self.tools}{os.pathsep}{path_without('dev-blood')}",
                        BLOOD_MUSL_SYSROOT=str(self.musl))

    def build(self, cwd=None, status=0, script=False, **env):
        """The programs that `dev build` builds with Blood, in order."""
        self.log.unlink(missing_ok=True)
        command = ["scripts/build.sh", "dist"] if script else [self.dev, "build"]
        ran = subprocess.run(command, cwd=cwd or self.repo, env={**self.env, **env}, stdin=subprocess.DEVNULL,
                             capture_output=True, text=True, timeout=120)
        self.assertEqual(ran.returncode, status, ran.stdout + ran.stderr)
        self.output = ran.stdout + ran.stderr
        calls = [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []
        self.checks = [words for words in calls if words[0] == "check"]
        return [words[1].removesuffix(".main") for words in calls if words[0] == "build"]

    def programs(self, cwd):
        return {name: (cwd / "dist" / name).read_bytes() for name in PROGRAMS.values()}

    def prints(self, cwd, **numbers):
        for package, program in PROGRAMS.items():
            shown = subprocess.run([cwd / "dist" / program], capture_output=True, text=True, timeout=15)
            self.assertEqual(shown.stdout, f"{package} {numbers.get(package, 1)}\n")

    # @mara verifies REQ-BLOOD-REUSE
    def test_an_edit_builds_only_the_programs_that_contain_it(self):
        self.assertEqual(self.build(), ["dev", "npm", "cargo"])
        self.assertEqual(len(self.checks), 1)
        self.prints(self.repo)
        self.assertEqual(self.build(), [])
        self.assertEqual(self.checks, [])
        self.assertEqual(self.build(self.linked), [])
        self.assertEqual(self.programs(self.linked), self.programs(self.repo))

        for package in ("npm", "cargo"):
            with self.subTest(package):
                write(self.linked / package / "main.blood", MAIN.format(name=package, value="dev.shared.number() + 1"))
                self.assertEqual(self.build(self.linked), [package])
        self.prints(self.linked, npm=2, cargo=2)
        write(self.linked / "other/more.blood", "namespace other.more\n\npub fn more() -> u64 { 1 }\n")
        self.assertEqual(self.build(self.linked), [])
        self.assertEqual(len(self.checks), 1)

        write(self.linked / "dev/shared.blood", "namespace dev.shared\n\npub fn number() -> u64 { 5 }\n")
        self.assertEqual(self.build(self.linked), ["dev", "npm", "cargo"])
        self.prints(self.linked, dev=5, npm=6, cargo=6)
        warm = self.programs(self.linked)
        self.assertEqual(self.build(self.linked, DEV_CACHE="0"), ["dev", "npm", "cargo"])
        self.assertEqual(self.programs(self.linked), warm)
        # The other checkout still has the first version, which the cache keeps too.
        self.assertEqual(self.build(), [])
        self.prints(self.repo)

    # @mara verifies REQ-BLOOD-REUSE
    def test_a_broken_package_fails_the_build_before_any_program_is_reused(self):
        self.build()
        before = self.programs(self.repo)
        write(self.repo / "other/broken.blood", "namespace other.broken\npub fn broken(\n")
        self.assertEqual(self.build(status=1), [])
        self.assertIn("broken.blood", self.output)
        self.assertNotIn("reused pass", self.output)
        self.assertEqual(self.programs(self.repo), before)
        self.assertEqual([path.name for path in (self.repo / "dist").glob(".dev.*")], [])

    # @mara verifies REQ-BLOOD-REUSE
    # @mara verifies REQ-VERIFY-PLAN
    def test_a_build_that_needs_no_whole_check_depends_on_every_package(self):
        # Without the script, the counted compiler must stand first on PATH here.
        self.env["PATH"] = f"{self.env['HOME']}/.blood/bin{os.pathsep}{self.env['PATH']}"
        text = (self.repo / "dev.toml").read_text()
        build = '[verify]\nchecks = [{ task = "build", variant = "npm" }]\n'
        need = '{ task = "check", variant = "blood" }'
        part = '{ task = "check", variant = "part" }'
        self.assertIn(need, text)
        for name, needs, built in (("whole", need, []), ("none", "", ["npm"]), ("one file", part, ["npm"])):
            with self.subTest(name):
                write(self.repo / "dev.toml", text.replace(f"needs = [{need}]", f"needs = [{needs}]") + "\n" + build
                      + '\n[task.check.variant.part]\nextension = "blood"\nargs = ["npm/main.blood"]\n')
                (self.repo / "other/more.blood").unlink(missing_ok=True)
                # A check of one file leaves the same inputs as none, and so the same pass.
                self.assertEqual(self.verify(), [] if name == "one file" else ["npm"])
                self.assertEqual(self.planned(), "reuse")
                self.assertEqual(self.verify(), [])
                write(self.repo / "other/more.blood", f"// {name}\nnamespace other.more\n")
                if name == "whole":
                    self.assertEqual(self.planned(), "later")
                    subprocess.run([self.dev, "check", "--variant", "blood"], cwd=self.repo, env=self.env, capture_output=True, check=True)
                    self.assertEqual(self.planned(), "reuse")
                elif name == "none":
                    self.assertEqual(self.planned(), "run")
                self.assertEqual(self.verify(), built)

    def verify(self):
        """The programs that `dev verify` builds."""
        self.log.unlink(missing_ok=True)
        subprocess.run([self.dev, "verify"], cwd=self.repo, env=self.env, stdin=subprocess.DEVNULL, capture_output=True, check=True, timeout=120)
        calls = [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []
        return [words[1].removesuffix(".main") for words in calls if words[0] == "build"]

    def planned(self):
        """What the plan of `dev verify` says about the build."""
        ran = subprocess.run([self.dev, "verify", "--plan", "--json"], cwd=self.repo, env=self.env, capture_output=True, text=True, check=True, timeout=30)
        return next(step["cache"]["action"] for step in json.loads(ran.stdout)["steps"] if step["task"] == "build")

    # @mara verifies REQ-BLOOD-REUSE
    def test_another_target_compiler_or_c_library_builds_every_program(self):
        self.build()
        everything = list(PROGRAMS)
        fake = self.tools / "uname"
        other = "aarch64" if os.uname().machine == "x86_64" else "x86_64"
        write(fake, f'#!/bin/sh\necho "Linux {other}"\n')
        fake.chmod(0o755)
        self.assertEqual(self.build(), everything)
        self.assertIn(f"{other}-unknown-linux-musl", self.log.read_text())
        self.assertEqual(self.build(), [])
        fake.unlink()
        self.assertEqual(self.build(), [])

        for version in ({"FAKE_VERSION": "9.9.9"}, {"FAKE_CLANG": "99"}, {"FAKE_LINKER": "99"}):
            with self.subTest(version):
                self.assertEqual(self.build(**version), everything)
                self.assertEqual(self.build(**version), [])
        for name in LINKED:
            with self.subTest(name):
                write(self.real / name, "two")
                self.assertEqual(self.build(), everything)
                self.assertEqual(self.build(), [])

    # @mara verifies REQ-BLOOD-REUSE
    def test_a_lost_program_comes_back_and_notices_are_always_written(self):
        self.build()
        before = self.programs(self.repo)
        shutil.rmtree(self.repo / "dist")
        write(self.copyright, "the second licence of musl\n")
        self.assertEqual(self.build(), [])
        self.assertEqual(self.programs(self.repo), before)
        for program in PROGRAMS.values():
            self.assertEqual((self.repo / "dist" / program).stat().st_mode & 0o777, 0o755)
        notices = (self.repo / "dist/THIRD-PARTY-NOTICES.txt").read_text()
        self.assertIn("the second licence of musl", notices)
        self.assertIn("LICENSE of Blood", notices)
        for name in ("LICENSE-APACHE", "LICENSE-MIT"):
            self.assertEqual((self.repo / "dist" / name).read_bytes(), (ROOT / name).read_bytes())

        copies = self.repo / ".git/dev-outputs-v1"
        shutil.rmtree(copies)
        shutil.rmtree(self.repo / "dist")
        self.assertEqual(self.build(), list(PROGRAMS))
        self.assertEqual(self.programs(self.repo), before)

    # @mara verifies REQ-BLOOD-REUSE
    def test_the_script_builds_every_program_itself_without_the_extension(self):
        self.build()
        before = self.programs(self.repo)
        for link in self.extension:
            link.unlink()
        shutil.rmtree(self.repo / "dist")
        for script in (False, True):
            with self.subTest(script=script):
                self.assertEqual(self.build(script=script), list(PROGRAMS))
                self.assertEqual(self.checks, [])
                self.assertEqual(self.programs(self.repo), before)
                self.assertFalse((self.repo / "dist/programs").exists())
