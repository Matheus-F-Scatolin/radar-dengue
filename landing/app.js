// Prototype 7, "A tampa": the whole landing page as one scroll-driven three.js scene.
//  1. A water tank with its lid pushed aside; a mosquito climbs out of the gap and flies off. "Ela nasceu aqui."
//  2. The camera rises over the rooftops (city.js) and stops there: the 2024 record. She flies on across the
//     neighbourhood, drawing a line, and the camera follows her for a while.
//  3. It dives back through the gap into the dark: a small ball grows into the Earth, turns to the Pacific and
//     its warm anomaly shows (water.js). NOAA, Health Ministry and capitals cards. The Earth settles onto the
//     water as its reflection, still in the dark; a drop falls onto it in the dark, the reflection breaks up,
//     then the tank shows round it and the larvae show.
//  4. Back up high: the rest of her flight, and a 500 m ring closes on the ground (CDC, Rio study).
//  5. A radar sweep lights up places to check inside the ring.
//  6. The ring becomes the button: "Veja os seus 500 m".
// Models: tampa.glb (build_scene.py) and mosquito.glb (build_mosquito.py), both Blender. Data: data.js (prep.py).
// Needs an http server (the glbs are fetched). ?dev exposes window.__dev for headless screenshots.
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { DRACOLoader } from "three/addons/loaders/DRACOLoader.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { Line2 } from "three/addons/lines/Line2.js";
import { LineMaterial } from "three/addons/lines/LineMaterial.js";
import { LineGeometry } from "three/addons/lines/LineGeometry.js";

const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const seg = (x, a, b) => clamp((x - a) / (b - a));
const smooth = (t) => t * t * (3 - 2 * t);
const lerp = (a, b, t) => a + (b - a) * t;
const V = (x, y, z) => new THREE.Vector3(x, y, z);
const $ = (id) => document.getElementById(id);
const DATA = window.TAMPA || null;
const dev = new URLSearchParams(location.search).has("dev") ? { ready: false, T: null, time: null, drop: null } : null;
const T = window.RadarLang ? window.RadarLang.T : (pt) => pt;   // T(pt, en): the page language (demo/lang.js)

/* ---------- the opening waits for the scene (index.html, style.css) ---------- */
// Real progress only: five parts, each counted when it has arrived. The engine (three.js and its addons) is
// already here when this module runs; the models also fill their part of the line as their bytes come in.
const wait = (() => {
  const html = document.documentElement, part = { engine: 1, tampa: 0, mosquito: 0, city: 0, water: 0 };
  const keys = Object.keys(part), MIN_MS = 400;          // shown at least this long, so a cached load does not flash
  if (dev) html.classList.add("nofade");
  const show = () => {
    const done = keys.filter((k) => part[k] >= 1).length, sum = keys.reduce((a, k) => a + part[k], 0);
    $("waitN").textContent = done + T(" de ", " of ") + keys.length;
    $("waitBar").style.transform = "scaleX(" + (sum / keys.length).toFixed(3) + ")";
  };
  show();
  return {
    set(k, v) { part[k] = Math.max(part[k], v); show(); },
    // after the first frame has drawn (and compiled its shaders), fade the scene in and unlock the scroll
    reveal() {
      setTimeout(() => html.classList.remove("is-loading", "slow"), dev ? 0 : Math.max(0, MIN_MS - performance.now()));
    },
  };
})();
const settle = (k, p) => p.finally(() => wait.set(k, 1));

/* ---------- copy from data ---------- */
const nf = (v, d = 1) => T(v.toFixed(d).replace(".", ","), v.toFixed(d));
const MONTHS = T(["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"],
  ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]);
if (DATA) {
  const s = DATA.sst, d1 = new Date(s.from + "T12:00:00Z"), d2 = new Date(s.to + "T12:00:00Z");
  const same = d1.getUTCMonth() === d2.getUTCMonth();
  $("ninoWhen").textContent = T("Pacífico equatorial, " + d1.getUTCDate() + (same ? "" : " de " + MONTHS[d1.getUTCMonth()]) +
    " a " + d2.getUTCDate() + " de " + MONTHS[d2.getUTCMonth()] + " de " + d2.getUTCFullYear(),
    "Equatorial Pacific, " + MONTHS[d1.getUTCMonth()] + " " + d1.getUTCDate() + " to " +
    (same ? "" : MONTHS[d2.getUTCMonth()] + " ") + d2.getUTCDate() + ", " + d2.getUTCFullYear());
  $("ninoBig").textContent = (s.nino34 < 0 ? "−" : "") + nf(Math.abs(s.nino34)) + " °C";
  if (s.nino34 < 0) $("ninoBig").parentNode.innerHTML = T("O mar está <em>" + nf(-s.nino34) + " °C</em> mais frio que o normal.",
    "The sea is <em>" + nf(-s.nino34) + " °C</em> colder than normal.");
  drawBars(DATA.seasons);
}
function drawBars(seasons) {
  const NS = "http://www.w3.org/2000/svg", svg = $("bars"), n = seasons.length, BW = 340 / n, BH = 42;
  const el = (tag, attrs, text) => {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (text) e.textContent = text;
    svg.appendChild(e);
    // a space between the labels: text extractors read the SVG's text nodes run together ("1013232009–10...")
    if (text) svg.appendChild(document.createTextNode(" "));
    return e;
  };
  seasons.forEach((s, i) => {
    const h = Math.max(1.5, (s.capitals_bad / 27) * BH), strong = s.band === "strong";
    el("rect", { x: i * BW + 2, y: BH - h, width: BW - 4, height: h, rx: 1, fill: strong ? "#E8501F" : "#5e5247" });
    if (strong) el("text", { x: i * BW + BW / 2, y: BH - h - 4, "text-anchor": "middle" }, String(s.capitals_bad));
  });
  el("line", { x1: 0, x2: 340, y1: BH + 0.5, y2: BH + 0.5, stroke: "rgba(243,239,232,.18)" });
  el("text", { class: "yr", x: 0, y: BH + 14 }, seasons[0].season.replace("-", "–"));
  el("text", { class: "yr", x: 340, y: BH + 14, "text-anchor": "end" }, seasons[n - 1].season.replace("-", "–"));
  el("text", { class: "yr", x: 170, y: BH + 14, "text-anchor": "middle" }, T("▮ El Niño forte", "▮ Strong El Niño"));
  const strong = seasons.filter((s) => s.band === "strong").map((s) => s.capitals_bad);
  const other = seasons.filter((s) => s.band !== "strong").map((s) => s.capitals_bad).sort((a, b) => a - b);
  const m = other.length % 2 ? other[(other.length - 1) / 2] : (other[other.length / 2 - 1] + other[other.length / 2]) / 2;
  const and = (a) => a.slice(0, -1).join(", ") + T(" e ", a.length > 2 ? ", and " : " and ") + a[a.length - 1];
  $("strongCounts").textContent = and(strong);
  $("strongSeasons").textContent = and(seasons.filter((s) => s.band === "strong").map((s) => s.season.replace("-", "–")));
  $("otherMedian").textContent = T(String(m).replace(".", ","), String(m));
}

/* ---------- renderer, scene, lights ---------- */
// A software renderer (SwiftShader, llvmpipe: headless browsers, crawlers, machines without a GPU driver) takes
// about 2 s a frame on a desktop screen, so the endless frame loop held the main thread and scrapers timed out
// (Firecrawl 408, docs/decisions.md, 12 Dec 2026). Ask a throwaway context, off the page, which renderer this is;
// on a software one show the story without the scene and stop this module here without an error (the await never
// settles). The scene's own context is never made, so the browser logs no GL driver warnings either. A phone-sized
// window keeps the scene: at low quality a software renderer draws a frame in about 0.6 s, and the judges' phone
// scrape finished with it.
const SOFTWARE_GL = /swiftshader|llvmpipe|softpipe|software|basic render/i;
if (!dev && innerWidth >= 820) {
  let name = "";
  try {
    const gl = document.createElement("canvas").getContext("webgl");
    if (gl) {
      const info = gl.getExtension("WEBGL_debug_renderer_info");
      name = String(gl.getParameter(info ? info.UNMASKED_RENDERER_WEBGL : gl.RENDERER) || "");
      const lose = gl.getExtension("WEBGL_lose_context");
      if (lose) lose.loseContext();
    }
  } catch (e) { /* the real renderer below reports a missing WebGL */ }
  if (SOFTWARE_GL.test(name)) {
    window.sceneFail("");
    await new Promise(() => {});
  }
}

const canvas = $("c");
let renderer;
try {
  renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance" });
} catch (e) {
  window.sceneFail(T("sem WebGL neste navegador", "no WebGL in this browser"));
  throw e;
}
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.05;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;

