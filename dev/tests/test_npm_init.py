"""Checks `dev-npm init` in a real terminal, against a stand-in for npm."""
import concurrent.futures
import json
import os
import pathlib
import pty
import select
import signal
import subprocess
import sys
import tempfile
import time

from support import QUIET, DevTest

NEW = ["@me/tool-linux-x64", "@me/tool"]
SETTINGS = """format = 1
[extension.npm]
workflow = "release.yml"
environment = "release"
[[extension.npm.package]]
name = "@me/tool"
platforms = ["linux-x64"]
"""
SECRET = "npm_SECRET"
OWN = {"type": "github", "file": "release.yml", "repository": "me/tool", "environment": "release", "permissions": ["createPackage"]}

# Stands in for npm 11.15 to 12.2, whose source it follows: what each command prints, with which code it
# fails, and that only a call with a terminal for input and output can ask for a confirmation. What it
# cannot show is how the registry itself behaves.
#
# The folder FAKE holds the registry in the file `state`. STOP is the number of the call at which the
# whole program is killed, and `before` or `after` the call had its effect. While the file `hold` names a
# command, that command does not end, and says in the file `held` that it began.
NPM = f"""#!{sys.executable} -IS
import json, os, pathlib, signal, sys, time
fake = pathlib.Path(os.environ["FAKE"])
words = [word for word in sys.argv[1:] if not word.startswith("-")]
options = dict(word.partition("=")[::2] for word in sys.argv[1:] if word.startswith("-"))
state = json.loads((fake / "state").read_text())
command = " ".join(words[:2]) if words and words[0] in ("stage", "trust") else "".join(words[:1])
with open(fake / "calls", "a") as calls:
    print(json.dumps([command, *sys.argv[1:]]), file=calls)
number = len((fake / "calls").read_text().splitlines())
def stop(when):
    if os.environ.get("STOP") == f"{{number}} {{when}}":
        os.killpg(0, signal.SIGKILL)
stop("before")
def save():
    (fake / "state").write_text(json.dumps(state))
def fail(code, summary, **more):
    if options.get("--json") == "":
        print(json.dumps({{"error": {{"code": code, "summary": summary, "detail": "", **more}}}}, indent=2))
    print("npm error code", code, file=sys.stderr)
    print("npm error", summary, file=sys.stderr)
    sys.stdout.flush()
    stop("after")
    sys.exit(1)
def hold():
    if (fake / "hold").exists() and (fake / "hold").read_text() == command:
        (fake / "held").touch()
        while True:
            time.sleep(0.01)
def ask(title):
    # The answer `skip` stands for a login page on which the user chooses the 5 minutes.
    print(f"{{title}}:\\nhttps://www.npmjs.com/page\\nPress ENTER to open in the browser...", flush=True)
    return sys.stdin.readline().strip()
def confirm():
    if state["skipping"]:
        return
    if not (os.isatty(0) and os.isatty(1)):
        fail("EOTP", "This operation requires a one-time password.", authUrl="https://www.npmjs.com/auth", doneUrl="https://registry.npmjs.org/done")
    state["confirmed"] += 1
    state["skipping"] = ask("Authenticate your account at") == "skip"
    save()
def show(publisher):
    if options.get("--json") == "":
        print(json.dumps(publisher, indent=2))
    else:
        print("\\n" + "\\n".join(f"{{key}}: {{value}}" for key, value in publisher.items()))
if options.get("--version") == "":
    print(os.environ.get("NPM", "11.15.0"), flush=True)
    stop("after")
    sys.exit()
name = "" if command == "login" or command == "logout" else words[-1]
if command == "view":
    name = words[1].rpartition("@")[0]
if command != "stage publish" and options.get("--registry") != "https://registry.npmjs.org/" or options.get("--scope") != "":
    sys.exit("another registry")
if command == "view":
    package = state["packages"].get(name)
    if package and package.get("private") and "--userconfig" not in options:
        package = None
    if package and package["hidden"]:
        package["hidden"] -= 1
        save()
        package = None
    if not package:
        fail("E404", "Not Found - GET https://registry.npmjs.org/" + name)
    print(json.dumps(package["version"]), flush=True)
    stop("after")
    sys.exit()
if command.startswith("trust") and any(":" in key for key in options):
    # Only npm 12 accepts such an option here.
    fail("EUSAGE", "Unknown flag: --@me:registry")
# Everything else belongs to the one login.
settings = pathlib.Path(options["--userconfig"])
folder = settings.parent
login = [key for key in os.environ if key.lower().startswith("npm_config_") and ("//" in key or key.lower().endswith(("_otp", "globalconfig")))]
if folder.stat().st_mode & 0o777 != 0o700 or folder.parent != fake or login or options["--prefix"] != str(folder) or pathlib.Path(options["--cache"]).parent != folder or options["--logs-max"] != "0":
    sys.exit("not a private call")
if command == "login":
    if not (os.isatty(0) and os.isatty(1)):
        sys.exit("no terminal")
    hold()
    if ask("Login at") == "cancel":
        fail("Error", "canceled")
    token = f"{SECRET}{{len(state['logins'])}}"
    state["logins"][token] = True
    save()
    settings.write_text(f"//registry.npmjs.org/:_authToken={{token}}\\n")
    print("Logged in on https://registry.npmjs.org/.", flush=True)
    stop("after")
    if (fake / "hold").exists() and (fake / "hold").read_text() == "login saved":
        (fake / "held").touch()
        time.sleep(60)
    sys.exit()
token = settings.read_text().strip().partition("=")[2] if settings.exists() else ""
if not state["logins"].get(token):
    fail("ENEEDAUTH", "This command requires you to be logged in to https://registry.npmjs.org/")
hold()
if command == "logout":
    if state["broken"] == command:
        fail("E503", "503 Service Unavailable")
    state["logins"][token] = False
    save()
elif command == "stage publish":
    manifest = json.loads(pathlib.Path(name, "package.json").read_text())
    state["manifest"] = manifest
    name = manifest["name"]
    if [options.get(key) for key in ("--access", "--tag", "--dry-run", "--json")] != ["public", "bootstrap", "false", ""]:
        sys.exit("an option is wrong")
    if state["broken"] == command:
        fail("E403", "403 Forbidden - POST https://registry.npmjs.org/-/stage/package/x - no permission")
    if name in state["staged"]:
        fail("E409", "409 Conflict - POST https://registry.npmjs.org/-/stage/package/x - version exists")
    state["staged"].append(name)
    state["packages"].setdefault(name, {{"version": "0.0.0-stage", "publishers": [], "hidden": int(os.environ.get("HIDDEN", "0"))}})
    save()
    print(json.dumps({{"id": name + "@" + manifest["version"], "stageId": "1"}}, indent=2))
elif command == "stage list":
    print(json.dumps([{{"id": "1", "packageName": name, "version": "0.0.0-bootstrap.0"}}] if name in state["staged"] else [], indent=2))
elif command == "trust github":
    publisher = {{"type": "github", "file": options["--file"], "repository": options["--repository"], **({{"environment": options["--environment"]}} if "--environment" in options else {{}}), "permissions": ["createPackage"]}}
    if "--allow-publish" not in options or "--yes" not in options or "--allow-stage-publish" in options:
        sys.exit("an option is wrong")
    print("Two-factor authentication is required for this operation")
    confirm()
    package = state["packages"].get(name)
    if not package or package["hidden"]:
        fail("E404", "404 Not Found")
    package["publishers"].append({{"id": f"id-{{name}}-{{len(package['publishers'])}}", **publisher}})
    save()
    print(f"Trust configuration created successfully for {{name}} with the following settings:")
    show(package["publishers"][-1])
elif command == "trust list":
    confirm()
    if state["broken"] == command:
        fail("E403", "403 Forbidden - GET https://registry.npmjs.org/-/package/x/trust")
    publishers = state["packages"][name]["publishers"]
    if not publishers and options.get("--json") != "":
        print(f"No trust configurations found for package ({{name}})")
    for publisher in publishers:
        print()
        show(publisher)
else:
    sys.exit("unknown command")
sys.stdout.flush()
stop("after")
"""


