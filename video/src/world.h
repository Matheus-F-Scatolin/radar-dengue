// world.h: everything the film shows, built from code: the quintal, the tyre, the varanda with the hammock and the
// leg, the hospital corridor. The one scanned asset is the mosquito (work/mosquito.bin, see tools/convert_mosquito.py).
#pragma once
#include "mesh.h"

static const V3 SUN_DIR = norm(V3(0.497f, 0.50f, -0.709f)); // 30 degrees up, ahead and to the right of the cat's walk
static const V3 TYRE_C(6.3f, 0, 4.2f);
static const float TYRE_SINK = 0.06f, WATER_Y = 0.05f;
static const float FLOOR_Y = 0.12f;      // varanda floor
static const float HOSP_X = 200.0f;      // the hospital sits far away in the same scene
static const float MOSQ_S = 0.0068f;     // metres per mosquito body length (a slightly generous female)
static const float LINE_Z = 8.3f, LINE_Y = 1.86f;
// the pool on the west side of the yard (last shots): water rectangle, water level, coping top, depth
static const float PX0 = 0.9f, PX1 = 4.3f, PZ0 = 2.65f, PZ1 = 4.65f, POOL_WY = 0.012f, POOL_TOP = 0.06f, POOL_D = 0.9f, POOL_RIM = 0.2f, POOL_DECK = 0.8f;
static const V3 POOL_C(2.6f, 0, 3.65f), POOL_M(2.95f, POOL_WY, 4.54f); // centre of the water; where the larvae hang, by the north edge

struct InstRec { int geo; M34 xf; u32 mask; u32 seed; int when = 0; }; // when: 0 always, 1 only from the pool shots on, 2 only before them

struct World {
  std::vector<Mesh> geo;
  std::vector<InstRec> inst;               // static instances
  int gMosq[5] = {-1, -1, -1, -1, -1};     // body, wing L, wing R, hind leg L, hind leg R
  V3 pivot[5], axis[5];
  Mesh bodyRest;
  std::vector<V3> feet;                    // contact points in mosquito object space (body lengths)
  int gLarvae = -1, gIV = -1, gPaw = -1;
  std::vector<int> gCloth; std::vector<V3> clothHang;
  M34 legXf; V3 bitePos, biteN;            // world
  V3 mosqWater;                            // where she stands on the water
  int add(Mesh&& m) { geo.push_back(std::move(m)); return (int)geo.size() - 1; }
  void put(int g, const M34& xf, u32 seed = 0, u32 mask = 1) { inst.push_back({g, xf, mask, seed}); }
};

static void setAux(Mesh& m, size_t v0, int comp, float val) { for (size_t i = v0; i < m.p.size(); i++) m.a[i * 4 + comp] = val; }
static void disc(Mesh& m, V3 c, float r, int segs, int mat, u32 tint) {
  u32 c0 = m.vert(c, V3(0, 1, 0), 0, 0, 0, 0); u32 v0 = (u32)m.p.size();
  for (int s = 0; s < segs; s++) { float a = 2 * PI * s / segs; m.vert(c + V3(r * cosf(a), 0, r * sinf(a)), V3(0, 1, 0), cosf(a), sinf(a), r, 0); }
  for (int s = 0; s < segs; s++) m.tri(c0, v0 + (s + 1) % segs, v0 + s, mat, tint);
}
static void cyl(Mesh& m, V3 a, V3 b, float r, int sides, int mat, u32 tint) { tube(m, {a, b}, {r, r}, sides, mat, tint, true); }

// ---------------------------------------------------------------- the mosquito
static bool loadMosquito(World& w, const char* path) {
  FILE* f = fopen(path, "rb"); if (!f) return false;
  char magic[4]; u32 cnt; fread(magic, 1, 4, f); fread(&cnt, 4, 1, f);
  for (u32 o = 0; o < cnt; o++) {
    char name[17] = {0}; u32 nv, nt; float pv[3], ax[3];
    fread(name, 1, 16, f); fread(&nv, 4, 1, f); fread(&nt, 4, 1, f); fread(pv, 4, 3, f); fread(ax, 4, 3, f);
    std::vector<float> vb((size_t)nv * 7); std::vector<u32> ib((size_t)nt * 3); fread(vb.data(), 4, vb.size(), f); fread(ib.data(), 4, ib.size(), f);
    int slot = !strcmp(name, "MosqBody") ? 0 : !strcmp(name, "WingL") ? 1 : !strcmp(name, "WingR") ? 2 : !strcmp(name, "LegHindL") ? 3 : !strcmp(name, "LegHindR") ? 4 : -1;
    if (slot < 0) continue;
    Mesh m; int mat = (slot == 1 || slot == 2) ? M_WING : M_MOSQ;
    for (u32 i = 0; i < nv; i++) { float* v = &vb[(size_t)i * 7]; m.vert(V3(v[0], v[2], -v[1]), norm(V3(v[3], v[5], -v[4])), v[6], 0, 0, 0); } // Blender Z-up to Y-up
    for (u32 t = 0; t < nt; t++) m.tri(ib[t * 3], ib[t * 3 + 1], ib[t * 3 + 2], mat, 0xffffff);
    w.pivot[slot] = V3(pv[0], pv[2], -pv[1]); w.axis[slot] = norm(V3(ax[0], ax[2], -ax[1]));
    if (slot == 0) w.bodyRest = m;
    w.gMosq[slot] = w.add(std::move(m));
  }
  fclose(f);
  // feet: clusters of the lowest vertices over the body and the hind legs
  std::vector<V3> low; float ymin = 1e9f;
  for (int s : {0, 3, 4}) for (const V3& p : w.geo[w.gMosq[s]].p) ymin = fminf(ymin, p.y);
  for (int s : {0, 3, 4}) for (const V3& p : w.geo[w.gMosq[s]].p) if (p.y < ymin + 0.035f) low.push_back(p);
  std::sort(low.begin(), low.end(), [](const V3& a, const V3& b) { return a.y < b.y; });
  for (const V3& p : low) { bool nearOne = false; for (const V3& q : w.feet) if (len(V3(p.x - q.x, 0, p.z - q.z)) < 0.22f) nearOne = true; if (!nearOne && w.feet.size() < 8) w.feet.push_back(V3(p.x, ymin, p.z)); }
  return w.gMosq[0] >= 0;
}

// ---------------------------------------------------------------- plants
static u32 grassTint(Rng& g) {
  if (g.f() < 0.20f) return rgb8(0.50f + 0.12f * g.f(), 0.43f + 0.10f * g.f(), 0.20f + 0.08f * g.f());   // dry straw
  float r = g.f(), q = g.f(); return rgb8(0.21f + 0.13f * r, 0.33f + 0.13f * q, 0.07f + 0.06f * g.f());
}
static void blade(Mesh& m, Rng& g, V3 base, float h, float w, float yaw, float bend, float lean, int nu, int nv, float fold, u32 tint) {
  V3 d(cosf(yaw), 0, sinf(yaw)), s(-sinf(yaw), 0, cosf(yaw)); float tw = g.r(-0.6f, 0.6f);
  leafStrip(m, nu, nv,
    [=](float u) { return base + V3(0, 1, 0) * (h * u * (1 - 0.45f * bend * u)) + d * (h * (lean * u + 0.7f * bend * u * u)); },
    [=](float u) { return s * cosf(tw * u) + d * sinf(tw * u) * 0.6f + V3(0, 0.25f * u, 0); },
    [=](float u) { return w * (1 - powf(u, 1.7f)) * (0.55f + 0.45f * fminf(1.0f, u * 5)); }, fold, g.f(), M_GRASS, tint);
}
static Mesh grassTile(u32 seed, int blades, float hmin, float hmax, float size) {
  Mesh m; Rng g(seed);
  for (int i = 0; i < blades; i++) {
    V3 base(g.r(-size / 2, size / 2), 0, g.r(-size / 2, size / 2)); float k = g.f();
    blade(m, g, base, lerpf(hmin, hmax, k * k), g.r(0.0022f, 0.0042f), g.r(0, 2 * PI), g.r(0.1f, 1.0f), g.r(0, 0.4f), 3, 1, 0, grassTint(g));
  }
  return m;
}
static Mesh tuftMesh(u32 seed, int blades, float hmin, float hmax, float spread, int stalks) {
  Mesh m; Rng g(seed);
  for (int i = 0; i < blades; i++) {
    float a = g.r(0, 2 * PI), r = spread * sqrtf(g.f()); V3 base(r * cosf(a), 0, r * sinf(a));
    blade(m, g, base, g.r(hmin, hmax), g.r(0.0032f, 0.0060f), a + g.r(-0.7f, 0.7f), g.r(0.4f, 1.5f), g.r(0, 0.25f), 7, 2, 0.22f, grassTint(g));
  }
  for (int i = 0; i < stalks; i++) { // seed stalks
    float a = g.r(0, 2 * PI), h = hmax * g.r(1.0f, 1.35f), lean = g.r(0.05f, 0.3f); std::vector<V3> pts; std::vector<float> rr;
    for (int k = 0; k <= 6; k++) { float u = k / 6.0f; pts.push_back(V3(cosf(a) * lean * h * u * u, h * u, sinf(a) * lean * h * u * u)); rr.push_back(0.0011f * (1 - 0.5f * u)); }
    size_t v0 = m.p.size(); tube(m, pts, rr, 3, M_GRASS, rgb8(0.66f, 0.58f, 0.30f), false); setAux(m, v0, 0, 0.9f);
    for (int k = 0; k < 9; k++) { float u = 0.78f + 0.22f * k / 9.0f; V3 c(cosf(a) * lean * h * u * u, h * u, sinf(a) * lean * h * u * u); float aa = g.r(0, 2 * PI);
      v0 = m.p.size(); ellipsoid(m, c + V3(cosf(aa), 0.3f, sinf(aa)) * 0.004f, V3(0.0022f, 0.005f, 0.0022f), 5, 3, M_GRASS, rgb8(0.70f, 0.60f, 0.34f)); setAux(m, v0, 0, 0.9f); setAux(m, v0, 1, 0.5f); }
  }
  return m;
}
static Mesh weedMesh(u32 seed) {
  Mesh m; Rng g(seed); int n = 7 + g.i(4);
  for (int i = 0; i < n; i++) {
    float a = 2 * PI * i / n + g.r(-0.3f, 0.3f), L = g.r(0.06f, 0.12f), rise = g.r(0.3f, 0.9f); V3 d(cosf(a), 0, sinf(a)), s(-sinf(a), 0, cosf(a));
    leafStrip(m, 6, 2, [=](float u) { return d * (L * u) + V3(0, 1, 0) * (L * rise * u * (1 - 0.8f * u) + 0.004f); }, [=](float) { return s; },
              [=](float u) { return L * 0.22f * powf(sinf(PI * fminf(u * 0.97f + 0.03f, 1.0f)), 0.7f); }, 0.3f, g.f(), M_LEAF, rgb8(0.24f + 0.1f * g.f(), 0.46f + 0.12f * g.f(), 0.14f));
  }
  return m;
}
static void bananaLeaf(Mesh& m, Rng& g, V3 top, float yaw, float L, float a0) {
  V3 d(cosf(yaw), 0, sinf(yaw)), s(-sinf(yaw), 0, cosf(yaw)); std::vector<V3> sp; V3 p = top; int N = 32;
  for (int i = 0; i <= N; i++) { float u = (float)i / N; float ang = a0 - (a0 + 1.0f) * powf(u, 1.4f); sp.push_back(p); p += (d * cosf(ang) + V3(0, 1, 0) * sinf(ang)) * (L / N); }
  float tw = g.r(-0.5f, 0.5f);
  leafStrip(m, 20, 6, [=](float u) { float x = u * N; int i = std::min((int)x, N - 1); return lerp(sp[i], sp[i + 1], x - i); },
            [=](float u) { return s * cosf(tw * u) + V3(0, 1, 0) * sinf(tw * u); },
            [=](float u) { return u < 0.14f ? 0.014f : 0.014f + L * 0.155f * powf(sinf(PI * (u - 0.14f) / 0.86f), 0.5f); }, 0.22f, g.f(), M_LEAF, rgb8(0.27f + 0.08f * g.f(), 0.50f + 0.08f * g.f(), 0.13f));
}
static void potPlant(Mesh& m, Rng& g, V3 at, float sc, int kind) {
  M34 xf = M34::trans(at) * M34::scale(sc);
  lathe(m, {{0.075f, 0.0f}, {0.085f, 0.0f}, {0.125f, 0.21f}, {0.14f, 0.215f}, {0.142f, 0.25f}, {0.128f, 0.252f}, {0.122f, 0.225f}}, 20, M_TERRA, rgb8(0.70f, 0.36f, 0.22f), xf);
  { Mesh d; disc(d, V3(0, 0.222f, 0), 0.124f, 20, M_SOIL, rgb8(0.5f, 0.5f, 0.5f)); m.append(d, xf); }
  lathe(m, {{0.0f, 0.004f}, {0.13f, 0.004f}, {0.155f, 0.03f}, {0.162f, 0.03f}, {0.135f, -0.002f}}, 20, M_TERRA, rgb8(0.66f, 0.34f, 0.22f), xf); // saucer
  Mesh pl; V3 o(0, 0.222f, 0);
  if (kind == 0) { // espada-de-sao-jorge
    for (int i = 0; i < 10; i++) { float a = g.r(0, 2 * PI), r = g.r(0, 0.06f), h = g.r(0.3f, 0.62f), lean = g.r(0.02f, 0.2f), tw = g.r(-1.2f, 1.2f); V3 b = o + V3(r * cosf(a), 0, r * sinf(a)), d(cosf(a), 0, sinf(a)), s(-sinf(a), 0, cosf(a));
      leafStrip(pl, 8, 2, [=](float u) { return b + V3(0, h * u, 0) + d * (lean * h * u * u); }, [=](float u) { return s * cosf(tw * u) + d * sinf(tw * u); },
                [=](float u) { return 0.028f * powf(sinf(PI * (0.12f + 0.88f * u)), 0.6f) + 0.002f; }, 0.18f, g.f(), M_LEAF, rgb8(0.20f, 0.36f + 0.08f * g.f(), 0.16f)); }
  } else if (kind == 1) { // arching strap leaves
    for (int i = 0; i < 26; i++) { float a = g.r(0, 2 * PI), L = g.r(0.25f, 0.5f), up = g.r(0.5f, 1.3f); V3 d(cosf(a), 0, sinf(a)), s(-sinf(a), 0, cosf(a));
      leafStrip(pl, 9, 2, [=](float u) { return o + d * (L * u * 0.8f) + V3(0, L * (up * u - 1.25f * u * u), 0); }, [=](float) { return s; },
                [=](float u) { return 0.011f * (1 - powf(u, 2.0f)) + 0.001f; }, 0.3f, g.f(), M_LEAF, rgb8(0.30f + 0.1f * g.f(), 0.56f, 0.20f)); }
  } else { // a low flowering plant
    for (int i = 0; i < 40; i++) { float a = g.r(0, 2 * PI), el = g.r(0.2f, 1.4f), R = g.r(0.08f, 0.2f); V3 c = o + V3(cosf(a) * cosf(el), sinf(el), sinf(a) * cosf(el)) * R; V3 d(cosf(a), 0.3f, sinf(a)), s(-sinf(a), 0, cosf(a));
      leafStrip(pl, 3, 2, [=](float u) { return c + d * (0.05f * u); }, [=](float) { return s; }, [=](float u) { return 0.026f * sinf(PI * (0.1f + 0.9f * u)); }, 0.2f, g.f(), M_LEAF, rgb8(0.25f, 0.48f + 0.1f * g.f(), 0.18f)); }
    for (int i = 0; i < 12; i++) { float a = g.r(0, 2 * PI), el = g.r(0.6f, 1.5f), R = g.r(0.17f, 0.24f); V3 c = o + V3(cosf(a) * cosf(el), sinf(el), sinf(a) * cosf(el)) * R;
      for (int k = 0; k < 5; k++) { float b = 2 * PI * k / 5; size_t v0 = pl.p.size(); ellipsoid(pl, c + V3(cosf(b), 0, sinf(b)) * 0.012f, V3(0.012f, 0.004f, 0.012f), 6, 3, M_FLOWER, rgb8(0.88f, 0.14f + 0.2f * (i % 3 == 0), 0.12f)); setAux(pl, v0, 0, 0.5f); } }
  }
  m.append(pl, xf);
}

