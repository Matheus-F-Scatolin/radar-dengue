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
        cls.saved_care_units = server._care_units
        cls.care_gate = threading.Event()   # a care lookup stays running until the test sets it
        server._care_units = lambda lat, lon, key: cls.care_gate.wait(10)   # never Overpass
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
        server._care_units = cls.saved_care_units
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
        self.care_gate.clear()
        with server._care_jobs_lock:
            server._care_jobs.clear()
        server._care_cache._d.clear()
        server._route_cache._d.clear()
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
        # Fastly-Client-IP alone never makes a request look like it came through the CDN: the last hop decides
        self.assertEqual(who("203.0.113.7, 198.51.100.9", Fastly_Client_IP="203.0.113.7"), ("198.51.100.9", "direct"))
        # Firebase Hosting today: one Google service-range hop (seen live from 66.102.0.0/20) after the visitor
        self.assertEqual(who("203.0.113.7, 66.102.8.33"), ("203.0.113.7", "cdn"))
        self.assertEqual(who("6.6.6.6, 203.0.113.7, 66.102.8.33"), ("203.0.113.7", "cdn"))
        # a Google Cloud VM (cloud.json) is not a proxy: a direct caller from one is keyed on itself
        self.assertEqual(who("6.6.6.6, 34.95.1.2"), ("34.95.1.2", "direct"))
        self.assertEqual(who("151.101.10.1", Fastly_Client_IP="203.0.113.7"), ("203.0.113.7", "cdn"))
        self.assertEqual(who("2001:db8:1:2:aaaa::1")[0], "2001:db8:1:2::/64")
        self.assertEqual(who("garbage, nonsense"), ("invalid", "direct"))
        os.environ["RADAR_CLIENT_HOPS"] = "1"
        try:
            self.assertEqual(who("6.6.6.6, 203.0.113.7, 66.249.1.1"), ("203.0.113.7", "pinned"))
        finally:
            del os.environ["RADAR_CLIENT_HOPS"]

    def test_forged_cdn_headers_on_a_direct_request(self):
        # Straight to the service (no CDN hop): whatever the client writes in X-Forwarded-For and Fastly-Client-IP,
        # the key is the entry the platform appended (rightmost) or, without the header, the socket peer.
        m = Message()
        m["X-Forwarded-For"] = "6.6.6.6, 151.101.10.1, 203.0.113.7"
        m["Fastly-Client-IP"] = "6.6.6.6"
        self.assertEqual(server.client_of(m, "35.191.0.9"), ("203.0.113.7", "direct"))
        m = Message()
        m["Fastly-Client-IP"] = "6.6.6.6"
        self.assertEqual(server.client_of(m, "198.51.100.4"), ("198.51.100.4", "socket"))
        # over HTTP, through the real handler: a forged pair does not move the request to another client's bucket
        a = {"X-Forwarded-For": "6.6.6.6, 203.0.113.60", "Fastly-Client-IP": "6.6.6.6"}
        self.assertEqual(self.get("/suggest?q=rua", a)[0], 200)
        self.assertLess(self.tokens("search", "203.0.113.60"), server.SEARCH_LIMITS["client"][0] - 0.5)
        self.assertEqual(self.tokens("search", "6.6.6.6"), server.SEARCH_LIMITS["client"][0])
        st, _, body = self.get("/health", a)
        self.assertEqual(body["client"], "direct")

    # ---------- /care: health units ----------

    def care(self, i=0, client="203.0.113.70"):
        return self.get(f"/care?lat={-19.8 - i * 0.01:.3f}&lon=-43.900", {"X-Forwarded-For": client})

    def release_care(self):
        """Let every running lookup end, and wait until they have."""
        self.care_gate.set()
        for _ in range(250):
            with server._care_jobs_lock:
                if not any(v == "running" for v in server._care_jobs.values()):
                    break
            time.sleep(0.02)
        self.care_gate.clear()

    def exhaust(self, name, client):
        b, now = server.LIMITS[name]["client"], time.monotonic()
        for _ in range(b.n):
            b.take(client, now)

    def test_care_limit_only_on_new_lookups(self):
        n = server.CARE_LIMITS["client"][0]
        self.assertEqual(self.care(0)[0], 202)                          # a new lookup: counted
        self.assertAlmostEqual(self.tokens("care", "203.0.113.70"), n - 1, places=1)
        self.assertEqual(self.care(0)[0], 202)                          # a poll of the running lookup: not counted
        self.assertAlmostEqual(self.tokens("care", "203.0.113.70"), n - 1, places=1)
        lat, lon = server.round_point(-19.81, -43.9)
        server._care_cache[f"{lat:.{server.ROUND}f}_{lon:.{server.ROUND}f}"] = dict(units=[])
        self.exhaust("care", "203.0.113.70")
        st, r, body = self.care(2)                                      # a new point past the limit
        self.assertEqual((st, body["status"]), (429, "busy"))
        self.assertTrue(r.getheader("Retry-After"))
        self.assertEqual(self.care(1)[0], 200)                          # cached: never refused
        self.assertEqual(self.care(0)[0], 202)                          # polling the running one: never refused
        self.assertEqual(self.care(2, client="203.0.113.71")[0], 202)   # another client
        self.release_care()

    def test_care_running_cap(self):
        cap = server.CARE_RUNNING_MAX
        for i in range(cap):
            self.assertEqual(self.care(i, client=f"203.0.113.{80 + i}")[0], 202, i)
        st, _, body = self.care(cap, client="203.0.113.99")
        self.assertEqual((st, body["status"]), (429, "busy"))
        self.assertEqual(self.tokens("care", "203.0.113.99"), server.CARE_LIMITS["client"][0])   # not counted
        self.assertEqual(self.care(0, client="203.0.113.99")[0], 202)   # a poll of a running one still answers
        self.release_care()   # the lookups end (with nothing cached): room again
        self.assertEqual(self.care(cap, client="203.0.113.99")[0], 202)
        self.release_care()

    # ---------- /route ----------

    def post_route(self, start, stops, client="203.0.113.90"):
        body = json.dumps(dict(start=start, stops=stops)).encode()
        return self.post_raw({"Content-Length": str(len(body)), "X-Forwarded-For": client}, body)

    def test_route_limit_only_on_a_miss(self):
        calls = []

        def fake_route(start, stops):
            calls.append(1)
            return dict(source="test", order=list(range(len(stops))), legs=[])
        saved = server.street_route, server.route_cached
        server.street_route, server.route_cached = fake_route, self.saved["route_cached"]
        try:
            n = server.ROUTE_LIMITS["client"][0]
            self.assertEqual(self.post_route([-19.8, -43.9], [[-19.801, -43.901]]), 200)
            self.assertAlmostEqual(self.tokens("route", "203.0.113.90"), n - 1, places=1)
            self.assertEqual(self.post_route([-19.8, -43.9], [[-19.801, -43.901]]), 200)   # cached: not counted
            self.assertAlmostEqual(self.tokens("route", "203.0.113.90"), n - 1, places=1)
            self.assertEqual(len(calls), 1)
            self.exhaust("route", "203.0.113.90")
            self.assertEqual(self.post_route([-19.8, -43.9], [[-19.802, -43.902]]), 429)   # a new route
            self.assertEqual(self.post_route([-19.8, -43.9], [[-19.801, -43.901]]), 200)   # the cached one
            self.assertEqual(self.post_route([-19.8, -43.9], [[-19.802, -43.902]], client="203.0.113.91"), 200)
            self.assertEqual(len(calls), 2)
        finally:
            server.street_route, server.route_cached = saved

    def test_route_rejects_bad_points(self):
        ok = [-19.8, -43.9]
        for start, stops in (([float("nan"), -43.9], [ok]), (ok, [[-19.8, float("inf")]]), ([91, 0], [ok]),
                             (ok, [[0, 181]]), ([-19.8], [ok]), (ok, [["a", 0]])):
            with self.subTest(start=start, stops=stops):
                body = json.dumps(dict(start=start, stops=stops)).encode()   # NaN and Infinity as Python writes them
                self.assertEqual(self.post_raw({"Content-Length": str(len(body))}, body), 400)
        self.assertEqual(self.post_route(ok, [ok]), 200)

    def test_health_shows_header_shape_without_addresses(self):
        st, _, body = self.get("/health", {"X-Forwarded-For": "203.0.113.7, 151.101.10.1"})
        self.assertEqual(st, 200)
        self.assertEqual((body["client"], body["xff"]), ("cdn", 2))
        self.assertNotIn("203.0.113.7", json.dumps(body))

    def test_health_says_where_detection_runs(self):
        values = {"rf-detr", "colour-fallback", "loading", "not-loaded", "modal"}
        self.assertIn(self.get("/health")[2]["detector"], values)
        saved = server.scanner.MODAL_APP, server.scanner._DETECTOR, server._detector_here[0]
        try:
            server.scanner.MODAL_APP, server.scanner._DETECTOR = "", object()
            self.assertEqual(self.get("/health")[2]["detector"], "rf-detr")
            server.scanner._DETECTOR, server._detector_here[0] = None, "colour-fallback"
            self.assertEqual(self.get("/health")[2]["detector"], "colour-fallback")
            server._detector_here[0] = "loading"
            self.assertEqual(self.get("/health")[2]["detector"], "loading")
            server.scanner.MODAL_APP = "radar-detector"
            self.assertEqual(self.get("/health")[2]["detector"], "modal")
        finally:
            server.scanner.MODAL_APP, server.scanner._DETECTOR, server._detector_here[0] = saved


if __name__ == "__main__":
    unittest.main()
