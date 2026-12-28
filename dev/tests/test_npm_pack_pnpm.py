"""Checks `dev-npm pack` with `client = "pnpm"`, with the real pnpm if there is one, and with a program that stands in for it."""
import json
import os
import shutil
import sys
import unittest

from test_npm import OTHER, OWN, script
from test_npm_pack import NOTICES, PackTest

# Stands in for pnpm. Like pnpm, it writes package.json anew, resolves `workspace:` and `catalog:`, packs links
# and takes a licence from the root of the workspace. It refuses a call that lets the repository change
# the result, and runs a script of it if the call does not forbid that. The file `break` beside it says what goes
# wrong: `dry` and `pack` hold fields for package.json, and `add` and `drop` a file in the tarball.
PNPM = f"""#!{sys.executable} -IS
import gzip, io, json, os, pathlib, sys, tarfile
fake = pathlib.Path(sys.argv[0]).parent
words = sys.argv[1:]
with open(fake / "calls", "a") as calls:
    print(*words, file=calls)
def refuse(text):
    print(json.dumps({{"error": {{"code": "ERR_PNPM_X", "message": text}}}}))
    sys.exit(1)
if "--config.pm-on-fail=ignore" not in words:
    refuse("would start the pnpm of the repository")
if os.environ.get("COREPACK_ENABLE_PROJECT_SPEC") != "0" or os.environ.get("COREPACK_ENABLE_AUTO_PIN") != "0":
    refuse("corepack project spec not disabled")
if "--version" in words:
    print(os.environ.get("PNPM", "12.23.0"))
    sys.exit()
here = pathlib.Path.cwd()
root = next((folder for folder in (here, *here.parents) if (folder / "pnpm-workspace.yaml").exists()), here)
# The tests write this file as JSON, which is YAML too.
workspace = json.loads((root / "pnpm-workspace.yaml").read_text()) if (root / "pnpm-workspace.yaml").exists() else {{}}
if words[:3] == ["config", "get", "catalogs"]:
    print(json.dumps({{"default": workspace.get("catalog", {{}}), **workspace.get("catalogs", {{}})}}))
    sys.exit()
for option in ("--json", "--config.ignore-scripts=true", "--config.ignore-pnpmfile=true", "--config.embed-readme=false", "--config.skip-manifest-obfuscation=false"):
    if option not in words:
        refuse(f"{{option}} is missing")
dry = "--dry-run" in words
if not dry and "--ignore-workspace" not in words:
    refuse("would use the workspace")
broken = json.loads((fake / "break").read_text()) if (fake / "break").exists() else {{}}
source = json.loads((here / "package.json").read_text())
manifest = dict(sorted((key, value) for key, value in source.items() if key not in ("packageManager", "pnpm")))
if "scripts" in manifest:
    manifest["scripts"] = {{key: value for key, value in manifest["scripts"].items() if key not in ("prepublishOnly", "prepack", "prepare", "postpack", "publish", "postpublish")}}
versions = {{}}
for file in root.glob("packages/*/package.json"):
    package = json.loads(file.read_text())
    versions[package["name"]] = package.get("version")
def convert(name, wanted):
    if wanted.startswith("catalog:"):
        wanted = (workspace["catalogs"][wanted[8:]] if wanted[8:] else workspace["catalog"])[name]
    if not wanted.startswith("workspace:"):
        return wanted
    target, _, sign = wanted[10:].rpartition("@") if "@" in wanted[11:] else (name, "", wanted[10:])
    if sign.startswith("."):
        return versions[name]
    if sign not in ("", "*", "^", "~"):
        return sign
    if target not in versions:
        refuse(f"Cannot resolve workspace protocol of dependency {{name}}")
    return ("" if target == name else f"npm:{{target}}@") + sign.strip("*") + versions[target]
for table in ("dependencies", "optionalDependencies", "peerDependencies", "devDependencies"):
    if table in manifest:
        manifest[table] = {{name: convert(name, wanted) for name, wanted in manifest[table].items()}}
config = manifest.pop("publishConfig", {{}})
manifest.update({{key: value for key, value in config.items() if key in ("main", "types", "exports", "bin", "browser")}})
if rest := {{key: value for key, value in config.items() if key not in ("main", "types", "exports", "bin", "browser")}}:
    manifest["publishConfig"] = rest
if isinstance(manifest.get("bin"), str):
    manifest["bin"] = {{manifest["name"].split("/")[-1]: manifest["bin"]}}
if isinstance(manifest.get("repository"), str):
    manifest["repository"] = {{"type": "git", "url": "git+https://github.com/" + manifest["repository"] + ".git"}}
if manifest["name"] == "@me/library":
    manifest.update(broken.get("dry" if dry else "pack", {{}}))
files = {{}}
chosen = [entry.strip("/") for entry in source.get("files", [""])]
for folder, folders, names in os.walk(here):
    folders[:] = [name for name in folders if name not in (".git", "node_modules")]
    for name in names + [name for name in folders if (pathlib.Path(folder) / name).is_symlink()]:
        path = str((pathlib.Path(folder) / name).relative_to(here))
        always = "/" not in path and path.upper().startswith(("README", "LICENSE", "PACKAGE.JSON"))
        if always or any(path == entry or not entry or path.startswith(entry + "/") for entry in chosen):
            files[path] = here / path
if "--ignore-workspace" not in words and "LICENSE" not in files and (root / "LICENSE").exists():
    files["LICENSE"] = root / "LICENSE"
files.pop(broken.get("drop"), None)
if broken.get("add") and not dry:
    files[broken["add"]] = here / "package.json"
if not dry:
    place = pathlib.Path(next(word for word in words if word.startswith("--pack-destination=")).partition("=")[2])
    name = manifest["name"].removeprefix("@").replace("/", "-")
    with open(place / f"{{name}}-{{manifest['version']}}.tgz", "wb") as out, gzip.GzipFile("", "wb", 9, out, 0) as packed, tarfile.open(fileobj=packed, mode="w") as tar:
        for path, file in sorted(files.items()):
            content = json.dumps(manifest).encode() if path == "package.json" else file.read_bytes()
            entry = tarfile.TarInfo(f"package/{{path}}")
            entry.size, entry.mode = len(content), 0o755 if os.access(file, os.X_OK) else 0o644
            tar.addfile(entry, io.BytesIO(content))
print(json.dumps({{"name": manifest["name"], "version": manifest["version"], "filename": "x.tgz", "files": [{{"path": path}} for path in files], "manifest": manifest}}))
"""


