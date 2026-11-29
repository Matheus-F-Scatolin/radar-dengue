// render.metal: the film's path tracer, one Metal compute kernel using hardware ray tracing.
// Compiled at run time by main.mm. Material ids match mesh.h.
#include <metal_stdlib>
#include <metal_raytracing>
using namespace metal;
using namespace raytracing;

#define PI 3.14159265358979f
#define EPS 2e-5f
static float3 lightTint(float k) { return k < 0.5f ? float3(0.90f, 1.0f, 0.90f) : (k < 1.5f ? float3(0.78f, 0.92f, 1.0f) : float3(1.0f, 0.90f, 0.66f)); }
enum {
  M_DIFF = 0, M_GRASS, M_LEAF, M_SOIL, M_CONCRETE, M_WALL, M_RUBBER, M_WATER, M_MOSQ, M_WING, M_LARVA, M_TERRA,
  M_CLOTH, M_PLASTIC, M_SKIN, M_HAIR, M_TILE, M_CHINELO, M_METAL, M_ROOF, M_WOOD, M_CEIL, M_LIGHT, M_HWALL,
  M_TBAR, M_BAG, M_TUBE, M_CHROME, M_GLASS, M_SIGN, M_STEM, M_FOLIAGE, M_HFLOOR, M_SEDIMENT, M_TANK, M_FLOWER
};

struct Uni {
  float4 camP0, camP1, camR0, camR1, camU0, camU1, camF0, camF1;
  float4 lens;      // x: tan(hfov/4) (stereographic), y: aperture radius (m), z: focus distance (m), w: height/width
  float4 lens2;     // x: aperture x squeeze, y: unused, z: unused, w: unused
  float4 sunDir;    // xyz towards the sun, w: cos of the disc half angle
  float4 sunCol;    // rgb: irradiance on a surface facing the sun
  float4 misc;      // x: time (s), y: indirect clamp, z: scene (0 yard, 1 hospital), w: sky scale
  float4 water;     // x: tyre centre x, y: water level, z: tyre centre z, w: water radius
  float4 mosq;      // x: blood 0..1, y: skin flush 0..1, z: bite point radius, w: unused
  float4 bite;      // xyz: bite point on the skin (world), w: unused
  float4 dimple[8]; // xy: contact point x,z on the water, z: depth (m), w: radius (m)
  float4 ring[6];   // xy: centre x,z, z: start time, w: amplitude (m)
  float4 light[16]; // hospital ceiling lights: x, z centre, z: radiance, w: unused
  float4 hosp;      // x: ceiling height y, y: light half size x, z: light half size z, w: corridor centre x
  float4 pool;      // x: 1 in the pool shots, yzw: light the green water scatters back
  float4 pool2;     // the water rectangle: x0, x1, z0, z1
  float4 pool3;     // xy: where the larvae hang (x, z)
  uint4 counts;     // x: seed, y: number of lights, z: samples this pass, w: number of time phases
  uint4 dims;       // x: width, y: height, z: debug mode, w: max diffuse bounces
};
struct Inst { float4 r0, r1, r2; uint4 meta; }; // rows of object->world; meta.x first triangle, meta.y seed, meta.z flags

struct Ctx {
  instance_acceleration_structure tlas;
  const device uint* idx;
  const device packed_float3* pos;
  const device packed_float3* nrm;
  const device float4* aux;
  const device uint* tm;
  const device Inst* inst;
};

// ---------------------------------------------------------------- random and noise
static uint pcg(uint v) { uint s = v * 747796405u + 2891336453u; uint w = ((s >> ((s >> 28u) + 4u)) ^ s) * 277803737u; return (w >> 22u) ^ w; }
static float rnd(thread uint& s) { s = pcg(s); return float(s >> 8) * (1.0f / 16777216.0f); }
static float hashi(int3 c) { return float(pcg(uint(c.x) * 73856093u ^ pcg(uint(c.y) * 19349663u ^ pcg(uint(c.z) * 83492791u + 11u))) >> 8) * (1.0f / 16777216.0f); }
static float3 hash3(int3 c) { uint h = pcg(uint(c.x) * 73856093u ^ pcg(uint(c.y) * 19349663u ^ pcg(uint(c.z) * 83492791u + 7u))); uint h2 = pcg(h), h3 = pcg(h2); return float3(float(h >> 8), float(h2 >> 8), float(h3 >> 8)) * (1.0f / 16777216.0f); }
static float vnoise(float3 p) {
  float3 fl = floor(p); int3 i = int3(fl); float3 f = p - fl; f = f * f * (3.0f - 2.0f * f);
  float a = mix(hashi(i), hashi(i + int3(1, 0, 0)), f.x), b = mix(hashi(i + int3(0, 1, 0)), hashi(i + int3(1, 1, 0)), f.x);
  float c = mix(hashi(i + int3(0, 0, 1)), hashi(i + int3(1, 0, 1)), f.x), d = mix(hashi(i + int3(0, 1, 1)), hashi(i + int3(1, 1, 1)), f.x);
  return mix(mix(a, b, f.y), mix(c, d, f.y), f.z);
}
static float fbm(float3 p, int oct) { float a = 0.5f, s = 0; for (int i = 0; i < oct; i++) { s += a * vnoise(p); p = p * 2.03f + float3(17.1f, 3.3f, 9.7f); a *= 0.5f; } return s; }
// cellular noise: x = distance to nearest feature point, y = second nearest, z = cell id hash
static float3 worley(float3 p) {
  float3 fl = floor(p); int3 ip = int3(fl); float d1 = 9, d2 = 9, id = 0;
  for (int z = -1; z <= 1; z++) for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) {
    int3 c = ip + int3(x, y, z); float3 q = float3(c) + hash3(c); float d = length(q - p);
    if (d < d1) { d2 = d1; d1 = d; id = hashi(c + int3(31, 17, 5)); } else if (d < d2) d2 = d;
  }
  return float3(d1, d2, id);
}
static float3 worley2(float2 p2) { // 2D variant, cheaper
  float2 fl = floor(p2); int2 ip = int2(fl); float d1 = 9, d2 = 9, id = 0;
  for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) {
    int3 c = int3(ip.x + x, ip.y + y, 3); float3 h = hash3(c); float2 q = float2(c.xy) + h.xy; float d = length(q - p2);
    if (d < d1) { d2 = d1; d1 = d; id = h.z; } else if (d < d2) d2 = d;
  }
  return float3(d1, d2, id);
}
static float lum(float3 c) { return dot(c, float3(0.2126f, 0.7152f, 0.0722f)); }
static float3 srgb(uint c) { float3 v = float3(float(c & 255u), float((c >> 8) & 255u), float((c >> 16) & 255u)) * (1.0f / 255.0f); return pow(v, float3(2.2f)); }
static void basis(float3 n, thread float3& t, thread float3& b) {
  float s = n.z >= 0 ? 1.0f : -1.0f; float a = -1.0f / (s + n.z); float c = n.x * n.y * a;
  t = float3(1.0f + s * n.x * n.x * a, s * c, -s * n.x); b = float3(c, s + n.y * n.y * a, -n.y);
}
static float3 cosDir(float3 n, thread uint& seed) {
  float u1 = rnd(seed), u2 = rnd(seed); float r = sqrt(u1), ph = 2.0f * PI * u2; float3 t, b; basis(n, t, b);
  return normalize(t * (r * cos(ph)) + b * (r * sin(ph)) + n * sqrt(max(0.0f, 1.0f - u1)));
}

// ---------------------------------------------------------------- sky
static float3 sky(float3 d, constant Uni& U, bool withSun) {
  if (U.misc.z > 0.5f) return float3(0);
  float3 s = U.sunDir.xyz; float cs = dot(d, s); float h = max(d.y, 0.0f);
  // hot hazy afternoon: pale near the horizon, deep above, a warm glow around the sun
  float3 c = mix(float3(0.78f, 0.84f, 0.90f), float3(0.16f, 0.34f, 0.78f), pow(h, 0.45f));
  c += float3(1.0f, 0.80f, 0.55f) * (0.9f * pow(max(cs, 0.0f), 40.0f) + 0.22f * pow(max(cs, 0.0f), 6.0f));
  if (d.y > 0.004f) {
    float2 uv = d.xz / (d.y + 0.10f); uv += U.misc.x * float2(0.004f, 0.0015f);
    float cl = fbm(float3(uv.x * 0.8f, uv.y * 0.8f, 3.7f), 5);
    float cov = smoothstep(0.50f, 0.70f, cl) * smoothstep(0.004f, 0.10f, d.y);
    float thick = smoothstep(0.55f, 0.85f, cl);
    float3 cc = mix(float3(1.25f, 1.20f, 1.12f), float3(0.62f, 0.66f, 0.74f), thick * 0.75f) * (1.0f + 1.6f * pow(max(cs, 0.0f), 4.0f));
    c = mix(c, cc, cov * 0.9f);
  } else {
    c = mix(c, float3(0.30f, 0.29f, 0.26f), smoothstep(0.0f, -0.06f, d.y));
  }
  c *= U.misc.w;
  if (withSun && cs > U.sunDir.w) c += U.sunCol.xyz * (1.0f / (2.0f * PI * (1.0f - U.sunDir.w))) * 0.25f; // clamped disc (sensor would clip anyway)
  return c;
}

