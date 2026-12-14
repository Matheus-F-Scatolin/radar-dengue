"""The scanner's pure parts on small synthetic arrays: tile maths, the in-radius filter, the colour pipeline's
detection, de-duplication and kind mapping (scanner/legacy.py), and the heat and low-ground measures of
scanner/context.py.

Run with the rest: .venv/bin/python -I -m unittest discover -s tests -t .
No network, no tiles, no weights: every download (mosaic, Esri metadata, STAC, the detectors, the classifier) is
replaced by a fake. Needs requirements.txt only; torch and rfdetr are never imported.
"""
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SCANNER = ROOT / "scanner"
sys.path.insert(0, str(SCANNER))
import context  # noqa: E402  (scanner/context.py)
import legacy  # noqa: E402  (scanner/legacy.py)
import scan  # noqa: E402  (scanner/scan.py)

# Central São Paulo and Belo Horizonte; tile numbers checked against the OSM slippy-map formula
# (log(tan + sec) instead of asinh(tan)).
SP = (-23.5505, -46.6333)
BH = (-19.9191, -43.9386)
POOL_BGR = (230, 200, 60)   # cyan: OpenCV hue 95, b - r 170
TARP_BGR = (220, 90, 40)    # blue: OpenCV hue 112, bright
GREY = (120, 120, 120)


def mpp_at(lat, z):
    """Metres per pixel as scan._scan computes it."""
    return 156543.03392 * math.cos(math.radians(lat)) / 2 ** z


def grey_image(h, w):
    im = np.empty((h, w, 3), np.uint8)
    im[:] = GREY
    return im