// ---------------------------------------------------------------- the tyre
static void buildTyre(Mesh& m) {
  struct P { float r, y, v; };
  const P pr[] = {{0.196f, 0.030f, 0.0f}, {0.205f, 0.008f, 0.05f}, {0.225f, 0.0f, 0.10f}, {0.265f, 0.002f, 0.22f}, {0.292f, 0.015f, 0.34f}, {0.306f, 0.035f, 0.40f},
                  {0.310f, 0.050f, 0.42f}, {0.312f, 0.072f, 0.46f}, {0.312f, 0.095f, 0.50f}, {0.312f, 0.118f, 0.54f}, {0.310f, 0.140f, 0.58f}, {0.306f, 0.155f, 0.60f}, {0.292f, 0.175f, 0.66f},
                  {0.265f, 0.188f, 0.78f}, {0.225f, 0.190f, 0.90f}, {0.205f, 0.182f, 0.95f}, {0.196f, 0.160f, 1.0f},
                  {0.210f, 0.158f, 0.0f}, {0.285f, 0.150f, 0.0f}, {0.298f, 0.095f, 0.0f}, {0.285f, 0.040f, 0.0f}, {0.210f, 0.032f, 0.0f}, {0.196f, 0.030f, 0.0f}};
  int np = sizeof(pr) / sizeof(pr[0]); std::vector<std::pair<float, float>> prof; for (int i = 0; i < np; i++) prof.push_back({pr[i].r, pr[i].y});
  int segs = 160; size_t v0 = m.p.size();
  M34 xf = M34::trans(TYRE_C + V3(0, -TYRE_SINK, 0)) * M34::rot(V3(1, 0, 0.3f), 0.012f);
  lathe(m, prof, segs, M_RUBBER, 0x202020, xf);
  for (int i = 0; i < np; i++) for (int s = 0; s <= segs; s++) m.a[(v0 + (size_t)i * (segs + 1) + s) * 4 + 1] = pr[i].v;
  disc(m, V3(TYRE_C.x, WATER_Y, TYRE_C.z), 0.296f, 64, M_WATER, 0xffffff);
  disc(m, V3(TYRE_C.x, 0.004f, TYRE_C.z), 0.30f, 48, M_SEDIMENT, rgb8(0.5f, 0.5f, 0.5f));
  // rotting leaves on the bottom
  Rng g(77);
  for (int i = 0; i < 26; i++) { float a = g.r(0, 2 * PI), r = 0.19f * sqrtf(g.f()), yaw = g.r(0, 2 * PI), L = g.r(0.025f, 0.06f); V3 c(TYRE_C.x + r * cosf(a), 0.006f + 0.004f * g.f(), TYRE_C.z + r * sinf(a)), d(cosf(yaw), 0, sinf(yaw)), s(-sinf(yaw), 0, cosf(yaw));
    leafStrip(m, 4, 2, [=](float u) { return c + d * (L * (u - 0.5f)) + V3(0, 0.004f * sinf(u * 5), 0); }, [=](float) { return s; }, [=](float u) { return L * 0.3f * sinf(PI * (0.05f + 0.9f * u)); }, 0.2f, g.f(), M_SEDIMENT, rgb8(0.75f, 0.55f, 0.3f)); }
}

// ---------------------------------------------------------------- cloth on the line
static Mesh clothPiece(float w, float h, u32 tint, float stripe, u32 seed, bool shirt) {
  Mesh m; Rng g(seed); float ph = g.r(0, 6), k1 = g.r(9, 16), amp = g.r(0.012f, 0.03f);
  auto grid = [&](V3 o, V3 ex, V3 ey, int nx, int ny, float bill) {
    u32 v0 = (u32)m.p.size(); size_t t0 = m.ntri();
    for (int j = 0; j <= ny; j++) for (int i = 0; i <= nx; i++) { float u = (float)i / nx, v = (float)j / ny; V3 q = o + ex * u + ey * v;
      float z = bill * v * (amp * sinf(u * len(ex) * k1 + ph + 2 * v) + 0.6f * amp * sinf(u * len(ex) * k1 * 2.3f + 1.3f * ph)) + 0.02f * v * v * sinf(ph * 2);
      m.vert(q + V3(0, 0, z), V3(0, 0, 1), q.x, q.y, stripe, 0); }
    for (int j = 0; j < ny; j++) for (int i = 0; i < nx; i++) { u32 a = v0 + j * (nx + 1) + i, b = a + 1, c = a + nx + 1, d = c + 1; m.tri(a, b, d, M_CLOTH, tint); m.tri(a, d, c, M_CLOTH, tint); }
    m.recomputeNormals(v0, t0);
  };
  grid(V3(-w / 2, 0, 0), V3(w, 0, 0), V3(0, -h, 0), 14, 18, 1.0f);
  if (shirt) { grid(V3(-w / 2, -0.02f, 0.004f), V3(-0.17f, -0.10f, 0), V3(0.07f, -0.17f, 0), 4, 4, 0.5f); grid(V3(w / 2, -0.02f, 0.004f), V3(0.17f, -0.10f, 0), V3(-0.07f, -0.17f, 0), 4, 4, 0.5f); }
  else grid(V3(-w / 2, 0, -0.012f), V3(w, 0, 0), V3(0, -0.13f, -0.004f), 14, 3, 0.4f); // the flap over the line
  for (float x : {-w * 0.36f, w * 0.36f}) rbox(m, V3(x - 0.005f, -0.035f, -0.012f), V3(x + 0.005f, 0.012f, 0.008f), 0.002f, M_WOOD, rgb8(0.78f, 0.62f, 0.4f)); // pegs
  return m;
}

