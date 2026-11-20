// Prototype 7, El Niño scene: the still water inside the tank.
// The water carries a glowing image of the Pacific seen from space (NOAA OISST v2.1 sea-surface-temperature
// anomaly, the Niño 3.4 box lit), a drop falls from the lid, ripples break the image up, and the Aedes larvae
// hanging at the surface show once the glow fades.
//
//   const pw = makePacificWater({ sst: window.TAMPA.sst, waterMesh });
//   scene.add(pw.group);
//   pw.update(time, { reveal, dropAt });            // every frame; pure in its arguments, so scrubbing works
//
// Draw calls added: larvae (1 mesh), pendant drop + falling drop + crown (3 meshes, at most 2 visible at once),
// splash droplets (1 instanced mesh). The water mesh keeps its draw call but becomes transparent (premultiplied,
// no depth write: the larvae under it read through).
import * as THREE from "three";

const DEG = Math.PI / 180;
const LMAX = 16;                                   // larvae: uniform arrays are sized for this many
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const seg = (x, a, b) => clamp((x - a) / (b - a));
const smooth = (t) => t * t * (3 - 2 * t);

function mulberry32(a) {
  return () => {
    a |= 0; a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
const hash2 = (i, k) => mulberry32((i * 7919 + k * 104729 + 13) | 0)();

/* ---------- the globe: an orthographic Earth drawn once to a canvas ---------- */
// Prototype 6's ramp (anomaly in °C to display colour): teal for cold, near-black at zero, embers to cream.
function ramp(a) {
  const C = [[.310, .702, .784], [.122, .333, .408], [.078, .090, .098], [.20, .105, .07],
    [.47, .17, .075], [.91, .314, .122], [1.0, .62, .30], [1.0, .93, .80]];
  const mix = (p, q, t) => [p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t, p[2] + (q[2] - p[2]) * t];
  if (a < -1.5) return mix(C[0], C[1], clamp((a + 3) / 1.5));
  if (a < 0) return mix(C[1], C[2], (a + 1.5) / 1.5);
  if (a < 1) return mix(C[2], C[3], a);
  if (a < 2) return mix(C[3], C[4], a - 1);
  if (a < 3) return mix(C[4], C[5], a - 2);
  if (a < 4) return mix(C[5], C[6], a - 3);
  return mix(C[6], C[7], clamp(a - 4));
}

const GLOBE_K = 0.84;                              // globe radius as a fraction of the canvas half-width

async function drawGlobe(sst, lon0, lat0, S) {
  const img = new Image();
  img.src = sst.uri;
  await img.decode();
  const g = document.createElement("canvas");
  g.width = sst.w; g.height = sst.h;
  const gx = g.getContext("2d", { willReadFrequently: true });
  gx.drawImage(img, 0, 0);
  const raw = gx.getImageData(0, 0, sst.w, sst.h).data;
  const n = sst.w * sst.h, an = new Float32Array(n), sea = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    const v = raw[i * 4];
    sea[i] = v === 255 ? 0 : 1;
    an[i] = v === 255 ? 0 : v / (sst.scale || 25.4) + (sst.offset ?? -5);
  }
  // a softened land mask, so coasts come out rounded instead of in 0.5° steps
  const soft = Float32Array.from(sea), tmpb = new Float32Array(n);
  for (let pass = 0; pass < 2; pass++) {
    for (let j = 0; j < sst.h; j++) for (let i = 0; i < sst.w; i++) {
      const o = j * sst.w;
      tmpb[o + i] = (soft[o + ((i + sst.w - 1) % sst.w)] + 2 * soft[o + i] + soft[o + ((i + 1) % sst.w)]) / 4;
    }
    for (let j = 0; j < sst.h; j++) for (let i = 0; i < sst.w; i++) {
      const a = Math.max(0, j - 1), b = Math.min(sst.h - 1, j + 1);
      soft[j * sst.w + i] = (tmpb[a * sst.w + i] + 2 * tmpb[j * sst.w + i] + tmpb[b * sst.w + i]) / 4;
    }
  }

  const out = document.createElement("canvas");
  out.width = out.height = S;
  const ctx = out.getContext("2d");
  const im = ctx.createImageData(S, S), px = im.data;
  const bright = ctx.createImageData(S, S), bp = bright.data;
  const c = S / 2, R = c * GLOBE_K;
  const cl = Math.cos(lat0 * DEG), sl = Math.sin(lat0 * DEG);
  const land = [0.118, 0.106, 0.094], coastC = [0.46, 0.41, 0.35];
  for (let y = 0; y < S; y++) {
    for (let x = 0; x < S; x++) {
      const p = ((x + 0.5) - c) / R, q = (c - (y + 0.5)) / R;   // q up = north, p right = east
      const r2 = p * p + q * q;
      let col;
      if (r2 > 1) {
        // thin pale atmosphere just outside the limb
        const t = Math.sqrt(r2) - 1;
        if (t > 0.18) continue;
        const h = Math.exp(-t / 0.010) * 0.55 + Math.exp(-t / 0.045) * 0.14;
        col = [0.55 * h, 0.70 * h, 0.95 * h];
      } else {
        const pz = Math.sqrt(1 - r2);
        const xx = pz * cl - q * sl, zz = q * cl + pz * sl;
        let lon = Math.atan2(p, xx) / DEG + lon0;
        const lat = Math.asin(clamp(zz, -1, 1)) / DEG;
        lon = ((lon + 540) % 360) - 180;
        // bilinear over the 0.5° grid; the anomaly is averaged over sea cells only
        let fx = (lon - sst.lon0) / sst.step, fy = (sst.lat0 - lat) / sst.step;
        fx = ((fx % sst.w) + sst.w) % sst.w; fy = clamp(fy, 0, sst.h - 1.001);
        const i0 = Math.floor(fx), i1 = (i0 + 1) % sst.w, j0 = Math.floor(fy), j1 = j0 + 1;
        const tx = fx - i0, ty = fy - j0;
        const w00 = (1 - tx) * (1 - ty), w10 = tx * (1 - ty), w01 = (1 - tx) * ty, w11 = tx * ty;
        const k00 = j0 * sst.w + i0, k10 = j0 * sst.w + i1, k01 = j1 * sst.w + i0, k11 = j1 * sst.w + i1;
        const fs = w00 * sea[k00] + w10 * sea[k10] + w01 * sea[k01] + w11 * sea[k11];
        const fsb = w00 * soft[k00] + w10 * soft[k10] + w01 * soft[k01] + w11 * soft[k11];
        const om = smooth(seg(fsb, 0.36, 0.64));
        const a = fs > 1e-4 ? (w00 * sea[k00] * an[k00] + w10 * sea[k10] * an[k10] + w01 * sea[k01] * an[k01]
          + w11 * sea[k11] * an[k11]) / fs : 0;
        // the Niño 3.4 neighbourhood stays lit, the rest of the ocean dims a little (prototype 6's focus)
        const dq = Math.max(Math.abs(lon + 145) - 25, 0), dl = Math.max(Math.abs(lat) - 5, 0);
        const spot = Math.exp(-(dq * dq + dl * dl) / (2 * 18 * 18));
        const dim = 1 - 0.5 * (1 - (0.3 + 0.7 * spot));
        const s = ramp(a);
        const hot = smooth(seg(a, 1.2, 3.5)) * spot;
        const so = [(s[0] + 0.25 * hot) * dim, (s[1] + 0.105 * hot) * dim, (s[2] + 0.03 * hot) * dim];
        col = [land[0] + (so[0] - land[0]) * om, land[1] + (so[1] - land[1]) * om, land[2] + (so[2] - land[2]) * om];
        // faint coast where the softened land mask crosses one half
        const coast = Math.exp(-(((fsb - 0.5) / 0.07) ** 2)) * 0.30;
        // a whisper of graticule (every 30°) so it reads as a sphere
        const dLon = Math.abs(lon / 30 - Math.round(lon / 30)) * 30, dLat = Math.abs(lat / 30 - Math.round(lat / 30)) * 30;
        const grid = (Math.exp(-((dLon / 0.22) ** 2)) + Math.exp(-((dLat / 0.22) ** 2))) * 0.045;
        for (let k = 0; k < 3; k++) col[k] += coastC[k] * coast + [0.45, 0.55, 0.7][k] * grid;
        // limb darkening and the inner edge of the atmosphere
        const limb = 0.42 + 0.58 * Math.pow(pz, 0.7), atm = Math.pow(1 - pz, 4) * 0.55;
        col = [col[0] * limb + 0.30 * atm, col[1] * limb + 0.38 * atm, col[2] * limb + 0.50 * atm];
      }
      const o = (y * S + x) * 4;
      px[o] = clamp(col[0]) * 255; px[o + 1] = clamp(col[1]) * 255; px[o + 2] = clamp(col[2]) * 255; px[o + 3] = 255;
      // what blooms: the warm tongue and the rim
      const lum = Math.max(col[0], col[1], col[2]);
      const b = Math.max(0, lum - 0.26) / Math.max(lum, 1e-3) * 1.6;
      bp[o] = clamp(col[0] * b) * 255; bp[o + 1] = clamp(col[1] * b) * 255; bp[o + 2] = clamp(col[2] * b) * 255; bp[o + 3] = 255;
    }
  }
  // black outside so the bloom layers add over a defined background
  for (let i = 3; i < px.length; i += 4) { if (px[i] === 0) { px[i] = 255; bp[i] = 255; } }
  ctx.putImageData(im, 0, 0);

  // bloom: the bright pass blurred by repeated halving, added back at a few scales
  const bc = document.createElement("canvas");
  bc.width = bc.height = S;
  bc.getContext("2d").putImageData(bright, 0, 0);
  let src = bc;
  const layers = [];
  for (let s = S / 2; s >= S / 64; s /= 2) {
    const d = document.createElement("canvas");
    d.width = d.height = s;
    const dx = d.getContext("2d");
    dx.imageSmoothingEnabled = true; dx.imageSmoothingQuality = "high";
    dx.drawImage(src, 0, 0, s, s);
    layers.push(d);
    src = d;
  }
  ctx.globalCompositeOperation = "lighter";
  ctx.imageSmoothingEnabled = true; ctx.imageSmoothingQuality = "high";
  const weights = { [S / 4]: 0.22, [S / 8]: 0.28, [S / 16]: 0.30, [S / 32]: 0.26, [S / 64]: 0.2 };
  for (const d of layers) {
    const w = weights[d.width];
    if (!w) continue;
    ctx.globalAlpha = w;
    ctx.drawImage(d, 0, 0, S, S);
  }
  ctx.globalAlpha = 1;
  ctx.globalCompositeOperation = "source-over";
  return out;
}

/* ---------- larvae: one merged mesh, bent in the vertex shader ---------- */
// Template in millimetres. Local frame: +X along the body towards the head, +Y dorsal, +Z lateral.
// The siphon tip (which touches the surface) is the origin.
function larvaTemplate() {
  const P = [], N = [], C = [], S = [], I = [];
  const col = { body: [0.42, 0.37, 0.30], thorax: [0.47, 0.41, 0.33], head: [0.16, 0.12, 0.085],
    siphon: [0.10, 0.08, 0.06], pap: [0.62, 0.58, 0.50], hair: [0.20, 0.17, 0.14] };
  const BETA = 38 * DEG;                           // siphon bent dorsally from the body axis
  const LS = 0.85;                                 // siphon length
  const J = [LS * Math.cos(BETA), -LS * Math.sin(BETA), 0];
  const LB = 6.0, TOTAL = LS + LB;
  const V3 = (x, y, z) => new THREE.Vector3(x, y, z);

  // a tube along sample points; each sample: position, radius, colour, s (0 tail .. 1 head)
  function tube(samples, M = 10, flat = 0.86) {
    const base = P.length / 3;
    const pts = samples.map((q) => V3(...q.p));
    for (let i = 0; i < samples.length; i++) {
      const a = pts[Math.max(0, i - 1)], b = pts[Math.min(samples.length - 1, i + 1)];
      const t = b.clone().sub(a).normalize();
      const nrm = V3(0, 1, 0).sub(t.clone().multiplyScalar(t.y)).normalize();
      const bin = t.clone().cross(nrm).normalize();
      const { r, c, s } = samples[i];
      for (let k = 0; k < M; k++) {
        const th = (k / M) * Math.PI * 2;
        const dir = nrm.clone().multiplyScalar(Math.cos(th) * flat).add(bin.clone().multiplyScalar(Math.sin(th)));
        const nn = nrm.clone().multiplyScalar(Math.cos(th) / flat).add(bin.clone().multiplyScalar(Math.sin(th))).normalize();
        const p = pts[i].clone().add(dir.multiplyScalar(r));
        P.push(p.x, p.y, p.z); N.push(nn.x, nn.y, nn.z); C.push(...c); S.push(s);
      }
    }
    for (let i = 0; i < samples.length - 1; i++) {
      for (let k = 0; k < M; k++) {
        const a = base + i * M + k, b = base + i * M + ((k + 1) % M), c = a + M, d = b + M;
        I.push(a, c, b, b, c, d);
      }
    }
    // end caps: fans to the axis points
    const cap = (i, flip) => {
      const ci = P.length / 3;
      const p = pts[i], t = pts[Math.min(samples.length - 1, i + 1)].clone().sub(pts[Math.max(0, i - 1)]).normalize();
      P.push(p.x, p.y, p.z); N.push(...(flip ? t.toArray() : t.clone().negate().toArray()));
      C.push(...samples[i].c); S.push(samples[i].s);
      for (let k = 0; k < M; k++) {
        const a = base + i * M + k, b = base + i * M + ((k + 1) % M);
        if (flip) I.push(ci, a, b); else I.push(ci, b, a);
      }
    };
    cap(0, false); cap(samples.length - 1, true);
  }
  // a thin cone (hair, papilla, mouth brush)
  function cone(from, dir, len, r, c, s, sides = 4) {
    const base = P.length / 3;
    const d = V3(...dir).normalize();
    const u = Math.abs(d.y) < 0.9 ? V3(0, 1, 0) : V3(1, 0, 0);
    const e1 = u.clone().cross(d).normalize(), e2 = d.clone().cross(e1);
    const o = V3(...from);
    for (let k = 0; k < sides; k++) {
      const th = (k / sides) * Math.PI * 2;
      const rd = e1.clone().multiplyScalar(Math.cos(th)).add(e2.clone().multiplyScalar(Math.sin(th)));
      const p = o.clone().add(rd.clone().multiplyScalar(r));
      P.push(p.x, p.y, p.z); N.push(rd.x, rd.y, rd.z); C.push(...c); S.push(s);
    }
    const tip = o.clone().add(d.clone().multiplyScalar(len));
    P.push(tip.x, tip.y, tip.z); N.push(d.x, d.y, d.z); C.push(...c); S.push(s);
    for (let k = 0; k < sides; k++) I.push(base + k, base + ((k + 1) % sides), base + sides);
  }

  // siphon: short, stout, dark
  const sip = [];
  for (let i = 0; i <= 8; i++) {
    const u = i / 8;
    const r = i === 0 ? 0.05 : 0.11 + 0.09 * u;
    sip.push({ p: [J[0] * u, J[1] * u, 0], r, c: col.siphon, s: (LS * u) / TOTAL });
  }
  tube(sip, 8, 1);

  // body: anal segment (tail, behind the siphon base), abdomen, thorax, head
  const ANAL = [-0.78, -0.62, 0];
  const body = [];
  for (let i = 0; i <= 5; i++) {                   // anal segment
    const u = 1 - i / 5;
    body.push({ p: [J[0] + ANAL[0] * 0.55 * u, J[1] + ANAL[1] * 0.55 * u, 0],
      r: i === 0 ? 0.06 : 0.15 + 0.05 * (1 - u), c: col.body, s: LS / TOTAL });
  }
  const NB = 90;
  for (let i = 1; i <= NB; i++) {
    const b = (i / NB) * LB;
    let r, c = col.body;
    if (b < 0.35) r = 0.22 + 0.08 * (b / 0.35);
    else if (b < 3.55) {
      r = 0.31 + 0.15 * ((b - 0.35) / 3.2);
      const k = (b - 0.35) / (3.2 / 7);
      const dist = Math.abs(k - Math.round(k)) * (3.2 / 7);
      r *= 1 - 0.14 * Math.exp(-((dist / 0.07) ** 2));          // constrictions between segments
    } else if (b < 4.95) {
      r = 0.46 + 0.31 * Math.pow(Math.sin((Math.PI * (b - 3.55)) / 1.4), 0.7);
      c = col.thorax;
      if (b > 4.75) r = 0.46 - 0.06 * seg(b, 4.75, 4.95) + 0.31 * Math.pow(Math.sin((Math.PI * (b - 3.55)) / 1.4), 0.7);
    } else {
      const e = Math.sqrt(Math.max(0, 1 - ((b - 5.5) / 0.5) ** 2));
      r = Math.max(0.40 * (1 - smooth(seg(b, 4.95, 5.25))), 0.5 * e);
      if (i === NB) r = 0.03;
      c = b > 5.08 ? col.head : col.thorax;
    }
    body.push({ p: [J[0] + b, J[1], 0], r, c, s: (LS + b) / TOTAL });
  }
  tube(body, 10, 0.86);

  // anal papillae: four short pale lobes at the tail
  const tail = [J[0] + ANAL[0] * 0.55, J[1] + ANAL[1] * 0.55, 0];
  for (const [dy, dz] of [[0.25, 0.3], [0.25, -0.3], [-0.2, 0.32], [-0.2, -0.32]]) {
    cone(tail, [ANAL[0], ANAL[1] + dy, dz], 0.42, 0.06, col.pap, LS / TOTAL, 5);
  }
  // setae: lateral tufts on the thorax and abdomen, mouth brushes and antennae on the head
  for (const sd of [1, -1]) {
    for (const [b, len, back] of [[3.9, 0.75, -0.2], [4.3, 0.85, 0.1], [4.7, 0.7, 0.35]]) {
      cone([J[0] + b, J[1] + 0.1, sd * 0.6], [back, 0.15, sd], len, 0.018, col.hair, (LS + b) / TOTAL, 3);
    }
    for (const b of [0.7, 1.6, 2.5, 3.2]) {
      cone([J[0] + b, J[1], sd * 0.36], [-0.3, 0.1, sd], 0.5, 0.014, col.hair, (LS + b) / TOTAL, 3);
    }
    cone([J[0] + 5.85, J[1] - 0.05, sd * 0.25], [0.8, -0.15, sd * 0.7], 0.32, 0.07, col.head, 1, 5);   // mouth brush
    cone([J[0] + 5.7, J[1] + 0.25, sd * 0.25], [0.9, 0.25, sd * 0.4], 0.45, 0.025, col.head, 1, 3);   // antenna
  }
  return { P, N, C, S, I, length: TOTAL };
}

/* ---------- the module ---------- */
export function makePacificWater({
  sst, waterMesh,
  center = [-0.17, 0.02],                          // world x, z of the globe centre on the water
  radius = 0.19,                                   // globe radius on the water, m
  north = [1, 0],                                  // world xz direction that is north
  lon0 = -118, lat0 = -4,
  dropFrom = new THREE.Vector3(-0.16, 0.9634, -0.06),  // a point on the lid's underside (raycast in tampa.glb)
  glow = 1.05,                                     // emissive gain of the globe
  lightDir = [-4.5, 2.6, 2.2],                     // towards the key light (app.js's key.position)
  envReflect = 0.04,                               // share of the scene environment the water mirrors
  larvaCount = 14,
  larvaLength = 0.007,
  larvaSpots = null,                               // optional [[x, z, headingDeg, tiltDeg], ...]
  textureSize = 1536,
  seed = 7,
} = {}) {
  const group = new THREE.Group();
  group.name = "PacificWater";
  waterMesh.geometry.computeBoundingBox();
  const bb = waterMesh.geometry.boundingBox.clone().applyMatrix4(waterMesh.matrixWorld);
  const surfY = (bb.min.y + bb.max.y) / 2 || 0.62;
  const nv = new THREE.Vector2(north[0], north[1]).normalize();

  /* ----- globe texture ----- */
  // the placeholder has the final size: three r170 allocates texture storage once, so a later canvas of another
  // size would never upload (the globe stayed black whenever the first frame came before the decode)
  const blank = document.createElement("canvas");
  blank.width = blank.height = textureSize;
  const globeTex = new THREE.CanvasTexture(blank);
  globeTex.colorSpace = THREE.SRGBColorSpace;
  globeTex.anisotropy = 8;
  globeTex.wrapS = globeTex.wrapT = THREE.ClampToEdgeWrapping;
  const ready = drawGlobe(sst, lon0, lat0, textureSize).then((cv) => {
    globeTex.image = cv;
    globeTex.needsUpdate = true;
    return true;
  });

  /* ----- drop timing (s after dropAt) ----- */
  const SWELL = 0.6, FALL = 0.7, IMPACT = SWELL + FALL;
  const DROP_R = 0.002;                            // 4 mm across
  const impactXZ = new THREE.Vector2(dropFrom.x, dropFrom.z);
  const gSlow = (2 * (dropFrom.y - DROP_R * 2.7 - surfY)) / (FALL * FALL);   // slow-motion gravity

  /* ----- larvae placement ----- */
  const rnd = mulberry32(seed);
  const spots = [];
  if (larvaSpots) for (const s of larvaSpots.slice(0, LMAX)) spots.push({ x: s[0], z: s[1], psi: s[2] * DEG, alpha: (s[3] ?? 38) * DEG });
  else {
    // the part of the water a camera in the gap sees: a wedge opening away from the gap
    // most of them where the sunlight through the gap reaches the water, so they read as pale bodies
    const Ld = new THREE.Vector3(...lightDir).normalize();
    const sunlit = (x, z) => {
      const k = (0.885 - surfY) / Ld.y, hx = x + Ld.x * k, hz = z + Ld.z * k;
      return Math.hypot(hx, hz) < 0.70 && Math.hypot(hx - 0.28, hz) > 0.815;
    };
    const want = Math.min(larvaCount, LMAX), wantLit = Math.round(want * 0.6);
    let tries = 0;
    while (spots.length < want && tries++ < 6000) {
      const x = -0.40 + rnd() * 0.62, z = (rnd() * 2 - 1) * 0.3;
      if (Math.abs(z - 0.02) > 0.05 + 0.5 * (x + 0.40)) continue;
      if (tries < 4000 && spots.length < wantLit && !sunlit(x, z)) continue;
      if (Math.hypot(x, z) > 0.6) continue;
      if (spots.some((s) => Math.hypot(s.x - x, s.z - z) < 0.045)) continue;
      spots.push({ x, z, psi: rnd() * Math.PI * 2, alpha: (30 + rnd() * 15) * DEG });
    }
  }
  const NL = spots.length;
  const T = larvaTemplate();
  const sc = (larvaLength / T.length);             // template mm -> m at the requested length
  const nV = T.P.length / 3;
  const pos = new Float32Array(NL * nV * 3), nor = new Float32Array(NL * nV * 3), colA = new Float32Array(NL * nV * 3);
  const sA = new Float32Array(NL * nV), idA = new Float32Array(NL * nV);
  const idx = [];
  const larvae = [];
  const tmp = new THREE.Vector3(), tn = new THREE.Vector3();
  spots.forEach((s, li) => {
    const ca = Math.cos(s.alpha), sa = Math.sin(s.alpha);
    const bw = new THREE.Vector3(ca * Math.cos(s.psi), -sa, ca * Math.sin(s.psi));     // body axis, head down
    const dw = new THREE.Vector3(sa * Math.cos(s.psi), ca, sa * Math.sin(s.psi));      // dorsal
    const lw = new THREE.Vector3().crossVectors(bw, dw).normalize();
    const roll = (rnd() - 0.5) * 0.6;                                                  // a little roll
    const dw2 = dw.clone().multiplyScalar(Math.cos(roll)).addScaledVector(lw, Math.sin(roll));
    const lw2 = new THREE.Vector3().crossVectors(bw, dw2).normalize();
    const m = new THREE.Matrix3().set(bw.x, dw2.x, lw2.x, bw.y, dw2.y, lw2.y, bw.z, dw2.z, lw2.z);
    const anchor = new THREE.Vector3(s.x, surfY - 0.00015, s.z);
    for (let v = 0; v < nV; v++) {
      tmp.set(T.P[v * 3], T.P[v * 3 + 1], T.P[v * 3 + 2]).multiplyScalar(sc).applyMatrix3(m).add(anchor);
      tn.set(T.N[v * 3], T.N[v * 3 + 1], T.N[v * 3 + 2]).applyMatrix3(m).normalize();
      const o = (li * nV + v) * 3;
      pos[o] = tmp.x; pos[o + 1] = tmp.y; pos[o + 2] = tmp.z;
      nor[o] = tn.x; nor[o + 1] = tn.y; nor[o + 2] = tn.z;
      colA[o] = T.C[v * 3]; colA[o + 1] = T.C[v * 3 + 1]; colA[o + 2] = T.C[v * 3 + 2];
      sA[li * nV + v] = T.S[v]; idA[li * nV + v] = li;
    }
    for (const i of T.I) idx.push(i + li * nV);
    larvae.push({ anchor, lat: lw2, axis: bw, period: 5.5 + rnd() * 7, off: rnd() * 20, idle: rnd() * 6.28 });
  });
  const lgeo = new THREE.BufferGeometry();
  lgeo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  lgeo.setAttribute("normal", new THREE.BufferAttribute(nor, 3));
  lgeo.setAttribute("color", new THREE.BufferAttribute(colA, 3));
  lgeo.setAttribute("aS", new THREE.BufferAttribute(sA, 1));
  lgeo.setAttribute("aId", new THREE.BufferAttribute(idA, 1));
  lgeo.setIndex(idx);
  lgeo.computeBoundingSphere();
  lgeo.boundingSphere.radius += 0.04;              // room for the dives

  const LU = {
    uLv: { value: Array.from({ length: LMAX }, () => new THREE.Vector4()) },
    uLat: { value: Array.from({ length: LMAX }, (_, i) => (larvae[i] ? larvae[i].lat.clone() : new THREE.Vector3(1, 0, 0))) },
    uAx: { value: Array.from({ length: LMAX }, (_, i) => (larvae[i] ? larvae[i].axis.clone() : new THREE.Vector3(0, -1, 0))) },
    uLen: { value: larvaLength },
    uSurf: { value: surfY },
    uReveal: { value: 1 },
  };
  // Drawn after the water (which writes no depth) and blended by depth: as if seen through a few
  // millimetres of clear water, while the tank floor below stays hidden by the near-opaque surface.
  const larvaMat = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.42, metalness: 0, transparent: true });
  larvaMat.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, LU);
    sh.vertexShader = sh.vertexShader
      .replace("#include <common>", `#include <common>
        attribute float aS; attribute float aId;
        uniform vec4 uLv[${LMAX}]; uniform vec3 uLat[${LMAX}]; uniform vec3 uAx[${LMAX}];
        uniform float uLen;
        varying float vWY; varying float vS;`)
      .replace("#include <beginnormal_vertex>", `#include <beginnormal_vertex>
        int lid = int(aId + 0.5);
        vec4 LV = uLv[lid]; vec3 LAT = uLat[lid]; vec3 LAX = uAx[lid];
        // S-shaped lateral wriggle; the siphon end stays pinned to the surface
        float env = smoothstep(0.05, 0.55, aS);
        float wk = 6.2832 * 0.95;
        float wph = wk * aS - LV.y;
        float wz = LV.x * env * sin(wph);
        float wdz = LV.x * env * wk * cos(wph) / uLen;
        objectNormal = normalize(objectNormal - wdz * LAX * dot(LAT, objectNormal));`)
      .replace("#include <begin_vertex>", `#include <begin_vertex>
        transformed += LAT * wz + LAX * LV.z;
        vWY = transformed.y; vS = aS;`);
    sh.fragmentShader = sh.fragmentShader
      .replace("#include <common>", `#include <common>
        uniform float uSurf, uReveal; varying float vWY; varying float vS;`)
      .replace("#include <lights_fragment_maps>", "#include <lights_fragment_maps>\n iblIrradiance *= 0.6;")
      .replace("#include <emissivemap_fragment>", `#include <emissivemap_fragment>
        // translucent body: light edges, a darker gut down the middle
        float rimL = 1.0 - abs(dot(normalize(vNormal), normalize(vViewPosition)));
        diffuseColor.rgb *= mix(0.7, 1.8, rimL * rimL);
        totalEmissiveRadiance += diffuseColor.rgb * (0.06 + 0.22 * rimL * rimL);`)
      .replace("#include <opaque_fragment>", `
        // the water swallows them with depth
        float dep = max(uSurf - vWY, 0.0);
        float clear = exp(-dep / 0.016);
        outgoingLight = mix(vec3(0.004, 0.010, 0.012), outgoingLight, clear);
        diffuseColor.a = (0.35 + 0.6 * clear) * (1.0 - 0.97 * uReveal);
        #include <opaque_fragment>`);
  };
  const larvaMesh = new THREE.Mesh(lgeo, larvaMat);
  larvaMesh.name = "Larvae";
  larvaMesh.receiveShadow = true;
  larvaMesh.castShadow = false;
  larvaMesh.renderOrder = 2;
  group.add(larvaMesh);

  // the twitch schedule: pure in time. Returns wriggle amplitude (m), wave phase, dive depth (m).
  const LV = { amp: 0, ph: 0, dive: 0 };
  function larvaState(i, time) {
    const L = larvae[i];
    const t = time + L.off;
    const k = Math.floor(t / L.period), tau = t - k * L.period;
    const r = hash2(i, k);
    let amp = 0.00010 * (0.6 + 0.4 * Math.sin(time * 0.7 + L.idle));   // idle sway
    let ph = time * 1.3 + L.idle;
    let dive = 0;
    const E = 1.25;                                // lashing lasts this long
    if (tau < E) {
      const env = Math.pow(Math.sin((Math.PI * tau) / E), 0.6);
      amp += larvaLength * (0.09 + 0.05 * r) * env;
      ph += tau * 6.2832 * (3.0 + r);
    }
    if (r > 0.35) {                                // most twitches end in a short dive
      const depth = 0.010 + 0.016 * hash2(i + 31, k);
      const down = 1 - Math.pow(1 - seg(tau, 0.08, 0.75), 2);
      const up = smooth(seg(tau, 0.95, 3.2));
      dive = depth * down * (1 - up);
    }
    LV.amp = amp; LV.ph = ph; LV.dive = dive;
    return LV;
  }

  /* ----- water material ----- */
  const WU = {
    uGlobe: { value: globeTex },
    uTime: { value: 0 }, uReveal: { value: 1 }, uGlow: { value: glow },
    uCenter: { value: new THREE.Vector2(center[0], center[1]) }, uRadius: { value: radius },
    uNorth: { value: nv }, uK: { value: GLOBE_K },
    uLon0: { value: lon0 * DEG }, uLat0: { value: lat0 * DEG },
    uImpact: { value: -1e4 }, uImpactPos: { value: impactXZ },
    uMen: { value: Array.from({ length: LMAX }, () => new THREE.Vector3(0, 0, 0)) },
    uNMen: { value: NL },
    // the opening the water can mirror: inside the rim circle, outside the lid circle, at lid height
    uRimR: { value: 0.70 }, uLidC: { value: new THREE.Vector2(0.28, 0) }, uLidR: { value: 0.815 }, uLidY: { value: 0.885 },
    uSky: { value: new THREE.Color(1.0, 0.78, 0.55).multiplyScalar(2.6) },
    uLightDir: { value: new THREE.Vector3(...lightDir).normalize() },
    uBeam: { value: new THREE.Color(0.010, 0.028, 0.030) },
    uEnvK: { value: envReflect },
  };
  // Inside the closed tank the environment map (a bright room) would light the water everywhere, so it is
  // turned down and the one bright thing the water can mirror, the open crescent, is traced by hand.
  const water = new THREE.MeshPhysicalMaterial({
    color: 0x050b0d, roughness: 0.03, metalness: 0, envMapIntensity: 0.22,
    transparent: true, premultipliedAlpha: true, depthWrite: false,
  });
  water.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, WU);
    sh.vertexShader = sh.vertexShader
      .replace("#include <common>", "#include <common>\nvarying vec3 vWPos;")
      .replace("#include <begin_vertex>", "#include <begin_vertex>\nvWPos = (modelMatrix * vec4(transformed, 1.0)).xyz;");
    sh.fragmentShader = sh.fragmentShader
      .replace("#include <common>", `#include <common>
        varying vec3 vWPos;
        uniform sampler2D uGlobe;
        uniform float uTime, uReveal, uGlow, uRadius, uK, uLon0, uLat0, uImpact;
        uniform vec2 uCenter, uNorth, uImpactPos;
        uniform vec3 uMen[${LMAX}];
        uniform int uNMen;
        uniform float uRimR, uLidR, uLidY;
        uniform vec2 uLidC;
        uniform vec3 uSky, uLightDir, uBeam;
        uniform float uEnvK;
        float inGap(vec2 hp) {
          return smoothstep(uRimR, uRimR - 0.03, length(hp)) * smoothstep(uLidR, uLidR + 0.03, length(hp - uLidC));
        }
        float hsh(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
        // surface slope (dh/dx, dh/dz) of the water at p: impact ripples, larva menisci, a faint stir
        vec2 meniscusSlope(vec2 p) {
          vec2 g = vec2(0.0);
          for (int i = 0; i < ${LMAX}; i++) {
            if (i >= uNMen) break;
            vec3 m = uMen[i];
            vec2 dv = p - m.xy;
            float s2 = 0.0000022;                  // meniscus radius ~1.5 mm
            g += m.z * 0.00045 * 2.0 * dv / s2 * exp(-dot(dv, dv) / s2);
          }
          return g;
        }
        // the meniscus round each siphon catches the light: a tiny bright ring marks where a larva hangs
        float meniscusGlint(vec2 p) {
          float g = 0.0;
          for (int i = 0; i < ${LMAX}; i++) {
            if (i >= uNMen) break;
            vec3 m = uMen[i];
            vec2 dv = p - m.xy;
            float d = length(dv);
            float side = 0.25 + 0.75 * max(dot(dv / max(d, 1e-5), normalize(uLightDir.xz)), 0.0);
            g += m.z * side * exp(-pow((d - 0.0010) / 0.00022, 2.0));
          }
          return g;
        }
        vec2 waterSlope(vec2 p, out float ring) {
          vec2 g = vec2(0.0);
          ring = 0.0;
          g += 0.004 * vec2(sin(p.x * 23.0 + uTime * 0.35) * cos(p.y * 17.0 - uTime * 0.27),
                            cos(p.x * 19.0 - uTime * 0.31) * sin(p.y * 29.0 + uTime * 0.22));
          float tau = uTime - uImpact;
          if (tau > 0.0 && tau < 7.0) {
            vec2 dv = p - uImpactPos;
            float d = length(dv) + 1e-5;
            float dh = 0.0;
            for (int i = 0; i < 4; i++) {
              float fi = float(i);
              float r = 0.15 * (tau - fi * 0.24);
              if (r <= 0.0) continue;
              float x = d - r;
              float sig = 0.006 + 0.010 * (tau - fi * 0.24);
              float kw = 6.2832 / (0.011 + 0.004 * fi);
              float amp = 0.00095 * exp(-tau / 1.25) * pow(0.72, fi) / sqrt(1.0 + r / 0.015);
              float gg = exp(-x * x / (sig * sig));
              dh += amp * (kw * cos(kw * x) - 2.0 * x / (sig * sig) * sin(kw * x)) * gg;
              ring += amp * kw * gg;
            }
            // the first instants: a dimple where it landed
            float c0 = exp(-tau / 0.25) * 0.0016;
            dh += c0 * (2.0 * d / 0.000036) * exp(-d * d / 0.000036);
            g += dh * dv / d;
          }
          return g;
        }
        vec2 gSlope; float gRing; vec3 gNW;`)
      .replace("#include <color_fragment>", `#include <color_fragment>
        gSlope = waterSlope(vWPos.xz, gRing);`)
      .replace("#include <normal_fragment_maps>", `#include <normal_fragment_maps>
        vec2 nSlope = gSlope + meniscusSlope(vWPos.xz);
        gNW = normalize(vec3(-nSlope.x, 1.0, -nSlope.y));
        normal = normalize((viewMatrix * vec4(gNW, 0.0)).xyz);`)
      .replace("#include <lights_fragment_maps>", `#include <lights_fragment_maps>
        radiance *= uEnvK; iblIrradiance *= uEnvK;`)
      .replace("#include <emissivemap_fragment>", `#include <emissivemap_fragment>
        {
          // the Pacific, as if reflected: globe-local coordinates (east, north) in globe radii
          vec2 rel = vWPos.xz - uCenter;
          vec2 east = vec2(-uNorth.y, uNorth.x);
          vec2 q = vec2(dot(rel, east), dot(rel, uNorth)) / uRadius;
          float sl = length(gSlope);
          q += gSlope * 0.9 + 0.004 * vec2(sin(uTime * 0.21), cos(uTime * 0.17));   // refraction-like warp, slow drift
          vec2 uv = 0.5 + 0.5 * q * uK;
          float inside = step(0.0, uv.x) * step(uv.x, 1.0) * step(0.0, uv.y) * step(uv.y, 1.0);
          vec3 earth = texture2D(uGlobe, uv).rgb * inside;
          // the Niño 3.4 box: a dashed orange line with a glow, drawn analytically on the sphere
          vec3 box = vec3(0.0);
          float r2 = dot(q, q);
          if (r2 < 1.0) {
            float pz = sqrt(1.0 - r2);
            float cl = cos(uLat0), sn = sin(uLat0);
            float xx = pz * cl - q.y * sn, zz = q.y * cl + pz * sn;
            float lon = degrees(atan(q.x, xx) + uLon0);
            lon = mod(lon + 180.0, 360.0) - 180.0;
            float lat = degrees(asin(clamp(zz, -1.0, 1.0)));
            vec2 bq = abs(vec2(lon + 145.0, lat)) - vec2(25.0, 5.0);
            float sd = length(max(bq, 0.0)) + min(max(bq.x, bq.y), 0.0);
            float dd = abs(sd);
            float fw = min(fwidth(sd), 0.6) + 0.02;   // capped: the ±180° seam would smear it
            float line = 1.0 - smoothstep(0.18, 0.18 + fw * 1.5, dd);
            float dash = smoothstep(0.30, 0.42, abs(fract((lon + lat) / 2.6 - uTime * 0.12) - 0.5) * 2.0);
            float halo = exp(-dd / 1.1) * 0.35 + exp(-dd / 3.5) * 0.10;
            float pulse = 0.78 + 0.22 * sin(uTime * 1.6);
            box = vec3(1.0, 0.541, 0.239) * (line * (1.0 - dash) * 1.3 + halo * pulse) * pow(pz, 0.5);
          }
          // faint stars in the dark around the Earth
          vec2 sc = q / 0.055;
          vec2 ci = floor(sc);
          float h = hsh(ci);
          vec2 so = vec2(hsh(ci + 7.1), hsh(ci + 3.3)) * 0.6 + 0.2;
          float star = step(0.88, h) * (h - 0.88) * 8.0 * smoothstep(0.10, 0.0, length(fract(sc) - so));
          float rr = sqrt(r2);
          star *= smoothstep(1.08, 1.2, rr) * smoothstep(2.4, 1.5, rr);
          // ripples break the image up: crests catch it, troughs scatter it
          float brk = clamp(1.0 - smoothstep(0.03, 0.45, sl) * 0.75 + gRing * 0.25, 0.0, 1.6);
          vec3 img = (earth * uGlow + box + vec3(0.65, 0.75, 0.95) * star) * brk;
          totalEmissiveRadiance += img * uReveal;
          // the crescent of daylight between rim and lid, mirrored where the surface tilts towards it
          vec3 Vw = normalize(cameraPosition - vWPos);
          vec3 Rw = reflect(-Vw, gNW);
          if (Rw.y > 0.02) {
            vec2 hp = vWPos.xz + Rw.xz * ((uLidY - vWPos.y) / Rw.y);
            float F = 0.02 + 0.98 * pow(1.0 - clamp(dot(Vw, gNW), 0.0, 1.0), 5.0);
            totalEmissiveRadiance += uSky * inGap(hp) * F;
          }
          // daylight through the gap scatters in the water below it: a soft teal pool the larvae stand out
          // against (traced back towards the sun to the lid's height)
          {
            vec2 hp = vWPos.xz + uLightDir.xz * ((uLidY - vWPos.y) / max(uLightDir.y, 0.05));
            float lit = inGap(hp);
            float pool = smoothstep(0.75, 0.0, length(vWPos.xz - vec2(-0.1, 0.0)));
            totalEmissiveRadiance += uBeam * (lit + 0.3 * pool) * (1.0 - 0.8 * uReveal);
            totalEmissiveRadiance += vec3(0.55, 0.7, 0.72) * meniscusGlint(vWPos.xz) * (0.15 + 1.1 * lit) * (1.0 - uReveal);
          }
        }`)
      .replace("#include <opaque_fragment>", `
        // translucent water: the larvae just under the surface read through; Fresnel closes it at grazing
        float fres = pow(1.0 - clamp(dot(normal, normalize(vViewPosition)), 0.0, 1.0), 5.0);
        diffuseColor.a = clamp(mix(0.9, 0.97, uReveal) + fres * 0.6, 0.0, 1.0);
        #include <opaque_fragment>`)
      .replace("#include <premultiplied_alpha_fragment>", "// radiance is not scaled by alpha: the surface reflects at full strength");
  };
  waterMesh.material = water;

  /* ----- drop, crown, splash droplets ----- */
  const DU = { uReveal: { value: 1 } };
  // water bead (drop, droplets, jet) or thin sheet (crown): no transmission pass, the look is faked: a bright
  // Fresnel rim, a sharp highlight from the gap, the light focused on the far side, and the glow below
  function beadMaterial(sheet, clear = sheet) {
    const m = new THREE.MeshPhysicalMaterial({
      color: 0x0a171b, roughness: 0.04, metalness: 0, clearcoat: 1, clearcoatRoughness: 0.03,
      side: sheet ? THREE.DoubleSide : THREE.FrontSide, transparent: clear, depthWrite: !clear,
    });
    m.onBeforeCompile = (sh) => {
      Object.assign(sh.uniforms, DU);
      sh.fragmentShader = sh.fragmentShader
        .replace("#include <common>", "#include <common>\nuniform float uReveal;")
        .replace("#include <lights_fragment_maps>", "#include <lights_fragment_maps>\nradiance *= 2.2;")
        .replace("#include <emissivemap_fragment>", `#include <emissivemap_fragment>
          vec3 Vv = normalize(vViewPosition);
          float fr = pow(1.0 - abs(dot(normal, Vv)), 2.2);
          {
            vec3 nW = normalize((vec4(normal, 0.0) * viewMatrix).xyz);
            vec3 Lw = normalize(vec3(-0.75, 0.62, 0.22));
            vec3 Lv = normalize((viewMatrix * vec4(Lw, 0.0)).xyz);
            float sp = pow(max(dot(reflect(-Vv, normal), Lv), 0.0), 90.0);
            float ca = pow(max(dot(nW, -Lw), 0.0), 5.0);
            totalEmissiveRadiance += vec3(0.55, 0.68, 0.78) * fr * 0.55 + vec3(1.0, 0.95, 0.88) * sp * 6.0
              + vec3(0.85, 0.9, 0.95) * ca * 0.3
              + vec3(1.0, 0.45, 0.15) * uReveal * smoothstep(-0.3, -0.9, nW.y) * 0.3;
          }`)
        .replace("#include <opaque_fragment>", clear
          ? `diffuseColor.a = clamp(${sheet ? "0.08" : "0.3"} + 0.85 * fr, 0.0, 1.0);\n#include <opaque_fragment>`
          : "#include <opaque_fragment>");
    };
    return m;
  }
  const dropMat = beadMaterial(false), sheetMat = beadMaterial(true), beadMat = beadMaterial(false, true);

  // the pendant drop: a bulb hanging from a wetted patch on the lid; origin at the contact, unit bulb radius
  const pendantGeo = (() => {
    const pts = [];
    for (let i = 0; i <= 16; i++) {
      const th = -Math.PI / 2 + (i / 16) * (Math.PI / 2 + 40 * DEG);
      pts.push(new THREE.Vector2(Math.max(1e-4, Math.cos(th)), -1 + Math.sin(th)));
    }
    pts.push(new THREE.Vector2(0.69, -0.22), new THREE.Vector2(0.66, -0.12), new THREE.Vector2(0.69, -0.04),
      new THREE.Vector2(0.8, 0.0), new THREE.Vector2(1e-4, 0.0));
    return new THREE.LatheGeometry(pts, 40);
  })();
  const sphereGeo = new THREE.SphereGeometry(1, 32, 20);
  const pendant = new THREE.Mesh(pendantGeo, dropMat);
  pendant.name = "DropPendant";
  const drop = new THREE.Mesh(sphereGeo, dropMat);
  drop.name = "Drop";
  pendant.visible = drop.visible = false;
  group.add(pendant, drop);

  // crown: a thin sheet with nine jets on its rim; unit radius and height
  const JETS = 9;
  const crownGeo = (() => {
    const M = 72, rows = 8, P = [], I = [];
    for (let j = 0; j <= rows; j++) {
      const v = j / rows;
      for (let i = 0; i <= M; i++) {
        const th = (i / M) * Math.PI * 2;
        const spike = Math.pow(Math.max(0, Math.cos(th * JETS)), 8);
        const r = 1 + 0.35 * v * v * (1 + 0.5 * spike);
        P.push(Math.cos(th) * r, v * (0.72 + 0.5 * spike), Math.sin(th) * r);
      }
    }
    for (let j = 0; j < rows; j++) for (let i = 0; i < M; i++) {
      const a = j * (M + 1) + i, b = a + 1, c = a + M + 1, d = c + 1;
      I.push(a, c, b, b, c, d);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(P, 3));
    g.setIndex(I);
    g.computeVertexNormals();
    return g;
  })();
  const crown = new THREE.Mesh(crownGeo, sheetMat);
  crown.name = "Crown";
  crown.visible = false;
  crown.renderOrder = 3;
  group.add(crown);
  const CROWN_T = 0.42;
  const crownAt = (u) => {                         // radius and height of the crown u s after impact
    const k = clamp(u / CROWN_T);
    return [0.0024 + 0.0052 * Math.sqrt(k), 0.0058 * Math.sin(Math.PI * Math.pow(k, 0.7)) + 0.0002];
  };

  // droplets thrown off the tips of the crown's jets
  const splash = [];
  const sr = mulberry32(seed + 101);
  for (let i = 0; i < JETS; i++) {
    const t0 = 0.10 + sr() * 0.08;
    const [rc, hc] = crownAt(t0);
    splash.push({ th: (i / JETS) * Math.PI * 2, d0: rc * 1.52, y0: hc * 1.2, t0,
      vh: 0.02 + sr() * 0.035, vy: 0.07 + sr() * 0.1, r: 0.00032 + sr() * 0.00035 });
  }
  const NSPL = splash.length;
  const NINST = NSPL + 2;                          // + the Worthington jet + the remnant on the lid
  const drops = new THREE.InstancedMesh(sphereGeo, beadMat, NINST);
  drops.name = "SplashDroplets";
  drops.frustumCulled = false;
  drops.renderOrder = 3;
  group.add(drops);
  const zero = new THREE.Matrix4().makeScale(0, 0, 0);
  const mtx = new THREE.Matrix4(), q0 = new THREE.Quaternion(), vS = new THREE.Vector3(), vP = new THREE.Vector3();
  const setInst = (i, x, y, z, sx, sy, sz) => {
    if (sx <= 0) { drops.setMatrixAt(i, zero); return; }
    drops.setMatrixAt(i, mtx.compose(vP.set(x, y, z), q0, vS.set(sx, sy, sz)));
  };
  const FALL_Y0 = dropFrom.y - DROP_R * 1.7;       // centre of the drop as it lets go

  function updateDrop(time, dropAt) {
    for (let i = 0; i < NINST; i++) drops.setMatrixAt(i, zero);
    pendant.visible = drop.visible = crown.visible = false;
    WU.uImpact.value = -1e4;
    if (dropAt == null || !(time >= dropAt)) { drops.instanceMatrix.needsUpdate = true; return; }
    const t = time - dropAt;
    WU.uImpact.value = dropAt + IMPACT;
    const fx = dropFrom.x, fz = dropFrom.z, top = dropFrom.y;
    if (t < SWELL) {
      // a pendant drop growing on the lid's underside, stretching into a neck just before it lets go
      const g = smooth(seg(t, 0, SWELL * 0.85));
      const r = DROP_R * (0.35 + 0.65 * Math.cbrt(g));
      const neck = smooth(seg(t, SWELL * 0.65, SWELL));
      const sy = 0.55 + 0.4 * g + 0.4 * neck, sxz = 1 - 0.1 * neck;
      pendant.visible = true;
      pendant.position.set(fx, top + 0.0002, fz);
      pendant.scale.set(r * sxz, r * sy, r * sxz);
    } else if (t < IMPACT) {
      const u = t - SWELL;
      const wob = Math.exp(-u * 4) * Math.cos(u * 26);                 // shape oscillation after release
      const sy = 1 + 0.22 * wob;
      drop.visible = true;
      drop.position.set(fx, FALL_Y0 - 0.5 * gSlow * u * u, fz);
      drop.scale.set(DROP_R / Math.sqrt(sy), DROP_R * sy, DROP_R / Math.sqrt(sy));
    }
    // what stays on the lid after release, shrinking back
    if (t >= SWELL) {
      const rr = 0.0009 * (1 - smooth(seg(t, SWELL, SWELL + 2.5))) + 0.0004;
      setInst(NSPL + 1, fx, top - rr * 0.35, fz, rr, rr * 0.7, rr);
    }
    if (t >= IMPACT) {
      const u = t - IMPACT;
      if (u < CROWN_T) {                           // crown: rises and spreads, then sinks back
        const [rc, hc] = crownAt(u);
        crown.visible = true;
        crown.position.set(fx, surfY - 0.0003, fz);
        crown.scale.set(rc, hc, rc);
      }
      // Worthington jet: a column that rises from the centre and falls back
      const ju = u - 0.30;
      if (ju > 0 && ju < 0.7) {
        const h = 0.010 * Math.sin(Math.PI * (ju / 0.7));
        const w = 0.0010 * (1 - 0.3 * ju / 0.7);
        setInst(NSPL, fx, surfY + h * 0.5, fz, w, h * 0.5 + 0.0003, w);
      }
      // droplets: ballistic, in the same slow motion as the fall
      for (let i = 0; i < NSPL; i++) {
        const s = splash[i];
        const v = u - s.t0;
        if (v <= 0) continue;
        const y = s.y0 + s.vy * v - 0.5 * gSlow * v * v;
        if (y < 0) continue;
        const d = s.d0 + s.vh * v;
        setInst(i, fx + Math.cos(s.th) * d, surfY + y, fz + Math.sin(s.th) * d, s.r, s.r * 1.15, s.r);
      }
    }
    drops.instanceMatrix.needsUpdate = true;
  }

  /* ----- per frame ----- */
  function update(time, { reveal = 1, dropAt = null } = {}) {
    WU.uTime.value = time;
    WU.uReveal.value = clamp(reveal);
    DU.uReveal.value = clamp(reveal);
    LU.uReveal.value = clamp(reveal);
    for (let i = 0; i < NL; i++) {
      const s = larvaState(i, time);
      LU.uLv.value[i].set(s.amp, s.ph, s.dive, 0);
      const L = larvae[i];
      WU.uMen.value[i].set(L.anchor.x, L.anchor.z, 1 - smooth(seg(s.dive, 0.0005, 0.003)));
    }
    updateDrop(time, dropAt);
  }
  update(0, { reveal: 1, dropAt: null });

  return {
    group, update, ready,
    uniforms: WU,                                  // tuning: uGlow, uCenter, uRadius, uNorth live
    surfaceY: surfY,
    larvaAnchors: larvae.map((l) => l.anchor.clone()),
    _larvae: larvae, _larvaState: larvaState,
    impactTime: (dropAt) => dropAt + IMPACT,       // when the drop reaches the water
  };
}
