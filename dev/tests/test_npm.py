"""Checks the npm packages: how they are packed, installed and published, and that nobody notices the launcher."""
import hashlib
import io
import itertools
import json
import os
import pathlib
import platform
import resource
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time

from support import DevTest, alive, git

ROOT = pathlib.Path(__file__).resolve().parents[2]
PACK = ROOT / "scripts/pack-npm.sh"
PACK_RELEASE = ROOT / "scripts/pack-release.sh"
# What `clang` calls the processors.
TARGETS = {"x64": "x86_64-linux-gnu", "arm64": "aarch64-linux-gnu"}
OWN, OTHER = ("arm64", "x64") if platform.machine() == "aarch64" else ("x64", "arm64")
FOLDERS = {"x64": "linux-x64", "arm64": "linux-arm64"}
COMMANDS = ("dev", "dev-npm")
# The packages of one command, in the order in which they are published.
NAMES = ["@convesoft/dev-linux-x64", "@convesoft/dev-linux-arm64", "@convesoft/dev"]

# A program that prints what it got from its caller.
PROBE = f"""#!{sys.executable} -IS
import os, resource, sys
status = open("/proc/self/status").read().splitlines()
print(os.getpid(), os.getppid(), os.getpgrp(), os.getsid(0))
print([line for line in status if line.startswith(("SigBlk", "SigIgn"))])
print([os.fsencode(word) for word in sys.argv[1:]])
print(sorted(open("/proc/self/environ", "rb").read().split(b"\\0")))
print(resource.getrlimit(resource.RLIMIT_NOFILE), os.umask(0), os.getcwd(), os.listdir("/proc/self/fd"))
"""

# Stands in for npm and pnpm. It keeps the packages of the registry in the folder FAKE. STOP is the
# number of the call at which it kills the whole program, and `before` or `after` the call had its
# effect. The file `offline` holds the name of a package about which the registry answers with an
# error, and after a space the number of times, or nothing for always. Like npm, `npm` then answers from
# its cache if it can. The file `confused` holds the name of a package about which the registry answers
# with success, and an error in the place of the content. While the file `hold` exists, the command that it names does not end, and says in
# the file `held` that it began.
CLIENT = f"""#!{sys.executable} -IS
import atexit, base64, hashlib, json, os, pathlib, signal, sys, tarfile, time
fake = pathlib.Path(os.environ["FAKE"])
client = pathlib.Path(sys.argv[0]).name
if sys.argv[1:] == ["--version"]:
    print(os.environ.get("PNPM", "12.30.1"))
    sys.exit()
with open(fake / "calls", "a") as calls:
    print(client, *sys.argv[1:], file=calls)
with open(fake / "settings", "a") as settings:
    print(json.dumps(sorted(name for name in os.environ if name.lower().startswith(("npm_config_", "pnpm_config_")) or name in ("TAR_OPTIONS", "GZIP"))), file=settings)
number = len((fake / "calls").read_text().splitlines())
def stop(when):
    if os.environ.get("STOP") == f"{{number}} {{when}}":
        os.killpg(0, signal.SIGKILL)
stop("before")
atexit.register(stop, "after")
packages = json.loads((fake / "packages").read_text())
words = [word for word in sys.argv[2:] if not word.startswith("--")]
confused = (fake / "confused").read_text() if (fake / "confused").exists() else ""
options = dict(word.partition("=")[::2] for word in sys.argv[2:] if word.startswith("--"))
def refuse(problem):
    print(problem, file=sys.stderr)
    sys.exit(9)
def error(code, text):
    print(json.dumps({{"error": {{"code": code, "summary" if client == "npm" else "message": text}}}}))
    sys.exit(1)
def hold():
    if "HANDLES" in os.environ:
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
        signal.signal(signal.SIGINT, lambda *_: sys.exit(1))
    if (fake / "hold").exists() and (fake / "hold").read_text() == sys.argv[1]:
        (fake / "held").touch()
        while (fake / "hold").exists():
            time.sleep(0.01)
def check_registry(name):
    # The scope of a package has a registry of its own, and an empty scope belongs to no registry.
    own = "--" if client == "npm" else "--config."
    registries = ["--registry", *([f"{{own}}{{name.split('/')[0]}}:registry"] if name.startswith("@") else [])]
    if any(options.get(key) != "https://registry.npmjs.org/" for key in registries) or (client == "npm" and options.get("--scope") != ""):
        refuse("another registry")
def check_question(name):
    check_registry(name)
    needed = ["--offline"] if client == "npm" else ["--config.offline", "--config.prefer-offline"]
    if any(options.get(key) != "false" for key in needed):
        refuse("an option is missing")
def cache_of(question):
    cache = pathlib.Path(options.get("--cache", os.environ["npm_config_cache"]))
    cache.mkdir(exist_ok=True)
    return cache / question.replace("/", "+")
def fail_if_offline(name, cached):
    offline = fake / "offline"
    broken, _, times = offline.read_text().partition(" ") if offline.exists() else ("", "", "")
    if broken == name and times != "0":
        if times:
            offline.write_text(f"{{name}} {{int(times) - 1}}")
        if client == "npm" and cached.exists():
            print(cached.read_text())
            sys.exit()
        error("E503" if client == "npm" else "ERR_PNPM_FETCH_503", "503 Service Unavailable")
if sys.argv[1] == "view":
    spec, field = words
    name, _, wanted = spec[1:].partition("@")
    name = spec[0] + name
    check_question(name)
    if "--json" not in options:
        refuse("an option is missing")
    cached = cache_of(spec)
    hold()
    fail_if_offline(name, cached)
    if confused == name:
        if client == "pnpm":
            error("ERR_PNPM_RESOLVING_NPM_RESOLVER_DECODE_ERROR", "Failed to decode metadata")
        if wanted == "latest":
            sys.exit()
        error("E404", "No match found for version " + wanted)
    versions, tags = {{}}, {{}}
    for key, package in packages.items():
        if key.rsplit("@", 1)[0] != name:
            continue
        if package["hidden"]:
            package["hidden"] -= 1
            continue
        versions[key.rsplit("@", 1)[1]] = package["integrity"]
        tags[package["tag"]] = key.rsplit("@", 1)[1]
    (fake / "packages").write_text(json.dumps(packages))
    if not versions:
        error("E404" if client == "npm" else "ERR_PNPM_FETCH_404", "Not Found")
    version = tags.get(wanted, wanted)
    if version not in versions:
        # npm says nothing about a missing tag `latest`.
        if client == "npm" and wanted == "latest":
            sys.exit()
        error(*(("E404", "No match found for version " + wanted) if client == "npm" else ("ERR_PNPM_PACKAGE_NOT_FOUND", "No matching version found for " + spec)))
    if field not in ("dist.integrity", "version"):
        refuse("unknown field")
    answer = versions[version] if field == "dist.integrity" else version
    if answer is not None:
        cached.write_text(json.dumps(answer))
        print(json.dumps(answer))
elif sys.argv[1] == "dist-tag":
    command, name = words
    check_question(name)
    # npm writes an error as JSON only with this option, and pnpm refuses it.
    if command != "ls" or ("--json" in options) != (client == "npm"):
        refuse("an option is wrong")
    cached = cache_of(name)
    hold()
    fail_if_offline(name, cached)
    # This shows also the dist-tag of a version that is hidden.
    lines = [f"{{package['tag']}}: {{key.rsplit('@', 1)[1]}}" for key, package in packages.items() if key.rsplit("@", 1)[0] == name]
    if confused == name:
        lines = ["error: Service unavailable"]
    cached.write_text("\\n".join(lines))
    print(cached.read_text())
elif sys.argv[1] == "publish":
    file = pathlib.Path(words[0])
    with tarfile.open(file) as tar:
        manifest = json.load(tar.extractfile("package/package.json"))
    name = manifest["name"] + "@" + manifest["version"]
    check_registry(manifest["name"])
    if options["--access"] != "public" or "--ignore-scripts" not in options:
        refuse("an option is missing")
    if client == "pnpm" and ("--no-git-checks" not in options or options.get("--dry-run", "") != ""):
        refuse("an option is wrong")
    dry_run = options["--dry-run"] == "true" if client == "npm" else "--dry-run" in options
    hold()
    if not dry_run:
        if name in packages:
            sys.exit("npm error code E403")
        content = base64.b64encode(hashlib.sha512(file.read_bytes()).digest()).decode()
        hidden = int(os.environ.get("HIDDEN", "0"))
        packages[name] = {{"integrity": "sha512-" + content, "tag": options["--tag"], "hidden": hidden}}
        (fake / "packages").write_text(json.dumps(packages))
else:
    refuse("unknown command")
"""


