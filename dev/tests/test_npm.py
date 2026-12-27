"""Checks the npm packages: how they are packed, installed and published, and that nobody notices the launcher."""
import hashlib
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

from support import DevTest

ROOT = pathlib.Path(__file__).resolve().parents[2]
PACK = ROOT / "scripts/pack-npm.sh"
PACK_RELEASE = ROOT / "scripts/pack-release.sh"
PUBLISH = ROOT / "scripts/publish-npm.sh"
CHECK = ROOT / "scripts/check-npm.sh"
# What `clang` calls the processors.
TARGETS = {"x64": "x86_64-linux-gnu", "arm64": "aarch64-linux-gnu"}
OWN, OTHER = ("arm64", "x64") if platform.machine() == "aarch64" else ("x64", "arm64")
FOLDERS = {"x64": "x86_64", "arm64": "arm64"}
# The order in which they are published.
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

# Stands in for npm, which publishes, and for curl, which asks the registry. It keeps the packages of
# the registry in the folder FAKE. STOP is the number of the call at which it kills the whole script,
# and `before` or `after` the call had its effect. The file `offline` holds the name of a package about
# which the registry answers with an error.
NPM = f"""#!{sys.executable} -IS
import atexit, base64, hashlib, json, os, pathlib, re, signal, sys
fake = pathlib.Path(os.environ["FAKE"])
with open(fake / "calls", "a") as calls:
    print(pathlib.Path(sys.argv[0]).name, *sys.argv[1:], file=calls)
number = len((fake / "calls").read_text().splitlines())
def stop(when):
    if os.environ.get("STOP") == f"{{number}} {{when}}":
        os.killpg(0, signal.SIGKILL)
stop("before")
atexit.register(stop, "after")
packages = json.loads((fake / "packages").read_text())
if sys.argv[0].endswith("curl"):
    # Without -q first, curl reads a file with settings.
    prefix = "https://registry.npmjs.org/@convesoft%2f"
    if sys.argv[1] != "-q" or not sys.argv[-1].startswith(prefix):
        sys.exit("another registry")
    name = "@convesoft/" + sys.argv[-1].removeprefix(prefix)
    answer = pathlib.Path(sys.argv[sys.argv.index("-o") + 1])
    offline = fake / "offline"
    if offline.exists() and offline.read_text() == name:
        answer.write_text("{{}}")
        print(503, end="")
        sys.exit()
    about = {{"versions": {{}}, "dist-tags": {{}}}}
    for key, package in packages.items():
        if key.rsplit("@", 1)[0] != name:
            continue
        if package["hidden"]:
            package["hidden"] -= 1
            continue
        version = key.rsplit("@", 1)[1]
        about["versions"][version] = {{"dist": {{}} if package["integrity"] is None else {{"integrity": package["integrity"]}}}}
        about["dist-tags"][package["tag"]] = version
    (fake / "packages").write_text(json.dumps(packages))
    answer.write_text(json.dumps(about if about["versions"] else {{"error": "Not found"}}))
    print(200 if about["versions"] else 404, end="")
    sys.exit()
settings = [name for name in os.environ if name.lower().startswith("npm_config_")]
(fake / "settings").write_text(json.dumps(sorted(settings)))
if "--@convesoft:registry=https://registry.npmjs.org/" not in sys.argv:
    sys.exit("another registry")
if sys.argv[1] == "publish":
    file = pathlib.Path(sys.argv[2])
    options = dict(word.split("=", 1) for word in sys.argv[3:])
    name = "@convesoft/" + "@".join(re.fullmatch(r"convesoft-(dev|dev-linux-x64|dev-linux-arm64)-(\\d.*)[.]tgz", file.name).groups())
    if options["--dry-run"] == "false":
        if name in packages:
            sys.exit("npm error code E403")
        content = base64.b64encode(hashlib.sha512(file.read_bytes()).digest()).decode()
        hidden = int(os.environ.get("HIDDEN", "0"))
        packages[name] = {{"integrity": "sha512-" + content, "tag": options["--tag"], "hidden": hidden}}
        (fake / "packages").write_text(json.dumps(packages))
else:
    sys.exit("unknown command")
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
    def program(self, cpu, version="1.2.3"):
        """Compiles a program for `cpu` that prints `version`. Only the one for this machine can run."""
        file = self.folder / f"{cpu}-{version}"
        if not file.exists():
            code = f'int puts(const char *); int main(void) {{ puts("dev {version}"); return 0; }}'
            # Without the C library of the other processor, there is only an object file. It has the same header.
            options = [] if cpu == OWN else ["-c", f"--target={TARGETS[cpu]}"]
            subprocess.run(["clang", *options, "-x", "c", "-", "-o", file], input=code, text=True, check=True)
        return file

    def build(self, cpu, program, version="1.2.3"):
        """Writes what scripts/build.sh writes for `cpu`."""
        folder = self.folder / FOLDERS[cpu]
        folder.mkdir(exist_ok=True)
        shutil.copy(program, folder / "dev")
        # An artifact of a workflow does not keep the mode.
        (folder / "dev").chmod(0o644)
        (folder / "THIRD-PARTY-NOTICES.txt").write_text(f"notices {FOLDERS[cpu]}\n")
        checksum = hashlib.sha256((folder / "dev").read_bytes()).hexdigest()
        (folder / "VERSION").write_text(f"dev {version}\n{checksum}  -\n")

    def pack(self, *version, script=PACK, **options):
        """Packs what is built. Returns the folder of the tarballs."""
        self.packed = self.run_script(script, self.folder, *version, **options)
        return self.folder / "npm"

    def pack_both(self, version="1.2.3"):
        for cpu in FOLDERS:
            self.build(cpu, self.program(cpu, version), version)
        tarballs = self.pack(version)
        self.assertEqual(self.packed.returncode, 0, self.packed.stderr)
        return tarballs

    def install(self, *tarballs, prefix="prefix"):
        """Installs `tarballs` like `npm install -g`, without a network. Returns the command `dev`."""
        words = ["npm", "install", "-g", "--offline", "--no-audit", "--no-fund", "--prefix", self.folder / prefix, *tarballs]
        ran = self.run_script(*words)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        return self.folder / prefix / "bin/dev"

    def install_probe(self, prefix="prefix"):
        """Installs the packages, and puts the probe in the place of the program. Returns both paths."""
        tarballs = self.pack_both()
        installed = self.install(tarballs / "convesoft-dev-1.2.3.tgz", tarballs / f"convesoft-dev-linux-{OWN}-1.2.3.tgz", prefix=prefix)
        program = self.folder / prefix / f"lib/node_modules/@convesoft/dev-linux-{OWN}/1.2.3/dev"
        self.assertTrue(program.exists())
        script(program, PROBE)
        return installed, program

    # @mara verifies REQ-NPM-PACKAGES
    def test_packages_hold_the_program_and_its_licences(self):
        tarballs = self.pack_both()
        files = {name: tarballs / f"convesoft-{name.removeprefix('@convesoft/')}-1.2.3.tgz" for name in NAMES}
        self.assertEqual(sorted(tarballs.iterdir()), sorted(files.values()))
        common = {"LICENSE-APACHE": 0o644, "LICENSE-MIT": 0o644, "package.json": 0o644}
        for name, file in files.items():
            with self.subTest(name), tarfile.open(file) as tar:
                modes = {member.name.removeprefix("package/"): member.mode for member in tar}
                manifest = json.load(tar.extractfile("package/package.json"))
                self.assertEqual((manifest["name"], manifest["version"]), (name, "1.2.3"))
                if name == "@convesoft/dev":
                    self.assertEqual(modes, {**common, "README.md": 0o644, "dev.sh": 0o755})
                    self.assertEqual(manifest["optionalDependencies"], {other: "1.2.3" for other in NAMES[:2]})
                    self.assertNotIn("dependencies", manifest)
                    continue
                cpu = name.rsplit("-", 1)[1]
                self.assertEqual(modes, {**common, "THIRD-PARTY-NOTICES.txt": 0o644, "1.2.3/dev": 0o755})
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

        self.build(OTHER, self.program(OWN))
        refuses(f"{FOLDERS[OTHER]}/dev is not a program for {OTHER}.")
        other = self.program(OTHER, "1.2.4")
        entries = sorted(os.listdir(self.folder))
        self.build(OTHER, other, "1.2.4")
        refuses(f"{FOLDERS[OTHER]}/VERSION does not say that the program beside it has the version 1.2.3")
        # This program came without its own file VERSION.
        self.build(OTHER, self.program(OTHER))
        shutil.copy(other, self.folder / FOLDERS[OTHER] / "dev")
        refuses(f"{FOLDERS[OTHER]}/VERSION does not say that the program beside it has the version 1.2.3")

    def test_release_has_the_archives_and_their_checksums(self):
        version = subprocess.check_output([ROOT / "scripts/version.sh"], text=True).strip()
        for cpu in TARGETS:
            self.build(cpu, self.program(cpu, version), version)
        ran = self.run_script(PACK_RELEASE, self.folder, env={**self.environment, "CDPATH": self.misleading_cdpath()})
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertEqual(len(list((self.folder / "npm").iterdir())), 3)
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
            self.build(cpu, self.program(cpu, "99.0.0"), "99.0.0")
        ran = self.run_script(PACK_RELEASE, self.folder)
        self.assertEqual(ran.returncode, 1)
        self.assertIn(f"The program has the version 99.0.0, not {version}", ran.stderr)
        self.assertEqual(sorted(os.listdir(release)), ["SHA256SUMS", *names])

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

    # @mara verifies REQ-NPM-TRANSPARENT
    def test_installed_command_passes_the_process_tests(self):
        version = subprocess.check_output([self.dev, "--version"], text=True).split()[1]
        self.build(OWN, self.dev, version)
        self.build(OTHER, self.program(OTHER, version), version)
        # A program that scripts/build.sh built has this file.
        recorded = pathlib.Path(self.dev).parent / "VERSION"
        if recorded.exists():
            shutil.copy(recorded, self.folder / FOLDERS[OWN])
        tarballs = self.pack()
        self.assertEqual(self.packed.returncode, 0, self.packed.stderr)
        installed = self.install(*(tarballs / f"convesoft-{name}-{version}.tgz" for name in ("dev", f"dev-linux-{OWN}")))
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
        script(self.folder / "bin/npm", NPM)
        script(self.folder / "bin/curl", NPM)
        script(self.folder / "bin/sleep", "#!/bin/sh\necho sleep >>\"$FAKE/sleeps\"\n")
        self.environment["PATH"] = f"{self.folder / 'bin'}:{self.environment['PATH']}"
        self.environment["FAKE"] = str(self.folder)
        self.reset()

    def tarball(self, name, version="1.2.3"):
        return self.tarballs / f"convesoft-{name.removeprefix('@convesoft/')}-{version}.tgz"

    def write_tarballs(self, version):
        for name in NAMES:
            self.tarball(name, version).write_text(f"content of {name}")

    def put(self, name, version, tag="latest", integrity="sha512-other"):
        """Puts a package into the registry."""
        packages = json.loads((self.folder / "packages").read_text())
        packages[f"{name}@{version}"] = {"integrity": integrity, "tag": tag, "hidden": 0}
        (self.folder / "packages").write_text(json.dumps(packages))

    def published(self):
        """The options of each call that published."""
        return [call.split()[3:] for call in self.calls() if call.startswith("npm publish")]

    def reset(self):
        (self.folder / "packages").write_text("{}")
        (self.folder / "calls").write_text("")

    def packages(self):
        """The versions in the registry with their dist-tags, in the order in which they came."""
        return {name: package["tag"] for name, package in json.loads((self.folder / "packages").read_text()).items()}

    def calls(self):
        return (self.folder / "calls").read_text().splitlines()

    def publish(self, *words, version="1.2.3", **environment):
        words = (PUBLISH, version, self.tarballs, *words)
        return self.run_script(*words, env={**self.environment, **environment}, start_new_session=True)

    # @mara verifies REQ-NPM-PUBLISH
    def test_publish_can_be_repeated_after_any_stop(self):
        everything = {f"{name}@1.2.3": "latest" for name in NAMES}
        ran = self.publish()
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertEqual(list(self.packages().items()), list(everything.items()))
        calls = self.calls()
        self.assertEqual([call.split()[0] for call in calls], ["curl"] * 3 + ["npm", "curl"] * 3)
        for number in range(1, len(calls) + 1):
            for when in ("before", "after"):
                with self.subTest(call=calls[number - 1], when=when):
                    self.reset()
                    self.assertEqual(self.publish(STOP=f"{number} {when}").returncode, -signal.SIGKILL)
                    ran = self.publish()
                    self.assertEqual(ran.returncode, 0, ran.stderr)
                    # The fake refuses a second publish, and a dictionary keeps the order.
                    self.assertEqual(list(self.packages().items()), list(everything.items()))

    def test_check_names_the_packages_that_npm_lacks(self):
        ran = self.run_script(CHECK)
        self.assertEqual(ran.returncode, 1)
        self.assertIn(f"npm does not have {' '.join(NAMES)} yet", ran.stderr)
        for name in NAMES:
            self.put(name, "0.0.0", "bootstrap")
        ran = self.run_script(CHECK)
        self.assertEqual((ran.returncode, ran.stderr), (0, ""))
        (self.folder / "offline").write_text(NAMES[1])
        ran = self.run_script(CHECK)
        self.assertEqual(ran.returncode, 1)
        self.assertIn(f"Cannot read {NAMES[1]} on npm: it answered with 503", ran.stderr)

    # @mara verifies REQ-NPM-PUBLISH
    def test_publish_refuses_content_that_is_not_the_same(self):
        messages = {"sha512-other": "with other content", None: "but shows no checksum to compare", " ": "but shows no checksum to compare"}
        for name in NAMES:
            for integrity, message in messages.items():
                with self.subTest(name, integrity=integrity):
                    self.reset()
                    self.put(name, "1.2.3", integrity=integrity)
                    ran = self.publish()
                    self.assertEqual(ran.returncode, 1)
                    self.assertIn(f"npm already has {name}@1.2.3", ran.stderr)
                    self.assertIn(message, ran.stderr)
                    self.assertEqual(self.published(), [])

    # @mara verifies REQ-NPM-PUBLISH
    def test_publish_waits_until_npm_shows_a_package(self):
        self.assertEqual(self.publish(HIDDEN="3").returncode, 0)
        self.assertEqual((self.folder / "sleeps").read_text().count("sleep"), 9)
        # npm that never shows the first package ends the wait, and the main package stays away.
        self.reset()
        ran = self.publish(HIDDEN="1000")
        self.assertEqual(ran.returncode, 1)
        self.assertIn("Run this again later", ran.stderr)
        self.assertEqual(list(self.packages()), [f"{NAMES[0]}@1.2.3"])
        # An answer other than "not found" is not a missing package.
        for name in NAMES:
            with self.subTest(name):
                self.reset()
                (self.folder / "offline").write_text(name)
                ran = self.publish()
                self.assertEqual((ran.returncode, self.published()), (1, []))
                self.assertIn(f"Cannot read {name} on npm: it answered with 503", ran.stderr)

    # @mara verifies REQ-NPM-PUBLISH
    def test_dry_run_publishes_nothing(self):
        ran = self.publish("--dry-run")
        self.assertEqual((ran.returncode, self.packages()), (0, {}), ran.stderr)
        self.assertEqual(len(self.published()), 3)
        for options in self.published():
            self.assertLessEqual({"--access=public", "--tag=latest", "--dry-run=true"}, set(options))
        for words in (("--dryrun",), ("--dry-run", "more")):
            self.assertEqual(self.publish(*words).returncode, 2)
        self.assertEqual(self.publish(version="1.2").returncode, 2)
        # This version has no tarballs.
        self.assertNotEqual(self.publish(version="1.2.4").returncode, 0)
        self.assertEqual(self.packages(), {})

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
        self.put(NAMES[2], "strange")
        self.assertEqual((self.publish().returncode, self.published()), (1, []))

    # @mara verifies REQ-NPM-PUBLISH
    def test_environment_does_not_change_what_is_published(self):
        kept = {"npm_config_//registry.npmjs.org/:_authToken": "secret", "NPM_CONFIG_HTTPS_PROXY": "http://127.0.0.1:9"}
        dropped = {"npm_config_dry_run": "true", "NPM_CONFIG_TAG": "beta", "npm_config_access": "restricted", "npm_config_prefer-offline": "true"}
        environment = {**self.environment, **kept, **dropped, "CDPATH": self.misleading_cdpath()}
        # The relative path of the tarballs, and then that of the script.
        for words, folder in (((PUBLISH, "1.2.3", "npm"), self.folder), (("scripts/publish-npm.sh", "1.2.3", self.tarballs), ROOT)):
            with self.subTest(words):
                self.reset()
                ran = self.run_script(*words, cwd=folder, env=environment)
                self.assertEqual(ran.returncode, 0, ran.stderr)
                self.assertEqual(self.packages(), {f"{name}@1.2.3": "latest" for name in NAMES})
                settings = json.loads((self.folder / "settings").read_text())
                self.assertEqual(settings, sorted([*kept, "npm_config_cache", "npm_config_userconfig"]))
