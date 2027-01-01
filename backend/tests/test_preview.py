import io
import json
import unittest
from http.client import HTTPResponse
from unittest.mock import Mock

from backend.app.preview import SURFACES, Preview


def request(path, host="127.0.0.1:8070", method="GET"):
    wire = f"{method} {path} HTTP/1.0\r\nHost: {host}\r\n\r\n".encode()
    connection = Mock()
    connection.makefile.return_value = io.BytesIO(wire)
    output = io.BytesIO()
    connection.sendall.side_effect = output.write
    Preview(connection, ("127.0.0.1", 1234), Mock(server_port=8070))
    connection.makefile.return_value = io.BytesIO(output.getvalue())
    response = HTTPResponse(connection)
    response.begin()
    return response


class PreviewTests(unittest.TestCase):
    def test_health(self):
        response = request("/api/v1/health")
        self.assertEqual(response.status, 200)
        self.assertEqual(json.load(response), {"status": "ok", "mode": "preview"})

    def test_pages(self):
        for name in SURFACES:
            with self.subTest(name=name):
                page = request("/" + name)
                self.assertEqual(page.status, 200)
                self.assertIn(f"HTP {name} preview", page.read().decode())
        self.assertEqual(request("/").read(), request("/web").read())
        self.assertIn("text/css", request("/tokens.css").getheader("Content-Type"))

    def test_denied_paths(self):
        for path in ["/.env", "/.git/config", "/../.env", "/web?secret=x", "/api/v1/users"]:
            self.assertEqual(request(path).status, 404)

    def test_origin(self):
        self.assertEqual(request("/", host="other.test").status, 403)

    def test_read_only(self):
        self.assertEqual(request("/", method="POST").status, 501)

    def test_headers(self):
        for path in ["/", "/api/v1/health", "/missing"]:
            response = request(path)
            self.assertEqual(response.getheader("Cache-Control"), "no-store")
            self.assertIn("frame-ancestors 'none'", response.getheader("Content-Security-Policy"))
            self.assertIsNone(response.getheader("Access-Control-Allow-Origin"))