const scene = new THREE.Scene();
const BG = new THREE.Color(0x0a0908);
scene.background = BG;
scene.fog = new THREE.Fog(BG, 4.5, 11);
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.22;

const SUN = V(-4.5, 2.6, 2.2).normalize();          // late-afternoon sun, low, on the gap side
const key = new THREE.DirectionalLight(0xffc48c, 3.2);
key.position.copy(SUN).multiplyScalar(5.6);
key.castShadow = true;
key.shadow.bias = -0.0004;
key.shadow.normalBias = 0.01;
scene.add(key, key.target);
const rim = new THREE.DirectionalLight(0x8fb4ff, 1.6);           // cool rim from behind
rim.position.set(3, 2.8, -3.5);
scene.add(rim);
const hemi = new THREE.HemisphereLight(0x3a4250, 0x0a0806, 0.35);
for (const l of [key, rim, hemi]) l.layers.enable(1);   // they also light the drop drawn alone in the dark
scene.add(hemi);

const camera = new THREE.PerspectiveCamera(30, 1, 0.01, 60);

/* ---------- layout ---------- */
let W = 1, H = 1, SEC = 1, mobile = false, baseFov = 30;
const QUALITY = innerWidth < 820 || (navigator.hardwareConcurrency || 8) <= 4 ? "low" : "high";
key.shadow.mapSize.setScalar(QUALITY === "high" ? 4096 : 2048);
function layout() {
  W = innerWidth || 1; H = innerHeight || 1; mobile = W < 820;
  // one beat per section: measure a section rather than the window (100vh is the large viewport on phones)
  const sec = document.querySelector("main .step.spacer");
  SEC = (sec && sec.offsetHeight) || H;
  renderer.setPixelRatio(Math.min(devicePixelRatio, mobile ? 1.5 : 2));
  renderer.setSize(W, H, false);
  camera.aspect = W / H;
  // keep the horizontal field of a 16:10 screen on portrait phones
  const a = W / H;
  baseFov = a < 1.3 ? Math.min(62, (2 * Math.atan(Math.tan((30 * Math.PI) / 360) * 1.6 / a) * 180) / Math.PI) : 30;
  if (mobile) camera.setViewOffset(W, H, 0, H * 0.16, W, H);      // subject up, cards at the bottom
  else camera.setViewOffset(W, H, -W * 0.11, -H * 0.02, W, H);    // subject right, cards on the left
  camera.updateProjectionMatrix();
  for (const m of lineMats) m.resolution.set(W, H);
  buildKeys();
}

/* ---------- scroll ---------- */
const scrollT = () => (SEC > 1 ? scrollY / SEC : 0);    // screens scrolled (a hidden tab can report height 0)
let Ts = 0;           // set after the first layout()

/* ---------- choreography ---------- */
// Beats, in screens scrolled. index.html has one 100vh section per screen; a card is centred at its index.
const DROP_T = 8.62;            // the drop starts to form (after the capitals card)
// The scroll plays the drop (water.js's timeline: it forms for 0.6 s, falls for 0.7 s, then splashes), so it scrubs
// back and forth with the page instead of running on its own clock. It forms and starts to fall above the frame, so
// that takes little scroll; the last 0.35 s of the fall, in frame, takes the most; after the hit, DROP_K seconds of
// splash and ripples per screen.
const DROP_KEYS = [[DROP_T, 0], [DROP_T + 0.06, 0.6], [DROP_T + 0.14, 0.95], [DROP_T + 0.34, 1.3]];   // [T, s into the drop]
const DROP_K = 4;
function dropAge(T) {
  if (T < DROP_T) return null;
  const K = DROP_KEYS, n = K.length - 1;
  if (T >= K[n][0]) return K[n][1] + (T - K[n][0]) * DROP_K;
  let i = 0;
  while (T > K[i + 1][0]) i++;
  return lerp(K[i][1], K[i + 1][1], seg(T, K[i][0], K[i + 1][0]));
}
const ageT = (age) => DROP_KEYS[DROP_KEYS.length - 1][0] + (age - DROP_KEYS[DROP_KEYS.length - 1][1]) / DROP_K;   // the T where the drop is age s old (past the hit)
const OUT = [2.6, 3.8];         // over the rooftops she flies on along the city flight path, drawing its line...
const OUT_M = 120;              // ...for about this many metres; the rest is drawn in the 500 m beat
const B = {
  trail: [10.4, 11.0],          // the mosquito's flight over the city
  ring: [10.95, 11.55],         // the 500 m ring closes
  grid: [11.45, 11.95],         // faint range rings inside it
  sweep: [11.7, 12.5],          // radar sweep lights up the places
  dim: [11.6, 12.1],            // outside the ring dims
  button: [12.72, 12.98],       // the ring becomes the button
};
// The El Niño sequence. Through the gap the screen goes dark; a small ball grows into the Earth, which turns from
// the Americas to the equatorial Pacific; the warm anomaly and the Niño 3.4 box come in before the NOAA card is
// centred (T 6). After the capitals card (T 8) the Earth settles onto the water: it was the water's reflection.
// The drop falls onto it while the screen is still black, played by the scroll; the tank shows once it has hit.
const E = {
  dark: [4.6, 4.8],             // the inside of the tank goes black
  ball: [4.8, 4.9],             // a small ball shows in the dark
  zoom: [4.85, 5.45],           // ...and grows into the Earth, facing the Americas
  turn: [5.35, 5.85],           // west to the equatorial Pacific
  warm: [5.6, 5.9],             // the sea-surface anomaly
  box: [5.72, 5.96],            // the Niño 3.4 box draws on
  drift: [6.0, 8.2],            // a slow turn while the cards pass
  land: [8.0, 8.3],             // the Earth moves onto the water, still in the dark...
  swap: [8.3, 8.42],            // ...and hands over to the water's reflection, drawn alone over the dark
  lift: [ageT(1.7), ageT(3.3)],  // the dark lifts 1.7 to 3.3 s into the drop (it hits at 1.3 s)
};
const MOB_BAND = 9.32;          // phones: the landed Earth sits at (MOB_BAND - T) screens from the top, between the cards
const LON = [-50, -60, -134, -140], LAT = [-14, -12, -3, -3];   // zoom start, zoom end, after the turn, after the drift

const MOSQ_SCALE = 0.05;                            // the model is 1 unit from head to abdomen tip
const PERCH = V(-0.75, 0.897, 0.0);
const emerge = new THREE.CatmullRomCurve3([V(-0.62, 0.78, -0.10), V(-0.69, 0.86, -0.075), V(-0.735, 0.895, -0.035), PERCH]);
const PERCH_DIR = V(-0.22, -0.04, 1).normalize();   // along the rim, side-on to the macro camera
const flight = new THREE.CatmullRomCurve3([
  PERCH, V(-0.80, 0.97, 0.07), V(-0.96, 1.07, 0.28), V(-1.02, 1.32, 0.55), V(-0.62, 1.66, 0.62),
  V(-0.02, 1.86, 0.22), V(0.30, 1.98, -0.38), V(-0.15, 2.08, -0.68),
], false, "catmullrom", 0.4);
let GROUND = -6.2;                                  // street level, from city.js

