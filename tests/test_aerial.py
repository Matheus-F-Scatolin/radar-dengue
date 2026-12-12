"""The aerial square and its pins line up: no resize distortion in aerial.jpg.

Run with the rest: .venv/bin/python -m unittest discover -s tests -t .
No network: the mosaics are fake (zeros the size scan.mosaic would return for the same tile range).
"""
import sys
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "api"))
import server  # noqa: E402
from server import AERIAL_PX, aerial_crop, aerial_square, scanner, site_xy, write_aerial  # noqa: E402

# The reported scan (Pinheiros, São Paulo), a far-south and a near-equator point; zoom 19 and 18.
POINTS = [(-23.561, -46.656), (-30.03, -51.23), (-3.73, -38.52)]


def fake_mosaic(lat, lon, r, z):
    """What scan.mosaic returns, with black pixels: (im, ox, oy, mpp)."""
    tx0, ty0, tx1, ty1 = scanner.tile_range(lat, lon, r, z)
    im = np.zeros(((ty1 - ty0 + 1) * 256, (tx1 - tx0 + 1) * 256, 3), np.uint8)
    mpp = round(156543.03392 * np.cos(np.radians(lat)) / 2 ** z, 3)
    return im, tx0 * 256, ty0 * 256, mpp


def scales(im, sq):
    """AERIAL_PX over the crop's width and height: the factors write_aerial resizes by on each axis."""
    crop = aerial_crop(im, sq)
    return AERIAL_PX / crop.shape[1], AERIAL_PX / crop.shape[0]


class AerialSquare(unittest.TestCase):
    def test_square_inside_mosaic_and_scale_equal(self):
        for lat, lon in POINTS:
            for z in (19, 18):
                for r in (500, 300):
                    with self.subTest(lat=lat, lon=lon, z=z, r=r):
                        im, ox, oy, mpp = fake_mosaic(lat, lon, r, z)
                        sq = aerial_square(im, ox, oy, z, mpp, lat, lon, r)
                        side = 2 * sq["half"]
                        h, w = im.shape[:2]
                        self.assertGreaterEqual(sq["x0"], 0)
                        self.assertGreaterEqual(sq["y0"], 0)
                        self.assertLessEqual(sq["x0"] + side, w, "square runs past the mosaic on the east")
                        self.assertLessEqual(sq["y0"] + side, h, "square runs past the mosaic on the south")
                        sx, sy = scales(im, sq)
                        self.assertEqual(sx, sy)
                        self.assertEqual(aerial_crop(im, sq).shape[:2], (side, side))

    def test_crop_stays_square_when_mosaic_is_short(self):
        # A mosaic cut 70 px short on the east and south, as the 40 m margin was: still no stretch.
        lat, lon, z, r = -23.561, -46.656, 19, 500
        im, ox, oy, mpp = fake_mosaic(lat, lon, r, z)
        sq = aerial_square(im, ox, oy, z, mpp, lat, lon, r)
        short = im[:sq["y0"] + 2 * sq["half"] - 63, :sq["x0"] + 2 * sq["half"] - 69]
        sx, sy = scales(short, sq)
        self.assertEqual(sx, sy)
        self.assertEqual(aerial_crop(short, sq).shape[:2], (2 * sq["half"],) * 2)

    def test_pins_land_on_their_pixels(self):
        # Dots drawn in the mosaic at places near each edge of the scan circle are found in aerial.jpg where the
        # demo JSON's x, y put the pins.
        lat, lon, z, r = -23.561, -46.656, 19, 500
        im, ox, oy, mpp = fake_mosaic(lat, lon, r, z)
        sq = aerial_square(im, ox, oy, z, mpp, lat, lon, r)
        d = 0.0045   # about 500 m of latitude
        places = [(lat, lon + d / np.cos(np.radians(lat))), (lat - d, lon), (lat, lon - d / np.cos(np.radians(lat))),
                  (lat + d, lon), (lat - 0.7 * d, lon + 0.7 * d / np.cos(np.radians(lat)))]
        for plat, plon in places:
            gx, gy = scanner.global_px(plat, plon, z)
            cv2.circle(im, (int(gx - ox), int(gy - oy)), 4, (255, 255, 255), -1)
        with tempfile.TemporaryDirectory() as tmp:
            write_aerial(Path(tmp), im, sq)
            out = cv2.imread(str(Path(tmp) / "aerial.jpg"), cv2.IMREAD_GRAYSCALE)
        self.assertEqual(out.shape, (AERIAL_PX, AERIAL_PX))
        for plat, plon in places:
            x, y = site_xy(plat, plon, sq)
            px, py = x * AERIAL_PX, y * AERIAL_PX
            x0, y0 = int(px) - 30, int(py) - 30
            win = out[y0:y0 + 60, x0:x0 + 60] > 128
            ys, xs = np.nonzero(win)
            self.assertTrue(len(xs), f"no dot near the pin at {plat}, {plon}")
            self.assertLess(abs(x0 + xs.mean() + 0.5 - px), 1.0)
            self.assertLess(abs(y0 + ys.mean() + 0.5 - py), 1.0)


if __name__ == "__main__":
    unittest.main()
