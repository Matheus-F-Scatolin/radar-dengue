// Prototype 7, "A tampa": first scene. A water tank with its lid pushed aside; a mosquito climbs out of the gap,
// the camera pushes in to it, it takes off and the camera pulls back. Scroll drives everything after the intro.
// Models: tampa.glb from build_scene.py, mosquito.glb from build_mosquito.py (both Blender). Needs an http
// server (the glbs are fetched).
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { DRACOLoader } from "three/addons/loaders/DRACOLoader.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";

const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const seg = (x, a, b) => clamp((x - a) / (b - a));
const smooth = (t) => t * t * (3 - 2 * t);
const V = (x, y, z) => new THREE.Vector3(x, y, z);

/* ---------- renderer, scene, lights ---------- */
const canvas = document.getElementById("c");
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance" });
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

const key = new THREE.DirectionalLight(0xffc48c, 3.2);          // late-afternoon sun, low, on the gap side
key.position.set(-4.5, 2.6, 2.2);
key.castShadow = true;
key.shadow.mapSize.set(2048, 2048);
Object.assign(key.shadow.camera, { left: -2.5, right: 2.5, top: 2.5, bottom: -2.5, near: 0.5, far: 12 });
key.shadow.bias = -0.0004;
key.shadow.normalBias = 0.01;
scene.add(key);
const rim = new THREE.DirectionalLight(0x8fb4ff, 1.6);           // cool rim from behind
rim.position.set(3, 2.8, -3.5);
scene.add(rim);
scene.add(new THREE.HemisphereLight(0x3a4250, 0x0a0806, 0.35));

const camera = new THREE.PerspectiveCamera(30, 1, 0.01, 60);

/* ---------- layout ---------- */
let W = 1, H = 1, mobile = false, baseFov = 30;
function layout() {
  W = innerWidth || 1; H = innerHeight || 1; mobile = W < 820;
  renderer.setPixelRatio(Math.min(devicePixelRatio, mobile ? 1.5 : 2));
  renderer.setSize(W, H, false);
  camera.aspect = W / H;
  // keep the horizontal field of a 16:10 screen on portrait phones
  const a = W / H;
  baseFov = a < 1.3 ? Math.min(62, (2 * Math.atan(Math.tan((30 * Math.PI) / 360) * 1.6 / a) * 180) / Math.PI) : 30;
  if (mobile) camera.setViewOffset(W, H, 0, H * 0.16, W, H);      // subject up, cards at the bottom
  else camera.setViewOffset(W, H, -W * 0.11, -H * 0.02, W, H);             // subject right, cards on the left
  camera.updateProjectionMatrix();
}
addEventListener("resize", layout);
layout();

/* ---------- scroll ---------- */
const scrollT = () => (H > 0 ? scrollY / H : 0);    // screens scrolled (a hidden tab can report height 0)
let Ts = scrollT();

/* ---------- choreography ---------- */
const MOSQ_SCALE = 0.05;                            // the model is 1 unit from head to abdomen tip
const PERCH = V(-0.75, 0.897, 0.0);
const emerge = new THREE.CatmullRomCurve3([V(-0.62, 0.78, -0.10), V(-0.69, 0.86, -0.075), V(-0.735, 0.895, -0.035), PERCH]);
const PERCH_DIR = V(-0.22, -0.04, 1).normalize();   // along the rim, side-on to the macro camera
const flight = new THREE.CatmullRomCurve3([
  PERCH, V(-0.80, 0.97, 0.07), V(-0.96, 1.07, 0.28), V(-1.02, 1.32, 0.55), V(-0.62, 1.66, 0.62),
  V(-0.02, 1.86, 0.22), V(0.30, 1.98, -0.38), V(-0.15, 2.08, -0.68),
], false, "catmullrom", 0.4);
const HOVER = V(-0.15, 2.08, -0.68);

// camera keys: T in screens scrolled
const KEYS = [
  { T: 0.00, p: V(-2.55, 1.6, 1.75), t: V(-0.38, 0.7, 0.0), f: 1.0 },
  { T: 0.22, p: V(-2.55, 1.6, 1.75), t: V(-0.38, 0.7, 0.0), f: 1.0 },
  { T: 0.95, p: V(-1.02, 0.96, 0.038), t: V(-0.748, 0.885, 0.0), f: 0.9 },
  { T: 1.12, p: V(-1.03, 0.965, 0.048), t: V(-0.748, 0.885, 0.0), f: 0.9 },
  { T: 1.50, p: V(-1.55, 1.25, 0.95), t: V(-0.85, 1.05, 0.25), f: 1.0 },
  { T: 2.55, p: V(-3.8, 5.6, 5.2), t: V(0.0, 0.7, 0.0), f: 1.05 },
];
function cameraAt(T) {
  let i = 0;
  while (i < KEYS.length - 2 && T > KEYS[i + 1].T) i++;
  const a = KEYS[i], b = KEYS[i + 1];
  const t = smooth(seg(T, a.T, b.T));
  return { p: a.p.clone().lerp(b.p, t), t: a.t.clone().lerp(b.t, t), f: a.f + (b.f - a.f) * t };
}