class Repository:
    """A repository, a registry and a terminal, apart from those of every other one."""

    def __init__(self, folder, settings=SETTINGS, origin="git@github.com:me/tool.git"):
        self.folder = pathlib.Path(tempfile.mkdtemp(dir=folder)).resolve()
        self.path = self.folder / "repository"
        (self.path / ".github/workflows").mkdir(parents=True)
        (self.path / ".github/workflows/release.yml").touch()
        (self.path / "dev.toml").write_text(settings)
        # A login of the repository. It would outrank the new one.
        (self.path / ".npmrc").write_text("//registry.npmjs.org/:_authToken=other\n")
        for words in (["init", "-q"], ["remote", "add", "origin", origin]):
            subprocess.run(["git", *QUIET, *words], cwd=self.path, check=True)
        (self.folder / "bin").mkdir()
        for name, text in (("npm", NPM), ("pnpm", "#!/bin/sh\nexit 9\n")):
            (self.folder / "bin" / name).write_text(text)
            (self.folder / "bin" / name).chmod(0o755)
        self.usual = self.folder / "npmrc"
        self.usual.write_text("//registry.npmjs.org/:_authToken=mine\n")
        (self.folder / "global").write_text("//registry.npmjs.org/:_authToken=mine\n")
        self.environment = {
            **{name: value for name, value in os.environ.items() if not name.lower().startswith(("npm_", "git_"))},
            "PATH": f"{self.folder / 'bin'}:{os.environ['PATH']}",
            "TMPDIR": str(self.folder),
            "FAKE": str(self.folder),
            "npm_config_userconfig": str(self.usual),
            "npm_config_globalconfig": str(self.folder / "global"),
            "npm_config_//registry.npmjs.org/:_authToken": "mine",
            "npm_config_otp": "123456",
        }
        (self.folder / "calls").touch()
        self.write({"packages": {}, "staged": [], "logins": {}, "skipping": False, "confirmed": 0, "broken": "", "manifest": None})

    def write(self, state):
        (self.folder / "state").write_text(json.dumps(state))

    def change(self, **values):
        self.write({**self.state, **values})

    @property
    def state(self):
        return json.loads((self.folder / "state").read_text())

    def put(self, name, *publishers, version="1.0.0"):
        """Puts a package into the registry, with an ID for each publisher."""
        packages = self.state["packages"]
        packages[name] = {"version": version, "hidden": 0, "publishers": [{"id": f"id{i}", **publisher} for i, publisher in enumerate(publishers)]}
        self.change(packages=packages)

    def publishers(self):
        """The publishers of each package in the registry, without their IDs."""
        return {name: [{key: value for key, value in one.items() if key != "id"} for one in package["publishers"]] for name, package in self.state["packages"].items()}

    def calls(self):
        return [json.loads(line) for line in (self.folder / "calls").read_text().splitlines()]

    def commands(self):
        return [call[0] for call in self.calls()]

    def folders(self):
        """The temporary folders that the program left."""
        return list(self.folder.glob(".dev-npm*"))

    def without_terminal(self, *words, **environment):
        return subprocess.run([os.environ["DEV_NPM"], "init", *words], cwd=self.path, env={**self.environment, **environment}, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)

    def init(self, agrees="y", login="", confirm="skip", signals=None, limit=40, **environment):
        """Runs the program in a terminal and answers each question. Returns its status and what the terminal showed.

        `signals` is a signal for the whole group, as Ctrl-C sends it, after the file `held` appears.
        """
        ours, theirs = pty.openpty()
        process = subprocess.Popen([os.environ["DEV_NPM"], "init"], cwd=self.path, env={**self.environment, **environment}, stdin=theirs, stdout=theirs, stderr=theirs, start_new_session=True)
        os.close(theirs)
        answers = {"Continue? [y/N] ": agrees, "Login at:\r\nhttps://www.npmjs.com/page\r\nPress ENTER to open in the browser...": login, "Authenticate your account at:\r\nhttps://www.npmjs.com/page\r\nPress ENTER to open in the browser...": confirm}
        shown, seen, end = "", 0, time.monotonic() + limit
        try:
            while time.monotonic() < end:
                ready = select.select([ours], [], [], 0.02)[0]
                if ready:
                    try:
                        shown += os.read(ours, 9999).decode()
                    except OSError:
                        break
                elif process.poll() is not None:
                    break
                for question, answer in answers.items():
                    at = shown.find(question, seen)
                    if at >= 0:
                        seen = at + len(question)
                        os.write(ours, b"\x04" if answer is None else answer.encode() + b"\n")
                if signals and (self.folder / "held").exists():
                    os.killpg(process.pid, signals)
                    signals = None
            status = process.wait(max(1, end - time.monotonic()))
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()
            raise AssertionError(f"the program hangs: {shown}") from None
        finally:
            os.close(ours)
        return status, shown.replace("\r\n", "\n")


