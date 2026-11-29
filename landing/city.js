// Prototype 7 ("A tampa"): the neighbourhood around the tank. A procedural, dense Brazilian urban neighbourhood at
// late afternoon: irregular street grids per district, lots built to the front, flat concrete roofs (lajes) with
// parapets and blue water tanks, some pitched roofs, backyards, trees, a park with a pond, taller buildings
// farther out. It also places the "places to check" (sites) and a wandering flight path for the mosquito.
//
// buildCity({ quality, seed, patchMaterial }) -> { group, sites, flightPath, groundY }
// Units are metres, y up. The tank (tampa.glb) stands at the origin on the hero house's roof, roof top at y = 0.
// Everything is deterministic for a seed. No network textures: a few small canvas textures are drawn here.
import * as THREE from "three";
import { mergeGeometries, mergeVertices } from "three/addons/utils/BufferGeometryUtils.js";

const GROUND_Y = -6.2;           // street level: the hero house has two storeys
const CURB = 0.15;               // sidewalks and lots stand this much above the street
const BASE = GROUND_Y + CURB;
const STOREY = 3.0;
const SW = 2.6;                  // sidewalk width
const HERO = { x0: -5, x1: 4, z0: -4.5, z1: 8.5 };   // hero house footprint (roof), street on +Z
const CLEAR = [{ x: -30, z: 40, r: 9, top: 1.2 }];   // keep the street-level camera spot free

/* ---------- small helpers ---------- */
function makeRand(seed) {
  let a = (Math.imul(seed | 0, 0x9e3779b1) ^ 0x5bd1e995) >>> 0;
  const r = () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  r.range = (lo, hi) => lo + (hi - lo) * r();
  r.int = (lo, hi) => lo + Math.floor((hi - lo + 1) * r());
  r.pick = (arr) => arr[Math.floor(r() * arr.length)];
  r.chance = (p) => r() < p;
  r.wpick = (items) => {
    let s = 0;
    for (const it of items) s += it[0];
    let x = r() * s;
    for (const it of items) if ((x -= it[0]) <= 0) return it[1];
    return items[items.length - 1][1];
  };
  return r;
}
const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
const sstep = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
const lin = (hex) => { const c = new THREE.Color(hex); return [c.r, c.g, c.b]; };   // sRGB hex -> linear rgb
const scl = (c, k) => [c[0] * k, c[1] * k, c[2] * k];
const vary = (R, c, amt) => { const k = 1 + R.range(-amt, amt); return [c[0] * k * (1 + R.range(-0.04, 0.04)), c[1] * k, c[2] * k * (1 + R.range(-0.04, 0.04))]; };
const hash3 = (x, y, z) => { const s = Math.sin(x * 12.9898 + y * 78.233 + z * 37.719) * 43758.5453; return (s - Math.floor(s)) * 2 - 1; };

/* ---------- palettes (sRGB) ---------- */
const P = {
  paint: [[10, "#e6dcc4"], [7, "#eed59a"], [6, "#e2ad90"], [4, "#bcd6bb"], [4, "#b0c8dc"], [9, "#ecebe5"], [5, "#b4b0a8"],
    [3, "#e6bcb8"], [2, "#ccbcd6"], [3, "#dcae68"], [2, "#c07a5a"], [2, "#93bf9c"], [3, "#f0c8a0"], [1, "#8fb0c8"]],
  tower: [[6, "#e8e4dc"], [4, "#d8cdb8"], [3, "#b9b6b0"], [2, "#c9a98a"], [2, "#a8b8c4"], [1, "#d8b8a0"]],
  reboco: ["#a7a39b", "#9b978f", "#b0aca3"],
  laje: [[8, "#6f6a64"], [7, "#625e59"], [6, "#7c776f"], [4, "#57534f"], [2, "#8a7f72"], [1, "#8a4f40"], [1, "#a9a69f"]],
  fibre: ["#8d8e88", "#7c7e78", "#9a9a92", "#6f726b"],
  tile: ["#a8583c", "#b46640", "#94503a", "#b8704a"],
  yard: [[40, "#8a867e"], [22, "#76583f"], [18, "#5e6a3c"], [10, "#7c7848"], [6, "#9a7058"], [4, "#a19c92"]],
};
const C = {};
function initColours() {
  if (C.ready) return;
  const conv = (list) => list.map((e) => (Array.isArray(e) ? [e[0], lin(e[1])] : lin(e)));
  for (const k of Object.keys(P)) C[k] = conv(P[k]);
  Object.assign(C, {
    brick: lin("#ffffff"), asphalt: lin("#2c2c2e"), sidewalk: lin("#9b968d"), curb: lin("#b4afa6"),
    earth: lin("#6d5640"), grass: lin("#56663a"), parkGrass: lin("#4f6334"), path: lin("#b3a994"),
    poly: [0.045, 0.2, 0.52], polyFade: [0.07, 0.25, 0.56], fibreTank: lin("#8b8a84"),
    rust: lin("#7a3a1c"), rebar: lin("#5a3020"), concrete: lin("#9d9993"), tarp: lin("#1f62c8"),
    stone: lin("#d6cfbf"), pool: [0.03, 0.42, 0.5], pondWater: [0.025, 0.06, 0.045], tankWater: [0.008, 0.02, 0.026],
    solar: lin("#1d2533"), frame: lin("#c9c9c4"), dark: lin("#2a2724"), white: lin("#f2f0ea"), line: lin("#e8e4da"),
    ready: true,
  });
}

/* ---------- geometry builder: indexed quads straight into typed arrays ---------- */
class Geo {
  constructor() { this.nv = 0; this.ni = 0; this.vc = 0; this.ic = 0; this.grow(4096, 6144); }
  grow(vc, ic) {
    const cp = (o, n, T) => { const a = new T(n); if (o) a.set(o); return a; };
    if (vc > this.vc) {
      this.pos = cp(this.pos, vc * 3, Float32Array);
      this.nrm = cp(this.nrm, vc * 3, Int8Array);
      this.col = cp(this.col, vc * 3, Uint8ClampedArray);
      this.uv = cp(this.uv, vc * 2, Float32Array);
      this.vc = vc;
    }
    if (ic > this.ic) { this.idx = cp(this.idx, ic, Uint32Array); this.ic = ic; }
  }
  need(v, i) {
    if (this.nv + v > this.vc || this.ni + i > this.ic)
      this.grow(Math.max(this.vc * 2, this.nv + v), Math.max(this.ic * 2, this.ni + i));
  }
  vert(x, y, z, nx, ny, nz, c, k, u, v) {
    const i = this.nv++, j = i * 3;
    const p = this.pos, n = this.nrm, cc = this.col;
    p[j] = x; p[j + 1] = y; p[j + 2] = z;
    n[j] = Math.round(nx * 127); n[j + 1] = Math.round(ny * 127); n[j + 2] = Math.round(nz * 127);
    cc[j] = c[0] * k * 255; cc[j + 1] = c[1] * k * 255; cc[j + 2] = c[2] * k * 255;
    this.uv[i * 2] = u; this.uv[i * 2 + 1] = v;
    return i;
  }
  // corners 0..3 in order around the quad; uv (u0,v0) (u1,v0) (u1,v1) (u0,v1); k0 shades 0-1, k1 shades 2-3
  quad(x0, y0, z0, x1, y1, z1, x2, y2, z2, x3, y3, z3, nx, ny, nz, c, k0, k1, u0, v0, u1, v1) {
    this.need(4, 6);
    const a = this.vert(x0, y0, z0, nx, ny, nz, c, k0, u0, v0), b = this.vert(x1, y1, z1, nx, ny, nz, c, k0, u1, v0);
    const d = this.vert(x2, y2, z2, nx, ny, nz, c, k1, u1, v1), e = this.vert(x3, y3, z3, nx, ny, nz, c, k1, u0, v1);
    // orientation from the diagonals (robust when one triangle is degenerate)
    const ax = x2 - x0, ay = y2 - y0, az = z2 - z0, bx = x3 - x1, by = y3 - y1, bz = z3 - z1;
    const s = (ay * bz - az * by) * nx + (az * bx - ax * bz) * ny + (ax * by - ay * bx) * nz;
    const I = this.idx; let n = this.ni;
    if (s >= 0) { I[n++] = a; I[n++] = b; I[n++] = d; I[n++] = a; I[n++] = d; I[n++] = e; }
    else { I[n++] = a; I[n++] = d; I[n++] = b; I[n++] = a; I[n++] = e; I[n++] = d; }
    this.ni = n;
  }
  // convex polygon [[x,z],...] at height y facing up
  poly(pts, y, c, k = 1) {
    const n = pts.length;
    this.need(n, (n - 2) * 3);
    const i0 = this.nv;
    for (const p of pts) this.vert(p[0], y, p[1], 0, 1, 0, c, k, 0.5, 0.5);
    const sgn = polyArea(pts) >= 0;
    const I = this.idx;
    for (let i = 1; i < n - 1; i++) {
      // facing up means counter-clockwise seen from +y, i.e. negative signed area in (x, z)
      if (sgn) { I[this.ni++] = i0; I[this.ni++] = i0 + i + 1; I[this.ni++] = i0 + i; }
      else { I[this.ni++] = i0; I[this.ni++] = i0 + i; I[this.ni++] = i0 + i + 1; }
    }
  }
  mesh(mat, cast = true) {
    if (!this.nv) return null;
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(this.pos.slice(0, this.nv * 3), 3));
    g.setAttribute("normal", new THREE.BufferAttribute(this.nrm.slice(0, this.nv * 3), 3, true));
    g.setAttribute("color", new THREE.BufferAttribute(this.col.slice(0, this.nv * 3), 3, true));
    g.setAttribute("uv", new THREE.BufferAttribute(this.uv.slice(0, this.nv * 2), 2));
    g.setIndex(new THREE.BufferAttribute(this.nv < 65536 ? new Uint16Array(this.idx.subarray(0, this.ni)) : this.idx.slice(0, this.ni), 1));
    g.computeBoundingSphere();
    const m = new THREE.Mesh(g, mat);
    m.castShadow = cast;
    m.receiveShadow = true;
    return m;
  }
}

// vertical quad from a to b (xz), bottom y0, tops ya (at a) and yb (at b); normal away from (cx, cz)
function wall(g, ax, az, bx, bz, y0, ya, yb, cx, cz, c, kb, kt, u0, u1, v0, v1, inward = false) {
  let nx = bz - az, nz = ax - bx;
  const l = Math.hypot(nx, nz) || 1;
  nx /= l; nz /= l;
  if ((((ax + bx) / 2 - cx) * nx + ((az + bz) / 2 - cz) * nz < 0) !== inward) { nx = -nx; nz = -nz; }
  g.quad(ax, y0, az, bx, y0, bz, bx, yb, bz, ax, ya, az, nx, 0, nz, c, kb, kt, u0, v0, u1, v1);
}
// planar quad with any slope; normal computed, pointing up (or down)
function slab(g, p, c, k, u0, v0, u1, v1, down = false) {
  const ax = p[6] - p[0], ay = p[7] - p[1], az = p[8] - p[2], bx = p[9] - p[3], by = p[10] - p[4], bz = p[11] - p[5];
  let nx = ay * bz - az * by, ny = az * bx - ax * bz, nz = ax * by - ay * bx;
  const l = Math.hypot(nx, ny, nz) || 1;
  nx /= l; ny /= l; nz /= l;
  if ((ny < 0) !== down) { nx = -nx; ny = -ny; nz = -nz; }
  g.quad(p[0], p[1], p[2], p[3], p[4], p[5], p[6], p[7], p[8], p[9], p[10], p[11], nx, ny, nz, c, k, k, u0, v0, u1, v1);
}
function polyArea(pts) {
  let s = 0;
  for (let i = 0; i < pts.length; i++) { const p = pts[i], q = pts[(i + 1) % pts.length]; s += p[0] * q[1] - q[0] * p[1]; }
  return s / 2;
}
function clipPoly(poly, nx, nz, d) {   // keep n.p >= d
  const out = [];
  for (let i = 0; i < poly.length; i++) {
    const p = poly[i], q = poly[(i + 1) % poly.length];
    const dp = nx * p[0] + nz * p[1] - d, dq = nx * q[0] + nz * q[1] - d;
    if (dp >= 0) out.push(p);
    if ((dp >= 0) !== (dq >= 0)) { const t = dp / (dp - dq); out.push([p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t]); }
  }
  return out;
}
function centroid(pts) { let x = 0, z = 0; for (const p of pts) { x += p[0]; z += p[1]; } return [x / pts.length, z / pts.length]; }
function insetPoly(poly, d) {
  const [cx, cz] = centroid(poly);
  let out = poly;
  for (let i = 0; i < poly.length && out.length >= 3; i++) {
    const p = poly[i], q = poly[(i + 1) % poly.length];
    let nx = q[1] - p[1], nz = p[0] - q[0];
    const l = Math.hypot(nx, nz);
    if (l < 1e-6) continue;
    nx /= l; nz /= l;
    if ((cx - p[0]) * nx + (cz - p[1]) * nz < 0) { nx = -nx; nz = -nz; }
    out = clipPoly(out, nx, nz, nx * p[0] + nz * p[1] + d);
  }
  return out;
}
// half-planes of a convex polygon, for point tests
function halfPlanes(poly) {
  const [cx, cz] = centroid(poly), hp = [];
  for (let i = 0; i < poly.length; i++) {
    const p = poly[i], q = poly[(i + 1) % poly.length];
    let nx = q[1] - p[1], nz = p[0] - q[0];
    const l = Math.hypot(nx, nz);
    if (l < 1e-6) continue;
    nx /= l; nz /= l;
    if ((cx - p[0]) * nx + (cz - p[1]) * nz < 0) { nx = -nx; nz = -nz; }
    hp.push([nx, nz, nx * p[0] + nz * p[1]]);
  }
  return hp;
}
const inHP = (hp, x, z, m = 0) => hp.every((h) => h[0] * x + h[1] * z >= h[2] + m);

// lot frame: front-edge midpoint (x, z), outward normal f, along-street s. a runs along s, b is depth from the front
const FX = (L, a, b) => L.x + L.sx * a - L.fx * b;
const FZ = (L, a, b) => L.z + L.sz * a - L.fz * b;