// ---------------------------------------------------------------- the leg: a smooth union of capsules and ellipsoids
static float legSDF(V3 p) {
  float k = 0.022f;
  float d = sdEllipsoid(p, V3(-0.004f, 0.036f, 0), V3(0.038f, 0.036f, 0.033f));                                         // heel
  d = smin(d, sdCapsule(p, V3(0.0f, 0.045f, 0.002f), V3(0.13f, 0.027f, 0.004f), 0.034f, 0.024f), k);                    // midfoot
  d = smin(d, sdEllipsoid(p, V3(0.150f, 0.021f, 0.004f), V3(0.042f, 0.021f, 0.049f)), 0.015f);                          // ball
  d = smin(d, sdCapsule(p, V3(0.015f, 0.075f, 0), V3(0.105f, 0.043f, 0.0f), 0.036f, 0.026f), k);                        // instep
  const float tz[5] = {-0.030f, -0.006f, 0.012f, 0.028f, 0.043f}, tl[5] = {0.048f, 0.042f, 0.036f, 0.030f, 0.022f}, tr[5] = {0.0145f, 0.0100f, 0.0095f, 0.0090f, 0.0085f}, tx[5] = {0.178f, 0.180f, 0.176f, 0.168f, 0.156f};
  for (int i = 0; i < 5; i++) d = smin(d, sdCapsule(p, V3(tx[i], tr[i] + 0.002f, tz[i]), V3(tx[i] + tl[i], tr[i], tz[i] * 1.04f), tr[i], tr[i] * 0.92f), 0.007f);
  d = smin(d, sdCapsule(p, V3(0.0f, 0.07f, 0), V3(0.002f, 0.135f, 0), 0.034f, 0.031f), k);                              // ankle
  d = smin(d, sdEllipsoid(p, V3(0.002f, 0.086f, 0.033f), V3(0.017f, 0.019f, 0.013f)), 0.012f);                          // lateral malleolus
  d = smin(d, sdEllipsoid(p, V3(0.008f, 0.096f, -0.032f), V3(0.017f, 0.019f, 0.012f)), 0.012f);                         // medial malleolus
  d = smin(d, sdCapsule(p, V3(-0.030f, 0.05f, 0), V3(-0.034f, 0.20f, 0), 0.011f, 0.021f), 0.02f);                       // Achilles tendon
  d = smin(d, sdCapsule(p, V3(0.002f, 0.135f, 0), V3(0.012f, 0.30f, 0), 0.031f, 0.046f), k);                            // shin
  d = smin(d, sdCapsule(p, V3(0.012f, 0.30f, 0), V3(0.03f, 0.465f, 0), 0.046f, 0.052f), k);
  d = smin(d, sdCapsule(p, V3(0.028f, 0.15f, -0.006f), V3(0.045f, 0.40f, -0.006f), 0.010f, 0.016f), 0.03f);             // shin bone edge
  d = smin(d, sdEllipsoid(p, V3(-0.028f, 0.325f, 0), V3(0.042f, 0.105f, 0.047f)), 0.03f);                               // calf
  d = smin(d, sdEllipsoid(p, V3(0.045f, 0.475f, 0), V3(0.045f, 0.05f, 0.05f)), 0.03f);                                  // knee
  d = smin(d, sdCapsule(p, V3(0.03f, 0.475f, 0), V3(-0.42f, 0.53f, 0.0f), 0.056f, 0.075f), 0.03f);                      // thigh, into the hammock
  return d;
}
static V3 legProject(V3 p) { for (int i = 0; i < 4; i++) { V3 g = sdfGrad(legSDF, p, 0.0005f); p -= g * legSDF(p); } return p; }

static void buildLeg(World& w, Mesh& m) {
  V3 fwd = norm(V3(0.695f, 0, -0.72f)); V3 heel(8.28f, FLOOR_Y + 0.016f, 12.16f);
  w.legXf = M34::trans(heel) * M34::axes(fwd, V3(0, 1, 0), cross(fwd, V3(0, 1, 0)));
  // bite point: outer front of the shin, a hand above the ankle. Chosen so the sun grazes the skin there.
  V3 best; float bestScore = -1e9f; V3 sunL(dot(SUN_DIR, fwd), SUN_DIR.y, dot(SUN_DIR, cross(fwd, V3(0, 1, 0))));
  for (int i = 0; i < 72; i++) { float a = 2 * PI * i / 72; V3 dir(cosf(a), 0, sinf(a)); V3 q = legProject(V3(0.006f, 0.205f, 0) + dir * 0.06f); V3 n = sdfGrad(legSDF, q, 0.0005f);
    float nl = dot(n, sunL); float score = -fabsf(nl - 0.42f) + 0.15f * n.x; if (score > bestScore) { bestScore = score; best = q; } }
  V3 bn = sdfGrad(legSDF, best, 0.0005f);
  Mesh leg; SDF f = legSDF;
  surfaceNets(leg, f, V3(-0.50f, -0.004f, -0.09f), V3(0.25f, 0.62f, 0.09f), 0.0022f, M_SKIN, rgb8(0.80f, 0.64f, 0.56f));
  refineNear(leg, 0, f, best, 0.030f, 0.0005f); refineNear(leg, 0, f, best, 0.018f, 0.0003f); refineNear(leg, 0, f, best, 0.010f, 0.0002f);
  for (size_t i = 0; i < leg.p.size(); i++) { leg.a[i * 4] = leg.p[i].x; leg.a[i * 4 + 1] = leg.p[i].y; leg.a[i * 4 + 2] = leg.p[i].z; }
  // fine hairs around the bite, lying down the leg
  Rng g(911); V3 t1 = norm(cross(bn, V3(0, 1, 0))), t2 = cross(bn, t1);
  for (int i = 0; i < 420; i++) {
    float r = 0.034f * sqrtf(g.f()), a = g.r(0, 2 * PI); V3 q = legProject(best + t1 * (r * cosf(a)) + t2 * (r * sinf(a))); V3 n = sdfGrad(legSDF, q, 0.0005f);
    V3 down = norm(V3(0.13f * g.r(-1, 1) + 0.25f, -1, 0.13f * g.r(-1, 1)) - n * dot(V3(0, -1, 0), n)); float L = g.r(0.0018f, 0.0042f), lift = g.r(0.05f, 0.16f);
    std::vector<V3> pts; std::vector<float> rr; for (int k = 0; k <= 5; k++) { float u = k / 5.0f; pts.push_back(q - n * 0.00005f + down * (L * u) + n * (L * lift * (u - 0.75f * u * u))); rr.push_back(lerpf(0.000013f, 0.000004f, u)); }
    tube(leg, pts, rr, 3, M_HAIR, rgb8(0.74f, 0.66f, 0.58f), false);
  }
  // chinelo
  rbox(leg, V3(-0.045f, -0.016f, -0.050f), V3(0.245f, -0.001f, 0.058f), 0.006f, M_CHINELO, rgb8(0.12f, 0.30f, 0.62f));
  auto strap = [&](std::vector<V3> c) { std::vector<V3> pts; std::vector<float> rr; for (int k = 0; k <= 24; k++) { pts.push_back(catmull(c, k / 24.0f * (c.size() - 1))); rr.push_back(0.0048f); } tube(leg, pts, rr, 8, M_PLASTIC, rgb8(0.10f, 0.24f, 0.55f), true); };
  strap({V3(0.176f, -0.004f, -0.018f), V3(0.170f, 0.026f, -0.018f), V3(0.140f, 0.052f, -0.022f), V3(0.095f, 0.056f, -0.036f), V3(0.058f, 0.030f, -0.047f), V3(0.050f, -0.004f, -0.046f)});
  strap({V3(0.176f, -0.004f, -0.018f), V3(0.170f, 0.026f, -0.016f), V3(0.140f, 0.050f, 0.0f), V3(0.100f, 0.056f, 0.030f), V3(0.062f, 0.032f, 0.050f), V3(0.052f, -0.004f, 0.054f)});
  m.append(leg, w.legXf);
  w.bitePos = w.legXf.pt(best); w.biteN = norm(w.legXf.dir(bn));
}

static void treeMesh(Mesh& m, V3 at, float h, float R, u32 seed) {
    Rng t(seed); std::vector<V3> pp; std::vector<float> rr; for (int k = 0; k <= 5; k++) { pp.push_back(at + V3(0.15f * sinf(k * 1.3f), h * 0.7f * k / 5.0f, 0.1f * cosf(k * 1.7f))); rr.push_back(0.22f - 0.02f * k); }
    size_t v0 = m.p.size(); tube(m, pp, rr, 8, M_STEM, rgb8(0.35f, 0.28f, 0.2f), false); (void)v0;
    for (int i = 0; i < 22; i++) { V3 c = at + V3(t.r(-R, R), h + t.r(-R * 0.45f, R * 0.5f), t.r(-R, R)); float r = t.r(0.5f, 1.0f) * R * 0.55f; ellipsoid(m, c, V3(r, r * 0.75f, r) * 0.72f, 10, 6, M_FOLIAGE, rgb8(0.07f, 0.13f, 0.05f));
      for (int k = 0; k < 300; k++) { // leaves on the shell of each clump, hanging a little
        float u = t.r(-1, 1), a = t.r(0, 2 * PI), sr = sqrtf(1 - u * u); V3 d(sr * cosf(a), u, sr * sinf(a)); V3 q = c + V3(d.x * r, d.y * r * 0.75f, d.z * r) * t.r(0.78f, 1.04f);
        V3 ax = norm(V3(d.x + t.r(-0.6f, 0.6f), d.y - 0.9f + t.r(-0.5f, 0.5f), d.z + t.r(-0.6f, 0.6f))); V3 sd = norm(cross(ax, d + V3(0.01f, 0.02f, 0.03f))); V3 nn = cross(sd, ax); if (dot(nn, d) < 0) nn = nn * -1.0f;
        float L = t.r(0.22f, 0.36f), wd = L * 0.16f, se = t.f(); u32 tn = rgb8(0.13f + 0.10f * t.f(), 0.27f + 0.13f * t.f(), 0.07f + 0.04f * t.f());
        u32 a0 = m.vert(q - sd * wd, nn, -1, 0, se), a1 = m.vert(q + sd * wd, nn, 1, 0, se), a2 = m.vert(q + ax * L + sd * (wd * 0.3f), nn, 0.3f, 1, se), a3 = m.vert(q + ax * L - sd * (wd * 0.3f), nn, -0.3f, 1, se); m.quad(a0, a1, a2, a3, M_LEAF, tn); } }
}

