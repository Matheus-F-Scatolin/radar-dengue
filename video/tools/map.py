"""The end of part 1: the rendered top-down view crossfades into the real aerial image of the demo's bundled example,
which keeps zooming out to the whole 1.1 km, with the 500 m ring and the pool pins drawn the way the demo draws them.
It is the second half of one move: the frame width follows mapLnW in src/sim.h, and the last part of the camera's turn
(mapTurn) is done here by turning the image. The pool stays in the frame all the way. Once the ring is drawn, everything
outside it goes dark, the way a scan reads.
Usage: map.py SRC_DIR CARDS_DIR OUT_DIR
  SRC_DIR/src_%04d.png   the engine's frames 1920..1949 (the last second of the lift-off)
  CARDS_DIR              question.png, answer.png and attrib.png, the transparent overlays from cards.py
  OUT_DIR/map_%04d.png   engine frames 1920..2231 (film 67.5 s .. 77.9 s): the question, then the answer, "Agora você pode!" (round 8)
The pictures read: the ones committed in demo/shared/ (aerial.jpg, crops/18.jpg; Esri World Imagery) and, around the
square aerial image, Esri World Imagery zoom-18 tiles committed in video/assets/esri18/ (owner, 29 Nov 2026), so the
real map fills the frame through the whole turn (owner, round 8). Nothing is fetched here; a missing tile is an error.
The real pool gets a pin and nothing else."""
import sys, os, json, math, pathlib
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

src, cards, out = (pathlib.Path(p) for p in sys.argv[1:4]); out.mkdir(parents=True, exist_ok=True)
ROOT = pathlib.Path(__file__).resolve().parents[2]; SH = ROOT / "demo" / "shared"
W_, H_ = 1920, 1080; F0, F1 = 1920, 2232; T_UP = 61.0
IMG_M = 1119.5; MPP = IMG_M / 2048.0                      # the aerial image: 2048 px over 1119.5 m
PC = np.array([1041.4, 1841.5]); IC = np.array([1024.0, 1024.0])  # the real pool's water (aerial px); the centre of the image and of the ring
CROP0 = np.array([1004.41, 1804.15]); CROP_K = 0.2033     # crops/18.jpg in the aerial image: origin, aerial px per crop px (found by correlation)
BG = (10, 9, 8); WATER = (31, 138, 148)                   # the cards' black; the demo's --water

def ss(a, b, x): x = min(1.0, max(0.0, (x - a) / (b - a))); return x * x * (3 - 2 * x)
W0, W1, TAU, UE = 0.047, 1990.0, 1.0888, 8.5               # MAP_W0, MAP_W1, MAP_TAU, MAP_UE in src/sim.h
TURN = -2.41719                                           # dA in simUp (src/sim.h): the whole turn, radians, from the larvae view to north-up
def ln_w(u):  # mapLnW in src/sim.h
    P3 = lambda x: 1 - math.exp(-x) * (1 + x + x * x / 2); xe = UE / TAU; pe = 0.5 * xe * xe * math.exp(-xe) / TAU; u = min(max(u, 0.0), UE)
    return math.log(W0) + (math.log(W1) - math.log(W0)) * (P3(u / TAU) - pe * u ** 3 / (3 * UE * UE)) / (P3(xe) - pe * UE / 3)
def turn_left(u): return 1 - ss(0.6, 7.6, u)              # 1 - mapTurn(u)

def view(img, cx, cy, sc, th, res):
    """The W_ x H_ frame of img centred on (cx, cy) in img pixels, sc screen px per img px, turned th degrees counter-clockwise."""
    if abs(th) < 1e-3:
        hw, hh = W_ / 2 / sc, H_ / 2 / sc; return img.resize((W_, H_), res, box=(cx - hw, cy - hh, cx + hw, cy + hh))
    D = int(math.ceil(math.hypot(W_, H_) / 2)) * 2 + 4; hd = D / 2 / sc
    sq = img.resize((D, D), res, box=(cx - hd, cy - hd, cx + hd, cy + hd)).rotate(th, resample=Image.BICUBIC)
    x0, y0 = (D - W_) // 2, (D - H_) // 2; return sq.crop((x0, y0, x0 + W_, y0 + H_))

