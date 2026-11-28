// mesh.h: the modelling toolkit. Everything in the film except the scanned mosquito is built from these.
#pragma once
#include "base.h"
#include <dispatch/dispatch.h>
#include <unordered_map>

// material ids (shared with render.metal)
enum {
  M_DIFF = 0, M_GRASS, M_LEAF, M_SOIL, M_CONCRETE, M_WALL, M_RUBBER, M_WATER, M_MOSQ, M_WING, M_LARVA, M_TERRA,
  M_CLOTH, M_PLASTIC, M_SKIN, M_HAIR, M_TILE, M_CHINELO, M_METAL, M_ROOF, M_WOOD, M_CEIL, M_LIGHT, M_HWALL,
  M_TBAR, M_BAG, M_TUBE, M_CHROME, M_GLASS, M_SIGN, M_STEM, M_FOLIAGE, M_HFLOOR, M_SEDIMENT, M_TANK, M_FLOWER
};
static inline u32 rgb8(float r, float g, float b) { // sRGB 0..1 -> packed tint
  return ((u32)clampf(r * 255, 0, 255)) | ((u32)clampf(g * 255, 0, 255) << 8) | ((u32)clampf(b * 255, 0, 255) << 16);
}
static inline u32 hex(u32 h) { return ((h >> 16) & 255) | (h & 0xff00) | ((h & 255) << 16); }

struct Mesh {
  std::vector<V3> p, n;
  std::vector<float> a;   // 4 floats per vertex: material-specific coordinates
  std::vector<u32> idx;
  std::vector<u32> tm;    // per triangle: material | tint << 8
  size_t ntri() const { return idx.size() / 3; }
  u32 vert(const V3& P, const V3& N, float a0 = 0, float a1 = 0, float a2 = 0, float a3 = 0) {
    p.push_back(P); n.push_back(N); a.push_back(a0); a.push_back(a1); a.push_back(a2); a.push_back(a3); return (u32)p.size() - 1;
  }
  void tri(u32 i, u32 j, u32 k, int mat, u32 tint) { idx.push_back(i); idx.push_back(j); idx.push_back(k); tm.push_back((u32)mat | (tint << 8)); }
  void quad(u32 i, u32 j, u32 k, u32 l, int mat, u32 tint) { tri(i, j, k, mat, tint); tri(i, k, l, mat, tint); }
  void append(const Mesh& o, const M34& m = M34()) {
    u32 base = (u32)p.size();
    // normals: rotation + uniform-ish scale only, so the direction transform is enough after normalising
    for (size_t i = 0; i < o.p.size(); i++) { p.push_back(m.pt(o.p[i])); n.push_back(norm(m.dir(o.n[i]))); }
    a.insert(a.end(), o.a.begin(), o.a.end());
    for (u32 i : o.idx) idx.push_back(i + base);
    tm.insert(tm.end(), o.tm.begin(), o.tm.end());
  }
  void recomputeNormals(size_t v0 = 0, size_t t0 = 0) {
    for (size_t i = v0; i < n.size(); i++) n[i] = V3(0, 0, 0);
    for (size_t t = t0; t < ntri(); t++) { u32 i = idx[t * 3], j = idx[t * 3 + 1], k = idx[t * 3 + 2]; V3 fn = cross(p[j] - p[i], p[k] - p[i]); n[i] += fn; n[j] += fn; n[k] += fn; }
    for (size_t i = v0; i < n.size(); i++) n[i] = norm(n[i]);
  }
  void retint(size_t t0, int mat, u32 tint) { for (size_t t = t0; t < tm.size(); t++) tm[t] = (u32)mat | (tint << 8); }
};