class PnpmPack(PackTest):
    """Nothing but the client, Git and tar is on the PATH, so neither npm nor Node."""

    def setUp(self):
        super().setUp()
        self.bin = self.folder / "bin"
        self.bin.mkdir()
        for name in ("git", "tar", "gzip"):
            (self.bin / name).symlink_to(shutil.which(name))
        self.environment["PATH"] = str(self.bin)
        self.environment["HOME"] = str(self.folder)
        self.environment["COREPACK_ENABLE_PROJECT_SPEC"] = "1"
        self.environment["COREPACK_ENABLE_AUTO_PIN"] = "1"

    def use(self, client):
        if client == "real":
            (self.bin / "pnpm").symlink_to(shutil.which("pnpm"))
        else:
            script(self.bin / "pnpm", PNPM)

    def declare(self, *packages, **options):
        super().declare(*packages, **{"top": 'client = "pnpm"\n', **options})

    def refuses(self, message):
        ran = self.pack()
        self.assertEqual((ran.returncode, ran.stdout), (1, ""), ran.stderr)
        self.assertIn(message, " ".join(ran.stderr.split()))

    def workspace(self, **fields):
        """A library that depends on another package of its workspace, whose package.json has an old version.
        The workspace has settings and hooks that would change the tarball."""
        self.write("pnpm-workspace.yaml", {"packages": ["packages/*"], "catalog": {"far": "^3.0.0", "nested": "npm:far@catalog:old"}, "catalogs": {"old": {"older": "^1.0.0", "@me/near": "workspace:^", "hidden": "workspace:*"}}, "embedReadme": True, "skipManifestObfuscation": True, "ignoreScripts": False})
        self.write("package.json", {"name": "root", "private": True, "packageManager": "pnpm@11.0.0"})
        self.write(".pnpmfile.cjs", "module.exports = {hooks: {beforePacking: (manifest) => ({...manifest, hooked: true})}}\n")
        self.write("LICENSE", "the licence")
        self.write("COPYING", "of the workspace")
        self.write("packages/near/package.json", {"name": "@me/near", "version": "0.4.2"})
        self.write("packages/near/index.js", "")
        self.write("packages/hidden/package.json", {"name": "hidden", "version": "0.1.0"})
        manifest = {
            "name": "@me/library", "version": "0.0.0", "main": "src/index.ts", "files": ["dist"],
            "publishConfig": {"access": "public", "main": "./dist/index.js"}, "bin": "dist/cli.js", "repository": "me/library",
            "packageManager": "pnpm@11.0.0", "pnpm": {"overrides": {"far": "3"}},
            "scripts": {"prepack": "touch ran", "prepare": "touch ran", "postpack": "touch ran", "postinstall": "echo"},
            "number": 1.50, "dependencies": {"@me/near": "workspace:*", "far": "catalog:", "older": "catalog:old", "plain": "^2.0.0"},
            "devDependencies": {"hidden": "workspace:*"}, "peerDependencies": {"@me/near": "workspace:^"}, **fields,
        }
        self.write("packages/library/package.json", {key: value for key, value in manifest.items() if value is not None})
        for file in ("dist/index.js", "dist/cli.js", "src/index.ts"):
            self.write(f"packages/library/{file}", "")
        if not (self.repository / "packages/library/dist/link.js").is_symlink():
            (self.repository / "packages/library/dist/link.js").symlink_to("index.js")
        self.declare('name = "@me/library"\nfrom = "packages/library"\n', 'name = "@me/near"\nfrom = "packages/near"\n')

    def check_platforms(self):
        program = self.program(f"linux-{OWN}").read_bytes()
        self.program(f"linux-{OTHER}")
        self.declare(self.tool("shell", more='description = "Does it"\nfiles = ["docs"]\n' + NOTICES))
        self.packed()
        about = {"version": "1.2.3", "license": "MIT", "repository": {"type": "git", "url": "git+https://github.com/me/tool.git"}}
        manifest, files = self.read("@me/tool")
        self.assertEqual(manifest, {**about, "name": "@me/tool", "description": "Does it", "os": ["!win32"], "bin": {"tool": "tool.sh"}, "optionalDependencies": {f"@me/tool-linux-{cpu}": "1.2.3" for cpu in (OWN, OTHER)}})
        self.assertEqual({path: mode for path, (_, mode) in files.items()}, {"tool.sh": 0o755, "docs/index.md": 0o644, "docs/more/deep.md": 0o644, "LICENSE-MIT": 0o644, "README.md": 0o644, "package.json": 0o644})
        manifest, files = self.read(f"@me/tool-linux-{OWN}")
        self.assertEqual((manifest["os"], manifest["cpu"]), (["linux"], [OWN]))
        self.assertEqual({path: mode for path, (_, mode) in files.items()}, {"1.2.3/tool": 0o755, "NOTICES.txt": 0o644, "LICENSE-MIT": 0o644, "package.json": 0o644})
        self.assertEqual(files["1.2.3/tool"][0], program)
        before = self.bytes()
        self.packed(umask=0o077, env={**self.environment, "pnpm_config_embed_readme": "true", "PNPM_CONFIG_PACK_DESTINATION": "/nowhere", "TAR_OPTIONS": "--exclude=*"})
        self.assertEqual(self.bytes(), before)

    def check_workspace(self):
        self.workspace()
        before = {path for path in self.repository.rglob("*") if ".git" not in path.parts}
        self.packed()
        manifest, files = self.read("@me/library")
        self.assertIn(manifest.pop("repository")["url"], ("me/library", "git+https://github.com/me/library.git"))
        self.assertEqual(manifest, {
            "name": "@me/library", "version": "1.2.3", "main": "./dist/index.js", "files": ["dist", "/LICENSE", "/LICENSE-MIT", "/README.md"],
            "publishConfig": {"access": "public"}, "bin": {"library": "dist/cli.js"}, "scripts": {"postinstall": "echo"}, "number": 1.5, "license": "MIT",
            "dependencies": {"@me/near": "1.2.3", "far": "^3.0.0", "older": "^1.0.0", "plain": "^2.0.0"},
            "devDependencies": {"hidden": "0.1.0"}, "peerDependencies": {"@me/near": "^1.2.3"},
        })
        # Neither the link nor the other licence of the workspace.
        self.assertEqual(set(files), {"dist/index.js", "dist/cli.js", "LICENSE", "LICENSE-MIT", "README.md", "package.json"})
        self.assertEqual(self.read("@me/near")[0]["version"], "1.2.3")
        made = {path for path in self.repository.rglob("*") if ".git" not in path.parts and "out" not in path.relative_to(self.repository).parts} - before
        self.assertFalse(made, "pnpm wrote into the repository")
        for wanted, expected in (("workspace:", "1.2.3"), ("workspace:~", "~1.2.3"), ("workspace:^", "^1.2.3"), ("catalog:old", "^1.2.3")):
            with self.subTest(wanted):
                self.workspace(dependencies={"@me/near": wanted}, browser={"./dist/index": "./dist/cli.js", "util": False, "fs": "other"}, unpkg="dist/index.js")
                self.packed()
                self.assertEqual(self.read("@me/library")[0]["dependencies"], {"@me/near": expected})
        self.workspace(optionalDependencies={"other": "workspace:@me/near@^"})
        self.packed()
        self.assertEqual(self.read("@me/library")[0]["optionalDependencies"], {"other": "npm:@me/near@^1.2.3"})

    def check_refusals(self):
        range_message = "but that does not follow the version of the release. Write workspace:*, workspace:^ or workspace:~."
        unknown = "but dev.toml does not declare hidden, so this release does not publish it. Declare it, or write a version."
        for fields, message in (
            ({"dependencies": {"hidden": "workspace:*"}}, f'@me/library depends on hidden as "workspace:*" in packages/library/package.json, {unknown}'),
            ({"peerDependencies": {"hidden": "workspace:^"}}, unknown),
            ({"optionalDependencies": {"hidden": "catalog:old"}}, f'depends on hidden as "workspace:*" in packages/library/package.json, {unknown}'),
            ({"dependencies": {"@me/near": "workspace:^0.4.0"}}, range_message),
            ({"dependencies": {"@me/near": "workspace:../near"}}, range_message),
            ({"dependencies": {"near": "../near"}}, '@me/library depends on near as "../near"'),
            ({"dependencies": {"near": "link:../near"}}, '@me/library depends on near as "link:../near"'),
            ({"publishConfig": {"directory": "dist"}}, 'packages/library/package.json has "directory" in its publishConfig.'),
            ({"publishConfig": {"name": "other"}}, 'packages/library/package.json has "name" in its publishConfig.'),
            ({"publishConfig": {"main": "./dist/other.js"}}, '@me/library lacks ./dist/other.js, which "main" in packages/library/package.json names.'),
            ({"publishConfig": {"main": "./dist/index.js", "browser": "./dist/other.js"}}, '@me/library lacks ./dist/other.js, which "browser" in packages/library/package.json names.'),
            ({"unpkg": "./dist/other.js"}, '@me/library lacks ./dist/other.js, which "unpkg" in packages/library/package.json names.'),
            ({"dependencies": {"nested": "catalog:"}}, '@me/library depends on nested as "npm:far@catalog:old"'),
            ({"bundleDependencies": ["@me/near"]}, "@me/library bundles @me/near of the workspace in packages/library/package.json"),
            ({"bundledDependencies": True}, "@me/library bundles @me/near of the workspace in packages/library/package.json"),
            ({"private": True}, "@me/library is private"),
        ):
            with self.subTest(message):
                self.workspace(**fields)
                self.refuses(message)
                self.assertFalse(self.tarballs.exists())