// ---------------------------------------------------------------- tracing
struct Hit { bool ok; float t; uint prim; uint inst; float2 bc; };
static Hit traceWorld(thread Ctx& C, float3 o, float3 d, float tmin, float tmax, uint mask) {
  intersector<triangle_data, instancing> isect;
  isect.assume_geometry_type(geometry_type::triangle);
  isect.force_opacity(forced_opacity::opaque);
  ray r; r.origin = o; r.direction = d; r.min_distance = tmin; r.max_distance = tmax;
  intersection_result<triangle_data, instancing> h = isect.intersect(r, C.tlas, mask);
  Hit o2; o2.ok = h.type != intersection_type::none; o2.t = h.distance; o2.prim = h.primitive_id; o2.inst = h.instance_id; o2.bc = h.triangle_barycentric_coord;
  return o2;
}

// ---------------------------------------------------------------- water surface height (metres) around the tyre
static float waterH(float2 q, constant Uni& U) {
  float t = U.misc.x; float h = 0;
  h += 0.00010f * sin(dot(q, float2(310.0f, 120.0f)) - t * 5.0f) + 0.00007f * sin(dot(q, float2(-140.0f, 420.0f)) - t * 6.3f);
  h += 0.00012f * (vnoise(float3(q * 90.0f, t * 0.8f)) - 0.5f);
  if (U.pool.x > 1.0f) h *= 1.0f + 0.8f * (U.pool.x - 1.0f); // seen from a few centimetres, the pool's skin is livelier
  for (int i = 0; i < 6; i++) { // event rings (larvae touching the surface, the take-off)
    float4 r = U.ring[i]; float age = t - r.z; if (age < 0.0f || age > 4.0f || r.w == 0.0f) continue;
    float d = length(q - r.xy); float front = 0.03f + age * 0.22f; float x = (d - front) * 260.0f;
    h += r.w * exp(-age * 1.3f) * cos(x) * exp(-x * x * 0.04f) * (0.035f / (0.035f + d));
  }
  for (int i = 0; i < 8; i++) { // meniscus dimples under the mosquito's feet
    float4 dm = U.dimple[i]; if (dm.z == 0.0f) continue; float d = length(q - dm.xy) / dm.w; h -= dm.z * exp(-d * d);
  }
  return h;
}
static float3 waterN(float3 p, constant Uni& U) {
  float2 q = p.xz; float e = 0.00025f;
  float hx = waterH(q + float2(e, 0), U) - waterH(q - float2(e, 0), U), hz = waterH(q + float2(0, e), U) - waterH(q - float2(0, e), U);
  return normalize(float3(-hx / (2.0f * e), 1.0f, -hz / (2.0f * e)));
}

// ---------------------------------------------------------------- surfaces
struct Surf {
  float3 p, n, ng, po;   // world position, shading normal (facing the viewer), geometric normal (facing the viewer), object-space position
  float3 alb, trans, emis; float f0, rough; uint mat; uint seed; float4 aux; bool thin;
};
static float bumpSkin(float3 q) { // q in mm: fine glyphic relief, two families of shallow furrows crossing, broken up by small cells
  float a = abs(fract(dot(q, float3(3.1f, 1.9f, 2.3f)) + 0.6f * vnoise(q * 1.3f)) - 0.5f) * 2.0f;
  float b = abs(fract(dot(q, float3(-2.2f, 2.9f, 1.7f)) + 0.6f * vnoise(q * 1.1f + 5.0f)) - 0.5f) * 2.0f;
  float3 w = worley(q * 4.2f); float cells = smoothstep(0.0f, 0.35f, w.y - w.x);
  return 0.45f * smoothstep(0.0f, 0.5f, min(a, b)) + 0.35f * cells + 0.20f * vnoise(q * 14.0f);
}
static float crack(float2 q, float scale) { float3 w = worley2(q * scale); return smoothstep(0.0f, 0.045f, w.y - w.x); }

