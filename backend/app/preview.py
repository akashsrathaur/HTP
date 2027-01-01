"""Loopback-only design preview. Never serves files by request path."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SURFACES = ("web", "mobile", "verifier", "admin")
ROUTES = {f"/{name}": (f"apps/{name}/index.html", "text/html") for name in SURFACES}
ROUTES["/"] = ROUTES["/web"]
ROUTES["/tokens.css"] = ("packages/design-tokens/tokens.css", "text/css")


class Preview(BaseHTTPRequestHandler):
    server: ThreadingHTTPServer

    def log_message(self, format: str, *args: object) -> None:
        # Do not persist request targets or headers.
        pass

    def do_GET(self) -> None:
        if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
            self.reply(403, "text/plain", b"Invalid host")
        elif self.path == "/api/v1/health":
            self.reply(200, "application/json", b'{"status":"ok","mode":"preview"}')
        elif self.path in ROUTES:
            filename, mime = ROUTES[self.path]
            self.reply(200, mime, (ROOT / filename).read_bytes())
        else:
            self.reply(404, "text/plain", b"Not found")

    def reply(self, status: int, mime: str, data: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; style-src 'self'; frame-ancestors 'none'; "
            "base-uri 'none'; form-action 'none'",
        )
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 8070), Preview) as server:
        print("HTP local preview at http://127.0.0.1:8070", flush=True)
        server.serve_forever()
