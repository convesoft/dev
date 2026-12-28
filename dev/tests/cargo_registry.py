"""A small local HTTP stand-in for the crates.io sparse index and Trusted Publishing API."""
import http.server
import json
import threading
import urllib.parse


def sparse_path(name):
    lower = name.lower()
    if len(lower) == 1:
        return f"1/{lower}"
    if len(lower) == 2:
        return f"2/{lower}"
    if len(lower) == 3:
        return f"3/{lower[0]}/{lower}"
    return f"{lower[:2]}/{lower[2:4]}/{lower}"


class CargoRegistry:
    """Serves Cargo sparse index entries and crates.io Trusted Publishing API on 127.0.0.1."""

    def __init__(self):
        self.crates = {}          # sparse_path -> list of {"name", "vers", "yanked"}
        self.crate_names = set()  # set of existing crate names (for API lookup)
        self.fail_queue = {}      # path -> list of (status, body) returned in order
        self.raw_override = {}    # path -> (status, body_bytes)
        self.requests = []        # list of (method, path, headers_dict)
        self.trusted = {}         # crate_name -> list of github_config dicts
        self.valid_tokens = set() # tokens accepted by Trusted Publishing API
        self.forbidden_tokens = set()  # tokens that get 403 (missing trusted-publishing scope)
        self.next_id = 1
        registry = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                registry.handle_get(self)

            def do_POST(self):
                registry.handle_post(self)

            def log_message(self, *_):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}/"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def add_version(self, name, version, yanked=False):
        path = sparse_path(name)
        self.crates.setdefault(path, []).append({"name": name, "vers": version, "yanked": yanked})
        self.crate_names.add(name)

    def add_trusted(self, crate_name, owner, repo, workflow, environment=None):
        cfg = {
            "id": self.next_id,
            "crate": crate_name,
            "repository_owner": owner,
            "repository_owner_id": 100,
            "repository_name": repo,
            "workflow_filename": workflow,
            "environment": environment,
            "created_at": "2026-12-27T00:00:00Z",
        }
        self.next_id += 1
        self.trusted.setdefault(crate_name, []).append(cfg)
        return cfg

    def queue_failure(self, name, status, body=b"error"):
        path = sparse_path(name)
        self.fail_queue.setdefault(path, []).append((status, body))

    def set_raw(self, name, status, body):
        self.raw_override[sparse_path(name)] = (status, body)

    def _check_auth(self, request):
        auth = request.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            auth = auth[7:]
        if auth in self.forbidden_tokens:
            return 403, {"errors": [{"detail": "token lacks trusted-publishing scope"}]}
        if auth not in self.valid_tokens:
            return 401, {"errors": [{"detail": "must be logged in to perform that action"}]}
        return 200, None

    def handle_get(self, request):
        parsed = urllib.parse.urlsplit(request.path)
        path = parsed.path.lstrip("/")
        self.requests.append(("GET", request.path.lstrip("/"), dict(request.headers.items())))

        if path == "api/v1/trusted_publishing/github_configs":
            status, err = self._check_auth(request)
            if err:
                return self.send_json(request, status, err)
            if path in self.fail_queue and self.fail_queue[path]:
                st, body = self.fail_queue[path].pop(0)
                return self.send(request, st, body)
            params = urllib.parse.parse_qs(parsed.query)
            crate_name = (params.get("crate") or [""])[0]
            if crate_name not in self.crate_names:
                return self.send_json(request, 404, {"errors": [{"detail": f"crate `{crate_name}` does not exist"}]})
            configs = self.trusted.get(crate_name, [])
            return self.send_json(request, 200, {"github_configs": configs, "meta": {"total": len(configs), "next_page": None}})

        if path in self.fail_queue and self.fail_queue[path]:
            status, body = self.fail_queue[path].pop(0)
            return self.send(request, status, body)
        if path in self.raw_override:
            status, body = self.raw_override[path]
            return self.send(request, status, body)
        entries = self.crates.get(path)
        if not entries:
            return self.send(request, 404, b"Not Found")
        lines = "\n".join(json.dumps(e) for e in entries) + "\n"
        return self.send(request, 200, lines.encode("utf-8"))

    def handle_post(self, request):
        parsed = urllib.parse.urlsplit(request.path)
        path = parsed.path.lstrip("/")
        length = int(request.headers.get("Content-Length") or 0)
        raw_body = request.rfile.read(length)
        self.requests.append(("POST", path, dict(request.headers.items())))

        if path == "api/v1/trusted_publishing/github_configs":
            status, err = self._check_auth(request)
            if err:
                return self.send_json(request, status, err)
            if path in self.fail_queue and self.fail_queue[path]:
                st, body = self.fail_queue[path].pop(0)
                return self.send(request, st, body)
            payload = json.loads(raw_body.decode("utf-8"))
            gc = payload["github_config"]
            crate_name = gc["crate"]
            if crate_name not in self.crate_names:
                return self.send_json(request, 404, {"errors": [{"detail": f"crate `{crate_name}` does not exist"}]})
            cfg = self.add_trusted(crate_name, gc["repository_owner"], gc["repository_name"], gc["workflow_filename"], gc.get("environment"))
            return self.send_json(request, 200, {"github_config": cfg})

        return self.send(request, 404, b"Not Found")

    def send_json(self, request, status, obj):
        body = json.dumps(obj).encode("utf-8")
        request.send_response(status)
        request.send_header("Content-Type", "application/json")
        request.send_header("Content-Length", str(len(body)))
        request.end_headers()
        request.wfile.write(body)

    def send(self, request, status, body):
        request.send_response(status)
        request.send_header("Content-Type", "text/plain; charset=utf-8")
        request.send_header("Content-Length", str(len(body)))
        request.end_headers()
        request.wfile.write(body)