static Surf getSurf(thread Ctx& C, Hit h, float3 o, float3 d, constant Uni& U) {
  Surf x; Inst I = C.inst[h.inst]; uint t = I.meta.x + h.prim;
  uint i0 = C.idx[t * 3], i1 = C.idx[t * 3 + 1], i2 = C.idx[t * 3 + 2];
  float b1 = h.bc.x, b2 = h.bc.y, b0 = 1.0f - b1 - b2;
  float3 p0 = C.pos[i0], p1 = C.pos[i1], p2 = C.pos[i2];
  float3 po = p0 * b0 + p1 * b1 + p2 * b2;
  float3 no = normalize(float3(C.nrm[i0]) * b0 + float3(C.nrm[i1]) * b1 + float3(C.nrm[i2]) * b2);
  float3 ngo = cross(p1 - p0, p2 - p0);
  float3x3 R = float3x3(float3(I.r0.x, I.r1.x, I.r2.x), float3(I.r0.y, I.r1.y, I.r2.y), float3(I.r0.z, I.r1.z, I.r2.z));
  x.po = po; x.p = o + d * h.t;
  float3 n = normalize(R * no), ng = normalize(R * ngo);
  if (dot(ng, n) < 0.0f) ng = -ng;
  x.aux = C.aux[i0] * b0 + C.aux[i1] * b1 + C.aux[i2] * b2;
  uint tmv = C.tm[t]; x.mat = tmv & 255u; float3 tint = srgb(tmv >> 8); x.seed = I.meta.y;
  bool back = dot(ng, d) > 0.0f;
  x.alb = tint; x.trans = float3(0); x.emis = float3(0); x.f0 = 0.04f; x.rough = 0.6f; x.thin = false;
  float3 pw = x.p; if (U.misc.z > 0.5f) pw.x -= 200.0f;
  float bumpAmt = 0; float3 bumpG = float3(0);   // gradient of a height field in world space (per metre), applied below
  switch (x.mat) {
    case M_GRASS: {
      float v = x.aux.y, a = x.aux.x; float sd = hashi(int3(int(x.seed), 3, 1));
      float3 c = tint * mix(0.55f, 1.15f, smoothstep(0.0f, 0.7f, v));
      c = mix(c, c * float3(1.25f, 1.05f, 0.55f), smoothstep(0.75f, 1.0f, v) * (0.3f + 0.7f * sd)); // sun-bleached tips
      c *= 1.0f - 0.25f * smoothstep(0.25f, 0.0f, abs(a));                                         // midrib
      x.alb = c * 0.8f; x.trans = c * float3(0.8f, 1.0f, 0.4f) * 0.7f; x.rough = 0.38f; x.f0 = 0.045f; x.thin = true;
    } break;
    case M_LEAF: case M_FLOWER: {
      float a = x.aux.x, v = x.aux.y; float veins = abs(fract(v * 46.0f + abs(a) * 5.0f + x.aux.z) - 0.5f) * 2.0f;
      float3 c = tint * (0.80f + 0.25f * vnoise(float3(a * 6.0f, v * 30.0f, x.aux.z * 13.0f)));
      if (x.mat == M_LEAF) { c *= mix(0.86f, 1.0f, smoothstep(0.0f, 0.3f, veins)); c = mix(c, c * float3(1.35f, 1.2f, 0.6f), smoothstep(0.10f, 0.0f, abs(a)) * 0.8f); // pale midrib
        float edge = smoothstep(0.82f, 1.0f, abs(a)) * vnoise(float3(v * 40.0f, x.aux.z * 7.0f, 1.0f)); c = mix(c, float3(0.30f, 0.20f, 0.08f), edge * 0.8f); } // dry torn edge
      x.alb = c * 0.8f; x.trans = c * (x.mat == M_LEAF ? float3(0.75f, 1.0f, 0.35f) : float3(1.0f)) * 0.6f; x.rough = 0.32f; x.f0 = 0.05f; x.thin = true;
    } break;
    case M_SOIL: {
      float n1 = fbm(pw * float3(7.0f, 7.0f, 7.0f), 4), n2 = vnoise(pw * 230.0f), n3 = fbm(pw * 60.0f, 3);
      float3 c = mix(float3(0.16f, 0.105f, 0.065f), float3(0.34f, 0.25f, 0.17f), n1) * (0.7f + 0.6f * n3);
      float3 w = worley(pw * 55.0f); float peb = smoothstep(0.22f, 0.12f, w.x) * step(0.72f, w.z);
      c = mix(c, float3(0.42f, 0.40f, 0.37f) * (0.6f + 0.8f * w.z), peb); c *= 0.8f + 0.4f * n2;
      x.alb = c * tint * 2.0f; x.rough = 0.9f; x.f0 = 0.02f;
      float e = 0.002f; bumpG = float3(fbm((pw + float3(e, 0, 0)) * 60.0f, 3) - n3, 0, fbm((pw + float3(0, 0, e)) * 60.0f, 3) - n3) / e * 0.006f; bumpAmt = 1;
    } break;
    case M_CONCRETE: {
      float n1 = fbm(pw * 3.0f, 4), n2 = fbm(pw * 40.0f, 3), n3 = vnoise(pw * 420.0f);
      float3 c = mix(float3(0.36f, 0.35f, 0.33f), float3(0.56f, 0.54f, 0.50f), n1) * (0.82f + 0.3f * n2) * (0.9f + 0.2f * n3);
      float2 q = pw.xz + 0.05f * float2(fbm(pw * 2.5f, 3), fbm(pw * 2.5f + 9.0f, 3));
      float ck = crack(q, 1.6f) * mix(1.0f, crack(q + 3.7f, 5.0f), 0.6f);
      c *= mix(0.25f, 1.0f, ck);
      float moss = smoothstep(0.55f, 0.75f, fbm(pw * 5.0f + 31.0f, 4)) * smoothstep(0.04f, -0.01f, pw.y - 0.03f * n2 - 0.01f);
      float damp = smoothstep(0.5f, 0.8f, fbm(pw * 1.3f + 5.0f, 3)); c *= mix(1.0f, 0.62f, damp);
      c = mix(c, float3(0.10f, 0.16f, 0.05f), moss * 0.7f + (1.0f - ck) * 0.5f * step(0.5f, n1));
      x.alb = c * tint * 1.6f; x.rough = 0.85f; x.f0 = 0.03f;
      float e = 0.0015f; bumpG = float3(fbm((pw + float3(e, 0, 0)) * 40.0f, 3) - n2, fbm((pw + float3(0, e, 0)) * 40.0f, 3) - n2, fbm((pw + float3(0, 0, e)) * 40.0f, 3) - n2) / e * 0.004f; bumpAmt = 1;
    } break;
    case M_WALL: {
      // painted render: brush mottling, rain streaks, a damp dark band rising from the ground, flaking patches showing plaster
      float n1 = fbm(pw * float3(2.0f, 2.0f, 2.0f), 4), n2 = fbm(pw * float3(30.0f, 6.0f, 30.0f), 3), n3 = vnoise(pw * 300.0f);
      float3 c = tint * (0.80f + 0.35f * n1) * (0.93f + 0.14f * n3); c = mix(float3(dot(c, float3(0.3f, 0.5f, 0.2f))), c, 0.62f) * 1.08f; c = mix(c, c * float3(1.10f, 1.08f, 1.0f) + 0.03f, smoothstep(1.0f, 2.0f, pw.y) * 0.5f); // sun-bleached, chalkier towards the top
      float streak = fbm(float3(pw.x * 9.0f + pw.z * 9.0f, pw.y * 0.7f, 2.0f), 4); c *= mix(1.0f, 0.70f, smoothstep(0.45f, 0.75f, streak) * smoothstep(0.2f, 1.9f, pw.y));
      float damp = smoothstep(0.55f + 0.5f * n1, 0.0f, pw.y); c = mix(c, c * float3(0.34f, 0.37f, 0.30f), damp * 0.85f);
      float alg = smoothstep(0.30f, 0.0f, pw.y - 0.25f * n1) * smoothstep(0.4f, 0.7f, n2); c = mix(c, float3(0.08f, 0.13f, 0.05f), alg * 0.6f);
      float fl0 = fbm(pw * float3(13.0f, 13.0f, 13.0f) + 11.0f, 5) + 0.10f * fbm(pw * float3(1.3f, 1.3f, 1.3f) + 4.0f, 2) + 0.06f * smoothstep(0.8f, 0.0f, pw.y); float flake = smoothstep(0.735f, 0.75f, fl0); c = mix(c, float3(0.36f, 0.34f, 0.30f) * (0.8f + 0.4f * n2), flake * 0.9f); c *= 1.0f - 0.25f * smoothstep(0.70f, 0.735f, fl0) * (1.0f - flake);
      float splash = smoothstep(0.45f, 0.0f, pw.y) * (0.5f + 0.5f * n2); c = mix(c, float3(0.15f, 0.11f, 0.07f), splash * 0.45f); // soil splashed up by rain
      x.alb = c; x.rough = 0.8f; x.f0 = 0.035f;
      float e = 0.002f; float3 q = pw * float3(30.0f, 30.0f, 30.0f); float b0v = fbm(q, 3);
      bumpG = float3(fbm(q + float3(e * 30.0f, 0, 0), 3) - b0v, fbm(q + float3(0, e * 30.0f, 0), 3) - b0v, fbm(q + float3(0, 0, e * 30.0f), 3) - b0v) / e * 0.0025f; bumpAmt = 1;
    } break;
    case M_RUBBER: {
      // aux: x angle 0..1, y position around the section 0..1 (tread is the outer part), z radius
      float ang = x.aux.x * 2.0f * PI, v = x.aux.y, r = x.aux.z;
      float dust = fbm(x.po * 14.0f, 4); float n3 = vnoise(x.po * 500.0f);
      float3 c = float3(0.017f, 0.015f, 0.014f) * (0.8f + 0.5f * n3);
      float tread = smoothstep(0.33f, 0.36f, v) * smoothstep(0.67f, 0.64f, v);
      float groove = 0;
      if (tread > 0.0f) {
        float u = ang * r * 1.0f; float s = (v - 0.5f) * 12.0f;
        float g1 = smoothstep(0.42f, 0.5f, abs(fract(s * 0.5f + 0.25f) - 0.5f) * 2.0f * 0.5f + 0.25f);       // circumferential grooves
        float zz = fract(u * 28.0f + abs(fract(s * 0.5f) - 0.5f) * 1.6f); float g2 = smoothstep(0.80f, 0.90f, zz); // angled sipes
        groove = max(smoothstep(0.86f, 0.93f, abs(fract(s * 0.5f) - 0.5f) * 2.0f), g2) * tread; (void)g1;
      }
      float rings = (1.0f - tread) * smoothstep(0.8f, 1.0f, sin(r * 700.0f)) * 0.9f;
      // raised lettering on the sidewall: two arcs of blocky glyphs
      float band = smoothstep(0.232f, 0.236f, r) * smoothstep(0.262f, 0.258f, r) * (1.0f - tread);
      float ua = x.aux.x * 2.0f * PI * 0.25f / 0.0085f; int cell = int(floor(ua)); float2 gq = float2(fract(ua), (r - 0.234f) / 0.026f);
      float arc = step(0.08f, fract(x.aux.x * 2.0f)) * step(fract(x.aux.x * 2.0f), 0.34f);
      float glyph = step(0.15f, gq.x) * step(gq.x, 0.85f) * step(0.5f, hashi(int3(cell, int(gq.y * 4.0f), int(gq.x * 3.0f)))) * step(0.25f, hashi(int3(cell / 6, 7, 7)));
      float letters = band * arc * glyph;
      c *= 1.0f - 0.8f * groove; c *= 1.0f + rings + 2.2f * letters;
      float3 dustc = float3(0.17f, 0.13f, 0.09f); float up = max(n.y, 0.0f);
      c = mix(c, dustc, clamp(smoothstep(0.48f, 0.82f, dust) * 0.40f + up * 0.06f + groove * 0.35f, 0.0f, 0.6f));
      float crk = 1.0f - crack(float2(ang * r * 40.0f, v * 30.0f), 1.0f); c *= 1.0f - 0.5f * crk * (1.0f - tread);
      x.alb = c; x.rough = 0.66f + 0.25f * dust - 0.10f * letters; x.f0 = 0.03f;
    } break;
    case M_SEDIMENT: {
      float n1 = fbm(pw * 60.0f, 4), n2 = vnoise(pw * 700.0f);
      float3 c = mix(float3(0.035f, 0.030f, 0.016f), float3(0.12f, 0.10f, 0.045f), n1) * (0.7f + 0.6f * n2);
      float3 w = worley(pw * 260.0f); c = mix(c, float3(0.16f, 0.13f, 0.07f), smoothstep(0.25f, 0.1f, w.x) * step(0.6f, w.z));
      x.alb = c * tint * 2.0f; x.rough = 0.8f; x.f0 = 0.02f;
    } break;
    case M_MOSQ: {
      float mark = x.aux.x; float wm = smoothstep(0.47f, 0.53f, mark);
      float n1 = vnoise(po * 260.0f), n2 = vnoise(po * 90.0f);
      float3 dark = float3(0.018f, 0.014f, 0.011f) * (0.6f + 0.8f * n1);
      float3 white = float3(0.86f, 0.88f, 0.90f) * (0.75f + 0.35f * n1);
      float3 c = mix(dark, white, wm);
      // abdomen: object space, head +X, up +Y; fills with blood
      float ab = smoothstep(-0.20f, -0.30f, po.x) * step(abs(po.z), 0.26f) * smoothstep(0.10f, 0.14f, po.y) * step(po.y, 0.60f);
      float blood = U.mosq.x * ab * (x.seed == 1u ? 1.0f : 0.0f);
      if (blood > 0.0f) {
        float seg = smoothstep(0.25f, 0.5f, abs(fract(po.x * 9.0f + 0.35f * (n2 - 0.5f)) - 0.5f) * 2.0f); // stretched membrane between the dark tergites
        float belly = smoothstep(0.36f, 0.22f, po.y);
        float show = blood * clamp(0.25f + 0.75f * max(seg * 0.8f, belly), 0.0f, 1.0f);
        float blot = smoothstep(0.38f, 0.66f, vnoise(po * 34.0f + 5.0f)) * (0.55f + 0.45f * vnoise(po * 11.0f)); // the meal is not even: clots and the dark gut
        c = mix(c, float3(0.046f, 0.003f, 0.004f) * (0.55f + 0.7f * n2) * (1.0f - 0.6f * blot), show * (1.0f - 0.6f * wm));
        x.trans = float3(0.17f, 0.006f, 0.004f) * show * (1.0f - 0.6f * blot);
        { float fw = max(dot(d, U.sunDir.xyz), 0.0f); x.emis = float3(1.0f, 0.035f, 0.02f) * show * (1.0f - 0.7f * blot) * (0.008f + 0.15f * pow(fw, 1.5f)) * (1.0f - 0.7f * wm) * (0.6f + 0.4f * belly); } // sunlight coming through the blood meal
        x.rough = mix(0.45f, 0.20f, show); x.f0 = 0.05f;
      } else { x.rough = mix(0.5f, 0.38f, wm); x.f0 = mix(0.045f, 0.06f, wm); }
      x.alb = c;
    } break;
    case M_WING: { x.alb = float3(0.20f, 0.19f, 0.17f); x.rough = 0.18f; x.f0 = 0.06f; x.thin = true; x.trans = float3(0.5f); } break;
    case M_LARVA: {
      float seg = abs(fract(x.aux.y * 9.0f) - 0.5f) * 2.0f; float3 c = tint * (0.6f + 0.5f * seg);
      x.alb = c * 0.7f; x.trans = c * float3(1.0f, 0.85f, 0.6f) * 0.7f; x.rough = 0.3f; x.f0 = 0.03f;
      if (U.pool.x > 1.0f) x.emis = c * float3(0.9f, 1.0f, 0.6f) * U.pool3.z * (U.pool.x - 1.0f) * 0.009f * exp(-30.0f * max(U.pool3.w - x.p.y, 0.0f)); // skylight through the green water, in the close view of the pool
    } break;
    case M_TERRA: {
      float n1 = fbm(x.po * 12.0f + float(x.seed & 255u), 4), n2 = vnoise(x.po * 400.0f);
      float3 c = tint * (0.75f + 0.4f * n1) * (0.9f + 0.2f * n2);
      float salt = smoothstep(0.52f, 0.72f, fbm(x.po * 7.0f + 3.0f, 4)); c = mix(c, float3(0.62f, 0.58f, 0.52f), salt * 0.5f);
      float moss = smoothstep(0.10f, 0.0f, pw.y - 0.06f * n1); c = mix(c, float3(0.07f, 0.11f, 0.04f), moss * 0.6f);
      x.alb = c; x.rough = 0.85f;
    } break;
    case M_CLOTH: {
      // woven cloth hanging on the line or the hammock: aux.x across (m), aux.y along (m), aux.z stripe set
      float2 uv = x.aux.xy; float weave = sin(uv.x * 5200.0f) * sin(uv.y * 5200.0f);
      float3 c = tint;
      if (x.aux.z > 0.5f) { // stripes: the tint is the ground colour
        float s = fract(uv.x * (x.aux.z > 1.5f ? 5.5f : 14.0f)); int k = int(floor(uv.x * (x.aux.z > 1.5f ? 5.5f : 14.0f)));
        float3 sc = hash3(int3(k % 7, int(x.aux.z * 10.0f), 5));
        float3 pal = x.aux.z > 1.5f ? mix(float3(0.10f, 0.30f, 0.34f), mix(float3(0.62f, 0.52f, 0.30f), float3(0.06f, 0.18f, 0.36f), step(0.5f, sc.y)), step(0.45f, sc.x)) : float3(0.80f, 0.82f, 0.85f);
        c = mix(c, pal, step(0.5f, s) * (x.aux.z > 1.5f ? 1.0f : 0.8f));
      }
      c *= 0.9f + 0.1f * weave; c *= 0.92f + 0.16f * vnoise(float3(uv * 30.0f, 1.0f));
      x.alb = c; x.trans = c * 0.35f; x.rough = 0.9f; x.f0 = 0.03f; x.thin = true;
    } break;
    case M_PLASTIC: { x.alb = tint * (0.92f + 0.12f * vnoise(x.po * 25.0f)); x.rough = 0.32f; x.f0 = 0.05f; } break;
    case M_TANK: {
      float n1 = fbm(x.po * 3.0f, 4); float3 c = tint * (0.8f + 0.3f * n1);
      float streak = fbm(float3(x.aux.x * 60.0f, x.aux.y * 1.5f, 4.0f), 3); c = mix(c, c * float3(0.55f, 0.55f, 0.5f), smoothstep(0.45f, 0.8f, streak) * 0.6f);
      float ribs = smoothstep(0.8f, 1.0f, sin(x.aux.y * 40.0f)); c *= 1.0f - 0.15f * ribs;
      x.alb = c; x.rough = 0.45f; x.f0 = 0.045f;
    } break;
    case M_SKIN: {
      float3 q = x.po * 1000.0f; // mm
      float n1 = fbm(x.po * 38.0f, 4), n2 = vnoise(q * 2.3f), n3 = fbm(x.po * 110.0f + 3.0f, 3);
      float h0 = bumpSkin(q);
      float3 c = tint * (0.93f + 0.12f * n1) * (0.97f + 0.05f * n2);
      c = mix(c, c * float3(1.07f, 0.90f, 0.88f), smoothstep(0.42f, 0.75f, n3) * 0.55f);     // faint blotchy redness
      c *= 0.94f + 0.06f * smoothstep(0.0f, 0.5f, h0);                                         // furrows a touch darker
      float3 w = worley(q * 0.55f); float foll = smoothstep(0.10f, 0.03f, w.x); c *= 1.0f - 0.14f * foll;   // follicles
      float3 wf = worley(q * 0.16f + 9.0f); float frk = smoothstep(0.16f, 0.07f, wf.x) * step(0.80f, wf.z); c = mix(c, c * float3(0.72f, 0.58f, 0.50f), frk * 0.5f); // a few freckles
      float vein = smoothstep(0.035f, 0.0f, abs(fbm(x.po * 26.0f + 17.0f, 3) - 0.5f)) * smoothstep(0.45f, 0.7f, fbm(x.po * 9.0f, 2)); c = mix(c, c * float3(0.86f, 0.93f, 0.98f), vein * 0.35f); // veins, barely
      float db = length(x.p - U.bite.xyz); c = mix(c, c * float3(1.12f, 0.80f, 0.76f), 0.5f * U.mosq.y * smoothstep(0.0016f, 0.0002f, db));
      x.alb = c; x.rough = 0.34f + 0.10f * n2; x.f0 = 0.035f;                                 // a soft oily sheen
      float e = 0.02f; float3 g = float3(bumpSkin(q + float3(e, 0, 0)) - h0, bumpSkin(q + float3(0, e, 0)) - h0, bumpSkin(q + float3(0, 0, e)) - h0) / e; // per mm
      float fade = smoothstep(0.9f, 0.25f, h.t);                                              // only resolvable up close
      bumpG = (R * g) * 0.020f * fade; bumpAmt = 1;
    } break;
    case M_HAIR: { x.alb = tint * 0.8f; x.trans = tint * float3(1.1f, 1.0f, 0.9f); x.rough = 0.25f; x.f0 = 0.05f; x.thin = true; } break;
    case M_TILE: {
      // lajota: 30 cm fired clay tiles with sandy grout
      float2 q = pw.xz / 0.30f; float2 f = fract(q) - 0.5f; int2 id = int2(floor(q)); float hsh = hashi(int3(id.x, id.y, 9));
      float gx = smoothstep(0.478f, 0.490f, max(abs(f.x), abs(f.y)));
      float n1 = fbm(pw * 9.0f + hsh * 20.0f, 4), n2 = vnoise(pw * 380.0f);
      float3 c = tint * mix(0.78f, 1.18f, hsh) * (0.82f + 0.32f * n1) * (0.94f + 0.12f * n2);
      c = mix(c, c * float3(0.62f, 0.55f, 0.5f), smoothstep(0.5f, 0.8f, fbm(pw * 2.0f + 3.0f, 3)) * 0.5f);  // worn darker paths
      float dustv = smoothstep(0.35f, 0.8f, fbm(pw * 1.2f + 17.0f, 4));
      x.alb = mix(c, float3(0.50f, 0.45f, 0.38f) * (0.8f + 0.4f * n2), gx); x.alb = mix(x.alb, float3(0.42f, 0.36f, 0.30f), dustv * 0.25f);
      x.rough = mix(0.22f + 0.25f * n1 + 0.3f * dustv, 0.9f, gx); x.f0 = 0.045f;
      float2 gdir = float2(abs(f.x) > abs(f.y) ? sign(f.x) : 0.0f, abs(f.y) >= abs(f.x) ? sign(f.y) : 0.0f);
      float edge = smoothstep(0.455f, 0.478f, max(abs(f.x), abs(f.y))) * (1.0f - gx);
      bumpG = float3(gdir.x, 0, gdir.y) * edge * -0.9f; bumpAmt = 1;
    } break;
    case M_CHINELO: { float n1 = vnoise(x.po * 900.0f); x.alb = tint * (0.85f + 0.3f * n1); x.rough = 0.75f; x.f0 = 0.035f; } break;
    case M_METAL: { x.alb = tint * (0.7f + 0.5f * fbm(x.p * 30.0f, 3)); x.rough = 0.45f; x.f0 = 0.5f; } break;
    case M_ROOF: {
      float n1 = fbm(pw * 4.0f, 4), n2 = vnoise(pw * 200.0f); float3 c = tint * (0.7f + 0.5f * n1) * (0.9f + 0.2f * n2);
      float lich = smoothstep(0.6f, 0.75f, fbm(pw * 9.0f + 5.0f, 4)); c = mix(c, float3(0.16f, 0.17f, 0.13f), lich * 0.6f);
      // From the air a clay roof is rows of tiles running down the slope, a deeper red, with older and newer patches.
      // The detail comes in as the camera rises; the cat never sees a roof this way.
      float hi = smoothstep(1.5f, 6.0f, U.camP0.y); float2 dn = n.xz; float sl = length(dn);
      if (hi > 0.0f && sl > 0.05f) { float2 a = dn / sl; float across = dot(pw.xz, float2(-a.y, a.x)), along = dot(pw.xz, a);
        float ph = across * (2.0f * PI / 0.24f); float ch = 0.5f + 0.5f * cos(ph);                      // capa e canal
        float row = fract(along / 0.44f); float lap = smoothstep(0.0f, 0.12f, row) * (1.0f - 0.25f * row);
        float patch = vnoise(float3(floor(across / 0.24f) * 0.37f, floor(along / 0.44f) * 0.37f, 3.0f));
        float3 red = c * float3(0.68f, 0.38f, 0.32f) * (0.70f + 0.36f * ch) * (0.66f + 0.40f * lap) * (0.74f + 0.50f * patch);
        c = mix(c, red, hi); n = normalize(n + hi * 0.30f * sin(ph) * float3(-a.y, 0.0f, a.x)); }
      x.alb = c; x.rough = 0.9f;
    } break;
    case M_WOOD: {
      float3 q = x.po; float g = fbm(float3(q.x * 40.0f, q.y * 3.0f, q.z * 40.0f), 4); float rings = sin(g * 30.0f) * 0.5f + 0.5f;
      float3 c = tint * (0.65f + 0.4f * rings) * (0.85f + 0.3f * vnoise(q * 300.0f));
      c = mix(c, float3(0.33f, 0.31f, 0.28f), 0.35f * smoothstep(0.4f, 0.8f, fbm(q * 6.0f, 3)));   // weathered grey
      x.alb = c; x.rough = 0.75f;
    } break;
    case M_STEM: {
      float g = fbm(float3(x.aux.x * 30.0f, x.aux.y * 3.0f, 1.0f), 4); float3 c = tint * (0.6f + 0.7f * g);
      c = mix(c, float3(0.25f, 0.15f, 0.07f), smoothstep(0.55f, 0.8f, fbm(float3(x.aux.x * 9.0f, x.aux.y * 14.0f, 3.0f), 4)) * 0.8f);
      x.alb = c; x.rough = 0.6f;
    } break;
    case M_FOLIAGE: {
      float n1 = vnoise(pw * 9.0f), n2 = vnoise(pw * 40.0f); x.alb = tint * (0.45f + 0.9f * n1 * n2 + 0.2f * n2); x.rough = 0.5f; x.trans = x.alb * 0.4f;
      float e = 0.02f; float b0v = vnoise(pw * 14.0f);
      bumpG = float3(vnoise((pw + float3(e, 0, 0)) * 14.0f) - b0v, vnoise((pw + float3(0, e, 0)) * 14.0f) - b0v, vnoise((pw + float3(0, 0, e)) * 14.0f) - b0v) / e * 0.12f; bumpAmt = 1;
    } break;
    // ---------------- hospital
    case M_CEIL: {
      float2 q = float2(pw.x + 0.3f, pw.z) / 0.6f; float hsh = hashi(int3(int(floor(q.x)), int(floor(q.y)), 2));
      float3 w = worley(pw * float3(140.0f, 1.0f, 140.0f)); float pin = smoothstep(0.16f, 0.10f, w.x) * step(0.55f, w.z);
      float fis = smoothstep(0.62f, 0.66f, fbm(float3(pw.x * 30.0f, 0.0f, pw.z * 90.0f), 3)) * 0.5f;
      float3 c = float3(0.80f, 0.80f, 0.77f) * mix(0.93f, 1.03f, hsh) * (1.0f - 0.55f * max(pin, fis));
      float stain = smoothstep(0.62f, 0.8f, fbm(pw * float3(0.9f, 0.9f, 0.9f) + 3.0f, 4)); c = mix(c, c * float3(0.80f, 0.70f, 0.50f), stain * 0.6f);
      x.alb = c * tint; x.rough = 0.95f; x.f0 = 0.02f;
    } break;
    case M_LIGHT: {
      int k = clamp(int(x.aux.z + 0.5f), 0, 15); float I = U.light[k].z;
      float2 uv = x.aux.xy; // 0..1 across (x) and along (z)
      float tubes = 0.55f + 0.45f * (exp(-pow((uv.x - 0.28f) * 9.0f, 2.0f)) + exp(-pow((uv.x - 0.72f) * 9.0f, 2.0f)));
      float prism = 0.9f + 0.1f * sin(uv.x * 380.0f) * sin(uv.y * 760.0f);
      float ends = smoothstep(0.0f, 0.06f, uv.y) * smoothstep(1.0f, 0.94f, uv.y);
      float yel = smoothstep(0.5f, 0.9f, fbm(float3(uv * float2(3.0f, 6.0f), float(k)), 3)) * 0.25f + 0.12f * (1.0f - ends); // the diffuser has yellowed, and dead insects gather at the ends
      float bugs = smoothstep(0.10f, 0.05f, worley(float3(uv.x * 14.0f, uv.y * 28.0f, float(k))).x) * step(0.93f, hash3(int3(int(uv.x * 14.0f), int(uv.y * 28.0f), k)).x);
      x.emis = lightTint(U.light[k].w) * I * tubes * prism * (0.75f + 0.25f * ends) * mix(float3(1.0f), float3(0.95f, 0.86f, 0.62f), yel) * (1.0f - 0.8f * bugs); x.alb = float3(0.6f); x.rough = 0.4f;
    } break;
    case M_HWALL: {
      float n1 = fbm(pw * 2.0f, 3), n2 = vnoise(pw * 150.0f);
      float3 c = tint * (0.93f + 0.1f * n1) * (0.97f + 0.06f * n2);
      float scuff = smoothstep(0.55f, 0.8f, fbm(float3(pw.z * 3.0f, pw.y * 30.0f, pw.x), 4)) * smoothstep(0.25f, 0.0f, abs(pw.y - 0.85f)); c *= 1.0f - 0.35f * scuff;
      // years of it: damp coming down from the ceiling in tongues, grime above the dado, patches of newer paint
      float damp = smoothstep(0.42f, 0.75f, fbm(float3(pw.z * 1.3f, pw.y * 0.35f, pw.x * 0.2f) + 7.0f, 4)) * smoothstep(1.75f, 2.65f, pw.y + 0.5f * fbm(float3(pw.z * 5.0f, 1.0f, 3.0f), 3));
      c = mix(c, c * float3(0.62f, 0.55f, 0.40f), damp * 0.75f);
      float grime = smoothstep(0.30f, 0.0f, pw.y - 1.5f) * step(1.5f, pw.y) * (0.4f + 0.6f * fbm(float3(pw.z * 2.0f, 2.0f, 5.0f), 3)); c *= 1.0f - 0.22f * grime;
      float patch = smoothstep(0.60f, 0.62f, fbm(float3(pw.z * 0.7f, pw.y * 0.9f, 11.0f), 2)); c *= mix(1.0f, 1.07f, patch);
      if (pw.y < 1.5f) { float chip = smoothstep(0.70f, 0.74f, fbm(float3(pw.z * 9.0f, pw.y * 9.0f, 4.0f), 4)) * smoothstep(0.5f, 0.0f, abs(pw.y - 1.0f)); c = mix(c, float3(0.62f, 0.60f, 0.52f), chip); }
      x.alb = c; x.rough = 0.28f + 0.2f * n1; x.f0 = 0.05f;
      float e = 0.003f; float b0v = vnoise(pw * 90.0f); bumpG = float3(vnoise((pw + float3(e, 0, 0)) * 90.0f) - b0v, vnoise((pw + float3(0, e, 0)) * 90.0f) - b0v, vnoise((pw + float3(0, 0, e)) * 90.0f) - b0v) / e * 0.0012f; bumpAmt = 1;
    } break;
    case M_HFLOOR: { float n1 = fbm(pw * 6.0f, 4); x.alb = tint * (0.8f + 0.3f * n1); x.rough = 0.12f + 0.2f * n1; x.f0 = 0.05f; } break;
    case M_TBAR: { x.alb = tint * 0.55f; x.rough = 0.35f; x.f0 = 0.06f; } break;
    case M_CHROME: { x.alb = float3(0.30f); x.rough = 0.55f; x.f0 = 0.35f; } break;
    case M_SIGN: { x.alb = tint * 0.4f; x.emis = tint * x.aux.z; x.rough = 0.3f; } break;
    case M_BAG: case M_GLASS: case M_TUBE: { x.alb = tint; x.rough = 0.22f; x.f0 = 0.05f; } break;
    default: { x.rough = 0.7f; } break;
  }
  if (bumpAmt > 0.0f) { n = normalize(n - (bumpG - n * dot(bumpG, n))); }
  if (back) { ng = -ng; }
  if (dot(n, d) > 0.0f) { n = x.thin || back ? -n : normalize(n - d * (dot(n, d) + 0.02f)); }
  x.n = n; x.ng = ng;
  return x;
}

