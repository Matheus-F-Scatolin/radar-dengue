"""Tests for api/server.py: input checks, pure helpers and the HTTP handler, run in-process.

No network: outbound requests are patched to fail, and nothing here needs the detector weights, a Google key
or the place-register extracts. Run from the repo root:

    .venv/bin/python -m unittest discover -s tests -t .
"""
import http.client
import json
import math
import os
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))
import server  # noqa: E402


def _no_network(*a, **kw):
    raise AssertionError("a test tried to reach the network")


class PathPatterns(unittest.TestCase):
    """KEY_RE, FILE_RE, TILE_RE and GMAP_RE decide which cached files and tiles a request may name."""

    def test_key_accepts_scan_keys(self):
        for key in ("-19.817_-43.956_500m", "-23.540_-46.456_1000m", "5.000_-60.000_100m"):
            self.assertTrue(server.KEY_RE.match(key), key)

    def test_key_rejects_traversal_and_odd_input(self):
        for key in ("..", "../x", "..%2Fx", "%2e%2e", "-19.817_-43.956_500m/..", "/-19.817_-43.956_500m",
                    "-19.8_-43.9_500m", "-19.8170_-43.9560_500m", "-19.817_-43.956_50m", "-19.817_-43.956_500",
                    "-19.817_-43.956_10000m", "a.bcd_e.fgh_500m", "", " -19.817_-43.956_500m",
                    "-19.817_-43.956_500m.jpg", "-19.817_-43.956_500m\x00"):
            self.assertIsNone(server.KEY_RE.match(key), repr(key))

    def test_file_accepts_scan_files(self):
        for f in ("aerial.jpg", "aerial-2k.jpg", "heat.png", "low.png", "crops/p12.jpg", "crops/a_b-c.jpg"):
            self.assertTrue(server.FILE_RE.match(f), f)

    def test_file_rejects_traversal_and_odd_input(self):
        for f in ("../aerial.jpg", "crops/../aerial.jpg", "crops/../../x.jpg", "crops/..", "crops/.jpg",
                  "crops/a/b.jpg", "crops/%2e%2e.jpg", "demo.json", "aerial.jpeg", "/aerial.jpg", "AERIAL.JPG",
                  "crops/" + "a" * 13 + ".jpg", "aerial.jpg/x", "", "heat.png\x00"):
            self.assertIsNone(server.FILE_RE.match(f), repr(f))

    def test_tile_rejects_traversal_and_odd_input(self):
        for rest in ("../20/1/2.jpg", "geosampa/../20/1/2.jpg", "geosampa/20/../2.jpg", "geosampa/20/1/2.png",
                     "geosampa/20/-1/2.jpg", "geosampa/20/1/2", "GEOSAMPA/20/1/2.jpg", "geo sampa/20/1/2.jpg",
                     "geosampa/20/123456789/2.jpg", "", "/geosampa/20/1/2.jpg"):
            self.assertIsNone(server.TILE_RE.match(rest), repr(rest))

    def test_gmap_rejects_traversal_and_odd_input(self):
        self.assertTrue(server.GMAP_RE.match("roadmap/15/12000/18000"))
        for rest in ("../15/1/2", "roadmap/../1/2", "satellite/15/1/2", "roadmap/150/1/2", "roadmap/15/1/2.png",
                     "roadmap/15/1", "labels/15/1/2/3", ""):
            self.assertIsNone(server.GMAP_RE.match(rest), repr(rest))


