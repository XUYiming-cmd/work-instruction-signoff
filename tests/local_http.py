"""Exercise the production HTTP handler and SQLite DB without opening a TCP port."""
import io
import json
import tempfile
import unittest
from http.client import HTTPResponse
from pathlib import Path
from types import SimpleNamespace
import server

class Wire:
    def __init__(self, data):
        self.input = io.BytesIO(data)
        self.output = io.BytesIO()

    def makefile(self, mode, *args):
        return self.input

    def sendall(self, data):
        self.output.write(data)

class QuietHandler(server.Handler):
    def log_message(self, *args):
        pass

class Client:
    def __init__(self):
        self.cookie = ""

    def send(self, route, body=None, *, origin=None):
        method = "GET" if body is None else "POST"
        payload = b"" if body is None else json.dumps(body).encode()
        headers = [f"{method} {route} HTTP/1.0", "Host: 127.0.0.1:8760",
                   f"Cookie: {self.cookie}", "Content-Type: application/json",
                   f"Content-Length: {len(payload)}"]
        if origin is not None:
            headers.append("Origin: "+origin)
        wire = Wire(("\r\n".join(headers)+"\r\n\r\n").encode()+payload)
        QuietHandler(wire, ("127.0.0.1", 12345), SimpleNamespace(server_port=8760))
        response = HTTPResponse(Wire(wire.output.getvalue()))
        response.begin()
        cookie = response.getheader("Set-Cookie")
        if cookie:
            self.cookie = cookie.split(";")[0]
        data = response.read()
        if "application/json" in response.getheader("Content-Type", ""):
            data = json.loads(data)
        return response.status, data

class LocalCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        original = server.DATA
        server.DATA = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(setattr, server, "DATA", original)
        server.setup()

    def login(self, uid):
        c = Client()
        status, data = c.send("/api/login", {"id":uid, "password":"LineDemo26!"})
        self.assertEqual(status, 200, data)
        self.assertEqual(data["id"], uid)
        return c

    def assert_call(self, client, path, body=None, status=200):
        actual, result = client.send("/api/"+path,body)
        self.assertEqual(actual,status,result if isinstance(result,dict) else actual)
        return result