// ---------------------------------------------------------------- shadows: opaque things block, thin things tint the light
static float3 shadowTrans(thread Ctx& C, float3 o, float3 d, float tmax, uint mask, constant Uni& U) {
  float3 T = float3(1); float tmin = 0.0f;
  intersector<triangle_data, instancing> isect;
  isect.assume_geometry_type(geometry_type::triangle);
  isect.force_opacity(forced_opacity::opaque);
  for (int i = 0; i < 4; i++) {
    ray r; r.origin = o; r.direction = d; r.min_distance = tmin; r.max_distance = tmax;
    intersection_result<triangle_data, instancing> h = isect.intersect(r, C.tlas, mask);
    if (h.type == intersection_type::none) return T;
    Inst I = C.inst[h.instance_id]; uint tmv = C.tm[I.meta.x + h.primitive_id]; uint m = tmv & 255u;
    if (m == M_GRASS) T *= srgb(tmv >> 8) * float3(0.85f, 1.0f, 0.45f) * 0.9f * 0.8f;
    else if (m == M_LEAF) T *= srgb(tmv >> 8) * float3(0.75f, 1.0f, 0.35f) * 0.7f;
    else if (m == M_FLOWER) T *= srgb(tmv >> 8) * 0.7f;
    else if (m == M_CLOTH) T *= srgb(tmv >> 8) * 0.30f;
    else if (m == M_WING) T *= 0.75f;
    else if (m == M_HAIR) T *= float3(0.85f, 0.80f, 0.74f);
    else if (m == M_WATER) T *= 0.96f;
    else if (m == M_BAG || m == M_GLASS || m == M_TUBE) T *= 0.85f;
    else if (m == M_LARVA) T *= float3(0.35f, 0.25f, 0.12f);
    else return float3(0);
    tmin = h.distance + 2e-5f;
  }
  return float3(0);
}