// Camera keys: T in screens; p position, t target, f fov factor, c city fog (0 tank, 1 city), s shake.
// orb: interpolate from the previous key around the target (azimuth, elevation, log distance) instead of a
// straight line, for the rise and the dives.
let KEYS = [];
const GAP_OUT = { p: V(-0.98, 1.0, 0.05), t: V(-0.6, 0.86, 0.0) };
const DROP_VIEW = V(-0.17, 0.76, -0.05);
const LARVAE = V(-0.05, 0.612, 0.14);           // a cluster of larvae in the sunlit patch (water.js, seed 7)
const INSIDE = { p: V(-0.58, 0.85, 0.02), t: V(-0.22, 0.62, 0.0) };
function buildKeys() {
  // the last view: nearly top-down, sized so the 500 m ring fills the button
  const fov = (baseFov * Math.PI) / 180, rPx = mobile ? Math.min(W * 0.38, H * 0.2) : Math.min(H * 0.29, W * 0.2);
  const dTop = (500 * (H / 2)) / (rPx * Math.tan(fov / 2));
  const top = V(-0.16, 1, 0.1).normalize().multiplyScalar(dTop);
  const k = (T, p, t, o = {}) => ({ T, p, t, f: 1, c: 0, s: 1, orb: false, ...o });
  // over the rooftops the camera stands behind the tank and looks the way she flies, so her line runs off into
  // the neighbourhood; it eases a little after her, then dives back to the tank
  const dir = (cityCurve ? cityCurve.getPointAt(cityOut).sub(cityCurve.getPointAt(0)) : V(0.8, 0, 0.6)).setY(0).normalize();
  const ROOF = { p: dir.clone().multiplyScalar(-48).setY(46), t: dir.clone().multiplyScalar(32).setY(-5) };
  KEYS = [
    k(0.00, V(-2.55, 1.6, 1.75), V(-0.38, 0.7, 0.0)),
    k(0.22, V(-2.55, 1.6, 1.75), V(-0.38, 0.7, 0.0)),
    k(0.95, V(-1.02, 0.96, 0.038), V(-0.748, 0.885, 0.0), { f: 0.9 }),
    k(1.12, V(-1.03, 0.965, 0.048), V(-0.748, 0.885, 0.0), { f: 0.9 }),
    k(1.50, V(-1.55, 1.25, 0.95), V(-0.85, 1.05, 0.25)),
    k(2.25, V(-3.8, 5.6, 5.2), V(0.0, 0.7, 0.0), { f: 1.05, c: 0.1, orb: true }),
    k(3.00, ROOF.p, ROOF.t, { f: 1.05, c: 1, orb: true }),
    k(3.80, ROOF.p.clone().addScaledVector(dir, 22), ROOF.t.clone().addScaledVector(dir, 30), { f: 1.05, c: 1 }),
    k(4.30, V(-2.0, 1.55, 0.55), V(-0.6, 0.88, 0.0), { f: 1.1, c: 0, orb: true }),
    k(4.70, GAP_OUT.p, GAP_OUT.t, { f: 1.2, s: 0.4 }),
    k(5.05, INSIDE.p, INSIDE.t, { f: 1.33, s: 0.2 }),                   // hidden by the dark from 4.8 to 8.3
    k(8.10, INSIDE.p, INSIDE.t, { f: 1.33, s: 0.2 }),
    k(8.45, V(-0.565, 0.848, 0.0), INSIDE.t, { f: 1.33, s: 0.2 }),
    k(8.80, V(-0.6, 0.83, 0.04), DROP_VIEW, { f: 1.45, s: 0.15 }),       // the drop: lid underside to water
    k(9.05, V(-0.6, 0.83, 0.04), DROP_VIEW, { f: 1.45, s: 0.15 }),
    k(9.55, V(-0.21, 0.70, 0.115), LARVAE, { f: 1.2, s: 0.08 }),        // down to the larvae
    k(9.95, V(-0.19, 0.685, 0.12), LARVAE, { f: 1.2, s: 0.08 }),
    k(10.25, GAP_OUT.p, GAP_OUT.t, { f: 1.15, s: 0.4 }),
    k(10.95, mobile ? V(-560, 640, 640) : V(-690, 790, 790), V(0, GROUND, 0), { c: 1, orb: true }),
    k(12.0, V(-760, 700, 300), V(0, GROUND, 0), { c: 1, orb: true }),
    k(13.0, top.add(V(0, GROUND, 0)), V(0, GROUND, 0), { c: 1, s: 0.15, orb: true }),
  ];
}
const _o = V(0, 0, 0);
function cameraAt(T) {
  let i = 0;
  while (i < KEYS.length - 2 && T > KEYS[i + 1].T) i++;
  const a = KEYS[i], b = KEYS[i + 1];
  const s = smooth(seg(T, a.T, b.T));
  let p, t;
  if (b.orb) {
    const oa = a.p.clone().sub(a.t), ob = b.p.clone().sub(b.t);
    const da = oa.length(), db = ob.length();
    const aza = Math.atan2(oa.z, oa.x);
    let dAz = Math.atan2(ob.z, ob.x) - aza;
    dAz = Math.atan2(Math.sin(dAz), Math.cos(dAz));
    const el = lerp(Math.asin(oa.y / da), Math.asin(ob.y / db), s), az = aza + dAz * s, d = da * Math.pow(db / da, s);
    // the target follows the distance, not the scroll: rising out of the tank it stays on the tank until the camera
    // is far enough for the city target to make sense, and diving in it reaches the tank early
    let w = Math.abs(db - da) > 1e-3 ? clamp((d - da) / (db - da)) : s;
    if (db < da) w = Math.pow(w, 0.25);              // diving in, look at where it lands sooner
    t = a.t.clone().lerp(b.t, w);
    p = t.clone().add(_o.set(Math.cos(el) * Math.cos(az), Math.sin(el), Math.cos(el) * Math.sin(az)).multiplyScalar(d));
  } else {
    t = a.t.clone().lerp(b.t, s);
    p = a.p.clone().lerp(b.p, s);
  }
  return { p, t, f: lerp(a.f, b.f, s), c: lerp(a.c, b.c, s), s: lerp(a.s, b.s, s) };
}

/* ---------- ground overlay: the 500 m ring, range rings and the radar sweep, painted on roofs and streets ---------- */
const RU = {
  uRingR: { value: 500 }, uRingP: { value: 0 }, uRingA0: { value: 2.2 }, uRingI: { value: 0 },
  uSweepA: { value: 0 }, uSweepI: { value: 0 }, uDim: { value: 0 }, uGrid: { value: 0 },
};
const OVERLAY_GLSL = /* glsl */ `
uniform float uRingR, uRingP, uRingA0, uRingI, uSweepA, uSweepI, uDim, uGrid;
varying vec3 vRdW;
varying float vRdUp;
vec3 rdOverlay(vec3 c) {
  const float TAU = 6.2831853;
  float r = length(vRdW.xz);
  float up = smoothstep(0.55, 0.9, vRdUp);              // horizontal surfaces only
  float aa = fwidth(r) + 1e-3;
  float inside = 1.0 - smoothstep(uRingR - 4.0, uRingR + 4.0, r);
  c *= mix(1.0, mix(0.3, 1.0, inside), uDim);
  float ang = atan(vRdW.z, vRdW.x);
  vec3 orange = vec3(1.0, 0.42, 0.13);
  if (uRingI > 0.0 && uRingP > 0.0) {
    float drawn = step(fract((ang - uRingA0) / TAU), uRingP);
    float dr = abs(r - uRingR);
    float line = 1.0 - smoothstep(aa * 0.7, aa * 2.0, dr);
    float glow = exp(-dr / 10.0);
    float headA = uRingA0 + uRingP * TAU;
    float head = exp(-length(vRdW.xz - uRingR * vec2(cos(headA), sin(headA))) / 16.0) * (1.0 - step(0.999, uRingP));
    c += orange * ((line * 2.4 + glow * 0.3) * drawn + head * 1.6) * uRingI * up;
  }
  if (uGrid > 0.0) {
    float g = abs(fract(r / 100.0 + 0.5) - 0.5) * 100.0;
    float gl = (1.0 - smoothstep(aa * 0.5, aa * 1.5, g)) * step(50.0, r) * inside;
    c += vec3(0.95, 0.86, 0.72) * gl * 0.22 * uGrid * up;
  }
  if (uSweepI > 0.0) {
    float da = mod(uSweepA - ang, TAU);
    float beam = 1.0 - smoothstep(0.0, 0.02, da);
    c += vec3(0.25, 0.76, 0.79) * (exp(-da * 3.0) * 0.2 + beam * 0.6) * inside * uSweepI * up;
  }
  return c;
}`;
function patchMaterial(m) {
  const prev = m.onBeforeCompile;
  m.onBeforeCompile = (sh, r) => {
    if (prev) prev.call(m, sh, r);
    Object.assign(sh.uniforms, RU);
    sh.vertexShader = sh.vertexShader
      .replace("#include <common>", "#include <common>\nvarying vec3 vRdW;\nvarying float vRdUp;")
      .replace("#include <project_vertex>", `#include <project_vertex>
        vec4 rdW = vec4(transformed, 1.0);
        vec3 rdN = normal;
        #ifdef USE_INSTANCING
          rdW = instanceMatrix * rdW;
          rdN = mat3(instanceMatrix) * rdN;
        #endif
        rdW = modelMatrix * rdW;
        vRdW = rdW.xyz;
        vec3 rdNw = mat3(modelMatrix) * rdN;
        vRdUp = dot(rdNw, rdNw) > 1e-8 ? normalize(rdNw).y : 1.0;`);
    sh.fragmentShader = sh.fragmentShader
      .replace("#include <common>", "#include <common>\n" + OVERLAY_GLSL)
      .replace("#include <opaque_fragment>", "outgoingLight = rdOverlay(outgoingLight);\n#include <opaque_fragment>");
  };
  const prevKey = m.customProgramCacheKey.bind(m);
  m.customProgramCacheKey = () => prevKey() + "|rd1";
  return m;
}

