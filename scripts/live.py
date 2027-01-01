"""Run separately where loopback TCP is allowed."""

from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from threading import Thread

from backend.app.preview import SURFACES, Preview

with ThreadingHTTPServer(("127.0.0.1", 0), Preview) as server:
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        for route in (*SURFACES, "api/v1/health", "tokens.css"):
            connection = HTTPConnection("127.0.0.1", server.server_port, timeout=3)
            connection.request("GET", "/" + route)
            response = connection.getresponse()
            if response.status != 200 or not response.read():
                raise RuntimeError(route)
            connection.close()
            print("OK", route)
    finally:
        server.shutdown()
        thread.join()
