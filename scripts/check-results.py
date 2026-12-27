"""Fails unless each test in the source ran and passed, by the reports that `scripts/test.sh` wrote.

A runner says nothing about a test that it did not find. Mara finds the tests in the source and
matches them with the reports.
"""
import glob
import json
import subprocess
import sys

RUN = "this-run"


def mara(*words, output):
    subprocess.run(["mara", *words, "--output", output], check=True, stdout=subprocess.DEVNULL)
    with open(output) as file:
        return json.load(file)


def main():
    sources = [word for path in sorted(glob.glob("dev/**/*_tests.blood", recursive=True)) for word in ("--source", path)]
    cases = []
    for reporter, report, options in (("blood", "reports/blood.json", sources), ("pytest", "reports/program.xml", [])):
        read = ["results", "read", report, "--reporter", reporter, *options, "--candidate", RUN]
        cases += mara(*read, output=f"reports/{reporter}-cases.json")
    with open("reports/cases.json", "w") as file:
        json.dump(cases, file)

    inputs = ["--input", f"candidate={RUN}", "--input", "test_case=@reports/cases.json", "--complete", "test_case"]
    tests = mara("query", "view", "test-execution", *inputs, output="reports/tests.json")
    linked = mara("query", "view", "test-results", *inputs, output="reports/linked.json")
    unmatched = mara("query", "execute", "unmatched-cases", *inputs, output="reports/unmatched.json")
    # `linked` repeats `tests`, but only it shows a marker on something that is no test.
    bad = [row for row in tests if row[7] != "pass"] + [row for row in linked if row[-1] == "not_a_test"] + unmatched
    for row in bad:
        print("no pass:", *(str(field) for field in row if field != ""))
    print(f"{len(tests)} tests in the source, {len(bad)} without a pass")
    return 1 if bad or not tests or not linked else 0


if __name__ == "__main__":
    sys.exit(main())