// ---------------------------------------------------------------- the quintal
static Mesh buildYard(World& w) {
  Mesh m; Rng g(5);
  auto soil = [&](float x0, float z0, float x1, float z1, float y) { // the ground, with a hole where the pool is (a lid closes it in the early shots)
    auto q = [&](float ax, float az, float bx, float bz) { quadP(m, V3(ax, y, az), V3(0, 0, bz - az), V3(bx - ax, 0, 0), M_SOIL, rgb8(0.5f, 0.5f, 0.5f)); };
    q(x0, z0, x1, PZ0); q(x0, PZ1, x1, z1); q(x0, PZ0, PX0, PZ1); q(PX1, PZ0, x1, PZ1); };
  soil(-60, -60, 70, 70, -0.012f); soil(-0.5f, -0.5f, 12.5f, 11.5f, 0);
  // perimeter walls
  rbox(m, V3(-0.15f, -0.2f, -0.15f), V3(0.0f, 2.0f, 14.0f), 0.01f, M_WALL, rgb8(0.84f, 0.66f, 0.34f));       // west: ochre
  rbox(m, V3(-0.15f, -0.2f, -0.15f), V3(12.15f, 2.05f, 0.0f), 0.01f, M_WALL, rgb8(0.36f, 0.56f, 0.55f));     // south: faded teal, in its own shade
  rbox(m, V3(12.0f, -0.2f, -0.15f), V3(12.15f, 1.9f, 14.0f), 0.01f, M_CONCRETE, rgb8(0.5f, 0.5f, 0.5f));     // east: bare blocks
  rbox(m, V3(-0.19f, 2.05f, -0.19f), V3(12.19f, 2.09f, 0.04f), 0.008f, M_ROOF, rgb8(0.60f, 0.33f, 0.22f));   // coping
  rbox(m, V3(-0.19f, 2.0f, -0.15f), V3(0.04f, 2.04f, 14.0f), 0.008f, M_ROOF, rgb8(0.60f, 0.33f, 0.22f));
  // concrete path and the apron in front of the varanda
  for (int i = 0; i < 9; i++) { float z0 = 0.35f + i * 1.13f; rbox(m, V3(8.2f + 0.02f * g.r(-1, 1), -0.05f, z0), V3(9.4f + 0.02f * g.r(-1, 1), 0.028f + 0.006f * g.f(), z0 + 1.11f), 0.006f, M_CONCRETE, rgb8(0.5f, 0.5f, 0.5f)); }
  rbox(m, V3(2.4f, -0.05f, 10.5f), V3(10.6f, 0.05f, 10.95f), 0.008f, M_CONCRETE, rgb8(0.5f, 0.5f, 0.5f));
  // varanda: floor, posts, beam, roof with rafters
  rbox(m, V3(2.6f, -0.05f, 10.9f), V3(10.4f, FLOOR_Y, 14.0f), 0.006f, M_TILE, rgb8(0.70f, 0.38f, 0.24f));
  for (float x : {3.0f, 6.5f, 10.0f}) rbox(m, V3(x - 0.06f, FLOOR_Y, 11.0f), V3(x + 0.06f, 2.24f, 11.12f), 0.008f, M_WOOD, rgb8(0.42f, 0.27f, 0.16f));
  rbox(m, V3(2.7f, 2.24f, 10.98f), V3(10.3f, 2.40f, 11.14f), 0.008f, M_WOOD, rgb8(0.42f, 0.27f, 0.16f));
  { M34 slope = M34::trans(V3(0, 2.44f, 10.6f)) * M34::rotX(-0.165f);
    rbox(m, V3(2.5f, 0.05f, 0), V3(10.5f, 0.09f, 3.5f), 0.01f, M_ROOF, rgb8(0.66f, 0.34f, 0.21f), slope);
    for (int i = 0; i < 14; i++) { float x = 2.7f + i * 0.585f; rbox(m, V3(x - 0.025f, -0.06f, 0.05f), V3(x + 0.025f, 0.05f, 3.45f), 0.004f, M_WOOD, rgb8(0.40f, 0.26f, 0.16f), slope); } }
  // the house: back wall with a door and a window, slab, and the tank on its little tower
  rbox(m, V3(1.0f, -0.2f, 14.0f), V3(11.0f, 3.0f, 20.0f), 0.01f, M_WALL, rgb8(0.90f, 0.85f, 0.72f));
  rbox(m, V3(0.7f, 3.0f, 13.7f), V3(11.3f, 3.14f, 20.3f), 0.01f, M_CONCRETE, rgb8(0.5f, 0.5f, 0.5f));
  rbox(m, V3(4.3f, FLOOR_Y, 13.94f), V3(5.2f, 2.2f, 14.02f), 0.01f, M_WOOD, rgb8(0.20f, 0.38f, 0.42f));
  rbox(m, V3(4.22f, FLOOR_Y, 13.96f), V3(5.28f, 2.28f, 14.01f), 0.01f, M_WOOD, rgb8(0.80f, 0.78f, 0.70f));
  rbox(m, V3(7.0f, 1.0f, 13.96f), V3(8.4f, 2.1f, 14.02f), 0.01f, M_WOOD, rgb8(0.80f, 0.78f, 0.70f));
  rbox(m, V3(7.07f, 1.07f, 13.95f), V3(8.33f, 2.03f, 14.03f), 0.004f, M_PLASTIC, rgb8(0.10f, 0.13f, 0.15f));
  auto tank = [&](V3 at, float sc) {
    rbox(m, at + V3(-0.7f, 0, -0.7f) * sc, at + V3(0.7f, 0.75f, 0.7f) * sc, 0.01f, M_WALL, rgb8(0.80f, 0.76f, 0.68f));
    M34 xf = M34::trans(at + V3(0, 0.75f * sc, 0)) * M34::scale(sc);
    lathe(m, {{0.0f, 0.0f}, {0.52f, 0.0f}, {0.56f, 0.04f}, {0.66f, 0.80f}, {0.68f, 0.84f}, {0.66f, 0.88f}, {0.60f, 0.93f}, {0.30f, 1.04f}, {0.28f, 1.08f}, {0.0f, 1.10f}}, 36, M_TANK, rgb8(0.16f, 0.42f, 0.78f), xf);
    std::vector<V3> pp = {at + V3(0.5f, 0.8f, 0.3f) * sc, at + V3(0.9f, 0.8f, 0.3f) * sc, at + V3(0.9f, 0.0f, 0.3f) * sc}; tube(m, pp, {0.02f, 0.02f, 0.02f}, 6, M_PLASTIC, rgb8(0.45f, 0.30f, 0.22f), true);
  };
  tank(V3(3.4f, 3.14f, 15.4f), 1.0f);
  // the neighbours: a two-storey house past the south wall with its own tank, a low one to the west, trees, a pole
  rbox(m, V3(1.5f, -0.2f, -13.0f), V3(9.5f, 5.6f, -4.5f), 0.01f, M_WALL, rgb8(0.86f, 0.80f, 0.66f));
  rbox(m, V3(1.2f, 5.6f, -13.3f), V3(9.8f, 5.75f, -4.2f), 0.01f, M_CONCRETE, rgb8(0.5f, 0.5f, 0.5f));
  for (float x : {2.6f, 5.2f, 7.6f}) rbox(m, V3(x, 3.4f, -4.52f), V3(x + 1.0f, 4.6f, -4.48f), 0.004f, M_PLASTIC, rgb8(0.08f, 0.10f, 0.12f));
  tank(V3(6.9f, 5.75f, -6.2f), 1.0f);
  rbox(m, V3(-9.0f, -0.2f, 2.0f), V3(-2.0f, 3.2f, 10.0f), 0.01f, M_WALL, rgb8(0.80f, 0.60f, 0.52f));
  { M34 r1 = M34::trans(V3(-5.5f, 3.2f, 6.0f)) * M34::rotZ(0.42f); rbox(m, V3(-0.2f, 0, -4.3f), V3(4.3f, 0.08f, 4.3f), 0.01f, M_ROOF, rgb8(0.62f, 0.33f, 0.2f), r1);
    M34 r2 = M34::trans(V3(-5.5f, 3.2f, 6.0f)) * M34::rotZ(PI - 0.42f); rbox(m, V3(-0.2f, -0.08f, -4.3f), V3(4.3f, 0, 4.3f), 0.01f, M_ROOF, rgb8(0.62f, 0.33f, 0.2f), r2); }
  auto tree = [&](V3 at, float h, float R, u32 seed) { treeMesh(m, at, h, R, seed); };
  tree(V3(14.5f, 0, -3.0f), 5.2f, 2.6f, 1); tree(V3(-3.5f, 0, -3.5f), 4.6f, 2.2f, 2); tree(V3(16.0f, 0, 7.0f), 6.0f, 2.8f, 3); tree(V3(11.5f, 0, -9.0f), 6.5f, 3.0f, 4); tree(V3(-1.5f, 0, -9.5f), 5.5f, 2.4f, 5);
  cyl(m, V3(13.2f, 0, 1.0f), V3(13.2f, 7.5f, 1.0f), 0.11f, 8, M_CONCRETE, rgb8(0.5f, 0.5f, 0.5f));
  rbox(m, V3(12.4f, 6.9f, 0.95f), V3(14.0f, 7.0f, 1.05f), 0.01f, M_WOOD, rgb8(0.35f, 0.3f, 0.25f));
  for (float dx : {-0.7f, 0.0f, 0.7f}) { std::vector<V3> pp; std::vector<float> rr; for (int k = 0; k <= 16; k++) { float u = k / 16.0f; pp.push_back(V3(13.2f + dx - 16 * u, 7.0f - 2.2f * u * (1 - u) - 0.4f * u, 1.0f - 30 * u)); rr.push_back(0.012f); } tube(m, pp, rr, 4, M_PLASTIC, rgb8(0.05f, 0.05f, 0.05f), false); }
  // the tyre, and the things a yard collects
  buildTyre(m);
  lathe(m, {{0.0f, 0.004f}, {0.10f, 0.004f}, {0.105f, 0.0f}, {0.13f, 0.24f}, {0.136f, 0.24f}, {0.132f, 0.25f}, {0.124f, 0.245f}, {0.10f, 0.012f}, {0.0f, 0.012f}}, 28, M_PLASTIC, rgb8(0.78f, 0.16f, 0.12f), M34::trans(V3(1.1f, 0, 6.2f)) * M34::rotZ(0.03f));
  { std::vector<V3> c = {V3(0.5f, 0.02f, 8.9f), V3(1.3f, 0.012f, 8.2f), V3(2.4f, 0.012f, 7.9f), V3(3.2f, 0.012f, 6.9f), V3(2.9f, 0.012f, 5.9f), V3(3.6f, 0.012f, 5.1f), V3(4.9f, 0.012f, 5.0f), V3(5.3f, 0.012f, 4.3f)};
    std::vector<V3> pts; std::vector<float> rr; for (int k = 0; k <= 160; k++) { pts.push_back(catmull(c, k / 160.0f * (c.size() - 1))); rr.push_back(0.010f); } tube(m, pts, rr, 8, M_PLASTIC, rgb8(0.14f, 0.42f, 0.20f), true); }
  // washing line: posts and the line (the clothes are separate so they can sway)
  for (float x : {2.5f, 9.75f}) cyl(m, V3(x, 0, LINE_Z), V3(x, LINE_Y + 0.06f, LINE_Z), 0.022f, 8, M_METAL, rgb8(0.45f, 0.47f, 0.48f));
  { std::vector<V3> pts; std::vector<float> rr; for (int k = 0; k <= 40; k++) { float u = k / 40.0f; pts.push_back(V3(lerpf(2.5f, 9.75f, u), LINE_Y - 0.28f * 4 * u * (1 - u), LINE_Z)); rr.push_back(0.0022f); } tube(m, pts, rr, 4, M_PLASTIC, rgb8(0.85f, 0.85f, 0.8f), false); }
  // banana clump in the corner, pots along the path and by the varanda
  for (int s = 0; s < 3; s++) { V3 at(10.5f + 0.45f * cosf(s * 2.2f), 0, 3.3f + 0.45f * sinf(s * 2.2f)); float h = 1.5f + 0.45f * s;
    lathe(m, {{0.10f, 0.0f}, {0.085f, h * 0.5f}, {0.06f, h}, {0.0f, h + 0.02f}}, 12, M_STEM, rgb8(0.50f, 0.52f, 0.28f), M34::trans(at) * M34::rotZ(0.05f * (s - 1)));
    for (int l = 0; l < 7; l++) bananaLeaf(m, g, at + V3(0, h - 0.05f, 0), l * 0.9f + s * 1.1f + g.r(-0.2f, 0.2f), g.r(1.3f, 2.0f), g.r(0.5f, 1.25f)); }
  const float pz[] = {9.7f, 8.9f, 6.4f, 5.1f, 2.9f, 7.3f, 1.6f}; const float px[] = {8.02f, 9.58f, 8.03f, 9.6f, 8.0f, 9.62f, 9.6f};
  for (int i = 0; i < 7; i++) potPlant(m, g, V3(px[i], 0, pz[i]), g.r(0.85f, 1.25f), i % 3);
  potPlant(m, g, V3(3.05f, FLOOR_Y, 11.5f), 1.3f, 0); potPlant(m, g, V3(9.9f, FLOOR_Y, 11.55f), 1.2f, 1); potPlant(m, g, V3(5.9f, FLOOR_Y, 13.5f), 1.1f, 2); potPlant(m, g, V3(0.6f, 0, 2.2f), 1.3f, 1);
  // hammock between the middle post and the wall, one leg hanging out
  { V3 A(6.5f, 1.55f, 11.14f), B(9.4f, 1.55f, 13.92f); V3 ax = norm(V3(B.x - A.x, 0, B.z - A.z)), q(ax.z, 0, -ax.x); float lowY = FLOOR_Y + 0.37f;
    int NU = 48, NV = 20; u32 v0 = (u32)m.p.size(); size_t t0 = m.ntri();
    for (int i = 0; i <= NU; i++) for (int j = 0; j <= NV; j++) { float u = 0.13f + 0.74f * i / NU, v = (float)j / NV * 2 - 1; float su = sinf(PI * (u - 0.13f) / 0.74f);
      V3 c = lerp(A, B, u); c.y = lerpf(A.y, lowY, powf(4 * u * (1 - u), 0.75f)); float hw = 0.06f + 0.44f * powf(su, 0.55f);
      float dip = (v > 0 ? 0.86f * expf(-sqr((u - 0.5f) / 0.075f)) : 0.0f); float depth = 0.34f * powf(su, 0.7f) * (1 - dip);
      float wr = 0.012f * sinf(v * 9 + u * 31) * su;
      V3 p = c + q * (v * hw * (1 - 0.25f * v * v * (1 - dip))) + V3(0, depth * v * v + wr, 0);
      m.vert(p, V3(0, 1, 0), v * 0.6f, u * 3.9f, 2.0f, 0); }
    for (int i = 0; i < NU; i++) for (int j = 0; j < NV; j++) { u32 a = v0 + i * (NV + 1) + j, b = a + 1, c = a + NV + 1, d = c + 1; m.tri(a, b, d, M_CLOTH, rgb8(0.88f, 0.84f, 0.72f)); m.tri(a, d, c, M_CLOTH, rgb8(0.88f, 0.84f, 0.72f)); }
    m.recomputeNormals(v0, t0);
    for (int e = 0; e < 2; e++) for (int j = 0; j <= NV; j += 2) { V3 hook = e ? B : A; V3 end = m.p[v0 + (e ? NU : 0) * (NV + 1) + j]; tube(m, {hook, end}, {0.0025f, 0.0025f}, 3, M_PLASTIC, rgb8(0.85f, 0.82f, 0.7f), false); }
    cyl(m, B, B + V3(0, 0, 0.1f), 0.01f, 6, M_METAL, rgb8(0.4f, 0.4f, 0.4f)); }
  buildLeg(w, m);
  return m;
}