/* ---------- small flight trail (scene 1): a thin warm line drawn behind her ---------- */
const TRAIL_N = 400;
const CITY_PRE = 60;                                     // segments of her tank flight at the head of the city line
const trailSrc = flight.getSpacedPoints(TRAIL_N - 1);    // TRAIL_N points
let trailTip = -1;                                     // the vertex currently moved onto her
const trail = new THREE.Line(
  new THREE.BufferGeometry().setFromPoints([...trailSrc, trailSrc[TRAIL_N - 1]]),
  new THREE.LineBasicMaterial({ color: 0xff8a3d, transparent: true, opacity: 0.55, depthWrite: false, fog: false }),
);
trail.geometry.setDrawRange(0, 0);
scene.add(trail);

/* ---------- glowing points: places to check (teal) and the mosquito over the city (orange) ---------- */
const lineMats = [];
function glowPoints(positions, color, size) {
  const n = positions.length;
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(positions.flatMap((p) => [p.x, p.y, p.z]), 3));
  g.setAttribute("aOn", new THREE.Float32BufferAttribute(new Float32Array(n), 1));
  g.setAttribute("aPh", new THREE.Float32BufferAttribute(positions.map((_, i) => (i * 0.618) % 1), 1));
  const m = new THREE.ShaderMaterial({
    uniforms: { uTime: { value: 0 }, uPx: { value: 1 }, uSize: { value: size }, uGrow: { value: 1.2 }, uCol: { value: new THREE.Color(color) } },
    vertexShader: /* glsl */ `
      attribute float aOn; attribute float aPh;
      uniform float uTime, uPx, uSize, uGrow;
      varying float vOn; varying float vPulse;
      void main() {
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        vOn = aOn;
        vPulse = fract(uTime * 0.45 + aPh);
        gl_PointSize = uSize * uPx * mix(1.0 + uGrow, 1.0, aOn) * step(0.001, aOn);
      }`,
    fragmentShader: /* glsl */ `
      uniform vec3 uCol;
      varying float vOn; varying float vPulse;
      void main() {
        float r = length(gl_PointCoord * 2.0 - 1.0);
        if (r > 1.0) discard;
        float core = smoothstep(0.2, 0.11, r);
        float halo = exp(-r * r * 10.0) * 0.55;
        float ring = smoothstep(0.07, 0.0, abs(r - vPulse)) * (1.0 - vPulse) * 0.9;
        float a = (core + halo + ring) * vOn;
        gl_FragColor = vec4(uCol * a, a);
      }`,
    transparent: true, depthWrite: false, depthTest: false, blending: THREE.AdditiveBlending,
  });
  const pts = new THREE.Points(g, m);
  pts.frustumCulled = false;
  pts.renderOrder = 5;
  return pts;
}
function beams(positions, height, color) {
  const pos = [], a = [];
  for (const p of positions) { pos.push(p.x, p.y, p.z, p.x, p.y + height, p.z); a.push(1, 0); }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute("aA", new THREE.Float32BufferAttribute(a, 1));
  g.setAttribute("aOn", new THREE.Float32BufferAttribute(new Float32Array(positions.length * 2), 1));
  const m = new THREE.ShaderMaterial({
    uniforms: { uCol: { value: new THREE.Color(color) } },
    vertexShader: "attribute float aA; attribute float aOn; varying float vA;\n" +
      "void main(){ vA = aA * aOn; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
    fragmentShader: "uniform vec3 uCol; varying float vA; void main(){ gl_FragColor = vec4(uCol * vA * 0.7, vA * 0.7); }",
    transparent: true, depthWrite: false, depthTest: false, blending: THREE.AdditiveBlending,
  });
  const l = new THREE.LineSegments(g, m);
  l.frustumCulled = false;
  l.renderOrder = 4;
  return l;
}

/* ---------- labels pinned to the scene ---------- */
const tagsEl = $("tags");
function makeTag(html, cls) {
  const e = document.createElement("div");
  e.className = "tag " + (cls || "");
  e.innerHTML = html;
  tagsEl.appendChild(e);
  return e;
}
const _pr = V(0, 0, 0);
function placeTag(e, p, alpha, dx = 0, dy = 0) {
  if (alpha <= 0.001) { if (e._a !== 0) { e.style.opacity = 0; e._a = 0; } return; }
  _pr.copy(p).project(camera);
  if (_pr.z > 1 || Math.abs(_pr.x) > 1.2 || Math.abs(_pr.y) > 1.2) { e.style.opacity = 0; e._a = 0; return; }
  const x = (_pr.x + 1) / 2 * W + dx, y = (1 - _pr.y) / 2 * H + dy;
  const left = e.classList.contains("left");
  e.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px) translate(${left ? "-100%" : "0"}, -50%)`;
  e.style.opacity = alpha.toFixed(3);
  e._a = alpha;
}
const tagSpecies = makeTag(T("Aedes aegypti <b>fêmea</b>", "<b>female</b> Aedes aegypti"), "species");
const tagRing = makeTag("500 m", "ring");
const tagLarva = makeTag(T("larvas de <i>Aedes</i>", "<i>Aedes</i> larvae"), "species");
const tagNino = makeTag("Niño 3.4", "nino");
let larvaPin = null;
function placeTagPx(e, x, y, alpha) {               // a label at a screen point, above and right of it
  if (alpha <= 0.001) { if (e._a !== 0) { e.style.opacity = 0; e._a = 0; } return; }
  e.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px) translate(0, -100%)`;
  e.style.opacity = alpha.toFixed(3);
  e._a = alpha;
}

/* ---------- the dark and the Earth, drawn over the scene (El Niño) ---------- */
// The Earth is a render target (water.js); this quad shows it anywhere on screen. Its corners are clip-space
// points, so on the water it is drawn in true perspective and lies exactly on its reflection. Both pass through the same tone mapping as the scene.
const overlay = new THREE.Scene(), overlayCam = new THREE.Camera();
const darkQuad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({
  uniforms: { uA: { value: 0 }, uCol: { value: BG.clone() } },
  vertexShader: "void main() { gl_Position = vec4(position.xy, 0.0, 1.0); }",
  fragmentShader: "uniform float uA; uniform vec3 uCol;\nvoid main() {\n gl_FragColor = vec4(uCol, uA);\n #include <colorspace_fragment>\n}",
  transparent: true, depthTest: false, depthWrite: false, toneMapped: false,
}));
const earthQuad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({
  uniforms: { uTex: { value: null }, uOp: { value: 0 }, uQ: { value: [0, 1, 2, 3].map(() => new THREE.Vector4()) } },
  vertexShader: `uniform vec4 uQ[4]; varying vec2 vUv;
    void main() {
      vUv = position.xy * 0.5 + 0.5;
      vec4 p = mix(mix(uQ[0], uQ[1], vUv.x), mix(uQ[2], uQ[3], vUv.x), vUv.y);
      gl_Position = vec4(p.xy, 0.0, p.w);
    }`,
  fragmentShader: `uniform sampler2D uTex; uniform float uOp; varying vec2 vUv;
    void main() {
      gl_FragColor = vec4(texture2D(uTex, vUv).rgb, uOp);
      #include <tonemapping_fragment>
      #include <colorspace_fragment>
    }`,
  transparent: true, depthTest: false, depthWrite: false, blending: THREE.AdditiveBlending,
}));
for (const [i, m] of [darkQuad, earthQuad].entries()) { m.frustumCulled = false; m.renderOrder = i; overlay.add(m); }
const _q4 = new THREE.Vector4(), _m4 = new THREE.Matrix4(), CORNER = [[-1, -1], [1, -1], [-1, 1], [1, 1]];

/* ---------- load ---------- */
let mosq = null, pivot = null, wings = [], legs = [], waterMesh = null, slab = null;
let city = null, pacific = null, earth = null, places = null, placeBeams = null, placeTags = [], cityTrail = null, cityTrailN = 0;
let cityCurve = null, bugDot = null, cityOut = 0, cityPts = null, cityTip = -1;
const loader = new GLTFLoader();
const draco = new DRACOLoader();
draco.setDecoderPath("https://cdn.jsdelivr.net/npm/three@0.170.0/examples/jsm/libs/draco/gltf/");
loader.setDRACOLoader(draco);
const load = (url, k) => settle(k, new Promise((ok, fail) => loader.load(url, ok, (e) => {
  // a gzipped response can report more bytes than its length: keep the part short of full until it is parsed
  if (e.lengthComputable && e.total) wait.set(k, Math.min(0.95, e.loaded / e.total));
}, fail)));
const optional = (p, what) => p.catch((e) => { console.warn(what + " unavailable:", e); return null; });

