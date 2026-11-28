// base.h: small math kit for the film engine (vectors, rotations, hashing, noise, splines, springs).
#pragma once
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
#include <string>
#include <algorithm>
#include <functional>

typedef uint32_t u32;
static const float PI = 3.14159265358979f;
static inline float rad(float d) { return d * PI / 180.0f; }
static inline float clampf(float x, float a, float b) { return x < a ? a : (x > b ? b : x); }
static inline float lerpf(float a, float b, float t) { return a + (b - a) * t; }
static inline float sstep(float a, float b, float x) { float t = clampf((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); }
static inline float sqr(float x) { return x * x; }

struct V3 {
  float x, y, z;
  V3() : x(0), y(0), z(0) {}
  V3(float a, float b, float c) : x(a), y(b), z(c) {}
  explicit V3(float a) : x(a), y(a), z(a) {}
  V3 operator+(const V3& o) const { return V3(x + o.x, y + o.y, z + o.z); }
  V3 operator-(const V3& o) const { return V3(x - o.x, y - o.y, z - o.z); }
  V3 operator*(float s) const { return V3(x * s, y * s, z * s); }
  V3 operator*(const V3& o) const { return V3(x * o.x, y * o.y, z * o.z); }
  V3 operator/(float s) const { return V3(x / s, y / s, z / s); }
  V3 operator-() const { return V3(-x, -y, -z); }
  V3& operator+=(const V3& o) { x += o.x; y += o.y; z += o.z; return *this; }
  V3& operator-=(const V3& o) { x -= o.x; y -= o.y; z -= o.z; return *this; }
  V3& operator*=(float s) { x *= s; y *= s; z *= s; return *this; }
};
static inline float dot(const V3& a, const V3& b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
static inline V3 cross(const V3& a, const V3& b) { return V3(a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x); }
static inline float len(const V3& a) { return sqrtf(dot(a, a)); }
static inline V3 norm(const V3& a) { float l = len(a); return l > 1e-20f ? a / l : V3(0, 1, 0); }
static inline V3 lerp(const V3& a, const V3& b, float t) { return a + (b - a) * t; }
static inline V3 vmin(const V3& a, const V3& b) { return V3(fminf(a.x, b.x), fminf(a.y, b.y), fminf(a.z, b.z)); }
static inline V3 vmax(const V3& a, const V3& b) { return V3(fmaxf(a.x, b.x), fmaxf(a.y, b.y), fmaxf(a.z, b.z)); }

// 3x4 affine transform: p' = R p + t, R row-major
struct M34 {
  float r[9]; V3 t;
  M34() { r[0] = r[4] = r[8] = 1; r[1] = r[2] = r[3] = r[5] = r[6] = r[7] = 0; }
  V3 dir(const V3& v) const { return V3(r[0] * v.x + r[1] * v.y + r[2] * v.z, r[3] * v.x + r[4] * v.y + r[5] * v.z, r[6] * v.x + r[7] * v.y + r[8] * v.z); }
  V3 pt(const V3& v) const { return dir(v) + t; }
  M34 operator*(const M34& o) const {
    M34 m;
    for (int i = 0; i < 3; i++) for (int j = 0; j < 3; j++) m.r[i * 3 + j] = r[i * 3] * o.r[j] + r[i * 3 + 1] * o.r[3 + j] + r[i * 3 + 2] * o.r[6 + j];
    m.t = pt(o.t); return m;
  }
  static M34 trans(const V3& t) { M34 m; m.t = t; return m; }
  static M34 scale(const V3& s) { M34 m; m.r[0] = s.x; m.r[4] = s.y; m.r[8] = s.z; return m; }
  static M34 scale(float s) { return scale(V3(s)); }
  static M34 axes(const V3& X, const V3& Y, const V3& Z) { // columns
    M34 m; m.r[0] = X.x; m.r[3] = X.y; m.r[6] = X.z; m.r[1] = Y.x; m.r[4] = Y.y; m.r[7] = Y.z; m.r[2] = Z.x; m.r[5] = Z.y; m.r[8] = Z.z; return m;
  }
  static M34 rot(const V3& axis, float a) {
    V3 k = norm(axis); float c = cosf(a), s = sinf(a), C = 1 - c; M34 m;
    m.r[0] = c + k.x * k.x * C; m.r[1] = k.x * k.y * C - k.z * s; m.r[2] = k.x * k.z * C + k.y * s;
    m.r[3] = k.y * k.x * C + k.z * s; m.r[4] = c + k.y * k.y * C; m.r[5] = k.y * k.z * C - k.x * s;
    m.r[6] = k.z * k.x * C - k.y * s; m.r[7] = k.z * k.y * C + k.x * s; m.r[8] = c + k.z * k.z * C; return m;
  }
  static M34 rotY(float a) { return rot(V3(0, 1, 0), a); }
  static M34 rotX(float a) { return rot(V3(1, 0, 0), a); }
  static M34 rotZ(float a) { return rot(V3(0, 0, 1), a); }
  static M34 about(const V3& pivot, const M34& R) { return trans(pivot) * R * trans(-pivot); }
};

// ---- hashing and noise
static inline u32 pcg(u32 v) { u32 s = v * 747796405u + 2891336453u; u32 w = ((s >> ((s >> 28u) + 4u)) ^ s) * 277803737u; return (w >> 22u) ^ w; }
struct Rng {
  u32 s;
  explicit Rng(u32 seed = 1) : s(pcg(seed + 0x9e3779b9u)) {}
  u32 next() { s = pcg(s); return s; }
  float f() { return (next() >> 8) * (1.0f / 16777216.0f); }
  float r(float a, float b) { return a + (b - a) * f(); }
  float g() { float u = fmaxf(f(), 1e-7f), v = f(); return sqrtf(-2 * logf(u)) * cosf(2 * PI * v); }
  int i(int n) { return (int)(next() % (u32)n); }
};
static inline float hash1(int x, int y, int z = 0) { return (pcg((u32)x * 73856093u ^ pcg((u32)y * 19349663u ^ pcg((u32)z * 83492791u + 11u))) >> 8) * (1.0f / 16777216.0f); }
static inline float vnoise(float x, float y, float z = 0) {
  int xi = (int)floorf(x), yi = (int)floorf(y), zi = (int)floorf(z); float fx = x - xi, fy = y - yi, fz = z - zi;
  fx = fx * fx * (3 - 2 * fx); fy = fy * fy * (3 - 2 * fy); fz = fz * fz * (3 - 2 * fz);
  float c[2];
  for (int k = 0; k < 2; k++) {
    float a = lerpf(hash1(xi, yi, zi + k), hash1(xi + 1, yi, zi + k), fx), b = lerpf(hash1(xi, yi + 1, zi + k), hash1(xi + 1, yi + 1, zi + k), fx);
    c[k] = lerpf(a, b, fy);
  }
  return lerpf(c[0], c[1], fz);
}
static inline float fbm(float x, float y, float z = 0, int oct = 4) { float s = 0, a = 0.5f; for (int i = 0; i < oct; i++) { s += a * vnoise(x, y, z); x = x * 2.03f + 17.1f; y = y * 2.03f + 5.3f; z = z * 2.03f + 9.7f; a *= 0.5f; } return s; }
// smooth 1D noise in [-1,1], used for hand shake, wobble
static inline float snoise1(float t, int seed) { int i = (int)floorf(t); float f = t - i; f = f * f * (3 - 2 * f); return lerpf(hash1(i, seed), hash1(i + 1, seed), f) * 2 - 1; }

// ---- monotone cubic (PCHIP) through time keys
struct Curve {
  std::vector<float> t, v, m;
  void add(float tt, float vv) { t.push_back(tt); v.push_back(vv); }
  void finish() {
    size_t n = t.size(); m.assign(n, 0); if (n < 2) return;
    std::vector<float> d(n - 1); for (size_t i = 0; i + 1 < n; i++) d[i] = (v[i + 1] - v[i]) / (t[i + 1] - t[i]);
    for (size_t i = 1; i + 1 < n; i++) { if (d[i - 1] * d[i] <= 0) m[i] = 0; else { float w1 = 2 * (t[i + 1] - t[i]) + (t[i] - t[i - 1]), w2 = (t[i + 1] - t[i]) + 2 * (t[i] - t[i - 1]); m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i]); } }
    m[0] = 0; m[n - 1] = 0;
  }
  float at(float x) const {
    size_t n = t.size(); if (x <= t[0]) return v[0]; if (x >= t[n - 1]) return v[n - 1];
    size_t i = 0; while (i + 2 < n && t[i + 1] < x) i++;
    float h = t[i + 1] - t[i], s = (x - t[i]) / h, s2 = s * s, s3 = s2 * s;
    return (2 * s3 - 3 * s2 + 1) * v[i] + (s3 - 2 * s2 + s) * h * m[i] + (-2 * s3 + 3 * s2) * v[i + 1] + (s3 - s2) * h * m[i + 1];
  }
};
// Catmull-Rom through points (uniform), u in [0, n-1]
static inline V3 catmull(const std::vector<V3>& p, float u) {
  int n = (int)p.size(); u = clampf(u, 0, n - 1.0001f); int i = (int)u; float s = u - i;
  V3 p0 = p[std::max(i - 1, 0)], p1 = p[i], p2 = p[std::min(i + 1, n - 1)], p3 = p[std::min(i + 2, n - 1)];
  return ((p1 * 2) + (p2 - p0) * s + (p0 * 2 - p1 * 5 + p2 * 4 - p3) * (s * s) + (p1 * 3 - p0 - p2 * 3 + p3) * (s * s * s)) * 0.5f;
}
// critically-dampable second order spring
struct Spring {
  float x = 0, v = 0;
  void step(float target, float freq, float damp, float dt) { float w = 2 * PI * freq; float a = w * w * (target - x) - 2 * damp * w * v; v += a * dt; x += v * dt; }
};
struct Spring3 {
  V3 x, v;
  void step(const V3& target, float freq, float damp, float dt) { float w = 2 * PI * freq; V3 a = (target - x) * (w * w) - v * (2 * damp * w); v += a * dt; x += v * dt; }
};