class Init(DevTest):
    def repository(self, **options):
        return Repository(self.dir.name, **options)

    def is_clean(self, repository):
        """No login is left, and nothing of the user changed."""
        self.assertEqual(repository.folders(), [])
        self.assertNotIn(True, repository.state["logins"].values())
        self.assertEqual(repository.usual.read_text(), "//registry.npmjs.org/:_authToken=mine\n")
        self.assertEqual((repository.path / ".npmrc").read_text(), "//registry.npmjs.org/:_authToken=other\n")

    # @mara verifies REQ-NPM-INIT
    # @mara verifies REQ-NPM-LOGIN
    def test_one_call_creates_every_package_and_names_the_publisher(self):
        repository = self.repository()
        status, shown = repository.init()
        self.assertEqual(status, 0, shown)
        self.assertEqual(repository.publishers(), {name: [OWN] for name in NEW})
        # The questions of npm come after everything that takes time, and one confirmation is enough.
        self.assertEqual(repository.commands(), ["", "view", "view", "login", "view", "view", "stage publish", "stage publish", "view", "view", "trust github", "trust github", "trust list", "trust list", "logout"])
        self.assertEqual(repository.state["confirmed"], 1)
        manifest = {"name": "@me/tool", "version": "0.0.0-bootstrap.0", "description": "Placeholder. The first release follows.", "repository": {"type": "git", "url": "git+https://github.com/me/tool.git"}, "os": ["none"]}
        self.assertEqual(repository.state["manifest"], manifest)
        for text in ("release.yml in me/tool on GitHub", "Environment    release\n", "create   @me/tool-linux-x64\ncreate   @me/tool\n", "created @me/tool\n", "Done: release.yml in me/tool may publish 2 packages.", "within two days", "Nobody has to approve it.", "start the workflow release.yml on GitHub"):
            self.assertIn(text, shown)
        self.assertNotIn(SECRET, shown)
        self.is_clean(repository)
        # Again, with nothing left to do.
        (repository.folder / "calls").write_text("")
        status, shown = repository.init()
        self.assertEqual(status, 0, shown)
        self.assertEqual(repository.commands(), ["", "view", "view", "login", "trust list", "trust list", "logout"])
        self.assertIn("release.yml may already publish @me/tool\n", shown)
        self.assertIn("within two days", shown)
        self.is_clean(repository)

    # @mara verifies REQ-NPM-INIT
    def test_setup_continues_after_any_stop(self):
        calls = self.repository()
        self.assertEqual(calls.init()[0], 0)

        def stopped(number, when):
            repository = self.repository()
            status, shown = repository.init(STOP=f"{number} {when}")
            # The time to skip questions is over.
            repository.change(skipping=False)
            return number, when, status, repository.init(), repository

        stops = [(number, when) for number in range(1, len(calls.calls()) + 1) for when in ("before", "after")]
        with concurrent.futures.ThreadPoolExecutor(8) as pool:
            for number, when, status, (again, shown), repository in pool.map(lambda stop: stopped(*stop), stops):
                with self.subTest(call=calls.commands()[number - 1], when=when):
                    self.assertEqual(status, -signal.SIGKILL)
                    self.assertEqual(again, 0, shown)
                    self.assertEqual(repository.publishers(), {name: [OWN] for name in NEW})
                    self.assertEqual(repository.state["staged"], NEW)

    # @mara verifies REQ-NPM-INIT
    def test_nothing_happens_without_consent(self):
        for answer in ("n", "", "yess", None):
            with self.subTest(answer):
                repository = self.repository()
                status, shown = repository.init(agrees=answer)
                self.assertEqual((status, repository.commands()), (1, ["", "view", "view"]))
                self.assertIn("create   @me/tool\n", shown)
                self.assertIn("dev-npm: Nothing changed.", shown)
                self.is_clean(repository)

    # @mara verifies REQ-NPM-INIT
    def test_without_a_terminal_only_the_plan_is_shown(self):
        repository = self.repository()
        ran = repository.without_terminal()
        self.assertEqual((ran.returncode, ran.stdout, repository.calls()), (1, "", []))
        self.assertIn("init needs a terminal", ran.stderr)
        ran = repository.without_terminal("--dry-run")
        self.assertEqual((ran.returncode, ran.stderr, repository.commands()), (0, "", ["", "view", "view"]))
        self.assertIn("create   @me/tool\n", ran.stdout)
        self.assertNotIn("Continue?", ran.stdout)
        self.assertEqual((repository.without_terminal("name").returncode, len(repository.calls())), (2, 3))

    # @mara verifies REQ-NPM-INIT
    def test_other_publishers_stay(self):
        others = [{**OWN, "file": "other.yml"}, {**OWN, "repository": "Me/tool"}, {key: value for key, value in OWN.items() if key != "environment"}, {**OWN, "permissions": ["createStagedPackage"]}, {**OWN, "type": "gitlab"}]
        for other in others:
            with self.subTest(other):
                repository = self.repository()
                repository.put(NEW[0], other, {**other, "file": "third.yml"})
                repository.put(NEW[1])
                before = repository.publishers()
                status, shown = repository.init()
                self.assertEqual(status, 1, shown)
                # The other package is set up all the same.
                self.assertEqual(repository.publishers(), {**before, NEW[1]: [OWN]})
                self.assertIn(f"{NEW[0]} has another publisher, so nothing changed there.", shown)
                self.assertIn(f"  npm trust revoke {NEW[0]} --id id0\n  npm trust revoke {NEW[0]} --id id1\n", shown)
                self.assertIn("may publish 1 package.", shown)
                self.is_clean(repository)
        # The right one among several is enough.
        repository = self.repository()
        for name in NEW:
            repository.put(name, others[0], OWN)
        status, shown = repository.init()
        self.assertEqual((status, repository.state["staged"], "trust github" in repository.commands()), (0, [], False), shown)

    # @mara verifies REQ-NPM-INIT
    def test_user_who_does_not_skip_questions_is_told(self):
        repository = self.repository()
        status, shown = repository.init(confirm="")
        # New packages need no answer that the program reads.
        self.assertEqual((status, repository.state["confirmed"], repository.publishers()), (0, 2, {name: [OWN] for name in NEW}), shown)
        self.assertIn("Not checked again, because npm would ask for another confirmation.", shown)
        self.is_clean(repository)
        status, shown = repository.init(confirm="")
        self.assertEqual((status, repository.state["confirmed"]), (1, 3))
        self.assertIn("choose on the page of npm to skip further questions for 5 minutes", shown)
        self.is_clean(repository)

    # @mara verifies REQ-NPM-LOGIN
    def test_signal_ends_the_login_and_removes_the_folder(self):
        for held, commands in (("login", ["login", "logout"]), ("login saved", ["login", "logout"]), ("trust github", ["trust github", "logout"])):
            for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
                with self.subTest(held=held, signal=number):
                    repository = self.repository()
                    (repository.folder / "hold").write_text(held)
                    status, shown = repository.init(signals=number)
                    self.assertEqual(status, -signal.SIGINT if number == signal.SIGINT else 128 + number, shown)
                    self.assertEqual(repository.commands()[-2:], commands)
                    self.assertNotIn("could not end the login", shown)
                    self.is_clean(repository)

    # @mara verifies REQ-NPM-LOGIN
    def test_failure_ends_the_login(self):
        repository = self.repository()
        status, shown = repository.init(login="cancel")
        self.assertEqual((status, repository.state["packages"]), (1, {}))
        self.assertIn("npm did not log in. Nothing changed.", shown)
        self.is_clean(repository)
        for command, message in (("stage publish", "npm did not create @me/tool-linux-x64: 403 Forbidden"), ("trust list", "Cannot read who may publish @me/tool-linux-x64: 403 Forbidden")):
            with self.subTest(command):
                repository = self.repository()
                repository.change(broken=command)
                status, shown = repository.init()
                self.assertEqual(status, 1)
                self.assertIn(message, shown)
                self.is_clean(repository)
        repository = self.repository()
        repository.change(broken="logout")
        status, shown = repository.init()
        self.assertEqual((status, repository.folders()), (1, []))
        self.assertEqual(repository.publishers(), {name: [OWN] for name in NEW})
        self.assertIn("npm could not end the login of this setup. Delete the newest token on https://www.npmjs.com", shown)
        self.assertNotIn(SECRET, shown)

        # A signal while npm ends the login.
        repository = self.repository()
        (repository.folder / "hold").write_text("logout")
        status, shown = repository.init(signals=signal.SIGINT)
        self.assertEqual((status, repository.folders()), (1, []), shown)
        self.assertIn("npm could not end the login of this setup.", shown)

    # @mara verifies REQ-NPM-INIT
    def test_package_that_npm_hides_keeps_its_publisher(self):
        # An earlier run created it, but npm does not show it yet.
        repository = self.repository()
        other = {**OWN, "file": "other.yml"}
        repository.put(NEW[0], other, version="0.0.0-stage")
        packages = repository.state["packages"]
        packages[NEW[0]]["hidden"] = 2
        repository.change(packages=packages, staged=[NEW[0]])
        status, shown = repository.init()
        self.assertEqual((status, repository.publishers()), (1, {NEW[0]: [other], NEW[1]: [OWN]}), shown)
        self.assertIn(f"{NEW[0]} has another publisher, so nothing changed there.", shown)
        self.is_clean(repository)

    # @mara verifies REQ-NPM-INIT
    def test_private_package_keeps_its_publisher(self):
        # Without a login, npm says that it does not exist.
        repository = self.repository()
        other = {**OWN, "file": "other.yml"}
        repository.put(NEW[0], other)
        packages = repository.state["packages"]
        packages[NEW[0]]["private"] = True
        repository.change(packages=packages)
        status, shown = repository.init()
        self.assertEqual((status, repository.publishers(), repository.state["staged"]), (1, {NEW[0]: [other], NEW[1]: [OWN]}, [NEW[1]]), shown)
        # With nothing to create, no text names a placeholder.
        packages[NEW[1]] = {**packages[NEW[0]], "publishers": [OWN]}
        packages[NEW[0]]["publishers"] = [OWN]
        repository.change(packages=packages, staged=[])
        status, again = repository.init()
        self.assertEqual((status, repository.state["staged"], "npm keeps the placeholder" in again), (0, [], False), again)
        self.assertIn(f"{NEW[0]} has another publisher, so nothing changed there.", shown)
        self.is_clean(repository)

    # @mara verifies REQ-NPM-INIT
    def test_new_publisher_of_an_old_package_expires_too(self):
        repository = self.repository()
        for name in NEW:
            repository.put(name)
        status, shown = repository.init()
        self.assertEqual((status, repository.publishers()), (0, {name: [OWN] for name in NEW}), shown)
        self.assertIn("within two days", shown)
        self.assertNotIn("placeholder", shown)

    # @mara verifies REQ-NPM-INIT
    def test_publisher_waits_until_npm_shows_the_package(self):
        repository = self.repository()
        status, shown = repository.init(HIDDEN="2")
        self.assertEqual(status, 0, shown)
        self.assertEqual(shown.count(f"waiting until npm shows {NEW[0]}. This can take several minutes."), 1, shown)
        self.assertEqual(shown.count("\anpm shows the new packages. Now confirm in the browser."), 1, shown)
        self.assertEqual(repository.publishers(), {name: [OWN] for name in NEW})

    # @mara verifies REQ-NPM-INIT
    # @mara verifies REQ-NPM-SETTINGS
    # @mara verifies REQ-NPM-PROJECTS
    def test_settings_decide_the_publisher(self):
        # Without an environment and with pnpm at the root, running from a project below the Git root.
        repository = self.repository(origin="https://user:password@github.com/me/tool")
        (repository.path / "dev.toml").write_text('format = 1\n[extension.npm]\nworkflow = "release.yml"\nclient = "pnpm"\n')
        (repository.path / "part").mkdir()
        (repository.path / "part/dev.toml").write_text('format = 1\n[[extension.npm.package]]\nname = "@me/tool"\nplatforms = ["linux-x64"]\n')
        root, repository.path = repository.path, repository.path / "part"
        status, shown = repository.init()
        repository.path = root
        self.assertEqual(status, 0, shown)
        self.assertEqual(repository.publishers(), {name: [{key: value for key, value in OWN.items() if key != "environment"}] for name in NEW})
        self.assertIn("Environment    any, because dev.toml names none", shown)
        self.is_clean(repository)

    # @mara verifies REQ-NPM-INIT
    def test_wrong_repository_is_refused_before_anything_happens(self):
        host = "does not lead to a repository on github.com"
        cases = [({"origin": origin}, {}, host) for origin in ("https://user:password@gitlab.com/me/tool", "git@me.ghe.com:me/tool", "/local/tool", "https://github.com/me")]
        cases += [
            ({"settings": "format = 1\n"}, {}, "dev.toml names no package"),
            ({"settings": SETTINGS.replace('workflow = "release.yml"', "")}, {}, "does not say what publishes"),
            ({"settings": SETTINGS.replace("release.yml", "missing.yml")}, {}, "There is no workflow"),
            ({}, {"NPM": "11.14.1"}, "npm 11.14.1 is too old. dev npm init needs npm 11.15"),
            ({}, {"NPM": "what"}, "Cannot read the version of npm"),
        ]
        for options, environment, message in cases:
            with self.subTest(message, **options):
                repository = self.repository(**options)
                ran = repository.without_terminal("--dry-run", GH_HOST="gitlab.com", **environment)
                self.assertEqual((ran.returncode, ran.stdout), (1, ""))
                self.assertIn(message, ran.stderr)
                self.assertNotIn("password", ran.stderr)
                self.assertEqual([call for call in repository.commands() if call], [])