/* ---------- canvas textures ---------- */
function canvasTexture(w, h, draw) {
  const cv = document.createElement("canvas");
  cv.width = w; cv.height = h;
  draw(cv.getContext("2d"), w, h);
  const t = new THREE.CanvasTexture(cv);
  t.colorSpace = THREE.SRGBColorSpace;
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.anisotropy = 8;
  return t;
}
function grime(g, R, x0, y0, w, h, n, alpha, rgb = "40,34,28") {
  for (let i = 0; i < n; i++) {
    g.fillStyle = `rgba(${rgb},${R.range(0.2, 1) * alpha})`;
    g.beginPath();
    g.ellipse(x0 + R() * w, y0 + R() * h, R.range(2, 22), R.range(2, 16), R() * 3, 0, 6.3);
    g.fill();
  }
}
function streaks(g, R, x0, y0, w, h, n, alpha) {
  for (let i = 0; i < n; i++) {
    const x = x0 + R() * w, y = y0 + R() * h * 0.7, l = R.range(20, 140), ww = R.range(2, 10);
    const gr = g.createLinearGradient(0, y, 0, y + l);
    gr.addColorStop(0, `rgba(45,38,30,${alpha * R.range(0.4, 1)})`);
    gr.addColorStop(1, "rgba(45,38,30,0)");
    g.fillStyle = gr;
    g.fillRect(x, y, ww, l);
  }
}
// Wall atlas, 4 bays of 3 x 3 m across; bands top to bottom: upper floor (A), ground floor (B), blank (C).
const BAND = { A: [2 / 3 + 0.006, 1 - 0.006], B: [1 / 3 + 0.006, 2 / 3 - 0.006], C: [0.006, 1 / 3 - 0.006] };
function wallAtlas(brick) {
  const R = makeRand(brick ? 11 : 7);
  return canvasTexture(1024, 768, (g, W, H) => {
    const s = 256 / 3;
    if (brick) {
      g.fillStyle = "#a99c8c";
      g.fillRect(0, 0, W, H);
      const bh = 0.095 * s, bl = 0.2 * s;
      let row = 0;
      for (let y = 0; y < H; y += bh, row++) {
        for (let x = -(row % 2) * bl * 0.5; x < W; x += bl) {
          g.fillStyle = `hsl(${R.range(10, 22) | 0},${R.range(36, 54) | 0}%,${R.range(37, 51) | 0}%)`;
          g.fillRect(x + 1.2, y + 1.2, bl - 2.2, bh - 1.8);
        }
      }
      grime(g, R, 0, 0, W, H, 700, 0.07);
    } else {
      g.fillStyle = "#f3f0ea";
      g.fillRect(0, 0, W, H);
      grime(g, R, 0, 0, W, H, 1400, 0.045);
      streaks(g, R, 0, 0, W, H, 140, 0.08);
    }
    for (let bay = 0; bay < 4; bay++) {
      for (const band of [0, 1]) {
        g.save();
        g.translate(bay * 256, band * 256);
        g.scale(s, s);
        if (brick) { g.fillStyle = "#97938c"; g.fillRect(0, 0, 3, 0.24); }       // concrete beam at the slab
        else { g.fillStyle = "rgba(60,50,40,0.18)"; g.fillRect(0, 0, 3, 0.05); }
        if (band === 0) upperBay(g, bay, brick, R); else groundBay(g, bay, brick, R);
        g.restore();
      }
    }
    // blank band: dirt splashed at the foot of the wall
    const gr = g.createLinearGradient(0, H - 70, 0, H);
    gr.addColorStop(0, "rgba(50,40,30,0)");
    gr.addColorStop(1, "rgba(50,40,30,0.35)");
    g.fillStyle = gr;
    g.fillRect(0, H - 70, W, 70);
  });
}
function glass(g, x, y, w, h) {
  const gr = g.createLinearGradient(x, y, x + w * 0.6, y + h);
  gr.addColorStop(0, "#66727d");
  gr.addColorStop(0.45, "#2c343c");
  gr.addColorStop(1, "#161a1f");
  g.fillStyle = gr;
  g.fillRect(x, y, w, h);
}
function win(g, x, y, w, h, kind, brick) {
  g.fillStyle = brick ? "#8f8b85" : "#dcd8d0";
  g.fillRect(x - 0.07, y + h, w + 0.14, 0.07);                         // sill
  if (brick) g.fillRect(x - 0.1, y - 0.14, w + 0.2, 0.14);             // lintel
  if (kind === "shutter") {
    g.fillStyle = "#d6d0c3";
    g.fillRect(x, y, w, h);
    g.fillStyle = "#aea796";
    for (let yy = y + 0.04; yy < y + h; yy += 0.055) g.fillRect(x, yy, w, 0.015);
  } else glass(g, x, y, w, h);
  g.strokeStyle = "#cbcbc5";
  g.lineWidth = 0.045;
  g.strokeRect(x, y, w, h);
  if (kind !== "small") { g.beginPath(); g.moveTo(x + w / 2, y); g.lineTo(x + w / 2, y + h); g.stroke(); }
  if (kind === "grille") {
    g.strokeStyle = "#262626";
    g.lineWidth = 0.022;
    for (let xx = x + 0.1; xx < x + w - 0.04; xx += 0.11) { g.beginPath(); g.moveTo(xx, y); g.lineTo(xx, y + h); g.stroke(); }
    g.beginPath(); g.moveTo(x, y + h * 0.5); g.lineTo(x + w, y + h * 0.5); g.stroke();
  }
}
function upperBay(g, bay, brick) {
  if (bay === 0) win(g, 0.75, 0.85, 1.5, 1.2, "grille", brick);
  else if (bay === 1) win(g, 0.8, 0.85, 1.4, 1.2, "shutter", brick);
  else if (bay === 2) {
    win(g, 1.25, 0.8, 0.6, 0.5, "small", brick);
    g.fillStyle = "#d9d9d4"; g.fillRect(0.3, 1.0, 0.7, 0.45);          // a split air conditioner
    g.fillStyle = "#9a9a96"; g.fillRect(0.34, 1.33, 0.62, 0.04);
  } else win(g, 0.45, 0.85, 2.1, 1.2, "plain", brick);
}
function groundBay(g, bay, brick) {
  if (bay === 0) {                                                       // garage gate
    g.fillStyle = "#56595d";
    g.fillRect(0.2, 0.7, 2.6, 2.3);
    g.fillStyle = "#6c7075";
    for (let y = 0.75; y < 3; y += 0.12) g.fillRect(0.2, y, 2.6, 0.04);
  } else if (bay === 1) {                                                // door and small window
    g.fillStyle = "#5e4330";
    g.fillRect(0.35, 0.9, 0.9, 2.1);
    g.fillStyle = "#4a3324";
    g.fillRect(0.45, 1.05, 0.7, 0.8);
    g.fillRect(0.45, 2.0, 0.7, 0.85);
    win(g, 1.75, 1.0, 0.9, 0.9, "grille", brick);
  } else if (bay === 2) win(g, 0.8, 0.85, 1.4, 1.15, "grille", brick);
  else {                                                                 // shop: roll-up steel door and a sign
    g.fillStyle = "#b6b9bc";
    g.fillRect(0.15, 0.5, 2.7, 2.5);
    g.fillStyle = "#8e9195";
    for (let y = 0.55; y < 3; y += 0.07) g.fillRect(0.15, y, 2.7, 0.018);
    g.fillStyle = ["#c8452e", "#e0b52a", "#2c62a8", "#3d8a4a"][Math.floor(Math.random() * 0) + 0];
    g.fillRect(0.1, 0.08, 2.8, 0.34);
    g.fillStyle = "rgba(255,255,255,0.75)";
    g.fillRect(0.4, 0.17, 1.6, 0.06);
    g.fillRect(0.4, 0.28, 1.1, 0.05);
  }
}
// Roof atlas, bands top to bottom: concrete laje, corrugated fibre-cement, clay tiles.
const RBAND = { laje: [2 / 3 + 0.01, 1 - 0.01], fibre: [1 / 3 + 0.01, 2 / 3 - 0.01], tile: [0.01, 1 / 3 - 0.01] };
function concrete(g, R, x0, y0, w, h) {
  g.fillStyle = "#dcdad5";
  g.fillRect(x0, y0, w, h);
  for (let i = 0; i < 34; i++) {                                         // big soft water stains
    const x = x0 + R() * w, y = y0 + R() * h, r = R.range(40, 170);
    const gr = g.createRadialGradient(x, y, 0, x, y, r);
    gr.addColorStop(0, `rgba(50,46,40,${R.range(0.04, 0.1)})`);
    gr.addColorStop(0.6, `rgba(50,46,40,${R.range(0.02, 0.05)})`);
    gr.addColorStop(1, "rgba(50,46,40,0)");
    g.fillStyle = gr;
    g.fillRect(x - r, y - r, 2 * r, 2 * r);
  }
  for (let i = 0; i < 9000; i++) {                                       // aggregate speckle
    const v = R() < 0.5 ? "30,28,25" : "255,252,245";
    g.fillStyle = `rgba(${v},${R.range(0.04, 0.14)})`;
    g.fillRect(x0 + R() * w, y0 + R() * h, R.range(0.8, 2.2), R.range(0.8, 2.2));
  }
  g.strokeStyle = "rgba(40,36,32,0.13)";
  g.lineWidth = 0.7;
  for (let i = 0; i < 6; i++) {                                          // hairline cracks
    let x = x0 + R() * w, y = y0 + R() * h, a = R() * 6.28;
    g.beginPath(); g.moveTo(x, y);
    for (let k = 0; k < 9; k++) { a += R.range(-0.5, 0.5); x += Math.cos(a) * 9; y += Math.sin(a) * 9; g.lineTo(x, y); }
    g.stroke();
  }
}
function roofAtlas() {
  const R = makeRand(5);
  return canvasTexture(512, 1536, (g) => {
    concrete(g, R, 0, 0, 512, 512);
    // corrugated fibre-cement: ribs vary along u (across the slope)
    const per = 512 / 11;
    for (let x = 0; x < 512; x++) {
      const v = 0.8 + 0.2 * Math.cos((2 * Math.PI * x) / per);
      const c = Math.round(205 * v);
      g.fillStyle = `rgb(${c},${c},${c - 4})`;
      g.fillRect(x, 512, 1, 512);
    }
    grime(g, R, 0, 512, 512, 512, 500, 0.08, "30,36,24");
    for (let i = 0; i < 40; i++) {                                       // lichen
      g.fillStyle = `rgba(${R() < 0.5 ? "70,80,50" : "150,130,70"},${R.range(0.1, 0.3)})`;
      g.beginPath(); g.ellipse(R() * 512, 512 + R() * 512, R.range(3, 14), R.range(3, 10), 0, 0, 6.3); g.fill();
    }
    // clay tiles: 12 columns x 10 rows
    const tw = 512 / 12, th = 512 / 10;
    for (let r = 0; r < 10; r++) {
      for (let c = 0; c < 12; c++) {
        const x = c * tw, y = 1024 + r * th, b = R.range(0.82, 1.0);
        const gr = g.createLinearGradient(x, 0, x + tw, 0);
        gr.addColorStop(0, `rgb(${150 * b | 0},${150 * b | 0},${150 * b | 0})`);
        gr.addColorStop(0.5, `rgb(${235 * b | 0},${235 * b | 0},${235 * b | 0})`);
        gr.addColorStop(1, `rgb(${150 * b | 0},${150 * b | 0},${150 * b | 0})`);
        g.fillStyle = gr;
        g.fillRect(x, y, tw, th);
        g.fillStyle = "rgba(20,15,10,0.45)";
        g.fillRect(x, y + th - 5, tw, 5);
      }
    }
    grime(g, R, 0, 1024, 512, 512, 300, 0.07);
  });
}
function heroTexture() {
  const R = makeRand(3);
  return canvasTexture(512, 512, (g) => concrete(g, R, 0, 0, 512, 512));
}

/* ---------- reusable instance geometries ---------- */
function latheGeo(profile, seg) {
  return new THREE.LatheGeometry(profile.map(([r, y]) => new THREE.Vector2(r, y)), seg);
}
// closed polyethylene tank with its lid, about r 0.72 at the top, 1.0 tall with the lid; three levels of detail
function tankGeo(level) {
  const prof = [
    [[0.62, 0], [0.76, 0.84], [0.0, 0.98]],
    [[0.55, 0], [0.70, 0.80], [0.79, 0.84], [0.79, 0.88], [0.45, 0.97], [0, 1.0]],
    [[0, 0], [0.54, 0], [0.57, 0.1], [0.6, 0.3], [0.63, 0.5], [0.67, 0.68], [0.7, 0.8], [0.785, 0.835], [0.79, 0.885],
      [0.62, 0.93], [0.42, 0.965], [0.16, 0.99], [0, 0.995]],
  ][level];
  return latheGeo(prof, [5, 9, 16][level]);
}
// an open tank: outer wall, lip, inner wall and floor
function openTankGeo() {
  return latheGeo([[0, 0], [0.54, 0], [0.6, 0.3], [0.67, 0.68], [0.7, 0.8], [0.785, 0.835], [0.79, 0.88], [0.74, 0.88],
    [0.69, 0.82], [0.66, 0.68], [0.52, 0.07], [0, 0.07]], 20);
}
function lidGeo() {
  return latheGeo([[0, 0.135], [0.3, 0.105], [0.62, 0.06], [0.81, 0.012], [0.815, -0.045], [0.79, -0.05], [0.79, 0], [0, 0.1]], 18);
}
// a tree crown of a few lumpy blobs, about unit radius; the bottom is flattened
function canopyGeo(detail, lumps) {
  const L = [[0, 0.05, 0, 0.82], [0.48, -0.12, 0.18, 0.62], [-0.4, -0.08, -0.3, 0.64], [-0.08, 0.26, 0.42, 0.58], [0.2, 0.3, -0.36, 0.55]];
  const parts = [];
  for (let n = 0; n < lumps; n++) {
    const [ox, oy, oz, s0] = lumps === 1 ? [0, 0, 0, 1] : L[n];
    let g = detail < 0 ? new THREE.OctahedronGeometry(1, 0) : new THREE.IcosahedronGeometry(1, detail);
    g.deleteAttribute("uv");
    g.deleteAttribute("normal");
    g = mergeVertices(g);
    const p = g.attributes.position;
    for (let i = 0; i < p.count; i++) {
      const x = p.getX(i), y = p.getY(i), z = p.getZ(i);
      const k = s0 * (1 + 0.18 * hash3(x * 3.1 + n, y * 3.1, z * 3.1));
      p.setXYZ(i, ox + x * k, oy + y * k * (y < 0 ? 0.55 : 0.85), oz + z * k);
    }
    g.computeVertexNormals();
    parts.push(g);
  }
  return parts.length === 1 ? parts[0] : mergeGeometries(parts);
}
function withColor(g, c) {
  g = g.index ? g.toNonIndexed() : g;
  const n = g.attributes.position.count, a = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) a.set(c, i * 3);
  g.setAttribute("color", new THREE.BufferAttribute(a, 3));
  if (g.attributes.uv) g.deleteAttribute("uv");
  return g;
}
function carGeo() {
  return mergeGeometries([
    withColor(new THREE.BoxGeometry(4.1, 0.62, 1.74).translate(0, 0.56, 0), [1, 1, 1]),
    withColor(new THREE.BoxGeometry(2.1, 0.52, 1.54).translate(-0.25, 1.12, 0), [0.28, 0.3, 0.33]),
    withColor(new THREE.BoxGeometry(3.9, 0.22, 1.6).translate(0, 0.2, 0), [0.08, 0.08, 0.08]),
  ]);
}
function poleGeo() {
  return mergeGeometries([
    new THREE.CylinderGeometry(0.1, 0.16, 9, 5, 1, true).translate(0, 4.5, 0),
    new THREE.BoxGeometry(1.5, 0.1, 0.1).translate(0, 8.4, 0),
  ].map((g) => (g.index ? g.toNonIndexed() : g)));
}

