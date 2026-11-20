// Prototype 7, El Niño scene: the Earth, and the still water inside the tank.
// makeEarth draws the Earth (NASA Blue Marble, the NOAA OISST v2.1 sea-surface-temperature anomaly as a tint,
// the Niño 3.4 box) into a render target. app.js shows it in the dark; the water mirrors the same image, a drop
// falls from the lid, ripples break the reflection up, and the Aedes larvae hanging at the surface show.
//
//   const earth = makeEarth({ sst: window.TAMPA.sst, dayUrl: "earth.jpg" });
//   earth.render(renderer, { lon0, lat0, warm, box });   // redraws only when the view changed
//   const pw = makePacificWater({ waterMesh, globe: earth.texture, globeExt: earth.ext });
//   scene.add(pw.group);
//   pw.update(time, { reveal, dropAt });            // every frame; pure in its arguments, so scrubbing works
//   pw.touch(x, z, time, tap);                      // the visitor's pointer: a faint ripple, or (tap) a drop
//                                                   // falling there; larvae near it take fright and dive
//   pw.isolate                                      // the water and drop meshes app.js draws alone over the
//                                                   // dark (with uniforms.uIso > 0 the water shows only its Earth)
//
// Draw calls added: larvae (1 mesh), pendant drop + falling drop + crown (3 meshes, at most 2 visible at once),
// splash droplets (1 instanced mesh). The water mesh keeps its draw call but becomes transparent (premultiplied,
// no depth write: the larvae under it read through).
import * as THREE from "three";

const DEG = Math.PI / 180;
const LMAX = 16;                                   // larvae: uniform arrays are sized for this many
const SMAX = 8;                                    // ripples from the visitor's pointer, at once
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

/* ---------- the Earth: drawn per pixel on the GPU into a square render target ---------- */
// An orthographic globe: NASA Blue Marble (December 2004, public domain) with the NOAA OISST anomaly as a tint
// over the sea and the Niño 3.4 box. app.js shows the target on screen during the El Niño cards, and the water
// below mirrors the same target, so the Earth on screen and its reflection are one image.
const EXT = 1.25;                                  // the target spans ±EXT globe radii (room for the atmosphere)

async function sstTexture(sst) {
  const img = new Image();
  img.src = sst.uri;
  await img.decode();
  const c = document.createElement("canvas");
  c.width = sst.w; c.height = sst.h;
  const cx = c.getContext("2d", { willReadFrequently: true });
  cx.drawImage(img, 0, 0);
  const raw = cx.getImageData(0, 0, sst.w, sst.h).data;
  // R: warm anomaly, G: cool anomaly (both 0..5 °C), B: sea. Row 0 is the northernmost row (v = 0).
  const n = sst.w * sst.h, d = new Uint8Array(n * 4);
  for (let i = 0; i < n; i++) {
    const v = raw[i * 4];
    d[i * 4 + 3] = 255;
    if (v === 255) continue;                       // land
    const a = v / (sst.scale || 25.4) + (sst.offset ?? -5);
    d[i * 4] = Math.round(clamp(a / 5) * 255);
    d[i * 4 + 1] = Math.round(clamp(-a / 5) * 255);
    d[i * 4 + 2] = 255;
  }
  const t = new THREE.DataTexture(d, sst.w, sst.h);
  t.wrapS = THREE.RepeatWrapping;
  t.minFilter = t.magFilter = THREE.LinearFilter;
  t.needsUpdate = true;
  return t;
}

