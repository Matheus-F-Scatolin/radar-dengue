// sim.h: who moves and how. The cat's head, the mosquito, the chase camera, the gurney: all simulated at 480 Hz once,
// then sampled per frame (shutter open and close, and eight moments in between for the mosquito's wings).
#pragma once
#include "world.h"

static const int FPS = 30, SUB = 16;                 // 16 simulation steps per frame
static const double DT = 1.0 / (FPS * SUB);
static const double T_CHASE = 20, T_BITE = 29, T_BLACK = 35, T_HOSP = 36, T_END = 42;
static const double T_LIFT = 17.4, T_LAND = 29.62, T_STING = 30.9;
static const int NPH = 8;   // Metal honours only the low 8 bits of an instance mask (tried 16: the high phases saw no world)

struct CamPose { V3 p, f, u; float hfov, focus, aper; };
struct MosqPose { V3 p, fwd, up; float spread, lift, wingsOn, pitch; };
struct Frame {
  int shot; float scene; double t;
  CamPose c0, c1;
  bool mosqVis; M34 mBody[NPH], mWing[2][NPH], mLeg[2][NPH];
  float blood, flush, probe; V3 biteP;
  float dimple[8][4], ring[6][4], light[16][4];
  M34 cloth[6], iv, ivPh[NPH];
  float lid, fade, white, bias;
};

static std::vector<V3> chasePts(V3 biteP, V3 biteN) {
  V3 p9 = biteP + biteN * 0.13f + V3(0, 0.03f, 0);
  return {V3(6.50f, 0.45f, 4.70f), V3(6.75f, 0.31f, 5.45f), V3(7.25f, 0.25f, 6.20f), V3(7.72f, 0.36f, 6.95f), V3(7.45f, 0.70f, 7.70f), V3(6.98f, 1.00f, 8.30f),
          V3(7.15f, 0.86f, 9.25f), V3(7.60f, 0.56f, 10.30f), p9 + V3(-0.12f, 0.05f, -0.75f), p9, p9 + biteN * -0.05f};
}
static std::vector<V3> catPts() { return {V3(4.20f, 0, 10.25f), V3(4.30f, 0, 9.30f), V3(4.55f, 0, 8.10f), V3(4.95f, 0, 7.00f), V3(5.45f, 0, 6.05f), V3(5.95f, 0, 5.30f), V3(6.22f, 0, 4.80f), V3(6.27f, 0, 4.61f)}; }

struct Larva { V3 home; float len, yaw, period, phase, depth; };

struct Sim {
  World* w = nullptr; int N = 0;
  std::vector<CamPose> cam; std::vector<MosqPose> mq;
  std::vector<double> steps, bumps; std::vector<Larva> larvae;
  Curve cDist, cH, cLean, cFov, cAper, cLid;
  std::vector<V3> pathS; float pathL = 0;
  V3 restP, restF, biteF, biteCam; // mosquito on the water; her heading on the skin; direction from the bite to the camera
  V3 standO;                        // object origin when she stands on the skin

  static void keys(Curve& c, std::initializer_list<std::pair<float, float>> k) { for (auto& p : k) c.add(p.first, p.second); c.finish(); }
  V3 pathAt(float d, V3* tan = nullptr) const {
    float u = clampf(d / pathL, 0, 1) * (pathS.size() - 1); int i = std::min((int)u, (int)pathS.size() - 2);
    if (tan) *tan = norm(pathS[i + 1] - pathS[i]); return lerp(pathS[i], pathS[i + 1], u - i);
  }
  // feeding posture: the body sinks and tips head-down while the feet stay planted; the proboscis swings down into the skin
  V3 probeHinge = V3(0.26f, 0.11f, -0.055f), probeTip = V3(0.61f, -0.04f, -0.087f); float probePhi = 0.25f, feetY = -0.34f;
  M34 crouchT(float pr) const { return M34::trans(V3(0, -0.14f * pr, 0)) * M34::about(V3(0.05f, -0.05f, 0), M34::rotZ(-0.22f * pr)); }
  V3 poseBody(V3 p, float pr) const {
    if (pr <= 0) return p;
    bool prob = p.x > 0.255f && fabsf(p.z + 0.07f) < 0.045f && p.y < 0.135f - 0.42f * (p.x - 0.26f) + 0.035f;
    if (prob) { float wv = sstep(0.255f, 0.30f, p.x); return crouchT(pr).pt(M34::about(probeHinge, M34::rotZ(-probePhi * pr * wv)).pt(p)); }
    float w = sstep(-0.32f, -0.02f, p.y); return lerp(p, crouchT(pr).pt(p), w);
  }
  M34 bodyM(const MosqPose& m) const { return M34::trans(m.p) * M34::axes(m.fwd, m.up, cross(m.fwd, m.up)) * M34::scale(MOSQ_S); }

