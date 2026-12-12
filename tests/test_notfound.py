"""Unknown and encoded paths answer the site's 404 page, and every redirect stays a path on the same host.

Against the real Handler on an in-process server bound to a free port; nothing reaches the network.
Run:  .venv/bin/python -I -m unittest discover -s tests -t . -p test_notfound.py
"""
import http.client
import socket
import sys
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))
import server  # noqa: E402

RUN_APP = "radar-dengue-enjtgltnma-rj.a.run.app"   # the service's own address, which no Location may name


def _no_network(*a, **kw):
    raise AssertionError("a test tried to reach the network")


class NotFoundAndRedirects(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._patches = [mock.patch.object(urllib.request, "urlopen", _no_network),
                        mock.patch.object(server, "log", lambda msg: None)]
        for p in cls._patches:
            p.start()
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.page = (ROOT / "site" / "404.html").read_bytes()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        for p in reversed(cls._patches):
            p.stop()

    def request(self, path, method="GET"):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request(method, path, headers={"Host": RUN_APP})
            r = c.getresponse()
            return r.status, r.getheader("Location"), r.read()
        finally:
            c.close()

    def raw(self, request_line):
        """The status line and Location of a request sent as written (http.client would rewrite the target)."""
        with socket.create_connection(("127.0.0.1", self.port), timeout=10) as s:
            s.sendall(f"{request_line}\r\nHost: {RUN_APP}\r\nConnection: close\r\n\r\n".encode())
            data = b""
            while chunk := s.recv(65536):
                data += chunk
        head = data.split(b"\r\n\r\n", 1)[0].decode("latin-1").splitlines()
        loc = [h.split(":", 1)[1].strip() for h in head[1:] if h.lower().startswith("location:")]
        return int(head[0].split()[1]), (loc or [None])[0]

    def test_encoded_traversal_is_the_404_page(self):
        for path in ("/demo/..%2f..%2fapi/server.py", "/demo/..%2F..%2Fapi/server.py", "/demo/%2e%2e/%2e%2e/api/server.py",
                     "/demo/..%5c..%5capi/server.py", "/landing/..%2fapi/server.py", "/..%2fapi/server.py",
                     "/demo/..%2f..%2fapi", "/demo/..%2f..%2fdemo", "//evil.example/%2e%2e", "/demo/../../api/server.py"):
            for method in ("GET", "HEAD"):
                with self.subTest(path=path, method=method):
                    status, loc, body = self.request(path, method)
                    self.assertEqual(status, 404)
                    self.assertIsNone(loc)
                    if method == "GET":
                        self.assertEqual(body, self.page)

    def test_unknown_paths_are_the_404_page(self):
        for path in ("/nope", "/api/server.py", "/demo/nope.html", "/landing/prep.py"):
            with self.subTest(path=path):
                status, loc, body = self.request(path)
                self.assertEqual((status, loc, body), (404, None, self.page))

    def test_redirects_are_paths_on_this_host(self):
        for path, want in (("/demo", "/demo/"), ("/landing", "/landing/"), ("/demo?x=1", "/demo/?x=1"),
                           ("/demo/shared", "/demo/shared/"), ("/prototypes/7-tampa", "/landing/"),
                           ("/prototypes/7-tampa//evil.example", "/landing/evil.example")):
            with self.subTest(path=path):
                status, loc, _ = self.request(path)
                self.assertIn(status, (301, 302))
                self.assertEqual(loc, want)
        for line in ("GET http://" + RUN_APP + "/demo HTTP/1.1", "GET https://evil.example/landing HTTP/1.1",
                     "GET http://" + RUN_APP + "/demo/shared HTTP/1.1"):
            with self.subTest(line=line):
                status, loc = self.raw(line)
                if loc is not None:
                    self.assertTrue(loc.startswith("/") and not loc.startswith("//"), loc)
                    self.assertNotIn("run.app", loc)
                    self.assertNotIn("evil", loc)

    def test_redirect_refuses_anything_but_a_path(self):
        for to in ("//evil.example/", "/\\evil.example", "https://" + RUN_APP + "/"):
            with self.subTest(to=to):
                h = server.Handler.__new__(server.Handler)
                sent = []
                h.send_error = lambda code, *a: sent.append(code)
                h.send_response = lambda code, *a: self.fail("a redirect to " + to)
                server.Handler.redirect(h, 301, to)
                self.assertEqual(sent, [404])


if __name__ == "__main__":
    unittest.main()
