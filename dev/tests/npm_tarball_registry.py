"""A registry for npm and pnpm on this machine. It serves the tarballs of one folder and takes none.

Usage: python3 dev/tests/npm_tarball_registry.py FOLDER COMMAND...
Runs COMMAND, in which npm and pnpm take every package from FOLDER, and ends with its status.
"""
import base64
import hashlib
import http.server
import json
import os
import pathlib
import subprocess
import sys
import tarfile
import threading
import urllib.parse


class Registry(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, folder):
        super().__init__(("127.0.0.1", 0), Answer)
        self.folder = pathlib.Path(folder)
        self.address = f"http://127.0.0.1:{self.server_port}/"
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def versions(self, name):
        found = {}
        for file in sorted(self.folder.glob("*.tgz")):
            with tarfile.open(file) as tar:
                manifest = json.load(tar.extractfile("package/package.json"))
            if manifest["name"] != name:
                continue
            content = base64.b64encode(hashlib.sha512(file.read_bytes()).digest()).decode()
            # npm looks for this before it runs an install script.
            script = {"hasInstallScript": True} if "postinstall" in manifest.get("scripts", {}) else {}
            found[manifest["version"]] = {**manifest, **script, "dist": {"tarball": f"{self.address}-/{file.name}", "integrity": f"sha512-{content}"}}
        return found


class Answer(http.server.BaseHTTPRequestHandler):
    def log_message(self, *words):
        pass

    def do_GET(self):
        path = urllib.parse.unquote(self.path).strip("/")
        if path.startswith("-/"):
            return self.send(200, (self.server.folder / pathlib.Path(path).name).read_bytes())
        versions = self.server.versions(path)
        if not versions:
            return self.send(404, b'{"error": "Not found"}')
        times = {version: "2020-01-01T00:00:00.000Z" for version in versions}
        return self.send(200, json.dumps({"name": path, "dist-tags": {"latest": list(versions)[-1]}, "versions": versions, "time": times}).encode())

    def send(self, status, content):
        self.send_response(status)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)


if __name__ == "__main__":
    registry = Registry(sys.argv[1])
    settings = {"npm_config_registry": registry.address, "pnpm_config_registry": registry.address}
    sys.exit(subprocess.run(sys.argv[2:], env={**os.environ, **settings}).returncode)
