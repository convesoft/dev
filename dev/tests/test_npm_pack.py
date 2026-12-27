"""Checks `dev-npm pack`: what is in the tarballs, what it refuses, and how the packages install and start."""
import json
import os
import pathlib
import resource
import shutil
import signal
import subprocess
import sys
import tarfile
import time
import unittest

from npm_tarball_registry import Registry
from support import git
from test_npm import CLIENT, OTHER, OWN, PROBE, NpmTest, script

TARGETS = {
    "linux-x64": "x86_64-linux-gnu",
    "linux-arm64": "aarch64-linux-gnu",
    "darwin-x64": "x86_64-apple-darwin",
    "darwin-arm64": "arm64-apple-darwin",
    "win32-x64": "x86_64-pc-windows-gnu",
}
NOTICES = 'platform_files = ["dist/{platform}/NOTICES.txt"]\n'

# Stands in for a program to see what a launcher passes on.
SIGNALS = f"""#!{sys.executable} -IS
import os, signal, sys, time
if sys.argv[1] == "status":
    sys.exit(int(sys.argv[2]))
if sys.argv[1] == "die":
    if int(sys.argv[2]) != signal.SIGKILL:
        signal.signal(int(sys.argv[2]), signal.SIG_DFL)
    os.kill(os.getpid(), int(sys.argv[2]))
if sys.argv[1] == "echo":
    print(sys.argv[2:], sys.stdin.read())
    print("error", file=sys.stderr)
    sys.exit()
def got(number, frame):
    # The next signal can arrive during this, and `print` fails if it is called within itself.
    os.write(1, f"got {{signal.Signals(number).name}}\\n".encode())
for number in (signal.SIGHUP, signal.SIGINT, signal.SIGQUIT, signal.SIGUSR1, signal.SIGUSR2):
    signal.signal(number, got)
os.write(1, b"ready\\n")
end = time.time() + 20
while time.time() < end:
    time.sleep(0.05)
"""


class PackTest(NpmTest):
    def setUp(self):
        super().setUp()
        self.publisher = os.environ["DEV_NPM"]
        self.repository = self.folder / "repository"
        self.repository.mkdir()
        self.tarballs = self.repository / "out/npm"
        git("init", "-q", cwd=self.repository)
        git("remote", "add", "origin", "https://user:secret@github.com/me/tool.git", cwd=self.repository)
        self.write("LICENSE-MIT", "MIT")
        self.write("README.md", "the tool")
        self.write("docs/index.md", "page")
        self.write("docs/more/deep.md", "deep page")

    def write(self, path, text):
        file = self.repository / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text if isinstance(text, str) else json.dumps(text))
        return file

    def program(self, platform, version="1.2.3", libc=""):
        """Compiles a static program that prints `version`, and its notices. Without the C library of
        another system, it is only an object file, which has the same header."""
        file = self.repository / f"dist/{platform}{libc}/tool{'.exe' if platform == 'win32-x64' else ''}"
        file.parent.mkdir(parents=True, exist_ok=True)
        (file.parent / "NOTICES.txt").write_text(f"notices {platform}\n")
        code = f'int puts(const char *); int main(void) {{ puts("tool {version}"); return 0; }}'
        options = ["-static"]
        if platform == "win32-x64":
            code = f'const char version[] = "tool {version}"; int start(void) {{ return version[0]; }}'
        if platform != f"linux-{OWN}":
            options = ["-c", f"--target={TARGETS[platform]}"]
        subprocess.run(["clang", *options, "-x", "c", "-", "-o", file], input=code, text=True, check=True)
        if platform == "win32-x64":
            # lld where the static build of this repository has it, or else the linker of GNU.
            linker = ["ld.lld", "-m", "i386pep"] if shutil.which("ld.lld") else ["ld", "-m", "i386pep"]
            file.rename(f"{file}.o")
            subprocess.run([*linker, "-e", "start", "-o", file, f"{file}.o"], check=True)
            os.unlink(f"{file}.o")
        # An artifact of a workflow does not keep the mode.
        file.chmod(0o644)
        return file

    def declare(self, *packages, license='license = "MIT"\n', top=""):
        text = "".join(f"\n[[extension.npm.package]]\n{package}" for package in packages)
        self.write("dev.toml", f"format = 1\n[extension.npm]\n{license}{top}{text}")

    def tool(self, launcher, platforms=(f"linux-{OWN}", f"linux-{OTHER}"), more=""):
        """The settings of a package with a command."""
        kind = f'launcher = "{launcher}"\n' if launcher else ""
        return f'name = "@me/tool"\nprogram = "dist/{{platform}}/tool"\nplatforms = {json.dumps(list(platforms))}\n{kind}{more}'

    def pack(self, version="1.2.3", **options):
        return self.run_script(self.publisher, "pack", version, "out/npm", **{"cwd": self.repository, **options})

    def packed(self, *arguments, **options):
        ran = self.pack(*arguments, **options)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        return self.tarballs

    def pack_tool(self, launcher, more=""):
        for cpu in (OWN, OTHER):
            self.program(f"linux-{cpu}")
        self.declare(self.tool(launcher, more=more))
        return self.packed()

    def read(self, name, version="1.2.3"):
        """The manifest of the package `name`, and the content and mode of each file."""
        file = self.tarballs / f"{name.removeprefix('@').replace('/', '-')}-{version}.tgz"
        with tarfile.open(file) as tar:
            files = {member.name.removeprefix("package/"): (tar.extractfile(member).read(), member.mode) for member in tar}
        return json.loads(files["package.json"][0]), files

    def bytes(self):
        return {file.name: file.read_bytes() for file in self.tarballs.iterdir()}