// Body: near-black chitin with a clearcoat. The white scales come from the model's `_mark` attribute
// (signed distance to the pattern, 0.5 on the edge, baked by build_mosquito.py), thresholded per pixel.
function bodyMaterial() {
  const m = new THREE.MeshPhysicalMaterial({
    color: 0x14110e, roughness: 0.62, metalness: 0.0,           // dark scales are velvety, not lacquered
    clearcoat: 0.22, clearcoatRoughness: 0.5,
    sheen: 0.7, sheenRoughness: 0.55, sheenColor: new THREE.Color(0x4a4038),
  });
  m.onBeforeCompile = (sh) => {
    sh.vertexShader = sh.vertexShader
      .replace("#include <common>", "#include <common>\nattribute float _mark;\nvarying float vMark;")
      .replace("#include <begin_vertex>", "#include <begin_vertex>\nvMark = _mark;");
    sh.fragmentShader = sh.fragmentShader
      .replace("#include <common>", "#include <common>\nvarying float vMark;\nfloat scaleMask() {\n" +
        "  float aa = fwidth(vMark) * 0.8 + 1e-4;\n  return smoothstep(0.5 - aa, 0.5 + aa, vMark);\n}")
      .replace("#include <color_fragment>", "#include <color_fragment>\n" +
        "float wm = scaleMask();\ndiffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.82, 0.85, 0.88), wm);")
      .replace("#include <roughnessmap_fragment>", "#include <roughnessmap_fragment>\n" +
        "roughnessFactor = mix(roughnessFactor, 0.42, wm);")
      .replace("#include <metalnessmap_fragment>", "#include <metalnessmap_fragment>\n" +
        "metalnessFactor = mix(metalnessFactor, 0.25, wm);");
  };
  return m;
}

const PLACE_LABEL = T({ pool: "piscina", tank: "caixa-d'água aberta", tarp: "lona", pond: "lagoa", listed: "borracharia ou ferro-velho" },
  { pool: "pool", tank: "open water tank", tarp: "tarp", pond: "pond", listed: "tire shop or scrapyard" });
const SITE_LABEL_EN = { "ferro-velho": "scrapyard", "borracharia": "tire shop" };   // labels city.js gives some sites

Promise.all([
  load("tampa.glb", "tampa"), load("mosquito.glb", "mosquito"),
  optional(settle("city", import("./city.js")), "city.js"), optional(settle("water", import("./water.js")), "water.js"),
]).then(([tank, bug, cityMod, waterMod]) => {
  const root = tank.scene;
  root.traverse((o) => {
    if (!o.isMesh) return;
    o.castShadow = true;
    o.receiveShadow = true;
  });
  slab = root.getObjectByName("Slab");
  slab.castShadow = false;
  slab.scale.x *= 3; slab.scale.z *= 3;            // its edge showed in the high shot; the fog hides it at 24 m
  waterMesh = root.getObjectByName("Water");
  waterMesh.material = new THREE.MeshPhysicalMaterial({ color: 0x050b0d, roughness: 0.03, metalness: 0, envMapIntensity: 1.6 });
  waterMesh.receiveShadow = false;
  root.traverse((o) => {                           // matte the plastic: the lid's dome blew out under the key light
    if (o.isMesh && o.material && o.material.name === "PolyBlue") o.material.roughness = 0.55;
  });

  // the mosquito: micro-CT scan of a female Aedes aegypti (ETAIN, CC BY 4.0), head along +X, 1 unit long
  mosq = bug.scene.getObjectByName("Mosquito");
  pivot = new THREE.Group();
  scene.add(pivot);
  pivot.add(mosq);
  mosq.position.set(0, 0, 0);
  mosq.rotation.set(0, -Math.PI / 2, 0);          // model's +X (head) onto the pivot's +Z, so lookAt aims the head
  mosq.scale.setScalar(MOSQ_SCALE);
  const body = bodyMaterial();
  for (const name of ["MosqBody", "LegHindL", "LegHindR"]) {
    const o = mosq.getObjectByName(name);
    o.material = body;
    o.castShadow = true;
    o.receiveShadow = true;
    if (name !== "MosqBody") {
      const a = o.userData.liftAxis;
      o.userData.axis = new THREE.Vector3(a[0], a[1], a[2]).normalize();
      o.userData.phase = name === "LegHindL" ? 0 : 1.7;
      legs.push(o);
    }
  }
  const wingMat = new THREE.MeshPhysicalMaterial({
    color: 0x8a9096, transparent: true, opacity: 0.38, roughness: 0.22, metalness: 0,
    iridescence: 1, iridescenceIOR: 1.35, iridescenceThicknessRange: [250, 650],
    side: THREE.DoubleSide, depthWrite: false,
  });
  for (const name of ["WingL", "WingR"]) {
    const w = mosq.getObjectByName(name);
    w.material = wingMat;
    w.castShadow = false;
    w.renderOrder = 2;
    w.userData.rest = w.quaternion.clone();
    w.userData.side = name === "WingL" ? -1 : 1;    // Blender +Y is three -Z
    wings.push(w);
  }
  scene.add(root);

  // the neighbourhood, its places to check and the mosquito's flight over it
  if (cityMod) {
    try {
      city = cityMod.buildCity({ quality: QUALITY, seed: 7, patchMaterial });
      scene.add(city.group);
      slab.visible = false;
      GROUND = city.groundY;
      buildKeys();
      const sites = city.sites.slice().sort((a, b) => a.dist - b.dist);
      city.sites = sites;
      const lift = sites.map((s) => s.pos.clone().add(V(0, 1.5, 0)));
      places = glowPoints(lift, 0x3fc1c9, 30);
      placeBeams = beams(lift, 26, 0x3fc1c9);
      scene.add(places, placeBeams);
      for (const s of sites) s.ang = Math.atan2(s.pos.z, s.pos.x);
      // one label per kind, the nearest that is not crowded by an earlier label
      const picked = [];
      for (const kind of ["pool", "tank", "tarp", "pond", "listed"]) {
        const s = sites.find((x) => x.kind === kind && x.dist > 90 && picked.every((p) => p.pos.distanceTo(x.pos) > 170)) ||
          sites.find((x) => x.kind === kind);
        if (s) picked.push(s);
      }
      placeTags = picked.map((s) => ({ s, e: makeTag((s.label && T(s.label, SITE_LABEL_EN[s.label] || s.label)) || PLACE_LABEL[s.kind] || s.kind, "place" + (s.kind === "pool" || s.kind === "tank" ? " k-" + s.kind : "") + (s.pos.x < -60 ? " left" : "")) }));
      cityCurve = new THREE.CatmullRomCurve3(city.flightPath, false, "catmullrom", 0.5);
      const pts = cityCurve.getSpacedPoints(600);
      // the line starts on the tank's rim: her short flight above the tank first, then the city path
      const pre = flight.getSpacedPoints(CITY_PRE).slice(0, -1);
      const lg = new LineGeometry();
      cityPts = [...pre, ...pts].flatMap((p) => [p.x, p.y, p.z]);
      lg.setPositions(cityPts);
      const lm = new LineMaterial({ color: 0xff8a3d, linewidth: 2.2, transparent: true, opacity: 0.9, depthWrite: false, fog: false });
      lineMats.push(lm);
      lm.resolution.set(W, H);
      cityTrail = new Line2(lg, lm);
      cityTrailN = pts.length - 1;
      cityOut = Math.min(0.6, OUT_M / cityCurve.getLength());
      buildKeys();
      cityTrail.geometry.instanceCount = 0;
      cityTrail.frustumCulled = false;
      cityTrail.renderOrder = 3;
      scene.add(cityTrail);
      bugDot = glowPoints([V(0, 0, 0)], 0xff8a3d, 26);
      bugDot.material.uniforms.uGrow.value = 0;     // fades in where she is, without swelling
      scene.add(bugDot);
    } catch (e) {
      console.error("city failed:", e);
      city = null;
    }
  }
  // without the city there is no ring to turn into the button: show it in the page flow instead
  if (!city) document.documentElement.classList.add("noring");
  // the Earth (shown in the dark, then mirrored by the water) and the water with the drop and the larvae
  if (waterMod && DATA) {
    try {
      // the texture matches the target: 3072 px for 1536, 2048 px for 1024 (docs/decisions.md, 12 Dec 2026)
      earth = waterMod.makeEarth({ sst: DATA.sst, dayUrl: QUALITY === "high" ? "earth-bluemarble-2004-12.jpg" : "earth-bluemarble-2004-12-2k.jpg",
        size: QUALITY === "high" ? 1536 : 1024, anisotropy: renderer.capabilities.getMaxAnisotropy() });
      earthQuad.material.uniforms.uTex.value = earth.texture;
      earth.ready.catch((e) => { console.error("earth failed:", e); earth = null; });
    } catch (e) {
      console.error("earth failed:", e);
      earth = null;
    }
    try {
      pacific = waterMod.makePacificWater({ waterMesh, globe: earth ? earth.texture : null, globeExt: earth ? earth.ext : 1.25 });
      for (const o of pacific.isolate) o.layers.enable(1);
      scene.add(pacific.group);
      // pin the larvae label to the one nearest the close-up's aim
      larvaPin = (pacific.larvaAnchors || []).reduce((b, a) => (!b || a.distanceTo(LARVAE) < b.distanceTo(LARVAE) ? a : b), null);
    } catch (e) {
      console.error("water failed:", e);
      pacific = null;
    }
  }
  requestAnimationFrame(frame);
  requestAnimationFrame(() => requestAnimationFrame(wait.reveal));   // runs after the first frame has drawn
  if (dev) Promise.resolve(earth && earth.ready).catch(() => {}).then(() => { dev.ready = true; });
}).catch((e) => {
  window.sceneFail(T("não foi possível carregar a cena", "the scene could not be loaded"));
  console.error(e);
});

