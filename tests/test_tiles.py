"""The server's /tiles/ detail tiles: cut only from orthophoto chunks a scan cached, never a request to the city.

Run: .venv/bin/python -I -m unittest discover -s tests
"""
import io
import sys
import tempfile
import unittest
import urllib.request
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))
import server  # noqa: E402  (api/server.py; it puts scanner/ on the path)

scanner = server.scanner
SRC = "geosampa"
LAT, LON = -23.5505, -46.6333   # central São Paulo, inside GeoSampa's bbox


def tile_xy(lat, lon, z=20):
    gx, gy = scanner.global_px(lat, lon, z)
    return int(gx) // 256, int(gy) // 256


def chunk_path(x, y):
    """The zoom-19 chunk a zoom-20 tile is cut from (2048 px a side on the zoom-20 pixel grid)."""
    side = 512 * scanner.ORTHO_CHUNK
    return scanner.CACHE / f"{SRC}19" / f"{x * 256 // side}_{y * 256 // side}.jpg"


def fake_chunk():
    side = 512 * scanner.ORTHO_CHUNK
    g = np.linspace(0, 255, side, dtype=np.uint8)
    im = np.dstack([np.tile(g, (side, 1)), np.tile(g[:, None], (1, side)), np.full((side, side), 90, np.uint8)])
    return im


class FakeHandler(server.Handler):
    """A Handler with no socket: send_tile writes its response into a buffer."""

    def __init__(self):   # skip BaseRequestHandler's socket setup
        self.wfile = io.BytesIO()
        self.request_version = "HTTP/1.1"
        self.requestline = "GET /tiles/ HTTP/1.1"
        self.command = "GET"
        self.path = "/tiles/"
        self.client_address = ("127.0.0.1", 0)
        self.close_connection = True

    def response(self):
        head, _, body = self.wfile.getvalue().partition(b"\r\n\r\n")
        lines = head.decode("latin-1").split("\r\n")
        status = int(lines[0].split()[1])
        headers = {k.lower(): v.strip() for k, _, v in (ln.partition(":") for ln in lines[1:])}
        return status, headers, body


def clear_chunk_memory():
    """Forget decoded chunks between tests (scan.py keeps the last few in an lru_cache)."""
    for f in (getattr(scanner, "_chunk_read", None), scanner._chunk_px):
        if hasattr(f, "cache_clear"):
            f.cache_clear()


def get_tile(x, y, src=SRC):
    h = FakeHandler()
    h.send_tile(f"{src}/20/{x}/{y}.jpg")
    return h.response()


class TileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = (scanner.CACHE, scanner.ortho_image, urllib.request.urlopen)
        scanner.CACHE = Path(self.tmp.name)
        clear_chunk_memory()
        self.calls = []

        def no_network(*a, **k):
            self.calls.append(a[:1])
            raise AssertionError("network request from the tile path")

        scanner.ortho_image = no_network
        urllib.request.urlopen = no_network

    def tearDown(self):
        scanner.CACHE, scanner.ortho_image, urllib.request.urlopen = self.saved
        clear_chunk_memory()
        self.tmp.cleanup()

    def files(self):
        return sorted(p.relative_to(scanner.CACHE) for p in scanner.CACHE.rglob("*"))

    def test_uncached_chunk_is_404_without_a_request(self):
        x, y = tile_xy(LAT, LON)
        before = self.files()
        status, headers, _ = get_tile(x, y)
        self.assertEqual(status, 404)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.files(), before)

    def test_far_tile_in_the_city_is_404_without_a_request(self):
        x, y = tile_xy(LAT, LON)
        chunk = chunk_path(x, y)
        chunk.parent.mkdir(parents=True)
        cv2.imwrite(str(chunk), fake_chunk())
        before = self.files()
        fx, fy = tile_xy(-23.95, -46.75)   # far south-west, still inside the bbox
        status, _, _ = get_tile(fx, fy)
        self.assertEqual(status, 404)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.files(), before)

    def test_cached_chunk_gives_a_jpeg_tile(self):
        x, y = tile_xy(LAT, LON)
        chunk = chunk_path(x, y)
        chunk.parent.mkdir(parents=True)
        cv2.imwrite(str(chunk), fake_chunk())
        status, headers, body = get_tile(x, y)
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("content-type"), "image/jpeg")
        im = cv2.imdecode(np.frombuffer(body, np.uint8), cv2.IMREAD_COLOR)
        self.assertEqual(im.shape, (256, 256, 3))
        self.assertGreater(float(im.std()), 3)
        self.assertEqual(self.calls, [])

    def test_a_miss_is_not_remembered(self):
        """A 404 before the scan cached the chunk must not stick once it is cached."""
        x, y = tile_xy(LAT, LON)
        self.assertEqual(get_tile(x, y)[0], 404)
        chunk = chunk_path(x, y)
        chunk.parent.mkdir(parents=True)
        cv2.imwrite(str(chunk), fake_chunk())
        self.assertEqual(get_tile(x, y)[0], 200)
        self.assertEqual(self.calls, [])

    def test_bad_source_and_outside_bbox_are_404(self):
        x, y = tile_xy(LAT, LON)
        self.assertEqual(get_tile(x, y, src="nowhere")[0], 404)
        self.assertEqual(get_tile(*tile_xy(-22.9, -43.2))[0], 404)   # Rio, not in GeoSampa's bbox
        self.assertEqual(self.calls, [])

    def test_a_scan_still_fetches_a_missing_chunk(self):
        """ortho_cut's default (a scan, its close-ups) is unchanged: a missing chunk is asked for once."""
        data = cv2.imencode(".jpg", fake_chunk())[1].tobytes()
        asked = []

        def fake_image(source, *a):
            asked.append(source)
            return None, data

        scanner.ortho_image = fake_image
        x, y = tile_xy(LAT, LON)
        im = scanner.ortho_cut(SRC, 19, x * 256, y * 256, 256, 256)
        self.assertEqual(asked, [SRC])
        self.assertTrue(chunk_path(x, y).exists())
        self.assertEqual(im.shape, (256, 256, 3))
        scanner.ortho_cut(SRC, 19, x * 256, y * 256, 256, 256)
        self.assertEqual(asked, [SRC])   # cached now


if __name__ == "__main__":
    unittest.main()
