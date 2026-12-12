"""Hardening of api/server.py: the static allow-list, bounded caches, security headers and CSP, 502 for another
service's failure against 500 for a bug, and the commit in /health.

No network, no Google key, no detector weights: outbound requests are patched to fail. Run from the repo root:

    .venv/bin/python -I -m unittest discover -s tests -t .
"""
import base64
import hashlib
import http.client
import io
import json
import os
import re
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))
import server  # noqa: E402


def _no_network(*a, **kw):
    raise AssertionError("a test tried to reach the network")


def _sha(text):
    return "'sha256-" + base64.b64encode(hashlib.sha256(text.encode()).digest()).decode() + "'"


class ServerCase(unittest.TestCase):
    """The real Handler on an in-process server bound to a free port, with every outbound request failing."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls._patches = [
            mock.patch.object(urllib.request, "urlopen", _no_network),
            mock.patch.object(server, "CACHE", Path(cls._tmp.name)),
            mock.patch.object(server, "_google_key", [""]),
            mock.patch.object(server, "log", lambda msg: None),
        ]
        for p in cls._patches:
            p.start()
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        for p in reversed(cls._patches):
            p.stop()
        cls._tmp.cleanup()

    def setUp(self):
        for spec in server.LIMITS.values():
            for b in spec.values():
                b.reset()

    def request(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request(method, path, body=body, headers=headers or {})
            r = c.getresponse()
            return r.status, r.headers, r.read()
        finally:
            c.close()


class StaticAllowList(ServerCase):
    def test_scripts_in_the_page_folders_are_404(self):
        for path in ("/landing/prep.py", "/landing/build_scene.py", "/landing/build_mosquito.py"):
            with self.subTest(path=path):
                self.assertTrue((ROOT / path.lstrip("/")).is_file(), "the test needs the file on disk")
                status, headers, data = self.request("GET", path)
                self.assertEqual(status, 404)
                self.assertIn("text/html", headers["Content-Type"])   # the site's own 404 page
                self.assertNotIn(b"import ", data)

    def test_pages_assets_and_crawler_files_still_served(self):
        for path, ctype in (("/", "text/html"), ("/landing/", "text/html"), ("/demo/", "text/html"),
                            ("/landing/app.js", "javascript"), ("/landing/style.css", "text/css"),
                            ("/landing/favicon.svg", "image/svg"), ("/landing/tampa.glb", ""),
                            ("/demo/shared/aerial.jpg", "image/jpeg"), ("/robots.txt", "text/plain"),
                            ("/sitemap.xml", "xml"), ("/llms.txt", "text/plain")):
            with self.subTest(path=path):
                status, headers, _ = self.request("GET", path)
                self.assertEqual(status, 200)
                self.assertIn(ctype, headers["Content-Type"])

    def test_only_allowed_extensions_in_a_mount(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("ok.css", "ok.png", "x.py", "x.json", "x.sh", ".env", "x.txt", "x.xml", "x.md", "noext"):
                Path(d, name).write_text("x", encoding="utf-8")
            mounts = (("/demo/", server.DEMO), ("/landing/", Path(d)))
            with mock.patch.object(server.Handler, "MOUNTS", mounts):
                for name, want in (("ok.css", 200), ("ok.png", 200), ("x.py", 404), ("x.json", 404), ("x.sh", 404),
                                   (".env", 404), ("x.txt", 404), ("x.xml", 404), ("x.md", 404), ("noext", 404)):
                    with self.subTest(name=name):
                        self.assertEqual(self.request("GET", "/landing/" + name)[0], want)
                        self.assertEqual(self.request("HEAD", "/landing/" + name)[0], want)

    def test_static_ok(self):
        h = server.Handler.__new__(server.Handler)
        self.assertTrue(h.static_ok(str(ROOT / "landing" / "app.js")))
        self.assertTrue(h.static_ok(str(ROOT / "site" / "robots.txt")))   # by name
        self.assertFalse(h.static_ok(str(ROOT / "landing" / "prep.py")))
        self.assertFalse(h.static_ok(str(ROOT / "requirements.txt")))      # .txt only for the crawler files


class CacheHeaders(ServerCase):
    def test_pages_may_be_served_stale_while_revalidating(self):
        for path in ("/", "/landing/", "/demo/"):
            with self.subTest(path=path):
                cc = self.request("GET", path)[1]["Cache-Control"]
                self.assertIn("public", cc)
                self.assertIn("stale-while-revalidate=86400", cc)

    def test_not_the_demo_code_nor_the_example(self):
        for path in ("/demo/app.js", "/demo/style.css", "/demo/shared/aerial.jpg"):
            with self.subTest(path=path):
                self.assertNotIn("stale-while-revalidate", self.request("GET", path)[1]["Cache-Control"])


class BoundedCaches(unittest.TestCase):
    def test_every_memory_cache_is_bounded(self):
        for name in ("_care_cache", "_place_cache", "_geo_cache", "_sug_cache", "_pick_cache", "_route_cache",
                     "_ctx_cache", "_GZ"):
            with self.subTest(name=name):
                c = getattr(server, name)
                self.assertIsInstance(c, server.LRU)
                self.assertLessEqual(c.size, 4096)

    def test_drops_least_recently_used(self):
        c = server.LRU(3)
        for k in "abc":
            c[k] = k.upper()
        self.assertEqual(c.get("a"), "A")   # "a" is now the most recent
        c["d"] = "D"
        self.assertNotIn("b", c)
        self.assertEqual([k for k in "abcd" if k in c], ["a", "c", "d"])
        self.assertEqual(len(c), 3)
        self.assertIsNone(c.get("b"))
        with self.assertRaises(KeyError):
            c["b"]
        self.assertEqual(c["c"], "C")
        self.assertEqual(c.pop("c"), "C")
        c.clear()
        self.assertEqual(len(c), 0)

    def test_falsy_values_are_kept(self):
        c = server.LRU(2)
        c["empty"] = []
        self.assertEqual(c.get("empty"), [])
        self.assertIs(c.get("missing", server._MISS), server._MISS)

    def test_threads_never_overflow_or_fail(self):
        c, errors = server.LRU(50), []

        def work(t):
            try:
                for i in range(2000):
                    c[(t, i % 120)] = i
                    c.get((t, (i * 7) % 120))
                    len(c)
            except Exception as ex:   # pragma: no cover
                errors.append(ex)
        threads = [threading.Thread(target=work, args=(t,)) for t in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        self.assertEqual(len(c), 50)

    def test_build_example_can_preset_a_place(self):
        # api/build_example.py writes server._place_cache[(LAT, LON)] = PLACE so the bundled example asks no one
        place = dict(name="Venda Nova", city="Belo Horizonte", state="MG", where="br")
        with mock.patch.object(server, "_place_cache", server.LRU(4)), \
                mock.patch.object(urllib.request, "urlopen", _no_network):
            server._place_cache[(-19.8165, -43.9555)] = place
            self.assertIs(server.place_name(-19.8165, -43.9555), place)

    def test_suggestions_are_cached_without_clearing_everything(self):
        calls = []
        with mock.patch.object(server, "_sug_cache", server.LRU(2)), mock.patch.object(server, "_google_key", [""]), \
                mock.patch.object(server, "photon_suggest", lambda q, bias=None: calls.append(q) or [q]):
            for q in ("rua a", "rua b", "rua a", "rua c", "rua a", "rua b"):
                server.suggest(q)
        self.assertEqual(calls, ["rua a", "rua b", "rua c", "rua b"])   # "rua a" stayed: it was used last


class SecurityHeaders(ServerCase):
    WANT = {"X-Content-Type-Options": "nosniff", "Referrer-Policy": "strict-origin-when-cross-origin",
            "X-Frame-Options": "SAMEORIGIN"}

    def check(self, headers, what):
        for k, v in self.WANT.items():
            self.assertEqual(headers.get(k), v, f"{k} on {what}")
        self.assertTrue(headers.get("Content-Security-Policy"), f"CSP on {what}")

    def test_on_pages_files_json_errors_and_redirects(self):
        for method, path, code in (("GET", "/", 200), ("GET", "/demo/", 200), ("GET", "/landing/app.js", 200),
                                   ("GET", "/robots.txt", 200), ("GET", "/health", 200), ("GET", "/nope", 404),
                                   ("GET", "/landing/prep.py", 404), ("GET", "/scan?lat=x", 400),
                                   ("GET", "/scans/../x", 404), ("GET", "/prototypes/7-tampa/", 302),
                                   ("OPTIONS", "/scan", 204), ("POST", "/nope", 404), ("HEAD", "/demo/", 200),
                                   ("PUT", "/demo/", 501)):
            with self.subTest(method=method, path=path):
                status, headers, _ = self.request(method, path)
                self.assertEqual(status, code)
                self.check(headers, path)

    def test_on_a_202_and_a_304(self):
        with mock.patch.object(server, "where_refused", lambda lat, lon: None), \
                mock.patch.object(server.Job, "run", lambda job: None):
            status, headers, _ = self.request("GET", "/scan?lat=-19.900&lon=-43.900&radius=580")
        with server.JOBS_LOCK:
            server.JOBS.pop(server.scan_key(-19.9, -43.9, 580), None)
        self.assertEqual(status, 202)
        self.check(headers, "202")
        _, h, _ = self.request("GET", "/landing/style.css")
        status, headers, _ = self.request("GET", "/landing/style.css", headers={"If-Modified-Since": h["Last-Modified"]})
        self.assertEqual(status, 304)
        self.check(headers, "304")

    def test_policy(self):
        csp = dict(d.strip().split(" ", 1) for d in server.csp_header().split(";"))
        script = csp["script-src"].split()
        self.assertNotIn("'unsafe-inline'", script)
        self.assertNotIn("'unsafe-eval'", script)
        self.assertIn("'wasm-unsafe-eval'", script)        # the Draco decoder compiles WebAssembly
        self.assertIn(server.THREE_CDN, script)
        self.assertNotIn("https://cdn.jsdelivr.net", script)   # pinned to three.js, not all of jsDelivr
        self.assertEqual(csp["object-src"], "'none'")
        self.assertEqual(csp["frame-ancestors"], "'self'")
        self.assertEqual(csp["base-uri"], "'self'")
        for host in ("https://server.arcgisonline.com", "https://tile.openstreetmap.org"):
            self.assertIn(host, csp["img-src"])
        self.assertIn("https://fonts.gstatic.com", csp["font-src"])
        self.assertIn("https://fonts.googleapis.com", csp["style-src"])
        self.assertIn("blob:", csp["worker-src"])

    def test_landing_inline_scripts_are_hashed(self):
        text = (ROOT / "landing" / "index.html").read_text(encoding="utf-8")
        csp = server.csp_header()
        bodies = re.findall(r"<script(?: type=\"importmap\")?>(.*?)</script>", text, re.S)
        self.assertGreaterEqual(len(bodies), 3)   # the import map and the classic inline scripts
        for body in bodies:
            self.assertIn(_sha(body), csp)
        ld = re.search(r'<script type="application/ld\+json">(.*?)</script>', text, re.S).group(1)
        self.assertNotIn(_sha(ld), csp)   # data, never run: no hash needed
        handler = re.search(r'onerror="([^"]*)"', text).group(1)
        self.assertIn("'unsafe-hashes' ", csp)
        self.assertIn(_sha(handler), csp)

    def test_inline_hashes(self):
        page = ('<script>a()</script><script type="module">b()</script><script type="importmap">{}</script>'
                '<script type="application/ld+json">{"x": 1}</script><script src="x.js">ignored()</script>'
                '<script src="y.js" onerror="f(&quot;z&quot;)"></script><button onclick=\'g()\'>x</button>')
        with tempfile.TemporaryDirectory() as d:
            p = Path(d, "p.html")
            p.write_text(page, encoding="utf-8")
            scripts, handlers = server.inline_hashes(p)
        self.assertEqual(scripts, {_sha("a()"), _sha("b()"), _sha("{}")})
        self.assertEqual(handlers, {_sha('f("z")'), _sha("g()")})

    def test_report_only_switch(self):
        with mock.patch.dict(os.environ, {"RADAR_CSP_REPORT_ONLY": "1"}):
            names = [k for k, _ in server.security_headers()]
        self.assertIn("Content-Security-Policy-Report-Only", names)
        self.assertNotIn("Content-Security-Policy", names)


class UpstreamErrors(ServerCase):
    def json(self, method, path, body=None):
        status, headers, data = self.request(method, path, body, {"Content-Type": "application/json"})
        self.assertIn("application/json", headers["Content-Type"])
        return status, json.loads(data)

    def test_service_down_is_502_in_portuguese(self):
        def refuse(*a, **kw):
            raise urllib.error.URLError("refused")
        with mock.patch.object(urllib.request, "urlopen", refuse), mock.patch.object(server, "_geo_cache", server.LRU(4)), \
                mock.patch.object(server, "NOMI_T", server.Throttle(0)):
            status, d = self.json("GET", "/geocode?q=rua%20teste")
        self.assertEqual(status, 502)
        self.assertEqual(d, dict(status="error", message=server.MAPS_DOWN_MSG))

    def test_each_kind_of_upstream_failure_is_502(self):
        for ex in (server.UpstreamError("x"), urllib.error.URLError("x"), TimeoutError(), ConnectionResetError(),
                   http.client.RemoteDisconnected("x")):
            def boom(*a, **kw):
                raise ex
            with self.subTest(ex=type(ex).__name__), mock.patch.object(server, "geocode", boom):
                self.assertEqual(self.json("GET", "/geocode?q=rua%20teste")[0], 502)

    def test_a_bug_is_500(self):
        for ex in (KeyError("k"), TypeError("t"), ZeroDivisionError(), AttributeError("a")):
            def boom(*a, **kw):
                raise ex
            with self.subTest(ex=type(ex).__name__), mock.patch.object(server, "geocode", boom):
                status, d = self.json("GET", "/geocode?q=rua%20teste")
                self.assertEqual(status, 500)
                self.assertEqual(d["status"], "error")

    def test_bad_parameters_stay_400(self):
        for path in ("/scan?lat=x&lon=1", "/scan?lat=-19.8", "/place?lat=-19.8", "/suggest?q=abc&lat=x&lon=-43",
                     "/geocode?q=" + "a" * 201):
            with self.subTest(path=path):
                self.assertEqual(self.json("GET", path)[0], 400)

    def test_route(self):
        body = json.dumps({"start": [-19.8, -43.9], "stops": [[-19.81, -43.91]]}).encode()
        for ex, want in ((server.UpstreamError("osrm: NoRoute"), 502), (urllib.error.URLError("x"), 502),
                         (IndexError(0), 500)):
            def boom(*a, **kw):
                raise ex
            with self.subTest(ex=type(ex).__name__), mock.patch.object(server, "route_cached", boom):
                status, d = self.json("POST", "/route", body)
                self.assertEqual(status, want)
                self.assertTrue(d["message"])

    def test_map_tile_failure_is_502(self):
        def boom(kind):
            raise server.UpstreamError("map session failed: URLError")
        with mock.patch.object(server, "_google_key", ["k"]), mock.patch.object(server, "gmap_session", boom):
            status, d = self.json("GET", "/gmap/roadmap/15/12000/18000")
        self.assertEqual(status, 502)
        self.assertEqual(d["message"], server.MAPS_DOWN_MSG)

    def test_http_json_wraps_a_page_that_is_not_json(self):
        class Page(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False
        with mock.patch.object(urllib.request, "urlopen", lambda req, timeout=0: Page(b"<html>busy</html>")):
            with self.assertRaises(server.UpstreamError) as cm:
                server.http_json("https://nominatim.example/search?q=secret", server.Throttle(0))
        self.assertNotIn("secret", str(cm.exception))   # the query never reaches a log

    def test_google_pick_without_a_location_is_upstream(self):
        with mock.patch.object(server, "google_places", lambda *a, **kw: {}), \
                mock.patch.object(server, "_pick_cache", server.LRU(4)):
            with self.assertRaises(server.UpstreamError):
                server.google_pick("ChIJabcdefghij")

    def test_overpass_and_osrm_failures_are_upstream(self):
        self.assertTrue(issubclass(server.UpstreamError, RuntimeError))   # older callers catch RuntimeError
        with mock.patch.object(server, "http_json", lambda *a, **kw: {"code": "NoRoute"}):
            with self.assertRaises(server.UpstreamError):
                server.street_route([-19.8, -43.9], [[-19.81, -43.91]] * 101)   # over the trip limit: /route path


class Commit(ServerCase):
    def setUp(self):
        super().setUp()
        p = mock.patch.object(server, "_commit", [])
        p.start()
        self.addCleanup(p.stop)

    def test_from_the_image(self):
        with mock.patch.dict(os.environ, {"RADAR_COMMIT": "7521d95-dirty"}):
            self.assertEqual(server.commit(), "7521d95-dirty")

    def test_from_git(self):
        def run(cmd, **kw):
            out = "abc1234\n" if "rev-parse" in cmd else " M api/server.py\n"
            return mock.Mock(returncode=0, stdout=out)
        with mock.patch.dict(os.environ, {"RADAR_COMMIT": ""}), mock.patch.object(server.subprocess, "run", run):
            self.assertEqual(server.commit(), "abc1234-dirty")

    def test_clean_checkout(self):
        def run(cmd, **kw):
            return mock.Mock(returncode=0, stdout="abc1234\n" if "rev-parse" in cmd else "")
        with mock.patch.dict(os.environ, {"RADAR_COMMIT": "unknown"}), mock.patch.object(server.subprocess, "run", run):
            self.assertEqual(server.commit(), "abc1234")

    def test_never_crashes(self):
        def no_git(cmd, **kw):
            raise FileNotFoundError("git")
        with mock.patch.dict(os.environ, {"RADAR_COMMIT": ""}), mock.patch.object(server.subprocess, "run", no_git):
            self.assertEqual(server.commit(), "unknown")
        server._commit.clear()
        with mock.patch.dict(os.environ, {"RADAR_COMMIT": "<script>"}):
            self.assertEqual(server.commit(), "unknown")

    def test_health_shows_it_and_keeps_its_fields(self):
        with mock.patch.dict(os.environ, {"RADAR_COMMIT": "7521d95"}):
            status, _, data = self.request("GET", "/health")
        d = json.loads(data)
        self.assertEqual(status, 200)
        self.assertEqual(d["commit"], "7521d95")
        for k in ("ok", "google", "client", "xff"):
            self.assertIn(k, d)

    def test_deploy_bakes_it_into_the_image(self):
        sh = (ROOT / "deploy" / "deploy.sh").read_text(encoding="utf-8")
        self.assertIn("--build-arg", sh)
        self.assertIn('RADAR_COMMIT=$COMMIT', sh)
        self.assertTrue(re.search(r"^\$G builds submit --config ", sh, re.M))
        self.assertFalse(re.search(r"^\$G builds submit --tag", sh, re.M))   # --tag cannot pass a build argument
        docker = (ROOT / "Dockerfile").read_text(encoding="utf-8")
        last_stage = docker[docker.rindex("\nFROM "):]
        self.assertIn("ARG RADAR_COMMIT", last_stage)
        self.assertIn("ENV RADAR_COMMIT=$RADAR_COMMIT", last_stage)


if __name__ == "__main__":
    unittest.main()