  // ---- larvae: hang from the surface, dive with a wriggle now and then, and all at once when the cat's head arrives
  float diveAmount(const Larva& L, double t, double* started = nullptr) const {
    double best = 0, st = -1;
    auto pulse = [&](double t0, double dur) { double u = (t - t0) / dur; if (u > 0 && u < 1) { double a = sin(PI * pow(u, 0.6)); if (a > best) { best = a; st = t0; } } };
    double k = floor((t + L.phase) / L.period); pulse(k * L.period - L.phase, 1.9);
    pulse(13.35 + 0.9 * hash1((int)(L.phase * 1000), 5), 2.6 + 1.5 * hash1((int)(L.phase * 1000), 6));
    pulse(T_LIFT + 0.05 + 0.2 * hash1((int)(L.phase * 1000), 7), 2.4);
    if (started) *started = st; return (float)best;
  }
  void larvaeMesh(double t, Mesh& m) const {
    for (const Larva& L : larvae) {
      float dv = diveAmount(L, t); float wr = dv * 1.1f;
      V3 side(-sinf(L.yaw), 0, cosf(L.yaw)), hd(cosf(L.yaw), 0, sinf(L.yaw));
      float pitch = lerpf(0.95f, 1.35f, dv); V3 base = hd * cosf(pitch) - V3(0, 1, 0) * sinf(pitch);
      V3 p = L.home + V3(0, -0.0002f - L.depth * dv, 0) + side * (0.004f * dv * sinf((float)t * 3 + L.phase));
      std::vector<V3> pts; std::vector<float> rr; const int NPT = 11;
      for (int i = 0; i < NPT; i++) { float s = (float)i / (NPT - 1);
        float th = wr * sinf(2 * PI * (9.0f * (float)t - s * 0.9f) + L.phase * 7) * (0.35f + 0.65f * s);
        V3 d = norm(base * cosf(th) + side * sinf(th)); pts.push_back(p); p += d * (L.len / (NPT - 1));
        float r = s < 0.18f ? lerpf(0.00016f, 0.00026f, s / 0.18f) : s < 0.62f ? lerpf(0.00034f, 0.00050f, (s - 0.18f) / 0.44f) : s < 0.82f ? lerpf(0.00062f, 0.00088f, sinf(PI * (s - 0.62f) / 0.2f)) : lerpf(0.00062f, 0.00040f, (s - 0.82f) / 0.18f);
        rr.push_back(r * 0.8f * L.len / 0.007f); }
      tube(m, pts, rr, 6, M_LARVA, rgb8(0.34f, 0.29f, 0.22f), true);
    }
  }

  void build(World& world) {
    w = &world; N = (int)(T_END * FPS * SUB) + SUB * 2; cam.resize(N); mq.resize(N);
    for (auto& m : mq) { m.p = V3(0, -50, 0); m.fwd = V3(1, 0, 0); m.up = V3(0, 1, 0); m.spread = m.lift = m.wingsOn = m.pitch = 0; }
    { Rng g(31); for (int i = 0; i < 38; i++) { Larva L; float a = g.r(0, 2 * PI), r = i < 12 ? g.r(0.006f, 0.034f) : 0.17f * sqrtf(g.f()); V3 c = i < 12 ? w->mosqWater : V3(TYRE_C.x, WATER_Y, TYRE_C.z);
        L.home = V3(c.x + r * cosf(a), WATER_Y, c.z + r * sinf(a)); L.len = g.r(0.0042f, 0.0064f); L.yaw = g.r(0, 2 * PI); L.period = g.r(5.0f, 11.0f); L.phase = g.r(0, 11.0f); L.depth = g.r(0.012f, 0.034f); larvae.push_back(L); } }
    feetY = w->feet.empty() ? -0.34f : w->feet[0].y;
    { float lo = 0, hi = 1.3f; for (int it = 0; it < 30; it++) { probePhi = 0.5f * (lo + hi); if (poseBody(probeTip, 1).y > feetY - 0.02f) lo = probePhi; else hi = probePhi; } }
    simMosqWater(); simCat(); simChase(); simBite(); simHospital();
  }

