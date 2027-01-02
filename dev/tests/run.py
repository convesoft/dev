"""Builds `dev`, `dev-npm` and `dev-cargo`, and runs the tests in `test_*.py` against them.

Usage: python3 dev/tests/run.py [TEST...]
Set DEV to the path of a built `dev` to test that one, such as the program of a release, and the
`dev-npm` and `dev-cargo` beside it.
Every test runs in a process of its own, several at a time. The results go to `reports/program.xml`,
in the form `xunit1` of pytest, which Mara reads.
"""
import concurrent.futures
import datetime
import inspect
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as xml

TESTS = pathlib.Path(__file__).resolve().parent
ROOT = TESTS.parents[1]
# unittest only warns about an `async` test in a plain `TestCase`, and never runs its body.
RETURNS_VALUE = "error:It is deprecated to return a value:DeprecationWarning"


def cases(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from cases(test)
        else:
            yield test


def place(case):
    """What pytest reports about the place of `case`: its lines start at 0, with the decorators."""
    name = case.id().rsplit(".", 1)[1]
    code = inspect.unwrap(getattr(type(case), name)).__code__
    file = pathlib.Path(code.co_filename).relative_to(ROOT)
    module = ".".join(file.with_suffix("").parts)
    return {
        "classname": f"{module}.{type(case).__qualname__}",
        "name": name,
        "file": str(file),
        "line": str(code.co_firstlineno - 1),
    }


def environment(binary, publisher, cargo_ext, build):
    """The tests must not wait in the queue of this machine, read the settings of its user or reach other programs.

    Without the address of the bus, `dev` cannot reach the user manager of systemd either. The tests in
    `test_scopes.py` that need it look for it themselves.

    `XDG_CACHE_HOME` and `HOME` stay, because Blood keeps its packages and itself there.
    """
    outside = ("CLAUDE", "CODEX", "DBUS_", "DEV", "GEMINI", "T3", "XDG_")
    own = {name: value for name, value in os.environ.items() if name == "XDG_CACHE_HOME" or not name.startswith(outside)}
    folders = {name: os.path.join(build, name) for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_RUNTIME_DIR", "XDG_STATE_HOME")}
    for folder in folders.values():
        os.mkdir(folder, 0o700)
    return {
        **own,
        **folders,
        "PATH": os.pathsep.join(folder for folder in os.environ["PATH"].split(os.pathsep) if os.path.isabs(folder)),
        "DEV": binary,
        "DEV_NPM": publisher,
        "DEV_CARGO": cargo_ext,
        "PYTHONDONTWRITEBYTECODE": "1",
        # `main` reads the result of unittest, which is colored if FORCE_COLOR is set.
        "PYTHON_COLORS": "0",
    }


def main():
    loader = unittest.TestLoader()
    found = {case.id(): case for case in cases(loader.discover(str(TESTS)))}
    if loader.errors:
        print(*loader.errors)
        return 1
    tests = list(found)
    wanted = sys.argv[1:]
    unknown = [word for word in wanted if not any(word in test.split(".") for test in tests)]
    if unknown or not tests:
        print("no such test:", *unknown)
        return 2
    if wanted:
        tests = [test for test in tests if any(word in test.split(".") for word in wanted)]
    with tempfile.TemporaryDirectory(prefix="dev-build.") as build:
        binary = os.path.abspath(os.environ["DEV"]) if "DEV" in os.environ else None
        if not binary:
            binary = os.path.join(build, "dev")
            subprocess.run(["blood", "build", "dev.main", "-o", binary], cwd=ROOT, check=True)
            subprocess.run(["blood", "build", "npm.main", "-o", f"{binary}-npm"], cwd=ROOT, check=True)
            subprocess.run(["blood", "build", "cargo.main", "-o", f"{binary}-cargo"], cwd=ROOT, check=True)
        tests_environment = environment(binary, f"{binary}-npm", f"{binary}-cargo", build)

        if any(test.startswith("test_blood_extension.") for test in tests):
            extension = os.path.join(build, "dev-blood")
            subprocess.run(["blood", "build", "blood.main", "-o", extension], cwd=ROOT, check=True)
            os.symlink("dev-blood", extension + ".inputs-v1")
            tests_environment["DEV_BLOOD"] = extension

        def run(test):
            return subprocess.run(
                [sys.executable, "-W", RETURNS_VALUE, "-m", "unittest", test],
                cwd=TESTS,
                env=tests_environment,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
            )

        # The tests mostly sleep, so more of them than processors can run.
        with concurrent.futures.ThreadPoolExecutor(min(24, 2 * (os.cpu_count() or 1))) as pool:
            failed = skipped = 0
            now = datetime.datetime.now(datetime.timezone.utc).isoformat()
            suite = xml.Element("testsuite", name="program", timestamp=now)
            for test, ran in zip(tests, pool.map(run, tests)):
                # Status 0 alone proves nothing: a test can end its process before it checks.
                passed = ran.returncode == 0 and "\nOK\n" in ran.stderr
                skip = ran.returncode == 0 and "\nOK (skipped=" in ran.stderr
                skipped += skip
                result = xml.SubElement(suite, "testcase", place(found[test]))
                print("ok  " if passed else "skip" if skip else "FAIL", test, flush=True)
                if not passed and not skip:
                    failed += 1
                    print(ran.stdout + ran.stderr)
                    xml.SubElement(result, "failure", message="failed")
                elif skip:
                    xml.SubElement(result, "skipped", message="skipped")
    report = xml.Element("testsuites")
    report.append(suite)
    os.makedirs(ROOT / "reports", exist_ok=True)
    xml.ElementTree(report).write(ROOT / "reports" / "program.xml", encoding="utf-8", xml_declaration=True)
    print(f"{len(tests) - failed - skipped} passed, {failed} failed, {skipped} skipped")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.exit(main())
