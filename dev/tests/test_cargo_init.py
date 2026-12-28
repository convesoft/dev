"""Checks `dev-cargo init` in a real terminal against a local crates.io stand-in, real curl, and Cargo."""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import tomllib

from cargo_registry import CargoRegistry
from support import DevTest, git


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


SECRET_TOKEN = "cio_SUPER_SECRET_TEST_TOKEN_999"

# Runs real `curl`, rewriting `https://index.crates.io/` and `https://crates.io/` to our local server,
# while asserting the secret token never appears in argv or environment variables.
CURL_WRAPPER = """#!{python} -IS
import json, os, sys
leaked_argv = [w for w in sys.argv[1:] if {secret!r} in w]
leaked_env = [k for k, v in os.environ.items() if {secret!r} in v or k.upper() == "CARGO_REGISTRY_TOKEN"]
with open({log!r}, "a") as f:
    print(json.dumps({{"cmd": "curl", "argv": sys.argv[1:], "leaked_argv": leaked_argv, "leaked_env": leaked_env}}), file=f)
args = [w.replace("https://index.crates.io/", {url!r}).replace("https://crates.io/", {url!r}) for w in sys.argv[1:]]
os.execv({real_curl!r}, [{real_curl!r}, *args])
"""

# Passes `cargo metadata` through to real cargo, and handles `cargo publish` for 0.0.0 placeholders
# by recording the staged manifest and adding the crate to a sidecar state file synced with the test.
CARGO_WRAPPER = """#!{python} -IS
import json, os, pathlib, sys, tomllib, urllib.request
with open({log!r}, "a") as f:
    print(json.dumps({{"cmd": "cargo", "argv": sys.argv[1:]}}), file=f)
if len(sys.argv) > 1 and sys.argv[1] == "metadata":
    os.execv({real_cargo!r}, [{real_cargo!r}, *sys.argv[1:]])
if len(sys.argv) > 1 and sys.argv[1] == "publish":
    manifest_idx = sys.argv.index("--manifest-path") + 1
    manifest_path = pathlib.Path(sys.argv[manifest_idx])
    staging_parent = manifest_path.parent.parent
    mode = staging_parent.stat().st_mode & 0o777
    parsed = tomllib.loads(manifest_path.read_text())
    name = parsed["package"]["name"]
    version = parsed["package"]["version"]
    with open({pub_log!r}, "a") as pf:
        print(json.dumps({{"name": name, "version": version, "package": parsed["package"], "staging_mode": mode, "has_license_file": (manifest_path.parent / "LICENSE").exists()}}), file=pf)
    rate_limit_on = os.environ.get("RATE_LIMIT_CRATE", "")
    if rate_limit_on and name == rate_limit_on:
        print("error: the remote server responded with an error (status 429 Too Many Requests): You have published too many new crates in a short period of time.", file=sys.stderr)
        sys.exit(101)
    fail_on = os.environ.get("FAIL_PUBLISH_CRATE", "")
    if fail_on and name == fail_on:
        print("error: no token found, please run `cargo login`", file=sys.stderr)
        sys.exit(101)
    # Register the newly created 0.0.0 crate in the local test registry via a test-only state file.
    created_file = pathlib.Path({created_file!r})
    items = json.loads(created_file.read_text()) if created_file.exists() else []
    items.append(name)
    created_file.write_text(json.dumps(items))
    sys.exit(0)
os.execv({real_cargo!r}, [{real_cargo!r}, *sys.argv[1:]])
"""