  // ---- shot 1: she stands on the water, fans her wings, lifts off towards the sun
  void simMosqWater() {
    float fy = w->feet.empty() ? -0.34f : w->feet[0].y;
    restP = w->mosqWater + V3(0, -fy * MOSQ_S - 0.00012f, 0); restF = norm(V3(0.62f, 0, 0.64f));
    Curve ox, oy, oz; keys(ox, {{0, 0}, {0.3f, 0.003f}, {0.9f, 0.03f}, {1.6f, 0.10f}, {2.6f, 0.30f}}); keys(oy, {{0, 0}, {0.3f, 0.022f}, {0.9f, 0.15f}, {1.6f, 0.40f}, {2.6f, 0.95f}}); keys(oz, {{0, 0}, {0.3f, -0.003f}, {0.9f, -0.05f}, {1.6f, -0.20f}, {2.6f, -0.75f}});
    for (int i = 0; i < (int)(T_CHASE * FPS * SUB); i++) { double t = i * DT; MosqPose& m = mq[i];
      float yaw = 0.35f * sstep(15.9f, 16.5f, (float)t); V3 f = M34::rotY(yaw).dir(restF);
      m.spread = sstep(17.08f, 17.3f, (float)t) * (0.85f + 0.15f * sstep((float)T_LIFT, (float)T_LIFT + 0.2f, (float)t)); m.wingsOn = t > 17.2 ? 1 : 0; m.pitch = 0;
      // before that: two short wing flicks, the way a newly emerged adult tests them
      float flick = fmaxf(expf(-sqr(((float)t - 14.9f) / 0.07f)), expf(-sqr(((float)t - 16.05f) / 0.06f))) * 0.35f; m.spread = fmaxf(m.spread, flick);
      if (t < T_LIFT) { m.p = restP + V3(0, 0.00006f * sinf((float)t * 5.0f), 0); m.fwd = f; m.up = V3(0, 1, 0); m.lift = 0; }
      else { float u = (float)(t - T_LIFT); V3 o(ox.at(u), oy.at(u), oz.at(u)); float e = sstep(0.1f, 0.8f, u);
        o += V3(snoise1(u * 3.1f, 11), snoise1(u * 3.7f, 12), snoise1(u * 2.9f, 13)) * (0.012f * e);
        m.p = restP + o; V3 hv = norm(V3(lerpf(f.x, 0.55f, e), 0, lerpf(f.z, -0.83f, e))); m.fwd = norm(hv * cosf(0.45f * e) + V3(0, sinf(0.45f * e), 0)); m.up = norm(V3(0, 1, 0) - m.fwd * m.fwd.y); m.lift = 0.6f * sstep(0.0f, 0.4f, u); }
    }
  }