/* ---------- instancing helper ---------- */
class Inst {
  constructor() { this.d = []; }
  add(x, y, z, ry, sx, sy, sz, c, rx = 0, rz = 0) { this.d.push(x, y, z, rx, ry, rz, sx, sy, sz, c[0], c[1], c[2]); }
  get count() { return this.d.length / 12; }
  mesh(geo, mat, cast = true) {
    const n = this.count;
    if (!n) return null;
    const m = new THREE.InstancedMesh(geo, mat, n);
    const M = new THREE.Matrix4(), q = new THREE.Quaternion(), e = new THREE.Euler(), p = new THREE.Vector3(), s = new THREE.Vector3();
    const col = new THREE.Color(), d = this.d;
    for (let i = 0; i < n; i++) {
      const j = i * 12;
      q.setFromEuler(e.set(d[j + 3], d[j + 4], d[j + 5], "YXZ"));
      M.compose(p.set(d[j], d[j + 1], d[j + 2]), q, s.set(d[j + 6], d[j + 7], d[j + 8]));
      m.setMatrixAt(i, M);
      m.setColorAt(i, col.setRGB(d[j + 9], d[j + 10], d[j + 11]));
    }
    m.castShadow = cast;
    m.receiveShadow = true;
    m.computeBoundingSphere();
    return m;
  }
}

// coarse max-height grid, for the flight path
function heightGrid(half, cell) {
  const n = Math.ceil((2 * half) / cell), a = new Float32Array(n * n).fill(GROUND_Y);
  const ix = (v) => Math.floor((v + half) / cell);
  return {
    mark(x0, z0, x1, z1, top) {
      const i0 = Math.max(0, ix(x0)), i1 = Math.min(n - 1, ix(x1)), j0 = Math.max(0, ix(z0)), j1 = Math.min(n - 1, ix(z1));
      for (let j = j0; j <= j1; j++) for (let i = i0; i <= i1; i++) if (a[j * n + i] < top) a[j * n + i] = top;
    },
    query(x, z, r) {
      let m = GROUND_Y;
      const i0 = Math.max(0, ix(x - r)), i1 = Math.min(n - 1, ix(x + r)), j0 = Math.max(0, ix(z - r)), j1 = Math.min(n - 1, ix(z + r));
      for (let j = j0; j <= j1; j++) for (let i = i0; i <= i1; i++) if (a[j * n + i] > m) m = a[j * n + i];
      return m;
    },
  };
}