txt = (SH / "data.js").read_text(); demo = json.loads(txt[txt.index("{"): txt.rindex("}") + 1])
pools = [s for s in demo["sites"] if s.get("kind") == "pool"]
p18 = next(s for s in pools if s.get("crop", "").endswith("18.jpg")); q18 = np.array([p18["x"], p18["y"]]) * 2048
dmax = max(np.hypot(*(np.array([s["x"], s["y"]]) * 2048 - q18)) for s in pools)
for s in pools: d = np.hypot(*(np.array([s["x"], s["y"]]) * 2048 - q18)); s["_t"] = 4.15 if s is p18 else 5.3 + 2.1 * d / dmax

PAD = 2048; CV = 2048 + 2 * PAD   # the canvas, in aerial-image pixels, PAD of them on each side of the image
# Around the image: the zoom-18 tiles. The demo cut aerial.jpg from zoom-19 tiles: a square of 2 * HALF19 tile pixels from
# L19 (api/server.py aerial_square), shrunk to 2048 px. So an aerial pixel a sits at zoom-18 pixel (L19 + a * K19) / 2.
LAT, LON = demo["center"]["lat"], demo["center"]["lon"]
def gpx(lat, lon, z): n = 256 * 2 ** z; return (lon + 180) / 360 * n, (1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n
HALF19 = int((demo["radius_m"] + 60) / round(156543.03392 * math.cos(math.radians(LAT)) / 2 ** 19, 3)); K19 = 2 * HALF19 / 2048.0
gx, gy = gpx(LAT, LON, 19); L19 = np.array([math.floor(gx - HALF19), math.floor(gy - HALF19)], float)
TX, TY = range(99057, 99072), range(145794, 145804)        # the tiles that cover every frame of the move (about 2.1 x 1.4 km)
TD = ROOT / "video" / "assets" / "esri18"; mos = Image.new("RGB", (len(TX) * 256, len(TY) * 256))
for x in TX:
    for y in TY: mos.paste(Image.open(TD / f"{x}_{y}.jpg").convert("RGB"), ((x - TX[0]) * 256, (y - TY[0]) * 256))
k = K19 / 2; b0 = (L19 - PAD * K19) / 2 - np.array([TX[0], TY[0]]) * 256.0
aerial = mos.transform((CV, CV), Image.AFFINE, (k, 0, b0[0], 0, k, b0[1]), Image.BICUBIC, fillcolor=BG)
cov = Image.new("L", mos.size, 255).transform((CV, CV), Image.AFFINE, (k, 0, b0[0], 0, k, b0[1]), Image.BILINEAR, fillcolor=0)
# the sharper zoom-19 image on top, its edge feathered over 48 px into the tiles
_e = np.minimum(np.arange(2048), 2047 - np.arange(2048)) / 48.0; _m = np.clip(np.minimum.outer(_e, _e), 0, 1)
aerial.paste(Image.open(SH / "aerial.jpg").convert("RGB"), (PAD, PAD), Image.fromarray((_m * _m * (3 - 2 * _m) * 255).astype(np.uint8)))
CP = 1400; crop = Image.open(SH / "crops" / "18.jpg").convert("RGB"); cw = crop.size[0]
a = np.zeros((cw, cw), np.float32); k = np.minimum(np.arange(cw), cw - 1 - np.arange(cw)) / 36.0; a[:] = np.clip(np.minimum.outer(k, k), 0, 1)
cropP = Image.new("RGBA", (cw + 2 * CP,) * 2, (0, 0, 0, 0)); c4 = crop.convert("RGBA"); c4.putalpha(Image.fromarray((a * a * (3 - 2 * a) * 255).astype(np.uint8))); cropP.paste(c4, (CP, CP))
question = Image.open(cards / "question.png").convert("RGBA"); answer = Image.open(cards / "answer.png").convert("RGBA"); attrib = Image.open(cards / "attrib.png").convert("RGBA"); ab = attrib.getbbox(); attrib = attrib.crop(ab)   # the credit line alone; it sits in the image's corner
rng = np.random.default_rng(11)
# Past the tiles' edge (no frame should reach it) a blurred, dimmed copy of the image, never black bars.
_a = Image.open(SH / "aerial.jpg").convert("RGB").resize((W_, W_), Image.LANCZOS).crop((0, (W_ - H_) // 2, W_, (W_ + H_) // 2)).filter(ImageFilter.GaussianBlur(24))
fill = Image.blend(Image.new("RGB", (W_, H_), BG), _a, 0.62)
inside = cov
# Behind the question the map goes darker, and the ring and the pins fade out there, so nothing sits under the letters.
qb = question.getbbox(); plate = Image.new("L", (W_, H_), 0); ImageDraw.Draw(plate).rounded_rectangle((qb[0] - 70, qb[1] - 46, qb[2] + 70, qb[3] + 46), 80, fill=255); plate = plate.filter(ImageFilter.GaussianBlur(26))

ROT = float(os.environ.get("MAP_ROT", "1"))   # which way PIL's turn runs relative to the camera's; checked against the render at the crossfade
YY, XX = np.mgrid[0:H_, 0:W_].astype(np.float32)

def fade(im, k):
    if k >= 0.999: return im
    r = im.copy(); r.putalpha(im.getchannel("A").point(lambda v: int(v * k))); return r

import os
for fi in range(F0, F1, int(os.environ.get("MAP_STEP", "1"))):  # MAP_STEP=8 for a quick look
    u = fi / 30.0 - T_UP + 0.25 / 30.0; lw = ln_w(u); W = math.exp(lw)
    g = ss(math.log(40.0), math.log(W1), lw); c = PC - (PC - IC) * g * (W / W1)   # the pool's place on screen moves out to where it ends, never further
    w = W / MPP; sc = W_ / w; th = math.degrees(TURN * turn_left(u)) * ROT
    res = Image.BICUBIC if sc > 1 else Image.LANCZOS
    ct, st = math.cos(math.radians(th)), math.sin(math.radians(th))
    def to1(p, c=c, sc=sc, ct=ct, st=st): dx, dy = (p[0] - c[0]) * sc, (p[1] - c[1]) * sc; return (W_ / 2 + dx * ct + dy * st, H_ / 2 - dx * st + dy * ct)
    real = view(aerial, c[0] + PAD, c[1] + PAD, sc, th, res)
    if math.hypot(W_, H_) / 2 / sc > 1300:
        real = Image.composite(real, fill, view(inside, c[0] + PAD, c[1] + PAD, sc, th, Image.BILINEAR))
    ka = 1 - ss(90.0, 160.0, W)
    if ka > 0:  # close in, the demo's own crop of this pool is five times sharper than the aerial image
        cc = (c - CROP0) / CROP_K + CP; ov_ = fade(view(cropP, cc[0], cc[1], sc * CROP_K, th, Image.BICUBIC), ka); real.paste(ov_, (0, 0), ov_)
    mix = ss(math.log(20.0), math.log(65.0), lw); frame = real
    if mix < 1: frame = Image.blend(Image.open(src / f"src_{fi:04d}.png").convert("RGB"), real, mix)
    # the scan: once the ring is closed the world outside it goes dark; for the question the inside dims a little too
    sk, sq = ss(6.9, 7.9, u), ss(8.15, 8.85, u)
    if sk > 0 or sq > 0:
        icx, icy = to1(IC); r = 500.0 / MPP * sc; dd = np.hypot(XX - icx, YY - icy); outM = np.clip((dd - r + 18) / 60.0, 0, 1)
        b = (1 - 0.42 * sq) * (1 - outM) + (1 - 0.72 * sk) * (1 - 0.30 * sq) * outM
        if sk > 0: frame = Image.composite(frame.filter(ImageFilter.GaussianBlur(9 * sk)), frame, Image.fromarray((outM * 255).astype(np.uint8)))   # ... and out of focus
        x = np.asarray(frame, np.float32); frame = Image.fromarray(np.clip(x * b[..., None] + np.array(BG, np.float32) * (1 - b[..., None]) + 0.5, 0, 255).astype(np.uint8))
    # ---- the ring and the pins, drawn at twice the size and scaled down
    S = 2; ov = Image.new("RGBA", (W_ * S, H_ * S), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    to = lambda p: tuple(v * S for v in to1(p))
    sweep = ss(5.5, 7.1, u)
    if sweep > 0:
        cx, cy = to(IC); r = 500.0 / MPP * sc * S; n = 138
        for i in range(n):
            a0 = -90 - th + 360.0 * i / n; a1 = a0 + 360.0 / n * 0.55
            if (i + 0.5) / n > sweep: break
            d.arc((cx - r, cy - r, cx + r, cy + r), a0, a1, fill=(255, 255, 255, 235), width=3 * S)
    for s in pools:
        v = u - s["_t"]
        if v <= 0: continue
        px, py = to((s["x"] * 2048, s["y"] * 2048))
        if not (-40 < px < W_ * S + 40 and -40 < py < H_ * S + 40): continue
        g = (ss(0, 0.22, v) * (1 + 0.25 * math.sin(math.pi * min(v / 0.35, 1.0)))) * S
        if v < 1.0: rr = (8 + 20 * v) * S; d.ellipse((px - rr, py - rr, px + rr, py + rr), outline=(255, 255, 255, int(230 * (1 - v) ** 1.5)), width=int(2.5 * S))
        ro = 11.5 * g; d.ellipse((px - ro - S, py - ro + S, px + ro + S, py + ro + 3 * S), fill=(0, 0, 0, 70))
        if s.get("priority", 1) == 2: d.ellipse((px - ro, py - ro, px + ro, py + ro), fill=WATER + (255,)); ri = 6.5 * g; d.ellipse((px - ri, py - ri, px + ri, py + ri), fill=(255, 255, 255, 255))
        else: d.ellipse((px - ro, py - ro, px + ro, py + ro), fill=(255, 255, 255, 255)); ri = 8.5 * g; d.ellipse((px - ri, py - ri, px + ri, py + ri), fill=WATER + (255,))
    q = ss(8.3, 8.9, u); ov = ov.resize((W_, H_), Image.LANCZOS); frame = frame.convert("RGBA")
    if q > 0:
        pm = plate.point(lambda v: int(v * q)); frame = Image.composite(Image.blend(frame, Image.new("RGBA", (W_, H_), BG + (255,)), 0.55), frame, pm)
        ov.putalpha(Image.fromarray((np.asarray(ov.getchannel("A"), np.float32) * (1 - np.asarray(pm, np.float32) / 255.0)).astype(np.uint8)))
    frame.alpha_composite(fade(ov, 1 - 0.5 * ss(8.15, 8.85, u)))
    if mix > 0: frame.alpha_composite(fade(attrib, mix), (ab[0], ab[1]))
    qo, an = ss(10.5, 10.75, u), ss(10.8, 11.1, u)   # the question goes (film 75.0 s), then the answer comes; one after the other, never over each other
    if q * (1 - qo) > 0: frame.alpha_composite(fade(question, q * (1 - qo)))
    if an > 0: frame.alpha_composite(fade(answer, an))
    x = np.asarray(frame.convert("RGB"), np.float32); x += rng.standard_normal((H_, W_, 1)).astype(np.float32) * 1.3   # the faint luma grain the rendered frames carry
    Image.fromarray(np.clip(x + 0.5, 0, 255).astype(np.uint8)).save(out / f"map_{fi:04d}.png", compress_level=1)
print("map: frames %d..%d" % (F0, F1 - 1))