  // ---- shot 1 camera: the cat
  void simCat() {
    std::vector<V3> cp = catPts(); const int NS = 800; pathS.clear();
    for (int i = 0; i <= NS; i++) pathS.push_back(catmull(cp, (float)i / NS * (cp.size() - 1)));
    { std::vector<V3> eq; std::vector<float> acc(1, 0); for (int i = 0; i < NS; i++) acc.push_back(acc.back() + len(pathS[i + 1] - pathS[i])); pathL = acc.back();
      int j = 0; for (int i = 0; i <= NS; i++) { float d = pathL * i / NS; while (j < NS - 1 && acc[j + 1] < d) j++; float u = (d - acc[j]) / fmaxf(acc[j + 1] - acc[j], 1e-9f); eq.push_back(lerp(pathS[j], pathS[j + 1], clampf(u, 0, 1))); } pathS = eq; }
    float L = pathL;
    keys(cDist, {{0, 0}, {1.25f, 0}, {2.3f, 0.42f}, {9.5f, L - 0.80f}, {11.4f, L - 0.24f}, {12.9f, L}, {20, L}});
    keys(cH, {{0, 0.105f}, {1.25f, 0.115f}, {2.3f, 0.205f}, {9.5f, 0.205f}, {11.4f, 0.165f}, {12.9f, 0.235f}, {20, 0.235f}});
    keys(cLean, {{0, 0}, {12.7f, 0}, {14.2f, 0.74f}, {15.5f, 1.0f}, {17.5f, 1.0f}, {18.3f, 0.80f}, {20, 0.55f}});
    keys(cFov, {{0, 98}, {12.7f, 98}, {14.3f, 54}, {15.6f, 31}, {17.45f, 31}, {18.2f, 52}, {19.1f, 80}, {20, 90}});
    keys(cAper, {{0, 0.0021f}, {12.7f, 0.0021f}, {15.6f, 0.0012f}, {17.5f, 0.0012f}, {18.6f, 0.002f}, {20, 0.002f}});
    keys(cLid, {{0, 0}, {0.30f, 0}, {0.62f, 0.34f}, {0.84f, 0.16f}, {1.15f, 0.80f}, {1.6f, 1.0f}, {5.86f, 1.0f}, {5.94f, 0.06f}, {6.04f, 1.0f}, {11.0f, 1.0f}, {11.08f, 0.08f}, {11.18f, 1.0f}, {50, 1.0f}});
    struct GK { float t; V3 p; }; const GK gk[] = {{0, V3(4.42f, 0.10f, 8.4f)}, {1.5f, V3(4.6f, 0.28f, 6.8f)}, {2.75f, V3(4.5f, 1.22f, 8.32f)}, {3.75f, V3(6.6f, 0.5f, 2.6f)}, {5.25f, V3(8.03f, 0.42f, 6.4f)}, {6.35f, V3(TYRE_C.x, 0.11f, TYRE_C.z + 0.1f)}, {12.5f, V3(TYRE_C.x - 0.02f, WATER_Y, TYRE_C.z + 0.03f)}};
    V3 mdir = norm(V3(-0.22f, 0.60f, 0.77f)); Spring3 gaze; Spring foc; bool init = false; float lastPh = 0;
    for (int i = 0; i < (int)(T_CHASE * FPS * SUB); i++) { float t = (float)(i * DT);
      float d = cDist.at(t); V3 tan; V3 p2 = pathAt(d, &tan); V3 side(tan.z, 0, -tan.x);
      float speed = (cDist.at(t + 0.02f) - cDist.at(t - 0.02f)) / 0.04f, gq = clampf(speed / 0.45f, 0, 1); float ph = d / 0.36f;
      if (gq > 0.08f && floorf(ph * 2) != floorf(lastPh * 2)) steps.push_back(t); lastPh = ph;
      V3 p = p2 + V3(0, cH.at(t) + gq * 0.0065f * sinf(4 * PI * ph), 0) + side * (gq * 0.009f * sinf(2 * PI * ph)) + V3(snoise1(t * 0.9f, 1), snoise1(t * 1.1f, 2), snoise1(t * 0.8f, 3)) * 0.004f;
      float lean = cLean.at(t); V3 mp = mq[i].p; if (t >= T_LIFT) mp = restP;
      V3 pm = mp + mdir * 0.068f + V3(snoise1(t * 0.7f, 4), snoise1(t * 0.9f, 5), snoise1(t * 0.6f, 6)) * 0.0012f;
      p = lerp(p, pm, lean) + V3(0, 0.022f * sinf(PI * lean), 0);
      V3 target = gk[0].p; for (const GK& k : gk) if (t >= k.t) target = k.p; bool track = t >= 13.3f; if (track) target = mq[i].p + V3(0, -0.1f * MOSQ_S, 0);
      V3 want = norm(target - p); if (!init) { gaze.x = want; foc.x = len(target - p); init = true; }
      gaze.step(want, track ? (t > T_LIFT ? 2.2f : 3.0f) : 1.35f, track ? 0.85f : 0.9f, (float)DT); V3 f = norm(gaze.x);
      float sn = sstep(16.25f, 16.45f, t) * (1 - sstep(17.1f, 17.3f, t)); p += f * (0.0022f * sn * sinf(2 * PI * 6.5f * t)); f = norm(f + V3(0, 0.006f * sn * sinf(2 * PI * 6.5f * t + 1), 0));
      float fd = fmaxf(len(target - p), 0.03f); if (!track) fd = fminf(fd, 3.0f);
      foc.step(fd, track ? 1.15f : 1.3f, track ? 0.5f : 0.8f, (float)DT);
      CamPose& c = cam[i]; c.p = p; c.f = f; c.u = norm(V3(0, 1, 0) + side * (gq * 0.022f * sinf(2 * PI * ph)) * (1 - lean));
      c.hfov = cFov.at(t); c.focus = fmaxf(foc.x, 0.03f); c.aper = cAper.at(t);
    }
  }