// ---------------------------------------------------------------- the hospital corridor
static const int N_LIGHTS = 16;
static inline float lightZ(int k) { return 1.8f + 2.4f * k; }
// block capitals from strokes, for the corridor signs: each glyph is polylines on a 4 x 6 grid
static float strokeText(Mesh& m, const char* txt, V3 org, float hgt, float rad, int mat, u32 tint, float aux2, bool measure = false) {
  struct G { char c; float w; std::vector<std::vector<float>> pl; };
  static const std::vector<G> gl = {
    {'E', 4, {{4, 0, 0, 0, 0, 6, 4, 6}, {0, 3, 3, 3}}}, {'^', 4, {{4, 0, 0, 0, 0, 6, 4, 6}, {0, 3, 3, 3}, {0.8f, 7.1f, 2, 8.0f, 3.2f, 7.1f}}},
    {'M', 4.6f, {{0, 0, 0, 6, 2.3f, 2.4f, 4.6f, 6, 4.6f, 0}}}, {'R', 4, {{0, 0, 0, 6, 3, 6, 4, 5, 4, 4, 3, 3, 0, 3}, {2, 3, 4, 0}}},
    {'G', 4, {{4, 5, 3, 6, 1, 6, 0, 5, 0, 1, 1, 0, 3, 0, 4, 1, 4, 3, 2.2f, 3}}}, {'N', 4, {{0, 0, 0, 6, 4, 0, 4, 6}}},
    {'C', 4, {{4, 5, 3, 6, 1, 6, 0, 5, 0, 1, 1, 0, 3, 0, 4, 1}}}, {'I', 0.6f, {{0.3f, 0, 0.3f, 6}}}, {'A', 4, {{0, 0, 2, 6, 4, 0}, {0.8f, 2.2f, 3.2f, 2.2f}}},
    {'O', 4, {{1, 0, 3, 0, 4, 1, 4, 5, 3, 6, 1, 6, 0, 5, 0, 1, 1, 0}}}, {'X', 4, {{0, 0, 4, 6}, {0, 6, 4, 0}}}, {'-', 2.4f, {{0.2f, 3, 2.2f, 3}}},
    {'>', 5, {{0, 3, 5, 3}, {3.2f, 4.8f, 5, 3, 3.2f, 1.2f}}}, {' ', 2, {}}};
  float u = hgt / 6, pen = 0; size_t v0 = m.p.size();
  for (const char* c = txt; *c; c++) for (const G& g : gl) if (g.c == *c) {
    if (!measure) for (const auto& pl : g.pl) for (size_t i = 0; i + 3 < pl.size(); i += 2) { // text runs toward -x: it is read by someone travelling +z
        V3 a = org + V3(-(pen + pl[i] * u), pl[i + 1] * u, 0), b = org + V3(-(pen + pl[i + 2] * u), pl[i + 3] * u, 0); cyl(m, a, b, rad, 6, mat, tint); }
    pen += (g.w + 1.5f) * u; break; }
  if (!measure) setAux(m, v0, 2, aux2);
  return pen - 1.5f * u;
}
static Mesh buildHospital() {
  Mesh m; float X = HOSP_X, W = 1.2f, H = 2.7f, Z0 = -2.0f, L = 46.0f, Z1 = Z0 + L;
  quadP(m, V3(X - W, 0, Z0), V3(0, 0, L), V3(2 * W, 0, 0), M_HFLOOR, rgb8(0.62f, 0.64f, 0.62f));
  quadP(m, V3(X - W, H, Z0), V3(2 * W, 0, 0), V3(0, 0, L), M_CEIL, 0xffffff);
  u32 lo = rgb8(0.30f, 0.50f, 0.47f), hi = rgb8(0.80f, 0.76f, 0.63f); const float DADO = 1.5f; // enamel dado under a tired cream
  quadP(m, V3(X - W, 0, Z0), V3(0, DADO, 0), V3(0, 0, L), M_HWALL, lo); quadP(m, V3(X - W, DADO, Z0), V3(0, H - DADO, 0), V3(0, 0, L), M_HWALL, hi);
  quadP(m, V3(X + W, 0, Z0), V3(0, 0, L), V3(0, DADO, 0), M_HWALL, lo); quadP(m, V3(X + W, DADO, Z0), V3(0, 0, L), V3(0, H - DADO, 0), M_HWALL, hi);
  quadP(m, V3(X - W, 0, Z0), V3(2 * W, 0, 0), V3(0, H, 0), M_HWALL, hi); quadP(m, V3(X - W, 0, Z1), V3(0, H, 0), V3(2 * W, 0, 0), M_HWALL, hi);
  for (float sx : {-1.0f, 1.0f}) { rbox(m, V3(X + sx * W - 0.035f, 0.84f, Z0), V3(X + sx * W + 0.035f, 0.97f, Z1), 0.012f, M_PLASTIC, rgb8(0.50f, 0.42f, 0.34f));
    rbox(m, V3(X + sx * W - 0.012f, 0.0f, Z0), V3(X + sx * W + 0.012f, 0.10f, Z1), 0.004f, M_PLASTIC, rgb8(0.25f, 0.27f, 0.28f));
    rbox(m, V3(X + sx * W - 0.03f, 1.12f, Z0), V3(X + sx * W + 0.03f, 1.30f, Z1), 0.012f, M_PLASTIC, rgb8(0.36f, 0.25f, 0.16f));      // the bumper rail the gurneys hit
    rbox(m, V3(X + sx * W - 0.006f, DADO - 0.012f, Z0), V3(X + sx * W + 0.006f, DADO + 0.012f, Z1), 0.002f, M_PLASTIC, rgb8(0.16f, 0.26f, 0.25f)); }
  // ceiling grid: T-bars, troffers, vents, sprinklers
  u32 tb = rgb8(0.86f, 0.86f, 0.84f);
  for (float x : {-0.9f, -0.3f, 0.3f, 0.9f}) rbox(m, V3(X + x - 0.012f, H - 0.008f, Z0), V3(X + x + 0.012f, H + 0.002f, Z1), 0.002f, M_TBAR, tb);
  const float xs[6] = {-1.2f, -0.9f, -0.3f, 0.3f, 0.9f, 1.2f};
  for (int j = 0; j * 0.6f + Z0 < Z1; j++) { float z = Z0 + 0.2f + j * 0.6f; // rows at z = -1.8, -1.2, ... so that lightZ(k) +- 0.6 are rows
    for (int c = 0; c < 5; c++) { bool mid = false; if (c == 2) for (int k = 0; k < N_LIGHTS; k++) if (fabsf(z - lightZ(k)) < 0.05f) mid = true; if (mid) continue;
      rbox(m, V3(X + xs[c], H - 0.008f, z - 0.012f), V3(X + xs[c + 1], H + 0.002f, z + 0.012f), 0.002f, M_TBAR, tb); } }
  for (int k = 0; k < N_LIGHTS; k++) { float zc = lightZ(k); V3 nn(0, -1, 0); float y = H - 0.003f;
    u32 a = m.vert(V3(X - 0.288f, y, zc - 0.588f), nn, 0, 0, (float)k), b = m.vert(V3(X + 0.288f, y, zc - 0.588f), nn, 1, 0, (float)k), c = m.vert(V3(X + 0.288f, y, zc + 0.588f), nn, 1, 1, (float)k), d = m.vert(V3(X - 0.288f, y, zc + 0.588f), nn, 0, 1, (float)k);
    m.quad(a, b, c, d, M_LIGHT, 0xffffff);
    if (k % 3 == 1) { float zv = zc + 1.2f; rbox(m, V3(X + 0.32f, H - 0.012f, zv - 0.28f), V3(X + 0.88f, H - 0.004f, zv + 0.28f), 0.003f, M_TBAR, rgb8(0.80f, 0.80f, 0.78f));
      for (int s = 0; s < 9; s++) rbox(m, V3(X + 0.36f, H - 0.020f, zv - 0.24f + s * 0.06f), V3(X + 0.84f, H - 0.011f, zv - 0.215f + s * 0.06f), 0.002f, M_TBAR, rgb8(0.22f, 0.22f, 0.24f)); }
    if (k % 2 == 0) { float zs = zc + 1.5f; lathe(m, {{0.0f, -0.045f}, {0.012f, -0.045f}, {0.012f, -0.02f}, {0.03f, -0.012f}, {0.03f, 0.0f}}, 10, M_CHROME, 0xffffff, M34::trans(V3(X - 0.6f, H, zs))); } }
  // doors, plaques, a conduit, a green exit sign
  auto door = [&](float sx, float z) { float xw = X + sx * W;
    rbox(m, V3(xw - 0.05f, 0, z - 0.56f), V3(xw + 0.05f, 2.16f, z + 0.56f), 0.01f, M_PLASTIC, rgb8(0.42f, 0.50f, 0.56f));
    rbox(m, V3(xw - 0.06f, 0.02f, z - 0.48f), V3(xw + 0.06f, 2.08f, z + 0.48f), 0.008f, M_WOOD, rgb8(0.78f, 0.74f, 0.64f));
    rbox(m, V3(xw - 0.065f, 1.35f, z - 0.30f), V3(xw + 0.065f, 1.80f, z - 0.08f), 0.004f, M_PLASTIC, rgb8(0.06f, 0.08f, 0.10f));
    rbox(m, V3(xw - 0.02f, 2.24f, z - 0.20f), V3(xw + 0.02f, 2.38f, z + 0.20f), 0.004f, M_PLASTIC, rgb8(0.14f, 0.30f, 0.55f)); };
  for (float z : {2.6f, 7.6f, 14.6f, 19.0f, 27.0f, 35.0f}) door(-1, z); for (float z : {5.0f, 13.0f, 17.4f, 23.0f, 31.0f}) door(1, z);
  { // the emergency doorway: header and jambs across the corridor, the leaves held open against the walls, the red sign over it
    const float ZD = 10.5f; u32 fr = rgb8(0.40f, 0.48f, 0.52f);
    rbox(m, V3(X - W, 2.14f, ZD - 0.08f), V3(X + W, H, ZD + 0.08f), 0.004f, M_PLASTIC, rgb8(0.78f, 0.74f, 0.62f));
    for (float sx : {-1.0f, 1.0f}) { float xw = X + sx * W;
      rbox(m, V3(xw - 0.09f, 0, ZD - 0.10f), V3(xw + 0.09f, 2.16f, ZD + 0.10f), 0.006f, M_PLASTIC, fr);
      rbox(m, V3(xw - sx * 0.10f - 0.022f, 0.02f, ZD - 1.18f), V3(xw - sx * 0.10f + 0.022f, 2.10f, ZD - 0.10f), 0.006f, M_PLASTIC, rgb8(0.46f, 0.55f, 0.58f));
      rbox(m, V3(xw - sx * 0.125f - 0.004f, 1.36f, ZD - 0.86f), V3(xw - sx * 0.125f + 0.004f, 1.84f, ZD - 0.52f), 0.002f, M_PLASTIC, rgb8(0.05f, 0.07f, 0.08f));
      rbox(m, V3(xw - sx * 0.125f - 0.003f, 0.95f, ZD - 0.36f), V3(xw - sx * 0.125f + 0.003f, 1.30f, ZD - 0.20f), 0.002f, M_METAL, rgb8(0.7f, 0.7f, 0.7f)); }
    rbox(m, V3(X - W, 2.12f, ZD - 0.09f), V3(X + W, 2.16f, ZD + 0.09f), 0.004f, M_PLASTIC, fr);
    size_t v0 = m.p.size(); rbox(m, V3(X - 0.98f, 2.22f, ZD - 0.15f), V3(X + 0.98f, 2.62f, ZD - 0.08f), 0.008f, M_SIGN, rgb8(0.80f, 0.045f, 0.035f)); setAux(m, v0, 2, 0.9f);
    rbox(m, V3(X - 1.0f, 2.20f, ZD - 0.14f), V3(X + 1.0f, 2.64f, ZD - 0.085f), 0.006f, M_PLASTIC, rgb8(0.10f, 0.10f, 0.10f));
    float tw = strokeText(m, "EMERG^NCIA", V3(), 0.20f, 0, 0, 0, 0, true);
    strokeText(m, "EMERG^NCIA", V3(X + tw * 0.5f, 2.315f, ZD - 0.152f), 0.20f, 0.017f, M_SIGN, 0xffffff, 3.2f); }
  { // a way-finding plate hung from the ceiling earlier on
    const float zp = 5.7f, xc = X - 0.42f; rbox(m, V3(xc - 0.44f, 2.26f, zp - 0.012f), V3(xc + 0.44f, 2.50f, zp + 0.012f), 0.004f, M_PLASTIC, rgb8(0.07f, 0.22f, 0.42f));
    for (float dx : {-0.36f, 0.36f}) cyl(m, V3(xc + dx, 2.5f, zp), V3(xc + dx, H, zp), 0.004f, 4, M_METAL, rgb8(0.7f, 0.7f, 0.7f));
    float tw = strokeText(m, "RAIO-X >", V3(), 0.10f, 0, 0, 0, 0, true); strokeText(m, "RAIO-X >", V3(xc + tw * 0.5f, 2.33f, zp - 0.014f), 0.10f, 0.008f, M_DIFF, rgb8(0.92f, 0.92f, 0.90f), 0); }
  // what hangs on the walls: notice boards with paper, a hose cabinet, a clock, gas lines
  { Rng g(4242);
    for (float zb : {6.0f, 15.9f}) { float xw = X + W; rbox(m, V3(xw - 0.025f, 1.56f, zb - 0.62f), V3(xw + 0.01f, 2.22f, zb + 0.62f), 0.004f, M_WOOD, rgb8(0.55f, 0.40f, 0.24f));
      for (int i = 0; i < 9; i++) { float z = zb - 0.5f + (i % 5) * 0.23f + g.r(-0.03f, 0.03f), y = 1.63f + (i / 5) * 0.29f + g.r(-0.02f, 0.02f); float hw = 0.085f, hh = 0.125f;
        u32 pc = i % 4 == 1 ? rgb8(0.90f, 0.84f, 0.45f) : i % 4 == 3 ? rgb8(0.85f, 0.62f, 0.62f) : rgb8(0.90f, 0.90f, 0.86f);
        rbox(m, V3(xw - 0.029f, y, z - hw), V3(xw - 0.026f, y + 2 * hh, z + hw), 0.0005f, M_DIFF, pc, M34::about(V3(xw, y + hh, z), M34::rotX(g.r(-0.05f, 0.05f))));
        for (int l = 0; l < 6; l++) rbox(m, V3(xw - 0.0305f, y + 0.03f + l * 0.03f, z - hw * 0.75f), V3(xw - 0.0285f, y + 0.036f + l * 0.03f, z + hw * g.r(0.2f, 0.75f)), 0.0003f, M_DIFF, rgb8(0.22f, 0.22f, 0.25f)); } }
    { float xw = X - W, zc = 8.5f; rbox(m, V3(xw - 0.01f, 1.22f, zc - 0.32f), V3(xw + 0.10f, 2.02f, zc + 0.32f), 0.008f, M_PLASTIC, rgb8(0.62f, 0.05f, 0.04f));
      rbox(m, V3(xw + 0.098f, 1.34f, zc - 0.22f), V3(xw + 0.104f, 1.90f, zc + 0.22f), 0.002f, M_PLASTIC, rgb8(0.07f, 0.08f, 0.09f)); }
    { float xw = X - W, zc = 12.4f, yc = 2.28f; cyl(m, V3(xw, yc, zc), V3(xw + 0.045f, yc, zc), 0.16f, 24, M_PLASTIC, rgb8(0.12f, 0.12f, 0.13f)); cyl(m, V3(xw, yc, zc), V3(xw + 0.048f, yc, zc), 0.14f, 24, M_DIFF, rgb8(0.92f, 0.92f, 0.88f));
      cyl(m, V3(xw + 0.05f, yc, zc), V3(xw + 0.05f, yc + 0.11f, zc + 0.03f), 0.006f, 4, M_DIFF, rgb8(0.05f, 0.05f, 0.05f)); cyl(m, V3(xw + 0.05f, yc, zc), V3(xw + 0.05f, yc - 0.03f, zc - 0.075f), 0.007f, 4, M_DIFF, rgb8(0.05f, 0.05f, 0.05f)); }
    cyl(m, V3(X - W + 0.03f, 2.52f, Z0), V3(X - W + 0.03f, 2.52f, Z1), 0.013f, 6, M_PLASTIC, rgb8(0.12f, 0.42f, 0.22f)); cyl(m, V3(X - W + 0.03f, 2.46f, Z0), V3(X - W + 0.03f, 2.46f, Z1), 0.010f, 6, M_PLASTIC, rgb8(0.70f, 0.60f, 0.12f));
    for (float z = 0.4f; z < Z1; z += 1.6f) rbox(m, V3(X - W, 2.43f, z - 0.012f), V3(X - W + 0.05f, 2.55f, z + 0.012f), 0.002f, M_METAL, rgb8(0.6f, 0.6f, 0.6f));
    // two ceiling tiles are missing: a dark hole and a hanging cable
    for (V3 c : {V3(X - 0.6f, H, 8.1f), V3(X + 0.6f, H, 12.9f)}) { rbox(m, V3(c.x - 0.29f, H - 0.004f, c.z - 0.29f), V3(c.x + 0.29f, H + 0.002f, c.z + 0.29f), 0.001f, M_DIFF, rgb8(0.02f, 0.02f, 0.02f));
      std::vector<V3> cc = {c + V3(-0.2f, 0, -0.1f), c + V3(-0.08f, -0.10f, 0.0f), c + V3(0.05f, -0.16f, 0.05f), c + V3(0.18f, -0.05f, 0.12f), c + V3(0.25f, 0, 0.14f)}; std::vector<V3> pts; std::vector<float> rr;
      for (int k = 0; k <= 12; k++) { pts.push_back(catmull(cc, k / 12.0f * 4)); rr.push_back(0.005f); } tube(m, pts, rr, 5, M_PLASTIC, rgb8(0.05f, 0.05f, 0.06f), false); } }
  rbox(m, V3(X + W - 0.07f, 2.44f, Z0), V3(X + W - 0.03f, 2.48f, Z1), 0.01f, M_METAL, rgb8(0.6f, 0.6f, 0.6f));
  for (float z : {20.4f, 30.0f}) { size_t v0 = m.p.size(); rbox(m, V3(X - 0.24f, 2.30f, z - 0.02f), V3(X + 0.24f, 2.50f, z + 0.02f), 0.004f, M_SIGN, rgb8(0.10f, 0.85f, 0.35f)); setAux(m, v0, 2, 2.2f);
    for (float dx : {-0.2f, 0.2f}) cyl(m, V3(X + dx, 2.5f, z), V3(X + dx, H, z), 0.004f, 4, M_METAL, rgb8(0.7f, 0.7f, 0.7f)); }
  return m;
}
// the drip stand that travels with the gurney; origin at the floor under the patient's head, +z the direction of travel
static Mesh buildIV() {
  Mesh m; V3 P(-0.34f, 0, -0.40f);
  cyl(m, P + V3(0, 0.6f, 0), P + V3(0, 2.02f, 0), 0.011f, 10, M_CHROME, 0xffffff);
  { std::vector<V3> c = {P + V3(0, 2.0f, 0), P + V3(0.03f, 2.04f, 0), P + V3(0.08f, 2.03f, 0), P + V3(0.095f, 1.99f, 0), P + V3(0.08f, 1.975f, 0)}; std::vector<V3> pts; std::vector<float> rr;
    for (int k = 0; k <= 16; k++) { pts.push_back(catmull(c, k / 16.0f * 4)); rr.push_back(0.004f); } tube(m, pts, rr, 6, M_CHROME, 0xffffff, true); }
  V3 B = P + V3(0.085f, 1.66f, 0); const float BS = 1.6f, K = BS / 1.2f; // a one-litre bag of saline, hung low on a strap
  rbox(m, B + V3(-0.062f, -0.115f, -0.016f) * BS, B + V3(0.062f, 0.115f, 0.016f) * BS, 0.018f, M_BAG, rgb8(0.93f, 0.95f, 0.96f));
  rbox(m, B + V3(-0.052f, -0.106f, -0.011f) * BS, B + V3(0.052f, 0.030f, 0.011f) * BS, 0.012f, M_BAG, rgb8(0.50f, 0.74f, 0.90f)); // the fluid, two thirds left
  for (float zs : {1.0f, -1.0f}) { float z0 = zs * 0.0196f, z1 = zs * 0.0204f, z2 = zs * 0.0210f; // the printed label, on both faces
    rbox(m, B + V3(-0.045f, -0.02f, fminf(z0, z1)) * K, B + V3(0.045f, 0.085f, fmaxf(z0, z1)) * K, 0.0003f, M_DIFF, rgb8(0.93f, 0.93f, 0.90f));
    rbox(m, B + V3(-0.045f, 0.062f, fminf(z1, z2)) * K, B + V3(0.045f, 0.085f, fmaxf(z1, z2)) * K, 0.0003f, M_DIFF, rgb8(0.10f, 0.30f, 0.66f));
    for (int l = 0; l < 5; l++) rbox(m, B + V3(-0.036f, -0.008f + l * 0.012f, fminf(z1, z2)) * K, B + V3(l % 2 ? 0.012f : 0.034f, -0.004f + l * 0.012f, fmaxf(z1, z2)) * K, 0.0002f, M_DIFF, rgb8(0.12f, 0.14f, 0.2f));
    for (int l = 0; l < 7; l++) rbox(m, B + V3(0.050f, -0.11f + l * 0.03f, fminf(z0, z1)) * K, B + V3(l % 2 ? 0.057f : 0.061f, -0.107f + l * 0.03f, fmaxf(z0, z1)) * K, 0.0002f, M_DIFF, rgb8(0.10f, 0.12f, 0.2f)); }
  rbox(m, B + V3(-0.014f, 0.17f, -0.004f), B + V3(0.014f, 0.235f, 0.004f), 0.002f, M_BAG, rgb8(0.93f, 0.95f, 0.96f));
  cyl(m, B + V3(0, 0.225f, 0), P + V3(0.082f, 1.978f, 0), 0.0035f, 5, M_PLASTIC, rgb8(0.85f, 0.85f, 0.82f));
  lathe(m, {{0.0f, 0.0f}, {0.012f, 0.0f}, {0.012f, 0.065f}, {0.0f, 0.065f}}, 10, M_GLASS, rgb8(0.85f, 0.92f, 0.95f), M34::trans(B + V3(0, -0.255f, 0)));
  cyl(m, B + V3(0, -0.19f, 0), B + V3(0, -0.18f, 0), 0.009f, 8, M_PLASTIC, rgb8(0.20f, 0.45f, 0.75f));
  { std::vector<V3> c = {B + V3(0, -0.255f, 0), B + V3(0.0f, -0.42f, -0.01f), B + V3(0.03f, -0.52f, -0.04f), B + V3(0.10f, -0.62f, -0.10f), B + V3(0.20f, -0.70f, -0.14f)}; std::vector<V3> pts; std::vector<float> rr;
    for (int k = 0; k <= 30; k++) { pts.push_back(catmull(c, k / 30.0f * 4)); rr.push_back(0.0028f); } tube(m, pts, rr, 5, M_TUBE, rgb8(0.85f, 0.9f, 0.9f), false); }
  return m;
}