def script(path, text):
    path.write_text(text)
    path.chmod(0o755)


class NpmTest(DevTest):
    def setUp(self):
        self.folder = pathlib.Path(tempfile.mkdtemp(dir=self.dir.name))
        self.environment = {
            **{name: value for name, value in os.environ.items() if not name.lower().startswith("npm_")},
            # A script that a test kills leaves its temporary file here.
            "TMPDIR": str(self.folder),
            "npm_config_cache": str(self.folder / "cache"),
            "npm_config_userconfig": str(self.folder / "npmrc"),
        }
        # No test may reach the real registry. The scripts drop these settings from the environment.
        (self.folder / "npmrc").write_text("update-notifier=false\nregistry=http://127.0.0.1:9\n")

    def run_script(self, *words, **options):
        options = {"env": self.environment, "timeout": 60, **options}
        return subprocess.run([str(word) for word in words], capture_output=True, text=True, **options)

    def misleading_cdpath(self):
        """A folder for CDPATH. It holds folders with the names that the tests give to a script."""
        for name in ("scripts", "npm"):
            (self.folder / "elsewhere" / name).mkdir(parents=True, exist_ok=True)
        return str(self.folder / "elsewhere")


class Packages(NpmTest):
    def program(self, cpu, version="1.2.3", command="dev"):
        """Compiles a program for `cpu` that prints `version`. Only the one for this machine can run."""
        file = self.folder / f"{command}-{cpu}-{version}"
        if not file.exists():
            code = f'int puts(const char *); int main(void) {{ puts("{command} {version}"); return 0; }}'
            # Without the C library of the other processor, there is only an object file. It has the same header.
            options = [] if cpu == OWN else ["-c", f"--target={TARGETS[cpu]}"]
            subprocess.run(["clang", *options, "-x", "c", "-", "-o", file], input=code, text=True, check=True)
        return file

    def programs(self, cpu, version="1.2.3"):
        return {command: self.program(cpu, version, command) for command in COMMANDS}

    def build(self, cpu, programs, version="1.2.3"):
        """Writes what scripts/build.sh writes for `cpu`. `programs` holds a file for each command."""
        folder = self.folder / FOLDERS[cpu]
        folder.mkdir(exist_ok=True)
        recorded = ""
        for command, program in programs.items():
            shutil.copy(program, folder / command)
            # An artifact of a workflow does not keep the mode.
            (folder / command).chmod(0o644)
            recorded += f"{command} {version}\n{hashlib.sha256(program.read_bytes()).hexdigest()}  -\n"
        (folder / "THIRD-PARTY-NOTICES.txt").write_text(f"notices {FOLDERS[cpu]}\n")
        (folder / "VERSION").write_text(recorded)

    def pack(self, *version, script=PACK, **options):
        """Packs what is built. Returns the folder of the tarballs."""
        self.packed = self.run_script(script, self.folder, *version, **options)
        return self.folder / "npm"

    def pack_both(self, version="1.2.3"):
        for cpu in FOLDERS:
            self.build(cpu, self.programs(cpu, version), version)
        tarballs = self.pack(version)
        self.assertEqual(self.packed.returncode, 0, self.packed.stderr)
        return tarballs

    def install(self, *tarballs, prefix="prefix"):
        """Installs `tarballs` like `npm install -g`, without a network. Returns the command `dev`."""
        words = ["npm", "install", "-g", "--offline", "--no-audit", "--no-fund", "--prefix", self.folder / prefix, *tarballs]
        ran = self.run_script(*words)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        return self.folder / prefix / "bin/dev"

    def names(self, command):
        """The packages of `command`, the main one last."""
        return [f"@convesoft/{command}-linux-x64", f"@convesoft/{command}-linux-arm64", f"@convesoft/{command}"]

    def install_probe(self, prefix="prefix"):
        """Installs the packages, and puts the probe in the place of the program. Returns both paths."""
        tarballs = self.pack_both()
        installed = self.install(tarballs / "convesoft-dev-1.2.3.tgz", tarballs / f"convesoft-dev-linux-{OWN}-1.2.3.tgz", prefix=prefix)
        program = self.folder / prefix / f"lib/node_modules/@convesoft/dev-linux-{OWN}/1.2.3/dev"
        self.assertTrue(program.exists())
        script(program, PROBE)
        return installed, program

    # @mara verifies REQ-NPM-PACKAGES
    # @mara verifies REQ-NPM-DOCS
    def test_packages_hold_the_program_and_its_licences(self):
        tarballs = self.pack_both()
        files = {name: tarballs / f"convesoft-{name.removeprefix('@convesoft/')}-1.2.3.tgz" for command in COMMANDS for name in self.names(command)}
        self.assertEqual(sorted(tarballs.iterdir()), sorted(files.values()))
        common = {"LICENSE-APACHE": 0o644, "LICENSE-MIT": 0o644, "package.json": 0o644}
        for name, file in files.items():
            with self.subTest(name), tarfile.open(file) as tar:
                modes = {member.name.removeprefix("package/"): member.mode for member in tar}
                manifest = json.load(tar.extractfile("package/package.json"))
                self.assertEqual((manifest["name"], manifest["version"]), (name, "1.2.3"))
                self.assertFalse({"dependencies", "scripts"} & set(manifest))
                command = "dev-npm" if name.startswith("@convesoft/dev-npm") else "dev"
                if name == f"@convesoft/{command}":
                    pages = {f"docs/{page}": 0o644 for page in [*os.listdir(ROOT / "docs"), "VERSION"]} if command == "dev" else {}
                    self.assertEqual(modes, {**common, **pages, "README.md": 0o644, f"{command}.sh": 0o755})
                    if pages:
                        self.assertEqual(tar.extractfile("package/docs/VERSION").read(), b"dev 1.2.3\n")
                    self.assertEqual(manifest["bin"], {command: f"{command}.sh"})
                    self.assertEqual(manifest["optionalDependencies"], {other: "1.2.3" for other in self.names(command)[:2]})
                    continue
                cpu = name.rsplit("-", 1)[1]
                self.assertEqual(modes, {**common, "THIRD-PARTY-NOTICES.txt": 0o644, f"1.2.3/{command}": 0o755})
                self.assertEqual((manifest["os"], manifest["cpu"]), (["linux"], [cpu]))
                self.assertNotIn("libc", manifest)
                notices = tar.extractfile("package/THIRD-PARTY-NOTICES.txt").read().decode()
                self.assertEqual(notices, f"notices {FOLDERS[cpu]}\n")

        # Packing again gives the same bytes, also with another umask, and with settings that change
        # what npm does or where `cd` goes.
        before = {file.name: (file.read_bytes(), file.stat().st_ino) for file in tarballs.iterdir()}
        settings = {"npm_config_dry_run": "true", "NPM_CONFIG_USAGE": "true", "CDPATH": self.misleading_cdpath()}
        self.pack(script="scripts/pack-npm.sh", cwd=ROOT, umask=0o077, env={**self.environment, **settings})
        self.assertEqual(self.packed.returncode, 0, self.packed.stderr)
        after = {file.name: (file.read_bytes(), file.stat().st_ino) for file in tarballs.iterdir()}
        self.assertEqual({name: content for name, (content, _) in after.items()}, {name: content for name, (content, _) in before.items()})
        self.assertNotEqual(after, before, "the tarballs are still the old ones")

    # @mara verifies REQ-NPM-PACK
    def test_declared_packages_match_those_of_the_script(self):
        """A repository that declares the packages of this one gets the same content without a script."""
        script_made = self.pack_both()
        repository = self.folder / "declared"
        (repository / "dist").mkdir(parents=True)
        for name in ("README.md", "LICENSE-APACHE", "LICENSE-MIT"):
            shutil.copy(ROOT / name, repository)
        shutil.copytree(ROOT / "docs", repository / "docs")
        (repository / "docs/VERSION").write_text("dev 1.2.3\n")
        for folder in FOLDERS.values():
            shutil.copytree(self.folder / folder, repository / "dist" / folder)
        # The two packages have different pages on npm, so the second one has a folder of its own.
        (repository / "npm/package").mkdir(parents=True)
        shutil.copy(ROOT / "npm/dev-npm.md", repository / "npm/package/README.md")
        about = {"name": "@convesoft/dev-npm", "version": "0.0.0", "description": "Publishes finished npm tarballs in the order of their dependencies"}
        (repository / "npm/package/package.json").write_text(json.dumps(about))
        common = 'launcher = "shell"\nplatforms = ["linux-x64", "linux-arm64"]\nplatform_files = ["dist/{platform}/THIRD-PARTY-NOTICES.txt"]\n'
        (repository / "dev.toml").write_text(f"""format = 1
[extension.npm]
license = "MIT OR Apache-2.0"

[[extension.npm.package]]
name = "@convesoft/dev"
description = "One command to set up, build, test, check and release any repository"
program = "dist/{{platform}}/dev"
files = ["docs"]
{common}
[[extension.npm.package]]
name = "@convesoft/dev-npm"
from = "npm/package"
program = "dist/{{platform}}/dev-npm"
{common}""")
        git("init", "-q", cwd=repository)
        git("remote", "add", "origin", "git@github.com:convesoft/dev.git", cwd=repository)
        ran = self.run_script(os.environ["DEV_NPM"], "pack", "1.2.3", "dist/npm", cwd=repository)
        self.assertEqual(ran.returncode, 0, ran.stderr)

        def content(file):
            with tarfile.open(file) as tar:
                files = {member.name: (member.mode, tar.extractfile(member).read()) for member in tar}
            manifest = json.loads(files.pop("package/package.json")[1])
            # The launchers differ only in their text. Other tests start both.
            launchers = {name: files.pop(name)[0] for name in list(files) if name.count("/") == 1 and name.endswith(".sh")}
            return manifest, launchers, files

        names = sorted(file.name for file in script_made.iterdir())
        self.assertEqual(sorted(os.listdir(repository / "dist/npm")), names)
        for name in names:
            with self.subTest(name):
                self.assertEqual(content(repository / "dist/npm" / name), content(script_made / name))

    # @mara verifies REQ-NPM-PACKAGES
    def test_packages_can_go_to_any_folder(self):
        self.folder = self.folder / "R&D files"
        self.folder.mkdir()
        self.assertEqual(len(list(self.pack_both().iterdir())), 6)

    # @mara verifies REQ-NPM-PACKAGES
    def test_refused_input_leaves_the_old_packages(self):
        tarballs = self.pack_both()
        before = {file.name: file.read_bytes() for file in tarballs.iterdir()}
        entries = sorted(os.listdir(self.folder))

        def refuses(message, *version, **options):
            with self.subTest(message):
                self.pack(*version, **options)
                self.assertEqual(self.packed.returncode, 1)
                self.assertIn(message, self.packed.stderr)
                self.assertEqual({file.name: file.read_bytes() for file in tarballs.iterdir()}, before)
                self.assertEqual(sorted(os.listdir(self.folder)), entries)

        refuses("The program has the version 1.2.3, not 1.2.4.", "1.2.4")
        # npm reports success, but wrote nothing.
        idle = pathlib.Path(tempfile.mkdtemp(dir=self.dir.name))
        script(idle / "npm", "#!/bin/sh\n")
        refuses("npm did not write convesoft-dev-linux-x64-1.2.3.tgz", env={**self.environment, "PATH": f"{idle}:{self.environment['PATH']}"})

        others = self.programs(OTHER, "1.2.4")
        own = self.program(OWN, "1.2.4", "dev-npm")
        entries = sorted(os.listdir(self.folder))
        for command in COMMANDS:
            self.build(OTHER, {**self.programs(OTHER), command: self.program(OWN, command=command)})
            refuses(f"{FOLDERS[OTHER]}/{command} is not a program for {OTHER}.")
        self.build(OTHER, others, "1.2.4")
        problem = f"{FOLDERS[OTHER]}/VERSION does not say that the programs beside it have the version 1.2.3"
        refuses(problem)
        for command in COMMANDS:
            # This program came without its own file VERSION.
            self.build(OTHER, self.programs(OTHER))
            shutil.copy(others[command], self.folder / FOLDERS[OTHER] / command)
            refuses(problem)
        self.build(OTHER, self.programs(OTHER))
        self.build(OWN, {**self.programs(OWN), "dev-npm": own})
        refuses("The program dev-npm has the version 1.2.4, but dev has 1.2.3.")

    # @mara verifies REQ-NPM-DOCS
    def test_missing_page_is_refused(self):
        self.pack_both()
        source = self.folder / "source"
        for name in ("docs", "npm", "scripts"):
            shutil.copytree(ROOT / name, source / name)
        for name in ("README.md", "LICENSE-APACHE", "LICENSE-MIT"):
            shutil.copy(ROOT / name, source)
        # A name that is not ASCII, a locale without it, and a folder that nobody can write to.
        (source / "docs/caf\u00e9.md").write_text("page")
        (source / "docs").chmod(0o555)
        self.pack(script=source / "scripts/pack-npm.sh", env={**self.environment, "LC_ALL": "C"})
        (source / "docs").chmod(0o755)
        self.assertEqual(self.packed.returncode, 0, self.packed.stderr)

        def refuses(page):
            with self.subTest(page):
                self.pack(script=source / "scripts/pack-npm.sh")
                self.assertEqual(self.packed.returncode, 1)
                self.assertIn(f"{page} is missing from convesoft-dev-1.2.3.tgz.", self.packed.stderr)

        # npm does not pack a link.
        link = source / "docs/link.md"
        link.symlink_to("index.mara.md")
        refuses("docs/link.md")
        link.unlink()
        (source / "docs/index.mara.md").unlink()
        refuses("docs/index.mara.md")

    def test_release_has_the_archives_and_their_checksums(self):
        version = subprocess.check_output([ROOT / "scripts/version.sh"], text=True).strip()
        for cpu in TARGETS:
            self.build(cpu, self.programs(cpu, version), version)
        ran = self.run_script(PACK_RELEASE, self.folder, env={**self.environment, "CDPATH": self.misleading_cdpath()})
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertEqual(len(list((self.folder / "npm").iterdir())), 6)
        release = self.folder / "release"
        names = [f"dev-{version}-linux-{cpu}.tar.gz" for cpu in ("arm64", "x86_64")]
        self.assertEqual(sorted(os.listdir(release)), ["SHA256SUMS", *names])
        sums = [f"{hashlib.sha256((release / name).read_bytes()).hexdigest()}  {name}\n" for name in names]
        self.assertEqual((release / "SHA256SUMS").read_text(), "".join(sums))
        for cpu, name in zip(("arm64", "x64"), names):
            with tarfile.open(release / name) as tar:
                modes = {member.name: member.mode for member in tar}
                self.assertEqual(modes, {"dev": 0o755, "THIRD-PARTY-NOTICES.txt": 0o644, "LICENSE-APACHE": 0o644, "LICENSE-MIT": 0o644})
                self.assertEqual(tar.extractfile("dev").read(), self.program(cpu, version).read_bytes())

        # Programs of another version than this checkout are refused, and the earlier files stay.
        for cpu in TARGETS:
            self.build(cpu, self.programs(cpu, "99.0.0"), "99.0.0")
        ran = self.run_script(PACK_RELEASE, self.folder)
        self.assertEqual(ran.returncode, 1)
        self.assertIn(f"The program has the version 99.0.0, not {version}", ran.stderr)
        self.assertEqual(sorted(os.listdir(release)), ["SHA256SUMS", *names])

    # @mara verifies REQ-NPM-PACKAGES
    # @mara verifies REQ-NPM-MISSING
    def test_packed_publisher_starts(self):
        """The real `dev-npm` starts from its packages, and says so if the one for the platform is missing."""
        self.pack_real()
        main, own = (self.folder / f"npm/convesoft-dev-npm{suffix}-{self.version}.tgz" for suffix in ("", f"-linux-{OWN}"))
        command = self.install(main, own).with_name("dev-npm")
        ran = self.run_script(command, "--version")
        self.assertEqual((ran.returncode, ran.stdout, ran.stderr), (0, f"dev-npm {self.version}\n", ""))
        self.assertIn("dev-npm publish VERSION DIRECTORY", self.run_script(command, "--help").stdout)
        ran = self.run_script(self.install(main, prefix="alone").with_name("dev-npm"), "--version")
        self.assertEqual((ran.returncode, ran.stdout), (127, ""))
        self.assertEqual(ran.stderr, f"dev-npm: the package @convesoft/dev-npm-linux-{OWN}@{self.version} is missing. Install it with `npm install -g --include=optional @convesoft/dev-npm`.\n")

    def pack_real(self):
        """Packs the programs under test, with others for the other processor."""
        self.version = subprocess.check_output([self.dev, "--version"], text=True).split()[1]
        self.build(OWN, {"dev": pathlib.Path(self.dev), "dev-npm": pathlib.Path(os.environ["DEV_NPM"])}, self.version)
        self.build(OTHER, self.programs(OTHER, self.version), self.version)
        # Programs that scripts/build.sh built have this file.
        recorded = pathlib.Path(self.dev).parent / "VERSION"
        if recorded.exists():
            shutil.copy(recorded, self.folder / FOLDERS[OWN])
        tarballs = self.pack()
        self.assertEqual(self.packed.returncode, 0, self.packed.stderr)
        return tarballs

    # @mara verifies REQ-NPM-TRANSPARENT
    def test_program_gets_what_the_caller_gave(self):
        installed, program = self.install_probe()
        # RISK-NPM-ENVIRONMENT names the variables that a shell does not pass on. None of them is here.
        environment = {
            b"PATH": os.environb[b"PATH"],
            b"PWD": os.getcwdb(),
            b"SHLVL": b"1",
            b"BYTES": b"\xff\xfe",
            # The launcher uses these names itself.
            **dict.fromkeys((b"platform", b"name", b"folder", b"file", b"program", b"_dev_program"), b"mine"),
        }
        words = [b"\xff\x01\x7f", b"a b", b"", b"*", b"$HOME", b"-n", b"--", b"line\n"]

        def prepare():
            # A script starts its background jobs like this, and `nohup` ignores SIGHUP.
            for number in (signal.SIGHUP, signal.SIGINT, signal.SIGQUIT):
                signal.signal(number, signal.SIG_IGN)
            signal.signal(signal.SIGPIPE, signal.SIG_DFL)
            hard = resource.getrlimit(resource.RLIMIT_NOFILE)[1]
            resource.setrlimit(resource.RLIMIT_NOFILE, (200, hard))
            os.umask(0o027)

        def seen(command):
            options = {"stdout": subprocess.PIPE, "env": environment, "preexec_fn": prepare, "restore_signals": False}
            process = subprocess.Popen([command, *words], start_new_session=True, **options)
            shown = process.communicate(timeout=20)[0].decode()
            # The process that the caller started is the program itself.
            self.assertEqual(shown.split("\n")[0], f"{process.pid} {os.getpid()} {process.pid} {process.pid}")
            return shown.split("\n")[1:]

        self.assertEqual(seen(installed), seen(program))

    def installable(self):
        """Packs the programs under test. Returns the tarballs of `dev` that this machine needs."""
        tarballs = self.pack_real()
        return [tarballs / f"convesoft-{name}-{self.version}.tgz" for name in ("dev", f"dev-linux-{OWN}")]

    # @mara verifies REQ-HELP-DOCS
    # @mara verifies REQ-NPM-DOCS
    def test_help_names_the_installed_docs(self):
        tarballs = self.installable()
        version = self.version
        web = f"https://github.com/convesoft/dev/tree/v{version}/docs"

        def names(command, **environment):
            ran = self.run_script(command, "--help", env={**self.environment, **environment})
            self.assertEqual((ran.returncode, ran.stderr), (0, ""))
            return ran.stdout.split("Documentation of this version:\n  ")[1].rstrip("\n")

        installed = self.install(*tarballs)
        scope = self.folder.resolve() / "prefix/lib/node_modules/@convesoft"
        docs = scope / "dev/docs"
        self.assertEqual(names(installed), str(docs))
        self.assertEqual((docs / "VERSION").read_text(), f"dev {version}\n")
        self.assertTrue((docs / "index.mara.md").is_file())

        # pnpm keeps each package in its own folder of the store, and links the platform package beside
        # the main one.
        store = self.folder.resolve() / "store"
        main, program = (store / name / "node_modules/@convesoft" for name in ("main", "program"))
        shutil.copytree(scope / "dev", main / "dev")
        shutil.copytree(scope / f"dev-linux-{OWN}", program / f"dev-linux-{OWN}")
        (main / f"dev-linux-{OWN}").symlink_to(program / f"dev-linux-{OWN}")
        (self.folder / "linked").symlink_to(main / "dev/dev.sh")
        self.assertEqual(names(self.folder / "linked"), str(main / "dev/docs"))

        # One `dev` starts another, and each names its own docs. The command gets no new variable.
        repository = self.folder / "repository"
        (repository / ".git").mkdir(parents=True)
        (repository / "dev.toml").write_text(f"""format = 1
[task]
other = {{ run = "'{self.folder / 'linked'}' --help", weight = "light" }}
alone = {{ run = "'{self.dev}' --help", weight = "light" }}
variables = {{ run = "env -0", weight = "light" }}
""")
        for task, place in (("other", main / "dev/docs"), ("alone", web)):
            with self.subTest(task):
                ran = self.run_script(installed, task, cwd=repository)
                self.assertEqual(ran.returncode, 0, ran.stderr)
                self.assertTrue(ran.stdout.endswith(f"Documentation of this version:\n  {place}\n"), ran.stdout)

        def variables(command):
            ran = self.run_script(command, "variables", cwd=repository)
            self.assertEqual(ran.returncode, 0, ran.stderr)
            # The shell of the launcher can set these. RISK-NPM-ENVIRONMENT accepts that.
            return {line.partition("=")[0] for line in ran.stdout.split("\0")} - {"PWD", "OLDPWD", "SHLVL", "_"}

        self.assertEqual(variables(installed), variables(self.dev))

        # The program alone, docs of another version, and no docs.
        self.assertEqual(names(self.dev), web)
        (docs / "VERSION").write_text("dev 0.0.1\n")
        self.assertEqual(names(installed), web)
        shutil.rmtree(docs)
        self.assertEqual(names(installed), web)

    # @mara verifies REQ-NPM-TRANSPARENT
    def test_installed_command_passes_the_process_tests(self):
        installed = self.install(*self.installable())
        # Several at a time, because they mostly sleep.
        groups = [["stream", "terminal", "exit_status"], ["ctrl_z", "suspend"], ["ctrl_c", "each_signal", "ignored", "closed_pipe", "caller_can_kill"]]
        running = []
        for group in groups:
            command = [sys.executable, "-m", "unittest", *(word for name in group for word in ("-k", name)), "test_processes"]
            environment = {**os.environ, "DEV": str(installed), "REPEAT": "2"}
            process = subprocess.Popen(command, cwd=ROOT / "dev/tests", env=environment, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            self.addCleanup(process.wait)
            self.addCleanup(process.terminate)
            running.append(process)
        for process in running:
            shown = process.communicate(timeout=90)[0]
            self.assertRegex(shown, r"Ran [1-9]\d* tests?")
            self.assertIn("\nOK\n", shown)

    # @mara verifies REQ-NPM-TRANSPARENT
    def test_launcher_works_from_a_path_that_looks_like_an_option(self):
        self.install_probe(prefix="-prefix")
        for name in ("dev", "-prefix/bin/dev"):
            with self.subTest(name):
                environment = {**self.environment, "PATH": f"-prefix/bin:{self.environment['PATH']}"}
                ran = self.run_script("env", "--", name, "word", cwd=self.folder, env=environment)
                self.assertEqual(ran.returncode, 0, ran.stderr)
                self.assertIn("[b'word']", ran.stdout)

    # @mara verifies REQ-NPM-MISSING
    def test_missing_program_gets_a_message(self):
        tarballs = self.pack_both()
        installed = self.install(tarballs / "convesoft-dev-1.2.3.tgz")
        ran = self.run_script(installed, "list")
        self.assertEqual((ran.returncode, ran.stdout), (127, ""))
        self.assertIn(f"the package @convesoft/dev-linux-{OWN}@1.2.3 is missing", ran.stderr)
        self.assertIn("npm install -g --include=optional @convesoft/dev", ran.stderr)

        # `uname` names the other processor, and then another system.
        fake = self.folder / "fake"
        fake.mkdir()
        environment = {**self.environment, "PATH": f"{fake}:{self.environment['PATH']}"}
        machine = {"x64": "x86_64", "arm64": "aarch64"}[OTHER]
        script(fake / "uname", f"#!/bin/sh\n[ $1 = -s ] && echo Linux || echo {machine}\n")
        self.assertIn(f"@convesoft/dev-linux-{OTHER}@1.2.3 is missing", self.run_script(installed, env=environment).stderr)
        script(fake / "uname", "#!/bin/sh\n[ $1 = -s ] && echo Darwin || echo arm64\n")
        ran = self.run_script(installed, "list", env=environment)
        self.assertEqual((ran.returncode, ran.stdout), (127, ""))
        self.assertIn("runs only on Linux with x86-64 or ARM64, and this is Darwin arm64", ran.stderr)


    # @mara verifies REQ-NPM-MISSING
    def test_program_of_another_version_does_not_run(self):
        installed = self.install(self.pack_both() / "convesoft-dev-1.2.3.tgz")
        newer = self.install(self.pack_both("1.2.4") / f"convesoft-dev-linux-{OWN}-1.2.4.tgz", prefix="newer").parents[1]
        modules = pathlib.Path("lib/node_modules")
        package = pathlib.Path(f"@convesoft/dev-linux-{OWN}")
        shutil.copytree(newer / modules / package, self.folder / "prefix" / modules / package)
        ran = self.run_script(installed, "--version")
        self.assertEqual((ran.returncode, ran.stdout), (127, ""))
        self.assertIn(f"{package}@1.2.3 is missing", ran.stderr)

        # The right version lies further up, behind the other one.
        self.install(self.pack_both() / f"convesoft-dev-linux-{OWN}-1.2.3.tgz", prefix="right")
        shutil.copytree(self.folder / "right" / modules / package, self.folder / "prefix/node_modules" / package)
        ran = self.run_script(installed, "--version")
        self.assertEqual((ran.returncode, ran.stdout), (0, "dev 1.2.3\n"), ran.stderr)


class Publish(NpmTest):
    def setUp(self):
        super().setUp()
        self.tarballs = self.folder / "npm"
        self.tarballs.mkdir()
        self.write_tarballs("1.2.3")
        (self.folder / "bin").mkdir()
        for client in ("npm", "pnpm"):
            script(self.folder / "bin" / client, CLIENT)
        # No test may read the dev.toml of this repository.
        self.repository = self.folder / "repository"
        (self.repository / ".git").mkdir(parents=True)
        self.environment["PATH"] = f"{self.folder / 'bin'}:{self.environment['PATH']}"
        self.environment["FAKE"] = str(self.folder)
        self.reset()

    def write_tarball(self, file, name, version="1.2.3", path="package/package.json", mark="", second=None, **fields):
        """Writes a tarball. Its file name says nothing about the package."""
        content = (mark + json.dumps({"name": name, "version": version, **fields})).encode()
        with tarfile.open(self.tarballs / f"{file}.tgz", "w:gz") as tar:
            for member, data in (("package/a file", b"x" * 600), (path, content), *([(second, content)] if second else [])):
                entry = tarfile.TarInfo(member)
                entry.size = len(data)
                tar.addfile(entry, io.BytesIO(data))

    def write_tarballs(self, version):
        """Writes the packages of NAMES. By file name, the main one comes first."""
        self.clear()
        self.write_tarball("a", NAMES[2], version, optionalDependencies=dict.fromkeys(NAMES[:2], version))
        self.write_tarball("b", NAMES[0], version)
        self.write_tarball("c", NAMES[1], version)

    def clear(self):
        for file in self.tarballs.iterdir():
            file.unlink()

    def put(self, name, version, tag="latest", integrity="sha512-other", hidden=0):
        """Puts a package into the registry."""
        packages = json.loads((self.folder / "packages").read_text())
        packages[f"{name}@{version}"] = {"integrity": integrity, "tag": tag, "hidden": hidden}
        (self.folder / "packages").write_text(json.dumps(packages))

    def published(self):
        """The options of each call that published."""
        return [call.split()[3:] for call in self.calls() if call.split()[1] == "publish"]

    def reset(self):
        (self.folder / "packages").write_text("{}")
        (self.folder / "calls").write_text("")
        (self.folder / "settings").write_text("")
        (self.folder / "offline").unlink(missing_ok=True)
        (self.folder / "confused").unlink(missing_ok=True)

    def packages(self):
        """The versions in the registry with their dist-tags, in the order in which they came."""
        return {name: package["tag"] for name, package in json.loads((self.folder / "packages").read_text()).items()}

    def calls(self):
        return (self.folder / "calls").read_text().splitlines()

    def commands(self):
        """The command of each call, such as `view`."""
        return [call.split()[1] for call in self.calls()]

    def run_program(self, *words, **environment):
        return self.run_script(os.environ["DEV_NPM"], *words, cwd=self.repository, env={**self.environment, **environment}, start_new_session=True)

    def publish(self, *words, version="1.2.3", **environment):
        return self.run_program("publish", version, self.tarballs, *words, **environment)

    def caches(self):
        """The temporary folders that the program left."""
        return list(self.folder.glob(".dev-npm*"))

    def refuses(self, message, **options):
        """Publishing stops with `message` before npm is asked to publish anything."""
        ran = self.publish(**options)
        self.assertEqual((ran.returncode, self.published()), (1, []))
        self.assertIn(message, ran.stderr)

    # @mara verifies REQ-NPM-PUBLISH
    def test_publish_can_be_repeated_after_any_stop(self):
        everything = {f"{name}@1.2.3": "latest" for name in NAMES}
        ran = self.publish()
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertEqual(list(self.packages().items()), list(everything.items()))
        calls = self.calls()
        # npm shows the platform packages before the main one goes up, and the main one before the end.
        self.assertEqual(self.commands(), ["view"] * 6 + ["publish"] * 2 + ["view"] * 2 + ["publish", "view"])
        self.assertEqual(self.caches(), [])
        for number in range(1, len(calls) + 1):
            for when in ("before", "after"):
                with self.subTest(call=calls[number - 1], when=when):
                    self.reset()
                    self.assertEqual(self.publish(STOP=f"{number} {when}").returncode, -signal.SIGKILL)
                    ran = self.publish()
                    self.assertEqual(ran.returncode, 0, ran.stderr)
                    # The fake refuses a second publish, and a dictionary keeps the order.
                    self.assertEqual(list(self.packages().items()), list(everything.items()))

    # @mara verifies REQ-NPM-PUBLISH
    def test_dependencies_decide_the_order(self):
        self.clear()
        self.write_tarball("a", "top", dependencies={"@me/middle": "1.2.3", "elsewhere": "^4"})
        self.write_tarball("b", "@me/middle", optionalDependencies={"alias": "NPM:@other/bottom@1.2.3"})
        self.write_tarball("c", "@other/bottom", devDependencies={"top": "1.2.3"})
        ran = self.publish()
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertEqual(list(self.packages()), ["@other/bottom@1.2.3", "@me/middle@1.2.3", "top@1.2.3"])
        self.assertEqual(self.commands(), ["view"] * 6 + ["publish", "view"] * 3)

    # @mara verifies REQ-NPM-PUBLISH
    def test_publish_refuses_tarballs_that_are_no_set(self):
        self.write_tarball("d", "other", "1.2.4")
        self.refuses("d.tgz has the version 1.2.4, not 1.2.3.")
        self.write_tarball("d", NAMES[0])
        self.refuses(f"d.tgz are both {NAMES[0]}.")
        self.write_tarball("d", "../other")
        self.refuses("d.tgz has no valid package name.")
        self.write_tarball("d", "other", private=True)
        self.refuses("other is private")
        for key, value in (("access", "restricted"), ("registry", "https://else.invalid/"), ("@me:registry", "https://else.invalid/")):
            self.write_tarball("d", "other", publishConfig={key: value})
            self.refuses(f'other has "{key}": "{value}" in the publishConfig')
        self.write_tarball("d", "node_modules")
        self.refuses("d.tgz has no valid package name.")
        self.write_tarball("d", "other", path="elsewhere/package.json")
        self.refuses("d.tgz: it does not have exactly one package/package.json")
        for path in ("./package/package.json", "package//package.json", "package/./package.json"):
            self.write_tarball("d", "other", path=path)
            self.refuses("d.tgz: it does not have exactly one package/package.json")
        # npm would read the second one.
        self.write_tarball("d", "other", second="else/package.json")
        self.refuses("d.tgz: it does not have exactly one package/package.json")
        (self.tarballs / "d.tgz").write_text("no tarball")
        self.refuses("Cannot read")
        self.write_tarball("d", "x", dependencies={"y": "1.2.3"})
        self.write_tarball("e", "y", optionalDependencies={"z": "1.2.3"})
        self.write_tarball("f", "z", dependencies={"x": "1.2.3"})
        self.refuses("These packages depend on each other: x -> y -> z -> x")
        self.clear()
        self.refuses("has no *.tgz.")
        self.tarballs.rmdir()
        self.refuses("Cannot read")
        self.assertEqual(self.calls(), [])

    # @mara verifies REQ-NPM-PUBLISH
    def test_package_cannot_name_another_tag(self):
        for fields in ({"tag": "latest"}, {"publishConfig": {"tag": "latest"}}):
            with self.subTest(fields=fields):
                self.clear()
                self.reset()
                self.write_tarball("a", "tool", **fields)
                ran = self.publish()
                self.assertEqual(ran.returncode, 0, ran.stderr)
                # A lower version gets another tag than the one it names.
                self.reset()
                self.put("tool", "2.0.0")
                self.refuses('tool names the dist-tag "latest" in its package.json, which could replace "old"')
        self.reset()
        self.write_tarball("a", "tool", tag="beta")
        self.refuses('tool names the dist-tag "beta" in its package.json, which could replace "latest"')

    # @mara verifies REQ-NPM-PUBLISH
    def test_publish_takes_what_npm_takes(self):
        self.clear()
        self.write_tarball("a", "@some/_tool", mark="\ufeff", publishConfig={"access": "public", "registry": "https://registry.npmjs.org", "provenance": True})
        ran = self.publish()
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertEqual(self.packages(), {"@some/_tool@1.2.3": "latest"})

    # @mara verifies REQ-NPM-ASK
    def test_check_names_the_packages_that_npm_lacks(self):
        ran = self.run_program("check", *NAMES)
        self.assertEqual(ran.returncode, 1)
        self.assertIn(f"npm does not have {' '.join(NAMES)} yet", ran.stderr)
        for name in NAMES:
            self.put(name, "0.0.0", "bootstrap")
        ran = self.run_program("check", *NAMES)
        self.assertEqual((ran.returncode, ran.stderr), (0, ""))
        # The answers are asked for four times, with real pauses of 7 seconds in all.
        (self.folder / "offline").write_text(NAMES[1])
        ran = self.run_program("check", *NAMES)
        self.assertEqual(ran.returncode, 1)
        self.assertEqual(self.commands(), ["view"] * 3 + ["view", "dist-tag"] * 3 + ["view", "dist-tag"] + ["view"] * 4)
        self.assertIn(f"Cannot read {NAMES[1]} on npm: it answered with 503", ran.stderr)

    # @mara verifies REQ-NPM-ASK
    # @mara verifies REQ-NPM-PUBLISH
    def test_old_answer_of_the_client_does_not_count(self):
        """npm has an answer in its cache for each question, and the registry fails from then on."""
        self.clear()
        self.write_tarball("a", "tool")
        self.put("tool", "1.0.0")
        for question in (("tool@latest", "version"), ("tool@1.0.0", "dist.integrity")):
            options = ["--json", "--offline=false", "--scope=", "--registry=https://registry.npmjs.org/"]
            self.assertEqual(self.run_script("npm", "view", *question, *options).returncode, 0)
        self.assertEqual(self.run_script("npm", "dist-tag", "ls", "tool", *options).returncode, 0)
        self.assertEqual(sorted(os.listdir(self.folder / "cache")), ["tool", "tool@1.0.0", "tool@latest"])
        # A higher version has the tag now, but the registry does not say so.
        self.put("tool", "2.0.0")
        (self.folder / "offline").write_text("tool")
        self.refuses("Cannot read tool on npm: it answered with 503")
        ran = self.run_program("check", "tool")
        self.assertEqual(ran.returncode, 1)
        self.assertIn("Cannot read tool on npm: it answered with 503", ran.stderr)
        (self.folder / "offline").unlink()
        self.assertEqual(self.publish().returncode, 0)
        self.assertEqual(self.packages()["tool@1.2.3"], "old")
        self.assertEqual(self.caches(), [])

    def use(self, client):
        """Empties the registry and names `client` in dev.toml."""
        self.reset()
        (self.repository / "dev.toml").write_text(f'format = 1\n[extension.npm]\nclient = "{client}"\n')

    # @mara verifies REQ-NPM-PUBLISH
    # @mara verifies REQ-NPM-ASK
    def test_tag_of_a_version_that_is_not_shown_yet_stays(self):
        self.clear()
        self.write_tarball("a", "tool")
        for client in ("npm", "pnpm"):
            with self.subTest(client):
                self.use(client)
                self.put("tool", "1.0.0", "first")
                self.put("tool", "2.0.0", hidden=99)
                ran = self.publish()
                self.assertEqual(ran.returncode, 0, ran.stderr)
                self.assertEqual(self.packages(), {"tool@1.0.0": "first", "tool@2.0.0": "latest", "tool@1.2.3": "old"})

    # @mara verifies REQ-NPM-PUBLISH
    # @mara verifies REQ-NPM-ASK
    def test_error_that_the_registry_sends_with_success_counts(self):
        self.clear()
        self.write_tarball("a", "tool")
        self.put("tool", "2.0.0")
        (self.folder / "confused").write_text("tool")
        problem = "Cannot read tool on npm: its dist-tags are not readable. Not a version: Service unavailable"
        self.refuses(problem)
        ran = self.run_program("check", "tool")
        self.assertEqual(ran.returncode, 1)
        self.assertIn(problem, ran.stderr)

    # @mara verifies REQ-NPM-ASK
    def test_missing_temporary_folder_is_explained(self):
        ran = self.run_program("check", "tool", TMPDIR=str(self.folder / "missing"))
        self.assertEqual((ran.returncode, self.calls()), (1, []))
        self.assertIn(f"dev-npm: Cannot make a temporary folder in {self.folder / 'missing'}", ran.stderr)

    # @mara verifies REQ-NPM-PUBLISH
    # @mara verifies REQ-NPM-CLIENT
    def test_package_without_the_usual_tag_can_be_published(self):
        for client in ("npm", "pnpm"):
            with self.subTest(client):
                self.use(client)
                for name, version, tag in zip(NAMES, ("0.0.0", "2.0.0-rc.1", "0.0.0"), ("bootstrap", "next", "old")):
                    self.put(name, version, tag)
                self.assertEqual(self.run_program("check", *NAMES).returncode, 0)
                ran = self.publish()
                self.assertEqual(ran.returncode, 0, ran.stderr)
                self.assertEqual({name: tag for name, tag in self.packages().items() if name.endswith("@1.2.3")}, {f"{name}@1.2.3": "latest" for name in NAMES})

    def test_command_line_is_explained(self):
        ran = self.run_program("--help")
        self.assertEqual((ran.returncode, ran.stderr), (0, ""))
        self.assertIn("dev-npm publish VERSION DIRECTORY [--dry-run]", ran.stdout)
        cases = [
            ((), "A command is missing."),
            (("upload",), "Not a command: upload"),
            (("check",), "check needs the name of a package."),
            (("check", "a", "b/c"), "Not the name of a package: b/c"),
            (("check", "a", "--dry-run"), "check has no --dry-run."),
            (("publish", "1.2.3"), "publish needs VERSION and DIRECTORY."),
            (("publish", "1.2.3", self.tarballs, "more", "--dry-run"), "publish needs VERSION and DIRECTORY."),
            (("publish", "1.2", self.tarballs), "Not a version: 1.2"),
            (("publish", "1.2.3", self.tarballs, "--dryrun"), "--dryrun"),
            (("publish", "1.2.3", self.tarballs, "--dry-run=false"), "--dry-run"),
        ]
        for words, message in cases:
            with self.subTest(words):
                ran = self.run_program(*words)
                self.assertEqual((ran.returncode, ran.stdout), (2, ""))
                self.assertIn(message, ran.stderr)
        self.assertEqual(self.calls(), [])

    # @mara verifies REQ-NPM-PUBLISH
    def test_publish_refuses_content_that_is_not_the_same(self):
        messages = {"sha512-other": "with other content", None: "but shows no checksum to compare", " ": "but shows no checksum to compare"}
        for name in NAMES:
            for integrity, message in messages.items():
                with self.subTest(name, integrity=integrity):
                    self.reset()
                    self.put(name, "1.2.3", integrity=integrity)
                    self.refuses(f"npm already has {name}@1.2.3{',' if integrity != 'sha512-other' else ''} {message}")

    # The tests in npm/publish_tests.blood check each pause, and the end of the wait, with a clock of their own.
    # @mara verifies REQ-NPM-PUBLISH
    # @mara verifies REQ-NPM-ASK
    def test_publish_waits_until_npm_shows_a_package(self):
        self.clear()
        self.write_tarball("a", "tool")
        # An error that passes does not stop it.
        (self.folder / "offline").write_text("tool 1")
        start = time.monotonic()
        ran = self.publish(HIDDEN="1")
        self.assertEqual((ran.returncode, ran.stdout), (0, "published tool@1.2.3 as latest\n"), ran.stderr)
        self.assertEqual(self.commands(), ["view"] * 3 + ["publish"] + ["view"] * 2)
        self.assertGreater(time.monotonic() - start, 6)

    # @mara verifies REQ-NPM-PUBLISH
    def test_signal_stops_everything_that_would_follow(self):
        command = [os.environ["DEV_NPM"], "publish", "1.2.3", self.tarballs]
        signals = ((signal.SIGTERM, 128 + signal.SIGTERM), (signal.SIGINT, -signal.SIGINT))
        for (number, status), handles, (held, before) in itertools.product(signals, ({}, {"HANDLES": "1"}), (("view", []), ("publish", ["view"] * 6))):
            with self.subTest(number, held=held, **handles):
                self.reset()
                (self.folder / "held").unlink(missing_ok=True)
                (self.folder / "hold").write_text(held)
                process = subprocess.Popen(command, cwd=self.repository, env={**self.environment, **handles}, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
                self.addCleanup(process.communicate)
                self.addCleanup(process.kill)
                self.wait_until((self.folder / "held").exists)
                client = int(subprocess.check_output(["ps", "-o", "pid=", "--ppid", str(process.pid)], text=True))
                process.send_signal(number)
                self.assertEqual(process.wait(timeout=20), status)
                # The client does not go on alone, and its cache is gone.
                self.assertFalse(alive(client))
                self.assertEqual((self.commands(), self.packages()), ([*before, held], {}))
                self.assertEqual(self.caches(), [])
        # A signal also ends a pause.
        self.reset()
        (self.folder / "hold").unlink()
        process = subprocess.Popen(command, cwd=self.repository, env={**self.environment, "HIDDEN": "9"}, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
        self.addCleanup(process.communicate)
        self.addCleanup(process.kill)
        self.wait_until(lambda: len(self.calls()) == 9)
        process.send_signal(signal.SIGTERM)
        self.assertEqual(process.wait(timeout=4), 128 + signal.SIGTERM)
        self.assertEqual(self.commands(), ["view"] * 6 + ["publish"] * 2 + ["view"])

    def wait_until(self, happened):
        end = time.monotonic() + 20
        while not happened():
            self.assertLess(time.monotonic(), end)
            time.sleep(0.01)

    # @mara verifies REQ-NPM-CLIENT
    # @mara verifies REQ-NPM-PUBLISH
    def test_pnpm_does_the_same(self):
        settings = self.repository / "dev.toml"
        settings.write_text('format = 1\n[extension.npm]\nclient = "pnpm"\n')
        ran = self.publish("--dry-run")
        self.assertEqual((ran.returncode, self.packages()), (0, {}), ran.stderr)
        self.reset()
        ran = self.publish(pnpm_config_dry_run="true", PNPM_CONFIG_TAG="beta")
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertEqual(self.packages(), {f"{name}@1.2.3": "latest" for name in NAMES})
        self.assertEqual({call.split()[0] for call in self.calls()}, {"pnpm"})
        self.assertNotIn("_dry_run", (self.folder / "settings").read_text())
        ran = self.publish()
        self.assertEqual((ran.returncode, ran.stdout), (0, "".join(f"npm already has {name}@1.2.3\n" for name in NAMES)), ran.stderr)
        self.assertEqual(self.run_program("check", *NAMES, "other").stderr.split(" yet")[0], "dev-npm: npm does not have other")

        # Nothing starts with a pnpm that would lose the registry, or with settings that are wrong.
        self.reset()
        for command in (("publish", "1.2.3", self.tarballs), ("check", "other")):
            for version in ("11.29.1", "12.0.0"):
                ran = self.run_program(*command, PNPM=version)
                self.assertEqual(ran.returncode, 1)
                self.assertIn(f"pnpm {version} is too old. dev-npm needs pnpm 12.1.0 or later", ran.stderr)
            ran = self.run_program(*command, PNPM="")
            self.assertEqual(ran.returncode, 1)
            self.assertIn("Cannot read the version of pnpm", ran.stderr)
        ran = self.run_program("check", "other", PNPM="12.1.0")
        self.assertIn("npm does not have other yet", ran.stderr)
        self.reset()
        settings.write_text('format = 1\n[extension.npm]\ntag = "beta"\n')
        ran = self.publish()
        self.assertEqual(ran.returncode, 2)
        self.assertIn(f'{settings}: extension.npm has the unknown key "tag"', ran.stderr)
        self.assertEqual(self.calls(), [])

    def test_missing_client_is_explained(self):
        (self.folder / "bin/npm").unlink()
        tools = self.folder / "tools"
        tools.mkdir()
        for name in ("tar", "gzip"):
            (tools / name).symlink_to(shutil.which(name))
        ran = self.publish(PATH=str(tools))
        self.assertEqual((ran.returncode, ran.stdout), (1, ""))
        self.assertIn("dev-npm: Cannot run npm: it is not on the PATH", ran.stderr)

    # @mara verifies REQ-NPM-PUBLISH
    def test_dry_run_publishes_nothing(self):
        ran = self.publish("--dry-run")
        self.assertEqual((ran.returncode, self.packages()), (0, {}), ran.stderr)
        self.assertEqual(len(self.published()), 3)
        for options in self.published():
            self.assertLessEqual({"--access=public", "--tag=latest", "--dry-run=true"}, set(options))

    # @mara verifies REQ-NPM-PUBLISH
    def test_tag_never_moves_to_a_lower_version(self):
        # The new version, its usual tag, and for each package the version that has this tag, with the tag to expect.
        cases = [
            ("1.2.3", "latest", {"1.2.2": "latest", "1.10.0": "old", "1.2.3-rc.1": "latest"}),
            ("1.10.0", "latest", {"1.9.9": "latest", "2.0.0": "old", "1.10.1-rc.1": "old"}),
            ("1.2.3-rc.10", "next", {"1.2.3-rc.9": "next", "1.2.3": "old", "1.2.3-rc.10.0": "old"}),
            ("1.2.3-1", "next", {"1.2.3-rc": "old", "1.2.3-0": "next", "1.2.2": "next"}),
        ]
        for version, usual, others in cases:
            with self.subTest(version):
                self.reset()
                self.write_tarballs(version)
                for name, other in zip(NAMES, others):
                    self.put(name, other, usual)
                ran = self.publish(version=version)
                self.assertEqual(ran.returncode, 0, ran.stderr)
                expected = {f"{name}@{version}": tag for name, tag in zip(NAMES, others.values())}
                self.assertEqual({name: tag for name, tag in self.packages().items() if name in expected}, expected)
        # Nothing has the tag `next` yet, and then something that is no version has it.
        self.reset()
        self.put(NAMES[0], "1.0.0")
        self.assertEqual(self.publish(version="1.2.3-1").returncode, 0)
        self.assertEqual(self.packages()[f"{NAMES[0]}@1.2.3-1"], "next")
        self.reset()
        self.write_tarballs("1.2.3")
        self.put(NAMES[2], "strange")
        self.refuses("Not a version: strange")

    # @mara verifies REQ-NPM-PUBLISH
    def test_environment_does_not_change_what_is_published(self):
        kept = {"npm_config_//registry.npmjs.org/:_authToken": "secret", "NPM_CONFIG_HTTPS_PROXY": "http://127.0.0.1:9"}
        dropped = {"npm_config_dry_run": "true", "NPM_CONFIG_TAG": "beta", "npm_config_access": "restricted", "npm_config_prefer-offline": "true", "TAR_OPTIONS": "--exclude=*", "GZIP": "-9"}
        environment = {**self.environment, **kept, **dropped, "CDPATH": self.misleading_cdpath()}
        # The relative path of the tarballs, and then that of the program.
        beside = pathlib.Path(os.environ["DEV_NPM"])
        for words, folder in (((beside, "publish", "1.2.3", "npm"), self.folder), ((f"./{beside.name}", "publish", "1.2.3", self.tarballs), beside.parent)):
            with self.subTest(words):
                self.reset()
                ran = self.run_script(*words, cwd=folder, env=environment)
                self.assertEqual(ran.returncode, 0, ran.stderr)
                self.assertEqual(self.packages(), {f"{name}@1.2.3": "latest" for name in NAMES})
                for settings in (self.folder / "settings").read_text().splitlines():
                    self.assertEqual(json.loads(settings), sorted([*kept, "npm_config_cache", "npm_config_userconfig"]))