addEventListener("resize", layout);
layout();
Ts = scrollT();          // a reload mid-page starts where the page is
// browsers restore the scroll position as late as the load event: jump there instead of flying in from the top
addEventListener("load", () => { if (!(dev && dev.T != null)) Ts = scrollT(); });

/* ---------- the ring that becomes the button ---------- */
const ringBtn = $("ringbtn");
// keyboard: the button is see-through until the last beat, so tabbing to it scrolls there
ringBtn.addEventListener("focus", () => {
  if (city && !ringBtn._on) scrollTo({ top: 13 * SEC, behavior: reduce ? "auto" : "smooth" });
});
const _rp = V(0, 0, 0);
function placeRingButton(alpha) {
  if (!city) return;
  if (alpha <= 0.001) {
    if (ringBtn._on) { ringBtn.classList.remove("on"); ringBtn.style.opacity = 0; ringBtn._on = false; }
    return;
  }
  // project points around the ring; the button is their bounding ellipse
  let x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9;
  for (let i = 0; i < 48; i++) {
    const a = (i * Math.PI) / 24;
    _rp.set(Math.cos(a) * RU.uRingR.value, GROUND, Math.sin(a) * RU.uRingR.value).project(camera);
    const x = (_rp.x + 1) / 2 * W, y = (1 - _rp.y) / 2 * H;
    x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y);
  }
  const w = x1 - x0, h = y1 - y0;
  ringBtn.style.width = w.toFixed(1) + "px";
  ringBtn.style.height = h.toFixed(1) + "px";
  ringBtn.style.transform = `translate(${x0.toFixed(1)}px, ${y0.toFixed(1)}px)`;
  ringBtn.style.opacity = alpha.toFixed(3);
  if (!ringBtn._on) { ringBtn.classList.add("on"); ringBtn._on = true; }
}

/* ---------- touching the water (the drop and the larvae beats) ---------- */
// The pointer over the water leaves faint ripples and frightens the larvae near it; a click or tap drops a bead.
let nowT = 0, waterLive = false, stirAt = -1, lastStir = null, overWater = false;
const _ray = new THREE.Raycaster(), _ndc = new THREE.Vector2(), _hit = V(0, 0, 0);
function waterPoint(e) {
  if (!pacific || !waterLive || (e.target.closest && e.target.closest("a, .card, button"))) return null;
  _ndc.set((e.clientX / innerWidth) * 2 - 1, 1 - (e.clientY / innerHeight) * 2);
  _ray.setFromCamera(_ndc, camera);
  const { origin: o, direction: d } = _ray.ray;
  if (d.y > -1e-4) return null;
  const k = (pacific.surfaceY - o.y) / d.y;
  _hit.copy(o).addScaledVector(d, k);
  return Math.hypot(_hit.x, _hit.z) < 0.64 ? _hit : null;   // inside the tank wall
}
addEventListener("pointermove", (e) => {
  const p = e.pointerType === "mouse" ? waterPoint(e) : null;
  if (!!p !== overWater) { overWater = !!p; document.documentElement.style.cursor = p ? "pointer" : ""; }
  if (!p || nowT - stirAt < 0.09 || (lastStir && Math.hypot(p.x - lastStir.x, p.z - lastStir.z) < 0.004)) return;
  pacific.touch(p.x, p.z, nowT, false);
  stirAt = nowT; lastStir = { x: p.x, z: p.z };
}, { passive: true });
addEventListener("click", (e) => {
  const p = waterPoint(e);
  if (p) pacific.touch(p.x, p.z, nowT, true);
});

/* ---------- loop ---------- */
const t0 = performance.now();
const look = new THREE.Vector3(), tmp = new THREE.Vector3();
function fitShadow(center, d) {
  // keep the shadow map on what the camera sees: a few metres at the tank, the whole ring from high up
  const half = clamp(d * 0.95, 2.5, 1400);
  key.target.position.copy(center);
  key.position.copy(center).addScaledVector(SUN, half * 2 + 10);
  const sc = key.shadow.camera;
  sc.left = -half; sc.right = half; sc.top = half; sc.bottom = -half;
  sc.near = 0.5; sc.far = half * 4 + 20;
  sc.updateProjectionMatrix();
  key.shadow.normalBias = 0.01 * Math.max(1, half / 2.5) * (2048 / key.shadow.mapSize.x);
}

// Leaving the page (the demo opens in this tab) gives back the GPU memory and stops the loop. A page kept for
// "back" would otherwise hold the WebGL context, the Earth and the city textures: on an iPhone the demo then
// started about 55 MB heavier and the smaller phones crashed. Coming back from that cache reloads the page.
let alive = true;
addEventListener("pagehide", () => {
  if (!alive) return;
  alive = false;
  const free = (o) => {
    if (o.geometry) o.geometry.dispose();
    for (const m of [].concat(o.material || [])) {
      for (const k in m) if (m[k] && m[k].isTexture) m[k].dispose();
      if (m.uniforms) for (const k in m.uniforms) { const v = m.uniforms[k].value; if (v && v.isTexture) v.dispose(); }
      m.dispose();
    }
  };
  try {
    scene.traverse(free);
    overlay.traverse(free);
    if (scene.environment) scene.environment.dispose();
    if (scene.background && scene.background.isTexture) scene.background.dispose();
    if (key.shadow.map) key.shadow.map.dispose();
    pmrem.dispose();
    renderer.renderLists.dispose();
    renderer.dispose();
    renderer.forceContextLoss();
    // the kept page's JavaScript heap (about 50 MB: the city, the Earth, the models) also stays in the phone's
    // web process; dropping the references lets it be collected, and stops the Draco decoder workers
    draco.dispose();
    THREE.Cache.clear();
    scene.clear();
    overlay.clear();
    scene.environment = scene.background = null;
    earthQuad.material.uniforms.uTex.value = null;
    mosq = pivot = waterMesh = slab = city = pacific = earth = places = placeBeams = cityTrail = null;
    cityCurve = bugDot = cityPts = larvaPin = null;
    wings = []; legs = []; placeTags = []; lineMats.length = 0;
  } catch (e) { console.warn("release failed:", e); }
});
addEventListener("pageshow", (e) => { if (e.persisted) location.reload(); });

