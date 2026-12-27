"""A registry of npm on this machine, for tests that let the real npm or pnpm install or publish something."""
import base64
import hashlib
import http.server
import io
import json
import tarfile
import threading
import urllib.parse


class Registry:
    """Holds packages. `hidden` says for each of the next questions whether a package `NAME@VERSION` stays unknown.

    It is also the token service of a workflow. `exchanged` names the packages for which a client got a login with it.
    """

    def __init__(self):
        self.manifests, self.tarballs, self.hidden, self.asked, self.logins, self.exchanged = {}, {}, {}, [], [], []
        self.broken = False
        registry = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                registry.answer(self)

            def do_POST(self):
                registry.exchange(self)

            def do_PUT(self):
                registry.publish(self)

            def log_message(self, *_):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}/"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def put(self, name, version, files=None, inside=None, hidden=(), **fields):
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
        self.hidden[f"{name}@{version}"] = list(hidden)

    def workflow(self):
        """The variables that a job of GitHub with the permission `id-token: write` has."""
        return {"GITHUB_ACTIONS": "true", "ACTIONS_ID_TOKEN_REQUEST_URL": f"{self.url}token?version=1", "ACTIONS_ID_TOKEN_REQUEST_TOKEN": "secret"}

    def exchange(self, request):
        request.rfile.read(int(request.headers.get("Content-Length") or 0))
        self.exchanged.append(urllib.parse.unquote(request.path).split("/package/")[1])
        return self.send(request, 201, b'{"token": "exchanged"}')

    def publish(self, request):
        """Takes a package, but only with the login that `exchange` gave."""
        content = json.loads(request.rfile.read(int(request.headers["Content-Length"])))
        if request.headers.get("Authorization") != "Bearer exchanged":
            return self.send(request, 401, b"{}")
        [(version, manifest)] = content["versions"].items()
        self.manifests.setdefault(content["name"], {})[version] = manifest
        self.hidden[f"{content['name']}@{version}"] = []
        return self.send(request, 201, b"{}")

    def answer(self, request):
        path = urllib.parse.unquote(request.path).lstrip("/")
        if path.startswith("token?"):
            # A token with an empty content. Only its form counts here.
            return self.send(request, 200, b'{"value": "e30.e30.e30"}')
        self.asked.append(path)
        if request.headers.get("Authorization"):
            self.logins.append(path)
        if self.broken:
            return self.send(request, 403, b"{}")
        if path in self.tarballs:
            return self.send(request, 200, self.tarballs[path])
        if path.startswith("-/package/") and path.endswith("/dist-tags"):
            versions = self.manifests.get(path.removeprefix("-/package/").removesuffix("/dist-tags"))
            return self.send(request, 200, json.dumps({"latest": list(versions)[-1]}).encode()) if versions else self.send(request, 404, b"{}")
        versions = {}
        for version, manifest in self.manifests.get(path, {}).items():
            hidden = self.hidden[f"{path}@{version}"]
            if not (hidden and hidden.pop(0)):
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