  // ---- shot 2: she flies to the varanda, the camera a few centimetres behind
  void simChase() {
    std::vector<V3> cp = chasePts(w->bitePos, w->biteN); int i0 = (int)(T_CHASE * FPS * SUB), i1 = (int)(T_BITE * FPS * SUB);
    Curve cu; keys(cu, {{20, 0}, {21, 1.05f}, {22, 2.0f}, {23, 3.0f}, {24, 4.0f}, {25, 5.0f}, {26, 6.0f}, {27, 7.0f}, {28, 8.0f}, {28.7f, 8.72f}, {29.0f, 8.92f}});
    Curve cd; keys(cd, {{20, 0.030f}, {21.5f, 0.045f}, {23, 0.034f}, {24.6f, 0.030f}, {25.6f, 0.050f}, {27, 0.040f}, {28.2f, 0.050f}, {29, 0.085f}});
    auto mpos = [&](float t) { float e = 1 - sstep(28.2f, 29.0f, t); return catmull(cp, cu.at(t)) + V3(snoise1(t * 3.1f, 21) * 0.011f + snoise1(t * 9.7f, 24) * 0.003f, snoise1(t * 3.7f, 22) * 0.008f + snoise1(t * 11.3f, 25) * 0.002f, snoise1(t * 2.9f, 23) * 0.011f) * e; };
    Spring3 anchor, off, look, hv; Spring roll; bool init = false;
    for (int i = i0; i < i1; i++) { float t = (float)(i * DT); V3 p = mpos(t), v = (mpos(t + 0.01f) - mpos(t - 0.01f)) / 0.02f; V3 a = (mpos(t + 0.03f) - p * 2 + mpos(t - 0.03f)) / (0.03f * 0.03f);
      V3 hd = norm(V3(v.x, 0.35f * v.y, v.z)); if (!init) hv.x = hd; hv.step(hd, 5.0f, 0.9f, (float)DT); V3 h = norm(hv.x); V3 right = norm(cross(h, V3(0, 1, 0)));
      MosqPose& m = mq[i]; m.p = p; float pu = 0.38f; m.fwd = norm(h * cosf(pu) + V3(0, 1, 0) * sinf(pu)); float bank = clampf(dot(a, right) * 0.05f, -0.6f, 0.6f);
      m.up = norm(V3(0, 1, 0) - m.fwd * m.fwd.y + right * bank); m.up = norm(m.up - m.fwd * dot(m.up, m.fwd)); m.spread = 1; m.wingsOn = 1; m.lift = 0.40f + 0.12f * snoise1(t * 2.0f, 30); m.pitch = 0;
      // the camera rides a point that follows her (with the lag of the spring cancelled for steady flight), at a sprung offset behind and above
      float dist = cd.at(t) * 0.80f; V3 want = h * -dist + V3(0, dist * 0.42f, 0) + right * (dist * (0.38f + 0.45f * snoise1(t * 0.45f, 31))) - v * 0.006f;
      const float fa = 6.0f, fl = 9.0f;
      if (!init) { anchor.x = p; anchor.v = v; off.x = want; look.x = p; look.v = v; init = true; }
      anchor.step(p + v * (2 * 1.0f / (2 * PI * fa)), fa, 1.0f, (float)DT); off.step(want, 1.6f, 0.8f, (float)DT); look.step(p + v * (2 * 1.0f / (2 * PI * fl)), fl, 1.0f, (float)DT);
      roll.step(clampf(bank * 0.45f + dot(off.v, right) * 2.0f, -0.35f, 0.35f), 2.0f, 0.9f, (float)DT);
      V3 cp_ = anchor.x + off.x; cp_.y = fmaxf(cp_.y, 0.16f);
      CamPose& c = cam[i]; c.p = cp_; V3 aim = look.x + h * (dist * 0.25f) + V3(0, dist * 0.10f, 0); c.f = norm(aim - cp_); c.u = norm(V3(0, 1, 0) + right * roll.x); c.hfov = lerpf(70, 52, sstep(20.0f, 21.4f, t)); c.focus = fmaxf(len(look.x - cp_), 0.012f); c.aper = 0.00028f;
    }
  }