// ---- box with chamfered edges (normals blend over the chamfer, so it reads as rounded)
static void rbox(Mesh& m, V3 lo, V3 hi, float r, int mat, u32 tint, const M34& xf = M34()) {
  V3 c = (lo + hi) * 0.5f, h = (hi - lo) * 0.5f; r = fminf(r, fminf(h.x, fminf(h.y, h.z)) * 0.49f);
  u32 base = (u32)m.p.size(); u32 id[8][3];
  for (int k = 0; k < 8; k++) {
    V3 s((k & 1) ? 1 : -1, (k & 2) ? 1 : -1, (k & 4) ? 1 : -1);
    for (int ax = 0; ax < 3; ax++) {
      V3 q = c + s * h; V3 nn(ax == 0 ? s.x : 0, ax == 1 ? s.y : 0, ax == 2 ? s.z : 0);
      if (ax != 0) q.x -= s.x * r; if (ax != 1) q.y -= s.y * r; if (ax != 2) q.z -= s.z * r;
      V3 lp = q - c; id[k][ax] = m.vert(xf.pt(q), norm(xf.dir(nn)), lp.x, lp.y, lp.z, 0);
    }
  }
  auto Q = [&](u32 a, u32 b, u32 cc, u32 d) { // orient outward
    V3 fn = cross(m.p[b] - m.p[a], m.p[cc] - m.p[a]); V3 nn = m.n[a] + m.n[b] + m.n[cc] + m.n[d];
    if (dot(fn, nn) < 0) m.quad(a, d, cc, b, mat, tint); else m.quad(a, b, cc, d, mat, tint);
  };
  for (int ax = 0; ax < 3; ax++) {
    int u = (ax + 1) % 3, v = (ax + 2) % 3;
    for (int s = 0; s < 2; s++) { int b0 = s << ax; Q(id[b0][ax], id[b0 | (1 << u)][ax], id[b0 | (1 << u) | (1 << v)][ax], id[b0 | (1 << v)][ax]); } // faces
    for (int a = 0; a < 2; a++) for (int b = 0; b < 2; b++) { int k0 = (a << u) | (b << v), k1 = k0 | (1 << ax); Q(id[k0][u], id[k1][u], id[k1][v], id[k0][v]); } // edges along ax
  }
  for (int k = 0; k < 8; k++) { u32 a = id[k][0], b = id[k][1], cc = id[k][2]; V3 fn = cross(m.p[b] - m.p[a], m.p[cc] - m.p[a]); if (dot(fn, m.n[a] + m.n[b] + m.n[cc]) < 0) m.tri(a, cc, b, mat, tint); else m.tri(a, b, cc, mat, tint); }
  (void)base;
}

// ---- surface of revolution around +Y. prof: (radius, y) pairs bottom to top. aux = (angle 0..1, v 0..1, r, 0)
static void lathe(Mesh& m, const std::vector<std::pair<float, float>>& prof, int segs, int mat, u32 tint, const M34& xf = M34(), bool flip = false) {
  size_t v0 = m.p.size(), t0 = m.ntri(); int np = (int)prof.size();
  for (int i = 0; i < np; i++) for (int s = 0; s <= segs; s++) {
    float a = 2 * PI * s / segs; V3 q(prof[i].first * cosf(a), prof[i].second, prof[i].first * sinf(a));
    m.vert(xf.pt(q), V3(0, 1, 0), (float)s / segs, (float)i / (np - 1), prof[i].first, 0);
  }
  for (int i = 0; i + 1 < np; i++) for (int s = 0; s < segs; s++) {
    u32 a = (u32)v0 + i * (segs + 1) + s, b = a + 1, c = a + segs + 1, d = c + 1;
    if (flip) { m.tri(a, b, d, mat, tint); m.tri(a, d, c, mat, tint); } else { m.tri(a, d, b, mat, tint); m.tri(a, c, d, mat, tint); }
  }
  // normals from the profile (smooth, seam-free)
  for (int i = 0; i < np; i++) {
    int i0 = std::max(i - 1, 0), i1 = std::min(i + 1, np - 1); float dr = prof[i1].first - prof[i0].first, dy = prof[i1].second - prof[i0].second;
    float nl = sqrtf(dr * dr + dy * dy) + 1e-9f; float nr = dy / nl, ny = -dr / nl; if (flip) { nr = -nr; ny = -ny; }
    for (int s = 0; s <= segs; s++) { float a = 2 * PI * s / segs; m.n[v0 + i * (segs + 1) + s] = norm(xf.dir(V3(nr * cosf(a), ny, nr * sinf(a)))); }
  }
  (void)t0;
}

