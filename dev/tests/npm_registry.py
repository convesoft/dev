"""A registry of npm on this machine, for tests that let the real npm or pnpm install something."""
import base64
import hashlib
import http.server
import io
import json
import tarfile
import threading
import urllib.parse


class Registry:
    """Holds packages. `hidden` says for how many more questions a package `NAME@VERSION` stays unknown."""

    def __init__(self):
        self.manifests, self.tarballs, self.hidden, self.asked, self.logins = {}, {}, {}, [], []
        self.broken = False
        registry = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                registry.answer(self)

            def log_message(self, *_):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}/"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def put(self, name, version, files=None, inside=None, hidden=0, **fields):
        """Publishes a package with `files`, all executable. `inside` replaces fields of the package.json in the tarball."""
        manifest = {"name": name, "version": version, **fields}
        contents = {"package.json": json.dumps({**manifest, **(inside or {})}), **(files or {})}
        packed = io.BytesIO()
        with tarfile.open(fileobj=packed, mode="w:gz") as tar:
            for path, text in contents.items():
                entry = tarfile.TarInfo(f"package/{path}")
                entry.size, entry.mode = len(text.encode()), 0o755
                tar.addfile(entry, io.BytesIO(text.encode()))
        content = packed.getvalue()
        path = f"{name}/-/{name.split('/')[-1]}-{version}.tgz"
        self.tarballs[path] = content
        dist = {"tarball": self.url + path, "integrity": "sha512-" + base64.b64encode(hashlib.sha512(content).digest()).decode(), "shasum": hashlib.sha1(content).hexdigest()}
        scripts = {"hasInstallScript": True} if "scripts" in fields else {}
        self.manifests.setdefault(name, {})[version] = {**manifest, **scripts, "dist": dist}
        self.hidden[f"{name}@{version}"] = hidden

    def answer(self, request):
        path = urllib.parse.unquote(request.path).lstrip("/")
        self.asked.append(path)
        if request.headers.get("Authorization"):
            self.logins.append(path)
        if self.broken:
            return self.send(request, 403, b"{}")
        if path in self.tarballs:
            return self.send(request, 200, self.tarballs[path])
        versions = {}
        for version, manifest in self.manifests.get(path, {}).items():
            if self.hidden[f"{path}@{version}"]:
                self.hidden[f"{path}@{version}"] -= 1
            else:
                versions[version] = manifest
        if not versions:
            return self.send(request, 404, b'{"error": "Not found"}')
        time = {version: "2020-01-01T00:00:00.000Z" for version in versions}
        content = {"name": path, "dist-tags": {"latest": list(versions)[-1]}, "versions": versions, "time": time}
        return self.send(request, 200, json.dumps(content).encode())

    def send(self, request, status, content):
        request.send_response(status)
        request.send_header("Content-Type", "application/json")
        request.send_header("Content-Length", str(len(content)))
        request.end_headers()
        request.wfile.write(content)