// ---------------------------------------------------------------- putting it together
static bool nearPolyline(const std::vector<V3>& pl, float x, float z, float r) {
  for (size_t i = 0; i + 1 < pl.size(); i++) { V3 a = pl[i], b = pl[i + 1]; float bx = b.x - a.x, bz = b.z - a.z, t = clampf(((x - a.x) * bx + (z - a.z) * bz) / (bx * bx + bz * bz + 1e-9f), 0, 1);
    if (sqr(x - a.x - bx * t) + sqr(z - a.z - bz * t) < r * r) return true; }
  return false;
}
// ---------------------------------------------------------------- the last shots: a small masonry pool, and what the lift-off sees
static Mesh buildPool() {
  Mesh m; Rng g(77); const u32 pale = rgb8(0.80f, 0.86f, 0.84f), stone = rgb8(0.62f, 0.59f, 0.52f); float y0 = -POOL_D, c = POOL_RIM;
  quadP(m, V3(PX0, y0, PZ0), V3(0, 0, PZ1 - PZ0), V3(PX1 - PX0, 0, 0), M_TILE, pale);
  quadP(m, V3(PX0, y0, PZ0), V3(PX1 - PX0, 0, 0), V3(0, POOL_TOP - y0, 0), M_TILE, pale); quadP(m, V3(PX1, y0, PZ1), V3(PX0 - PX1, 0, 0), V3(0, POOL_TOP - y0, 0), M_TILE, pale);
  quadP(m, V3(PX0, y0, PZ1), V3(0, 0, PZ0 - PZ1), V3(0, POOL_TOP - y0, 0), M_TILE, pale); quadP(m, V3(PX1, y0, PZ0), V3(0, 0, PZ1 - PZ0), V3(0, POOL_TOP - y0, 0), M_TILE, pale);
  rbox(m, V3(PX0 - c, -0.05f, PZ0 - c), V3(PX1 + c, POOL_TOP, PZ0), 0.008f, M_TILE, stone); rbox(m, V3(PX0 - c, -0.05f, PZ1), V3(PX1 + c, POOL_TOP, PZ1 + c), 0.008f, M_TILE, stone);
  rbox(m, V3(PX0 - c, -0.05f, PZ0), V3(PX0, POOL_TOP, PZ1), 0.008f, M_TILE, stone); rbox(m, V3(PX1, -0.05f, PZ0), V3(PX1 + c, POOL_TOP, PZ1), 0.008f, M_TILE, stone);
  rbox(m, V3(PX1 + c, -0.05f, PZ0 - c), V3(PX1 + c + POOL_DECK, POOL_TOP - 0.012f, PZ1 + c), 0.008f, M_TILE, stone);
  quadP(m, V3(PX0, POOL_WY, PZ0), V3(0, 0, PZ1 - PZ0), V3(PX1 - PX0, 0, 0), M_WATER, 0xffffff);
  // fallen leaves on the water: most drift to the corners; two lie near the larvae
  for (int i = 0; i < 48; i++) { float x = g.r(PX0 + 0.06f, PX1 - 0.06f), z = g.r(PZ0 + 0.06f, PZ1 - 0.06f); if (i < 26) { float u = g.f(); (g.f() < 0.5f ? x : z) = g.f() < 0.5f ? (g.f() < 0.5f ? PX0 + 0.05f + 0.3f * u * u : PX1 - 0.05f - 0.3f * u * u) : (g.f() < 0.5f ? PZ0 + 0.05f + 0.25f * u * u : PZ1 - 0.05f - 0.25f * u * u); }
    float L = g.r(0.05f, 0.11f); if (i == 0) { x = POOL_M.x - 0.085f; z = POOL_M.z - 0.03f; L = 0.07f; } if (i == 1) { x = POOL_M.x + 0.07f; z = POOL_M.z - 0.11f; L = 0.09f; }
    if (i == 46) { x = POOL_M.x - 0.016f; z = POOL_M.z - 0.058f; L = 0.030f; } if (i == 47) { x = POOL_M.x + 0.024f; z = POOL_M.z - 0.040f; L = 0.021f; } // two small ones for the close view
    if (i > 1 && i < 46 && sqr(x - POOL_M.x) + sqr(z - POOL_M.z) < sqr(0.16f)) continue;
    float yaw = g.r(0, 2 * PI), wd = L * g.r(0.22f, 0.32f), se = g.f(); V3 ax(cosf(yaw), 0, sinf(yaw)), sd(-sinf(yaw), 0, cosf(yaw)), q(x, POOL_WY + 0.0007f, z), nn(0, 1, 0);
    float dry = g.f(); u32 tn = dry < 0.6f ? rgb8(0.46f + 0.2f * g.f(), 0.33f + 0.12f * g.f(), 0.10f + 0.05f * g.f()) : rgb8(0.30f + 0.12f * g.f(), 0.36f + 0.1f * g.f(), 0.08f);
    u32 a0 = m.vert(q - ax * (L * 0.5f), nn, 0, 0, se), a1 = m.vert(q + sd * wd - ax * (L * 0.08f), nn, 1, 0.4f, se), a2 = m.vert(q + ax * (L * 0.5f), nn, 0, 1, se), a3 = m.vert(q - sd * wd - ax * (L * 0.08f), nn, -1, 0.4f, se); m.quad(a0, a1, a2, a3, M_LEAF, tn); }
  return m;
}
static Mesh buildPoolLid() { Mesh m; quadP(m, V3(PX0, 0, PZ0), V3(0, 0, PZ1 - PZ0), V3(PX1 - PX0, 0, 0), M_SOIL, rgb8(0.5f, 0.5f, 0.5f)); return m; }
// seen only from above: garden under trees past the walls, more trees, three plain roofs at the edges
static Mesh buildAround() {
  Mesh m; const u32 gc = rgb8(0.14f, 0.24f, 0.09f); float y = -0.006f;
  auto q = [&](float ax, float az, float bx, float bz) { quadP(m, V3(ax, y, az), V3(0, 0, bz - az), V3(bx - ax, 0, 0), M_FOLIAGE, gc); };
  q(-60, -60, 70, -0.3f); q(-60, 20.5f, 70, 70); q(-60, -0.3f, -0.3f, 20.5f); q(12.3f, -0.3f, 70, 20.5f);
  struct B { float x0, z0, x1, z1, h; bool red; }; const B bs[] = {{17.5f, 8.0f, 26.5f, 17.0f, 3.2f, false}, {-13.0f, 15.5f, -4.5f, 24.0f, 3.0f, true}, {-14.0f, -16.0f, -5.5f, -8.0f, 3.0f, false}, {14.0f, -19.0f, 23.0f, -10.5f, 3.1f, true}};
  for (const B& b : bs) { rbox(m, V3(b.x0, -0.2f, b.z0), V3(b.x1, b.h, b.z1), 0.01f, M_WALL, rgb8(0.84f, 0.78f, 0.66f));
    if (!b.red) rbox(m, V3(b.x0 - 0.3f, b.h, b.z0 - 0.3f), V3(b.x1 + 0.3f, b.h + 0.14f, b.z1 + 0.3f), 0.01f, M_CONCRETE, rgb8(0.5f, 0.5f, 0.5f));
    else { float cx = 0.5f * (b.x0 + b.x1), cz = 0.5f * (b.z0 + b.z1), hw = 0.5f * (b.x1 - b.x0) + 0.4f, hz = 0.5f * (b.z1 - b.z0) + 0.4f;
      M34 r1 = M34::trans(V3(cx, b.h + 0.02f, cz)) * M34::rotZ(0.40f); rbox(m, V3(-0.2f, 0, -hz), V3(hw, 0.08f, hz), 0.01f, M_ROOF, rgb8(0.62f, 0.33f, 0.2f), r1);
      M34 r2 = M34::trans(V3(cx, b.h + 0.02f, cz)) * M34::rotZ(PI - 0.40f); rbox(m, V3(-0.2f, -0.08f, -hz), V3(hw, 0, hz), 0.01f, M_ROOF, rgb8(0.62f, 0.33f, 0.2f), r2); } }
  auto taken = [&](float x, float z, float R) {
    if (x > -1.5f - R && x < 13.5f + R && z > -1.5f - R && z < 21.0f + R) return true;        // the yard and the house
    if (x > -9.5f - R && x < -1.5f + R && z > 1.5f - R && z < 10.5f + R) return true;         // the neighbour to the west
    if (x > 1.0f - R && x < 10.0f + R && z > -13.5f - R && z < -4.0f + R) return true;        // the neighbour to the south
    for (const B& b : bs) if (x > b.x0 - R && x < b.x1 + R && z > b.z0 - R && z < b.z1 + R) return true;
    return false; };
  Rng g(404); int n = 0; std::vector<V3> done = {V3(14.5f, 2.6f, -3.0f), V3(-3.5f, 2.2f, -3.5f), V3(16.0f, 2.8f, 7.0f), V3(11.5f, 3.0f, -9.0f), V3(-1.5f, 2.4f, -9.5f)}; // the trees already there (x, R, z)
  for (int it = 0; it < 4000 && n < 44; it++) { float x = g.r(-34, 40), z = g.r(-32, 40), Rr = g.r(2.1f, 3.3f); if (taken(x, z, Rr * 0.55f)) continue;
    bool hit = false; for (const V3& d : done) if (sqr(x - d.x) + sqr(z - d.z) < sqr(0.8f * (Rr + d.y))) hit = true; if (hit) continue;
    done.push_back(V3(x, Rr, z)); treeMesh(m, V3(x, 0, z), g.r(4.4f, 6.8f), Rr, 600 + n); n++; }
  return m;
}
// the cat's front paw, object space: the pads touch down at the origin, toes towards -z, the foreleg rises towards +z and +x
static Mesh buildPaw() {
  Mesh m; Rng g(123); const u32 under = rgb8(0.36f, 0.31f, 0.26f);
  struct E { V3 c, r; }; const E el[] = {{V3(0, 0.0125f, 0.004f), V3(0.0175f, 0.0115f, 0.020f)}, {V3(-0.0128f, 0.0085f, -0.0125f), V3(0.0064f, 0.0072f, 0.0105f)}, {V3(-0.0045f, 0.0092f, -0.0180f), V3(0.0064f, 0.0076f, 0.0110f)},
                         {V3(0.0045f, 0.0092f, -0.0180f), V3(0.0064f, 0.0076f, 0.0110f)}, {V3(0.0128f, 0.0085f, -0.0125f), V3(0.0064f, 0.0072f, 0.0105f)}};
  V3 A(0.001f, 0.018f, 0.014f), Bq(0.030f, 0.120f, 0.085f); V3 arm = norm(Bq - A);
  for (const E& e : el) ellipsoid(m, e.c, e.r, 16, 10, M_DIFF, under);
  { std::vector<V3> pp; std::vector<float> rr; for (int k = 0; k <= 8; k++) { float u = k / 8.0f; pp.push_back(lerp(A, Bq, u)); rr.push_back(lerpf(0.0150f, 0.0165f, u)); } tube(m, pp, rr, 14, M_DIFF, under, true); }
  auto strand = [&](V3 q, V3 nrm, float tabby) { V3 lay = norm(nrm * 0.45f + V3(g.r(-0.25f, 0.25f), -0.25f, -1.0f) * 0.55f + arm * -0.25f); float L = g.r(0.0045f, 0.0085f);
    float sh = 0.75f + 0.5f * g.f(); u32 tn = tabby > 0.5f ? rgb8(0.30f * sh, 0.25f * sh, 0.20f * sh) : rgb8(0.70f * sh, 0.62f * sh, 0.52f * sh);
    std::vector<V3> pp = {q, q + lay * (L * 0.5f) + nrm * (L * 0.08f), q + lay * L - V3(0, L * 0.12f, 0)}; tube(m, pp, {0.00016f, 0.00013f, 0.00004f}, 3, M_HAIR, tn, false); };
  for (int e = 0; e < 5; e++) { int n = e == 0 ? 5200 : 1500; for (int i = 0; i < n; i++) { float u = g.r(-1, 1), a = g.r(0, 2 * PI), sr = sqrtf(1 - u * u); V3 d(sr * cosf(a), u, sr * sinf(a)); if (d.y < -0.55f) continue;
      V3 q = el[e].c + V3(d.x * el[e].r.x, d.y * el[e].r.y, d.z * el[e].r.z); V3 nn = norm(V3(d.x / el[e].r.x, d.y / el[e].r.y, d.z / el[e].r.z)); strand(q, nn, 0); } }
  { V3 s1 = norm(cross(arm, V3(0, 1, 0))), s2 = cross(arm, s1); for (int i = 0; i < 16000; i++) { float u = g.f(), a = g.r(0, 2 * PI); V3 nn = s1 * cosf(a) + s2 * sinf(a); V3 q = lerp(A, Bq, u) + nn * lerpf(0.0150f, 0.0165f, u);
      float band = sinf(u * 30.0f + 1.5f * sinf(a)) > 0.45f ? 1.0f : 0.0f; strand(q, nn, band); } }
  return m;
}