// ---- tube along a polyline with a radius per point. aux = (around 0..1, along 0..1, 0, 0)
static void tube(Mesh& m, const std::vector<V3>& pts, const std::vector<float>& rad, int sides, int mat, u32 tint, bool capEnd = true) {
  int np = (int)pts.size(); if (np < 2) return; u32 v0 = (u32)m.p.size();
  V3 T = norm(pts[1] - pts[0]); V3 N = norm(cross(fabsf(T.y) < 0.9f ? V3(0, 1, 0) : V3(1, 0, 0), T)); V3 B = cross(T, N);
  for (int i = 0; i < np; i++) {
    V3 T2 = norm(pts[std::min(i + 1, np - 1)] - pts[std::max(i - 1, 0)]);
    V3 ax = cross(T, T2); float s = len(ax);
    if (s > 1e-6f) { M34 R = M34::rot(ax, asinf(fminf(s, 1.0f))); N = norm(R.dir(N)); }
    T = T2; N = norm(N - T * dot(N, T)); B = cross(T, N);
    for (int k = 0; k < sides; k++) { float a = 2 * PI * k / sides; V3 d = N * cosf(a) + B * sinf(a); m.vert(pts[i] + d * rad[i], d, (float)k / sides, (float)i / (np - 1), 0, 0); }
  }
  for (int i = 0; i + 1 < np; i++) for (int k = 0; k < sides; k++) { u32 a = v0 + i * sides + k, b = v0 + i * sides + (k + 1) % sides, c = a + sides, d = b + sides; m.tri(a, b, d, mat, tint); m.tri(a, d, c, mat, tint); }
  if (capEnd) for (int e = 0; e < 2; e++) {
    int i = e ? np - 1 : 0; V3 nn = norm(e ? pts[np - 1] - pts[np - 2] : pts[0] - pts[1]); u32 c = m.vert(pts[i] + nn * (rad[i] * 0.3f), nn, 0, (float)e, 0, 0);
    for (int k = 0; k < sides; k++) { u32 a = v0 + i * sides + k, b = v0 + i * sides + (k + 1) % sides; if (e) m.tri(a, b, c, mat, tint); else m.tri(b, a, c, mat, tint); }
  }
}

// ---- ellipsoid (lat-long). aux = (u, v, 0, 0)
static void ellipsoid(Mesh& m, V3 c, V3 r, int su, int sv, int mat, u32 tint, const M34& xf = M34()) {
  u32 v0 = (u32)m.p.size();
  for (int j = 0; j <= sv; j++) for (int i = 0; i <= su; i++) {
    float th = PI * j / sv, ph = 2 * PI * i / su; V3 d(sinf(th) * cosf(ph), cosf(th), sinf(th) * sinf(ph));
    m.vert(xf.pt(c + d * r), norm(xf.dir(V3(d.x / r.x, d.y / r.y, d.z / r.z))), (float)i / su, (float)j / sv, 0, 0);
  }
  for (int j = 0; j < sv; j++) for (int i = 0; i < su; i++) { u32 a = v0 + j * (su + 1) + i, b = a + 1, c2 = a + su + 1, d = c2 + 1; m.tri(a, b, d, mat, tint); m.tri(a, d, c2, mat, tint); }
}

// ---- a blade or leaf: a strip along a spine with a width profile, optional fold (V shape) and cross segments.
// spine(u) gives the centre line, side(u) the across direction, width(u) half-width. aux = (across -1..1, along 0..1, seed, 0)
static void leafStrip(Mesh& m, int nu, int nv, const std::function<V3(float)>& spine, const std::function<V3(float)>& side,
                      const std::function<float(float)>& halfw, float fold, float seed, int mat, u32 tint) {
  u32 v0 = (u32)m.p.size(); size_t t0 = m.ntri();
  for (int i = 0; i <= nu; i++) {
    float u = (float)i / nu; V3 c = spine(u), s = norm(side(u)); V3 t = norm(spine(fminf(u + 0.01f, 1)) - spine(fmaxf(u - 0.01f, 0))); V3 up = norm(cross(s, t));
    float w = halfw(u);
    for (int j = 0; j <= nv; j++) { float v = (float)j / nv * 2 - 1; V3 q = c + s * (v * w) + up * (fabsf(v) * w * fold); m.vert(q, up, v, u, seed, 0); }
  }
  for (int i = 0; i < nu; i++) for (int j = 0; j < nv; j++) { u32 a = v0 + i * (nv + 1) + j, b = a + 1, c = a + nv + 1, d = c + 1; m.tri(a, b, d, mat, tint); m.tri(a, d, c, mat, tint); }
  m.recomputeNormals(v0, t0);
}

