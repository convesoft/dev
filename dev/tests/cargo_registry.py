"""A small local HTTP stand-in for the crates.io sparse index and API, used by Cargo extension tests."""
import http.server
import json
import threading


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
    """Serves Cargo sparse index entries on 127.0.0.1 with programmable failures and request logging."""

    def __init__(self):
        self.crates = {}          # sparse_path -> list of {"name", "vers", "yanked"}
        self.fail_queue = {}      # sparse_path -> list of (status, body) returned in order
        self.raw_override = {}    # sparse_path -> (status, body_bytes)
        self.requests = []        # list of (method, path, headers_dict)
        registry = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                registry.handle_get(self)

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

    def queue_failure(self, name, status, body=b"error"):
        path = sparse_path(name)
        self.fail_queue.setdefault(path, []).append((status, body))

    def set_raw(self, name, status, body):
        self.raw_override[sparse_path(name)] = (status, body)

    def handle_get(self, request):
        path = request.path.lstrip("/")
        self.requests.append(("GET", path, dict(request.headers.items())))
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

    def send(self, request, status, body):
        request.send_response(status)
        request.send_header("Content-Type", "text/plain; charset=utf-8")
        request.send_header("Content-Length", str(len(body)))
        request.end_headers()
        request.wfile.write(body)