static void buildWorld(World& w, const char* mosqPath, const std::vector<V3>& chasePath, const std::vector<V3>& catPath) {
  if (!loadMosquito(w, mosqPath)) { fprintf(stderr, "cannot read %s (run tools/convert_mosquito.py)\n", mosqPath); exit(1); }
  w.mosqWater = V3(TYRE_C.x - 0.040f, WATER_Y, TYRE_C.z + 0.057f);
  int gy = w.add(buildYard(w)); w.put(gy, M34());
  int gh = w.add(buildHospital()); w.put(gh, M34());
  w.gIV = w.add(buildIV());
  // clothes
  struct C { float x, w, h; u32 tint; float stripe; bool shirt; };
  const C cl[] = {{3.35f, 0.62f, 0.95f, rgb8(0.93f, 0.92f, 0.88f), 0, false}, {4.45f, 0.50f, 0.62f, rgb8(0.92f, 0.74f, 0.18f), 0, true}, {5.50f, 0.70f, 1.05f, rgb8(0.18f, 0.32f, 0.60f), 1, false},
                  {6.38f, 0.48f, 0.60f, rgb8(0.82f, 0.22f, 0.20f), 0, true}, {7.45f, 0.56f, 0.88f, rgb8(0.90f, 0.90f, 0.86f), 1, false}, {8.55f, 0.52f, 0.50f, rgb8(0.30f, 0.62f, 0.56f), 0, false}};
  for (int i = 0; i < 6; i++) { float u = (cl[i].x - 2.5f) / 7.25f; w.gCloth.push_back(w.add(clothPiece(cl[i].w, cl[i].h, cl[i].tint, cl[i].stripe, 40 + i, cl[i].shirt))); w.clothHang.push_back(V3(cl[i].x, LINE_Y - 0.28f * 4 * u * (1 - u), LINE_Z)); }
  // grass
  int tiles[6], tufts[4], weeds[2];
  for (int i = 0; i < 6; i++) tiles[i] = w.add(grassTile(100 + i, 520, 0.045f, 0.135f, 0.30f));
  for (int i = 0; i < 4; i++) tufts[i] = w.add(tuftMesh(200 + i, 46, 0.20f, 0.44f, 0.05f, i % 2 ? 4 : 2));
  for (int i = 0; i < 2; i++) weeds[i] = w.add(weedMesh(300 + i));
  Rng g(9); u32 sd = 1;
  auto blocked = [&](float x, float z, float pad) {
    if (x > 8.15f - pad && x < 9.45f + pad) return true;
    if (z > 10.45f - pad) return true;
    if (sqr(x - TYRE_C.x) + sqr(z - TYRE_C.z) < sqr(0.325f + pad)) return true;
    return false; };
  for (float x = 0.14f; x < 11.9f; x += 0.27f) for (float z = 0.14f; z < 10.5f; z += 0.27f) {
    if (blocked(x, z, 0.02f)) continue; float bare = fbm(x * 0.55f, z * 0.55f, 3.0f); if (bare < 0.27f && g.f() < 0.8f) continue;
    float hs = 0.75f + 0.9f * fbm(x * 0.9f + 7, z * 0.9f, 1.0f); if (x < 0.6f || z < 0.7f || x > 11.4f) hs *= 1.5f;
    w.put(tiles[g.i(6)], M34::trans(V3(x + g.r(-0.04f, 0.04f), 0, z + g.r(-0.04f, 0.04f))) * M34::rotY(g.r(0, 2 * PI)) * M34::scale(V3(1, hs, 1)), sd++);
  }
  V3 sh(SUN_DIR.x, 0, SUN_DIR.z); sh = norm(sh);
  auto tuftOK = [&](float x, float z) {
    if (blocked(x, z, 0.05f)) return false; if (nearPolyline(chasePath, x, z, 0.30f)) return false;
    V3 d(x - TYRE_C.x, 0, z - TYRE_C.z); float dl = len(d); if (dl < 1.25f && dot(d, sh) / (dl + 1e-6f) > 0.55f) return false; // keep the sun on the water
    if (dl < 0.75f && d.z > 0.2f && fabsf(d.x) < 0.33f) return false;                                                         // the cat's way in
    return true; };
  for (int i = 0; i < 520; i++) { float x = g.r(0.1f, 11.9f), z = g.r(0.1f, 10.4f); if (!tuftOK(x, z)) continue;
    bool edge = x < 0.9f || z < 1.0f || x > 11.2f || fabsf(x - 8.15f) < 0.25f || fabsf(x - 9.5f) < 0.25f; float dt = len(V3(x - TYRE_C.x, 0, z - TYRE_C.z));
    float pacc = edge ? 1.0f : dt < 1.1f ? 0.9f : (fbm(x * 0.7f, z * 0.7f, 9.0f) > 0.52f ? 0.7f : 0.12f); if (g.f() > pacc) continue;
    float s = g.r(0.7f, 1.25f); w.put(tufts[g.i(4)], M34::trans(V3(x, 0, z)) * M34::rotY(g.r(0, 2 * PI)) * M34::scale(V3(s, s * g.r(0.8f, 1.2f), s)), sd++); }
  for (int i = 0; i < 16; i++) { float a = 2 * PI * i / 16 + g.r(-0.1f, 0.1f), r = g.r(0.37f, 0.5f); float x = TYRE_C.x + r * cosf(a), z = TYRE_C.z + r * sinf(a); if (!tuftOK(x, z)) continue;
    float s = g.r(0.8f, 1.15f); w.put(tufts[g.i(4)], M34::trans(V3(x, 0, z)) * M34::rotY(g.r(0, 2 * PI)) * M34::scale(s), sd++); }
  for (size_t i = 1; i + 1 < catPath.size(); i++) for (int k = 0; k < 3; k++) { V3 a = catPath[i], b = catPath[i + 1]; V3 p = lerp(a, b, g.f()); V3 t = norm(b - a), s(t.z, 0, -t.x); float off = g.r(0.10f, 0.32f) * (g.f() < 0.5f ? -1 : 1);
    float x = p.x + s.x * off, z = p.z + s.z * off; if (!tuftOK(x, z)) continue; float sc = g.r(0.8f, 1.2f); w.put(tufts[g.i(4)], M34::trans(V3(x, 0, z)) * M34::rotY(g.r(0, 2 * PI)) * M34::scale(sc), sd++); }
  for (int i = 0; i < 260; i++) { float x = g.r(0.1f, 11.9f), z = g.r(0.1f, 10.4f); if (blocked(x, z, 0.05f)) continue; float s = g.r(0.7f, 1.5f); w.put(weeds[g.i(2)], M34::trans(V3(x, 0, z)) * M34::rotY(g.r(0, 2 * PI)) * M34::scale(s), sd++); }
  // the pool and the wider surroundings exist only in the last shots; the grass that stood on that ground, and the soil under it, only before them
  for (InstRec& r : w.inst) { V3 t = r.xf.t; if (t.x > PX0 - POOL_RIM - 0.10f && t.x < PX1 + POOL_RIM + POOL_DECK + 0.10f && t.z > PZ0 - POOL_RIM - 0.10f && t.z < PZ1 + POOL_RIM + 0.10f) r.when = 2; }
  w.put(w.add(buildPoolLid()), M34()); w.inst.back().when = 2;
  w.put(w.add(buildPool()), M34()); w.inst.back().when = 1;
  w.put(w.add(buildAround()), M34()); w.inst.back().when = 1;
  w.gPaw = w.add(buildPaw());
}