class StandIn(PnpmPack):
    def setUp(self):
        super().setUp()
        self.use("stand-in")

    # @mara verifies REQ-NPM-PACK
    # @mara verifies REQ-NPM-PACK-PNPM
    def test_platforms_are_packed_without_npm(self):
        self.check_platforms()

    # @mara verifies REQ-NPM-PACK-PNPM
    def test_workspace_gets_the_version_of_the_release(self):
        self.check_workspace()

    # @mara verifies REQ-NPM-PACK-CHECKS
    # @mara verifies REQ-NPM-PACK-PNPM
    def test_dependency_that_nobody_could_install_is_refused(self):
        self.check_refusals()

    # @mara verifies REQ-NPM-PACK-CHECKS
    # @mara verifies REQ-NPM-PACK-PNPM
    def test_any_other_change_is_refused(self):
        file = "packages/library/package.json"
        for broken, message in (
            ({"dry": {"hooked": True}}, f'pnpm changed "hooked" of {file}'),
            ({"dry": {"main": "./dist/cli.js"}}, f'pnpm changed "main" of {file}'),
            ({"dry": {"exports": {"default": "./dist/index.js", "node": "./dist/cli.js"}}}, f'pnpm changed "exports" of {file}'),
            ({"dry": {"number": 1.51}}, f'pnpm changed "number" of {file}'),
            ({"dry": {"scripts": {}}}, f'pnpm changed "scripts" of {file}'),
            ({"dry": {"repository": {"type": "git", "url": "git+https://github.com/me/other.git"}}}, f'pnpm changed "repository" of {file}'),
            ({"dry": {"dependencies": {"@me/near": "0.4.2", "far": "^3.0.0", "older": "^1.0.0", "plain": "^2.0.1"}}}, f'pnpm changed the dependency on plain in {file} from "^2.0.0" to "^2.0.1"'),
            ({"dry": {"dependencies": {"@me/near": "0.4.2"}}}, f'pnpm changed which packages "dependencies" in {file} names.'),
            ({"pack": {"hooked": True}}, "pnpm changed package.json in the tarball of @me/library."),
            ({"pack": {"dependencies": {"@me/near": "0.4.2"}}}, "pnpm changed package.json in the tarball of @me/library."),
            ({"add": "more.js"}, "pnpm added more.js to the tarball of @me/library."),
        ):
            with self.subTest(message):
                self.workspace(exports={"node": "./dist/cli.js", "default": "./dist/index.js"})
                (self.bin / "break").write_text(json.dumps(broken))
                self.refuses(message)
                self.assertFalse(self.tarballs.exists())
        self.declare('name = "plain"\nfiles = ["docs"]\n')
        (self.bin / "break").write_text(json.dumps({"drop": "docs/index.md"}))
        self.refuses("docs/index.md is missing from the tarball of plain, because pnpm does not pack it.")

    # @mara verifies REQ-NPM-CLIENT
    def test_older_pnpm_is_refused(self):
        self.declare('name = "plain"\n')
        for version in ("12.1.0", "12.22.0"):
            self.environment["PNPM"] = version
            self.refuses(f"pnpm {version} is too old. dev-npm pack needs pnpm 12.23.0 or later")