class Pack(PackTest):
    # @mara verifies REQ-NPM-PACK
    def test_packages_for_every_platform(self):
        systems = {"linux-x64": "Linux on x64", "linux-arm64": "Linux on arm64", "darwin-x64": "macOS on x64", "darwin-arm64": "macOS on arm64", "win32-x64": "Windows on x64"}
        programs = {platform: self.program(platform).read_bytes() for platform in systems}
        self.declare(self.tool("node", systems, 'description = "Does it"\nfiles = ["docs/"]\n' + NOTICES), 'name = "plain"\nfiles = ["docs/index.md"]\n')
        self.packed()
        self.assertEqual(len(self.bytes()), 7)
        about = {"version": "1.2.3", "license": "MIT", "repository": {"type": "git", "url": "git+https://github.com/me/tool.git"}}
        for platform, system in systems.items():
            with self.subTest(platform):
                manifest, files = self.read(f"@me/tool-{platform}")
                os_name, cpu = platform.split("-")
                self.assertEqual(manifest, {**about, "name": f"@me/tool-{platform}", "description": f"The program of @me/tool for {system}. Install @me/tool instead.", "os": [os_name], "cpu": [cpu]})
                program = f"1.2.3/tool{'.exe' if os_name == 'win32' else ''}"
                self.assertEqual({path: mode for path, (_, mode) in files.items()}, {program: 0o755, "LICENSE-MIT": 0o644, "NOTICES.txt": 0o644, "package.json": 0o644})
                self.assertEqual(files[program][0], programs[platform])
                self.assertEqual(files["NOTICES.txt"][0].decode(), f"notices {platform}\n")
        manifest, files = self.read("@me/tool")
        self.assertEqual(manifest, {**about, "name": "@me/tool", "description": "Does it", "bin": {"tool": "tool.cjs"}, "optionalDependencies": {f"@me/tool-{platform}": "1.2.3" for platform in systems}})
        self.assertEqual({path: mode for path, (_, mode) in files.items()}, {"tool.cjs": 0o755, "docs/index.md": 0o644, "docs/more/deep.md": 0o644, "LICENSE-MIT": 0o644, "README.md": 0o644, "package.json": 0o644})
        manifest, files = self.read("plain")
        self.assertEqual(manifest, {**about, "name": "plain"})
        self.assertEqual(set(files), {"docs/index.md", "LICENSE-MIT", "README.md", "package.json"})

    # @mara verifies REQ-NPM-PACK
    def test_same_input_gives_the_same_bytes(self):
        self.pack_tool("shell", NOTICES + 'files = ["docs"]\n')
        before = self.bytes()
        inode = self.tarballs.stat().st_ino
        # Other settings, another umask, other modes and times.
        self.program(f"linux-{OWN}").chmod(0o755)
        settings = {"npm_config_dry_run": "true", "NPM_CONFIG_JSON": "true", "npm_config_pack_destination": "/nowhere", "TAR_OPTIONS": "--exclude=*"}
        self.packed(umask=0o077, env={**self.environment, **settings})
        self.assertEqual(self.bytes(), before)
        self.assertNotEqual(self.tarballs.stat().st_ino, inode, "the tarballs are still the old ones")
        self.assertEqual(os.listdir(self.repository / "out"), ["npm"])

    # @mara verifies REQ-NPM-PACK
    def test_publish_accepts_the_tarballs(self):
        self.pack_tool("direct")
        (self.folder / "bin").mkdir()
        script(self.folder / "bin/npm", CLIENT)
        (self.folder / "packages").write_text("{}")
        environment = {**self.environment, "FAKE": str(self.folder), "PATH": f"{self.folder / 'bin'}:{self.environment['PATH']}"}
        ran = self.run_script(self.publisher, "publish", "1.2.3", "out/npm", cwd=self.repository, env=environment)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertEqual(list(json.loads((self.folder / "packages").read_text()))[-1], "@me/tool@1.2.3")

    def library(self, **fields):
        """A package with its own package.json, which starts the program itself."""
        manifest = {"name": "@me/tool", "version": "0.0.0", "type": "module", "license": "Apache-2.0", "homepage": "https://example.org", "exports": {".": {"types": "./dist/index.d.ts", "default": "./dist/index.js"}}, "files": ["dist"], "dependencies": {"other": "^1.0.0"}, **fields}
        self.write("packages/tool/package.json", {key: value for key, value in manifest.items() if value is not None})
        self.write("packages/tool/dist/index.js", "export default 1\n")
        self.write("packages/tool/dist/index.d.ts", "declare const one: 1; export default one\n")
        self.write("packages/tool/src/index.ts", "export default 1\n")
        self.declare(self.tool("", [f"linux-{OWN}-gnu"], 'from = "packages/tool"\nfiles = ["docs/index.md"]\nplatform_files = ["dist/{platform}/lib/", "extra-{platform}.txt", "docs/more/deep.md"]\n'))

    # @mara verifies REQ-NPM-PACK
    # @mara verifies REQ-NPM-LAUNCHERS
    def test_library_keeps_its_own_package_json(self):
        program = self.program(f"linux-{OWN}", libc="-gnu").read_bytes()
        self.write(f"dist/linux-{OWN}-gnu/lib/second", "").write_bytes(program)
        self.write(f"extra-linux-{OWN}-gnu.txt", "extra")
        self.library()
        self.packed()
        manifest, files = self.read("@me/tool")
        self.assertEqual(manifest, {
            "name": "@me/tool", "version": "1.2.3", "type": "module", "license": "Apache-2.0", "homepage": "https://example.org",
            "exports": {".": {"types": "./dist/index.d.ts", "default": "./dist/index.js"}},
            "files": ["dist", "/docs/index.md", "/LICENSE-MIT", "/README.md"], "dependencies": {"other": "^1.0.0"},
            "repository": {"type": "git", "url": "git+https://github.com/me/tool.git"},
            "optionalDependencies": {f"@me/tool-linux-{OWN}-gnu": "1.2.3"},
        })
        self.assertEqual(set(files), {"dist/index.js", "dist/index.d.ts", "docs/index.md", "LICENSE-MIT", "README.md", "package.json"})
        self.assertEqual(files["README.md"][0], b"the tool")
        manifest, files = self.read(f"@me/tool-linux-{OWN}-gnu")
        self.assertEqual((manifest["libc"], manifest["license"], manifest["homepage"]), (["glibc"], "Apache-2.0", "https://example.org"))
        self.assertIn("with glibc", manifest["description"])
        modes = {path: mode for path, (_, mode) in files.items()}
        self.assertEqual(modes, {"bin/tool": 0o755, "lib/second": 0o755, f"extra-linux-{OWN}-gnu.txt": 0o644, "docs/more/deep.md": 0o644, "LICENSE-MIT": 0o644, "package.json": 0o644})

        # Its own README and licence stay, and a launcher can be added.
        self.write("packages/tool/Readme.md", "the library")
        self.write("packages/tool/LICENSE-MIT", "its own")
        self.library(files=None)
        settings = (self.repository / "dev.toml").read_text()
        self.write("dev.toml", settings.replace('from =', 'launcher = "direct"\nfrom ='))
        self.packed()
        manifest, files = self.read("@me/tool")
        self.assertEqual((manifest["bin"], manifest["scripts"], manifest["os"]), ({"tool": "bin/tool"}, {"postinstall": "sh ./install.sh"}, ["!win32"]))
        self.assertNotIn("files", manifest)
        self.assertEqual((files["Readme.md"][0], files["LICENSE-MIT"][0]), (b"the library", b"its own"))
        self.assertNotIn("README.md", files)
        self.assertIn("src/index.ts", files)

    # @mara verifies REQ-NPM-PACK-CHECKS
    def test_library_that_would_not_work_is_refused(self):
        self.program(f"linux-{OWN}", libc="-gnu")
        self.write(f"dist/linux-{OWN}-gnu/lib/x", "x")
        self.write(f"extra-linux-{OWN}-gnu.txt", "extra")
        cases = [
            ({"private": True}, "@me/tool is private, so npm would refuse it."),
            ({"publishConfig": {"registry": "https://example.org"}}, "in the publishConfig of its package.json"),
            ({"name": "other"}, 'packages/tool/package.json has the name "other", but dev.toml calls the package @me/tool.'),
            ({"dependencies": {"near": "workspace:*"}}, '@me/tool depends on near as "workspace:*" in packages/tool/package.json'),
            ({"exports": "./dist/other.js"}, '@me/tool lacks ./dist/other.js, which "exports" in packages/tool/package.json names.'),
            ({"bin": "dist/cli.js"}, '@me/tool lacks dist/cli.js, which "bin"'),
            ({"files": ["dist", "lib"]}, '@me/tool lacks lib, which "files"'),
            ({"files": ["dist", "lib/**/*.js"]}, '@me/tool has nothing for lib/**/*.js, which "files"'),
            ({"exports": {"./*": "./lib/*.js"}}, '@me/tool has nothing for ./lib/*.js, which "exports"'),
            ({"imports": {"#help": "./dist/help.js"}}, '@me/tool lacks ./dist/help.js, which "imports"'),
            ({"browser": {"./dist/index.js": "./dist/web"}}, '@me/tool lacks ./dist/web, which "browser"'),
            ({"esnext": "dist/next.js"}, '@me/tool lacks dist/next.js, which "esnext"'),
            ({"typesVersions": {"<5.0": {"*": ["ts4/*"]}}}, '@me/tool has nothing for ts4/*, which "typesVersions"'),
            ({"dependencies": {"near": "../near"}}, '@me/tool depends on near as "../near"'),
            ({"dependencies": {"near": "near-1.0.0.tgz"}}, '@me/tool depends on near as "near-1.0.0.tgz"'),
            ({"publishConfig": {"tag": "beta"}}, '@me/tool names the dist-tag "beta" in its package.json'),
        ]
        for fields, message in cases:
            with self.subTest(message):
                self.library(**fields)
                ran = self.pack()
                self.assertEqual(ran.returncode, 1, ran.stderr)
                self.assertIn(message, ran.stderr)
                self.assertFalse(self.tarballs.exists())
        self.write("packages/tool/dist/types/index.d.ts", "")
        for fields in ({"main": "dist/index", "types": "dist/index.d.ts"}, {"main": "./dist", "exports": {"./x/*": "./dist/*.js", "./": "./dist/", "./y": "other", "./package.json": "./package.json"}, "imports": {"#one": "./dist/index.js", "#other": "other", "#folder": "./dist"}, "files": ["dist/@(index|cli).*", "!dist/**/*.map"], "dependencies": {"far": "https://example.org/far-1.0.0.tgz"}, "publishConfig": {"tag": "old"}},
            {"browser": {"./dist/index.js": "./dist/index", "util": False, "fs": "other"}, "unpkg": "dist/index.js", "typesVersions": {"<5.0": {"*": ["ts4/*", "dist/*"], "one": ["dist/index"], "two": ["dist/types/index.js"]}, "*": {}}},
        ):
            with self.subTest(fields):
                self.library(**fields)
                self.packed()
                shutil.rmtree(self.tarballs)
        shutil.rmtree(self.repository / "packages")
        self.assertIn("packages/tool/package.json is missing.", self.pack().stderr)

    # @mara verifies REQ-NPM-PACK
    def test_library_in_a_workspace_follows_the_rules_of_the_repository(self):
        self.write("package.json", {"private": True, "workspaces": ["packages/*"]})
        self.write(".npmignore", "private.txt\n")
        self.write(".npmrc", "include-workspace-root=true\n")
        for file in ("package.json", "index.js", "private.txt"):
            self.write(f"packages/library/{file}", {"name": "library", "version": "0.0.0"} if file == "package.json" else "")
        self.declare('name = "library"\nfrom = "packages/library"\n')
        self.packed()
        self.assertEqual(set(self.read("library")[1]), {"index.js", "LICENSE-MIT", "README.md", "package.json"})
        # With this setting, npm lists the files of another package.
        self.write("more/package.json", {"name": "root", "version": "0.0.0", "workspaces": ["example"]})
        self.write("more/example/package.json", {"name": "example", "version": "0.0.0"})
        self.write("more/.npmrc", "workspaces=true\n")
        self.declare('name = "root"\nfrom = "more"\n')
        self.assertIn("npm does not say which files of more it packs.", self.pack().stderr)

    # @mara verifies REQ-NPM-PACK-CHECKS
    def test_tarballs_never_go_into_a_package(self):
        self.write("out/page.md", "page")
        self.write("out/package.json", {"name": "whole", "version": "0.0.0"})
        self.declare('name = "first"\n', 'name = "second"\nfiles = ["out"]\n')
        ran = self.pack()
        self.assertEqual(ran.returncode, 1)
        self.assertIn("/out/npm is in out, which goes into second. Pack into another folder.", ran.stderr)
        self.write("out/npm/input.tgz", "input")
        self.declare('name = "second"\nfiles = ["out/npm/input.tgz"]\n')
        ran = self.pack()
        self.assertEqual(ran.returncode, 1)
        self.assertIn("second would hold out/npm/input.tgz, which is in ", ran.stderr)
        self.assertEqual(os.listdir(self.tarballs), ["input.tgz"])
        os.unlink(self.tarballs / "input.tgz")
        self.declare('name = "whole"\nfrom = "out"\n')
        self.packed()
        before = self.bytes()
        self.packed()
        self.assertEqual(self.bytes(), before)
        self.assertEqual(set(self.read("whole")[1]), {"page.md", "LICENSE-MIT", "README.md", "package.json"})

    def top(self, **fields):
        """A library whose `package.json` is beside `dev.toml`."""
        self.write("package.json", {"name": "@me/library", "version": "0.0.0", "exports": "./dist/index.js", **fields})
        self.write("dist/index.js", "export default 1\n")
        self.write("src/index.ts", "export default 1\n")
        self.declare('name = "@me/library"\nfrom = "."\n')

    def pack_into(self, directory, version="1.2.3"):
        self.tarballs = self.repository / directory
        return self.run_script(self.publisher, "pack", version, directory, cwd=self.repository)

    # @mara verifies REQ-NPM-PACK
    # @mara verifies REQ-NPM-PACK-CHECKS
    def test_library_at_the_top_is_the_same_in_every_run(self):
        common = {"dist/index.js", "LICENSE-MIT", "README.md", "package.json"}
        everything = common | {"src/index.ts", "dev.toml", "docs/index.md", "docs/more/deep.md"}
        for fields, directory, expected in (
            ({"files": ["dist"]}, "dist/npm", common),
            ({"files": ["dist/**"]}, "dist/npm", common),
            ({}, "dist/npm", everything),
            ({}, "out", everything),
        ):
            with self.subTest(fields=fields, directory=directory):
                self.top(**fields)
                ran = self.pack_into(directory)
                self.assertEqual(ran.returncode, 0, ran.stderr)
                before = self.bytes()
                manifest, files = self.read("@me/library")
                self.assertEqual(set(files), expected)
                self.assertEqual(manifest["version"], "1.2.3")
                # The tarball of another version is there, and then one of the same.
                for version in ("1.2.2", "1.2.3", "1.2.3"):
                    ran = self.pack_into(directory, version)
                    self.assertEqual(ran.returncode, 0, ran.stderr)
                self.assertEqual(self.bytes(), before)
                shutil.rmtree(self.tarballs)

    # @mara verifies REQ-NPM-PACK-CHECKS
    def test_library_at_the_top_holds_nothing_of_an_earlier_pack(self):
        self.top()
        self.assertEqual(self.pack_into("old").returncode, 0)
        ran = self.pack_into("out")
        self.assertEqual(ran.returncode, 1)
        self.assertIn("@me/library would hold old/me-library-1.2.3.tgz, a tarball of an earlier pack. Delete it", ran.stderr)
        self.assertFalse(self.tarballs.exists())
        shutil.rmtree(self.repository / "old")
        # A tarball that `pack` did not make is not lost.
        self.write("out/other-1.0.0.tgz", "mine")
        ran = self.pack_into("out")
        self.assertEqual(ran.returncode, 1)
        self.assertIn("@me/library would hold out/other-1.0.0.tgz, which is in ", ran.stderr)
        self.assertEqual(os.listdir(self.tarballs), ["other-1.0.0.tgz"])
        shutil.rmtree(self.tarballs)
        # A killed run leaves its temporary folder.
        self.write(".dev-npm.blood-tmp-1/0/package.json", "{}")
        self.write(".dev-npm.blood-tmp-1/new/me-library-1.2.3.tgz", "old")
        ran = self.pack_into("out")
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertFalse([path for path in self.read("@me/library")[1] if "blood-tmp" in path])
        self.write("package.json", {"private": True})
        self.declare('name = "plain"\nfiles = [".dev-npm.blood-tmp-1/0"]\n')
        ran = self.pack_into("out")
        self.assertEqual(ran.returncode, 1)
        self.assertIn("which is in a temporary folder of an earlier pack. Delete that folder.", ran.stderr)

    # @mara verifies REQ-NPM-PACK-CHECKS
    def test_temporary_folder_of_pack_has_the_name_that_it_leaves_out(self):
        self.top()
        inside = self.repository / "temporary"
        inside.mkdir()
        # The cache of npm is then in the package too.
        self.environment["TMPDIR"] = str(inside)
        fake = self.folder / "seen"
        fake.mkdir()
        script(fake / "npm", f'#!/bin/sh\nls -d {inside}/* {inside}/.d* {self.repository}/.d* >>{fake}/names 2>/dev/null\nexec {shutil.which("npm")} "$@"\n')
        self.environment["PATH"] = f"{fake}:{self.environment['PATH']}"
        ran = self.pack_into("out")
        self.assertEqual(ran.returncode, 0, ran.stderr)
        names = [pathlib.Path(line).name for line in (fake / "names").read_text().splitlines()]
        # The cache for the list, the one for the tarballs, and the folder of the packages.
        self.assertEqual(len({name for name in names if name.startswith(".dev-npm.blood-tmp-")}), 3, names)
        self.assertFalse([path for path in self.read("@me/library")[1] if "blood-tmp" in path])

    # @mara verifies REQ-NPM-PACK
    def test_library_at_the_top_with_workspaces(self):
        self.top(files=["dist"], workspaces=["packages/*"])
        self.write("packages/other/package.json", {"name": "other", "version": "0.0.0"})
        self.write(".npmrc", "include-workspace-root=true\n")
        ran = self.pack_into("dist/npm")
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertEqual(set(self.read("@me/library")[1]), {"dist/index.js", "LICENSE-MIT", "README.md", "package.json"})
        before = self.bytes()
        for settings in ("workspaces=true\n", "workspace=other\n", "workspaces=true\ninclude-workspace-root=true\n"):
            with self.subTest(settings):
                self.write(".npmrc", settings)
                ran = self.pack_into("dist/npm")
                self.assertEqual(ran.returncode, 1)
                self.assertIn("npm does not say which files of the folder of dev.toml it packs. If a file .npmrc sets", ran.stderr)
                self.assertEqual(self.bytes(), before)

    # @mara verifies REQ-NPM-PACK
    # @mara verifies REQ-NPM-PACK-CHECKS
    def test_library_at_the_top_can_have_a_program(self):
        self.program(f"linux-{OWN}")
        self.top(files=["dist/index.js"])
        settings = self.tool("shell", [f"linux-{OWN}"], 'from = "."\nfiles = ["docs"]\n').replace("@me/tool", "@me/library")
        self.declare(settings)
        ran = self.pack_into("dist/npm")
        self.assertEqual(ran.returncode, 0, ran.stderr)
        manifest, files = self.read("@me/library")
        self.assertEqual(set(files), {"dist/index.js", "docs/index.md", "docs/more/deep.md", "tool.sh", "LICENSE-MIT", "README.md", "package.json"})
        self.assertEqual((manifest["bin"], manifest["optionalDependencies"]), ({"tool": "tool.sh"}, {f"@me/library-linux-{OWN}": "1.2.3"}))
        self.top(exports="./dist/other.js")
        self.declare(settings)
        self.assertIn('@me/library lacks ./dist/other.js, which "exports" in package.json names.', self.pack_into("dist/npm").stderr)
        # Only `from` can lead to the folder itself, also through a link.
        (self.repository / "self").symlink_to(".")
        for key in ('from = "self"', 'files = ["self"]'):
            self.declare(f'name = "@me/library"\n{key}\n')
            self.assertIn("self leads out of ", self.pack_into("dist/npm").stderr)

    # @mara verifies REQ-NPM-PACK-CHECKS
    def test_folder_behind_a_link_is_the_one_that_the_system_means(self):
        self.declare('name = "plain"\n')
        (self.repository / "build/v1").mkdir(parents=True)
        (self.repository / "current").symlink_to("build/v1")
        self.write("release/old.tgz", "old")
        ran = self.run_script(self.publisher, "pack", "1.2.3", "current/../release", cwd=self.repository)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertEqual(os.listdir(self.repository / "release"), ["old.tgz"])
        self.assertEqual(os.listdir(self.repository / "build/release"), ["plain-1.2.3.tgz"])

    # @mara verifies REQ-NPM-PACK-CHECKS
    def test_wrong_input_leaves_the_old_tarballs(self):
        self.pack_tool("shell")
        before = self.bytes()

        def refuses(message, *settings, version="1.2.3"):
            with self.subTest(message):
                if settings:
                    self.declare(*settings)
                ran = self.pack(version)
                self.assertEqual((ran.returncode, ran.stdout), (1, ""), ran.stderr)
                self.assertIn(message, ran.stderr)
                self.assertNotIn("secret", ran.stderr)
                self.assertEqual(self.bytes(), before)
                self.assertEqual(os.listdir(self.repository / "out"), ["npm"])

        own, other = f"dist/linux-{OWN}/tool", f"dist/linux-{OTHER}/tool"
        refuses(f"{own} does not have the version 1.2.4. With --version, it prints: tool 1.2.3", version="1.2.4")
        for stale in ("1.2.2", "1.2.3-rc.1"):
            self.program(f"linux-{OTHER}", stale)
            refuses(f"{other} does not have the version 1.2.3. This machine cannot start it")
        self.program(f"linux-{OWN}", "1.2.3-rc.1")
        refuses(f"{own} does not have the version 1.2.3. With --version, it prints: tool 1.2.3-rc.1")
        self.program(f"linux-{OWN}")
        shutil.copy(self.repository / own, self.repository / other)
        refuses(f"{other} is not a program for linux-{OTHER}, but for linux-{OWN}.")
        self.write(other, "text")
        refuses(f"{other} is not a program for linux-{OTHER}, but for nothing that dev-npm knows.")
        os.unlink(self.repository / other)
        refuses(f"{other} is missing.")
        program = self.program(f"linux-{OTHER}")
        shutil.copy(program, self.repository / f"dist/linux-{OWN}/second")
        shutil.copy(program, self.repository / f"dist/linux-{OTHER}/second")
        refuses(f"dist/linux-{OWN}/second is not for linux-{OWN}, but for linux-{OTHER}.", self.tool("shell", more='platform_files = ["dist/{platform}/second"]\n'))

        refuses("dist/linux-x64/NOTES is missing.", self.tool("shell", ["linux-x64", "linux-arm64"], 'platform_files = ["dist/{platform}/NOTES"]\n'))
        refuses("man is missing.", self.tool("shell", more='files = ["man"]\n'))
        self.write("tool.sh", "")
        refuses("@me/tool would hold two files as tool.sh.", self.tool("shell", more='files = ["tool.sh"]\n'))
        (self.repository / "empty").mkdir()
        refuses("empty is an empty folder.", self.tool("shell", more='files = ["empty"]\n'))
        (self.repository / "docs/link.md").symlink_to("index.md")
        refuses("docs/link.md is a link, and npm packs none.", self.tool("shell", more='files = ["docs"]\n'))
        os.unlink(self.repository / "docs/link.md")
        # npm leaves this out without a word.
        self.write("docs/page.orig", "")
        refuses("docs/page.orig is missing from the tarball of @me/tool", self.tool("shell", more='files = ["docs"]\n'))
        (self.folder / "outside").write_text("")
        (self.repository / "outside").symlink_to(self.folder / "outside")
        refuses("outside leads out of", self.tool("shell", more='files = ["outside"]\n'))
        refuses("@me/tool has platforms, but no program.", 'name = "@me/tool"\nplatforms = ["linux-x64"]\n')
        self.write("dev.toml", "format = 1\n")
        refuses("dev.toml names no package.")

        self.declare(self.tool("shell"))
        for name, message in (("README.md", "README.md is missing."), ("LICENSE-MIT", "has no file LICENSE")):
            (self.repository / name).rename(self.folder / name)
            refuses(message)
            (self.folder / name).rename(self.repository / name)
        idle = self.folder / "idle"
        idle.mkdir()
        script(idle / "npm", "#!/bin/sh\n")
        self.environment["PATH"], usual = f"{idle}:{self.environment['PATH']}", self.environment["PATH"]
        refuses("has no *.tgz")
        self.environment["PATH"] = usual
        self.packed()
        self.assertEqual(self.bytes(), before)

        # Nothing else in the folder may get lost.
        self.write("out/npm/notes.txt", "mine")
        before = self.bytes()
        refuses("holds notes.txt, but pack replaces the whole folder.")

    # @mara verifies REQ-NPM-PACK-CHECKS
    def test_program_that_fails_is_refused(self):
        self.program(f"linux-{OWN}")
        code = 'int main(void) { return 3; }'
        subprocess.run(["clang", "-static", "-x", "c", "-", "-o", self.repository / f"dist/linux-{OWN}/tool"], input=code, text=True, check=True)
        self.declare(self.tool("shell", [f"linux-{OWN}"]))
        ran = self.pack()
        self.assertEqual(ran.returncode, 1)
        self.assertIn("must print its version with --version, but fails with the status 3.", ran.stderr)

    # @mara verifies REQ-NPM-PACK-CHECKS
    def test_program_that_cannot_start_is_refused(self):
        code = 'int puts(const char *); int main(void) { puts("tool 1.2.3"); return 0; }'
        for options, platform, message in (
            (["-c"], f"linux-{OWN}", "is not a finished program, but an object file."),
            ([], f"linux-{OWN}-musl", f"because it needs the C library of linux-{OWN}-gnu."),
        ):
            with self.subTest(platform):
                file = self.write(f"dist/{platform}/tool", "")
                subprocess.run(["clang", *options, "-x", "c", "-", "-o", file], input=code, text=True, check=True)
                self.declare(self.tool("shell", [platform]))
                ran = self.pack()
                self.assertEqual(ran.returncode, 1)
                self.assertIn(message, ran.stderr)
        # The same holds for a second program.
        shutil.move(file, file.with_name("second"))
        self.program(f"linux-{OWN}", libc="-musl")
        self.declare(self.tool("shell", [platform], 'platform_files = ["dist/{platform}/second"]\n'))
        self.assertIn(f"second is not a program for {platform}, {message}", self.pack().stderr)


