"""Checks `dev-cargo publish` against a local fake crates.io sparse index, real curl, and Cargo."""
import json
import os
import pathlib
import shutil
import signal
import subprocess
import sys
import tempfile
import time

from cargo_registry import CargoRegistry
from support import DevTest


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


# Runs the real `curl`, rewriting `https://index.crates.io/` to the local test server.
# Also logs whether any Cargo token leaked into curl's environment.
CURL_WRAPPER = """#!{python} -IS
import json, os, sys
leaked = [k for k in os.environ if k.upper() == "CARGO_REGISTRY_TOKEN" or (k.upper().startswith("CARGO_REGISTRIES_") and k.upper().endswith("_TOKEN"))]
with open({log!r}, "a") as f:
    print(json.dumps({{"cmd": "curl", "argv": sys.argv[1:], "leaked_tokens": leaked}}), file=f)
args = [w.replace("https://index.crates.io/", {url!r}) for w in sys.argv[1:]]
os.execv({real_curl!r}, [{real_curl!r}, *args])
"""

# Wraps `cargo`: passes `metadata` through to real cargo (recording leaked tokens), and intercepts
# `publish` so nothing ever contacts real crates.io (unless REAL_DRY_RUN=1 and --dry-run is set).
CARGO_WRAPPER = """#!{python} -IS
import json, os, pathlib, sys, time
leaked = [k for k in os.environ if k.upper() == "CARGO_REGISTRY_TOKEN" or (k.upper().startswith("CARGO_REGISTRIES_") and k.upper().endswith("_TOKEN"))]
with open({log!r}, "a") as f:
    print(json.dumps({{"cmd": "cargo", "argv": sys.argv[1:], "leaked_tokens": leaked}}), file=f)
if len(sys.argv) > 1 and sys.argv[1] == "metadata":
    os.execv({real_cargo!r}, [{real_cargo!r}, *sys.argv[1:]])
if len(sys.argv) > 1 and sys.argv[1] == "publish":
    if os.environ.get("REAL_DRY_RUN") == "1" and "--dry-run" in sys.argv[1:]:
        os.execv({real_cargo!r}, [{real_cargo!r}, *sys.argv[1:]])
    if os.environ.get("HOLD_PUBLISH"):
        pathlib.Path(os.environ["HOLD_PUBLISH"]).touch()
        while True:
            time.sleep(0.05)
    sys.exit(int(os.environ.get("FAKE_PUBLISH_EXIT", "0")))
os.execv({real_cargo!r}, [{real_cargo!r}, *sys.argv[1:]])
"""