@unittest.skipUnless(shutil.which("pnpm"), "pnpm is not on the PATH")
class Real(PnpmPack):
    def setUp(self):
        super().setUp()
        self.use("real")

    # @mara verifies REQ-NPM-PACK-PNPM
    def test_real_pnpm_packs_platforms(self):
        self.check_platforms()

    # @mara verifies REQ-NPM-PACK-PNPM
    def test_real_pnpm_resolves_a_workspace(self):
        self.check_workspace()

    # @mara verifies REQ-NPM-PACK-PNPM
    def test_real_pnpm_refuses_the_same(self):
        self.check_refusals()

    # @mara verifies REQ-NPM-PACK-PNPM
    @unittest.skipUnless(shutil.which("npm"), "npm is not on the PATH")
    def test_real_pnpm_chooses_the_files_of_npm(self):
        self.workspace(dependencies=None, peerDependencies=None, devDependencies=None, main=None, publishConfig=None, bin=None)
        # npm knows a workspace only from this field.
        self.write("package.json", {"name": "root", "private": True, "workspaces": ["packages/*"]})
        self.write(".npmignore", "private.txt\n")
        for file in ("private.txt", "src/a.test.js", "dist/a.js.map", "dist/x.orig", ".env", ".npmrc", "Readme.md", "CHANGELOG.md", "package-lock.json", "node_modules/x/index.js", "dist/deep/b.js"):
            self.write(f"packages/library/{file}", "")
        manifest = json.loads((self.repository / "packages/library/package.json").read_text())
        # pnpm ignores the rules of the repository if the package has a file with its own, so those repeat them.
        for files, ignored in ((["dist"], {}), (["dist/**/*.js", "!dist/deep"], {}), (None, {}), (None, {".npmignore": "src\n*.map\nprivate.txt\n"}), (None, {".gitignore": "dist\nprivate.txt\n"}), (["dist"], {"dist/.npmignore": "*.map\n"})):
            with self.subTest(files=files, ignored=ignored):
                self.write("packages/library/package.json", {**manifest, "files": files} if files else {key: value for key, value in manifest.items() if key != "files"})
                written = [self.write(f"packages/library/{path}", text) for path, text in ignored.items()]
                chosen = []
                for client in ("npm", "pnpm"):
                    self.declare('name = "@me/library"\nfrom = "packages/library"\n', top=f'client = "{client}"\n')
                    self.packed(env={**self.environment, "PATH": os.environ["PATH"]})
                    packed, listed = self.read("@me/library")
                    self.assertEqual("packageManager" in packed, client == "npm", "another client packed")
                    chosen.append(set(listed))
                self.assertEqual(*chosen)
                for file in written:
                    file.unlink()
