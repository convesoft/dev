"""Stands in for `gh` and for `ssh` to GitHub in the tests of `dev release publish`.

Called as `gh`, it answers `gh api` from releases in a file, with the rules of GitHub that count here.
Called as `ssh`, it runs the server side of Git in a local repository. It contacts nothing.

`fault.json` can hold one fault: the `call` it hits and what happens then, only once.
  before: the call fails and does nothing
  after:  the call does its work, but the answer gets lost
  signal: the call does its work, and `dev` gets this signal before the answer
  run:    a shell command runs first, such as the work of another run
With `skip`, that many such calls pass before.
"""
import fcntl
import json
import os
import re
import signal
import subprocess
import sys
import time
import urllib.parse

BASE = os.environ["FAKE_BASE"]
API = "https://uploads.github.com/repos/o/r/releases/"


def path(name):
    return os.path.join(BASE, name)


def load(name, default):
    try:
        with open(path(name)) as file:
            return json.load(file)
    except FileNotFoundError:
        return default


def store(name, value):
    with open(path(name) + ".new", "w") as file:
        json.dump(value, file)
    os.rename(path(name) + ".new", path(name))


def take_fault(call):
    fault = load("fault.json", None)
    if not fault or fault["call"] != call:
        return {}
    if fault.get("skip"):
        store("fault.json", {**fault, "skip": fault["skip"] - 1})
        return {}
    os.remove(path("fault.json"))
    return fault


def finish(fault, status, parent):
    """Ends the call, unless the fault loses its answer or interrupts it."""
    if "signal" in fault:
        os.kill(parent, fault["signal"])
        time.sleep(20)
    if "after" in fault:
        print("connection reset", file=sys.stderr)
        sys.exit(1)
    sys.exit(status)


def ssh():
    command, repository = re.fullmatch(r"(git-\S+) '(.*)'", sys.argv[-1]).groups()
    if "BatchMode=yes" in sys.argv:
        sys.exit("a chosen command must stay as it is")
    if os.environ["GIT_ASKPASS"] or os.environ["SSH_ASKPASS"]:
        sys.exit("a program with a window could ask for a password")
    call = "push" if command == "git-receive-pack" else "fetch"
    with open(path("calls"), "a") as log:
        log.write(call + "\n")
    fault = take_fault(call)
    subprocess.run(fault.get("run", "true"), shell=True, check=True, stdout=subprocess.DEVNULL)
    if "before" in fault:
        sys.exit("no route to host")
    # The parent is git, and its parent is dev.
    with open(f"/proc/{os.getppid()}/stat") as stat:
        dev = int(stat.read().rsplit(")", 1)[1].split()[1])
    ran = subprocess.run([*command.split("-", 1), path(repository.lower())])
    finish(fault, ran.returncode, dev)


def answer(status, body, options):
    reasons = {200: "OK", 201: "Created", 204: "No Content", 404: "Not Found", 422: "Unprocessable Entity", 500: "Internal Server Error"}
    if "--include" in options:
        sys.stdout.write(f"HTTP/2.0 {status} {reasons[status]}\nContent-Type: application/json\r\n\r\n")
    if status >= 400:
        print(json.dumps({"message": reasons[status]}))
        print(f"gh: {reasons[status]} (HTTP {status})", file=sys.stderr)
        return 1
    filters = {None: lambda: json.dumps(body), "length": lambda: len(body), ".full_name": lambda: body["full_name"], ".state": lambda: body["state"], ".html_url": lambda: body["html_url"], "{id, upload_url}": lambda: json.dumps({key: body[key] for key in ("id", "upload_url")})}
    if status != 204:
        print(filters[options.get("--jq")]())
    return 0