/* ---------- flight trail: a thin warm line drawn behind her ---------- */
const TRAIL_N = 400;
const trail = new THREE.Line(
  new THREE.BufferGeometry().setFromPoints(flight.getSpacedPoints(TRAIL_N - 1)),
  new THREE.LineBasicMaterial({ color: 0xff8a3d, transparent: true, opacity: 0.55, depthWrite: false, fog: false }),
);
trail.geometry.setDrawRange(0, 0);
scene.add(trail);

/* ---------- load the models ---------- */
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

let mosq = null, pivot = null, wings = [], legs = [], water = null;
const loader = new GLTFLoader();
const draco = new DRACOLoader();
draco.setDecoderPath("https://cdn.jsdelivr.net/npm/three@0.170.0/examples/jsm/libs/draco/gltf/");
loader.setDRACOLoader(draco);
const load = (url) => new Promise((ok, fail) => loader.load(url, ok, undefined, fail));

Promise.all([load("tampa.glb"), load("mosquito.glb")]).then(([tank, bug]) => {
  const root = tank.scene;
  root.traverse((o) => {
    if (!o.isMesh) return;
    o.castShadow = true;
    o.receiveShadow = true;
  });
  const slab = root.getObjectByName("Slab");
  slab.castShadow = false;
  slab.scale.x *= 3; slab.scale.z *= 3;            // its edge showed in the high shot; the fog hides it at 24 m
  water = root.getObjectByName("Water");
  water.material = new THREE.MeshPhysicalMaterial({ color: 0x050b0d, roughness: 0.03, metalness: 0, envMapIntensity: 1.6 });
  water.receiveShadow = false;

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
  const loading = document.getElementById("loading");
  loading.style.opacity = 0;
  setTimeout(() => loading.remove(), 900);
  requestAnimationFrame(frame);
}).catch((e) => {
  document.getElementById("loading").textContent = "não foi possível carregar a cena";
  console.error(e);
});

/* ---------- loop ---------- */
const t0 = performance.now();
const look = new THREE.Vector3(), tmp = new THREE.Vector3();
function frame(now) {
  const time = (now - t0) / 1000;
  const T = scrollT();
  Ts = reduce ? T : Ts + (T - Ts) * 0.1;
  if (!(Math.abs(T - Ts) >= 0.0005)) Ts = T;          // also resets a NaN

  // the mosquito: intro (time) climbs out of the gap, then scroll takes over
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
    const u = 1 - Math.pow(1 - fly, 1.8);           // quick lift-off, slow arrival
    pos = flight.getPointAt(u);
    const lift = smooth(seg(fly, 0, 0.06));         // turn from the rim into the climb instead of snapping
    heading = pos.clone().add(flight.getTangentAt(Math.min(u, 0.999)).lerp(PERCH_DIR, 1 - lift).normalize());
    trail.geometry.setDrawRange(0, Math.floor(u * TRAIL_N));
    if (!reduce) {
      pos.add(V(Math.sin(time * 9) * 0.004, Math.sin(time * 13) * 0.006, Math.cos(time * 11) * 0.004));
      // ease into slow loops over the tank at the end of the path
      const h = smooth(seg(fly, 0.75, 1));
      if (h > 0) {
        const loop = V(Math.sin(time * 0.9) * 0.35, Math.sin(time * 1.3) * 0.1, Math.cos(time * 0.9) * 0.35 - 0.35);
        pos.lerp(HOVER.clone().add(loop), h);
        heading.lerp(pos.clone().add(V(Math.cos(time * 0.9), 0, -Math.sin(time * 0.9))), h);
      }
    }
  }
  pivot.position.copy(pos);
  pivot.lookAt(heading);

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

  // camera, following the mosquito while it flies off
  const cam = cameraAt(Ts);
  const follow = smooth(seg(Ts, 1.1, 1.3)) * (1 - smooth(seg(Ts, 1.6, 2.3)));
  look.copy(cam.t).lerp(pos, follow);
  camera.position.copy(cam.p);
  if (!reduce) camera.position.add(tmp.set(Math.sin(time * 0.31) * 0.03, Math.sin(time * 0.23) * 0.02, 0));
  camera.lookAt(look);
  const d = camera.position.distanceTo(look);
  scene.fog.near = d + 0.6; scene.fog.far = d + 7;
  const fov = baseFov * cam.f;
  if (Math.abs(camera.fov - fov) > 0.01) { camera.fov = fov; camera.updateProjectionMatrix(); }

  renderer.render(scene, camera);
  requestAnimationFrame(frame);
}