const EARTH_FRAG = /* glsl */ `
  uniform sampler2D uDay, uSst;
  uniform float uLon0, uLat0, uWarm, uBox, uLine;
  uniform vec4 uGrid;                              // sst: lon0, lat0, step (degrees), unused
  uniform vec2 uGridN;                             // sst: columns, rows
  uniform vec3 uL;                                 // towards the light, view space
  varying vec2 vUv;
  #define DEG 0.017453292519943295
  #define EXT ${EXT.toFixed(2)}
  void main() {
    vec2 q = (vUv * 2.0 - 1.0) * EXT;              // globe radii, x east, y north
    float r = length(q);
    float aa = fwidth(r) * 1.5;
    float cover = 1.0 - smoothstep(1.0 - aa, 1.0, r);
    vec3 L = normalize(uL);
    // a soft blue atmosphere beyond the limb, a little stronger on the lit side
    float t = max(r - 1.0, 0.0);
    float side = 0.5 + 0.5 * max(dot(q / max(r, 1e-4), normalize(L.xy)), 0.0);
    vec3 atm = vec3(0.30, 0.55, 1.0) * (exp(-t / 0.012) * 0.30 + exp(-t / 0.05) * 0.08) * side;
    vec3 col = vec3(0.0);
    if (r < 1.0) {
      float pz = sqrt(max(1.0 - r * r, 0.0));
      float cl = cos(uLat0 * DEG), sl = sin(uLat0 * DEG);
      float xx = pz * cl - q.y * sl, zz = q.y * cl + pz * sl;
      float lon = mod(atan(q.x, xx) / DEG + uLon0 + 180.0, 360.0) - 180.0;
      float lat = asin(clamp(zz, -1.0, 1.0)) / DEG;
      // Blue Marble; the derivatives skip the ±180° seam so the mip level stays right there
      vec2 uv = vec2((lon + 180.0) / 360.0, (lat + 90.0) / 180.0);
      vec2 dx = dFdx(uv), dy = dFdy(uv);
      dx.x -= floor(dx.x + 0.5); dy.x -= floor(dy.x + 0.5);
      vec3 day = textureGrad(uDay, uv, dx, dy).rgb;
      vec3 n = vec3(q, pz);
      float lit = 0.55 + 0.6 * smoothstep(-0.45, 0.9, dot(n, L));
      // the sea anomaly: a restrained red over warm water, a faint blue over cool water
      vec2 su = vec2(((lon - uGrid.x) / uGrid.z + 0.5) / uGridN.x, ((uGrid.y - lat) / uGrid.z + 0.5) / uGridN.y);
      vec4 s = texture2D(uSst, su);
      float an = (s.r - s.g) * 5.0;
      float warm = smoothstep(0.9, 3.2, an) * s.b * uWarm;
      float cool = smoothstep(-0.6, -2.0, an) * s.b * uWarm;
      vec3 hot = mix(vec3(0.24, 0.035, 0.02), vec3(0.44, 0.07, 0.03), smoothstep(2.0, 4.0, an));
      day = mix(day, hot, warm * 0.55);
      day += vec3(0.0, 0.008, 0.03) * cool;
      col = day * lit * 1.35;
      // the Niño 3.4 box (5°S-5°N, 170°W-120°W): a crisp dashed line, drawn on around its edge
      vec2 bq = abs(vec2(lon + 145.0, lat)) - vec2(25.0, 5.0);
      float sd = length(max(bq, 0.0)) + min(max(bq.x, bq.y), 0.0);
      float fw = min(fwidth(sd), 0.6) + 1e-3;
      float line = 1.0 - smoothstep(uLine - fw, uLine + fw, abs(sd));
      float shade = exp(-pow(abs(sd) / (uLine * 3.0), 2.0));
      float per = fract(atan(lat / 5.0, -(lon + 145.0) / 25.0) / 6.2831853 + 0.5);
      float drawn = smoothstep(uBox * 1.04 - 0.02, uBox * 1.04 - 0.04, per);
      float dash = smoothstep(0.30, 0.38, abs(fract((lon + lat) / 2.4) - 0.5));
      float k = drawn * pow(pz, 0.3);
      col *= 1.0 - 0.45 * shade * k;
      col = mix(col, vec3(1.0, 0.93, 0.82) * 1.25, line * dash * k);
      // the atmosphere seen through, towards the limb
      col = mix(col, vec3(0.30, 0.52, 0.95) * (0.35 + 0.65 * lit), pow(1.0 - pz, 2.6) * 0.5);
    }
    gl_FragColor = vec4(col * cover + atm * (1.0 - cover), 1.0);
  }`;