class LaunchTest(PackTest):
    def setUp(self):
        super().setUp()
        self.own = f"@me/tool-linux-{OWN}"

    def install(self, *names, prefix="prefix", options=()):
        """Installs the tarballs of `names` like `npm install -g`, without a network. Returns the command."""
        files = [self.tarballs / f"{name.removeprefix('@').replace('/', '-')}-1.2.3.tgz" for name in names]
        ran = self.run_script("npm", "install", "-g", "--offline", "--no-audit", "--no-fund", *options, "--prefix", self.folder / prefix, *files)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        return self.folder / prefix / "bin/tool"

    def installed(self, name, prefix="prefix"):
        return self.folder / prefix / "lib/node_modules" / name


class Launch(LaunchTest):
    # @mara verifies REQ-NPM-LAUNCHERS
    # @mara verifies REQ-NPM-TRANSPARENT
    def test_shell_becomes_the_program(self):
        self.pack_tool("shell")
        command = self.install("@me/tool", self.own)
        ran = self.run_script(command, "--version")
        self.assertEqual((ran.returncode, ran.stdout, ran.stderr), (0, "tool 1.2.3\n", ""))
        program = self.installed(self.own) / "1.2.3/tool"
        script(program, PROBE)
        # The launcher uses these names itself.
        names = dict.fromkeys((b"platform", b"names", b"name", b"folder", b"file", b"program"), b"mine")
        environment = {b"PATH": os.environb[b"PATH"], b"PWD": os.getcwdb(), b"SHLVL": b"1", b"BYTES": b"\xff\xfe", **names}

        def prepare():
            for number in (signal.SIGHUP, signal.SIGINT, signal.SIGQUIT):
                signal.signal(number, signal.SIG_IGN)
            resource.setrlimit(resource.RLIMIT_NOFILE, (200, resource.getrlimit(resource.RLIMIT_NOFILE)[1]))

        def seen(file):
            process = subprocess.Popen([file, b"\xff\x01", b"a b", b"", b"*", b"$HOME", b"--"], stdout=subprocess.PIPE, env=environment, preexec_fn=prepare, restore_signals=False, start_new_session=True)
            shown = process.communicate(timeout=20)[0].decode()
            self.assertEqual(shown.split("\n")[0], f"{process.pid} {os.getpid()} {process.pid} {process.pid}")
            return shown.split("\n")[1:]

        self.assertEqual(seen(command), seen(program))

    # @mara verifies REQ-NPM-LAUNCHERS
    # @mara verifies REQ-NPM-MISSING
    def test_missing_program_gets_a_message(self):
        for launcher in ("shell", "node"):
            with self.subTest(launcher):
                self.pack_tool(launcher)
                command = self.install("@me/tool", prefix=launcher)
                # A package of another version does not count.
                other = self.installed(self.own, launcher) / "1.2.2/tool"
                other.parent.mkdir(parents=True)
                script(other, "#!/bin/sh\necho wrong\n")
                ran = self.run_script(command, "--version")
                self.assertEqual((ran.returncode, ran.stdout), (127, ""))
                self.assertEqual(ran.stderr, f"tool: the package {self.own}@1.2.3 is missing. Install it with `npm install -g --include=optional @me/tool`.\n")

        fake = self.folder / "fake"
        fake.mkdir()
        script(fake / "uname", "#!/bin/sh\n[ $1 = -s ] && echo Darwin || echo arm64\n")
        environment = {**self.environment, "PATH": f"{fake}:{self.environment['PATH']}"}
        ran = self.run_script(self.folder / "shell/bin/tool", env=environment)
        self.assertEqual((ran.returncode, ran.stdout), (127, ""))
        self.assertEqual(ran.stderr, f"tool: runs only on linux-{OWN}, linux-{OTHER}, and this is Darwin arm64.\n")
        # Node knows the platform itself.
        self.program("darwin-x64")
        self.declare(self.tool("node", ["darwin-x64"]))
        self.packed()
        ran = self.run_script(self.install("@me/tool", prefix="far"))
        self.assertEqual((ran.returncode, ran.stdout), (127, ""))
        self.assertEqual(ran.stderr, f"tool: runs only on darwin-x64, and this is linux-{OWN}.\n")

    # @mara verifies REQ-NPM-LAUNCHERS
    def test_shell_finds_the_program_for_macos_and_each_c_library(self):
        """`uname` stands in for macOS. The programs only say which package they come from."""
        platforms = ["darwin-x64", "darwin-arm64", f"linux-{OWN}-musl", f"linux-{OWN}-gnu"]
        for platform in platforms[:2]:
            self.program(platform)
        for libc in ("-gnu", "-musl"):
            self.program(f"linux-{OWN}", libc=libc)
        for launcher in ("shell", "node"):
            self.declare(self.tool(launcher, platforms))
            self.packed()
            command = self.install("@me/tool", prefix=launcher)
            for platform in platforms:
                place = self.installed(f"@me/tool-{platform}", launcher) / "1.2.3"
                place.mkdir(parents=True)
                script(place / "tool", f"#!/bin/sh\necho {platform}\n")
            # This machine has glibc.
            self.assertEqual(self.run_script(command).stdout, f"linux-{OWN}-gnu\n")
            shutil.rmtree(self.installed(f"@me/tool-linux-{OWN}-gnu", launcher))
            self.assertEqual(self.run_script(command).stdout, f"linux-{OWN}-musl\n")
        fake = self.folder / "fake"
        fake.mkdir()
        environment = {**self.environment, "PATH": f"{fake}:{self.environment['PATH']}"}
        command = self.folder / "shell/bin/tool"
        for machine, platform, other in (("x86_64", "darwin-x64", "darwin-arm64"), ("arm64", "darwin-arm64", "darwin-x64")):
            script(fake / "uname", f"#!/bin/sh\n[ $1 = -s ] && echo Darwin || echo {machine}\n")
            self.assertEqual(self.run_script(command, env=environment).stdout, f"{platform}\n")
            # The package manager ran on the other processor.
            package = self.installed(f"@me/tool-{platform}", "shell")
            package.rename(self.folder / "away")
            self.assertEqual(self.run_script(command, env=environment).stdout, f"{other}\n")
            (self.folder / "away").rename(package)

    # @mara verifies REQ-NPM-LAUNCHERS
    def test_node_passes_everything_on(self):
        self.pack_tool("node")
        command = self.install("@me/tool", self.own)
        ran = self.run_script(command, "--version")
        self.assertEqual((ran.returncode, ran.stdout, ran.stderr), (0, "tool 1.2.3\n", ""))
        script(self.installed(self.own) / "1.2.3/tool", SIGNALS)
        ran = self.run_script(command, "echo", "a b", "", "*", "--", input="typed")
        self.assertEqual((ran.returncode, ran.stdout, ran.stderr), (0, "['a b', '', '*', '--'] typed\n", "error\n"))
        for status in (0, 3, 255):
            self.assertEqual(self.run_script(command, "status", str(status)).returncode, status)
        for number in (signal.SIGTERM, signal.SIGINT, signal.SIGKILL):
            self.assertEqual(self.run_script(command, "die", str(int(number))).returncode, -number)
        # Node ignores this one itself.
        self.assertEqual(self.run_script(command, "die", str(int(signal.SIGPIPE))).returncode, 128 + signal.SIGPIPE)

        process = subprocess.Popen([command, "wait"], env=self.environment, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        self.assertEqual(process.stdout.readline(), "ready\n")
        for number in (signal.SIGHUP, signal.SIGINT, signal.SIGQUIT, signal.SIGUSR1, signal.SIGUSR2):
            process.send_signal(number)
            self.assertEqual(process.stdout.readline(), f"got {number.name}\n")
        process.terminate()
        self.assertEqual(process.wait(10), -signal.SIGTERM)

    # @mara verifies REQ-NPM-LAUNCHERS
    def test_ctrl_c_arrives_once_through_node(self):
        self.pack_tool("node")
        command = self.install("@me/tool", self.own)
        script(self.installed(self.own) / "1.2.3/tool", f"""#!{sys.executable} -IS
import signal, time
count = 0
def got(*_):
    global count
    count += 1
signal.signal(signal.SIGINT, got)
print("ready", flush=True)
end = time.time() + 1.5
while time.time() < end:
    time.sleep(0.05)
print("count", count)
""")
        status, shown = self.terminal([str(command)], b"\x03")
        self.assertEqual(status, 0, shown)
        self.assertIn(b"count 1", shown)


class Direct(LaunchTest):
    """The packages come from a registry, because npm accepts an allowed script only from there."""

    def setUp(self):
        super().setUp()
        self.content = self.program(f"linux-{OWN}").read_bytes()
        self.pack_tool("direct")
        self.registry = Registry(self.tarballs)
        self.addCleanup(self.registry.server_close)
        self.addCleanup(self.registry.shutdown)
        home = self.folder / "home"
        folders = {name: str(home / name) for name in ("XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "PNPM_HOME")}
        (home / "PNPM_HOME/bin").mkdir(parents=True)
        self.environment.update(folders, HOME=str(home))
        self.environment["PATH"] = f"{home / 'PNPM_HOME/bin'}:{home / 'PNPM_HOME'}:{self.environment['PATH']}"

    def npm(self, *options, prefix="npm"):
        words = ["npm", "install", "-g", "--no-audit", "--no-fund", f"--registry={self.registry.address}", "--prefix", self.folder / prefix, *options, "@me/tool"]
        return self.run_script(*words, stdin=subprocess.DEVNULL), self.folder / prefix / "bin/tool"

    def pnpm(self, *options):
        home = pathlib.Path(self.environment["PNPM_HOME"])
        ran = self.run_script("pnpm", "add", "-g", f"--registry={self.registry.address}", *options, "@me/tool", cwd=self.folder, stdin=subprocess.DEVNULL)
        return ran, home / "bin/tool"

    def starts(self, command):
        ran = self.run_script(command, "--version")
        self.assertEqual((ran.returncode, ran.stdout, ran.stderr), (0, "tool 1.2.3\n", ""))

    def explains(self, command):
        ran = self.run_script(command, "--version")
        self.assertEqual((ran.returncode, ran.stdout), (127, ""))
        self.assertIn("the install script of @me/tool did not run", ran.stderr)
        self.assertIn("\n  npm install -g --allow-scripts=@me/tool @me/tool\n  pnpm add -g --allow-build=@me/tool @me/tool\n  mise use -g 'npm:@me/tool[allow_builds=@me/tool]' && mise install -f npm:@me/tool\n", ran.stderr)

    # @mara verifies REQ-NPM-LAUNCHERS
    # @mara verifies REQ-NPM-TRANSPARENT
    def test_npm_puts_the_program_in_place(self):
        ran, command = self.npm("--ignore-scripts")
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.explains(command)
        # The command that the message names repairs it.
        ran, command = self.npm("--allow-scripts=@me/tool")
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.starts(command)
        self.assertEqual(command.read_bytes(), self.content)
        self.assertEqual(sorted(os.listdir(command.resolve().parent)), ["tool"])

    # @mara verifies REQ-NPM-MISSING
    def test_installation_fails_without_the_program(self):
        # npm skips an optional package that it cannot get.
        (self.tarballs / f"me-tool-linux-{OWN}-1.2.3.tgz").unlink()
        ran, command = self.npm("--allow-scripts=@me/tool")
        self.assertNotEqual(ran.returncode, 0)
        self.assertIn(f"tool: the package {self.own}@1.2.3 is missing.", ran.stderr)
        self.assertFalse(command.exists())

    # @mara verifies REQ-NPM-LAUNCHERS
    @unittest.skipUnless(shutil.which("pnpm"), "pnpm is not on the PATH")
    def test_pnpm_puts_the_program_in_place(self):
        ran, command = self.pnpm()
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
        self.explains(command)
        ran, command = self.pnpm("--allow-build=@me/tool")
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
        self.starts(command)
        # The files that pnpm shares between projects still hold the message.
        shared = [file for file in pathlib.Path(self.environment["HOME"]).rglob("*") if file.is_file() and b"did not run, and it puts" in file.read_bytes()]
        self.assertTrue(shared)

    # @mara verifies REQ-NPM-LAUNCHERS
    @unittest.skipUnless(shutil.which("pnpm"), "pnpm is not on the PATH")
    def test_other_launchers_work_with_pnpm(self):
        for launcher in ("shell", "node"):
            with self.subTest(launcher):
                self.pack_tool(launcher)
                # pnpm remembers what a version holds.
                shutil.rmtree(self.environment["HOME"])
                pathlib.Path(self.environment["PNPM_HOME"], "bin").mkdir(parents=True)
                ran, command = self.pnpm()
                self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
                self.starts(command)