def paint(im, cx, cy, w, h, bgr):
    im[cy - h // 2:cy - h // 2 + h, cx - w // 2:cx - w // 2 + w] = bgr


class TileMaths(unittest.TestCase):
    def test_known_tiles_at_zoom_19(self):
        for (lat, lon), tile in ((SP, (194229, 297450)), (BH, (198153, 291755))):
            x, y = scan.global_px(lat, lon, 19)
            self.assertEqual((int(x // 256), int(y // 256)), tile)

    def test_world_edges_and_centre(self):
        n = 2 ** 19 * 256
        self.assertEqual(scan.global_px(0, 0, 19), (n / 2, n / 2))
        self.assertAlmostEqual(scan.global_px(0, -180, 19)[0], 0)
        self.assertAlmostEqual(scan.global_px(0, 180, 19)[0], n)
        self.assertAlmostEqual(scan.global_px(85.0511287798, 0, 19)[1], 0, delta=0.01)   # Web Mercator's top

    def test_round_trip(self):
        for lat, lon in (SP, BH, (0.0, 0.0), (-3.73, -38.52), (-33.69, -53.46), (5.27, -60.21), (51.5, 0.1)):
            for z in (16, 18, 19, 20):
                x, y = scan.global_px(lat, lon, z)
                lat2, lon2 = scan.global_ll(x, y, z)
                self.assertAlmostEqual(lat2, lat, places=9)
                self.assertAlmostEqual(lon2, lon, places=9)

    def test_metres_per_pixel(self):
        # The constant in scan._scan is the Web Mercator world width over 256 px.
        self.assertAlmostEqual(scan.M_WORLD / 256, 156543.03392, places=4)
        self.assertAlmostEqual(mpp_at(0, 19), 0.2986, places=4)
        self.assertAlmostEqual(mpp_at(SP[0], 19), 0.2737, places=4)
        self.assertAlmostEqual(mpp_at(SP[0], 18), 2 * mpp_at(SP[0], 19))
        # One pixel step on the ground matches it (dist_m uses the mean Earth radius: within 0.2%).
        for lat, lon in (SP, BH, (0.0, 0.0)):
            x, y = scan.global_px(lat, lon, 19)
            for dx, dy in ((1, 0), (0, 1)):
                d = scan.dist_m(*scan.global_ll(x, y, 19), *scan.global_ll(x + dx, y + dy, 19))
                self.assertAlmostEqual(d / mpp_at(lat, 19), 1, delta=0.002)

    def test_dist_m(self):
        self.assertEqual(scan.dist_m(*SP, *SP), 0)
        self.assertAlmostEqual(scan.dist_m(0, 0, 1, 0), 111195.08, delta=0.1)   # one degree on a 6371008.8 m sphere
        self.assertAlmostEqual(scan.dist_m(*SP, *BH), scan.dist_m(*BH, *SP))
        self.assertAlmostEqual(scan.dist_m(*SP, *BH) / 1000, 489, delta=2)

    def test_bbox(self):
        s, w, n, e = scan.bbox(*SP, 500)
        self.assertTrue(s < SP[0] < n and w < SP[1] < e)
        for lat, lon in ((s, SP[1]), (n, SP[1]), (SP[0], w), (SP[0], e)):
            self.assertAlmostEqual(scan.dist_m(*SP, lat, lon), 500, delta=3)

    def test_tile_range_covers_radius_and_margin(self):
        for lat, lon in (SP, BH):
            for z in (18, 19):
                tx0, ty0, tx1, ty1 = scan.tile_range(lat, lon, 500, z)
                x, y = scan.global_px(lat, lon, z)
                self.assertTrue(tx0 <= x // 256 <= tx1 and ty0 <= y // 256 <= ty1)
                need = (500 + scan.MOSAIC_MARGIN_M) / mpp_at(lat, z)   # pixels from the centre to each edge
                self.assertLessEqual(tx0 * 256, x - need + 1)
                self.assertGreaterEqual((tx1 + 1) * 256, x + need - 1)
                self.assertLessEqual(ty0 * 256, y - need + 1)
                self.assertGreaterEqual((ty1 + 1) * 256, y + need - 1)
                # whole tiles, no more than one extra tile a side
                self.assertLessEqual((tx1 - tx0 + 1) * 256, 2 * need + 2 * 256)


class InRadius(unittest.TestCase):
    """The final filter (int(round(dist_m)) <= radius), as the live-progress emitter applies it."""

    def point_at(self, metres_north):
        return SP[0] + metres_north / 111195.08, SP[1]

    def test_emitter_keeps_only_points_within_the_radius(self):
        got = []
        emit = scan._Emitter(*SP, 100, lambda source, pts: got.append((source, pts)), log=lambda *_: None)
        pts = [dict(kind="pool", lat=lat, lon=lon) for lat, lon in
               (self.point_at(50), self.point_at(100.4), self.point_at(100.6), self.point_at(-99), self.point_at(300))]
        emit("image", pts)
        self.assertEqual(len(got), 1)
        source, sent = got[0]
        self.assertEqual(source, "image")
        self.assertEqual([round(scan.dist_m(*SP, o["lat"], o["lon"])) for o in sent], [50, 100, 99])
        self.assertEqual(set(sent[0]), {"kind", "lat", "lon"})

    def test_emitter_sends_a_point_once_and_a_once_source_once(self):
        got = []
        emit = scan._Emitter(*SP, 100, lambda source, pts: got.append((source, len(pts))), log=lambda *_: None)
        a = dict(kind="pool", lat=SP[0], lon=SP[1], score=0.9)
        b = dict(kind="tarp", lat=SP[0], lon=SP[1])
        emit("detector", [a])
        emit("image", [a, b])          # a was sent by the detector batch
        emit.once("osm", [b])
        emit.once("osm", [b])          # ignored
        self.assertEqual(got, [("detector", 1), ("image", 1), ("osm", 0)])

    def test_emitter_without_callback_and_with_a_failing_one(self):
        scan._Emitter(*SP, 100, None, log=lambda *_: None)("image", [dict(kind="pool", lat=SP[0], lon=SP[1])])
        logs = []

        def boom(source, pts):
            raise RuntimeError("x")
        scan._Emitter(*SP, 100, boom, log=logs.append)("image", [])
        self.assertEqual(len(logs), 1)
        self.assertIn("on_sites failed", logs[0])


class ColourDetection(unittest.TestCase):
    Z = 19

    def setUp(self):
        self.mpp = mpp_at(SP[0], self.Z)
        self.ox, self.oy = (int(v) for v in scan.global_px(*SP, self.Z))

    def test_gray_world(self):
        np.testing.assert_allclose(legacy.gray_world(grey_image(16, 16)), [1, 1, 1])
        im = np.zeros((70, 70, 3), np.uint8)
        im[:, :35] = (100, 150, 200)            # the rest black: ignored
        gain = legacy.gray_world(im)
        np.testing.assert_allclose(np.array([100, 150, 200]) * gain, [150, 150, 150])

    def test_pool_tank_tarp_and_rejects(self):
        im = grey_image(400, 400)
        paint(im, 100, 100, 25, 25, POOL_BGR)     # ~47 m2: pool (odd sides: the blob centre is the pixel)
        paint(im, 300, 100, 7, 7, POOL_BGR)       # ~3.7 m2: tank (under 6 m2)
        paint(im, 100, 300, 3, 3, POOL_BGR)       # ~0.7 m2: too small
        paint(im, 300, 300, 71, 5, POOL_BGR)      # aspect 14: a line, not a pool
        paint(im, 200, 200, 15, 15, TARP_BGR)     # tarp
        got = sorted(legacy.detect(im, self.ox, self.oy, self.Z, self.mpp), key=lambda o: (o["py"], o["px"]))
        self.assertEqual([o["kind"] for o in got], ["pool", "tank", "tarp"])
        # The morphology (an even 2x2 opening) moves a blob's centre by up to one pixel.
        for o, (x, y) in zip(got, ((100, 100), (300, 100), (200, 200))):
            self.assertLessEqual(max(abs(o["px"] - x), abs(o["py"] - y)), 1)
        pool, tank, tarp = got
        self.assertAlmostEqual(pool["area_m2"], 25 * 25 * self.mpp ** 2, delta=0.1)
        self.assertGreaterEqual(pool["b_r"], legacy.POOL_B_R)
        self.assertEqual(pool["fill"], 1.0)
        self.assertNotIn("v_mean", pool)
        self.assertGreaterEqual(tarp["v_mean"], 100)
        self.assertNotIn("b_r", tarp)
        # the blob's lat/lon is its centre pixel's
        lat, lon = scan.global_ll(self.ox + pool["px"], self.oy + pool["py"], self.Z)
        self.assertLess(scan.dist_m(pool["lat"], pool["lon"], lat, lon), self.mpp)
        self.assertLess(scan.dist_m(pool["lat"], pool["lon"], *scan.global_ll(self.ox + 100, self.oy + 100, self.Z)),
                        2 * self.mpp)

    def test_grey_image_has_no_blobs(self):
        self.assertEqual(legacy.detect(grey_image(64, 64), self.ox, self.oy, self.Z, self.mpp), [])


class Dedupe(unittest.TestCase):
    def test_larger_hit_wins_within_min_m(self):
        lat, lon = SP
        step = 1 / 111195.08   # one metre north
        a = dict(kind="pool", lat=lat, lon=lon, area_m2=10)
        b = dict(kind="tarp", lat=lat + 5 * step, lon=lon, area_m2=30)     # 5 m from a, larger
        c = dict(kind="tank", lat=lat + 20 * step, lon=lon, area_m2=3)     # 15 m from b
        self.assertEqual(scan.dedupe([a, b, c], 8), [b, c])
        self.assertEqual(scan.dedupe([a, b, c], 4), [b, a, c])             # sorted by area, largest first
        self.assertEqual(scan.dedupe([], 8), [])

    def test_near_any(self):
        o = dict(lat=SP[0], lon=SP[1])
        k = dict(lat=SP[0] + 2.9 / 111195.08, lon=SP[1])
        self.assertTrue(scan.near_any(o, [k], scan.DETECTOR_SAME_M))
        self.assertFalse(scan.near_any(o, [k], 2))
        self.assertFalse(scan.near_any(o, [], 3))


class FakeClassifier:
    """classifier/stage2.py's interface: classify(im, [(px, py)], mpp) -> [(label, p, p_target)]."""
    model_id = "fake"
    dev = "cpu"

    def __init__(self, labels):
        self.labels = labels   # painted centre (x, y) -> label; a blob's centre is within a pixel of it

    def classify(self, im, centres, mpp):
        return [(self.labels[round(x, -2), round(y, -2)], 0.9, 0.8) for x, y in centres]


class KindMapping(unittest.TestCase):
    Z = 19

    def setUp(self):
        self.mpp = mpp_at(SP[0], self.Z)
        self.ox, self.oy = (int(v) for v in scan.global_px(*SP, self.Z))
        im = grey_image(400, 400)
        paint(im, 100, 100, 25, 25, POOL_BGR)
        paint(im, 300, 100, 25, 25, POOL_BGR)
        paint(im, 100, 300, 7, 7, POOL_BGR)
        paint(im, 300, 300, 15, 15, TARP_BGR)
        self.im = im

    def test_every_kind_has_a_label_and_priority(self):
        for kind in ("pool", "tank", "water_tank", "tarp", "pond") + tuple(set(legacy.CLASS_TO_KIND.values())):
            k = scan.KINDS[kind]
            self.assertIn(k["prio"], (1, 2, 3))
            self.assertTrue(k["label"] and k["check"])

    def test_classifier_labels_map_to_kinds(self):
        labels = {(100, 100): "water_tank", (300, 100): "background", (100, 300): "pool", (300, 300): "tarp"}
        logs = []
        with mock.patch.object(legacy, "_STAGE2", FakeClassifier(labels)):
            pools, tarps, dropped, meta = legacy.colour_sites(self.im, self.ox, self.oy, self.Z, self.mpp,
                                                              log=logs.append)
        self.assertEqual(sorted((round(o["px"], -2), round(o["py"], -2), o["det_kind"], o["kind"]) for o in pools),
                         [(100, 100, "pool", "tank"), (100, 300, "tank", "pool")])
        self.assertEqual([(o["kind"], o["classifier"]["label"]) for o in tarps], [("tarp", "tarp")])
        self.assertEqual([(round(o["px"], -2), round(o["py"], -2), o["kind"]) for o in dropped], [(300, 100, "pool")])
        c = meta["classifier"]
        self.assertEqual((c["used"], c["model_id"], c["candidates"], c["kept"], c["dropped"]), (True, "fake", 4, 3, 1))
        self.assertEqual(c["by_label"], {"water_tank": 1, "background": 1, "pool": 1, "tarp": 1})
        self.assertEqual(list(meta), ["pools_dropped_not_cyan", "tarps_dropped_dark", "classifier"])
        self.assertEqual(len(logs), 1)
        self.assertIn("kept 3 of 4", logs[0])

    def test_colour_rule_when_the_classifier_is_skipped_or_missing(self):
        pools, tarps, dropped, meta = legacy.colour_sites(self.im, self.ox, self.oy, self.Z, self.mpp,
                                                          skip_classifier="--no-classifier; colour rule used")
        self.assertEqual(sorted(o["kind"] for o in pools), ["pool", "pool", "tank"])
        self.assertEqual([o["kind"] for o in tarps], ["tarp"])
        self.assertEqual(dropped, [])
        self.assertEqual(meta, dict(pools_dropped_not_cyan=0, tarps_dropped_dark=0,
                                    classifier=dict(used=False, skipped="--no-classifier; colour rule used")))
        logs = []
        ox18, oy18 = (int(v) for v in scan.global_px(*SP, 18))
        pools18, _, _, meta18 = legacy.colour_sites(self.im, ox18, oy18, 18, 2 * self.mpp, log=logs.append)
        self.assertFalse(meta18["classifier"]["used"])
        self.assertIn("zoom 18", meta18["classifier"]["skipped"])
        self.assertEqual(len(pools18), 3)
        self.assertEqual(logs, [f"classifier not used: {meta18['classifier']['skipped']}"])
        with mock.patch.object(legacy, "classifier_model", side_effect=ImportError("no torch")):
            _, _, _, meta_err = legacy.colour_sites(self.im, self.ox, self.oy, self.Z, self.mpp, log=lambda *_: None)
        self.assertIn("no torch", meta_err["classifier"]["error"])

    def test_old_names_still_read_through_scan(self):
        self.assertIs(scan.detect, legacy.detect)
        self.assertIs(scan.classify_candidates, legacy.classify_candidates)
        self.assertEqual(scan.POOL_B_R, legacy.POOL_B_R)
        with self.assertRaises(AttributeError):
            scan.no_such_name  # noqa: B018

    def test_imports_without_the_detector_stack(self):
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import scan, legacy, context; "
                "scan._legacy().colour_sites; "
                "bad = [m for m in ('torch', 'rfdetr', 'open_clip') if m in sys.modules]; "
                "sys.exit(f'imported {bad}' if bad else 0)")
        r = subprocess.run([sys.executable, "-I", "-c", code, str(SCANNER)], capture_output=True, text=True,
                           timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])


class ScanImageTrack(unittest.TestCase):
    """scan.scan() with only the image track, on a fake mosaic: the in-radius filter and the merge with the
    detectors. Every other source is off; the mosaic, Esri's metadata and the detectors are fakes."""
    Z = 19
    R = 100

    def setUp(self):
        lat, lon = SP
        self.mpp = mpp_at(lat, self.Z)
        half = int(160 / self.mpp)                       # the fake mosaic reaches 160 m from the centre
        x, y = scan.global_px(lat, lon, self.Z)
        self.ox, self.oy = int(x) - half, int(y) - half
        im = grey_image(2 * half, 2 * half)
        self.at = {}

        def put(name, north_m, east_m, w, h, bgr):
            cx, cy = half + round(east_m / self.mpp), half - round(north_m / self.mpp)
            paint(im, cx, cy, w, h, bgr)
            self.at[name] = scan.global_ll(self.ox + cx, self.oy + cy, self.Z)
        put("pool_in", 40, 0, 25, 25, POOL_BGR)
        put("tank_in", 0, -60, 7, 7, POOL_BGR)
        put("pool_out", -130, 0, 25, 25, POOL_BGR)      # outside the 100 m circle, inside the mosaic
        put("tarp_in", 0, 70, 15, 15, TARP_BGR)
        self.im = im
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def run_scan(self, detector=None, **kw):
        logs = []
        patches = [
            mock.patch.object(scan, "modal_warm"),
            mock.patch.object(scan, "ortho_source", return_value=None),
            mock.patch.object(scan, "esri_metadata", return_value=dict(date="2024-01-01", provider="Fake")),
            mock.patch.object(scan, "esri_zoom", return_value=(self.Z, 1.0)),
            mock.patch.object(scan, "mosaic", return_value=(self.im, self.ox, self.oy, 4)),
            mock.patch.object(scan, "run_detector", side_effect=detector or (lambda *a, **k: (None, dict(
                used=False, skipped="fake: no detector")))),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        res = scan.scan(*SP, radius=self.R, out=self.tmp.name, use_s2=False, use_osm=False, use_context=False,
                        use_places=False, use_classifier=False, write_files=False, log=logs.append, **kw)
        return res, logs

    def test_colour_pipeline_keeps_sites_within_the_radius(self):
        res, logs = self.run_scan()
        sites, meta = res["sites"], res["meta"]
        self.assertEqual([(o["id"], o["kind"]) for o in sites], [("01", "pool"), ("02", "tank")])
        for o in sites:
            self.assertLessEqual(o["dist_m"], self.R)
            self.assertEqual(o["source"], "esri-imagery")
            self.assertEqual(o["priority"], scan.KINDS[o["kind"]]["prio"])
            self.assertNotIn("px", o)
        self.assertAlmostEqual(sites[0]["dist_m"], 40, delta=1)
        self.assertAlmostEqual(sites[1]["dist_m"], 60, delta=1)
        self.assertEqual(meta["counts"], {"pool": 1, "tank": 1})
        self.assertEqual(meta["tarps"], "off: 1 colour tarp hits not listed (use_tarps / --tarps)")
        self.assertEqual(meta["classifier"], dict(used=False, skipped="--no-classifier; colour rule used"))
        # sites.json keeps its key order
        self.assertEqual(list(meta)[:9], ["center", "radius_m", "run_at", "imagery", "pools_dropped_not_cyan",
                                          "tarps_dropped_dark", "credits", "detector", "classifier"])
        self.assertEqual((meta["pools_dropped_not_cyan"], meta["tarps_dropped_dark"]), (0, 0))
        self.assertIn("detector not used: fake: no detector", logs)

    def test_tarps_on_request(self):
        res, _ = self.run_scan(use_tarps=True)
        self.assertEqual(sorted(o["kind"] for o in res["sites"]), ["pool", "tank", "tarp"])
        self.assertNotIn("tarps", res["meta"])

    def test_detector_hits_replace_colour_pools(self):
        pool_lat, pool_lon = self.at["pool_in"]
        hits = [dict(kind="pool", lat=pool_lat, lon=pool_lon + 1e-6, area_m2=40.0, score=0.9, source="detector"),
                dict(kind="water_tank", lat=SP[0] - 30 / 111195.08, lon=SP[1], area_m2=1.5, score=0.8,
                     source="detector"),
                dict(kind="water_tank", lat=SP[0] - 150 / 111195.08, lon=SP[1], area_m2=1.5, score=0.8,
                     source="detector")]    # outside the radius
        tarp_lat, tarp_lon = self.at["tarp_in"]
        hits.append(dict(kind="water_tank", lat=tarp_lat, lon=tarp_lon, area_m2=1.5, score=0.7, source="detector"))

        def fake_detector(im, ox, oy, z, mpp, log, center=None, radius=None, on_run=None):
            return [dict(h) for h in hits], dict(used=True)
        res, _ = self.run_scan(detector=fake_detector, use_tarps=True)
        sites, meta = res["sites"], res["meta"]
        # the detector's pool and tanks; the colour tank is gone; the colour tarp on a detector hit is dropped
        self.assertEqual(sorted(o["kind"] for o in sites), ["pool", "water_tank", "water_tank"])
        self.assertTrue(all(o["source"] == "detector" for o in sites))
        self.assertEqual(meta["detector"]["colour_pool_hits_dropped"], 2)   # pool_in and tank_in
        self.assertEqual(meta["detector"]["colour_pool_hits_matched"], 1)   # pool_in, on the detector's pool
        self.assertIn(scan.DETECTOR_CREDIT, meta["credits"])

    def test_detector_without_tarps_skips_the_classifier(self):
        def fake_detector(*a, **k):
            return [], dict(used=True)
        res, _ = self.run_scan(detector=fake_detector)
        self.assertEqual(res["sites"], [])
        self.assertEqual(res["meta"]["classifier"],
                         dict(used=False, skipped="detectors supply pools and tanks; tarps off (use_tarps)"))
        self.assertTrue(res["meta"]["detector"]["tarps"].startswith("off: 1 colour tarp"))


class Heat(unittest.TestCase):
    """context.heat: each scene minus its built-up median, then the per-pixel median across scenes."""
    H = W = 6

    def test_scene_offset_cancels_and_cloudy_scenes_are_skipped(self):
        pattern = np.arange(self.H * self.W, dtype=np.float32).reshape(self.H, self.W) / 10   # degrees
        built = np.zeros((self.H, self.W), bool)
        built[:, :3] = True
        offsets = {"a": 5.0, "b": -3.0, "c": 0.0}

        def dn(celsius):   # Landsat C2 L2 digital number for a surface temperature
            return (celsius - 149.0 + 273.15) / 0.00341802

        def warp(href, crs, tr, w, h, resampling, nodata):
            scene, band = href.split("?")[0].split("/")
            if band == "lwir11":
                return dn(30 + pattern + offsets[scene])
            qa = np.zeros((h, w), np.uint16)
            if scene == "c":
                qa[:, 1:] = 0b1000   # cloud over most of the scene
            return qa

        items = [dict(properties=dict(datetime=f"2026-0{m}-01T00:00:00Z"),
                      assets=dict(lwir11=dict(href=f"{s}/lwir11"), qa_pixel=dict(href=f"{s}/qa")))
                 for s, m in (("a", 2), ("c", 1), ("b", 7))]
        logs = []
        with mock.patch.object(context, "_search", return_value=items), \
                mock.patch.object(context, "_token", return_value="tok"), \
                mock.patch.object(context, "_warp", side_effect=warp):
            anom, meta = context.heat(*SP, ("EPSG:32723", None, self.W, self.H, (0, 0)), built_mask=built,
                                      log=logs.append, workers=2)
        self.assertEqual(meta, dict(scenes=2, dates=["2026-02-01", "2026-07-01"]))
        np.testing.assert_allclose(anom, pattern - np.median(pattern[built]), atol=1e-3)
        self.assertEqual(logs, ["landsat: 2 clear scenes (2026-02-01 to 2026-07-01)"])

    def test_no_clear_scene(self):
        with mock.patch.object(context, "_search", return_value=[]), \
                mock.patch.object(context, "_token", return_value="tok"):
            anom, meta = context.heat(*SP, ("EPSG:32723", None, 4, 4, (0, 0)), log=lambda *_: None)
        self.assertIsNone(anom)
        self.assertEqual(meta["scenes"], 0)


class AreaContext(unittest.TestCase):
    """context.context on fake rasters: the heat percentile and the low-ground share of built cells in the circle."""
    R = 500

    def run_context(self, built_fn, anom_fn, hand_fn):
        def fake_built(lat, lon, g):
            return built_fn(g)

        def fake_heat(lat, lon, g, built_mask=None, log=print):
            return anom_fn(g), dict(scenes=3)

        def fake_low(lat, lon, g, log=print):
            log("dem: HAND computed")
            return hand_fn(g), np.zeros((g[3], g[2]), bool)
        logs = []
        with mock.patch.object(context, "built", side_effect=fake_built), \
                mock.patch.object(context, "heat", side_effect=fake_heat), \
                mock.patch.object(context, "low_ground", side_effect=fake_low):
            res, arrays = context.context(*SP, self.R, out=None, log=logs.append)
        return res, arrays, logs

    def test_grid_and_circle(self):
        crs, tr, w, h, (cx, cy) = context._grid(*SP, 5000)
        self.assertEqual(crs, "EPSG:32723")   # UTM 23 south
        self.assertEqual((w, h), (333, 333))
        self.assertTrue(0 <= cx - 5000 / context.RES < 1 and 0 <= cy - 5000 / context.RES < 1)
        res, arrays, _ = self.run_context(lambda g: np.ones((g[3], g[2]), bool), lambda g: np.zeros((g[3], g[2])),
                                          lambda g: np.full((g[3], g[2]), 10.0))
        n = arrays["circle"].sum()
        self.assertAlmostEqual(n, math.pi * (self.R / context.RES) ** 2, delta=0.03 * n)
        self.assertEqual(res["built_cells"], n)

    def test_hot_circle_on_low_ground(self):
        def circle(g):
            _, _, w, h, (cx, cy) = g
            yy, xx = np.mgrid[0:h, 0:w]
            return (xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2 <= (self.R / context.RES) ** 2

        def hand(g):   # low ground on the circle's northern half (rows above the centre)
            a = np.full((g[3], g[2]), 12.0)
            a[:int(g[4][1])] = 2.0
            return a
        res, arrays, logs = self.run_context(lambda g: np.ones((g[3], g[2]), bool),
                                             lambda g: np.where(circle(g), 2.0, 0.0), hand)
        c = arrays["circle"]
        n, total = c.sum(), c.size
        self.assertEqual(res["heat_anom_built_c"], 2.0)
        self.assertEqual(res["heat_percentile"], round((total - n) / total * 100))
        self.assertEqual(res["heat_level"], "warmer than its surroundings")
        share = float(np.mean(arrays["hand"][c] < context.LOW_HAND_M))
        self.assertAlmostEqual(share, 0.5, delta=0.03)
        self.assertEqual(res["low_ground_built_share"], round(share, 3))
        self.assertEqual(res["low_ground_level"], "high")
        self.assertEqual(len(res["summary"]), 2)
        self.assertEqual(logs, ["dem: HAND computed"])

    def test_cool_circle_off_low_ground(self):
        res, _, _ = self.run_context(lambda g: np.ones((g[3], g[2]), bool),
                                     lambda g: np.where(np.arange(g[2])[None, :] < g[4][0] - 30, 3.0, -1.0).repeat(g[3], 0),
                                     lambda g: np.full((g[3], g[2]), 20.0))
        self.assertEqual(res["heat_level"], "cooler than its surroundings")
        self.assertEqual(res["low_ground_built_share"], 0.0)
        self.assertEqual(res["low_ground_level"], "low")

    def test_nothing_built_in_the_circle(self):
        res, _, _ = self.run_context(lambda g: np.zeros((g[3], g[2]), bool), lambda g: np.zeros((g[3], g[2])),
                                     lambda g: np.zeros((g[3], g[2])))
        self.assertEqual(res["built_cells"], 0)
        for k in ("heat_anom_built_c", "low_ground_built_share"):
            self.assertNotIn(k, res)
        self.assertEqual(res["summary"], [])

    def test_bh_reference_levels(self):
        lo, mid, hi = context.BH_REF["low_ground_built_share"]
        self.assertEqual([context._pct(v, (lo, mid, hi)) for v in (0.0, lo, mid, hi, 1.0)],
                         ["low", "below average", "above average", "high", "high"])


if __name__ == "__main__":
    unittest.main()