/* ======================================================================================================== */
export function buildCity({ quality = "high", seed = 1, patchMaterial = (m) => m } = {}) {
  initColours();
  const hi = quality !== "low";
  const Q = hi
    ? { R: 1600, thin: 1200, near: 560, mid: 1000, tankNear: 200, tankMid: 520, treeNear: 480, treeClose: 170, yardWalls: 420, poles: 200,
      cars: 620, rebar: 320, seeds: 16, yardDetail: 900, tankMax: 1150, treeMid: 900 }
    : { R: 1000, thin: 780, near: 260, mid: 560, tankNear: 110, tankMid: 340, treeNear: 220, treeClose: 90, yardWalls: 0, poles: 0,
      cars: 360, rebar: 140, seeds: 10, yardDetail: 400, tankMax: 800, treeMid: 560 };
  const R = makeRand(seed);
  const tm = {}, t0 = performance.now();
  let tl = t0;
  const lap = (k) => { const t = performance.now(); tm[k] = Math.round(t - tl); tl = t; };
  const HG = heightGrid(480, 4);

  const gPlaster = new Geo(), gBrick = new Geo(), gRoof = new Geo(), gBlock = new Geo(), gInner = new Geo(),
    gYard = new Geo(), gWater = new Geo(), gMisc = new Geo(), gHero = new Geo(), gTower = new Geo();
  const tanks = [new Inst(), new Inst(), new Inst()], openTanks = new Inst(), lids = new Inst();
  const treesC = new Inst(), treesN = new Inst(), treesM = new Inst(), treesF = new Inst(), trunks = new Inst(), cars = new Inst(), tyres = new Inst(), poles = new Inst();
  const wires = [];
  const sites = [];

  /* ----- districts: a power diagram of seeds, each with its own rotated, irregular grid ----- */
  const seeds = [{ x: 0, z: 0, ang: 0, w: 260 * 260, hero: true }];
  for (let k = 0; k < 800 && seeds.length < Q.seeds; k++) {
    const r = Math.sqrt(R()) * (Q.R + 450), a = R() * Math.PI * 2;
    const x = r * Math.cos(a), z = r * Math.sin(a);
    if (Math.hypot(x, z) < 520) continue;
    if (seeds.some((s) => Math.hypot(s.x - x, s.z - z) < (hi ? 430 : 380))) continue;
    seeds.push({ x, z, ang: R.range(-0.62, 0.62), w: 0, hero: false });
  }
  const owner = (x, z) => {
    let best = 0, bd = Infinity;
    for (let i = 0; i < seeds.length; i++) {
      const s = seeds[i], d = (x - s.x) ** 2 + (z - s.z) ** 2 - s.w;
      if (d < bd) { bd = d; best = i; }
    }
    return best;
  };

  // block intervals along one axis: [start, end] with streets of 9-12.5 m between
  function intervals(lo, hi_, anchor, anchorSize, size) {
    const out = [];
    let a = anchor ?? lo + R.range(0, 60);
    let b = a + (anchor !== null ? anchorSize : size());
    out.push([a, b]);
    let x = b;
    while (x < hi_) { const s = x + R.range(9, 12.5), e = s + size(); out.push([s, e]); x = e; }
    x = a;
    while (anchor !== null && x > lo) { const e = x - R.range(9, 12.5), s = e - size(); out.unshift([s, e]); x = s; }
    return out;
  }

  const blocks = [];
  seeds.forEach((D, di) => {
    const U = [Math.cos(D.ang), Math.sin(D.ang)], V = [-Math.sin(D.ang), Math.cos(D.ang)];
    const O = D.hero ? [0, 0] : [D.x, D.z];
    const cu = -O[0] * U[0] - O[1] * U[1], cv = -O[0] * V[0] - O[1] * V[1], ext = Q.R + 160;
    const cols = intervals(cu - ext, cu + ext, D.hero ? -80 : null, 200, () => R.range(150, 245));
    const rows = intervals(cv - ext, cv + ext, D.hero ? 11.1 - 72 : null, 72, () => R.range(66, 98));
    // half-planes against the other seeds (power bisectors, pulled back by half a street)
    const cuts = [];
    seeds.forEach((S, si) => {
      if (si === di) return;
      const dx = D.x - S.x, dz = D.z - S.z, l = Math.hypot(dx, dz);
      cuts.push([dx / l, dz / l, (D.x * D.x + D.z * D.z - S.x * S.x - S.z * S.z + S.w - D.w) / (2 * l) + 5.5]);
    });
    const W = (u, v) => [O[0] + u * U[0] + v * V[0], O[1] + u * U[1] + v * V[1]];
    rows.forEach(([v0, v1]) => {
      const heroRow = D.hero && Math.abs(v1 - 11.1) < 0.01;
      const shift = heroRow ? 0 : R.chance(0.3) ? R.range(-50, 50) : R.range(-6, 6);
      for (let ci = 0; ci < cols.length; ci++) {
        let [u0, u1] = cols[ci];
        const heroBlock = heroRow && Math.abs(u0 + 80) < 0.01;
        if (!heroBlock && ci + 1 < cols.length && cols[ci + 1][1] - u0 < 300 && R.chance(0.12)
          && !(heroRow && Math.abs(cols[ci + 1][0] + 80) < 0.01)) { u1 = cols[ci + 1][1]; ci++; }
        u0 += shift; u1 += shift;
        const c = W((u0 + u1) / 2, (v0 + v1) / 2), dist = Math.hypot(c[0], c[1]);
        if (dist > Q.R + 140) continue;
        let poly = [W(u0, v0), W(u1, v0), W(u1, v1), W(u0, v1)];
        const rectArea = (u1 - u0) * (v1 - v0);
        for (const [nx, nz, d] of cuts) { poly = clipPoly(poly, nx, nz, d); if (poly.length < 3) break; }
        if (poly.length < 3) continue;
        const area = Math.abs(polyArea(poly));
        if (area < 250) continue;
        const inner = insetPoly(poly, SW);
        if (inner.length < 3) continue;
        blocks.push({ D, U, V, O, W, u0, u1, v0, v1, poly, inner, hp: halfPlanes(inner), dist, area, full: area > rectArea * 0.97,
          hero: heroBlock, kind: area < 1500 ? "vacant" : "lots" });
      }
    });
  });

  // special blocks: a park with a pond near the hero, a football pitch (campinho) farther out
  {
    const cand = blocks.filter((b) => b.kind === "lots" && b.full && !b.hero && b.dist > 170 && b.dist < 340 && b.v1 - b.v0 < 100);
    const park = cand.length ? cand[Math.floor(R() * cand.length)] : null;
    if (park) park.kind = "park";
    const fc = blocks.filter((b) => b.kind === "lots" && b.full && b.dist > 520 && b.dist < 900 && b.u1 - b.u0 > 120);
    if (fc.length) fc[Math.floor(R() * fc.length)].kind = "field";
  }

  /* ----- lots ----- */
  function split(a, b, allowBig) {
    const out = [];
    let x = a;
    while (b - x >= 6) {
      let w = allowBig && R.chance(0.075) ? R.range(18, 28) : R.range(8, 12.5);
      if (b - x - w < 6) {
        w = b - x;
        if (w > 15 && w < 18) { out.push([x, x + w / 2, false]); x += w / 2; w = b - x; }
      }
      out.push([x, x + w, w > 15]);
      x += w;
    }
    return out;
  }
  const lots = [];
  for (const B of blocks) {
    if (B.kind !== "lots") continue;
    const iu0 = B.u0 + SW, iu1 = B.u1 - SW, iv0 = B.v0 + SW, iv1 = B.v1 - SW;
    const e = Math.min(R.range(20, 28), (iu1 - iu0) / 3);
    const half = (iv1 - iv0) / 2;
    const mine = [];
    const inLot = (L, x, z, m) => {
      const dx = x - L.x, dz = z - L.z, a = dx * L.sx + dz * L.sz, b = -(dx * L.fx + dz * L.fz);
      return Math.abs(a) < L.w / 2 - m && b > m && b < L.dep - m;
    };
    const push = (F, f, s, w, dep, big, hero = false, check = false) => {
      const L = { x: F[0], z: F[1], fx: f[0], fz: f[1], sx: s[0], sz: s[1], w, dep, big, hero, block: B };
      const pts = [[FX(L, -w / 2, 0), FZ(L, -w / 2, 0)], [FX(L, w / 2, 0), FZ(L, w / 2, 0)],
        [FX(L, w / 2, dep), FZ(L, w / 2, dep)], [FX(L, -w / 2, dep), FZ(L, -w / 2, dep)]];
      if (!hero && !pts.every((p) => inHP(B.hp, p[0], p[1], -0.05))) return false;
      if (check) {
        const probe = [...pts, [FX(L, 0, dep / 2), FZ(L, 0, dep / 2)], [FX(L, 0, 0.3), FZ(L, 0, 0.3)], [FX(L, 0, dep - 0.3), FZ(L, 0, dep - 0.3)]];
        for (const o of mine) {
          if (probe.some((p) => inLot(o, p[0], p[1], 0.1))) return false;
          if (o.pts.some((p) => inLot(L, p[0], p[1], 0.1)) || inLot(L, o.cx, o.cz, 0.1)) return false;
        }
      }
      mine.push(L);
      L.pts = pts;
      L.cx = FX(L, 0, dep / 2); L.cz = FZ(L, 0, dep / 2);
      L.dist = Math.hypot(L.cx, L.cz);
      if (L.dist > Q.R) return true;
      if (L.dist > Q.thin && R() < 0.55 * sstep(Q.thin, Q.R, L.dist)) L.drop = true;
      lots.push(L);
      return true;
    };
    const negU = [-B.U[0], -B.U[1]], negV = [-B.V[0], -B.V[1]];
    for (const side of [1, -1]) {
      const vF = side > 0 ? iv1 : iv0, f = side > 0 ? B.V : negV;
      let segs;
      if (B.hero && side > 0) segs = [...split(iu0 + e, -5, true), [-5, 4, false, true], ...split(4, iu1 - e, true)];
      else segs = split(iu0 + e, iu1 - e, half > 26);
      for (const [a, b, big, hero] of segs) push(B.W((a + b) / 2, vF), f, B.U, b - a, half, big, hero);
    }
    for (const side of [1, -1]) {
      const uF = side > 0 ? iu1 : iu0, f = side > 0 ? B.U : negU;
      for (const [a, b] of split(iv0, iv1, false)) push(B.W(uF, (a + b) / 2), f, B.V, b - a, e, false);
    }
    // a block cut by a district border: line the cut edges with lots too, where they do not overlap
    if (!B.full) {
      const [icx, icz] = centroid(B.inner), P = B.inner;
      for (let i = 0; i < P.length; i++) {
        const p = P[i], q = P[(i + 1) % P.length], l = Math.hypot(q[0] - p[0], q[1] - p[1]);
        if (l < 14) continue;
        const mx = (p[0] + q[0]) / 2 - B.O[0], mz = (p[1] + q[1]) / 2 - B.O[1];
        const mu = mx * B.U[0] + mz * B.U[1], mv = mx * B.V[0] + mz * B.V[1];
        const dirOk = Math.abs(((q[0] - p[0]) * B.U[0] + (q[1] - p[1]) * B.U[1]) / l);
        if ((dirOk > 0.999 || dirOk < 0.001) && (Math.abs(mu - iu0) < 0.6 || Math.abs(mu - iu1) < 0.6 || Math.abs(mv - iv0) < 0.6 || Math.abs(mv - iv1) < 0.6)) continue;
        const s = [(q[0] - p[0]) / l, (q[1] - p[1]) / l];
        let f = [s[1], -s[0]];
        if ((icx - p[0]) * f[0] + (icz - p[1]) * f[1] > 0) f = [-f[0], -f[1]];
        for (const [a, b] of split(2.5, l - 2.5, false)) {
          const F = [p[0] + s[0] * (a + b) / 2, p[1] + s[1] * (a + b) / 2];
          for (const dep of [R.range(16, 24), 12, 8]) if (push(F, f, s, b - a, dep, false, false, true)) break;
        }
      }
    }
  }

  lap("layout");
  /* ----- plans ----- */
  const heroLot = lots.find((l) => l.hero);
  for (const L of lots) {
    if (L.hero) { L.plan = { type: "hero" }; continue; }
    const d = L.dist, p = {};
    L.plan = p;
    const clear = CLEAR.find((c) => Math.hypot(L.cx - c.x, L.cz - c.z) < c.r + L.dep / 2);
    if (L.big) p.type = d > 420 && R.chance(0.22 + 0.5 * sstep(420, 1400, d)) ? "tower" : R.chance(0.5) ? "galpao" : "house";
    else p.type = d > 480 && L.w > 9.5 && R.chance(0.07 * sstep(480, 1300, d)) ? "tower" : R.chance(0.04) ? "vacant" : "house";
    if (clear && p.type !== "house") p.type = "house";
    if (p.type === "tower") {
      p.n = Math.round(5 + 7 * Math.pow(R(), 1.3) * (0.45 + 0.55 * sstep(420, 1300, d)));
      p.color = vary(R, R.wpick(C.tower), 0.06);
      continue;
    }
    if (p.type === "galpao") {
      p.h = R.range(5, 7.5);
      p.color = vary(R, R.pick([C.white, lin("#b9b6ae"), lin("#c9c2b0"), lin("#9fb0bc")]), 0.06);
      continue;
    }
    if (p.type === "vacant") continue;
    p.n = R.wpick([[42, 1], [43, 2], [15, 3]]);
    if (d < 25) p.n = Math.min(p.n, 2);
    if (clear) p.n = Math.min(p.n, Math.max(1, Math.floor((clear.top - BASE - 0.8) / STOREY)));
    const pitched = R.chance(0.21);
    p.roof = !pitched ? "flat" : R.chance(0.58) ? (R.chance(0.55) ? "fibre-gable" : "fibre-shed") : "tile";
    p.finish = R.wpick([[55, "plaster"], [14, "brick"], [12, "mixed"], [10, "reboco"], [9, "white"]]);
    if (p.n === 1 && p.finish === "mixed") p.finish = "plaster";
    p.paint = p.finish === "reboco" ? vary(R, lin(R.pick(P.reboco)), 0.05) : p.finish === "white" ? vary(R, C.white, 0.04) : vary(R, R.wpick(C.paint), 0.05);
    p.brickTint = vary(R, [1, 0.97, 0.93], 0.1);
    p.sideBrick = p.finish === "plaster" && R.chance(0.35);
    p.setback = R.chance(0.22) && L.dep > 18 ? R.range(2.5, 5) : 0;
    p.depth = clamp(R.range(9.5, 22), 7, L.dep - p.setback - 2.5);
    p.gapL = 0; p.gapR = 0;
    if (R.chance(0.28) && L.w > 8.5) { if (R.chance(0.5)) p.gapL = R.range(1, 1.8); else p.gapR = R.range(1, 1.8); }
    p.par = p.roof === "flat" ? (R.chance(0.14) ? 0 : R.range(0.3, 0.9)) : 0;
    p.tank = p.roof === "flat" && R.chance(0.7) ? (R.chance(0.2) ? 2 : 1) : 0;
    const back = L.dep - p.setback - p.depth;
    p.edicula = back > 10 && R.chance(0.35);
    p.tree = back > 6 && R.chance(0.42);
    p.backWin = R.chance(0.5);
    p.ground = p.setback > 0 ? "door" : R.wpick([[45, "garage"], [33, "door"], [22, "shop"]]);
    p.up = [R.wpick([[5, 0], [4, 1], [2, 3]]), R.wpick([[3, 0], [3, 1], [3, 2], [1, 3]])];
    p.yard = R.wpick(C.yard);
    p.laje = vary(R, R.wpick(C.laje), 0.08);
    p.unfinished = p.roof === "flat" && p.n < 3 && R.chance(0.09);
    p.solar = p.roof === "flat" && R.chance(0.07);
    if (clear) { p.tank = Math.min(p.tank, 1); p.tree = false; }
  }

  /* ----- sites: places to check, spread over all directions inside the 500 m ring ----- */
  const siteLots = [];
  {
    const taken = (x, z, m) => siteLots.some((s) => Math.hypot(s.cx - x, s.cz - z) < m) || Math.hypot(x, z) < 45;
    const okHouse = (L) => !L.drop && !L.hero && L.plan.type === "house" && L.dist > 62 && L.dist < 455;
    const want = ["scrap", "tyre", "tyre"];
    const mix = ["pool", "tank", "tarp"];
    for (let k = 0; k < 28; k++) want.push(mix[k % 3]);
    const N = want.length;
    const pool = lots.filter((L) => L.dist > 60 && L.dist < 458 && !L.drop && !L.hero);
    want.forEach((kind, k) => {
      const ang0 = ((k * 0.618034) % 1) * Math.PI * 2;                 // golden-angle spread
      const band = [[62, 200], [200, 340], [340, 455]][k % 3];
      const pickFrom = (angTol, bandOk) => {
        const c = pool.filter((L) => {
          if (L.site) return false;
          if (kind === "scrap" ? !(L.big && !L.drop && L.dist > 80 && L.dist < 450 && L.plan.type !== "tower") : !okHouse(L)) return false;
          if (kind === "pool" && L.dep - L.plan.setback < 20) return false;
          if (kind === "tyre" && L.dep < 18) return false;
          if (bandOk && (L.dist < band[0] || L.dist > band[1])) return false;
          let da = Math.abs(Math.atan2(L.cz, L.cx) - ang0) % (2 * Math.PI);
          if (da > Math.PI) da = 2 * Math.PI - da;
          return da < angTol && !taken(L.cx, L.cz, 32);
        });
        return c.length ? c[Math.floor(R() * c.length)] : null;
      };
      const L = pickFrom(0.45, true) || pickFrom(0.9, true) || pickFrom(1.6, false) || pickFrom(4, false);
      if (!L) return;
      L.site = kind;
      siteLots.push(L);
      const p = L.plan;
      if (kind === "scrap") { L.plan = { type: "scrap" }; return; }
      if (kind === "tyre") { L.plan = { type: "tyre", paint: vary(R, R.wpick(C.paint), 0.05), laje: vary(R, R.wpick(C.laje), 0.05) }; return; }
      if (kind === "pool") { p.depth = Math.min(p.depth, L.dep - p.setback - 11); p.edicula = false; p.tree = false; }
      if (kind === "tank" || kind === "tarp") { p.roof = "flat"; if (p.par < 0.3) p.par = 0.45; p.unfinished = false; p.solar = false; }
      if (kind === "tank") p.tank = 0;
      if (kind === "tarp") p.tarpYard = L.dep - p.setback - p.depth > 9 && R.chance(0.35);
    });
    void N;
  }

  lap("sites");
  /* ----- emitters ----- */
  const wallGeo = (brick) => (brick ? gBrick : gPlaster);
  const uC = () => R.range(0, 1);
  // a blank wall from a to b in lot coordinates
  function blankF(g, L, aA, bA, aB, bB, y0, ya, yb, cx, cz, c, kb = 0.62) {
    const ax = FX(L, aA, bA), az = FZ(L, aA, bA), bx = FX(L, aB, bB), bz = FZ(L, aB, bB);
    const u = uC(), len = Math.hypot(bx - ax, bz - az);
    wall(g, ax, az, bx, bz, y0, ya, yb, cx, cz, c, kb, 1, u, u + len / 12, BAND.C[0], BAND.C[1]);
  }
  // a facade with windows from a to b, n storeys from y0; pick(k, j) gives the bay variant, layer(k) the wall
  function facadeF(L, aA, bA, aB, bB, y0, n, h, cx, cz, perBay, pick, layer) {
    const ax = FX(L, aA, bA), az = FZ(L, aA, bA), bx = FX(L, aB, bB), bz = FZ(L, aB, bB);
    const len = Math.hypot(bx - ax, bz - az), nb = Math.max(1, Math.round(len / 3));
    for (let k = 0; k < n; k++) {
      const ya = y0 + k * h, yb = ya + h, band = k === 0 ? BAND.B : BAND.A, [g, c] = layer(k);
      const kb = k === 0 ? 0.62 : 0.96;
      if (perBay) {
        for (let j = 0; j < nb; j++) {
          const t0 = j / nb, t1 = (j + 1) / nb, v = pick(k, j, nb);
          wall(g, ax + (bx - ax) * t0, az + (bz - az) * t0, ax + (bx - ax) * t1, az + (bz - az) * t1, ya, yb, yb, cx, cz, c, kb, 1,
            v * 0.25 + 0.004, v * 0.25 + 0.246, band[0], band[1]);
        }
      } else {
        const off = R.int(0, 3) * 0.25;
        wall(g, ax, az, bx, bz, ya, yb, yb, cx, cz, c, kb, 1, off, off + nb * 0.25, band[0], band[1]);
      }
    }
  }
  // a box in lot coordinates: blank walls, flat top into gTop (roof band laje) or the same wall geo
  function boxF(g, L, a0, a1, b0, b1, y0, y1, c, gTop, cTop, kb = 0.62) {
    const cx = FX(L, (a0 + a1) / 2, (b0 + b1) / 2), cz = FZ(L, (a0 + a1) / 2, (b0 + b1) / 2);
    blankF(g, L, a0, b0, a1, b0, y0, y1, y1, cx, cz, c, kb);
    blankF(g, L, a1, b0, a1, b1, y0, y1, y1, cx, cz, c, kb);
    blankF(g, L, a1, b1, a0, b1, y0, y1, y1, cx, cz, c, kb);
    blankF(g, L, a0, b1, a0, b0, y0, y1, y1, cx, cz, c, kb);
    if (gTop) {
      const band = gTop === gRoof ? RBAND.laje : BAND.C, u = uC();
      gTop.quad(FX(L, a0, b0), y1, FZ(L, a0, b0), FX(L, a1, b0), y1, FZ(L, a1, b0), FX(L, a1, b1), y1, FZ(L, a1, b1),
        FX(L, a0, b1), y1, FZ(L, a0, b1), 0, 1, 0, cTop || c, 1, 1, u, band[0], u + (a1 - a0) / 8, band[1]);
    }
  }
  // world-space rotated box (misc clutter): centre, half sizes, yaw
  function boxW(g, x, y0, z, hx, hy, hz, yaw, c, top = true) {
    const L = { x, z, sx: Math.cos(yaw), sz: Math.sin(yaw), fx: -Math.sin(yaw), fz: Math.cos(yaw) };
    boxF(g, L, -hx, hx, -hz, hz, y0, y0 + 2 * hy, c, top ? g : null, c, 0.75);
  }
  const markLot = (L, a0, a1, b0, b1, top) => {
    if (L.dist > 520) return;
    const xs = [FX(L, a0, b0), FX(L, a1, b0), FX(L, a1, b1), FX(L, a0, b1)], zs = [FZ(L, a0, b0), FZ(L, a1, b0), FZ(L, a1, b1), FZ(L, a0, b1)];
    HG.mark(Math.min(...xs), Math.min(...zs), Math.max(...xs), Math.max(...zs), top);
  };
  function tankAt(x, y, z, dist, r = R.range(0.55, 0.7)) {
    const s = r / 0.72, lvl = dist < Q.tankNear ? 2 : dist < Q.tankMid ? 1 : 0;
    if (dist > Q.tankMax) return y + s;   // too small to see from any view
    const c = R.chance(0.07) ? vary(R, C.fibreTank, 0.08) : vary(R, R.chance(0.25) ? C.polyFade : C.poly, 0.1);
    tanks[lvl].add(x, y, z, R() * 6.28, s, s * R.range(0.95, 1.08), s, c);
    return y + s;
  }
  function treeAt(x, z, r, y = BASE, kind = null) {
    const th = R.range(1.6, 2.8) * (r / 3) + 0.8;
    const dist = Math.hypot(x, z);
    let c = vary(R, [0.034, 0.07, 0.024], 0.3);
    if (kind === "ipe" || R.chance(0.025)) c = R.chance(0.6) ? [0.62, 0.42, 0.02] : [0.42, 0.12, 0.28];
    const near = dist < Q.treeNear, tgt = dist < Q.treeClose ? treesC : near ? treesN : dist < Q.treeMid ? treesM : treesF;
    const cy = y + th + r * 0.72;
    tgt.add(x, cy, z, R() * 6.28, r, r * R.range(0.85, 1.05), r, c);
    if (near) trunks.add(x, y, z, 0, r / 3, th + r * 0.3, r / 3, [0.09, 0.065, 0.045]);
    if (dist < 500) HG.mark(x - r, z - r, x + r, z + r, cy + r * 0.8);
  }
  // crumpled blue tarp on a surface at height y, centred (x, z), size w x d, yaw
  function tarpAt(x, y, z, w, d, yaw, pile = 0.35) {
    const n = 6, ca = Math.cos(yaw), sa = Math.sin(yaw), base = vary(R, C.tarp, 0.08);
    const hgt = [];
    for (let j = 0; j <= n; j++) for (let i = 0; i <= n; i++) {
      const u = i / n - 0.5, v = j / n - 0.5, edge = 1 - Math.max(Math.abs(u), Math.abs(v)) * 2;
      hgt.push(0.04 + pile * Math.max(0, edge) * (0.6 + 0.4 * R()) + R.range(0, 0.08));
    }
    const W = (i, j) => { const u = (i / n - 0.5) * w, v = (j / n - 0.5) * d; return [x + u * ca - v * sa, z + u * sa + v * ca]; };
    for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) {
      const p0 = W(i, j), p1 = W(i + 1, j), p2 = W(i + 1, j + 1), p3 = W(i, j + 1);
      const h0 = hgt[j * (n + 1) + i], h1 = hgt[j * (n + 1) + i + 1], h2 = hgt[(j + 1) * (n + 1) + i + 1], h3 = hgt[(j + 1) * (n + 1) + i];
      slab(gMisc, [p0[0], y + h0, p0[1], p1[0], y + h1, p1[1], p2[0], y + h2, p2[1], p3[0], y + h3, p3[1]], base, R.range(0.85, 1.1), 0, 0, 0, 0);
    }
    return y + pile + 0.1;
  }
  // rebar starter bars ("esperas") at a column head: four bars, slightly splayed
  function rebarAt(x, y, z, len) {
    for (let k = 0; k < 4; k++) {
      const ox = (k & 1 ? 0.055 : -0.055), oz = (k & 2 ? 0.055 : -0.055), l = len * R.range(0.85, 1.1);
      const tx = ox * 0.8 + R.range(-0.06, 0.06), tz = oz * 0.8 + R.range(-0.06, 0.06), t = 0.007;
      const x0 = x + ox, z0 = z + oz, x1 = x0 + tx, z1 = z0 + tz;
      for (const [dx, dz] of [[t, 0], [0, t]]) {
        slab(gMisc, [x0 - dx, y, z0 - dz, x0 + dx, y, z0 + dz, x1 + dx, y + l, z1 + dz, x1 - dx, y + l, z1 - dz], C.rebar, 1, 0, 0, 0, 0);
      }
    }
  }

  function emitYard(L, c) {
    const p = L.pts;
    gYard.quad(p[0][0], BASE, p[0][1], p[1][0], BASE, p[1][1], p[2][0], BASE, p[2][1], p[3][0], BASE, p[3][1], 0, 1, 0, c, 1, 1, 0, 0, 0, 0);
  }

  function emitHouse(L) {
    const p = L.plan, near = L.dist < Q.near, mid = !near && L.dist < Q.mid;
    const a0 = -L.w / 2 + p.gapL, a1 = L.w / 2 - p.gapR, b0 = p.setback, b1 = p.setback + p.depth;
    const yE = BASE + p.n * STOREY, flat = p.roof === "flat", yTop = flat ? yE + p.par : yE;
    const cx = FX(L, (a0 + a1) / 2, (b0 + b1) / 2), cz = FZ(L, (a0 + a1) / 2, (b0 + b1) / 2);
    const brickUp = p.finish === "brick" || p.finish === "mixed", brickGround = p.finish === "brick";
    const brickSide = brickUp || p.sideBrick;
    const layer = (k) => { const b = k === 0 ? brickGround : brickUp; return [wallGeo(b), b ? p.brickTint : p.paint]; };
    const gS = wallGeo(brickSide), cS = brickSide ? p.brickTint : p.paint;
    // front
    if (near || mid) {
      facadeF(L, a0, b0, a1, b0, BASE, p.n, STOREY, cx, cz, near, (k, j, nb) => {
        if (k > 0) return p.up[j % 2];
        if (p.ground === "shop") return 3;
        if (p.ground === "garage") return j === 0 ? 0 : j === 1 ? 1 : 2;
        return j === 0 ? 1 : 2;
      }, layer);
    } else blankF(layer(0)[0], L, a0, b0, a1, b0, BASE, yE, yE, cx, cz, layer(0)[1]);
    if (flat && p.par > 0) { const [g, c] = layer(p.n - 1); blankF(g, L, a0, b0, a1, b0, yE, yTop, yTop, cx, cz, c, 1); }
    // sides and back
    if (!flat && p.roof !== "fibre-shed") {
      blankF(gS, L, a1, b0, a1, b1, BASE, yE, yE, cx, cz, cS);
      blankF(gS, L, a0, b1, a0, b0, BASE, yE, yE, cx, cz, cS);
    } else if (flat) {
      blankF(gS, L, a1, b0, a1, b1, BASE, yTop, yTop, cx, cz, cS);
      blankF(gS, L, a0, b1, a0, b0, BASE, yTop, yTop, cx, cz, cS);
    }
    if (near && p.backWin) {
      facadeF(L, a1, b1, a0, b1, BASE, p.n, STOREY, cx, cz, true, (k, j) => (k === 0 ? 2 : p.up[(j + 1) % 2]), () => [gS, cS]);
      if (yTop > yE) blankF(gS, L, a1, b1, a0, b1, yE, yTop, yTop, cx, cz, cS, 1);
    } else if (flat || p.roof === "fibre-shed") {
      if (flat) blankF(gS, L, a1, b1, a0, b1, BASE, yTop, yTop, cx, cz, cS);
    } else blankF(gS, L, a1, b1, a0, b1, BASE, yE, yE, cx, cz, cS);

    let top = yTop;
    if (flat) {
      const t = 0.15;
      if (near && p.par > 0) {
        const ia0 = a0 + t, ia1 = a1 - t, ib0 = b0 + t, ib1 = b1 - t;
        const cIn = scl(cS, 0.88);
        // inner faces of the parapet and its top
        const ring = [[ia0, ib0], [ia1, ib0], [ia1, ib1], [ia0, ib1]], outer = [[a0, b0], [a1, b0], [a1, b1], [a0, b1]];
        for (let i = 0; i < 4; i++) {
          const q = ring[i], r = ring[(i + 1) % 4];
          const ax = FX(L, q[0], q[1]), az = FZ(L, q[0], q[1]), bx = FX(L, r[0], r[1]), bz = FZ(L, r[0], r[1]);
          wall(gS, ax, az, bx, bz, yE, yTop, yTop, cx, cz, cIn, 0.7, 1, 0, 0.1, BAND.C[0], BAND.C[0] + 0.03, true);
          const o0 = outer[i], o1 = outer[(i + 1) % 4];
          gS.quad(FX(L, o0[0], o0[1]), yTop, FZ(L, o0[0], o0[1]), FX(L, o1[0], o1[1]), yTop, FZ(L, o1[0], o1[1]), bx, yTop, bz, ax, yTop, az,
            0, 1, 0, cS, 1.05, 1.05, 0.5, BAND.C[0], 0.6, BAND.C[0] + 0.02);
        }
        const u = uC();
        gRoof.quad(FX(L, ia0, ib0), yE, FZ(L, ia0, ib0), FX(L, ia1, ib0), yE, FZ(L, ia1, ib0), FX(L, ia1, ib1), yE, FZ(L, ia1, ib1),
          FX(L, ia0, ib1), yE, FZ(L, ia0, ib1), 0, 1, 0, p.laje, 1, 1, u, RBAND.laje[0], u + (ia1 - ia0) / 8, RBAND.laje[1]);
      } else {
        const u = uC(), y = near ? yE : yTop;
        gRoof.quad(FX(L, a0, b0), y, FZ(L, a0, b0), FX(L, a1, b0), y, FZ(L, a1, b0), FX(L, a1, b1), y, FZ(L, a1, b1),
          FX(L, a0, b1), y, FZ(L, a0, b1), 0, 1, 0, p.laje, 1, 1, u, RBAND.laje[0], u + (a1 - a0) / 8, RBAND.laje[1]);
      }
      // roof things: tank (maybe on a platform), half-built columns with rebar, solar heaters
      const yR = near && p.par > 0 ? yE : yTop;
      const m = 1.05;
      const fits = a1 - a0 > 2 * m + 0.3 && b1 - b0 > 2 * m + 0.3;
      let ta = 0, tb = 0;
      if (fits) { ta = R.range(a0 + m, a1 - m); tb = R.range((b0 + b1) / 2, b1 - m); }
      if (p.tank && fits) {
        let y = yR;
        if (p.tank === 2) { const h = R.range(0.9, 1.6); boxF(R.chance(0.5) ? gBrick : gPlaster, L, ta - 0.8, ta + 0.8, tb - 0.8, tb + 0.8, yR, yR + h, R.chance(0.5) ? p.brickTint : lin(R.pick(P.reboco)), gRoof, p.laje); y += h; }
        top = Math.max(top, tankAt(FX(L, ta, tb), y, FZ(L, ta, tb), L.dist));
      }
      if (L.site === "tank" && fits) {
        let y = yR;
        if (R.chance(0.4)) { const h = R.range(0.8, 1.3); boxF(gBrick, L, ta - 0.85, ta + 0.85, tb - 0.85, tb + 0.85, yR, yR + h, p.brickTint, gRoof, p.laje); y += h; }
        const r = R.range(0.62, 0.75), s = r / 0.72, x = FX(L, ta, tb), z = FZ(L, ta, tb);
        openTanks.add(x, y, z, R() * 6.28, s, s, s, vary(R, C.poly, 0.08));
        circle(gWater, x, y + 0.66 * s, z, 0.64 * s, C.tankWater);
        // the lid lies on the roof beside it
        const la = clamp(ta + (ta > (a0 + a1) / 2 ? -1.6 : 1.6), a0 + 0.9, a1 - 0.9), lb = clamp(tb - 0.7, b0 + 0.9, b1 - 0.9);
        lids.add(FX(L, la, lb), yR + 0.05, FZ(L, la, lb), R() * 6.28, s, s, s, vary(R, C.poly, 0.08), R.range(-0.12, 0.12), R.range(-0.12, 0.12));
        L.sitePos = new THREE.Vector3(x, y + 0.88 * s, z);
        top = Math.max(top, y + 0.9 * s);
      }
      if (L.site === "tarp" && !p.tarpYard) {
        const w = Math.min(R.range(2.6, 4), a1 - a0 - 0.6), d = Math.min(R.range(2.2, 3.4), b1 - b0 - 0.6);
        const ca = clamp((a0 + a1) / 2 + R.range(-1, 1), a0 + w / 2 + 0.3, a1 - w / 2 - 0.3), cb = clamp(R.range(b0 + d / 2 + 0.3, b1 - d / 2 - 0.3), b0, b1);
        const x = FX(L, ca, cb), z = FZ(L, ca, cb);
        const yy = tarpAt(x, yR, z, w, d, Math.atan2(L.sz, L.sx) + R.range(-0.3, 0.3));
        L.sitePos = new THREE.Vector3(x, yy, z);
      }
      if (p.unfinished && near && L.dist < Q.rebar) {
        const cols = [[a0 + 0.2, b0 + 0.2], [a1 - 0.2, b0 + 0.2], [a1 - 0.2, b1 - 0.2], [a0 + 0.2, b1 - 0.2]];
        const ch = R.range(0.15, 1.3);
        for (const [ca, cb] of cols) {
          if (R.chance(0.2)) continue;
          boxF(gPlaster, L, ca - 0.1, ca + 0.1, cb - 0.1, cb + 0.1, yR, yR + ch, C.concrete, gPlaster, C.concrete, 0.9);
          rebarAt(FX(L, ca, cb), yR + ch, FZ(L, ca, cb), R.range(0.6, 1.1));
        }
      }
      if (p.solar && near && fits) {
        const sa = clamp(ta > (a0 + a1) / 2 ? a0 + 1.4 : a1 - 1.4, a0 + 1, a1 - 1), sb = (b0 + b1) / 2 - 0.5;
        for (let k = 0; k < 2; k++) {
          const aa = sa + (k - 0.5) * 1.05, x0 = FX(L, aa - 0.5, sb), z0 = FZ(L, aa - 0.5, sb), x1 = FX(L, aa + 0.5, sb), z1 = FZ(L, aa + 0.5, sb);
          const x2 = FX(L, aa + 0.5, sb + 1.8), z2 = FZ(L, aa + 0.5, sb + 1.8), x3 = FX(L, aa - 0.5, sb + 1.8), z3 = FZ(L, aa - 0.5, sb + 1.8);
          slab(gMisc, [x0, yR + 0.2, z0, x1, yR + 0.2, z1, x2, yR + 0.85, z2, x3, yR + 0.85, z3], C.solar, 1, 0, 0, 0, 0);
        }
      }
    } else {
      top = pitchedRoof(L, p, a0, a1, b0, b1, yE, cx, cz, gS, cS, near);
    }
    markLot(L, a0, a1, b0, b1, top);
    // back house (edicula), backyard tree, yard walls
    const backStart = b1;
    if (p.edicula) {
      const de = R.range(4, 6.5), ea0 = a0 + R.range(0, Math.max(0, (a1 - a0) - 5)), ea1 = Math.min(a1, ea0 + R.range(4.5, 8));
      const eb1 = L.dep - 0.2, eb0 = eb1 - de, yh = BASE + 2.8;
      const g = wallGeo(brickSide), c = cS;
      const ex = FX(L, (ea0 + ea1) / 2, (eb0 + eb1) / 2), ez = FZ(L, (ea0 + ea1) / 2, (eb0 + eb1) / 2);
      if (near) facadeF(L, ea1, eb0, ea0, eb0, BASE, 1, 2.8, ex, ez, true, (k, j) => (j === 0 ? 1 : 2), () => [g, c]);
      else blankF(g, L, ea0, eb0, ea1, eb0, BASE, yh, yh, ex, ez, c);
      blankF(g, L, ea1, eb0, ea1, eb1, BASE, yh, yh, ex, ez, c);
      blankF(g, L, ea1, eb1, ea0, eb1, BASE, yh, yh, ex, ez, c);
      blankF(g, L, ea0, eb1, ea0, eb0, BASE, yh, yh, ex, ez, c);
      const u = uC();
      gRoof.quad(FX(L, ea0, eb0), yh, FZ(L, ea0, eb0), FX(L, ea1, eb0), yh, FZ(L, ea1, eb0), FX(L, ea1, eb1), yh, FZ(L, ea1, eb1),
        FX(L, ea0, eb1), yh, FZ(L, ea0, eb1), 0, 1, 0, vary(R, p.laje, 0.1), 1, 1, u, RBAND.laje[0], u + (ea1 - ea0) / 8, RBAND.laje[1]);
      let et = yh;
      if (ea1 - ea0 > 2.4 && R.chance(0.4)) et = tankAt(FX(L, (ea0 + ea1) / 2, eb0 + de / 2), yh, FZ(L, (ea0 + ea1) / 2, eb0 + de / 2), L.dist);
      markLot(L, ea0, ea1, eb0, eb1, et);
    }
    if (p.tree) {
      const bEnd = p.edicula ? L.dep - 7 : L.dep - 1;
      if (bEnd - backStart > 3) {
        const r = Math.min(R.range(2, 4.2), L.w * 0.45 + 1);
        treeAt(FX(L, R.range(-L.w / 4, L.w / 4), R.range(backStart + 2, bEnd)), FZ(L, 0, 0) * 0 + FZ(L, R.range(-L.w / 4, L.w / 4) * 0, R.range(backStart + 2, bEnd)), r);
      }
    }
    if (near && L.dist < Q.yardWalls) {
      const h = R.range(1.6, 2.1), cw = R.chance(0.5) ? lin(R.pick(P.reboco)) : p.paint, gw = R.chance(0.3) ? gBrick : gPlaster;
      const cwc = gw === gBrick ? p.brickTint : cw;
      if (b1 < L.dep - 0.5) {
        boxF(gw, L, L.w / 2 - 0.12, L.w / 2, p.gapR > 0 ? 0 : b1, L.dep, BASE, BASE + h, cwc, gw, cwc, 0.7);
        boxF(gw, L, -L.w / 2, L.w / 2, L.dep - 0.12, L.dep, BASE, BASE + h, cwc, gw, cwc, 0.7);
      }
      if (p.setback > 0) {
        boxF(gw, L, -L.w / 2, L.w / 2 - 3, 0, 0.15, BASE, BASE + h * 0.9, cwc, gw, cwc, 0.7);
      }
    }
  }

  function pitchedRoof(L, p, a0, a1, b0, b1, yE, cx, cz, gS, cS, near) {
    const tile = p.roof === "tile", shed = p.roof === "fibre-shed";
    const slope = tile ? R.range(0.34, 0.45) : R.range(0.14, 0.24), o = 0.4;
    const col = tile ? vary(R, lin(R.pick(P.tile)), 0.08) : vary(R, lin(R.pick(P.fibre)), 0.08);
    const band = tile ? RBAND.tile : RBAND.fibre, tw = tile ? 3 : 2;
    const under = scl(col, 0.35);
    const pt = (a, b, y) => [FX(L, a, b), y, FZ(L, a, b)];
    const plane = (A, B, Cc, D, along) => {
      const q = [...A, ...B, ...Cc, ...D];
      const u = uC();
      slab(gRoof, q, col, 1, u, band[0], u + along / tw, band[1]);
      if (near) slab(gRoof, q, under, 1, 0, RBAND.laje[0], 0.01, RBAND.laje[0] + 0.01, true);
    };
    if (shed) {
      // single slope: high at the front, low at the back
      const rise = (b1 - b0) * slope, yF = yE + rise;
      blankF(gS, L, a1, b0, a1, b1, BASE, yF, yE, cx, cz, cS);
      blankF(gS, L, a0, b1, a0, b0, BASE, yE, yF, cx, cz, cS);
      blankF(gS, L, a1, b1, a0, b1, BASE, yE, yE, cx, cz, cS);
      blankF(gS, L, a0, b0, a1, b0, yE, yF, yF, cx, cz, gS === gBrick ? cS : p.paint, 1);
      plane(pt(a0 - o, b0 - o, yF + o * slope), pt(a1 + o, b0 - o, yF + o * slope), pt(a1 + o, b1 + o, yE - o * slope), pt(a0 - o, b1 + o, yE - o * slope), a1 - a0 + 2 * o);
      return yF + 0.2;
    }
    const alongB = R.chance(0.6);
    if (alongB) {
      const am = (a0 + a1) / 2, rise = ((a1 - a0) / 2) * slope, yR = yE + rise;
      for (const b of [b0, b1]) {
        blankF(gS, L, a0, b, am, b, yE, yE, yR, cx, cz, cS, 1);
        blankF(gS, L, am, b, a1, b, yE, yR, yE, cx, cz, cS, 1);
      }
      plane(pt(a0 - o, b0 - o, yE - o * slope), pt(am, b0 - o, yR), pt(am, b1 + o, yR), pt(a0 - o, b1 + o, yE - o * slope), b1 - b0 + 2 * o);
      plane(pt(a1 + o, b0 - o, yE - o * slope), pt(am, b0 - o, yR), pt(am, b1 + o, yR), pt(a1 + o, b1 + o, yE - o * slope), b1 - b0 + 2 * o);
      return yR + 0.1;
    }
    const bm = (b0 + b1) / 2, rise = ((b1 - b0) / 2) * slope, yR = yE + rise;
    for (const a of [a0, a1]) {
      blankF(gS, L, a, b0, a, bm, yE, yE, yR, cx, cz, cS, 1);
      blankF(gS, L, a, bm, a, b1, yE, yR, yE, cx, cz, cS, 1);
    }
    plane(pt(a0 - o, b0 - o, yE - o * slope), pt(a1 + o, b0 - o, yE - o * slope), pt(a1 + o, bm, yR), pt(a0 - o, bm, yR), a1 - a0 + 2 * o);
    plane(pt(a0 - o, b1 + o, yE - o * slope), pt(a1 + o, b1 + o, yE - o * slope), pt(a1 + o, bm, yR), pt(a0 - o, bm, yR), a1 - a0 + 2 * o);
    return yR + 0.1;
  }

  function circle(g, x, y, z, r, c, n = 14) {
    const pts = [];
    for (let i = 0; i < n; i++) pts.push([x + r * Math.cos((i / n) * 6.283), z + r * Math.sin((i / n) * 6.283)]);
    g.poly(pts, y, c);
  }

  function emitGalpao(L) {
    const p = L.plan, near = L.dist < Q.near;
    const a0 = -L.w / 2 + 0.2, a1 = L.w / 2 - 0.2, b0 = R.range(0, 2.5), b1 = Math.min(L.dep - 1.5, b0 + R.range(18, 32));
    const yE = BASE + p.h, cx = FX(L, 0, (b0 + b1) / 2), cz = FZ(L, 0, (b0 + b1) / 2);
    if (near) facadeF(L, a0, b0, a1, b0, BASE, 1, 3, cx, cz, true, (k, j) => (j % 3 === 1 ? 1 : 3), () => [gPlaster, p.paint || p.color]);
    blankF(gPlaster, L, a0, b0, a1, b0, near ? BASE + 3 : BASE, yE, yE, cx, cz, p.color, near ? 1 : 0.62);
    blankF(gPlaster, L, a1, b0, a1, b1, BASE, yE, yE, cx, cz, p.color);
    blankF(gPlaster, L, a1, b1, a0, b1, BASE, yE, yE, cx, cz, p.color);
    blankF(gPlaster, L, a0, b1, a0, b0, BASE, yE, yE, cx, cz, p.color);
    const q = { ...p, roof: "fibre-gable" };
    const top = pitchedRoofForced(L, q, a0, a1, b0, b1, yE, cx, cz, gPlaster, p.color, near);
    markLot(L, a0, a1, b0, b1, top);
  }
  function pitchedRoofForced(L, p, a0, a1, b0, b1, yE, cx, cz, gS, cS, near) {
    // galpao: low gable along the depth
    const slope = 0.13, o = 0.5, col = vary(R, lin(R.pick(P.fibre)), 0.1), band = RBAND.fibre;
    const am = (a0 + a1) / 2, yR = yE + ((a1 - a0) / 2) * slope;
    const pt = (a, b, y) => [FX(L, a, b), y, FZ(L, a, b)];
    for (const b of [b0, b1]) {
      blankF(gS, L, a0, b, am, b, yE, yE, yR, cx, cz, cS, 1);
      blankF(gS, L, am, b, a1, b, yE, yR, yE, cx, cz, cS, 1);
    }
    for (const s of [-1, 1]) {
      const ae = s < 0 ? a0 - o : a1 + o, u = uC();
      const q = [...pt(ae, b0 - o, yE - o * slope), ...pt(am, b0 - o, yR), ...pt(am, b1 + o, yR), ...pt(ae, b1 + o, yE - o * slope)];
      slab(gRoof, q, col, 1, u, band[0], u + (b1 - b0) / 2, band[1]);
      if (near) slab(gRoof, q, scl(col, 0.3), 1, 0, RBAND.laje[0], 0.01, RBAND.laje[0] + 0.01, true);
    }
    void p;
    return yR;
  }

  function emitTower(L) {
    const p = L.plan, near = L.dist < Q.near;
    const a0 = -L.w / 2 + 1.5, a1 = L.w / 2 - 1.5, b0 = 3, b1 = Math.min(L.dep - 3, b0 + R.range(13, 22));
    const fh = 2.9, yE = BASE + p.n * fh, par = 1.0, yTop = yE + par;
    const cx = FX(L, (a0 + a1) / 2, (b0 + b1) / 2), cz = FZ(L, (a0 + a1) / 2, (b0 + b1) / 2);
    const sides = [[a0, b0, a1, b0], [a1, b0, a1, b1], [a1, b1, a0, b1], [a0, b1, a0, b0]];
    const pat = [R.int(0, 3), R.int(0, 3)];
    for (const [aA, bA, aB, bB] of sides) {
      facadeF(L, aA, bA, aB, bB, BASE, p.n, fh, cx, cz, near, (k, j) => (k === 0 ? 2 : pat[j % 2]), () => [gTower, p.color]);
      blankF(gTower, L, aA, bA, aB, bB, yE, yTop, yTop, cx, cz, p.color, 1);
    }
    const u = uC();
    gRoof.quad(FX(L, a0, b0), yE + 0.6, FZ(L, a0, b0), FX(L, a1, b0), yE + 0.6, FZ(L, a1, b0), FX(L, a1, b1), yE + 0.6, FZ(L, a1, b1),
      FX(L, a0, b1), yE + 0.6, FZ(L, a0, b1), 0, 1, 0, vary(R, C.laje[1][1], 0.1), 1, 1, u, RBAND.laje[0], u + (a1 - a0) / 8, RBAND.laje[1]);
    const ma = R.range(a0 + 2, a1 - 5), mb = R.range(b0 + 2, b1 - 5);
    boxF(gTower, L, ma, ma + 3, mb, mb + 3.5, yE, yE + 3.2, scl(p.color, 0.95), gRoof, vary(R, C.laje[0][1], 0.1));
    boxF(gTower, L, ma + 0.2, ma + 2.8, mb + 0.3, mb + 3.2, yE + 3.2, yE + 4.8, scl(p.color, 0.9), gRoof, vary(R, C.laje[0][1], 0.1), 1);
    markLot(L, a0, a1, b0, b1, yE + 5);
  }

  function emitTyreShop(L) {
    const p = L.plan, a0 = -L.w / 2, a1 = L.w / 2, b0 = R.range(8.5, 10.5), b1 = Math.min(L.dep - 2, b0 + R.range(7, 10));
    const yE = BASE + 3.2, cx = FX(L, 0, (b0 + b1) / 2), cz = FZ(L, 0, (b0 + b1) / 2);
    facadeF(L, a0, b0, a1, b0, BASE, 1, 3.2, cx, cz, true, () => 3, () => [gPlaster, p.paint]);
    blankF(gPlaster, L, a1, b0, a1, b1, BASE, yE, yE, cx, cz, p.paint);
    blankF(gPlaster, L, a1, b1, a0, b1, BASE, yE, yE, cx, cz, p.paint);
    blankF(gPlaster, L, a0, b1, a0, b0, BASE, yE, yE, cx, cz, p.paint);
    const u = uC();
    gRoof.quad(FX(L, a0, b0), yE, FZ(L, a0, b0), FX(L, a1, b0), yE, FZ(L, a1, b0), FX(L, a1, b1), yE, FZ(L, a1, b1),
      FX(L, a0, b1), yE, FZ(L, a0, b1), 0, 1, 0, p.laje, 1, 1, u, RBAND.laje[0], u + L.w / 8, RBAND.laje[1]);
    if (R.chance(0.6)) tankAt(FX(L, a1 - 1.3, b1 - 1.3), yE, FZ(L, a1 - 1.3, b1 - 1.3), L.dist);
    // the yard in front: stacks of used tyres, some lying about, an awning
    const yaw = Math.atan2(L.sz, L.sx);
    let n = 0;
    for (let a = a0 + 0.7; a < a1 - 0.6; a += 0.82) {
      for (let b = 0.9; b < b0 - 0.7; b += 0.82) {
        if (R.chance(0.42)) continue;
        const h = R.int(1, 7), x = FX(L, a + R.range(-0.1, 0.1), b), z = FZ(L, a + R.range(-0.1, 0.1), b);
        for (let k = 0; k < h; k++) tyres.add(x + R.range(-0.04, 0.04), BASE + 0.11 + k * 0.215, z + R.range(-0.04, 0.04), 0, 1, 1, 1, [1, 1, 1], R.range(-0.05, 0.05), R.range(-0.05, 0.05));
        n++;
      }
    }
    for (let k = 0; k < 6; k++) {   // a few leaning against the wall
      const a = R.range(a0 + 0.6, a1 - 0.6), x = FX(L, a, b0 - 0.25), z = FZ(L, a, b0 - 0.25);
      tyres.add(x, BASE + 0.42, z, yaw, 1, 1, 1, [1, 1, 1], Math.PI / 2 - 0.25, 0);
    }
    void n;
    slab(gMisc, [FX(L, a0, b0), yE - 0.5, FZ(L, a0, b0), FX(L, a1, b0), yE - 0.5, FZ(L, a1, b0), FX(L, a1, b0 - 2.2), yE - 0.9, FZ(L, a1, b0 - 2.2),
      FX(L, a0, b0 - 2.2), yE - 0.9, FZ(L, a0, b0 - 2.2)], lin("#c9d0d4"), 1, 0, 0, 0, 0);
    emitYard(L, lin("#7d7a74"));
    L.sitePos = new THREE.Vector3(FX(L, 0, b0 / 2), BASE + 0.8, FZ(L, 0, b0 / 2));
    L.siteR = Math.max(4, Math.hypot(L.w, b0) / 2);
    markLot(L, a0, a1, 0, b1, yE + 1);
  }

  function emitScrap(L) {
    const a0 = -L.w / 2, a1 = L.w / 2, dep = L.dep;
    const rusty = () => vary(R, R.pick([C.rust, lin("#5e4a3a"), lin("#6f6258"), lin("#8a5a36"), lin("#4a4e52"), lin("#7a7f84")]), 0.15);
    // corrugated perimeter fence
    const h = 2.4, fc = vary(R, lin("#8a8378"), 0.1);
    boxF(gPlaster, L, a0, a1, 0, 0.12, BASE, BASE + h, fc, gPlaster, fc, 0.7);
    boxF(gPlaster, L, a0, a0 + 0.12, 0, dep, BASE, BASE + h, fc, gPlaster, fc, 0.7);
    boxF(gPlaster, L, a1 - 0.12, a1, 0, dep, BASE, BASE + h, fc, gPlaster, fc, 0.7);
    boxF(gPlaster, L, a0, a1, dep - 0.12, dep, BASE, BASE + h, fc, gPlaster, fc, 0.7);
    // a shed at the back
    const sb0 = dep - 7;
    boxF(gBrick, L, a0 + 0.2, a0 + 7, sb0, dep - 0.2, BASE, BASE + 3, [1, 0.95, 0.9], null);
    slab(gRoof, [FX(L, a0, sb0 - 0.4), BASE + 3.3, FZ(L, a0, sb0 - 0.4), FX(L, a0 + 7.4, sb0 - 0.4), BASE + 3.3, FZ(L, a0 + 7.4, sb0 - 0.4),
      FX(L, a0 + 7.4, dep), BASE + 2.8, FZ(L, a0 + 7.4, dep), FX(L, a0, dep), BASE + 2.8, FZ(L, a0, dep)], vary(R, lin("#7d6a5a"), 0.1), 1, 0, RBAND.fibre[0], 3, RBAND.fibre[1]);
    // wrecked car bodies, piles of scrap, drums, tyres
    const yaw = Math.atan2(L.sz, L.sx);
    for (let k = 0; k < 5; k++) {
      const a = R.range(a0 + 2.5, a1 - 2.5), b = R.range(3, sb0 - 2.5);
      const x = FX(L, a, b), z = FZ(L, a, b), y = yaw + R.range(-0.8, 0.8), c = rusty();
      boxW(gMisc, x, BASE, z, 2.0, 0.38, 0.85, y, c);
      boxW(gMisc, x - Math.cos(y) * 0.3, BASE + 0.76, z - Math.sin(y) * 0.3, 1.0, 0.25, 0.75, y, scl(c, 0.8));
    }
    for (let k = 0; k < 70; k++) {
      const a = R.range(a0 + 0.8, a1 - 0.8), b = R.range(1, sb0 - 0.5), x = FX(L, a, b), z = FZ(L, a, b);
      const s = R.range(0.2, 0.8);
      boxW(gMisc, x, BASE + R.range(0, 0.6), z, s, s * R.range(0.3, 0.8), s * R.range(0.4, 1), R() * 6.28, rusty());
    }
    for (let k = 0; k < 14; k++) {
      const x = FX(L, R.range(a0 + 1, a1 - 1), R.range(1, sb0 - 1)), z2 = FZ(L, R.range(a0 + 1, a1 - 1), R.range(1, sb0 - 1));
      tyres.add(x, BASE + 0.1, z2, 0, 1, 1, 1, [1, 1, 1], R.range(-0.3, 0.3), R.range(-0.3, 0.3));
    }
    emitYard(L, lin("#6a5845"));
    L.sitePos = new THREE.Vector3(L.cx, BASE + 1, L.cz);
    L.siteR = Math.max(8, Math.min(14, Math.hypot(L.w, L.dep) / 2.4));
    markLot(L, a0, a1, 0, dep, BASE + 3.5);
  }

  function emitPool(L) {
    const p = L.plan, b1 = p.setback + p.depth;
    const room = L.dep - b1;
    const len = Math.min(R.range(5, 8), room - 3), wid = Math.min(R.range(2.6, 3.8), L.w - 2.4);
    const ca = R.range(-L.w / 2 + wid / 2 + 1.1, L.w / 2 - wid / 2 - 1.1), cb = b1 + 1.4 + len / 2;
    const st = C.stone, e = 0.9, y = BASE + 0.12;
    const pts = (a0, a1, b0, b1_) => [FX(L, a0, b0_(b0)), y, FZ(L, a0, b0), FX(L, a1, b0), y, FZ(L, a1, b0), FX(L, a1, b1_), y, FZ(L, a1, b1_), FX(L, a0, b1_), y, FZ(L, a0, b1_)];
    const b0_ = (v) => v;
    const ha = wid / 2, hb = len / 2;
    // surround as four flat strips, then the water
    for (const [a0, a1, b0, bb1] of [[ca - ha - e, ca + ha + e, cb - hb - e, cb - hb], [ca - ha - e, ca + ha + e, cb + hb, cb + hb + e],
      [ca - ha - e, ca - ha, cb - hb, cb + hb], [ca + ha, ca + ha + e, cb - hb, cb + hb]]) {
      const q = pts(a0, a1, b0, bb1);
      gMisc.quad(...q, 0, 1, 0, st, 1, 1, 0, 0, 0, 0);
    }
    const q = pts(ca - ha, ca + ha, cb - hb, cb + hb);
    q[1] = q[4] = q[7] = q[10] = y - 0.03;
    gWater.quad(...q, 0, 1, 0, vary(R, C.pool, 0.08), 1, 1, 0, 0, 0, 0);
    L.sitePos = new THREE.Vector3(FX(L, ca, cb), y - 0.03, FZ(L, ca, cb));
    L.siteR = Math.max(3, Math.hypot(len, wid) / 2 + 0.8);
  }

  /* ----- run the lots ----- */
  for (const L of lots) {
    const p = L.plan;
    if (L.hero) continue;
    if (L.drop) { if (L.dist < Q.yardDetail) emitYard(L, vary(R, C.earth, 0.15)); continue; }
    if (p.type === "house") {
      if (L.dist < Q.yardDetail || p.yard) emitYard(L, vary(R, p.yard, 0.06));
      emitHouse(L);
      if (L.site === "pool") emitPool(L);
      if (L.site === "tarp" && p.tarpYard) {
        const b = p.setback + p.depth + R.range(2.5, 4), a = R.range(-L.w / 4, L.w / 4);
        const x = FX(L, a, b), z = FZ(L, a, b);
        L.sitePos = new THREE.Vector3(x, tarpAt(x, BASE, z, R.range(2.8, 4), R.range(2.2, 3.2), R() * 3, 0.6), z);
      }
    } else if (p.type === "galpao") { emitYard(L, vary(R, lin("#85817a"), 0.05)); emitGalpao(L); }
    else if (p.type === "tower") { emitYard(L, vary(R, lin("#7f7b74"), 0.05)); emitTower(L); }
    else if (p.type === "tyre") emitTyreShop(L);
    else if (p.type === "scrap") emitScrap(L);
    else if (p.type === "vacant") {
      emitYard(L, vary(R, R.chance(0.5) ? C.earth : C.grass, 0.15));
      if (R.chance(0.6)) treeAt(L.cx + R.range(-2, 2), L.cz + R.range(-2, 2), R.range(1.8, 3.5));
      if (L.dist < Q.near) for (let k = 0; k < 8; k++) boxW(gMisc, L.cx + R.range(-3, 3), BASE, L.cz + R.range(-6, 6), R.range(0.2, 0.7), R.range(0.1, 0.35), R.range(0.2, 0.6), R() * 6, vary(R, lin("#8a8070"), 0.2));
    }
  }

  lap("lots");
  /* ----- hero house: two storeys, a flat roof (laje) at y = 0, plaster below and bare brick above ----- */
  {
    const L = heroLot || { x: -0.5, z: 8.5, fx: 0, fz: 1, sx: 1, sz: 0, w: 9, dep: 33.4, dist: 8 };
    L.x = -0.5; L.z = HERO.z1; L.fx = 0; L.fz = 1; L.sx = 1; L.sz = 0;
    const a0 = HERO.x0 + 0.5, a1 = HERO.x1 + 0.5, b0 = 0, b1 = HERO.z1 - HERO.z0;   // a = x + 0.5, b = 8.5 - z
    const yS = -0.18, cx = (HERO.x0 + HERO.x1) / 2, cz = (HERO.z0 + HERO.z1) / 2;
    const paint = lin("#e9d79c"), brick = [1, 0.96, 0.92];
    const layer = (k) => (k === 0 ? [gPlaster, paint] : [gBrick, brick]);
    facadeF(L, a0, b0, a1, b0, BASE, 2, (yS - BASE) / 2, cx, cz, true, (k, j) => (k === 0 ? [0, 1, 2][j] : [0, 3, 1][j]), layer);
    facadeF(L, a1, b1, a0, b1, BASE, 2, (yS - BASE) / 2, cx, cz, true, (k, j) => (k === 0 ? 2 : [1, 2, 0, 1][j]), () => [gBrick, brick]);
    blankF(gBrick, L, a1, b0, a1, b1, BASE, yS, yS, cx, cz, brick);
    blankF(gBrick, L, a0, b1, a0, b0, BASE, yS, yS, cx, cz, brick);
    // the roof: slab with a raw concrete parapet, uv in metres / 5
    const hc = [1, 1, 1], ht = [1.04, 1.04, 1.04], pH = 0.42, t = 0.14;
    const X0 = HERO.x0 - 0.05, X1 = HERO.x1 + 0.05, Z0 = HERO.z0 - 0.05, Z1 = HERO.z1 + 0.05;
    const hq = (x0, z0, x1, z1, y, c = hc) => gHero.quad(x0, y, z0, x1, y, z0, x1, y, z1, x0, y, z1, 0, 1, 0, c, 1, 1, x0 / 5, z0 / 5, x1 / 5, z1 / 5);
    hq(X0 + t, Z0 + t, X1 - t, Z1 - t, 0);
    const outer = [[X0, Z0], [X1, Z0], [X1, Z1], [X0, Z1]], inner = [[X0 + t, Z0 + t], [X1 - t, Z0 + t], [X1 - t, Z1 - t], [X0 + t, Z1 - t]];
    for (let i = 0; i < 4; i++) {
      const o0 = outer[i], o1 = outer[(i + 1) % 4], i0 = inner[i], i1 = inner[(i + 1) % 4];
      const lo = Math.hypot(o1[0] - o0[0], o1[1] - o0[1]) / 5, li = Math.hypot(i1[0] - i0[0], i1[1] - i0[1]) / 5;
      wall(gHero, o0[0], o0[1], o1[0], o1[1], yS - 0.04, pH, pH, cx, cz, hc, 0.85, 1, 0, lo, 0, 0.12);
      wall(gHero, i0[0], i0[1], i1[0], i1[1], 0, pH, pH, cx, cz, hc, 0.6, 1, 0, li, 0.3, 0.38, true);
      gHero.quad(o0[0], pH, o0[1], o1[0], pH, o1[1], i1[0], pH, i1[1], i0[0], pH, i0[1], 0, 1, 0, ht, 1, 1, 0, 0.5, lo, 0.53);
    }
    // stair housing on the far corner, door facing the tank
    const sx0 = 2.3, sx1 = HERO.x1 - t, sz0 = HERO.z0 + t, sz1 = -2.55, sh = 2.25, sc = lin("#a9a59c");
    const scx = (sx0 + sx1) / 2, scz = (sz0 + sz1) / 2;
    const S = { x: 0, z: 0, fx: 0, fz: 1, sx: 1, sz: 0 };
    wall(gPlaster, sx0, sz1, sx0, sz0, 0, sh, sh, scx, scz, sc, 0.7, 1, 0.254, 0.496, BAND.B[0] + 0.04, BAND.B[1]);
    blankF(gPlaster, S, sx0, -sz1, sx1, -sz1, 0, sh, sh, scx, scz, sc, 0.7);
    blankF(gPlaster, S, sx1, -sz1, sx1, -sz0, 0, sh, sh, scx, scz, sc, 0.7);
    blankF(gPlaster, S, sx1, -sz0, sx0, -sz0, 0, sh, sh, scx, scz, sc, 0.7);
    hq(sx0 - 0.12, sz0 - 0.05, sx1 + 0.05, sz1 + 0.12, sh + 0.1, [0.95, 0.95, 0.95]);
    wall(gHero, sx0 - 0.12, sz1 + 0.12, sx0 - 0.12, sz0 - 0.05, sh, sh + 0.1, sh + 0.1, scx, scz, hc, 1, 1, 0, 0.4, 0, 0.02);
    wall(gHero, sx0 - 0.12, sz1 + 0.12, sx1 + 0.05, sz1 + 0.12, sh, sh + 0.1, sh + 0.1, scx, scz, hc, 1, 1, 0, 0.4, 0, 0.02);
    // rebar starter bars at three column heads on the parapet
    for (const [x, z] of [[HERO.x0 + 0.08, HERO.z0 + 0.08], [HERO.x1 - 0.08, HERO.z1 - 0.08], [HERO.x0 + 0.08, HERO.z1 - 0.08]]) {
      rebarAt(x, pH, z, R.range(0.75, 1.15));
    }
    // backyard: cement, a clothes-line post, a tree at the back
    if (heroLot) {
      emitYard(heroLot, lin("#8b877f"));
      treeAt(-1.5, HERO.z0 - 15, 3.2);
    }
    HG.mark(HERO.x0, HERO.z0, HERO.x1, HERO.z1, sh + 0.2);
  }

  /* ----- blocks: sidewalks, curbs, inner ground; park; pitch; street trees, poles, parked cars ----- */
  for (const B of blocks) {
    const [cx, cz] = centroid(B.poly);
    gBlock.poly(B.poly, BASE, C.sidewalk, 1);
    for (let i = 0; i < B.poly.length; i++) {
      const p = B.poly[i], q = B.poly[(i + 1) % B.poly.length], l = Math.hypot(q[0] - p[0], q[1] - p[1]);
      if (l < 0.01) continue;
      wall(gBlock, p[0], p[1], q[0], q[1], GROUND_Y, BASE, BASE, cx, cz, C.curb, 0.7, 1, 0, 0, 0, 0);
    }
    const kind = B.kind;
    const innerCol = kind === "park" ? C.parkGrass : kind === "field" ? lin("#8a6a4c") : kind === "vacant" ? vary(R, C.earth, 0.15) : vary(R, lin("#6a5e4c"), 0.1);
    gInner.poly(B.inner, BASE, innerCol, 1);
    if (kind === "park") emitPark(B);
    if (kind === "field") emitField(B);
    if (kind === "vacant") {
      const n = Math.floor(B.area / 600);
      for (let k = 0; k < n; k++) {
        const x = cx + R.range(-20, 20), z = cz + R.range(-20, 20);
        if (inHP(B.hp, x, z, 2)) treeAt(x, z, R.range(1.8, 3.5));
      }
    }
    // street-side things, along each outer edge
    const streetTrees = R.chance(0.42);
    for (let i = 0; i < B.poly.length; i++) {
      const p = B.poly[i], q = B.poly[(i + 1) % B.poly.length], l = Math.hypot(q[0] - p[0], q[1] - p[1]);
      if (l < 20) continue;
      const dx = (q[0] - p[0]) / l, dz = (q[1] - p[1]) / l;
      let nx = -dz, nz = dx;
      if ((cx - p[0]) * nx + (cz - p[1]) * nz < 0) { nx = -nx; nz = -nz; }   // inward
      const mid = Math.hypot((p[0] + q[0]) / 2, (p[1] + q[1]) / 2);
      if (streetTrees && mid < Q.R - 100) {
        for (let s = 6 + R() * 6; s < l - 6; s += R.range(9, 15)) {
          if (R.chance(0.25)) continue;
          treeAt(p[0] + dx * s + nx * 1.1, p[1] + dz * s + nz * 1.1, R.range(1.8, 3.2));
        }
      }
      if (mid < Q.cars) {
        for (let s = 8; s < l - 8; s += 5.6) {
          if (!R.chance(0.33)) continue;
          const x = p[0] + dx * s - nx * 1.35, z = p[1] + dz * s - nz * 1.35;
          const c = vary(R, R.wpick([[30, lin("#e8e8e6")], [24, lin("#a8abae")], [14, lin("#1c1d1f")], [10, lin("#5c6066")],
            [8, lin("#9a1d1a")], [5, lin("#1f3f78")], [3, lin("#c8b48a")], [3, lin("#2f5a3a")]]), 0.06);
          cars.add(x, GROUND_Y, z, -Math.atan2(dz, dx) + (R.chance(0.5) ? Math.PI : 0), 1, 1, 1, c);
        }
      }
      if (mid < Q.poles && ((i + Math.round(B.u0)) & 1) === 0) {
        let prev = null;
        for (let s = 3 + R() * 5; s < l - 3; s += R.range(28, 36)) {
          const x = p[0] + dx * s + nx * 0.4, z = p[1] + dz * s + nz * 0.4;
          poles.add(x, GROUND_Y, z, -Math.atan2(-nz, -nx), 1, 1, 1, [1, 1, 1]);
          if (prev) for (const [h, sag, off] of [[8.35, 0.5, -0.6], [8.35, 0.6, 0.6], [7.4, 0.85, 0.1]]) {
            const ax = prev[0] + nx * off, az = prev[1] + nz * off, bx = x + nx * off, bz = z + nz * off;
            for (let k = 0; k < 6; k++) {
              const t0 = k / 6, t1 = (k + 1) / 6;
              wires.push(ax + (bx - ax) * t0, GROUND_Y + h - sag * 4 * t0 * (1 - t0), az + (bz - az) * t0,
                ax + (bx - ax) * t1, GROUND_Y + h - sag * 4 * t1 * (1 - t1), az + (bz - az) * t1);
            }
          }
          prev = [x, z];
        }
      }
    }
  }

  function emitPark(B) {
    const [cx, cz] = centroid(B.inner);
    const U = B.U, V = B.V, Lu = B.u1 - B.u0 - 2 * SW, Lv = B.v1 - B.v0 - 2 * SW;
    const P2 = (u, v) => [cx + U[0] * u + V[0] * v, cz + U[1] * u + V[1] * v];
    // paths: a cross and a ring
    const pathQ = (u0, v0, u1, v1) => {
      const a = P2(u0, v0), b = P2(u1, v0), c = P2(u1, v1), d = P2(u0, v1);
      gYard.quad(a[0], BASE, a[1], b[0], BASE, b[1], c[0], BASE, c[1], d[0], BASE, d[1], 0, 1, 0, C.path, 1, 1, 0, 0, 0, 0);
    };
    pathQ(-Lu / 2, -1.6, Lu / 2, 1.6);
    pathQ(-1.6, -Lv / 2, 1.6, Lv / 2);
    // pond, off-centre in one quadrant
    const pu = (R.chance(0.5) ? 1 : -1) * Lu * 0.24, pv = (R.chance(0.5) ? 1 : -1) * Lv * 0.2;
    const [px, pz] = P2(pu, pv), ra = Math.min(Lu * 0.17, 17), rb = Math.min(Lv * 0.2, 10);
    const bank = [], water = [];
    for (let i = 0; i < 28; i++) {
      const t = (i / 28) * 6.283, k = 1 + 0.12 * Math.sin(3 * t + 1) + 0.08 * Math.sin(5 * t + 2);
      const u = Math.cos(t) * ra * k, v = Math.sin(t) * rb * k;
      water.push([px + U[0] * u + V[0] * v, pz + U[1] * u + V[1] * v]);
      bank.push([px + U[0] * u * 1.0 + V[0] * v * 1.0 + (U[0] * Math.cos(t) + V[0] * Math.sin(t)) * 1.6,
        pz + U[1] * u + V[1] * v + (U[1] * Math.cos(t) + V[1] * Math.sin(t)) * 1.6]);
    }
    gYard.poly(bank, BASE, lin("#6a5a40"), 1);
    gWater.poly(water, BASE + 0.02, C.pondWater, 1);
    sites.push({ kind: "pond", pos: new THREE.Vector3(px, BASE + 0.02, pz), r: Math.max(3, ra + 1), dist: Math.hypot(px, pz) });
    // trees, avoiding the pond and the paths; a few yellow ipes
    for (let k = 0; k < 70; k++) {
      const u = R.range(-Lu / 2 + 3, Lu / 2 - 3), v = R.range(-Lv / 2 + 3, Lv / 2 - 3);
      if (Math.abs(u) < 3.5 || Math.abs(v) < 3.5) continue;
      if (((u - pu) / (ra + 4)) ** 2 + ((v - pv) / (rb + 4)) ** 2 < 1) continue;
      const [x, z] = P2(u, v);
      treeAt(x, z, R.range(2.2, 4.8), BASE, R.chance(0.08) ? "ipe" : null);
    }
    // a kiosk at the crossing
    boxW(gPlaster, cx, BASE, cz, 1.6, 1.3, 1.6, Math.atan2(U[1], U[0]), lin("#d8c8a0"));
    const ky = BASE + 2.6;
    const kp = [P2(-2.3, -2.3), P2(2.3, -2.3), P2(2.3, 2.3), P2(-2.3, 2.3)];
    gRoof.quad(kp[0][0], ky, kp[0][1], kp[1][0], ky, kp[1][1], kp[2][0], ky, kp[2][1], kp[3][0], ky, kp[3][1], 0, 1, 0, lin("#a8583c"), 1, 1, 0, RBAND.tile[0], 1, RBAND.tile[1]);
  }
  function emitField(B) {
    const [cx, cz] = centroid(B.inner);
    const U = B.U, V = B.V, Lu = Math.min(B.u1 - B.u0 - 14, 100), Lv = Math.min(B.v1 - B.v0 - 14, 64);
    const P2 = (u, v) => [cx + U[0] * u + V[0] * v, cz + U[1] * u + V[1] * v];
    const line = (u0, v0, u1, v1) => {
      const a = P2(u0, v0), b = P2(u1, v0), c = P2(u1, v1), d = P2(u0, v1);
      gYard.quad(a[0], BASE, a[1], b[0], BASE, b[1], c[0], BASE, c[1], d[0], BASE, d[1], 0, 1, 0, C.line, 1, 1, 0, 0, 0, 0);
    };
    const w = 0.12;
    line(-Lu / 2, -Lv / 2, Lu / 2, -Lv / 2 + w); line(-Lu / 2, Lv / 2 - w, Lu / 2, Lv / 2);
    line(-Lu / 2, -Lv / 2, -Lu / 2 + w, Lv / 2); line(Lu / 2 - w, -Lv / 2, Lu / 2, Lv / 2); line(-w / 2, -Lv / 2, w / 2, Lv / 2);
    for (const s of [-1, 1]) {
      const [gx, gz] = P2(s * (Lu / 2 - 0.3), 0);
      boxW(gMisc, gx, BASE, gz, 0.06, 1.1, 3.6, Math.atan2(U[1], U[0]), C.white);
    }
    for (let k = 0; k < 14; k++) {
      const s = R.chance(0.5) ? 1 : -1, [x, z] = P2(R.range(-Lu / 2, Lu / 2), s * (Lv / 2 + 4));
      if (inHP(B.hp, x, z, 2)) treeAt(x, z, R.range(2, 3.5));
    }
  }

  lap("blocks");
  /* ----- sites list ----- */
  for (const L of siteLots) {
    if (!L.sitePos) continue;
    sites.push({ kind: L.site === "scrap" || L.site === "tyre" ? "listed" : L.site, pos: L.sitePos, r: Math.max(3, L.siteR || 3),
      dist: Math.hypot(L.sitePos.x, L.sitePos.z),
      label: L.site === "scrap" ? "ferro-velho" : L.site === "tyre" ? "borracharia" : undefined });
  }

  /* ----- the mosquito's flight: wanders out from the tank and ends by a house 330-410 m away ----- */
  const flightPath = (() => {
    const start = new THREE.Vector3(-0.15, 2.08, -0.68);
    const want = Math.atan2(0.6, 0.8);   // roughly across the wide shot
    const cand = lots.filter((L) => !L.drop && L.plan.type === "house" && L.plan.roof === "flat" && !L.site && L.dist > 330 && L.dist < 405);
    cand.sort((a, b) => {
      const da = Math.abs(Math.atan2(Math.sin(Math.atan2(a.cz, a.cx) - want), Math.cos(Math.atan2(a.cz, a.cx) - want)));
      const db = Math.abs(Math.atan2(Math.sin(Math.atan2(b.cz, b.cx) - want), Math.cos(Math.atan2(b.cz, b.cx) - want)));
      return da - db;
    });
    const T = cand[Math.min(cand.length - 1, R.int(0, 4))];
    const end = T ? [FX(T, 0, 0.6), FZ(T, 0, 0.6)] : [300, 220];
    const endTop = T ? HG.query(end[0], end[1], 1) : BASE;
    const dx = end[0] - start.x, dz = end[1] - start.z, D = Math.hypot(dx, dz), ux = dx / D, uz = dz / D;
    const N = 13, ph1 = R.range(0, 6.28), ph2 = R.range(0, 6.28), A = 0.16 * D;
    const pts = [start.clone()];
    for (let i = 1; i <= N; i++) {
      const t = Math.pow(i / N, 1.45);
      const lat = i === N ? 0 : A * Math.sin(Math.PI * t) * (0.65 * Math.sin(2 * Math.PI * 1.3 * t + ph1) + 0.35 * Math.sin(2 * Math.PI * 2.4 * t + ph2));
      const x = start.x + ux * D * t - uz * lat, z = start.z + uz * D * t + ux * lat;
      pts.push(new THREE.Vector3(x, 0, z));
    }
    // heights: clear the local roofs by 2.5-7 m, smooth, and keep the start gentle
    const clearAt = (x, z, r) => Math.max(HG.query(x, z, r), GROUND_Y);
    for (let i = 1; i <= N; i++) {
      const p = pts[i];
      p.y = clearAt(p.x, p.z, 7) + (i === N ? 2.2 : R.range(3, 6.5));
    }
    pts[1].y = Math.max(pts[1].y, 3.2);
    pts[N].y = Math.max(endTop + 2.2, pts[N].y - 1.5);
    for (let pass = 0; pass < 3; pass++) {
      for (let i = 2; i < N; i++) {
        const avg = (pts[i - 1].y + 2 * pts[i].y + pts[i + 1].y) / 4;
        pts[i].y = Math.max(avg, clearAt(pts[i].x, pts[i].z, 6) + 2.5);
      }
    }
    // check the spline itself against roofs and trees; lift the control points where it dips
    for (let it = 0; it < 8; it++) {
      const curve = new THREE.CatmullRomCurve3(pts);
      let bad = false;
      const S = 500, v = new THREE.Vector3();
      for (let k = 0; k <= S; k++) {
        const u = k / S;
        curve.getPoint(u, v);
        if (Math.hypot(v.x, v.z) < 6) continue;
        const need = clearAt(v.x, v.z, 2.5) + 1.8;
        if (v.y < need) {
          bad = true;
          const i = Math.min(N, Math.max(1, Math.round(u * N)));
          for (const j of [i - 1, i, i + 1]) if (j >= 1 && j <= N) pts[j].y += (need - v.y) * 0.7 + 0.3;
        }
      }
      if (!bad) break;
    }
    return pts;
  })();

  lap("flight");
  /* ----- materials and meshes ----- */
  const std = (o) => patchMaterial(new THREE.MeshStandardMaterial(o));
  const texWall = wallAtlas(false), texBrick = wallAtlas(true), texRoof = roofAtlas(), texHero = heroTexture();
  lap("textures");
  const ground = std({ color: new THREE.Color().setRGB(...C.asphalt), roughness: 0.96, metalness: 0 });
  ground.userData.ground = true;
  const blockMat = std({ vertexColors: true, roughness: 0.92 });
  blockMat.userData.ground = true;
  const innerMat = std({ vertexColors: true, roughness: 0.95, polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -2 });
  innerMat.userData.ground = true;
  const yardMat = std({ vertexColors: true, roughness: 0.95, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -4 });
  yardMat.userData.ground = true;
  const plasterMat = std({ vertexColors: true, map: texWall, roughness: 0.9 });
  const brickMat = std({ vertexColors: true, map: texBrick, roughness: 0.93 });
  const towerMat = std({ vertexColors: true, map: texWall, roughness: 0.82 });
  const roofMat = std({ vertexColors: true, map: texRoof, roughness: 0.9 });
  const heroMat = std({ color: new THREE.Color().setRGB(0.19, 0.178, 0.165), map: texHero, roughness: 0.92, vertexColors: true });
  const waterMat = std({ vertexColors: true, roughness: 0.06, metalness: 0, envMapIntensity: 1.4, polygonOffset: true, polygonOffsetFactor: -3, polygonOffsetUnits: -6 });
  const miscMat = std({ vertexColors: true, roughness: 0.8 });
  const polyMat = std({ color: 0xffffff, roughness: 0.55, metalness: 0 });
  const leafMat = std({ color: 0xffffff, roughness: 0.92 });
  const barkMat = std({ color: 0xffffff, roughness: 0.95 });
  const carMat = std({ vertexColors: true, roughness: 0.45, metalness: 0.1 });
  const rubberMat = std({ color: new THREE.Color().setRGB(0.018, 0.018, 0.02), roughness: 0.85 });
  const poleMat = std({ color: new THREE.Color().setRGB(0.42, 0.41, 0.39), roughness: 0.9 });
  const wireMat = patchMaterial(new THREE.LineBasicMaterial({ color: 0x1a1a1a, transparent: true, opacity: 0.6 }));

  const group = new THREE.Group();
  group.name = "City";
  const add = (m, name) => { if (m) { m.name = name; group.add(m); } };
  const gm = new THREE.Mesh(new THREE.CircleGeometry(6000, 64).rotateX(-Math.PI / 2).translate(0, GROUND_Y, 0), ground);
  gm.receiveShadow = true;
  add(gm, "Ground");
  add(gBlock.mesh(blockMat, false), "Sidewalks");
  add(gInner.mesh(innerMat, false), "BlockGround");
  add(gYard.mesh(yardMat, false), "Yards");
  add(gPlaster.mesh(plasterMat), "WallsPlaster");
  add(gBrick.mesh(brickMat), "WallsBrick");
  add(gTower.mesh(towerMat), "Towers");
  add(gRoof.mesh(roofMat), "Roofs");
  add(gHero.mesh(heroMat), "HeroRoof");
  add(gWater.mesh(waterMat, false), "Water");
  add(gMisc.mesh(miscMat), "Clutter");
  add(tanks[2].mesh(tankGeo(2), polyMat), "TanksNear");
  add(tanks[1].mesh(tankGeo(1), polyMat), "TanksMid");
  add(tanks[0].mesh(tankGeo(0), polyMat), "TanksFar");
  add(openTanks.mesh(openTankGeo(), patchMaterial(new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.55, side: THREE.DoubleSide }))), "OpenTanks");
  add(lids.mesh(lidGeo(), polyMat), "Lids");
  add(treesC.mesh(canopyGeo(1, 4), leafMat), "TreesClose");
  add(treesN.mesh(canopyGeo(0, 3), leafMat), "TreesNear");
  add(treesM.mesh(canopyGeo(0, 1), leafMat), "TreesMid");
  add(treesF.mesh(canopyGeo(-1, 1), leafMat), "TreesFar");
  add(trunks.mesh(new THREE.CylinderGeometry(0.1, 0.16, 1, 5, 1, true).translate(0, 0.5, 0), barkMat), "Trunks");
  add(cars.mesh(carGeo(), carMat), "Cars");
  add(tyres.mesh(new THREE.TorusGeometry(0.31, 0.105, 5, 10).rotateX(Math.PI / 2), rubberMat), "Tyres");
  add(poles.mesh(poleGeo(), poleMat), "Poles");
  if (wires.length) {
    const wg = new THREE.BufferGeometry();
    wg.setAttribute("position", new THREE.Float32BufferAttribute(wires, 3));
    add(new THREE.LineSegments(wg, wireMat), "Wires");
  }
  // InstancedMesh colours default to white material; trunks and the like carry their colour per instance
  lap("meshes");
  group.userData.stats = { lots: lots.length, blocks: blocks.length, districts: seeds.length, ms: tm };
  return { group, sites, flightPath, groundY: GROUND_Y };
}