function frame(now) {
  if (!alive) return;
  const time = dev && dev.time != null ? dev.time : (now - t0) / 1000;
  const T = dev && dev.T != null ? dev.T : scrollT();
  nowT = time;
  Ts = reduce || (dev && dev.T != null) ? T : Ts + (T - Ts) * 0.1;
  if (!(Math.abs(T - Ts) >= 0.0005)) Ts = T;          // also resets a NaN

  /* --- the mosquito: intro (time) climbs out of the gap, then scroll takes over --- */
  const intro = reduce ? 1 : Math.max(smooth(seg(time, 0.7, 3.4)), seg(Ts, 0, 0.15));
  const fly = seg(Ts, 1.12, 2.6);
  let pos, heading;
  if (fly <= 0) {
    trail.geometry.setDrawRange(0, 0);
    pos = emerge.getPoint(intro);
    // climbing along the path, then turning to face along the rim; still once perched (the owner found the
    // old side-to-side turning cartoonish)
    const dir = emerge.getTangent(Math.min(intro, 0.999)).lerp(PERCH_DIR, smooth(seg(intro, 0.6, 1))).normalize();
    heading = pos.clone().add(dir);
  } else {
    const u = smooth(fly);                          // a slow lift-off and a slow arrival
    pos = flight.getPointAt(u);
    const lift = smooth(seg(fly, 0, 0.06));         // turn from the rim into the climb instead of snapping
    heading = pos.clone().add(flight.getTangentAt(Math.min(u, 0.999)).lerp(PERCH_DIR, 1 - lift).normalize());
    // the spaced points up to her, then one vertex exactly on her, so the line never lags or leads
    const k = Math.min(TRAIL_N - 1, Math.floor(u * (TRAIL_N - 1)));
    const ta = trail.geometry.attributes.position;
    if (trailTip >= 0 && trailTip < TRAIL_N) ta.setXYZ(trailTip, trailSrc[trailTip].x, trailSrc[trailTip].y, trailSrc[trailTip].z);
    trailTip = k + 1;
    ta.setXYZ(trailTip, pos.x, pos.y, pos.z);
    ta.needsUpdate = true;
    trail.geometry.setDrawRange(0, k + 2);
  }
  pivot.position.copy(pos);
  pivot.lookAt(heading);
  // too small to see once the camera is over the rooftops: a glowing dot (bugDot) carries on from here
  pivot.visible = Ts < (city ? OUT[0] + 0.02 : 3.1);
  const away = 1 - smooth(seg(Ts, OUT[1] - 0.05, OUT[1] + 0.25));   // her lines fade as the camera dives
  trail.material.opacity = 0.55 * (city ? away : 1 - smooth(seg(Ts, 2.4, 3.0)));
  trail.visible = trail.material.opacity > 0.005;

  // wings: folded at rest, a blur of beats in flight
  const flying = fly > 0;
  for (const w of wings) {
    if (!flying) { w.quaternion.copy(w.userData.rest); w.material.opacity = 0.38; continue; }
    const beat = reduce ? 0.3 : (Math.random() * 2 - 1) * 1.1;
    w.rotation.set(beat * -w.userData.side, (w.userData.side * Math.PI) / 2.3, 0);
    w.material.opacity = reduce ? 0.32 : 0.16;
  }
  // hind legs: Aedes rests with them raised and slowly lifts and lowers them; in flight they trail
  for (const l of legs) {
    let a = 0.24;
    if (!reduce) a += 0.12 * Math.sin(time * 0.55 + l.userData.phase) + 0.04 * Math.sin(time * 1.3 + l.userData.phase * 2);
    if (flying) a += (0.42 + (reduce ? 0 : 0.03 * Math.sin(time * 7)) - a) * smooth(seg(fly, 0, 0.05));
    l.quaternion.setFromAxisAngle(l.userData.axis, a * smooth(clamp(intro * 1.5 - 0.5)));
  }

  /* --- camera, following the mosquito while she flies off --- */
  const cam = cameraAt(Ts);
  const follow = smooth(seg(Ts, 1.1, 1.3)) * (1 - smooth(seg(Ts, 1.6, 2.3)));
  look.copy(cam.t).lerp(pos, follow);
  camera.position.copy(cam.p);
  const d = camera.position.distanceTo(look);
  if (!reduce) {
    const amp = 0.03 * Math.max(1, d * 0.012) * cam.s;
    camera.position.add(tmp.set(Math.sin(time * 0.31) * amp, Math.sin(time * 0.23) * amp * 0.66, Math.cos(time * 0.27) * amp * 0.5));
  }
  camera.lookAt(look);
  // past the last beat the camera stops and the picture scrolls up with the page, like the CTA card beside it
  const up = Math.max(0, Ts - 13) * SEC;
  const larvae = smooth(seg(Ts, 9.2, 9.6)) * (1 - smooth(seg(Ts, 10.0, 10.3)));
  const fov = baseFov * cam.f * (mobile ? 1 - 0.3 * larvae : 1);
  // From the Earth's landing to just after the drop the view is panned so the Earth on the water sits at a set
  // height: on phones in the free band between the capitals card leaving and the slogan coming, scrolling up with
  // the page; on wide screens right of the slogan. This is where it would sit with no pan, in pixels from the top.
  let globeY0 = null;
  if (pacific) {
    camera.updateMatrixWorld();
    tmp.copy(pacific.globeAt.center).applyMatrix4(camera.matrixWorldInverse);
    globeY0 = H * (0.5 - 0.5 * (tmp.y / -tmp.z) / Math.tan(THREE.MathUtils.degToRad(fov) / 2));
  }
  const pan = (low, oy, target) => (globeY0 === null ? oy : lerp(oy, globeY0 - H * target, low));
  if (mobile) {
    // phones: the cards sit at the bottom, so lift the subject further while the tall El Niño cards are up
    // (and for the button, which sits above the CTA card); the larvae sit lower, under the slogan leaving
    const lift = smooth(seg(Ts, 4.6, 5.0)) * (1 - smooth(seg(Ts, 8.9, 9.4))) + smooth(seg(Ts, 12.3, 12.9));
    const low = smooth(seg(Ts, 7.95, 8.3)) * (1 - smooth(seg(Ts, 9.0, 9.5)));
    const oy = H * (0.16 + 0.1 * lift - 0.24 * larvae);
    camera.setViewOffset(W, H, 0, pan(low, oy, clamp(MOB_BAND - Ts, 0.3, 0.72)) + up, W, H);
  } else {
    const low = smooth(seg(Ts, 8.3, 8.6)) * (1 - smooth(seg(Ts, 8.85, 9.25)));   // back as the dark lifts
    camera.setViewOffset(W, H, -W * (0.11 + 0.07 * low), pan(low, -H * 0.02, 0.62) + up, W, H);
  }
  camera.near = clamp(d * 0.02, 0.004, 20);
  camera.far = Math.max(60, d * 6 + 400);
  camera.fov = fov;
  camera.updateProjectionMatrix();
  scene.fog.near = lerp(d + 0.6, d * 0.5, cam.c);
  scene.fog.far = lerp(d + 7, d * 2.3, cam.c);
  fitShadow(look, d);

  /* --- El Niño: the dark, the Earth, and the Earth settling onto the water as its reflection --- */
  let dark = 0, earthOp = 0, waterIn = 1;
  // the drop's age comes from the scroll, not the clock; water.js takes a start time, so hand it time - age
  const age = dropAge(Ts);
  let dropAt = age === null ? null : time - age;
  if (dev && dev.drop != null) dropAt = Ts >= DROP_T ? time - dev.drop : null;
  const liftT = smooth(seg(Ts, E.lift[0], E.lift[1]));
  if (earth && pacific) {
    // the dark lifts once the drop has hit; scrubbing back brings it back
    dark = smooth(seg(Ts, E.dark[0], E.dark[1])) * (1 - liftT);
    waterIn = smooth(seg(Ts, E.swap[0], E.swap[1]));
    const ball = smooth(seg(Ts, E.ball[0], E.ball[1]));
    earthOp = ball * (1 - waterIn);
    if (Ts > E.ball[0] && Ts < DROP_T + 1.2) {
      const zoom = smooth(seg(Ts, E.zoom[0], E.zoom[1])), turn = smooth(seg(Ts, E.turn[0], E.turn[1]));
      const drift = smooth(seg(Ts, E.drift[0], E.drift[1]));
      const lon0 = LON[0] + (LON[1] - LON[0]) * zoom + (LON[2] - LON[1]) * turn + (LON[3] - LON[2]) * drift;
      const lat0 = LAT[0] + (LAT[1] - LAT[0]) * zoom + (LAT[2] - LAT[1]) * turn + (LAT[3] - LAT[2]) * drift;
      const box = smooth(seg(Ts, E.box[0], E.box[1]));
      earth.render(renderer, { lon0, lat0, warm: smooth(seg(Ts, E.warm[0], E.warm[1])), box });
      // in the dark: right of the cards on wide screens; on phones centred, then above the cards as they come up
      // (phones: smaller and higher again under the tall capitals card, so the box stays above it)
      const k8 = mobile ? smooth(seg(Ts, 7.45, 7.95)) : 0;
      const R1 = (mobile ? Math.min(W * 0.37, H * 0.17) : Math.min(H * 0.29, W * 0.2)) * (1 - 0.2 * k8);
      const R0 = Math.max(3.5, R1 * 0.03);
      const R = R0 * Math.pow(R1 / R0, smooth(seg(Ts, E.zoom[0], E.zoom[1] + 0.1)));
      const cx = W * (mobile ? 0.5 : 0.655);
      const cy = H * (mobile ? lerp(lerp(0.42, 0.245, smooth(seg(Ts, 5.4, 5.95))), 0.165, k8) : 0.5);
      const U = earthQuad.material.uniforms, X = earth.ext;
      const ncx = (cx / W) * 2 - 1, ncy = 1 - (cy / H) * 2, ax = (R * X * 2) / W, by = (R * X * 2) / H;
      for (let i = 0; i < 4; i++) U.uQ.value[i].set(ncx + ax * CORNER[i][0], ncy + by * CORNER[i][1], 0, 1);
      // then onto the water: the same image, where the water mirrors it, in perspective
      const land = smooth(seg(Ts, E.land[0], E.land[1]));
      if (land > 0) {
        const g = pacific.globeAt;
        camera.updateMatrixWorld();
        _m4.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse);
        const wc = _q4.set(g.center.x, g.center.y, g.center.z, 1).applyMatrix4(_m4).w;   // scale to w = 1 at the centre
        for (let i = 0; i < 4; i++) {
          tmp.copy(g.center).addScaledVector(g.east, g.radius * X * CORNER[i][0]).addScaledVector(g.north, g.radius * X * CORNER[i][1]);
          _q4.set(tmp.x, tmp.y, tmp.z, 1).applyMatrix4(_m4).multiplyScalar(1 / wc);
          U.uQ.value[i].lerp(_q4, land);
        }
      }
      U.uOp.value = earthOp;
      // the Niño 3.4 label, at the box's north-west corner
      const nw = earth.project(-170, 5, lon0, lat0);
      placeTagPx(tagNino, cx + nw.x * R, cy - nw.y * R - 6, box * (nw.z > 0.2 ? 1 : 0) * (1 - smooth(seg(Ts, E.land[0], E.land[0] + 0.1))));
    } else placeTagPx(tagNino, 0, 0, 0);
  }
  if (pacific) {
    // the broken-up Earth stays on the water while it is dark, and fades as the tank shows round it
    const reveal = waterIn * (1 - Math.max(smooth(seg(Ts, DROP_T + 0.45, DROP_T + 0.95)) * liftT, 1 - dark));
    pacific.update(time, { reveal, dropAt: reduce ? null : dropAt });
    waterLive = dark < 0.01 && Ts > DROP_T + 0.1 && Ts < 10.15;
    if (!waterLive && overWater) { overWater = false; document.documentElement.style.cursor = ""; }
  }

  /* --- the city beats: the flight, the ring, the sweep, the places --- */
  if (city) {
    // her flight: the first stretch over the rooftops (OUT), the rest in the 500 m beat, continuing from there
    const early = Ts < 6;
    const tr = early ? cityOut * smooth(seg(Ts, OUT[0], OUT[1])) : lerp(cityOut, 1, smooth(seg(Ts, B.trail[0], B.trail[1])));
    const head = Ts < OUT[0] ? pos.clone() : cityCurve.getPointAt(Math.max(0.0001, tr));
    // whole segments up to the dot, then one more whose end is moved onto the dot
    const c = Math.min(cityTrailN - 1, Math.floor(tr * cityTrailN));
    const ib = cityTrail.geometry.attributes.instanceStart.data, ia = ib.array;
    if (cityTip >= 0) for (let j = 0; j < 3; j++) ia[cityTip * 6 + 3 + j] = cityPts[cityTip * 3 + 3 + j];
    cityTip = CITY_PRE + c;
    ia[cityTip * 6 + 3] = head.x; ia[cityTip * 6 + 4] = head.y; ia[cityTip * 6 + 5] = head.z;
    ib.needsUpdate = true;
    cityTrail.geometry.instanceCount = CITY_PRE + (tr > 0 ? c + 1 : 0);
    cityTrail.material.opacity = 0.9 * (early ? away : 1) * (1 - 0.6 * smooth(seg(Ts, B.sweep[0], B.sweep[1]))) * (1 - smooth(seg(Ts, B.button[0], B.button[1])));
    cityTrail.visible = early ? Ts > OUT[0] && away > 0.005 : Ts > 10.3;
    bugDot.geometry.attributes.position.setXYZ(0, head.x, head.y, head.z);
    bugDot.geometry.attributes.position.needsUpdate = true;
    bugDot.geometry.attributes.aOn.setX(0, early ? smooth(seg(Ts, OUT[0] - 0.12, OUT[0] + 0.02)) * away : Ts > 10.3 && Ts < B.button[1] ? 1 : 0);
    bugDot.geometry.attributes.aOn.needsUpdate = true;
    bugDot.material.uniforms.uTime.value = time;
    bugDot.material.uniforms.uPx.value = renderer.getPixelRatio();

    RU.uRingP.value = smooth(seg(Ts, B.ring[0], B.ring[1]));
    RU.uRingI.value = (Ts > 10.3 ? 1 : 0) * (1 - smooth(seg(Ts, B.button[0] + 0.08, B.button[1])));
    RU.uGrid.value = smooth(seg(Ts, B.grid[0], B.grid[1])) * (1 - 0.5 * smooth(seg(Ts, B.button[0], B.button[1])));
    RU.uDim.value = smooth(seg(Ts, B.dim[0], B.dim[1]));
    const sw = seg(Ts, B.sweep[0], B.sweep[1]);
    RU.uSweepA.value = RU.uRingA0.value + sw * Math.PI * 2;
    RU.uSweepI.value = Math.sin(Math.PI * clamp(sw * 1.08));
    // a place lights up as the sweep passes it, and stays on
    const on = places.geometry.attributes.aOn, bon = placeBeams.geometry.attributes.aOn;
    const sweepAng = sw * Math.PI * 2, fade = 1 - smooth(seg(Ts, B.button[1], B.button[1] + 0.6)) * 0.4;
    city.sites.forEach((s, i) => {
      const rel = (((s.ang - RU.uRingA0.value) % (Math.PI * 2)) + Math.PI * 2) % (Math.PI * 2);
      const v = smooth(clamp((sweepAng - rel) / 0.35)) * fade * (Ts > 10.3 ? 1 : 0);
      on.setX(i, v);
      bon.setX(i * 2, v); bon.setX(i * 2 + 1, v);
    });
    on.needsUpdate = true; bon.needsUpdate = true;
    places.material.uniforms.uTime.value = reduce ? 0.3 : time;
    places.material.uniforms.uPx.value = renderer.getPixelRatio();
    const tagA = smooth(seg(Ts, B.sweep[0] + 0.3, B.sweep[1])) * (1 - smooth(seg(Ts, B.button[0] - 0.12, B.button[0] + 0.05)));
    for (const { s, e } of placeTags) {
      const i = city.sites.indexOf(s);
      placeTag(e, s.pos, tagA * on.getX(i), e.classList.contains("left") ? -14 : 14, 0);
    }
    const ra = RU.uRingA0.value - 0.12;
    placeTag(tagRing, tmp.set(Math.cos(ra) * 500, GROUND, Math.sin(ra) * 500),
      smooth(seg(Ts, B.ring[1] - 0.1, B.ring[1] + 0.15)) * (1 - smooth(seg(Ts, B.button[0] - 0.12, B.button[0] + 0.05))), 10, 0);
  }
  placeTag(tagSpecies, pos, smooth(seg(Ts, 0.86, 0.97)) * (1 - smooth(seg(Ts, 1.1, 1.2))), mobile ? -W * 0.1 : W * 0.06, mobile ? -H * 0.2 : -H * 0.2);
  if (larvaPin) placeTag(tagLarva, larvaPin, smooth(seg(Ts, 9.45, 9.6)) * (1 - smooth(seg(Ts, 9.95, 10.08))), 12, -2);
  placeRingButton(city ? smooth(seg(Ts, B.button[0], B.button[1])) : 0);

  // in the full dark the scene is not drawn at all
  if (dark > 0.999) renderer.clear();
  else renderer.render(scene, camera);
  if (dark > 0.001 || earthOp > 0.001) {
    darkQuad.visible = dark > 0.001;
    darkQuad.material.uniforms.uA.value = dark;
    earthQuad.visible = earthOp > 0.001;
    renderer.autoClear = false;
    renderer.render(overlay, overlayCam);
    // once the Earth is on the water: the water's Earth and the drop alone over the dark (layer 1), so the drop
    // falls in the black and no part of the tank shows. Scaled by the dark, so the sum stays one image as it lifts.
    if (pacific && dark > 0.001 && waterIn > 0.001) {
      const mask = camera.layers.mask, bg = scene.background;
      camera.layers.set(1);
      scene.background = null;
      renderer.shadowMap.autoUpdate = false;
      pacific.uniforms.uIso.value = dark;
      renderer.render(scene, camera);
      pacific.uniforms.uIso.value = 0;
      renderer.shadowMap.autoUpdate = true;
      scene.background = bg;
      camera.layers.mask = mask;
    }
    renderer.autoClear = true;
  }
  requestAnimationFrame(frame);
}

/* ---------- headless screenshots (?dev): go(T, time, dropAge) jumps there and renders ---------- */
if (dev) {
  dev.go = (T, time, drop) => new Promise((ok) => {
    dev.T = T; dev.time = time == null ? 6 : time; dev.drop = drop == null ? null : drop;
    scrollTo(0, T * SEC);
    let n = 0;
    const step = () => (++n < 4 ? requestAnimationFrame(step) : ok({ T, scrollY: Math.round(scrollY) }));
    requestAnimationFrame(step);
  });
  window.__dev = dev;
  dev.scene = () => ({ pacific, city, camera });
}