static float ggxD(float nh, float a) { float a2 = a * a; float d = nh * nh * (a2 - 1.0f) + 1.0f; return a2 / (PI * d * d + 1e-9f); }
static float smithG1(float nv, float a) { float k = a * 0.5f; return nv / (nv * (1.0f - k) + k + 1e-9f); }

// direct light at a surface seen from direction v (pointing away from the surface)
static float3 direct(thread Ctx& C, Surf x, float3 v, constant Uni& U, thread uint& seed, uint mask, float underwater) {
  float3 L = float3(0);
  float3 po = x.p + x.ng * EPS;
  if (U.misc.z < 0.5f) {
    // the sun: a small disc
    float3 s = U.sunDir.xyz; float3 t, b; basis(s, t, b);
    float rr = sqrt(rnd(seed)) * 0.0085f, ph = 2.0f * PI * rnd(seed);
    float3 ld = normalize(s + t * (rr * cos(ph)) + b * (rr * sin(ph)));
    float c = dot(x.n, ld);
    bool through = c < 0.0f;
    if (through && !(x.thin || any(x.trans > 0.0f))) {
      if (x.mat != M_SKIN) return L;
    }
    float3 org = through ? x.p - x.ng * EPS : po;
    if (x.mat == M_SKIN) {
      // subsurface scattering, cheaply: each colour channel gathers sunlight from a disc around the point (red furthest),
      // and the terminator is wrapped. Shadows on skin get the soft red edge that makes it read as flesh.
      float3 tt, bb; basis(x.ng, tt, bb); float r0 = sqrt(rnd(seed)), p0 = 2.0f * PI * rnd(seed); float2 dsk = float2(cos(p0), sin(p0)) * r0;
      float3 rad = float3(0.00050f, 0.00040f, 0.00033f); float3 wrap = float3(0.16f, 0.13f, 0.11f); float3 E;
      for (int k = 0; k < 3; k++) {
        float3 q = x.p + (tt * dsk.x + bb * dsk.y) * rad[k] + x.ng * (EPS + rad[k] * 0.35f);
        float cw = max((c + wrap[k]) / (1.0f + wrap[k]), 0.0f);
        E[k] = cw > 0.0f ? cw * shadowTrans(C, q, ld, 1e4f, mask, U)[k] : 0.0f;
      }
      L += x.alb * (1.0f / PI) * E * U.sunCol.xyz;
      if (c > 0.0f) { float3 hv = normalize(v + ld); float nh = max(dot(x.n, hv), 0.0f), nv = max(dot(x.n, v), 1e-3f); float a = x.rough * x.rough;
        float F = x.f0 + (1.0f - x.f0) * pow(1.0f - max(dot(v, hv), 0.0f), 5.0f);
        L += U.sunCol.xyz * (E.g / max(c, 0.05f)) * c * ggxD(nh, a) * F * smithG1(nv, a) * smithG1(c, a) / (4.0f * nv * c + 1e-4f); }
      return L;
    }
    float3 vis = shadowTrans(C, org, ld, 1e4f, mask, U);
    if (any(vis > 0.0f)) {
      float3 sun = U.sunCol.xyz * vis;
      if (underwater > 0.0f) { // below the water: absorption along the light path, and a faint caustic network
        float depth = max(U.water.y - x.p.y, 0.0f); float pathL = depth / max(s.y, 0.2f);
        sun *= exp(-(underwater > 1.5f ? float3(4.6f, 2.3f, 5.6f) : float3(9.0f, 6.0f, 14.0f)) * pathL) * 0.93f;
        float3 w = worley(float3(x.p.xz * 55.0f + waterN(x.p, U).xz * 30.0f, U.misc.x * 0.35f)); sun *= 0.75f + 0.9f * smoothstep(0.25f, 0.02f, w.y - w.x);
      }
      if (!through) {
        L += x.alb * (1.0f / PI) * c * sun;
        float a = max(x.rough * x.rough, 0.004f); float3 hv = normalize(v + ld); float nh = max(dot(x.n, hv), 0.0f), nv = max(dot(x.n, v), 1e-3f);
        float F = x.f0 + (1.0f - x.f0) * pow(1.0f - max(dot(v, hv), 0.0f), 5.0f);
        float sp = ggxD(nh, a) * F * smithG1(nv, a) * smithG1(c, a) / (4.0f * nv * c + 1e-4f);
        L += sun * c * min(sp, 40.0f);
      } else {
        L += x.trans * (1.0f / PI) * (-c) * sun;
      }
    }
  } else {
    // hospital: ceiling troffers, one sampled per shading point from those within reach
    int n = int(U.counts.y); int cand[16]; int nc = 0; float wsum = 0; float wts[16];
    for (int k = 0; k < n; k++) { float dz = U.light[k].y - x.p.z; if (abs(dz) < 9.0f && U.light[k].z > 0.0f) { float w = U.light[k].z / (1.0f + dz * dz); cand[nc] = k; wts[nc] = w; wsum += w; nc++; } }
    if (nc == 0) return L;
    float u = rnd(seed) * wsum; int pick = 0; float acc = 0; for (int k = 0; k < nc; k++) { acc += wts[k]; pick = k; if (u <= acc) break; }
    int k = cand[pick]; float pk = wts[pick] / wsum;
    float3 lp = float3(U.light[k].x + (rnd(seed) * 2.0f - 1.0f) * U.hosp.y, U.hosp.x, U.light[k].y + (rnd(seed) * 2.0f - 1.0f) * U.hosp.z);
    float3 dv = lp - x.p; float d2 = dot(dv, dv); float dl = sqrt(d2); float3 ld = dv / dl;
    float c = dot(x.n, ld), cl = ld.y; if (cl <= 0.0f) return L;
    bool through = c < 0.0f; if (through && !any(x.trans > 0.0f)) return L;
    float3 vis = shadowTrans(C, through ? x.p - x.ng * EPS : po, ld, dl - 1e-3f, mask, U);
    float area = 4.0f * U.hosp.y * U.hosp.z;
    float3 Le = lightTint(U.light[k].w) * U.light[k].z;
    float3 E = Le * vis * (cl * area / d2) / pk;
    if (!through) {
      L += x.alb * (1.0f / PI) * c * E;
      float a = max(x.rough * x.rough, 0.01f); float3 hv = normalize(v + ld); float nh = max(dot(x.n, hv), 0.0f), nv = max(dot(x.n, v), 1e-3f);
      float F = x.f0 + (1.0f - x.f0) * pow(1.0f - max(dot(v, hv), 0.0f), 5.0f);
      L += E * c * min(ggxD(nh, a) * F * smithG1(nv, a) * smithG1(c, a) / (4.0f * nv * c + 1e-4f), 20.0f);
    } else L += x.trans * (1.0f / PI) * (-c) * E;
  }
  return L;
}

