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
REGISTRY = ROOT / "dev/tests/npm_tarball_registry.py"
# What `clang` calls the processors.
TARGETS = {"x64": "x86_64-linux-gnu", "arm64": "aarch64-linux-gnu"}
OWN, OTHER = ("arm64", "x64") if platform.machine() == "aarch64" else ("x64", "arm64")
FOLDERS = {"x64": "linux-x64", "arm64": "linux-arm64"}
COMMANDS = ("dev", "dev-npm", "dev-cargo")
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
# the file `held` that it began. Like pnpm 12.12.1 to 12.26, `pnpm` says on standard output how it logs in as
# a workflow. The file `workflow` holds the command of each call that could do so.
CLIENT = f"""#!{sys.executable} -IS
import atexit, base64, hashlib, json, os, pathlib, signal, sys, tarfile, time
fake = pathlib.Path(os.environ["FAKE"])
client = pathlib.Path(sys.argv[0]).name
if client in ("npm", "pnpm") and (os.environ.get("COREPACK_ENABLE_PROJECT_SPEC") != "0" or os.environ.get("COREPACK_ENABLE_AUTO_PIN") != "0"):
    print("corepack project spec not disabled", file=sys.stderr)
    sys.exit(9)
if sys.argv[1:] == ["--version"] and client == "npm" or sys.argv[1:] == ["--version", "--config.pm-on-fail=ignore"] and client == "pnpm":
    print(os.environ.get("PNPM", "12.30.1"))
    sys.exit()
if "--version" in sys.argv[1:]:
    print("would start the pnpm in packageManager", file=sys.stderr)
    sys.exit(9)
with open(fake / "calls", "a") as calls:
    print(client, *sys.argv[1:], file=calls)
with open(fake / "settings", "a") as settings:
    print(json.dumps(sorted(name for name in os.environ if name.lower().startswith(("npm_config_", "pnpm_config_")) or name in ("TAR_OPTIONS", "GZIP"))), file=settings)
can_log_in = [name for name in ("GITHUB_ACTIONS", "ACTIONS_ID_TOKEN_REQUEST_URL", "ACTIONS_ID_TOKEN_REQUEST_TOKEN", "NPM_ID_TOKEN") if name in os.environ]
if can_log_in:
    with open(fake / "workflow", "a") as workflow:
        print(sys.argv[1], *can_log_in, file=workflow)
    if client == "pnpm" and sys.argv[1] in ("dist-tag", "publish"):
        print("GET https://token.example/?audience=npm 200 1ms" if len(can_log_in) > 1 else "[WARN] Skipped OIDC: Incorrect permissions")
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
    if any(options.get(key) != "https://registry.npmjs.org/" for key in registries) or (client == "npm" and options.get("--scope") != "") or (client == "pnpm" and options.get("--config.pm-on-fail") != "ignore"):
        refuse("another registry or packageManager")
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
    """Packs a copy of this repository, with the programs that a test gives."""

    def setUp(self):
        super().setUp()
        self.source = self.folder / "R&D files"
        for name in ("docs", "scripts", "npm/package", "cargo/package"):
            shutil.copytree(ROOT / name, self.source / name)
        (self.source / "dev").mkdir()
        for name in ("dev.toml", "README.md", "LICENSE-APACHE", "LICENSE-MIT", "dev/help.blood"):
            shutil.copy(ROOT / name, self.source / name)
        git("init", "-q", cwd=self.source)
        git("remote", "add", "origin", "git@github.com:convesoft/dev.git", cwd=self.source)
        (self.folder / "bin").mkdir()
        for command, program in (("dev", self.dev), ("dev-npm", os.environ["DEV_NPM"]), ("dev-cargo", os.environ["DEV_CARGO"])):
            (self.folder / "bin" / command).symlink_to(program)
        self.environment["PATH"] = f"{self.folder / 'bin'}:{self.environment['PATH']}"

    def program(self, cpu, version="1.2.3", command="dev"):
        """Compiles a program for `cpu` that prints `version`. Only the one for this machine can run."""
        file = self.folder / f"{command}-{cpu}-{version}"
        if not file.exists():
            code = f'int puts(const char *); int main(void) {{ puts("{command} {version}"); return 0; }}'
            # Without the C library of the other processor, there is only an object file. It has the same header.
            options = [] if cpu == OWN else ["-c", f"--target={TARGETS[cpu]}"]
            subprocess.run(["clang", *options, "-x", "c", "-", "-o", file], input=code, text=True, check=True)
        return file

    def build(self, version="1.2.3", own=None):
        """Writes what scripts/build.sh writes for both processors. `own` holds the programs for this one."""
        for cpu, folder in FOLDERS.items():
            built = self.source / "dist" / folder
            built.mkdir(parents=True, exist_ok=True)
            for command in COMMANDS:
                program = own[command] if own and cpu == OWN else self.program(cpu, version, command)
                shutil.copy(program, built / command)
                # An artifact of a workflow does not keep the mode.
                (built / command).chmod(0o644)
            (built / "THIRD-PARTY-NOTICES.txt").write_text(f"notices {folder}\n")

    def pack(self, version="1.2.3", launcher="direct", **options):
        """Packs what is built as the release `version`."""
        self.assertEqual(self.run_script(self.source / "scripts/version.sh", version).returncode, 0)
        settings = (ROOT / "dev.toml").read_text()
        self.assertEqual(settings.count('launcher = "direct"'), 3)
        (self.source / "dev.toml").write_text(settings.replace('"direct"', f'"{launcher}"'))
        return self.run_script("scripts/pack-release.sh", cwd=self.source, **options)

    def packed(self, *arguments, **options):
        ran = self.pack(*arguments, **options)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        return self.source / "dist/npm"

    def pack_real(self, launcher="direct"):
        """Packs the programs under test, with others for the other processor."""
        self.version = subprocess.check_output([self.dev, "--version"], text=True).split()[1]
        self.build(self.version, {"dev": self.dev, "dev-npm": os.environ["DEV_NPM"], "dev-cargo": os.environ["DEV_CARGO"]})
        return self.packed(self.version, launcher)

    def install(self, prefix="prefix"):
        """Installs all commands as the job `install` of release.yml does. Returns the command `dev`."""
        names = ("@convesoft/dev", "@convesoft/dev-npm", "@convesoft/dev-cargo")
        words = ["npm", "install", "--global", "--no-audit", "--no-fund", "--prefix", self.folder / prefix, f"--allow-scripts={','.join(names)}", *names]
        ran = self.run_script(sys.executable, REGISTRY, self.source / "dist/npm", *words)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        return self.folder / prefix / "bin/dev"

    def names(self, command):
        """The packages of `command`, the main one last."""
        return [f"@convesoft/{command}-linux-x64", f"@convesoft/{command}-linux-arm64", f"@convesoft/{command}"]

    def install_probe(self, prefix="prefix"):
        """Installs the packages with a shell launcher, and puts the probe in the place of the program. Returns both paths."""
        self.build()
        self.packed(launcher="shell")
        installed = self.install(prefix)
        program = self.folder / prefix / f"lib/node_modules/@convesoft/dev/node_modules/@convesoft/dev-linux-{OWN}/1.2.3/dev"
        self.assertTrue(program.exists())
        script(program, PROBE)
        return installed, program

    # @mara verifies REQ-NPM-PACK
    # @mara verifies REQ-NPM-DOCS
    def test_packages_hold_the_program_the_pages_and_the_licences(self):
        self.build()
        tarballs = self.packed()
        files = {name: tarballs / f"convesoft-{name.removeprefix('@convesoft/')}-1.2.3.tgz" for command in COMMANDS for name in self.names(command)}
        self.assertEqual(sorted(tarballs.iterdir()), sorted(files.values()))
        common = {"LICENSE-APACHE": 0o644, "LICENSE-MIT": 0o644, "package.json": 0o644}
        for name, file in files.items():
            with self.subTest(name), tarfile.open(file) as tar:
                modes = {member.name.removeprefix("package/"): member.mode for member in tar}
                manifest = json.load(tar.extractfile("package/package.json"))
                self.assertEqual((manifest["name"], manifest["version"], manifest["license"]), (name, "1.2.3", "MIT OR Apache-2.0"))
                self.assertEqual(manifest["repository"]["url"], "git+https://github.com/convesoft/dev.git")
                self.assertNotIn("dependencies", manifest)
                command = "dev-cargo" if name.startswith("@convesoft/dev-cargo") else "dev-npm" if name.startswith("@convesoft/dev-npm") else "dev"
                if name == f"@convesoft/{command}":
                    pages = {f"docs/{page}": 0o644 for page in [*os.listdir(ROOT / "docs"), "VERSION"]} if command == "dev" else {}
                    self.assertEqual(modes, {**common, **pages, "README.md": 0o644, "install.sh": 0o644, f"bin/{command}": 0o755})
                    if pages:
                        self.assertEqual(tar.extractfile("package/docs/VERSION").read(), b"dev 1.2.3\n")
                    readme = ROOT / ("README.md" if command == "dev" else "npm/package/README.md" if command == "dev-npm" else "cargo/package/README.md")
                    self.assertEqual(tar.extractfile("package/README.md").read(), readme.read_bytes())
                    self.assertEqual(manifest["bin"], {command: f"bin/{command}"})
                    self.assertEqual(manifest["optionalDependencies"], {other: "1.2.3" for other in self.names(command)[:2]})
                    continue
                cpu = name.rsplit("-", 1)[1]
                self.assertEqual(modes, {**common, "THIRD-PARTY-NOTICES.txt": 0o644, f"1.2.3/{command}": 0o755})
                self.assertEqual((manifest["os"], manifest["cpu"]), (["linux"], [cpu]))
                self.assertFalse({"libc", "scripts"} & set(manifest))
                self.assertEqual(tar.extractfile("package/THIRD-PARTY-NOTICES.txt").read().decode(), f"notices {FOLDERS[cpu]}\n")

    # @mara verifies REQ-NPM-DOCS
    def test_page_that_npm_leaves_out_is_refused(self):
        self.build()
        (self.source / "docs/link.md").symlink_to("index.mara.md")
        ran = self.pack()
        self.assertEqual(ran.returncode, 1)
        self.assertIn("docs/link.md is a link, and npm packs none.", ran.stderr)
        self.assertFalse((self.source / "docs/VERSION").exists())

    def test_release_has_the_archives_and_their_checksums(self):
        self.build()
        self.packed(env={**self.environment, "CDPATH": self.misleading_cdpath()}, umask=0o077)
        # A `dev` near the checkout would take these docs for its own.
        self.assertFalse((self.source / "docs/VERSION").exists())
        self.assertEqual(len(list((self.source / "dist/npm").iterdir())), 9)
        release = self.source / "dist/release"
        names = [f"dev-1.2.3-linux-{cpu}.tar.gz" for cpu in ("arm64", "x86_64")]
        self.assertEqual(sorted(os.listdir(release)), ["SHA256SUMS", *names])
        sums = [f"{hashlib.sha256((release / name).read_bytes()).hexdigest()}  {name}\n" for name in names]
        self.assertEqual((release / "SHA256SUMS").read_text(), "".join(sums))
        for cpu, name in zip(("arm64", "x64"), names):
            with tarfile.open(release / name) as tar:
                modes = {member.name: member.mode for member in tar}
                self.assertEqual(modes, {"dev": 0o755, "THIRD-PARTY-NOTICES.txt": 0o644, "LICENSE-APACHE": 0o644, "LICENSE-MIT": 0o644})
                self.assertEqual(tar.extractfile("dev").read(), self.program(cpu).read_bytes())

        # Programs of another version than this checkout are refused, and the earlier files stay.
        ran = self.pack("1.2.4")
        self.assertEqual(ran.returncode, 1)
        self.assertIn("does not have the version 1.2.4", ran.stderr)
        self.assertEqual(sorted(os.listdir(release)), ["SHA256SUMS", *names])
        self.assertEqual(sorted(os.listdir(self.source / "dist")), ["linux-arm64", "linux-x64", "npm", "release"])

    # @mara verifies REQ-NPM-TRANSPARENT
    # @mara verifies ADR-NPM-OWN-LAUNCHER
    def test_installed_commands_are_the_programs(self):
        """Nothing stands between the caller and the program, because the command is the program."""
        self.pack_real()
        installed = self.install()
        for command, program in (("dev", self.dev), ("dev-npm", os.environ["DEV_NPM"]), ("dev-cargo", os.environ["DEV_CARGO"])):
            with self.subTest(command):
                self.assertEqual(installed.with_name(command).read_bytes(), pathlib.Path(program).read_bytes())
                ran = self.run_script(installed.with_name(command), "--version")
                self.assertEqual((ran.returncode, ran.stdout, ran.stderr), (0, f"{command} {self.version}\n", ""))

    # @mara verifies REQ-HELP-DOCS
    # @mara verifies REQ-NPM-DOCS
    # @mara verifies ADR-DOCS-LOOKUP
    def test_help_names_the_installed_docs(self):
        self.pack_real()
        version = self.version
        web = f"https://github.com/convesoft/dev/tree/v{version}/docs"

        def names(command, **environment):
            ran = self.run_script(command, "--help", env={**self.environment, **environment})
            self.assertEqual((ran.returncode, ran.stderr), (0, ""))
            return ran.stdout.split("Documentation of this version:\n  ")[1].rstrip("\n")

        installed = self.install()
        scope = self.folder.resolve() / "prefix/lib/node_modules/@convesoft"
        docs = scope / "dev/docs"
        self.assertEqual(names(installed), str(docs))
        self.assertEqual((docs / "VERSION").read_text(), f"dev {version}\n")
        self.assertTrue((docs / "index.mara.md").is_file())

        # pnpm and mise keep each package in a folder of its own, and link the command to it.
        main = self.folder.resolve() / "store/main/node_modules/@convesoft"
        shutil.copytree(scope / "dev", main / "dev")
        (self.folder / "linked").symlink_to(main / "dev/bin/dev")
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
            return {line.partition("=")[0] for line in ran.stdout.split("\0")}

        self.assertEqual(variables(installed), variables(self.dev))

        # The program alone, docs of another version, and no docs.
        self.assertEqual(names(self.dev), web)
        (docs / "VERSION").write_text("dev 0.0.1\n")
        self.assertEqual(names(installed), web)
        shutil.rmtree(docs)
        self.assertEqual(names(installed), web)

    # The rest checks the launcher "shell", which other repositories use, with the packages of this one.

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
            **dict.fromkeys((b"platform", b"names", b"name", b"folder", b"file", b"program"), b"mine"),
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
        self.pack_real("shell")
        installed = self.install()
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
    def test_program_of_another_version_does_not_run(self):
        self.build()
        self.packed(launcher="shell")
        installed = self.install()
        own = self.folder / f"prefix/lib/node_modules/@convesoft/dev/node_modules/@convesoft/dev-linux-{OWN}"
        # The right version lies further up, behind another one.
        above = self.folder / f"prefix/node_modules/@convesoft/dev-linux-{OWN}"
        shutil.copytree(own, above)
        (own / "1.2.3").rename(own / "1.2.4")
        ran = self.run_script(installed, "--version")
        self.assertEqual((ran.returncode, ran.stdout), (0, "dev 1.2.3\n"), ran.stderr)
        shutil.rmtree(above)
        ran = self.run_script(installed, "--version")
        self.assertEqual((ran.returncode, ran.stdout), (127, ""))
        self.assertIn(f"@convesoft/dev-linux-{OWN}@1.2.3 is missing", ran.stderr)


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
    def test_check_without_a_name_takes_the_packages_in_dev_toml(self):
        ran = self.run_program("check")
        self.assertEqual((ran.returncode, self.calls()), (1, []))
        self.assertIn("dev.toml names no package. Name them after check", ran.stderr)
        package = '[[extension.npm.package]]\nname = "{}"\n'
        platforms = 'platforms = ["linux-x64", "linux-arm64"]\nprogram = "dist/{platform}/tool"\n'
        (self.repository / "dev.toml").write_text("format = 1\n" + package.format("@me/tool") + platforms + package.format("library"))
        names = ["@me/tool-linux-x64", "@me/tool-linux-arm64", "@me/tool", "library"]
        ran = self.run_program("check")
        self.assertEqual(ran.returncode, 1)
        self.assertIn(f"npm does not have {' '.join(names)} yet", ran.stderr)
        # Names replace those in dev.toml.
        self.assertIn("npm does not have other yet", self.run_program("check", "other").stderr)
        for name in names:
            self.put(name, "0.0.0", "bootstrap")
        ran = self.run_program("check")
        self.assertEqual((ran.returncode, ran.stderr), (0, ""))

    # @mara verifies REQ-NPM-ASK
    # @mara verifies REQ-NPM-PUBLISH
    def test_old_answer_of_the_client_does_not_count(self):
        """npm has an answer in its cache for each question, and the registry fails from then on."""
        self.clear()
        self.write_tarball("a", "tool")
        self.put("tool", "1.0.0")
        cached = {**self.environment, "COREPACK_ENABLE_PROJECT_SPEC": "0", "COREPACK_ENABLE_AUTO_PIN": "0"}
        for question in (("tool@latest", "version"), ("tool@1.0.0", "dist.integrity")):
            options = ["--json", "--offline=false", "--scope=", "--registry=https://registry.npmjs.org/"]
            self.assertEqual(self.run_script("npm", "view", *question, *options, env=cached).returncode, 0)
        self.assertEqual(self.run_script("npm", "dist-tag", "ls", "tool", *options, env=cached).returncode, 0)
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
        self.assertIn("dev-npm publish [VERSION [DIRECTORY]] [--dry-run]", ran.stdout)
        cases = [
            ((), "A command is missing."),
            (("upload",), "Not a command: upload"),
            (("check", "a", "b/c"), "Not the name of a package: b/c"),
            (("check", "a", "--dry-run"), "check has no --dry-run."),
            (("publish",), "publish needs VERSION, or DEV_VERSION in the environment."),
            (("pack",), "pack needs VERSION, or DEV_VERSION in the environment."),
            (("publish", "1.2.3", self.tarballs, "more", "--dry-run"), "publish takes at most VERSION and DIRECTORY."),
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
        ran = self.publish(pnpm_config_dry_run="true", PNPM_CONFIG_TAG="beta", COREPACK_ENABLE_PROJECT_SPEC="1", COREPACK_ENABLE_AUTO_PIN="1")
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

    # @mara verifies REQ-NPM-ASK
    # @mara verifies REQ-NPM-PUBLISH
    def test_only_publishing_can_log_in_as_the_workflow(self):
        request = {"ACTIONS_ID_TOKEN_REQUEST_URL": "https://token.example/", "ACTIONS_ID_TOKEN_REQUEST_TOKEN": "secret"}
        for client in ("npm", "pnpm"):
            (self.repository / "dev.toml").write_text(f'format = 1\n[extension.npm]\nclient = "{client}"\n')
            for variables in ({"GITHUB_ACTIONS": "true"}, {"GITHUB_ACTIONS": "true", **request}, {"NPM_ID_TOKEN": "secret"}):
                with self.subTest(client=client, variables=list(variables)):
                    self.reset()
                    (self.folder / "workflow").unlink(missing_ok=True)
                    for name in NAMES:
                        self.put(name, "1.2.2")
                    # Those of the workflow that runs this test must not count.
                    self.environment = {name: value for name, value in self.environment.items() if name != "GITHUB_ACTIONS" and not name.startswith("ACTIONS_") and name != "NPM_ID_TOKEN"}
                    ran = self.publish(**variables)
                    self.assertEqual(ran.returncode, 0, ran.stderr)
                    self.assertEqual((self.folder / "workflow").read_text().splitlines(), [" ".join(["publish", *variables])] * 3)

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
    def test_publish_defaults_version_from_env_and_directory_to_dist_npm(self):
        # Put tarballs into dist/npm inside cwd and omit both VERSION and DIRECTORY.
        default_dir = self.repository / "dist/npm"
        default_dir.mkdir(parents=True)
        for tgz in self.tarballs.glob("*.tgz"):
            shutil.copy2(tgz, default_dir / tgz.name)

        # Without VERSION, DEV_VERSION supplies it and DIRECTORY defaults to dist/npm.
        ran = self.run_program("publish", DEV_VERSION="1.2.3")
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertEqual(self.packages(), {f"{name}@1.2.3": "latest" for name in NAMES})

        # Explicit VERSION with omitted DIRECTORY also uses dist/npm.
        self.reset()
        ran2 = self.run_program("publish", "1.2.3")
        self.assertEqual(ran2.returncode, 0, ran2.stderr)
        self.assertEqual(self.packages(), {f"{name}@1.2.3": "latest" for name in NAMES})

        # Conflicting or invalid DEV_VERSION is refused before touching the registry.
        self.reset()
        for words, env_val, msg in (
            (("publish", "1.2.3"), "2.0.0", "Argument version 1.2.3 does not match DEV_VERSION (2.0.0)."),
            (("publish",), "", "DEV_VERSION is empty."),
            (("publish",), "1.2.3+build", "DEV_VERSION is not a valid version"),
        ):
            with self.subTest(words=words, env_val=env_val):
                bad = self.run_program(*words, DEV_VERSION=env_val)
                self.assertEqual((bad.returncode, bad.stdout), (1, ""))
                self.assertIn(msg, bad.stderr)
        self.assertEqual(self.calls(), [])

    # @mara verifies REQ-NPM-PUBLISH
    def test_dry_run_without_packed_tarballs_checks_client_and_never_passes(self):
        # Without [[extension.npm.package]] declared, missing directory explains external tarballs
        # must be supplied instead of suggesting a failing `dev-npm pack`.
        ran_ext = self.run_program("publish", "--dry-run", DEV_VERSION="1.2.3")
        self.assertEqual((ran_ext.returncode, ran_ext.stdout), (1, ""))
        self.assertIn("were not checked", ran_ext.stderr)
        self.assertIn("no [[extension.npm.package]] is declared", ran_ext.stderr)
        self.assertNotIn("Run `dev-npm pack", ran_ext.stderr)

        # With [[extension.npm.package]] declared, missing default dist/npm directory fails clearly
        # saying tarballs were not checked and names a working pack command with the folder to run it in.
        (self.repository / "dev.toml").write_text('format = 1\n[[extension.npm.package]]\nname = "@me/tool"\nfrom = "."\n')
        ran = self.run_program("publish", "--dry-run", DEV_VERSION="1.2.3")
        self.assertEqual((ran.returncode, ran.stdout), (1, ""))
        self.assertIn("were not checked", ran.stderr)
        self.assertIn(f"Run `dev-npm pack 1.2.3` in {self.repository} first.", ran.stderr)

        # Empty dist/npm directory also fails clearly with the same pack command.
        (self.repository / "dist/npm").mkdir(parents=True)
        ran_empty = self.run_program("publish", "--dry-run", DEV_VERSION="1.2.3")
        self.assertEqual((ran_empty.returncode, ran_empty.stdout), (1, ""))
        self.assertIn("were not checked", ran_empty.stderr)
        self.assertIn(f"Run `dev-npm pack 1.2.3` in {self.repository} first.", ran_empty.stderr)

        # Directory with non-tarball files (e.g. .gitkeep or repo root `.`) directs to a dedicated
        # directory without advising deletion of existing files or packing into that directory.
        (self.repository / "dist/npm/.gitkeep").write_text("")
        ran_other = self.run_program("publish", "--dry-run", DEV_VERSION="1.2.3")
        self.assertEqual((ran_other.returncode, ran_other.stdout), (1, ""))
        self.assertIn("were not checked", ran_other.stderr)
        self.assertIn("holds other files", ran_other.stderr)
        self.assertIn("dedicated directory", ran_other.stderr)
        self.assertNotIn("Remove other files", ran_other.stderr)
        self.assertNotIn("Run `dev-npm pack", ran_other.stderr)

        # Stale tarball alongside a non-tarball file also warns instead of suggesting an unusable pack.
        self.write_tarball("old", "@me/tool", "1.2.2")
        shutil.copy(self.tarballs / "old.tgz", self.repository / "dist/npm/old.tgz")
        ran_stale_other = self.run_program("publish", "--dry-run", DEV_VERSION="1.2.3")
        self.assertEqual((ran_stale_other.returncode, ran_stale_other.stdout), (1, ""))
        self.assertIn("has the version 1.2.2, not 1.2.3.", ran_stale_other.stderr)
        self.assertIn("holds other files", ran_stale_other.stderr)
        self.assertNotIn("Run `dev-npm pack", ran_stale_other.stderr)
        (self.repository / "dist/npm/.gitkeep").unlink()

        # Stale tarballs alone in dist/npm name the working pack command and folder.
        ran_stale = self.run_program("publish", "--dry-run", DEV_VERSION="1.2.3")
        self.assertEqual((ran_stale.returncode, ran_stale.stdout), (1, ""))
        self.assertIn("has the version 1.2.2, not 1.2.3.", ran_stale.stderr)
        self.assertIn(f"Run `dev-npm pack 1.2.3` in {self.repository} first.", ran_stale.stderr)

        # Custom directory argument is preserved in the suggested pack command.
        ran_custom = self.run_program("publish", "1.2.3", "out/tarballs", "--dry-run")
        self.assertEqual((ran_custom.returncode, ran_custom.stdout), (1, ""))
        self.assertIn("were not checked", ran_custom.stderr)
        self.assertIn(f"Run `dev-npm pack 1.2.3 out/tarballs` in {self.repository} first.", ran_custom.stderr)

        # Passing `.` (repository root) never suggests deleting files or packing into `.`.
        ran_dot = self.run_program("publish", "1.2.3", ".", "--dry-run")
        self.assertEqual((ran_dot.returncode, ran_dot.stdout), (1, ""))
        self.assertIn("holds other files", ran_dot.stderr)
        self.assertIn("dedicated directory", ran_dot.stderr)
        self.assertNotIn("Remove", ran_dot.stderr)
        self.assertNotIn("dev-npm pack 1.2.3 .", ran_dot.stderr)

        # An unsupported client is still reported first even before tarballs exist.
        (self.repository / "dev.toml").write_text('format = 1\n[extension.npm]\nclient = "pnpm"\n')
        old_pnpm = self.folder / "bin/pnpm"
        old_pnpm.write_text("#!/bin/sh\necho 11.0.0\n")
        old_pnpm.chmod(0o755)
        ran_old = self.run_program("publish", "--dry-run", DEV_VERSION="1.2.3")
        self.assertEqual((ran_old.returncode, ran_old.stdout), (1, ""))
        self.assertIn("pnpm 11.0.0 is too old", ran_old.stderr)

        # A missing default npm client is also reported before missing tarballs.
        (self.repository / "dev.toml").write_text("format = 1\n")
        shutil.rmtree(self.repository / "dist")
        no_npm = self.folder / "no-npm"
        no_npm.mkdir()
        for name in ("tar", "gzip"):
            (no_npm / name).symlink_to(shutil.which(name))
        ran_no_npm = self.run_program("publish", "--dry-run", DEV_VERSION="1.2.3", PATH=str(no_npm))
        self.assertEqual((ran_no_npm.returncode, ran_no_npm.stdout), (1, ""))
        self.assertIn("Cannot run npm: it is not on the PATH", ran_no_npm.stderr)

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
