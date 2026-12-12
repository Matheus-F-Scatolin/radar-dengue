"""Abuse limits and origin checks of api/server.py, against a real ThreadingHTTPServer on a free port.

Nothing here reaches the network: scans, place names, search and routes are replaced by stand-ins.
Run:  .venv/bin/python -m unittest discover -s tests -v
"""
import http.client
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from email.message import Message
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))
import server  # noqa: E402

N = server.SCAN_LIMITS["client"][0]   # new scans one client may start in the window


class FakeRun:
    """Stands in for Job.run. "hold": the job stays queued (as behind a long scan); "finish": done at once."""
    mode = "hold"

    @staticmethod
    def run(job):
        if FakeRun.mode == "finish":
            job.status, job.ended = "done", time.monotonic()


class LimitsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="radar-limits-")
        cls.saved = {k: getattr(server, k) for k in ("CACHE", "where_refused", "suggest", "geocode", "place_name",
                                                       "route_cached", "google_key", "SCAN_ACTIVE_MAX")}
        cls.saved_run = server.Job.run
        server.CACHE = Path(cls.tmp)
        server.where_refused = lambda lat, lon: None
        server.suggest = lambda q, bias=None, session=None: [dict(lat=-19.8, lon=-43.9, main="Rua Teste", sub="", kind="street")]
        server.geocode = lambda q: []
        server.place_name = lambda lat, lon: dict(name="Teste", city="", state="", where="br")
        server.route_cached = lambda start, stops: dict(source="none", order=[], legs=[])
        server.google_key = lambda: ""
        server.Job.run = FakeRun.run
        cls.httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        for k, v in cls.saved.items():
            setattr(server, k, v)
        server.Job.run = cls.saved_run
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        for buckets in server.LIMITS.values():
            for b in buckets.values():
                b.reset()
        with server.JOBS_LOCK:
            server.JOBS.clear()
        FakeRun.mode = "hold"
        server.SCAN_ACTIVE_MAX = self.saved["SCAN_ACTIVE_MAX"]
        server.Handler.allow_file = False
        for p in Path(self.tmp).iterdir():
            shutil.rmtree(p, ignore_errors=True)

    # ---------- helpers ----------

    def get(self, path, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("GET", path, headers=headers or {})
        r = c.getresponse()
        raw = r.read()
        c.close()
        try:
            body = json.loads(raw)
        except ValueError:
            body = raw
        return r.status, r, body

    def scan(self, i=0, client=None, radius=580, extra=""):
        lat, lon = -19.8 - i * 0.01, -43.9
        h = {"X-Forwarded-For": client} if client else {}
        return self.get(f"/scan?lat={lat:.3f}&lon={lon:.3f}&radius={radius}{extra}", h)

    def cache(self, i=0, radius=580, **fields):
        lat, lon = server.round_point(-19.8 - i * 0.01, -43.9)
        d = server.CACHE / server.scan_key(lat, lon, radius)
        d.mkdir(parents=True, exist_ok=True)
        data = dict(v=server.DATA_V, sites=[], sources={}, context=dict(low_ground_share=0.1))
        data.update(fields)
        (d / "demo.json").write_text(json.dumps(data))
        return d

    def tokens(self, name, key):
        return server.LIMITS[name][key and "client" or "all"]._level(key, time.monotonic())

    # ---------- /scan ----------

    def test_allowed_radius_and_disallowed(self):
        self.assertEqual(self.scan(0, radius=580)[0], 202)
        self.assertEqual(self.scan(1, radius=500)[0], 202)
        self.assertEqual(self.get("/scan?lat=-19.820&lon=-43.900")[0], 202)   # no radius: 500, a poll of the one above
        self.cache(5)
        self.assertEqual(self.scan(5)[0], 200)
        for bad in (600, 100, 1000, "580.5", "abc"):
            st, _, body = self.scan(2, radius=bad)
            self.assertEqual(st, 400, bad)
            self.assertEqual(body["status"], "error")

    def test_polls_and_cache_hits_never_count(self):
        self.assertEqual(self.scan(0)[0], 202)
        for _ in range(100):
            st, _, body = self.scan(0)
            self.assertEqual(st, 202)
            self.assertEqual(body["status"], "queued")
        self.cache(7)
        for _ in range(50):
            self.assertEqual(self.scan(7)[0], 200)
        self.assertAlmostEqual(self.tokens("scan", "127.0.0.1"), N - 1, places=1)
        self.assertAlmostEqual(self.tokens("scan", None), 29, places=1)

    def test_new_scan_past_the_client_limit(self):
        server.SCAN_ACTIVE_MAX = 100
        FakeRun.mode = "finish"
        a, b = "203.0.113.5", "203.0.113.6"
        for i in range(N):
            self.assertEqual(self.scan(i, a)[0], 202, i)
        st, r, body = self.scan(N, a)
        self.assertEqual(st, 429)
        self.assertEqual(body["status"], "busy")
        self.assertTrue(body["message"])
        self.assertGreater(int(r.getheader("Retry-After")), 0)
        self.assertEqual(self.scan(N + 1, b)[0], 202)                       # another client still gets through
        self.assertEqual(self.scan(N + 2, "1.2.3.4, " + a)[0], 429)         # a written-in leftmost entry changes nothing
        # through Firebase Hosting: "<client>, <Hosting's egress>"; a Fastly address on the right
        self.assertEqual(self.scan(N + 3, f"9.9.9.9, {a}, 151.101.1.1")[0], 429)
        self.assertEqual(self.scan(N + 4, "9.9.9.9, 198.51.100.20, 151.101.1.1")[0], 202)

    def test_queue_cap(self):
        for i in range(3):
            self.assertEqual(self.scan(i, f"203.0.113.{10 + i}")[0], 202)
        st, _, body = self.scan(3, "203.0.113.20")
        self.assertEqual(st, 429)
        self.assertEqual(body["status"], "busy")
        self.assertAlmostEqual(self.tokens("scan", "203.0.113.20"), N, places=1)   # refused before any token
        for i in range(3):   # the queued scans still answer their polls
            self.assertEqual(self.scan(i, "203.0.113.20")[0], 202)

    def test_global_cap(self):
        server.SCAN_ACTIVE_MAX = 100
        FakeRun.mode = "finish"
        for i in range(30):
            self.assertEqual(self.scan(i, f"198.51.100.{i + 1}")[0], 202, i)
        self.assertEqual(self.scan(30, "198.51.100.99")[0], 429)
        self.assertAlmostEqual(self.tokens("scan", "198.51.100.99"), N, places=1)

    def test_fresh(self):
        folder = self.cache(0)
        st, _, _ = self.scan(0, extra="&fresh=1")                       # every step done, just scanned: cached
        self.assertEqual(st, 200)
        self.assertTrue((folder / "demo.json").exists())
        self.assertAlmostEqual(self.tokens("scan", "127.0.0.1"), N, places=1)
        old = time.time() - 2 * 3600                                    # older than an hour: scanned again
        os.utime(folder / "demo.json", (old, old))
        self.assertEqual(self.scan(0, extra="&fresh=1")[0], 202)
        self.assertTrue((folder / "demo.prev.json").exists())
        folder = self.cache(1, sources=dict(osm_error="timeout"))     # a step failed ("Varrer de novo"): at once
        self.assertEqual(self.scan(1, extra="&fresh=1")[0], 202)
        self.assertFalse((folder / "demo.json").exists())

    def test_fresh_refused_keeps_the_cached_answer(self):
        server.SCAN_ACTIVE_MAX = 100
        FakeRun.mode = "finish"
        for i in range(N):
            self.scan(20 + i)
        folder = self.cache(0, sources=dict(osm_error="timeout"))
        self.assertEqual(self.scan(0, extra="&fresh=1")[0], 429)
        self.assertTrue((folder / "demo.json").exists())
        self.assertEqual(self.scan(0)[0], 200)

    def test_finished_jobs_are_pruned(self):
        job = server.Job("old", 0, 0, 580)
        job.status, job.ended = "done", time.monotonic() - 2 * 3600
        server.JOBS["old"] = job
        self.scan(0)
        self.assertNotIn("old", server.JOBS)

    # ---------- origins ----------

    def test_same_origin_suggest_works(self):
        st, r, body = self.get("/suggest?q=rua%20teste", {"Sec-Fetch-Site": "same-origin"})
        self.assertEqual(st, 200)
        self.assertEqual(body["results"][0]["main"], "Rua Teste")
        st, r, _ = self.get("/suggest?q=rua", {"Sec-Fetch-Site": "same-origin", "Origin": "http://localhost:8765"})
        self.assertEqual(st, 200)
        self.assertEqual(r.getheader("Access-Control-Allow-Origin"), "http://localhost:8765")
        me = f"http://127.0.0.1:{self.port}"                           # a page on this same host
        st, r, _ = self.get("/suggest?q=rua", {"Sec-Fetch-Site": "same-origin", "Origin": me})
        self.assertEqual(st, 200)
        self.assertEqual(r.getheader("Access-Control-Allow-Origin"), me)
        self.assertEqual(self.get("/suggest?q=rua")[0], 200)            # no header at all (curl)
        self.assertEqual(self.get("/gmap/roadmap/1/1/1", {"Sec-Fetch-Site": "same-origin"})[0], 404)   # no key: 404, not 403

    def test_cross_site_is_403(self):
        for path in ("/suggest?q=rua", "/place?lat=-19.8&lon=-43.9", "/geocode?q=rua", "/pick?id=abcdefghijk",
                     "/context?lat=-19.8&lon=-43.9", "/address?key=-19.800_-43.900_580m&id=p1",
                     "/gmap/roadmap/1/1/1", "/scan?lat=-19.8&lon=-43.9&radius=580", "/care?lat=-19.8&lon=-43.9"):
            st, _, body = self.get(path, {"Sec-Fetch-Site": "cross-site"})
            self.assertEqual(st, 403, path)
            st, r, _ = self.get(path, {"Origin": "https://evil.example", "Sec-Fetch-Site": "cross-site"})
            self.assertEqual(st, 403, path)
            self.assertIsNone(r.getheader("Access-Control-Allow-Origin"))
        self.assertEqual(self.get("/suggest?q=rua", {"Origin": "https://evil.example"})[0], 403)
        self.assertEqual(server.JOBS, {})

    def test_disallowed_origin_gets_no_acao(self):
        st, r, _ = self.get("/health", {"Origin": "https://evil.example"})
        self.assertEqual(st, 200)
        self.assertIsNone(r.getheader("Access-Control-Allow-Origin"))
        self.assertEqual(r.getheader("Vary"), "Origin")
        st, r, _ = self.get("/demo/index.html", {"Origin": "https://evil.example"})
        self.assertEqual(st, 200)
        self.assertIsNone(r.getheader("Access-Control-Allow-Origin"))

    def test_allowed_origin_is_echoed(self):
        for o in ("https://radardengue.web.app", "https://radardengue.firebaseapp.com",
                  "https://radar-dengue-118125344609.southamerica-east1.run.app", "http://127.0.0.1:8765"):
            st, r, _ = self.get("/health", {"Origin": o})
            self.assertEqual(st, 200)
            self.assertEqual(r.getheader("Access-Control-Allow-Origin"), o)
            self.assertEqual(r.getheader("Vary"), "Origin")
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("OPTIONS", "/route", headers={"Origin": "https://radardengue.web.app"})
        r = c.getresponse()
        r.read()
        self.assertEqual(r.status, 204)
        self.assertEqual(r.getheader("Access-Control-Allow-Origin"), "https://radardengue.web.app")

    def test_file_page_only_on_a_loopback_server(self):
        h = {"Origin": "null", "Sec-Fetch-Site": "cross-site"}
        self.assertEqual(self.get("/suggest?q=rua", h)[0], 403)
        server.Handler.allow_file = True
        st, r, _ = self.get("/suggest?q=rua", h)
        self.assertEqual(st, 200)
        self.assertEqual(r.getheader("Access-Control-Allow-Origin"), "null")

    # ---------- per-client limits on the search endpoints ----------

    def test_search_limit(self):
        a = {"X-Forwarded-For": "203.0.113.50", "Sec-Fetch-Site": "same-origin"}
        for i in range(120):
            self.assertEqual(self.get(f"/suggest?q=rua{i}", a)[0], 200, i)
        st, r, body = self.get("/suggest?q=rua", a)
        self.assertEqual(st, 429)
        self.assertEqual(body["status"], "busy")
        self.assertEqual(self.get("/suggest?q=rua", {"X-Forwarded-For": "203.0.113.51"})[0], 200)
        self.assertEqual(self.get("/health", a)[0], 200)                # not a costly endpoint

    def test_query_length(self):
        self.assertEqual(self.get("/suggest?q=" + "a" * 200)[0], 200)
        self.assertEqual(self.get("/suggest?q=" + "a" * 201)[0], 400)
        self.assertEqual(self.get("/geocode?q=" + "a" * 201)[0], 400)

    def test_address_unknown_scan_is_404(self):
        server.google_key = lambda: "test"
        try:
            st, _, body = self.get("/address?key=-19.800_-43.900_580m&id=p1")
            self.assertEqual(st, 404)
            self.cache(0)
            self.assertEqual(self.get("/address?key=-19.800_-43.900_580m&id=p1")[0], 404)   # no such place
        finally:
            server.google_key = lambda: ""

    # ---------- POST /route ----------

    def post_raw(self, headers, body=b""):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.putrequest("POST", "/route")
        for k, v in headers.items():
            c.putheader(k, v)
        c.endheaders()
        if body:
            c.send(body)
        r = c.getresponse()
        r.read()
        c.close()
        return r.status

    def test_route_content_length(self):
        ok = json.dumps(dict(start=[-19.8, -43.9], stops=[[-19.801, -43.901]])).encode()
        self.assertEqual(self.post_raw({"Content-Type": "application/json"}), 400)                 # missing
        self.assertEqual(self.post_raw({"Content-Length": "-1"}), 400)
        self.assertEqual(self.post_raw({"Content-Length": "200001"}), 400)
        self.assertEqual(self.post_raw({"Content-Length": "abc"}), 400)
        self.assertEqual(self.post_raw({"Content-Length": "0"}), 400)
        self.assertEqual(self.post_raw({"Content-Length": str(len(ok))}, ok), 200)
        self.assertEqual(self.post_raw({"Content-Length": str(len(ok)), "Origin": "https://evil.example"}, ok), 403)
        self.assertEqual(self.post_raw({"Content-Length": str(len(ok)), "Origin": "https://radardengue.web.app",
                                        "Sec-Fetch-Site": "same-origin"}, ok), 200)

    # ---------- which X-Forwarded-For entry is the client ----------

    def test_client_of(self):
        def who(xff=None, peer="10.0.0.1", **more):
            m = Message()
            if xff is not None:
                m["X-Forwarded-For"] = xff
            for k, v in more.items():
                m[k.replace("_", "-")] = v
            return server.client_of(m, peer)

        self.assertEqual(who(None, "127.0.0.1"), ("127.0.0.1", "socket"))
        self.assertEqual(who("203.0.113.7"), ("203.0.113.7", "direct"))                     # run.app: GFE appends
        self.assertEqual(who("6.6.6.6, 203.0.113.7"), ("203.0.113.7", "direct"))            # leftmost is written in
        self.assertEqual(who("203.0.113.7, 151.101.10.1"), ("203.0.113.7", "cdn"))          # Firebase Hosting
        self.assertEqual(who("6.6.6.6, 203.0.113.7, 151.101.10.1"), ("203.0.113.7", "cdn"))
        self.assertEqual(who("203.0.113.7, 151.101.10.1, 35.191.3.4"), ("203.0.113.7", "cdn"))
        self.assertEqual(who("203.0.113.7, 66.249.1.1", Fastly_Client_IP="203.0.113.7"), ("203.0.113.7", "cdn"))
        self.assertEqual(who("151.101.10.1", Fastly_Client_IP="203.0.113.7"), ("203.0.113.7", "cdn"))
        self.assertEqual(who("2001:db8:1:2:aaaa::1")[0], "2001:db8:1:2::/64")
        self.assertEqual(who("garbage, nonsense"), ("invalid", "direct"))
        os.environ["RADAR_CLIENT_HOPS"] = "1"
        try:
            self.assertEqual(who("6.6.6.6, 203.0.113.7, 66.249.1.1"), ("203.0.113.7", "pinned"))
        finally:
            del os.environ["RADAR_CLIENT_HOPS"]

    def test_health_shows_header_shape_without_addresses(self):
        st, _, body = self.get("/health", {"X-Forwarded-For": "203.0.113.7, 151.101.10.1"})
        self.assertEqual(st, 200)
        self.assertEqual((body["client"], body["xff"]), ("cdn", 2))
        self.assertNotIn("203.0.113.7", json.dumps(body))


if __name__ == "__main__":
    unittest.main()