// ---------------------------------------------------------------- render kernel
kernel void render(uint2 tid [[thread_position_in_grid]],
                   device float4* acc [[buffer(0)]],
                   constant Uni& U [[buffer(1)]],
                   instance_acceleration_structure tlas [[buffer(2)]],
                   const device uint* idx [[buffer(3)]],
                   const device packed_float3* pos [[buffer(4)]],
                   const device packed_float3* nrm [[buffer(5)]],
                   const device float4* aux [[buffer(6)]],
                   const device uint* tm [[buffer(7)]],
                   const device Inst* inst [[buffer(8)]])
{
  uint W = U.dims.x, H = U.dims.y;
  if (tid.x >= W || tid.y >= H) return;
  Ctx C; C.tlas = tlas; C.idx = idx; C.pos = pos; C.nrm = nrm; C.aux = aux; C.tm = tm; C.inst = inst;
  uint pix = tid.x + tid.y * W;
  uint seed = pcg(pix * 9781u + U.counts.x * 6271u + 17u);
  float3 sum = float3(0);
  uint spp = U.counts.z; uint mode = U.dims.z; uint nph = max(U.counts.w, 1u); int maxDiff = int(U.dims.w);
  bool hospital = U.misc.z > 0.5f;
  for (uint si = 0; si < spp; si++) {
    // ---- camera sample: time (also picks which time-copy of the mosquito this ray can see), pixel, lens
    float tt = rnd(seed);
    uint phase = min(uint(tt * float(nph)), nph - 1u);
    uint mask = 1u << phase;   // static instances carry 0xFF, each time copy of the mosquito one bit
    float3 eye = mix(U.camP0.xyz, U.camP1.xyz, tt);
    float3 cR = normalize(mix(U.camR0.xyz, U.camR1.xyz, tt)), cU = normalize(mix(U.camU0.xyz, U.camU1.xyz, tt)), cF = normalize(mix(U.camF0.xyz, U.camF1.xyz, tt));
    float j1 = rnd(seed), j2 = rnd(seed);
    float2 jit = float2(j1 < 0.5f ? sqrt(2.0f * j1) - 1.0f : 1.0f - sqrt(2.0f - 2.0f * j1), j2 < 0.5f ? sqrt(2.0f * j2) - 1.0f : 1.0f - sqrt(2.0f - 2.0f * j2)) * 0.8f;
    float2 pn = (float2(tid) + 0.5f + jit) / float2(W, H) * 2.0f - 1.0f; pn.y = -pn.y * U.lens.w;
    float rr = length(pn); float th = 2.0f * atan(rr * U.lens.x);
    float3 dc = rr > 1e-6f ? float3(sin(th) * pn.x / rr, sin(th) * pn.y / rr, cos(th)) : float3(0, 0, 1);
    float la = sqrt(rnd(seed)) * U.lens.y, lp = 2.0f * PI * rnd(seed); float2 lo = float2(cos(lp) * U.lens2.x, sin(lp)) * la;
    float3 pf = dc * (U.lens.z / max(dc.z, 0.05f));
    float3 oc = float3(lo.x, lo.y, 0); float3 dcl = normalize(pf - oc);
    float3 o = eye + cR * oc.x + cU * oc.y; float3 d = normalize(cR * dcl.x + cU * dcl.y + cF * dcl.z);

    float3 T = float3(1), L = float3(0); bool specChain = true; int diff = 0; float underwater = 0; float tmin = 1e-5f;
    for (int b = 0; b < 14; b++) {
      Hit h = traceWorld(C, o, d, tmin, 1e4f, mask);
      if (!h.ok) { float3 s = sky(d, U, specChain && diff == 0 ? true : specChain); if (diff > 0) { float l = lum(s); float cl = U.misc.y * 2.0f; if (l > cl) s *= cl / l; } L += T * s; break; }
      Surf x = getSurf(C, h, o, d, U);
      if (underwater > 0.0f) {
        if (underwater > 1.5f) { // the pool: green, cloudy water. The light it scatters back comes from above, so it fades with depth:
          // the integral of sigma * exp(-sigma s) * exp(-k * depth(s)) along the ray
          float3 sg = float3(4.6f, 2.3f, 5.6f); float kd = U.pool3.z; float dep0 = max(U.pool3.w - o.y, 0.0f); float3 se = sg + kd * max(-d.y, -0.9f * sg.y / max(kd, 1e-3f));
          float3 tr = exp(-sg * h.t); L += T * U.pool.yzw * exp(-kd * dep0) * sg / se * (1.0f - exp(-se * h.t)); T *= tr; }
        else T *= exp(-float3(9.0f, 6.0f, 14.0f) * h.t); }
      bool aov = mode == 1u || mode == 2u; // the guide passes look through the water surface and the wing membrane
      float3 v = -d;
      if (x.mat == M_WATER) {
        if (underwater > 0.0f) { o = x.p + d * 1e-4f; underwater = 0; tmin = 1e-5f; continue; } // leaving through the surface: let it go
        // a film of dust and pollen in patches: stagnant water
        float film = smoothstep(0.60f, 0.80f, fbm(float3(x.p.xz * 28.0f + U.misc.x * 0.01f, 2.0f), 4)) * 0.55f;
        float3 w = worley(float3(x.p.xz * 420.0f, 1.0f)); film = max(film, smoothstep(0.16f, 0.08f, w.x) * step(0.82f, w.z));
        float3 n = waterN(x.p, U); if (dot(n, v) < 0.0f) n = float3(0, 1, 0);
        float3 filmC = float3(0.42f, 0.40f, 0.27f);
        if (U.pool.x > 0.5f) { // the pool: mats of algae in the corners and in drifts, thinner where the larvae hang
          float edge = min(min(x.p.x - U.pool2.x, U.pool2.y - x.p.x), min(x.p.z - U.pool2.z, U.pool2.w - x.p.z));
          float mat = smoothstep(0.50f, 0.72f, fbm(float3(x.p.xz * 2.3f, 5.0f), 4) + 0.30f * smoothstep(0.5f, 0.0f, edge)) * 0.85f;
          mat *= smoothstep(0.05f, 0.22f, length(x.p.xz - U.pool3.xy)) * step(0.0f, edge); if (mat > film) { film = mat; filmC = float3(0.16f, 0.26f, 0.06f) * (0.7f + 0.6f * vnoise(float3(x.p.xz * 60.0f, 1.0f))); } }
        if (rnd(seed) < film) { x.n = n; x.ng = float3(0, 1, 0); x.alb = filmC; x.rough = 0.7f; x.f0 = 0.03f; x.mat = M_DIFF; }
        else {
          float cosi = max(dot(n, v), 0.0f); float F = 0.02f + 0.98f * pow(1.0f - cosi, 5.0f);
          float pr = aov ? 0.0f : clamp(F, 0.25f, 0.85f);
          if (rnd(seed) < pr) { d = reflect(d, n); if (d.y < 0.0f) d.y = -d.y; T *= F / pr; o = x.p + float3(0, 1, 0) * 1e-5f; }
          else { float3 rd = refract(d, n, 1.0f / 1.33f); if (dot(rd, rd) < 0.5f) break; d = normalize(rd); T *= (1.0f - F) / (1.0f - pr); o = x.p - float3(0, 1, 0) * 1e-5f; underwater = (U.pool.x > 0.5f && x.p.x > U.pool2.x && x.p.x < U.pool2.y && x.p.z > U.pool2.z && x.p.z < U.pool2.w) ? 2 : 1; } // 2: the pool, 1: the tyre
          tmin = 1e-5f; continue;
        }
      }
      if (x.mat == M_WING) {
        float fr = 0.04f + 0.96f * pow(1.0f - abs(dot(x.n, v)), 5.0f);
        float vein = smoothstep(0.30f, 0.5f, x.aux.x);                       // the scan marks scales along the veins and fringe
        float opaque = clamp(0.10f + 0.6f * vein + fr * 0.8f, 0.0f, 0.95f);
        if (rnd(seed) > opaque) { T *= float3(0.93f, 0.92f, 0.88f); o = x.p + d * 2e-5f; tmin = 0.0f; continue; }
        // thin-film colour on the membrane
        float ph = 6.0f * abs(dot(x.n, v)) + 9.0f * vnoise(x.po * 30.0f);
        x.alb = mix(float3(0.10f, 0.09f, 0.08f), 0.25f * (0.5f + 0.5f * cos(float3(0.0f, 2.1f, 4.2f) + ph)), 0.5f * (1.0f - vein)); x.f0 = 0.08f; x.trans = float3(0.25f);
      }
      if (mode == 1u) { L = x.alb + x.emis; break; }
      if (mode == 2u) { L = x.n * 0.5f + 0.5f; break; }
      if (x.mat == M_BAG || x.mat == M_GLASS || x.mat == M_TUBE) {
        // soft PVC and tubing: partly see-through (more solid at grazing angles), otherwise a glossy, translucent sheet
        float cosi = abs(dot(x.n, v)); float op = clamp((x.mat == M_TUBE ? 0.65f : 0.48f) + 0.5f * pow(1.0f - cosi, 2.0f), 0.0f, 0.95f);
        if (rnd(seed) > op) { T *= mix(float3(1.0f), x.alb, 0.35f); o = x.p + d * 2e-5f; tmin = 0.0f; continue; }
        x.trans = x.alb * 0.45f; x.alb *= 0.55f;
      }
      if (specChain || diff == 0) L += T * x.emis;
      // ---- direct light
      float3 Ld = direct(C, x, v, U, seed, mask, underwater);
      if (diff > 0) { float l = lum(Ld * T); if (l > U.misc.y) Ld *= U.misc.y / l; }
      L += T * Ld;
      if (mode == 3u) break;
      if (diff >= maxDiff) break;
      // ---- continue the path: specular, transmitted or diffuse
      float nv = max(dot(x.n, v), 0.0f);
      float F = x.f0 + (1.0f - x.f0) * pow(1.0f - nv, 5.0f);
      float ps = clamp(F * (1.6f - x.rough), 0.02f, 0.9f); if (x.rough > 0.6f) ps = 0.0f;
      float lt = lum(x.trans), la2 = lum(x.alb); float pt = (lt > 0.0f) ? lt / (lt + la2 + 1e-4f) : 0.0f;
      float u = rnd(seed);
      if (u < ps) {
        float a = max(x.rough * x.rough, 0.002f); float u1 = rnd(seed), u2 = rnd(seed);
        float ct = sqrt((1.0f - u1) / (1.0f + (a * a - 1.0f) * u1)), st = sqrt(max(0.0f, 1.0f - ct * ct)), ph = 2.0f * PI * u2;
        float3 t3, b3; basis(x.n, t3, b3); float3 hv = normalize(t3 * (st * cos(ph)) + b3 * (st * sin(ph)) + x.n * ct);
        float3 nd = reflect(d, hv); if (dot(nd, x.ng) <= 0.0f) break;
        T *= (F / ps) * smithG1(max(dot(x.n, nd), 0.0f), a); d = nd; o = x.p + x.ng * EPS;
        specChain = specChain && x.rough < 0.12f; if (x.rough >= 0.12f) diff++;
      } else {
        float w = 1.0f / (1.0f - ps);
        if (rnd(seed) < pt) { d = cosDir(-x.n, seed); T *= x.trans * (w / pt); o = x.p - x.ng * EPS; }
        else { d = cosDir(x.n, seed); if (dot(d, x.ng) <= 0.0f) break; T *= x.alb * (w / (1.0f - pt)); o = x.p + x.ng * EPS; }
        specChain = false; diff++;
      }
      tmin = 0.0f;
      if (hospital && diff >= 2) { float q = clamp(max(T.x, max(T.y, T.z)), 0.1f, 1.0f); if (rnd(seed) > q) break; T /= q; }
      float tl = lum(T); if (tl < 1e-4f) break;
    }
    if (any(isnan(L)) || any(isinf(L))) L = float3(0);
    sum += L;
  }
  acc[pix] += float4(sum, float(spp));
}