// ---- flat quad (two triangles) with aux = local uv in metres
static void quadP(Mesh& m, V3 o, V3 ex, V3 ey, int mat, u32 tint) {
  V3 nn = norm(cross(ex, ey)); float lx = len(ex), ly = len(ey);
  u32 a = m.vert(o, nn, 0, 0), b = m.vert(o + ex, nn, lx, 0), c = m.vert(o + ex + ey, nn, lx, ly), d = m.vert(o + ey, nn, 0, ly);
  m.quad(a, b, c, d, mat, tint);
}

// ---- signed distance helpers and a surface-nets mesher (no tables)
static inline float smin(float a, float b, float k) { float h = fmaxf(k - fabsf(a - b), 0.0f) / k; return fminf(a, b) - h * h * k * 0.25f; }
static inline float sdCapsule(V3 p, V3 a, V3 b, float ra, float rb) {
  V3 pa = p - a, ba = b - a; float h = clampf(dot(pa, ba) / dot(ba, ba), 0, 1); return len(pa - ba * h) - lerpf(ra, rb, h);
}
static inline float sdEllipsoid(V3 p, V3 c, V3 r) { V3 q = p - c; float k0 = len(V3(q.x / r.x, q.y / r.y, q.z / r.z)), k1 = len(V3(q.x / (r.x * r.x), q.y / (r.y * r.y), q.z / (r.z * r.z))); return k1 > 1e-12f ? k0 * (k0 - 1) / k1 : -fminf(r.x, fminf(r.y, r.z)); }
static inline float sdBoxR(V3 p, V3 c, V3 h, float r) { V3 q(fabsf(p.x - c.x) - h.x + r, fabsf(p.y - c.y) - h.y + r, fabsf(p.z - c.z) - h.z + r); return len(vmax(q, V3(0))) + fminf(fmaxf(q.x, fmaxf(q.y, q.z)), 0.0f) - r; }