def request(method, target, fields, options, state):
    """Does what GitHub does and returns the status and the body of its answer."""
    releases = state["releases"]
    if method == "GET" and target.lower() == "repos/o/r":
        return 200, {"full_name": state.get("full_name", "o/r")}
    # GitHub does not say that a right is missing.
    if os.path.exists(path("no-right")):
        return 404, None
    if (method, target) == ("GET", "repos/o/r/releases?per_page=1"):
        return 200, releases[:1]
    if found := re.fullmatch("repos/o/r/releases/tags/(.*)", target):
        tag = urllib.parse.unquote(found[1])
        public = [release for release in releases if release["tag_name"] == tag and not release["draft"]]
        return (200, public[0]) if public else (404, None)
    if (method, target) == ("POST", "repos/o/r/releases"):
        state["last"] += 1
        made = {**fields, "id": state["last"], "assets": [], "immutable": False, "upload_url": f"{API}{state['last']}/assets{{?name,label}}", "html_url": f"https://github.com/o/r/releases/{state['last']}"}
        releases.append(made)
        return 201, made
    if found := re.fullmatch(re.escape(API) + r"(\d+)/assets\?name=([^&#]*)", target):
        release = next(release for release in releases if release["id"] == int(found[1]))
        if release.get("immutable"):
            return 422, None
        # "GitHub renames asset filenames that have special characters, non-alphanumeric characters,
        # and leading or trailing periods."
        name = re.sub("[^A-Za-z0-9_-]+", ".", urllib.parse.unquote(found[2])).strip(".")
        if name in [asset["name"] for asset in release["assets"]]:
            return 422, None
        with open(options["--input"]) as file:
            text = file.read()
        state["last"] += 1
        release["assets"].append({"id": state["last"], "name": name, "state": "uploaded", "text": text})
        return 201, release["assets"][-1]
    if found := re.fullmatch(r"repos/o/r/releases/(\d+)", target):
        release = next(release for release in releases if release["id"] == int(found[1]))
        if [other for other in releases if other is not release and not other["draft"] and other["tag_name"] == fields["tag_name"]]:
            return 422, None
        release.update(fields)
        if release["make_latest"] == "true":
            state["latest"] = release["tag_name"]
        # What everyone sees from this moment.
        state["shown"].append([release["tag_name"], sorted(asset["name"] for asset in release["assets"])])
        return 200, release
    if (found := re.fullmatch(r"repos/o/r/releases/assets/(\d+)", target)) and method == "DELETE":
        for release in releases:
            release["assets"] = [asset for asset in release["assets"] if asset["id"] != int(found[1])]
        return 204, None
    raise SystemExit(f"unexpected request: {method} {target}")


def gh():
    words = sys.argv[1:]
    if words.pop(0) != "api":
        sys.exit("unexpected command")
    if os.path.exists(path("logged-out")):
        print("To get started with GitHub CLI, please run:  gh auth login", file=sys.stderr)
        sys.exit(4)
    options, fields, target = {}, {}, None
    while words:
        word = words.pop(0)
        if word == "--include":
            options[word] = True
        elif word in ("-f", "-F"):
            key, value = words.pop(0).split("=", 1)
            fields[key] = value if word == "-f" else json.loads(value)
        elif word.startswith("-"):
            options[word] = words.pop(0)
        else:
            assert target is None
            target = word
    assert options["--hostname"] == "github.com"
    method = options.get("--method", "GET")
    call = {"GET": "find" if "/tags/" in target else "list" if "?" in target else "name", "PATCH": "show", "DELETE": "remove", "POST": "upload" if "://" in target else "draft"}[method]
    with open(path("calls"), "a") as log:
        log.write(call + "\n")
    fault = take_fault(call)
    subprocess.run(fault.get("run", "true"), shell=True, check=True, stdout=subprocess.DEVNULL)
    if "before" in fault:
        sys.exit(answer(500, None, options))
    with open(path("lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = load("github.json", {"releases": [], "last": 0, "latest": None, "shown": []})
        status, body = request(method, target, fields, options, state)
        store("github.json", state)
    if "after" not in fault and "signal" not in fault:
        sys.exit(answer(status, body, options))
    finish(fault, 0, os.getppid())


if __name__ == "__main__":
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    gh() if os.path.basename(sys.argv[0]) == "gh" else ssh()