  // ---- shot 3: the bite
  void simBite() {
    V3 n = w->biteN, P = w->bitePos; V3 st = norm(SUN_DIR - n * dot(SUN_DIR, n)), b = cross(n, st);
    // She stands across the shin (facing round it), the lens looks up the leg from below: the skin curves away to both
    // sides of the frame, and the sun, high and ahead, comes through her abdomen.
    (void)st; (void)b; float el = rad(15); V3 yt = norm(V3(0, 1, 0) - n * n.y), hz = norm(cross(n, yt));
    biteCam = norm(yt * -cosf(el) + n * sinf(el)); biteF = hz * (dot(hz, SUN_DIR) > 0 ? 1.0f : -1.0f);
    // she stands so that the tip of her proboscis is on the bite point (tip position set after looking at the scan)
    V3 tip = poseBody(probeTip, 1); tip.y = feetY;
    V3 right = cross(biteF, n); standO = P - biteF * (tip.x * MOSQ_S) - n * (tip.y * MOSQ_S) - right * (tip.z * MOSQ_S);
    int i0 = (int)(T_BITE * FPS * SUB), i1 = (int)(T_BLACK * FPS * SUB);
    for (int i = i0; i < i1; i++) { float t = (float)(i * DT); MosqPose& m = mq[i];
      float a = sstep(29.0f, (float)T_LAND, t); float e = 1 - a; e = e * e;
      V3 app = n * (0.034f * e) - biteF * (0.045f * e) + right * (0.012f * e) + V3(snoise1(t * 4, 41), snoise1(t * 5, 42), snoise1(t * 4.5f, 43)) * (0.0025f * e);
      float dip = 0.00035f * expf(-sqr((t - (float)T_LAND - 0.05f) / 0.05f));
      float probe = sstep(30.0f, (float)T_STING, t); float pump = sstep((float)T_STING, (float)T_STING + 0.5f, t) * 0.00003f * sinf(2 * PI * 3.2f * t);
      m.p = standO + app - n * (dip + pump); float pu = 0.30f * e; m.fwd = norm(biteF * cosf(pu) + n * sinf(pu)); m.up = norm(n - m.fwd * dot(n, m.fwd));
      m.wingsOn = t < T_LAND + 0.1f ? 1 : 0; m.spread = 1 - sstep((float)T_LAND + 0.05f, (float)T_LAND + 0.3f, t); m.pitch = probe;
      m.lift = lerpf(0.40f, 0.0f, sstep((float)T_LAND - 0.1f, (float)T_LAND + 0.1f, t)) + sstep(30.5f, 31.5f, t) * (0.30f + 0.07f * sinf(t * 1.9f));
      CamPose& c = cam[i]; float pay = sstep(32.6f, 34.4f, t); float D = lerpf(lerpf(0.050f, 0.038f, sstep(29.0f, 33.0f, t)), 0.025f, pay);
      V3 drift = V3(snoise1(t * 0.5f, 51), snoise1(t * 0.6f, 52), snoise1(t * 0.45f, 53)) * 0.0006f;
      c.p = P + biteCam * D + biteF * (0.002f * (t - 32)) + drift; V3 look = P + n * lerpf(0.0016f, 0.0026f, pay) - biteF * (lerpf(0.30f, 0.60f, pay) * MOSQ_S) + drift * 0.5f;
      c.f = norm(look - c.p); c.u = n; c.hfov = lerpf(31, 26, sstep(29.0f, 34.8f, t)); c.focus = len(look - c.p) * (1 + 0.035f * expf(-(t - 29) * 1.6f) * sinf((t - 29) * 7)); c.aper = 0.00075f;
    }
  }
  float tipX = 0.5f, tipY = -0.34f;