typedef std::function<float(V3)> SDF;
static V3 sdfGrad(const SDF& f, V3 p, float e) { return norm(V3(f(p + V3(e, 0, 0)) - f(p - V3(e, 0, 0)), f(p + V3(0, e, 0)) - f(p - V3(0, e, 0)), f(p + V3(0, 0, e)) - f(p - V3(0, 0, e)))); }
static void surfaceNets(Mesh& m, const SDF& f, V3 lo, V3 hi, float cell, int mat, u32 tint) {
  int nx = (int)ceilf((hi.x - lo.x) / cell) + 1, ny = (int)ceilf((hi.y - lo.y) / cell) + 1, nz = (int)ceilf((hi.z - lo.z) / cell) + 1;
  std::vector<float> d((size_t)nx * ny * nz); float* dp = d.data();
  dispatch_apply(nz, dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^(size_t z) {
    for (int y = 0; y < ny; y++) for (int x = 0; x < nx; x++) dp[x + (size_t)nx * (y + (size_t)ny * z)] = f(lo + V3(x * cell, y * cell, (float)z * cell));
  });
  auto D = [&](int x, int y, int z) { return d[x + (size_t)nx * (y + (size_t)ny * z)]; };
  std::vector<int> vid((size_t)nx * ny * nz, -1); u32 v0 = (u32)m.p.size();
  for (int z = 0; z + 1 < nz; z++) for (int y = 0; y + 1 < ny; y++) for (int x = 0; x + 1 < nx; x++) {
    float c[8]; int in = 0; for (int k = 0; k < 8; k++) { c[k] = D(x + (k & 1), y + ((k >> 1) & 1), z + ((k >> 2) & 1)); if (c[k] < 0) in++; }
    if (in == 0 || in == 8) continue;
    V3 s(0, 0, 0); int cnt = 0;
    static const int E[12][2] = {{0, 1}, {2, 3}, {4, 5}, {6, 7}, {0, 2}, {1, 3}, {4, 6}, {5, 7}, {0, 4}, {1, 5}, {2, 6}, {3, 7}};
    for (int e = 0; e < 12; e++) { int a = E[e][0], b = E[e][1]; if ((c[a] < 0) == (c[b] < 0)) continue; float t = c[a] / (c[a] - c[b]);
      V3 pa((float)(a & 1), (float)((a >> 1) & 1), (float)((a >> 2) & 1)), pb((float)(b & 1), (float)((b >> 1) & 1), (float)((b >> 2) & 1)); s += lerp(pa, pb, t); cnt++; }
    V3 q = lo + (V3((float)x, (float)y, (float)z) + s / (float)cnt) * cell;
    vid[x + (size_t)nx * (y + (size_t)ny * z)] = (int)m.vert(q, V3(0, 1, 0), 0, 0, 0, 0);
  }
  auto VID = [&](int x, int y, int z) { return vid[x + (size_t)nx * (y + (size_t)ny * z)]; };
  for (int z = 1; z + 1 < nz; z++) for (int y = 1; y + 1 < ny; y++) for (int x = 1; x + 1 < nx; x++) {
    float d0 = D(x, y, z);
    for (int ax = 0; ax < 3; ax++) {
      int ex = x + (ax == 0), ey = y + (ax == 1), ez = z + (ax == 2); float d1 = D(ex, ey, ez); if ((d0 < 0) == (d1 < 0)) continue;
      int u = (ax + 1) % 3, v = (ax + 2) % 3; int o[3] = {x, y, z}; int q[4];
      for (int k = 0; k < 4; k++) { int c2[3] = {o[0], o[1], o[2]}; if (k == 1 || k == 2) c2[u]--; if (k >= 2) c2[v]--; q[k] = VID(c2[0], c2[1], c2[2]); }
      if (q[0] < 0 || q[1] < 0 || q[2] < 0 || q[3] < 0) continue;
      if (d0 < 0) m.quad(q[0], q[1], q[2], q[3], mat, tint); else m.quad(q[0], q[3], q[2], q[1], mat, tint);
    }
  }
  // project onto the surface (two Newton steps) and take analytic normals
  size_t nvn = m.p.size() - v0; V3* pp = m.p.data() + v0; V3* nn = m.n.data() + v0; const SDF* fp = &f;
  dispatch_apply(nvn, dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^(size_t i) {
    for (int it = 0; it < 2; it++) { V3 g = sdfGrad(*fp, pp[i], cell * 0.25f); pp[i] -= g * (*fp)(pp[i]); }
    nn[i] = sdfGrad(*fp, pp[i], cell * 0.25f);
  });
}
// refine triangles (from t0 on) whose centre is within radius of c: 1-to-4 split, new points projected onto the SDF.
// Edges shared with unrefined triangles keep their midpoints on the old edge, so no gaps open.
static void refineNear(Mesh& m, size_t t0, const SDF& f, V3 c, float radius, float eps) {
  size_t nt = m.ntri(); std::vector<char> sel(nt, 0);
  for (size_t t = t0; t < nt; t++) { V3 cc = (m.p[m.idx[t * 3]] + m.p[m.idx[t * 3 + 1]] + m.p[m.idx[t * 3 + 2]]) / 3.0f; sel[t] = len(cc - c) < radius; }
  std::unordered_map<uint64_t, int> cnt;
  auto key = [](u32 a, u32 b) { if (a > b) std::swap(a, b); return ((uint64_t)a << 32) | b; };
  for (size_t t = t0; t < nt; t++) for (int e = 0; e < 3; e++) { uint64_t k = key(m.idx[t * 3 + e], m.idx[t * 3 + (e + 1) % 3]); cnt[k] += sel[t] ? 1 : 1000; }
  std::unordered_map<uint64_t, u32> mid;
  auto M = [&](u32 a, u32 b) { uint64_t k = key(a, b); auto it = mid.find(k); if (it != mid.end()) return it->second;
    V3 q = (m.p[a] + m.p[b]) * 0.5f; V3 nn = norm(m.n[a] + m.n[b]);
    if (cnt[k] < 1000) { for (int i = 0; i < 2; i++) { V3 g = sdfGrad(f, q, eps); q -= g * f(q); } nn = sdfGrad(f, q, eps); }
    u32 id = m.vert(q, nn, 0, 0, 0, 0); mid[k] = id; return id; };
  for (size_t t = t0; t < nt; t++) if (sel[t]) {
    u32 a = m.idx[t * 3], b = m.idx[t * 3 + 1], c2 = m.idx[t * 3 + 2]; u32 tmv = m.tm[t];
    u32 ab = M(a, b), bc = M(b, c2), ca = M(c2, a);
    m.idx[t * 3] = ab; m.idx[t * 3 + 1] = bc; m.idx[t * 3 + 2] = ca;
    m.idx.insert(m.idx.end(), {a, ab, ca, ab, b, bc, ca, bc, c2}); m.tm.push_back(tmv); m.tm.push_back(tmv); m.tm.push_back(tmv);
  }
}