class NumberParsing(unittest.TestCase):
    """_num reads one bounded number from a parsed query string."""

    def test_accepts_numbers_in_range(self):
        self.assertEqual(server._num({"lat": ["-19.8165"]}, "lat", -60, 60), -19.8165)
        self.assertEqual(server._num({"r": ["100"]}, "r", 100, 1000), 100.0)
        self.assertEqual(server._num({"r": ["1000"]}, "r", 100, 1000), 1000.0)

    def test_rejects_nan_inf_out_of_range_and_text(self):
        for v in ("nan", "NaN", "-nan", "inf", "-inf", "Infinity", "1e999", "60.0001", "-61", "99", "1001",
                  "abc", "", "1,5", "0x10"):
            with self.subTest(v=v), self.assertRaises(ValueError):
                server._num({"x": [v]}, "x", -60, 60) if v not in ("99", "1001") else server._num({"x": [v]}, "x", 100, 1000)

    def test_missing_parameter_is_a_key_error(self):
        with self.assertRaises(KeyError):
            server._num({}, "lat", -60, 60)


class Points(unittest.TestCase):
    def test_round_point_keeps_three_decimals(self):
        self.assertEqual(server.round_point(-19.81649, -43.95551), (-19.816, -43.956))
        self.assertEqual(server.round_point("-19.8", "-43.9"), (-19.8, -43.9))

    def test_scan_key_format_matches_key_re(self):
        self.assertEqual(server.scan_key(-19.8, -43.95, 500), "-19.800_-43.950_500m")
        for lat, lon, r in ((-19.8165, -43.9555, 500), (0.0004, -60.0, 100), (-33.7, -73.99, 1000)):
            key = server.scan_key(*server.round_point(lat, lon), r)
            self.assertTrue(server.KEY_RE.match(key), key)


class WalkingOrder(unittest.TestCase):
    """_straight_order: nearest neighbour then 2-opt, the route's fallback when OSRM fails."""

    def test_empty_and_single(self):
        self.assertEqual(server._straight_order([0.0, 0.0], []), [])
        self.assertEqual(server._straight_order([0.0, 0.0], [[0.0, 0.001]]), [0])

    def test_points_on_a_line_are_visited_in_order(self):
        stops = [[0.0, 0.003], [0.0, 0.001], [0.0, 0.002], [0.0, 0.004]]
        self.assertEqual(server._straight_order([0.0, 0.0], stops), [1, 2, 0, 3])

    def test_returns_a_permutation_no_longer_than_the_input_order(self):
        start = [-19.8165, -43.9555]
        stops = [[-19.8165 + 0.001 * math.sin(i * 2.4), -43.9555 + 0.001 * math.cos(i * 1.7)] for i in range(12)]
        order = server._straight_order(start, stops)
        self.assertEqual(sorted(order), list(range(len(stops))))

        def length(seq):
            pts = [start] + [stops[i] for i in seq]
            return sum(server.scanner.dist_m(*a, *b) for a, b in zip(pts, pts[1:]))
        self.assertLessEqual(length(order), length(range(len(stops))) + 1e-6)


class CareKind(unittest.TestCase):
    """_care_kind sorts an OSM health place into upa, ps, ubs or hospital, or leaves it out."""

    def test_kinds(self):
        cases = [
            ({"name": "UPA Norte"}, "upa"),
            ({"name": "Unidade de Pronto Atendimento Centro-Sul"}, "upa"),
            ({"name": "Pronto-Socorro Municipal"}, "ps"),
            ({"name": "Hospital X", "short_name": "PS Central"}, "ps"),
            ({"name": "UBS Vila Nova"}, "ubs"),
            ({"name": "Centro de Saúde Jardim"}, "ubs"),
            ({"official_name": "Unidade Básica de Saúde Leste"}, "ubs"),
            ({"name": "Hospital das Clínicas", "amenity": "hospital"}, "hospital"),
            ({"healthcare": "hospital"}, "hospital"),
            ({"name": "UPA 24h", "amenity": "hospital"}, "upa"),   # the name wins over the tag
            ({"name": "Clínica Odontológica", "amenity": "dentist"}, None),
            ({"name": "Consultório"}, None),
            ({}, None),
        ]
        for tags, want in cases:
            self.assertEqual(server._care_kind(tags), want, tags)