  // ---- shot 5: the gurney
  constexpr static float HOSP_TURN = 27;
  void simHospital() {
    int i0 = (int)(T_HOSP * FPS * SUB); Spring yaw, pit; pit.x = rad(39); double nextBump = 0; float zprev = 0;
    for (int i = i0; i < N; i++) { float t = (float)(i * DT), u = t - (float)T_HOSP;
      float z = 3.2f + 2.5f * u + 0.06f * sinf(u * 1.3f); float bump = 0;
      if (floorf(z / 0.5f) != floorf(zprev / 0.5f) && i > i0) { bumps.push_back(t); nextBump = t; } zprev = z;
      for (int k = (int)bumps.size() - 1; k >= 0 && k >= (int)bumps.size() - 3; k--) { float dtb = t - (float)bumps[k]; bump += 0.0035f * expf(-dtb * 14) * sinf(dtb * 70); }
      // feet first: the eyes hold the red sign ahead, follow it overhead, roll to the drip, then give up on the ceiling
      float ty = (u > 3.7f && u < 4.75f) ? rad(HOSP_TURN) : rad(3) * sinf(u * 0.7f), tp = u < 1.9f ? rad(39) + rad(2) * sinf(u * 1.3f) : u < 3.2f ? rad(39) + rad(39) * sstep(1.9f, 3.0f, u) : (u > 3.7f && u < 4.75f) ? rad(56) : rad(72) + rad(3) * sinf(u * 0.5f + 1);
      yaw.step(ty, 1.1f, 0.9f, (float)DT); pit.step(tp, 1.25f, 0.85f, (float)DT);
      CamPose& c = cam[i]; c.p = V3(HOSP_X + 0.03f * sinf(u * 1.1f) + 0.004f * snoise1(t * 6, 61), 0.98f + bump + 0.003f * snoise1(t * 5, 62), z);
      c.f = norm(V3(sinf(yaw.x) * cosf(pit.x), sinf(pit.x), cosf(yaw.x) * cosf(pit.x)));
      c.u = norm(V3(0.07f * sinf(u * 0.8f) + 0.025f * snoise1(t * 4, 63), 1, 0)); c.hfov = 100;
      float breathe = 0.5f + 0.5f * sinf(u * 1.5f - 0.5f); c.focus = lerpf(1.72f, 0.42f, powf(breathe, 2.2f) * 0.8f); c.aper = 0.0030f;
      { float onBag = sstep(3.75f, 4.05f, u) * (1 - sstep(4.6f, 4.9f, u)); c.focus = lerpf(c.focus, 0.80f, onBag); c.aper = lerpf(c.aper, 0.0016f, onBag); } // for a moment the eyes find the drip
    }
    (void)nextBump;
  }