class CargoPublishTest(DevTest):
    def setUp(self):
        self.folder = pathlib.Path(tempfile.mkdtemp(dir=self.dir.name))
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.registry = CargoRegistry()
        self.addCleanup(self.registry.close)
        self.bin = self.folder / "bin"
        self.bin.mkdir()
        self.log = self.folder / "calls.jsonl"
        self.home = self.folder / "home"
        self.home.mkdir()
        # Write a hostile ~/.curlrc that would fail curl if --disable were omitted.
        (self.home / ".curlrc").write_text("--definitely-invalid-curl-option\n")

        real_curl = shutil.which("curl")
        real_cargo = shutil.which("cargo")
        self.assertIsNotNone(real_curl)
        self.assertIsNotNone(real_cargo)

        curl_shim = self.bin / "curl"
        curl_shim.write_text(CURL_WRAPPER.format(python=sys.executable, log=str(self.log), url=self.registry.url, real_curl=real_curl))
        curl_shim.chmod(0o755)

        cargo_shim = self.bin / "cargo"
        cargo_shim.write_text(CARGO_WRAPPER.format(python=sys.executable, log=str(self.log), real_cargo=real_cargo))
        cargo_shim.chmod(0o755)

        self.env = {
            **os.environ,
            "HOME": str(self.home),
            "CURL_HOME": str(self.home),
            "RUSTUP_HOME": os.environ.get("RUSTUP_HOME", os.path.expanduser("~/.rustup")),
            "CARGO_HOME": str(self.folder / "cargo-home"),
            "PATH": f"{self.bin}:{os.environ['PATH']}",
            "CARGO_REGISTRY_TOKEN": "fake-test-token-do-not-leak",
            "CARGO_REGISTRIES_CRATES_IO_TOKEN": "fake-scoped-token",
        }

    def read_calls(self):
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text().splitlines() if line.strip()]

    def make_workspace(self, root):
        write(
            root / "Cargo.toml",
            """[workspace]
resolver = "2"
members = ["crates/a", "crates/b", "crates/c", "crates/d"]

[workspace.package]
version = "0.2.0"
edition = "2021"
license = "MIT"
description = "test crate"
""",
        )
        write(
            root / "crates/a/Cargo.toml",
            """[package]
name = "demo-a"
version.workspace = true
edition.workspace = true
license.workspace = true
description.workspace = true
""",
        )
        write(root / "crates/a/src/lib.rs", "pub fn a() -> u32 { 1 }\n")
        write(
            root / "crates/b/Cargo.toml",
            """[package]
name = "demo-b"
version.workspace = true
edition.workspace = true
license.workspace = true
description.workspace = true

[dependencies]
demo-a = { path = "../a", version = "0.2.0" }
""",
        )
        write(root / "crates/b/src/lib.rs", "pub fn b() -> u32 { demo_a::a() }\n")
        write(
            root / "crates/c/Cargo.toml",
            """[package]
name = "demo-private"
version.workspace = true
edition.workspace = true
publish = false
""",
        )
        write(root / "crates/c/src/lib.rs", "pub fn c() {}\n")
        write(
            root / "crates/d/Cargo.toml",
            """[package]
name = "demo-other-reg"
version.workspace = true
edition.workspace = true
publish = ["company-internal"]
""",
        )
        write(root / "crates/d/src/lib.rs", "pub fn d() {}\n")

    def run_publish(self, *words, cwd, extra_env=None):
        env = {**self.env, **(extra_env or {})}
        return subprocess.run(
            [os.environ["DEV_CARGO"], "publish", *words],
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )

    # @mara verifies REQ-CARGO-PUBLISH
    def test_skips_published_and_private_crates_and_isolates_tokens(self):
        root = self.folder / "ws"
        self.make_workspace(root)
        # First run: neither demo-a nor demo-b exists yet.
        res = self.run_publish(cwd=root)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("publishing demo-a 0.2.0, demo-b 0.2.0", res.stdout)

        calls = self.read_calls()
        curl_calls = [c for c in calls if c["cmd"] == "curl"]
        meta_calls = [c for c in calls if c["cmd"] == "cargo" and c["argv"][0] == "metadata"]
        pub_calls = [c for c in calls if c["cmd"] == "cargo" and c["argv"][0] == "publish"]
        self.assertEqual(len(curl_calls), 2)
        self.assertEqual(len(pub_calls), 1)

        # Tokens must never reach curl or cargo metadata, and must reach real cargo publish.
        for c in curl_calls + meta_calls:
            self.assertEqual(c["leaked_tokens"], [], f"token leaked to {c}")
        self.assertIn("CARGO_REGISTRY_TOKEN", pub_calls[0]["leaked_tokens"])

        # curl must pass --disable first and Cache-Control: no-cache + User-Agent.
        self.assertEqual(curl_calls[0]["argv"][0], "--disable")
        for _, path, headers in self.registry.requests:
            self.assertIn("de/mo/demo-", path)
            self.assertEqual(headers.get("Cache-Control"), "no-cache")
            self.assertTrue(headers.get("User-Agent", "").startswith("dev-cargo/"))
            self.assertNotIn("Authorization", headers)

        # cargo publish targets crates-io explicitly and omits publish=false / other-registry crates.
        argv = pub_calls[0]["argv"]
        self.assertIn("--registry", argv)
        self.assertEqual(argv[argv.index("--registry") + 1], "crates-io")
        self.assertIn("demo-a@0.2.0", argv)
        self.assertIn("demo-b@0.2.0", argv)
        self.assertNotIn("demo-private@0.2.0", argv)
        self.assertNotIn("demo-other-reg@0.2.0", argv)

        # Second run (resume after demo-a landed): skips demo-a and publishes only demo-b.
        self.log.unlink()
        self.registry.add_version("demo-a", "0.2.0", yanked=False)
        res2 = self.run_publish(cwd=root)
        self.assertEqual(res2.returncode, 0, res2.stderr)
        self.assertIn("crates.io already has demo-a 0.2.0", res2.stdout)
        self.assertIn("publishing demo-b 0.2.0", res2.stdout)
        pub2 = [c for c in self.read_calls() if c["cmd"] == "cargo" and c["argv"][0] == "publish"]
        self.assertEqual(len(pub2), 1)
        self.assertNotIn("demo-a@0.2.0", pub2[0]["argv"])
        self.assertIn("demo-b@0.2.0", pub2[0]["argv"])

        # Third run (demo-b yanked): both skipped, cargo publish is not called at all.
        self.log.unlink()
        self.registry.add_version("demo-b", "0.2.0", yanked=True)
        res3 = self.run_publish(cwd=root)
        self.assertEqual(res3.returncode, 0, res3.stderr)
        self.assertIn("crates.io already has demo-a 0.2.0", res3.stdout)
        self.assertIn("crates.io already has demo-b 0.2.0 (yanked)", res3.stdout)
        pub3 = [c for c in self.read_calls() if c["cmd"] == "cargo" and c["argv"][0] == "publish"]
        self.assertEqual(pub3, [])

    # @mara verifies REQ-CARGO-PUBLISH
    def test_dry_run_strips_tokens_and_checks_version_and_dev_version(self):
        root = self.folder / "ws-dry"
        self.make_workspace(root)

        # --dry-run strips Cargo tokens even from cargo publish.
        res = self.run_publish("--dry-run", cwd=root, extra_env={"DEV_VERSION": "0.2.0"})
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("would publish demo-a 0.2.0, demo-b 0.2.0", res.stdout)
        pub_calls = [c for c in self.read_calls() if c["cmd"] == "cargo" and c["argv"][0] == "publish"]
        self.assertEqual(len(pub_calls), 1)
        self.assertIn("--dry-run", pub_calls[0]["argv"])
        self.assertEqual(pub_calls[0]["leaked_tokens"], [])

        # DEV_VERSION mismatch fails before querying crates.io or calling cargo publish.
        self.log.unlink()
        self.registry.requests.clear()
        bad_env = self.run_publish("--dry-run", cwd=root, extra_env={"DEV_VERSION": "0.3.0"})
        self.assertNotEqual(bad_env.returncode, 0)
        self.assertIn("expected 0.3.0", bad_env.stderr)
        self.assertEqual(self.registry.requests, [])
        self.assertEqual([c for c in self.read_calls() if c["argv"][0] == "publish"], [])

        # Explicit VERSION argument mismatch also fails before any registry call.
        bad_arg = self.run_publish("0.4.0", "--dry-run", cwd=root)
        self.assertNotEqual(bad_arg.returncode, 0)
        self.assertIn("expected 0.4.0", bad_arg.stderr)
        self.assertEqual(self.registry.requests, [])

        # Explicit VERSION disagreeing with DEV_VERSION fails before any registry call.
        self.log.unlink()
        self.registry.requests.clear()
        conflict = self.run_publish("0.2.0", "--dry-run", cwd=root, extra_env={"DEV_VERSION": "0.3.0"})
        self.assertNotEqual(conflict.returncode, 0)
        self.assertIn("does not match DEV_VERSION", conflict.stderr)
        self.assertEqual(self.registry.requests, [])
        self.assertEqual([c for c in self.read_calls() if c["argv"][0] == "publish"], [])

        # Invalid, empty, or non-UTF-8 DEV_VERSION fails cleanly even when explicit VERSION is given.
        bad_fmt = self.run_publish("0.2.0", cwd=root, extra_env={"DEV_VERSION": "not-a-version"})
        self.assertNotEqual(bad_fmt.returncode, 0)
        self.assertIn("DEV_VERSION is not a valid version", bad_fmt.stderr)

        empty_env = self.run_publish("0.2.0", cwd=root, extra_env={"DEV_VERSION": ""})
        self.assertNotEqual(empty_env.returncode, 0)
        self.assertIn("DEV_VERSION is empty", empty_env.stderr)

        non_utf8_env = {os.fsencode(k): os.fsencode(v) for k, v in self.env.items()}
        non_utf8_env[b"DEV_VERSION"] = b"\xff"
        bad_utf8 = subprocess.run(
            [os.environ["DEV_CARGO"], "publish", "0.2.0"],
            cwd=root,
            env=non_utf8_env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertNotEqual(bad_utf8.returncode, 0)
        self.assertIn("DEV_VERSION is not valid UTF-8", bad_utf8.stderr)

    # @mara verifies REQ-CARGO-PUBLISH
    def test_retries_transient_index_errors_and_refuses_malformed_or_403(self):
        root = self.folder / "ws-retry"
        write(root / "Cargo.toml", '[package]\nname = "demo-r"\nversion = "0.2.0"\nedition = "2021"\n')
        write(root / "src/lib.rs", "pub fn r() {}\n")

        # Transient 503 with invalid UTF-8 bytes, then 429, then 200 with +build metadata succeeds and skips publish.
        self.registry.queue_failure("demo-r", 503, b"\xff\xfe bad proxy bytes")
        self.registry.queue_failure("demo-r", 429, b"Too Many Requests")
        self.registry.add_version("demo-r", "0.2.0+meta.1", yanked=False)
        res = self.run_publish("--dry-run", cwd=root)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("crates.io already has demo-r 0.2.0", res.stdout)
        self.assertEqual(len(self.registry.requests), 3)
        self.assertEqual([c for c in self.read_calls() if c["argv"][0] == "publish"], [])

        # Non-retryable 403 fails immediately on attempt 1 without calling cargo publish.
        self.log.unlink()
        self.registry.requests.clear()
        self.registry.set_raw("demo-r", 403, b"Forbidden")
        res403 = self.run_publish("--dry-run", cwd=root)
        self.assertNotEqual(res403.returncode, 0)
        self.assertIn("HTTP 403", res403.stderr)
        self.assertEqual(len(self.registry.requests), 1)
        self.assertEqual([c for c in self.read_calls() if c["argv"][0] == "publish"], [])

        # Misleading 200 responses (HTML, error JSON, mismatched crate, invalid semver) fail instead of treating crate as missing.
        for bad_body in (b"<html>proxy error</html>", b'{"error":"down"}', b'{"name":"wrong-crate","vers":"0.2.0"}\n', b'{"name":"demo-r","vers":"garbage"}\n'):
            self.log.unlink()
            self.registry.set_raw("demo-r", 200, bad_body)
            bad = self.run_publish("--dry-run", cwd=root)
            self.assertNotEqual(bad.returncode, 0, f"expected failure for {bad_body}")
            self.assertEqual([c for c in self.read_calls() if c["argv"][0] == "publish"], [])

        # Persistent 503 exhausts 4 attempts total and never calls cargo publish.
        self.log.unlink()
        self.registry.requests.clear()
        self.registry.set_raw("demo-r", 503, b"Service Unavailable")
        res503 = self.run_publish("--dry-run", cwd=root)
        self.assertNotEqual(res503.returncode, 0)
        self.assertIn("HTTP 503", res503.stderr)
        self.assertEqual(len(self.registry.requests), 4)
        self.assertEqual([c for c in self.read_calls() if c["argv"][0] == "publish"], [])

    # @mara verifies REQ-CARGO-PUBLISH
    def test_signal_stops_publish_cleanly(self):
        root = self.folder / "ws-sig"
        write(root / "Cargo.toml", '[package]\nname = "demo-sig"\nversion = "0.2.0"\nedition = "2021"\n')
        write(root / "src/lib.rs", "pub fn s() {}\n")
        held = self.folder / "held"
        env = {**self.env, "HOLD_PUBLISH": str(held)}
        proc = subprocess.Popen(
            [os.environ["DEV_CARGO"], "publish"],
            cwd=root,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
        )
        deadline = time.time() + 10
        while not held.exists() and time.time() < deadline:
            time.sleep(0.02)
        self.assertTrue(held.exists(), "publish did not start")
        proc.send_signal(signal.SIGTERM)
        out, err = proc.communicate(timeout=15)
        self.assertEqual(proc.returncode, 143, out + err)