class CargoInitTest(DevTest):
    def setUp(self):
        self.folder = pathlib.Path(tempfile.mkdtemp(dir=self.dir.name))
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.registry = CargoRegistry()
        self.registry.valid_tokens.add(SECRET_TOKEN)
        self.registry.forbidden_tokens.add("cio_NO_SCOPE_TOKEN")
        self.addCleanup(self.registry.close)

        self.bin = self.folder / "bin"
        self.bin.mkdir()
        self.log = self.folder / "calls.jsonl"
        self.pub_log = self.folder / "published.jsonl"
        self.created_file = self.folder / "created.json"
        self.home = self.folder / "home"
        self.cargo_home = self.folder / "cargo-home"
        self.home.mkdir()
        self.cargo_home.mkdir()

        # Hook registry's crate_names lookup to also see crates created by CARGO_WRAPPER.
        orig_get = self.registry.handle_get
        orig_post = self.registry.handle_post
        created_file = self.created_file

        def sync_created():
            if created_file.exists():
                for name in json.loads(created_file.read_text()):
                    if name not in self.registry.crate_names:
                        self.registry.add_version(name, "0.0.0")

        def wrapped_get(req):
            sync_created()
            return orig_get(req)

        def wrapped_post(req):
            sync_created()
            return orig_post(req)

        self.registry.handle_get = wrapped_get
        self.registry.handle_post = wrapped_post

        real_curl = shutil.which("curl")
        real_cargo = shutil.which("cargo")
        self.assertIsNotNone(real_curl)
        self.assertIsNotNone(real_cargo)

        curl_shim = self.bin / "curl"
        curl_shim.write_text(CURL_WRAPPER.format(python=sys.executable, secret=SECRET_TOKEN, log=str(self.log), url=self.registry.url, real_curl=real_curl))
        curl_shim.chmod(0o755)

        cargo_shim = self.bin / "cargo"
        cargo_shim.write_text(CARGO_WRAPPER.format(python=sys.executable, log=str(self.log), pub_log=str(self.pub_log), created_file=str(self.created_file), real_cargo=real_cargo))
        cargo_shim.chmod(0o755)

        self.env = {
            **os.environ,
            "HOME": str(self.home),
            "CURL_HOME": str(self.home),
            "RUSTUP_HOME": os.environ.get("RUSTUP_HOME", os.path.expanduser("~/.rustup")),
            "CARGO_HOME": str(self.cargo_home),
            "PATH": f"{self.bin}:{os.environ['PATH']}",
        }
        self.env.pop("CARGO_REGISTRY_TOKEN", None)

    def make_repo(self, name, workflow="release.yml", env_line='environment = "release"\n'):
        repo = self.folder / name
        repo.mkdir(parents=True)
        git("init", "-q", cwd=repo)
        git("remote", "add", "origin", "git@github.com:me/tool.git", cwd=repo)
        write(repo / f".github/workflows/{workflow}", "name: Release\n")
        write(repo / "dev.toml", f'format = 1\n[extension.cargo]\nworkflow = "{workflow}"\n{env_line}')
        write(
            repo / "Cargo.toml",
            """[workspace]
resolver = "2"
members = ["crates/a", "crates/b", "crates/priv"]

[workspace.package]
version = "0.1.0"
edition = "2021"
license = "MIT OR Apache-2.0"
""",
        )
        write(repo / "crates/a/Cargo.toml", '[package]\nname = "init-a"\nversion.workspace = true\nedition.workspace = true\nlicense.workspace = true\n')
        write(repo / "crates/a/src/lib.rs", "pub fn a() {}\n")
        write(repo / "crates/b/Cargo.toml", '[package]\nname = "init-b"\nversion.workspace = true\nedition.workspace = true\nlicense-file = "MY_LICENSE"\n')
        write(repo / "crates/b/MY_LICENSE", "Custom license text\n")
        write(repo / "crates/b/src/lib.rs", "pub fn b() {}\n")
        write(repo / "crates/priv/Cargo.toml", '[package]\nname = "init-priv"\nversion.workspace = true\nedition.workspace = true\npublish = false\n')
        write(repo / "crates/priv/src/lib.rs", "pub fn p() {}\n")
        return repo

    def read_calls(self):
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text().splitlines() if line.strip()]

    def read_published(self):
        if not self.pub_log.exists():
            return []
        return [json.loads(line) for line in self.pub_log.read_text().splitlines() if line.strip()]

    def run_pty(self, *words, cwd, keys=b"y\n", extra_env=None):
        env = {**self.env, **(extra_env or {})}
        orig_cwd = os.getcwd()
        orig_env = os.environ.copy()
        try:
            os.chdir(cwd)
            os.environ.clear()
            os.environ.update(env)
            status, shown = self.terminal([os.environ["DEV_CARGO"], "init", *words], keys, when=b"Continue? [y/N] ", limit=20)
            return status, shown.decode("utf-8", errors="replace")
        finally:
            os.chdir(orig_cwd)
            os.environ.clear()
            os.environ.update(orig_env)

    # @mara verifies REQ-CARGO-INIT
    # @mara verifies REQ-CARGO-TOKEN
    def test_dry_run_terminal_check_and_full_init_with_credentials_file(self):
        repo = self.make_repo("repo-full")
        self.registry.add_version("init-a", "0.1.0")

        # 1. --dry-run works without a terminal and makes no writes.
        dry = subprocess.run([os.environ["DEV_CARGO"], "init", "--dry-run"], cwd=repo, env=self.env, capture_output=True, text=True, timeout=30)
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertIn("exists   init-a", dry.stdout)
        self.assertIn("create   init-b", dry.stdout)
        self.assertNotIn("init-priv", dry.stdout)
        self.assertEqual(self.read_published(), [])

        # 2. Without a terminal (and no --dry-run), init refuses immediately.
        notty = subprocess.run([os.environ["DEV_CARGO"], "init"], cwd=repo, env=self.env, capture_output=True, text=True, timeout=30)
        self.assertNotEqual(notty.returncode, 0)
        self.assertIn("needs a terminal", notty.stderr)

        # 3. Declining confirmation changes nothing.
        status_no, out_no = self.run_pty(cwd=repo, keys=b"n\n")
        self.assertEqual(status_no, 1)
        self.assertIn("Nothing changed.", out_no)
        self.assertEqual(self.read_published(), [])

        # 4. Real init with token in $CARGO_HOME/credentials.toml creates missing crate, connects both, and never leaks token.
        write(self.cargo_home / "credentials.toml", f'[registry]\ntoken = "{SECRET_TOKEN}"\n')
        self.log.unlink()
        status, out = self.run_pty(cwd=repo, keys=b"y\n")
        self.assertEqual(status, 0, out)
        self.assertIn("created init-b 0.0.0", out)
        self.assertIn("connected release.yml to init-a", out)
        self.assertIn("connected release.yml to init-b", out)
        self.assertIn("https://crates.io/settings/tokens", out)
        self.assertNotIn(SECRET_TOKEN, out)

        # Verify placeholder manifest, private 0700 staging directory, and license-file copy.
        pubs = self.read_published()
        self.assertEqual(len(pubs), 1)
        self.assertEqual(pubs[0]["name"], "init-b")
        self.assertEqual(pubs[0]["version"], "0.0.0")
        self.assertEqual(pubs[0]["package"]["repository"], "https://github.com/me/tool")
        self.assertEqual(pubs[0]["package"]["license-file"], "LICENSE")
        self.assertTrue(pubs[0]["has_license_file"])
        self.assertEqual(pubs[0]["staging_mode"], 0o700)

        # Verify token NEVER appeared in curl argv or env.
        curl_calls = [c for c in self.read_calls() if c["cmd"] == "curl"]
        self.assertGreaterEqual(len(curl_calls), 4)
        for c in curl_calls:
            self.assertEqual(c["leaked_argv"], [], f"token leaked in argv: {c}")
            self.assertEqual(c["leaked_env"], [], f"token leaked in env: {c}")

        # Verify Trusted Publishing state on the fake crates.io server.
        self.assertEqual(len(self.registry.trusted["init-a"]), 1)
        self.assertEqual(len(self.registry.trusted["init-b"]), 1)
        self.assertEqual(self.registry.trusted["init-b"][0]["workflow_filename"], "release.yml")
        self.assertEqual(self.registry.trusted["init-b"][0]["environment"], "release")

        # 5. Repeating init is idempotent: creates nothing and adds no duplicate publisher.
        self.pub_log.unlink()
        status2, out2 = self.run_pty(cwd=repo, keys=b"y\n")
        self.assertEqual(status2, 0, out2)
        self.assertIn("release.yml may already publish init-a", out2)
        self.assertIn("release.yml may already publish init-b", out2)
        self.assertEqual(self.read_published(), [])
        self.assertEqual(len(self.registry.trusted["init-a"]), 1)
        self.assertEqual(len(self.registry.trusted["init-b"]), 1)

    # @mara verifies REQ-CARGO-TOKEN
    # @mara verifies REQ-CARGO-INIT
    def test_missing_or_unscoped_token_prints_manual_settings_links_and_conflict_is_preserved(self):
        repo = self.make_repo("repo-manual")
        self.registry.add_version("init-a", "0.1.0")
        self.registry.add_version("init-b", "0.1.0")

        # 1. No token anywhere (e.g. OS keychain) prints settings links and exact values.
        status, out = self.run_pty(cwd=repo, keys=b"y\n")
        self.assertEqual(status, 1)
        self.assertIn("https://crates.io/crates/init-a/settings", out)
        self.assertIn("https://crates.io/crates/init-b/settings", out)
        self.assertIn("Repository owner:  me", out)
        self.assertIn("Repository name:   tool", out)
        self.assertIn("Workflow filename: release.yml", out)
        self.assertIn("Environment:       release", out)

        # 2. Token lacking trusted-publishing scope (403) also prints manual instructions without leaking token.
        status403, out403 = self.run_pty(cwd=repo, keys=b"y\n", extra_env={"CARGO_REGISTRY_TOKEN": "cio_NO_SCOPE_TOKEN"})
        self.assertEqual(status403, 1)
        self.assertIn("https://crates.io/crates/init-a/settings", out403)
        self.assertNotIn("cio_NO_SCOPE_TOKEN", out403)

        # 3. Existing conflicting publisher on init-a is NOT overwritten while init-b still gets connected.
        self.registry.add_trusted("init-a", "other", "repo", "other.yml", None)
        status_conf, out_conf = self.run_pty(cwd=repo, keys=b"y\n", extra_env={"CARGO_REGISTRY_TOKEN": SECRET_TOKEN})
        self.assertEqual(status_conf, 1)
        self.assertIn("init-a already has another Trusted Publisher", out_conf)
        self.assertIn("connected release.yml to init-b", out_conf)
        self.assertEqual(len(self.registry.trusted["init-a"]), 1)
        self.assertEqual(len(self.registry.trusted["init-b"]), 1)

    # @mara verifies REQ-CARGO-INIT
    def test_rate_limit_stops_creating_connects_ready_crates_and_resumes_cleanly(self):
        repo = self.make_repo("repo-rate")

        # Rate-limited on init-b: init-a is created and connected, init-b is reported to retry after cooldown.
        status, out = self.run_pty(cwd=repo, keys=b"y\n", extra_env={"CARGO_REGISTRY_TOKEN": SECRET_TOKEN, "RATE_LIMIT_CRATE": "init-b"})
        self.assertEqual(status, 1)
        self.assertIn("created init-a 0.0.0", out)
        self.assertIn("connected release.yml to init-a", out)
        self.assertIn("rate-limited new crate creation: init-b", out)
        self.assertEqual(len(self.registry.trusted["init-a"]), 1)
        self.assertNotIn("init-b", self.registry.trusted)

        # Second run after cooldown creates only init-b and finishes cleanly.
        self.pub_log.unlink()
        status2, out2 = self.run_pty(cwd=repo, keys=b"y\n", extra_env={"CARGO_REGISTRY_TOKEN": SECRET_TOKEN})
        self.assertEqual(status2, 0, out2)
        self.assertIn("release.yml may already publish init-a", out2)
        self.assertIn("created init-b 0.0.0", out2)
        self.assertIn("connected release.yml to init-b", out2)
        self.assertEqual([p["name"] for p in self.read_published()], ["init-b"])

    # @mara verifies REQ-CARGO-INIT
    def test_refuses_missing_workflow_non_github_remote_and_unlicensed_missing_crate(self):
        repo = self.make_repo("repo-bad")
        # Missing workflow file.
        (repo / ".github/workflows/release.yml").unlink()
        r1 = subprocess.run([os.environ["DEV_CARGO"], "init", "--dry-run"], cwd=repo, env=self.env, capture_output=True, text=True, timeout=30)
        self.assertNotEqual(r1.returncode, 0)
        self.assertIn("There is no workflow", r1.stderr)

        # Non-GitHub remote.
        write(repo / ".github/workflows/release.yml", "name: Release\n")
        git("remote", "set-url", "origin", "https://gitlab.example.com/me/tool.git", cwd=repo)
        r2 = subprocess.run([os.environ["DEV_CARGO"], "init", "--dry-run"], cwd=repo, env=self.env, capture_output=True, text=True, timeout=30)
        self.assertNotEqual(r2.returncode, 0)
        self.assertIn("github.com", r2.stderr)

        # Missing crate without license or license-file.
        git("remote", "set-url", "origin", "git@github.com:me/tool.git", cwd=repo)
        write(repo / "crates/a/Cargo.toml", '[package]\nname = "init-a"\nversion = "0.1.0"\nedition = "2021"\n')
        r3 = subprocess.run([os.environ["DEV_CARGO"], "init", "--dry-run"], cwd=repo, env=self.env, capture_output=True, text=True, timeout=30)
        self.assertNotEqual(r3.returncode, 0)
        self.assertIn("has no license or license-file", r3.stderr)

        # Environment rejected by crates.io (comma) fails in preflight before any publish.
        write(repo / "dev.toml", 'format = 1\n[extension.cargo]\nworkflow = "release.yml"\nenvironment = "prod, west"\n')
        r4 = subprocess.run([os.environ["DEV_CARGO"], "init", "--dry-run"], cwd=repo, env=self.env, capture_output=True, text=True, timeout=30)
        self.assertEqual(r4.returncode, 2)
        self.assertIn("extension.cargo.environment", r4.stderr)

    # @mara verifies REQ-CARGO-INIT
    # @mara verifies REQ-CARGO-TOKEN
    def test_credentials_precedence_redaction_reconciliation_conflict_and_api_429(self):
        repo = self.make_repo("repo-hardening")
        self.registry.add_version("init-a", "0.1.0")
        self.registry.add_version("init-b", "0.1.0")

        # 1. Extensionless `credentials` takes precedence over `credentials.toml`, matching Cargo.
        write(self.cargo_home / "credentials", f'[registry]\ntoken = "{SECRET_TOKEN}"\n')
        write(self.cargo_home / "credentials.toml", '[registry]\ntoken = "cio_NO_SCOPE_TOKEN"\n')
        status, out = self.run_pty(cwd=repo, keys=b"y\n")
        self.assertEqual(status, 0, out)
        self.assertIn("connected release.yml to init-a", out)
        self.assertIn("connected release.yml to init-b", out)

        # 2. Server echoing the token in an error body is redacted from output.
        self.registry.trusted.clear()
        echo_token = "cio_ECHOED_SECRET_777"
        orig_check = self.registry._check_auth
        def echo_auth(req):
            return 403, {"errors": [{"detail": f"bad token {echo_token}"}]}
        self.registry._check_auth = echo_auth
        try:
            st_red, out_red = self.run_pty(cwd=repo, keys=b"y\n", extra_env={"CARGO_REGISTRY_TOKEN": echo_token})
            self.assertEqual(st_red, 1)
            self.assertNotIn(echo_token, out_red)
            self.assertIn("[REDACTED]", out_red)
        finally:
            self.registry._check_auth = orig_check

        # 3. POST 503 followed by a concurrent conflicting publisher on reconciliation GET does not stack a second publisher.
        self.registry.trusted.clear()
        orig_post = self.registry.handle_post
        def conflict_on_503(req):
            if not getattr(self, "_did_503", False):
                self._did_503 = True
                self.registry.add_trusted("init-a", "other", "repo", "other.yml", None)
                return self.registry.send(req, 503, b"Service Unavailable")
            return orig_post(req)
        self.registry.handle_post = conflict_on_503
        try:
            st_c, out_c = self.run_pty(cwd=repo, keys=b"y\n", extra_env={"CARGO_REGISTRY_TOKEN": SECRET_TOKEN})
            self.assertEqual(st_c, 1)
            self.assertIn("init-a already has another Trusted Publisher", out_c)
            self.assertEqual(len(self.registry.trusted["init-a"]), 1)
        finally:
            self.registry.handle_post = orig_post

        # 4. Persistent API 429 prints cooldown and resumption guidance.
        self.registry.trusted.clear()
        self.registry.fail_queue["api/v1/trusted_publishing/github_configs"] = [(429, b'{"errors":[{"detail":"slow down"}]}')] * 5
        st_429, out_429 = self.run_pty(cwd=repo, keys=b"y\n", extra_env={"CARGO_REGISTRY_TOKEN": SECRET_TOKEN})
        self.assertEqual(st_429, 1)
        self.assertIn("Wait for the cooldown", out_429)
        self.assertIn("dev cargo init", out_429)

        # 5. Extensionless `credentials` without a crates.io token does NOT fall back to `credentials.toml`.
        self.registry.trusted.clear()
        write(self.cargo_home / "credentials", '[registries.private]\ntoken = "priv_token"\n')
        write(self.cargo_home / "credentials.toml", f'[registry]\ntoken = "{SECRET_TOKEN}"\n')
        st_cred, out_cred = self.run_pty(cwd=repo, keys=b"y\n")
        self.assertEqual(st_cred, 1)
        self.assertIn("https://crates.io/crates/init-a/settings", out_cred)
        self.assertEqual(self.registry.trusted.get("init-a", []), [])
        (self.cargo_home / "credentials").unlink()
        (self.cargo_home / "credentials.toml").unlink()

        # 6. Committed POST returning 503 with stale empty reconciliation GET never sends a second POST.
        self.registry.trusted.clear()
        post_count = 0
        orig_get = self.registry.handle_get
        orig_post2 = self.registry.handle_post
        def stale_get(req):
            if req.path.startswith("/api/v1/trusted_publishing/github_configs"):
                return self.registry.send_json(req, 200, {"github_configs": [], "meta": {"total": 0, "next_page": None}})
            return orig_get(req)
        def commit_then_503(req):
            nonlocal post_count
            post_count += 1
            self.registry.add_trusted("init-a", "me", "tool", "release.yml", "release")
            return self.registry.send(req, 503, b"Service Unavailable")
        self.registry.handle_get = stale_get
        self.registry.handle_post = commit_then_503
        try:
            st_amb, out_amb = self.run_pty(cwd=repo, keys=b"y\n", extra_env={"CARGO_REGISTRY_TOKEN": SECRET_TOKEN})
            self.assertEqual(st_amb, 1)
            self.assertEqual(post_count, 1, "ambiguous POST must never be retried after stale reconciliation")
            self.assertEqual(len(self.registry.trusted["init-a"]), 1)
            self.assertIn("uncertain response", out_amb)
        finally:
            self.registry.handle_get = orig_get
            self.registry.handle_post = orig_post2

        # 7. Mixed workspace (existing + missing) with no login still prints manual settings for the existing crate.
        mixed = self.make_repo("repo-mixed")
        self.registry.add_version("init-a", "0.1.0")
        self.registry.crates.pop("in/it/init-b", None)
        self.registry.crate_names.discard("init-b")
        st_mix, out_mix = self.run_pty(cwd=mixed, keys=b"y\n", extra_env={"FAIL_PUBLISH_CRATE": "init-b"})
        self.assertEqual(st_mix, 1)
        self.assertIn("https://crates.io/crates/init-a/settings", out_mix)
        self.assertIn("Repository owner:  me", out_mix)
        self.assertIn("could not create placeholder for init-b", out_mix)

        # 8. Persistent sparse-index HTTP 429 gives cooldown and rerun guidance.
        self.registry.set_raw("init-a", 429, b"Too Many Requests")
        r_idx = subprocess.run([os.environ["DEV_CARGO"], "init", "--dry-run"], cwd=mixed, env=self.env, capture_output=True, text=True, timeout=30)
        self.assertNotEqual(r_idx.returncode, 0)
        self.assertIn("HTTP 429", r_idx.stderr)
        self.assertIn("Wait for the cooldown", r_idx.stderr)
        self.registry.raw_override.pop("in/it/init-a", None)

        # 9. Missing crate versioned 0.0.0 warns about placeholder collision.
        zero = self.make_repo("repo-zero")
        write(zero / "Cargo.toml", (zero / "Cargo.toml").read_text().replace('version = "0.1.0"', 'version = "0.0.0"'))
        r_zero = subprocess.run([os.environ["DEV_CARGO"], "init", "--dry-run"], cwd=zero, env=self.env, capture_output=True, text=True, timeout=30)
        self.assertEqual(r_zero.returncode, 0, r_zero.stderr)
        self.assertIn("collides with the placeholder", r_zero.stdout)

        # 10. Phase 2 HTTP 400 error does not hide earlier placeholder 429 cooldown guidance.
        self.registry.trusted.clear()
        self.registry.fail_queue["api/v1/trusted_publishing/github_configs"] = [(400, b'{"errors":[{"detail":"bad request"}]}')]
        st_p2, out_p2 = self.run_pty(cwd=mixed, keys=b"y\n", extra_env={"CARGO_REGISTRY_TOKEN": SECRET_TOKEN, "RATE_LIMIT_CRATE": "init-b"})
        self.assertEqual(st_p2, 1)
        self.assertIn("rate-limited new crate creation: init-b", out_p2)
        self.assertIn("Wait for the cooldown", out_p2)
        self.assertIn("HTTP 400", out_p2)

        # 11. Legacy top-level `token` in extensionless `credentials` is accepted.
        self.registry.trusted.clear()
        self.registry.add_version("init-b", "0.1.0")
        write(self.cargo_home / "credentials", f'token = "{SECRET_TOKEN}"\n')
        st_leg, out_leg = self.run_pty(cwd=repo, keys=b"y\n")
        self.assertEqual(st_leg, 0, out_leg)
        self.assertIn("connected release.yml to init-a", out_leg)
        (self.cargo_home / "credentials").unlink()

        # 12. POST 503 followed by reconciliation GET 429 preserves settings-first uncertain-write warning.
        self.registry.trusted.clear()
        orig_get3 = self.registry.handle_get
        orig_post3 = self.registry.handle_post
        post_seen = False
        def get_429_after_post(req):
            if post_seen and req.path.startswith("/api/v1/trusted_publishing/github_configs"):
                return self.registry.send_json(req, 429, {"errors": [{"detail": "too fast"}]})
            return orig_get3(req)
        def post_503_once(req):
            nonlocal post_seen
            post_seen = True
            self.registry.add_trusted("init-a", "me", "tool", "release.yml", "release")
            return self.registry.send(req, 503, b"Service Unavailable")
        self.registry.handle_get = get_429_after_post
        self.registry.handle_post = post_503_once
        try:
            st_r429, out_r429 = self.run_pty(cwd=repo, keys=b"y\n", extra_env={"CARGO_REGISTRY_TOKEN": SECRET_TOKEN})
            self.assertEqual(st_r429, 1)
            self.assertIn("uncertain response", out_r429)
            self.assertIn("https://crates.io/crates/init-a/settings first", out_r429)
            self.assertEqual(len(self.registry.trusted["init-a"]), 1)
        finally:
            self.registry.handle_get = orig_get3
            self.registry.handle_post = orig_post3

    # @mara verifies REQ-CARGO-SETTINGS
    # @mara verifies REQ-CARGO-INIT
    # @mara verifies REQ-CARGO-TOKEN
    def test_monorepo_root_settings_apply_to_projects_and_root_without_manifest_names_folders(self):
        repo = self.folder / "repo-mono"
        repo.mkdir(parents=True)
        git("init", "-q", cwd=repo)
        git("remote", "add", "origin", "git@github.com:me/mono.git", cwd=repo)
        write(repo / ".github/workflows/release.yml", "name: Release\n")
        write(repo / "dev.toml", 'format = 1\n[extension.cargo]\nworkflow = "release.yml"\nenvironment = "release"\n')
        write(repo / "crates/engine/dev.toml", "format = 1\n")
        write(
            repo / "crates/engine/Cargo.toml",
            '[package]\nname = "mono-engine"\nversion = "0.3.0"\nedition = "2021"\nlicense = "MIT"\n',
        )
        write(repo / "crates/engine/src/lib.rs", "pub fn e() {}\n")
        write(repo / "packages/web/dev.toml", "format = 1\n")

        # Wrap `git` to assert CARGO_REGISTRY_TOKEN never leaks into Git during project discovery.
        real_git = shutil.which("git")
        self.assertIsNotNone(real_git)
        git_log = self.folder / "git-calls.jsonl"
        git_shim = self.bin / "git"
        git_shim.write_text(
            f"#!{sys.executable} -IS\n"
            f"import json, os, sys\n"
            f"leaked = [k for k in os.environ if k.upper() == 'CARGO_REGISTRY_TOKEN' or (k.upper().startswith('CARGO_REGISTRIES_') and k.upper().endswith('_TOKEN'))]\n"
            f"with open({str(git_log)!r}, 'a') as f:\n"
            f"    print(json.dumps({{'argv': sys.argv[1:], 'leaked': leaked}}), file=f)\n"
            f"os.execv({real_git!r}, [{real_git!r}, *sys.argv[1:]])\n"
        )
        git_shim.chmod(0o755)
        self.addCleanup(lambda: git_shim.unlink(missing_ok=True))

        tok_env = {**self.env, "CARGO_REGISTRY_TOKEN": SECRET_TOKEN}

        # 1. At root without Cargo.toml (even before workflow is configured), `init --dry-run` names the Cargo project folder.
        write(repo / "dev.toml", "format = 1\n")
        at_root_no_wf = subprocess.run([os.environ["DEV_CARGO"], "init", "--dry-run"], cwd=repo, env=tok_env, capture_output=True, text=True, timeout=30)
        self.assertEqual(at_root_no_wf.returncode, 1, at_root_no_wf.stdout + at_root_no_wf.stderr)
        self.assertIn("crates/engine", at_root_no_wf.stderr)
        self.assertNotIn("packages/web", at_root_no_wf.stderr)

        write(repo / "dev.toml", 'format = 1\n[extension.cargo]\nworkflow = "release.yml"\nenvironment = "release"\n')
        at_root = subprocess.run([os.environ["DEV_CARGO"], "init", "--dry-run"], cwd=repo, env=tok_env, capture_output=True, text=True, timeout=30)
        self.assertEqual(at_root.returncode, 1, at_root.stdout + at_root.stderr)
        self.assertIn("crates/engine", at_root.stderr)
        self.assertNotIn("packages/web", at_root.stderr)

        # 2. Inside `crates/engine`, `init --dry-run` uses the root `[extension.cargo]` workflow & environment.
        in_engine = subprocess.run([os.environ["DEV_CARGO"], "init", "--dry-run"], cwd=repo / "crates/engine", env=tok_env, capture_output=True, text=True, timeout=30)
        self.assertEqual(in_engine.returncode, 0, in_engine.stdout + in_engine.stderr)
        self.assertIn("May publish    release.yml in me/mono on GitHub", in_engine.stdout)
        self.assertIn("Environment    release", in_engine.stdout)
        self.assertIn("create   mono-engine", in_engine.stdout)

        # Verify `git` never received any Cargo registry token.
        git_calls = [json.loads(line) for line in git_log.read_text().splitlines() if line.strip()]
        self.assertGreaterEqual(len(git_calls), 2)
        for call in git_calls:
            self.assertEqual(call["leaked"], [], f"token leaked to git: {call}")

        # 3. Putting `[extension.cargo]` in a project's `dev.toml` is an error (exit 2).
        write(repo / "crates/engine/dev.toml", 'format = 1\n[extension.cargo]\nworkflow = "other.yml"\n')
        for cmd in (["init", "--dry-run"], ["version"], ["publish", "--dry-run"]):
            bad = subprocess.run([os.environ["DEV_CARGO"], *cmd], cwd=repo / "crates/engine", env=tok_env, capture_output=True, text=True, timeout=30)
            self.assertEqual(bad.returncode, 2, f"{cmd}: {bad.stdout}{bad.stderr}")
            self.assertIn("belongs only in the dev.toml at the root of the repository", bad.stderr)