class HandlerTests(unittest.TestCase):
    """The real Handler on an in-process ThreadingHTTPServer bound to a free port."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls._patches = [
            mock.patch.object(urllib.request, "urlopen", _no_network),
            mock.patch.object(server, "CACHE", Path(cls._tmp.name)),
            mock.patch.object(server, "_google_key", [""]),   # no Google key, whatever .env holds
            mock.patch.object(server, "log", lambda msg: None),   # keep the request log out of the test output
            mock.patch.object(server, "place_name", _no_network),
            mock.patch.object(server, "route_cached", lambda start, stops: dict(order=list(range(len(stops))))),
        ]
        for p in cls._patches:
            p.start()
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        cls._thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls._thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        for p in reversed(cls._patches):
            p.stop()
        cls._tmp.cleanup()

    def request(self, method, path, body=None, headers=None):
        """Send the path as written (http.client does not normalise '..'), return (status, headers, body)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request(method, path, body=body, headers=headers or {})
            r = c.getresponse()
            return r.status, r.headers, r.read()
        finally:
            c.close()

    def json(self, method, path, body=None):
        status, headers, data = self.request(method, path, body, {"Content-Type": "application/json"})
        self.assertIn("application/json", headers.get("Content-Type", ""), path)
        return status, json.loads(data)

    def test_health(self):
        status, d = self.json("GET", "/health")
        self.assertEqual(status, 200)
        self.assertIs(d["ok"], True)
        self.assertIs(d["google"], False)

    def test_scan_files_reject_traversal(self):
        for path in ("/scans/../x", "/scans/..%2Fx", "/scans/%2e%2e/%2e%2e/api/server.py",
                     "/scans/-19.817_-43.956_500m/../../server.py", "/scans/-19.817_-43.956_500m/demo.json",
                     "/scans/-19.817_-43.956_500m/%2e%2e%2fdemo.json"):
            with self.subTest(path=path):
                status, _ = self.json("GET", path)
                self.assertEqual(status, 404)

    def test_scan_file_missing_is_404(self):
        status, _ = self.json("GET", "/scans/-19.817_-43.956_500m/aerial.jpg")
        self.assertEqual(status, 404)

    def test_scan_file_served_from_cache(self):
        key = "-19.817_-43.956_500m"
        (server.CACHE / key).mkdir(parents=True, exist_ok=True)
        (server.CACHE / key / "heat.png").write_bytes(b"\x89PNG test")
        status, headers, data = self.request("GET", f"/scans/{key}/heat.png")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "image/png")
        self.assertEqual(data, b"\x89PNG test")

    def test_static_paths_do_not_escape_their_folders(self):
        for path in ("/demo/../api/server.py", "/landing/../../api/server.py", "/../api/server.py",
                     "/demo/%2e%2e/api/server.py", "/demo/..%2fapi/server.py"):
            with self.subTest(path=path):
                status, _, data = self.request("GET", path)
                self.assertEqual(status, 404)
                self.assertNotIn(b"ThreadingHTTPServer", data)

    def test_scan_rejects_bad_numbers(self):
        for q in ("lat=-19.8&lon=-43.9&radius=50", "lat=-19.8&lon=-43.9&radius=5000", "lat=-19.8&lon=-43.9&radius=x",
                  "lat=nan&lon=-43.9", "lat=-19.8&lon=inf", "lat=-19.8", "lon=-43.9", "lat=91&lon=0", ""):
            with self.subTest(q=q):
                status, d = self.json("GET", "/scan?" + q)
                self.assertEqual(status, 400)
                self.assertEqual(d["status"], "error")

    def test_scan_outside_brazil_is_refused_without_network(self):
        for q in ("lat=40.7&lon=-74.0&radius=500", "lat=-19.8&lon=10.0", "lat=-40.0&lon=-60.0"):
            with self.subTest(q=q):
                status, d = self.json("GET", "/scan?" + q)
                self.assertEqual(status, 422)
                self.assertEqual(d["status"], "refused")
        self.assertEqual(server.JOBS.keys() & {k for k in server.JOBS if k.startswith("40.700")}, set())

    def test_scan_at_sea_is_refused(self):
        with mock.patch.object(server, "place_name", lambda lat, lon: {"where": "sea"}):
            status, d = self.json("GET", "/scan?lat=-23.0&lon=-40.0")
        self.assertEqual(status, 422)
        self.assertEqual(d["status"], "refused")

    def test_care_and_context_reject_points_outside_brazil(self):
        for path in ("/care?lat=40&lon=-74", "/context?lat=-19.8&lon=0", "/place?lat=x&lon=1"):
            with self.subTest(path=path):
                status, _ = self.json("GET", path)
                self.assertEqual(status, 400)

    def test_google_only_routes_are_404_without_a_key(self):
        for path in ("/pick?id=ChIJabcdefghij", "/address?key=-19.817_-43.956_500m&id=p1", "/gmap/roadmap/15/1/2"):
            with self.subTest(path=path):
                status, _ = self.json("GET", path)
                self.assertEqual(status, 404)

    def test_route_rejects_bad_bodies(self):
        for body in (b"", b"not json", b"[]", b"{}", b'{"start": [1, 2]}', b'{"stops": []}',
                     b'{"start": ["a", 2], "stops": []}', b'{"start": [1, 2], "stops": [["x", 1]]}',
                     b'{"start": [1, 2], "stops": 5}'):
            with self.subTest(body=body):
                status, d = self.json("POST", "/route", body)
                self.assertEqual(status, 400)
                self.assertEqual(d["status"], "error")

    def test_route_rejects_a_huge_body(self):
        status, _ = self.json("POST", "/route", b"x" * 200_001)
        self.assertEqual(status, 400)

    def test_route_accepts_a_valid_body(self):
        body = json.dumps({"start": [-19.8165, -43.9555], "stops": [[-19.817, -43.956], [-19.816, -43.954]]})
        status, d = self.json("POST", "/route", body.encode())
        self.assertEqual(status, 200)
        self.assertEqual(d["order"], [0, 1])

    def test_post_elsewhere_is_404(self):
        status, _ = self.json("POST", "/scan", b"{}")
        self.assertEqual(status, 404)

    def test_pages_are_served(self):
        for path in ("/demo/", "/landing/"):
            with self.subTest(path=path):
                status, headers, data = self.request("GET", path)
                self.assertEqual(status, 200)
                self.assertIn("text/html", headers["Content-Type"])
                self.assertIn(b"<html", data.lower())

    def test_directory_listing_is_off(self):
        for path in ("/demo/shared/", "/demo/shared/crops/", "/shared/"):
            with self.subTest(path=path):
                status, _, data = self.request("GET", path)
                self.assertEqual(status, 404)
                self.assertNotIn(b"Directory listing", data)

    def test_bundled_example_files_are_still_served(self):
        status, headers, data = self.request("GET", "/demo/shared/aerial.jpg")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "image/jpeg")
        self.assertEqual(data[:2], b"\xff\xd8")


if __name__ == "__main__":
    unittest.main()


class EnvFileTest(unittest.TestCase):
    """The Google key is read from a file outside the repo, never from the repo's own .env."""

    def test_key_from_env_file_outside_repo(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "env"
            p.write_text('GOOGLE_MAPS_API_KEY="k-123"\n', encoding="utf-8")
            with mock.patch.dict(os.environ, {"RADAR_ENV_FILE": str(p), "GOOGLE_MAPS_API_KEY": ""}), \
                    mock.patch.object(server, "_google_key", []):
                self.assertEqual(server.google_key(), "k-123")

    def test_default_env_file_is_outside_repo(self):
        with mock.patch.dict(os.environ, {"RADAR_ENV_FILE": ""}):
            self.assertNotIn(server.ROOT.resolve(), server.env_file().resolve().parents)