export function makeEarth({ sst, dayUrl, size = 1536, anisotropy = 8 }) {
  const rt = new THREE.WebGLRenderTarget(size, size, {
    type: THREE.HalfFloatType, generateMipmaps: true,
    minFilter: THREE.LinearMipmapLinearFilter, magFilter: THREE.LinearFilter, depthBuffer: false,
  });
  const U = {
    uDay: { value: null }, uSst: { value: null },
    uLon0: { value: -60 }, uLat0: { value: -10 }, uWarm: { value: 0 }, uBox: { value: 0 },
    uLine: { value: 0.3 },
    uGrid: { value: new THREE.Vector4(sst.lon0, sst.lat0, sst.step, 0) },
    uGridN: { value: new THREE.Vector2(sst.w, sst.h) },
    uL: { value: new THREE.Vector3(-0.5, 0.5, 0.7) },
  };
  const scene = new THREE.Scene();
  const quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({
    uniforms: U, depthTest: false, depthWrite: false,
    vertexShader: "varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }",
    fragmentShader: EARTH_FRAG,
  }));
  quad.frustumCulled = false;
  scene.add(quad);
  const cam = new THREE.Camera();

  const dayP = new Promise((ok, fail) => new THREE.TextureLoader().load(dayUrl, ok, undefined, fail)).then((t) => {
    t.colorSpace = THREE.SRGBColorSpace;
    t.wrapS = THREE.RepeatWrapping;
    t.anisotropy = anisotropy;
    U.uDay.value = t;
  });
  const ready = Promise.all([dayP, sstTexture(sst).then((t) => { U.uSst.value = t; })]).then(() => true);
  let isReady = false, key = "";
  ready.then(() => { isReady = true; }, () => {});

  // draws the target again only when the view changed
  function render(renderer, { lon0, lat0, warm, box }) {
    if (!isReady) return false;
    const k = [lon0, lat0, warm, box].map((v) => v.toFixed(4)).join();
    if (k === key) return true;
    key = k;
    U.uLon0.value = lon0; U.uLat0.value = lat0; U.uWarm.value = warm; U.uBox.value = box;
    const prev = renderer.getRenderTarget();
    renderer.setRenderTarget(rt);
    renderer.render(scene, cam);
    renderer.setRenderTarget(prev);
    return true;
  }
  // screen position of a point on the globe (lon, lat in degrees) in globe radii, x east, y north; z > 0 is visible
  function project(lon, lat, lon0, lat0) {
    const dl = (lon - lon0) * DEG, la = lat * DEG, c0 = Math.cos(lat0 * DEG), s0 = Math.sin(lat0 * DEG);
    const x = Math.cos(la) * Math.sin(dl), y = Math.sin(la), z = Math.cos(la) * Math.cos(dl);
    return { x, y: y * c0 - z * s0, z: y * s0 + z * c0 };
  }
  return { texture: rt.texture, ext: EXT, ready, render, project, uniforms: U };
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
  waterMesh,
  globe = null,                                    // the Earth's render target texture (makeEarth), or null
  globeExt = EXT,                                  // half-width of that texture, in globe radii
  center = [-0.16, -0.034],                        // world x, z of the globe centre on the water (the drop lands
  radius = 0.09,                                   //   in the Niño 3.4 box); globe radius on the water, m
  north = [1, 0],                                  // world xz direction that is north
  dropFrom = new THREE.Vector3(-0.16, 0.9634, -0.06),  // a point on the lid's underside (raycast in tampa.glb)
  glow = 1.0,                                      // emissive gain of the reflection (1: as bright as on screen)
  lightDir = [-4.5, 2.6, 2.2],                     // towards the key light (app.js's key.position)
  envReflect = 0.04,                               // share of the scene environment the water mirrors
  larvaCount = 14,
  larvaLength = 0.007,
  larvaSpots = null,                               // optional [[x, z, headingDeg, tiltDeg], ...]
  seed = 7,
} = {}) {
  const group = new THREE.Group();
  group.name = "PacificWater";
  waterMesh.geometry.computeBoundingBox();
  const bb = waterMesh.geometry.boundingBox.clone().applyMatrix4(waterMesh.matrixWorld);
  const surfY = (bb.min.y + bb.max.y) / 2 || 0.62;
  const nv = new THREE.Vector2(north[0], north[1]).normalize();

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
    larvae.push({ anchor, lat: lw2, axis: bw, period: 5.5 + rnd() * 7, off: rnd() * 20, idle: rnd() * 6.28, fright: -1e4 });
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
    // fright (the visitor's pointer or a ripple reached it): Aedes larvae lash and dive when the water stirs
    const f = time - L.fright;
    if (f >= 0 && f < 4) {
      const env = f < 1.1 ? Math.pow(Math.sin((Math.PI * f) / 1.1), 0.6) : 0;
      amp += larvaLength * 0.15 * env;
      ph += f * 6.2832 * 4.2;
      const depth = 0.018 + 0.01 * hash2(i + 57, Math.floor(L.fright * 10));
      dive = Math.max(dive, depth * (1 - Math.pow(1 - seg(f, 0.05, 0.6), 2)) * (1 - smooth(seg(f, 1.4, 4))));
    }
    LV.amp = amp; LV.ph = ph; LV.dive = dive;
    return LV;
  }

  /* ----- water material ----- */
  const WU = {
    uGlobe: { value: globe }, uHasGlobe: { value: globe ? 1 : 0 },
    uTime: { value: 0 }, uReveal: { value: 1 }, uGlow: { value: glow }, uIso: { value: 0 },
    uCenter: { value: new THREE.Vector2(center[0], center[1]) }, uRadius: { value: radius },
    uNorth: { value: nv }, uK: { value: 1 / globeExt },
    uImpact: { value: -1e4 }, uImpactPos: { value: impactXZ },
    uStir: { value: Array.from({ length: SMAX }, () => new THREE.Vector4(0, 0, -1e4, 0)) },   // x, z, start, gain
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
        uniform float uTime, uReveal, uGlow, uRadius, uK, uImpact, uHasGlobe, uIso;
        uniform vec2 uCenter, uNorth, uImpactPos;
        uniform vec4 uStir[${SMAX}];
        uniform vec3 uMen[${LMAX}];
        uniform int uNMen;
        uniform float uRimR, uLidR, uLidY;
        uniform vec2 uLidC;
        uniform vec3 uSky, uLightDir, uBeam;
        uniform float uEnvK;
        float inGap(vec2 hp) {
          return smoothstep(uRimR, uRimR - 0.03, length(hp)) * smoothstep(uLidR, uLidR + 0.03, length(hp - uLidC));
        }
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
        // rings spreading from where something touched the water, tau s ago; A scales them
        vec2 ripple(vec2 p, vec2 c, float tau, float A, inout float ring) {
          if (!(tau > 0.0 && tau < 7.0) || A <= 0.0) return vec2(0.0);
          vec2 dv = p - c;
          float d = length(dv) + 1e-5;
          float dh = 0.0;
          for (int i = 0; i < 4; i++) {
            float fi = float(i);
            float r = 0.15 * (tau - fi * 0.24);
            if (r <= 0.0) continue;
            float x = d - r;
            float sig = 0.006 + 0.010 * (tau - fi * 0.24);
            float kw = 6.2832 / (0.011 + 0.004 * fi);
            float amp = A * 0.00095 * exp(-tau / 1.25) * pow(0.72, fi) / sqrt(1.0 + r / 0.015);
            float gg = exp(-x * x / (sig * sig));
            dh += amp * (kw * cos(kw * x) - 2.0 * x / (sig * sig) * sin(kw * x)) * gg;
            ring += amp * kw * gg;
          }
          // the first instants: a dimple where it landed
          float c0 = A * exp(-tau / 0.25) * 0.0016;
          dh += c0 * (2.0 * d / 0.000036) * exp(-d * d / 0.000036);
          return dh * dv / d;
        }
        vec2 waterSlope(vec2 p, out float ring) {
          vec2 g = vec2(0.0);
          ring = 0.0;
          g += 0.004 * vec2(sin(p.x * 23.0 + uTime * 0.35) * cos(p.y * 17.0 - uTime * 0.27),
                            cos(p.x * 19.0 - uTime * 0.31) * sin(p.y * 29.0 + uTime * 0.22));
          g += ripple(p, uImpactPos, uTime - uImpact, 1.0, ring);
          for (int i = 0; i < ${SMAX}; i++) g += ripple(p, uStir[i].xy, uTime - uStir[i].z, uStir[i].w, ring);
          return g;
        }
        vec2 gSlope; float gRing; vec3 gNW; vec3 gEarth;`)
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
          // the Earth, as if reflected: globe-local coordinates (east, north) in globe radii
          vec2 rel = vWPos.xz - uCenter;
          vec2 east = vec2(-uNorth.y, uNorth.x);
          vec2 q = vec2(dot(rel, east), dot(rel, uNorth)) / uRadius;
          float sl = length(gSlope);
          q += gSlope * 0.45;                       // refraction-like warp from the ripples
          vec2 uv = 0.5 + 0.5 * q * uK;
          float inside = step(0.0, uv.x) * step(uv.x, 1.0) * step(0.0, uv.y) * step(uv.y, 1.0) * uHasGlobe;
          vec3 earth = texture2D(uGlobe, clamp(uv, 0.0, 1.0)).rgb * inside;
          // ripples break the image up: crests catch it, troughs scatter it
          float brk = clamp(1.0 - smoothstep(0.03, 0.45, sl) * 0.75 + gRing * 0.25, 0.0, 1.6);
          gEarth = earth * uGlow * brk * uReveal;
          totalEmissiveRadiance += gEarth;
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
        // the isolated pass in the dark (app.js): only the mirrored Earth, added onto the black
        if (uIso > 0.0) { outgoingLight = gEarth * uIso; diffuseColor.a = 0.0; }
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

  /* ----- the visitor's touches: ripples, a bead falling where they tap, frightened larvae ----- */
  const TAP_H = 0.035, TAP_FALL = 0.32, TAP_R = 0.0016, HOP_T = 0.5;
  const taps = [];                                 // { x, z, t0 } of beads falling or hopping back
  const tapBeads = new THREE.InstancedMesh(sphereGeo, dropMat, 8);
  tapBeads.name = "TapBeads";
  tapBeads.frustumCulled = false;
  tapBeads.renderOrder = 3;
  group.add(tapBeads);
  let stirN = 0;
  function stir(x, z, t, gain) {
    WU.uStir.value[stirN++ % SMAX].set(x, z, t, gain);
    // the rings frighten the larvae they reach (the first ring travels at 0.15 m/s)
    const reach = 0.012 + gain * 0.04;
    for (const L of larvae) {
      const d = Math.hypot(L.anchor.x - x, L.anchor.z - z);
      if (d < reach && !(L.fright > t - 3)) L.fright = t + d / 0.15;
    }
  }
  function touch(x, z, time, tap = false) {
    if (tap) {
      taps.push({ x, z, t0: time });
      if (taps.length > 4) taps.shift();
      stir(x, z, time + TAP_FALL, 0.75);
    } else stir(x, z, time, 0.18);
  }
  function updateTaps(time) {
    for (let i = 0; i < 8; i++) tapBeads.setMatrixAt(i, zero);
    taps.forEach((tp, j) => {
      const u = time - tp.t0;
      if (u < 0) return;
      if (u < TAP_FALL) {                          // falling, a touch stretched
        const k = u / TAP_FALL;
        tapBeads.setMatrixAt(j * 2, mtx.compose(vP.set(tp.x, surfY + TAP_R + TAP_H * (1 - k * k), tp.z), q0,
          vS.set(TAP_R * 0.92, TAP_R * 1.18, TAP_R * 0.92)));
      } else if (u < TAP_FALL + HOP_T) {           // a small bead hops back out of the water and falls in again
        const v = (u - TAP_FALL) / HOP_T, r = TAP_R * 0.55;
        tapBeads.setMatrixAt(j * 2 + 1, mtx.compose(vP.set(tp.x, surfY + 0.007 * Math.sin(Math.PI * v), tp.z), q0, vS.set(r, r, r)));
      }
    });
    tapBeads.instanceMatrix.needsUpdate = true;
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
    updateTaps(time);
  }
  update(0, { reveal: 1, dropAt: null });

  return {
    group, update, touch,
    uniforms: WU,                                  // tuning: uGlow, uCenter, uRadius, uNorth live
    globeAt: { center: new THREE.Vector3(center[0], surfY, center[1]), radius,
      north: new THREE.Vector3(nv.x, 0, nv.y), east: new THREE.Vector3(-nv.y, 0, nv.x) },
    surfaceY: surfY,
    larvaAnchors: larvae.map((l) => l.anchor.clone()),
    _larvae: larvae, _larvaState: larvaState,
    impactTime: (dropAt) => dropAt + IMPACT,       // when the drop reaches the water
    // what app.js draws alone over the dark: the water (with uIso set, only its Earth) and the drop
    isolate: [waterMesh, pendant, drop, crown, drops, tapBeads],
  };
}