  // ---- everything the renderer needs for one frame
  void frame(int fi, Frame& F) const {
    double t = (double)fi / FPS; F.t = t; int i0 = fi * SUB, i1 = i0 + (t >= T_HOSP && t < T_END ? SUB : SUB / 2); // the tired eye integrates a whole frame
    F.shot = t < T_CHASE ? 0 : t < T_BITE ? 1 : t < T_BLACK ? 2 : t < T_HOSP ? 3 : t < T_END ? 4 : 5; F.scene = F.shot == 4 ? 1 : 0;
    F.c0 = cam[std::min(i0, N - 1)]; F.c1 = cam[std::min(i1, N - 1)];
    F.mosqVis = F.shot <= 2;
    float jit = hash1(fi, 77);
    for (int k = 0; k < NPH; k++) { const MosqPose& m = mq[std::min(i0 + k * (SUB / 2) / NPH, N - 1)]; M34 B = bodyM(m);
      float beat = sinf(2 * PI * ((k + 0.5f) / NPH + jit)); float stroke = m.wingsOn > 0.5f ? rad(14) + rad(44) * beat : rad(4) * m.spread;
      float sweep = rad(78) * m.spread + (m.wingsOn > 0.5f ? rad(10) * cosf(2 * PI * ((k + 0.5f) / NPH + jit)) : 0);
      F.mBody[k] = B;
      M34 BC = B * crouchT(m.pitch);
      F.mWing[0][k] = BC * M34::about(w->pivot[1], M34::rotX(stroke) * M34::rotY(-sweep));
      F.mWing[1][k] = BC * M34::about(w->pivot[2], M34::rotX(-stroke) * M34::rotY(sweep));
      float la = m.lift * legSign;
      F.mLeg[0][k] = BC * M34::about(w->pivot[3], M34::rot(w->axis[3], la)); F.mLeg[1][k] = BC * M34::about(w->pivot[4], M34::rot(w->axis[4], la)); }
    const MosqPose& m0 = mq[std::min(i0, N - 1)];
    F.blood = F.shot == 2 ? sstep((float)T_STING + 0.1f, 33.9f, (float)t) : 0; F.flush = F.shot == 2 ? sstep((float)T_STING, 34.0f, (float)t) : 0; F.probe = m0.pitch; F.biteP = w->bitePos;
    memset(F.dimple, 0, sizeof(F.dimple)); memset(F.ring, 0, sizeof(F.ring)); memset(F.light, 0, sizeof(F.light));
    if (F.shot == 0) {
      M34 B = bodyM(m0); float on = 1 - sstep((float)T_LIFT - 0.02f, (float)T_LIFT + 0.06f, (float)t);
      for (size_t i = 0; i < w->feet.size() && i < 8; i++) { V3 q = B.pt(w->feet[i]); F.dimple[i][0] = q.x; F.dimple[i][1] = q.z; F.dimple[i][2] = 0.00022f * on; F.dimple[i][3] = 0.0011f; }
      // rings: the latest dives, and the take-off
      struct Ev { double t; V3 p; float a; }; std::vector<Ev> ev;
      for (const Larva& L : larvae) { double st; if (diveAmount(L, t, &st) > 0 && st <= t) ev.push_back({st, L.home, 0.00016f}); double st2 = st + 1.9; (void)st2; }
      if (t > T_LIFT) ev.push_back({T_LIFT, w->mosqWater, 0.0006f});
      std::sort(ev.begin(), ev.end(), [](const Ev& a, const Ev& b) { return a.t > b.t; });
      for (size_t i = 0; i < ev.size() && i < 6; i++) { F.ring[i][0] = ev[i].p.x; F.ring[i][1] = ev[i].p.z; F.ring[i][2] = (float)ev[i].t; F.ring[i][3] = ev[i].a; }
    }
    for (int k = 0; k < N_LIGHTS; k++) { float I = 8.5f; static const float tintOf[8] = {0, 1, 0, 2, 0, 1, 2, 0}; // mixed tubes: aged green-white, cooler replacements, a yellowed one
      if (k == 3 || k == 6) { float n = snoise1((float)t * 23 + k * 7, 90) + 0.6f * snoise1((float)t * 61, 91 + k); I *= n > 0.15f ? 1.0f : (n > -0.25f ? 0.30f : 0.05f); }
      if (k == 4) I *= 0.10f; if (k == 1) I *= 0.8f;
      F.light[k][0] = HOSP_X; F.light[k][1] = lightZ(k); F.light[k][2] = I; F.light[k][3] = tintOf[k % 8]; }
    for (int i = 0; i < 6; i++) { V3 h = w->clothHang[i]; float sw = 0.07f * sinf((float)t * 1.1f + i * 1.3f) + 0.04f * sinf((float)t * 2.3f + i * 2.1f) + 0.03f; F.cloth[i] = M34::trans(h) * M34::rotX(sw) * M34::rotY(0.06f * sinf((float)t * 0.8f + i)); }
    for (int k = 0; k < NPH; k++) { V3 cp = lerp(F.c0.p, F.c1.p, (k + 0.5f) / NPH); float u = (float)(t - T_HOSP); // the drip stand rides with the gurney: one copy per time phase, like the mosquito
      F.ivPh[k] = M34::trans(V3(cp.x, 0, cp.z)) * M34::rotY(PI) * M34::about(V3(-0.255f, 1.97f, -0.40f), M34::rotZ(0.03f * sinf(u * 3.1f)) * M34::rotX(0.04f * sinf(u * 2.6f + 1))); }
    F.iv = F.ivPh[0];
    // eyelids, fades, flashes
    F.lid = 1; F.fade = 1; F.white = 0; F.bias = 1;
    if (F.shot == 0) { F.lid = cLid.at((float)t); F.fade = sstep(0.0f, 0.9f, (float)t); F.white = sstep(19.35f, 20.0f, (float)t); }
    if (F.shot == 1) F.white = 1 - sstep(20.0f, 20.5f, (float)t);
    if (F.shot == 4) { float u = (float)(t - T_HOSP); F.lid = 1 - 0.93f * fmaxf(expf(-sqr((u - 3.42f) / 0.15f)), expf(-sqr((u - 4.95f) / 0.2f))); F.lid *= 1 - sstep(5.45f, 5.95f, u); F.lid *= sstep(-0.1f, 0.5f, u) * 0.6f + 0.4f; F.fade = 1 - sstep(5.6f, 6.0f, u); }
  }
  float legSign = 1;
};
