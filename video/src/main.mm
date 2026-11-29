// main.mm: the host. Builds the world, hands it to Metal (one BLAS per mesh, one TLAS per frame), runs the path tracer,
// then does what a camera body does: exposure, bloom, lens colour fringes, vignette, eyelids, tone curve, grain.
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <CoreGraphics/CoreGraphics.h>
#import <ImageIO/ImageIO.h>
#include "sim.h"
#include <sys/stat.h>
#include <chrono>

struct Uni {
  float camP0[4], camP1[4], camR0[4], camR1[4], camU0[4], camU1[4], camF0[4], camF1[4];
  float lens[4], lens2[4], sunDir[4], sunCol[4], misc[4], water[4], mosq[4], bite[4];
  float dimple[8][4], ring[6][4], light[16][4], hosp[4], pool[4], pool2[4], pool3[4];
  u32 counts[4], dims[4];
};
struct InstG { float r0[4], r1[4], r2[4]; u32 meta[4]; };
static void set4(float* d, V3 v, float w = 0) { d[0] = v.x; d[1] = v.y; d[2] = v.z; d[3] = w; }
static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }

struct Engine {
  id<MTLDevice> dev; id<MTLCommandQueue> q; id<MTLComputePipelineState> pipe;
  id<MTLBuffer> bPos, bNrm, bAux, bIdx, bTm, bInst, bInstDesc, bUni, bAcc, bScratch;
  std::vector<id<MTLAccelerationStructure>> blas; NSMutableArray* blasArr;
  id<MTLAccelerationStructure> tlas; MTLInstanceAccelerationStructureDescriptor* tdesc;
  std::vector<size_t> v0, t0;
  World w; Sim sim; int W = 960, H = 540; size_t nInst = 0;
  std::vector<float> abdC; // abdomen axis: centre y per x bin
  std::vector<float> meter; // per-frame log-average luminance from the metering pass

  MTLAccelerationStructureTriangleGeometryDescriptor* geoDesc(int g) {
    MTLAccelerationStructureTriangleGeometryDescriptor* gd = [MTLAccelerationStructureTriangleGeometryDescriptor descriptor];
    gd.vertexBuffer = bPos; gd.vertexStride = 12; gd.vertexFormat = MTLAttributeFormatFloat3;
    gd.indexBuffer = bIdx; gd.indexType = MTLIndexTypeUInt32; gd.indexBufferOffset = t0[g] * 12; gd.triangleCount = w.geo[g].ntri(); gd.opaque = YES;
    return gd;
  }
  void buildBlas(int g) {
    MTLPrimitiveAccelerationStructureDescriptor* d = [MTLPrimitiveAccelerationStructureDescriptor descriptor]; d.geometryDescriptors = @[geoDesc(g)];
    MTLAccelerationStructureSizes sz = [dev accelerationStructureSizesWithDescriptor:d];
    if (!blas[g] || blas[g].size < sz.accelerationStructureSize) blas[g] = [dev newAccelerationStructureWithSize:sz.accelerationStructureSize];
    if (!bScratch || bScratch.length < sz.buildScratchBufferSize) bScratch = [dev newBufferWithLength:sz.buildScratchBufferSize options:MTLResourceStorageModePrivate];
    id<MTLCommandBuffer> cb = [q commandBuffer]; id<MTLAccelerationStructureCommandEncoder> e = [cb accelerationStructureCommandEncoder];
    [e buildAccelerationStructure:blas[g] descriptor:d scratchBuffer:bScratch scratchBufferOffset:0]; [e endEncoding]; [cb commit]; [cb waitUntilCompleted];
  }
  void upload(int g) { // copy one mesh's vertices into the shared buffers (indices are global)
    const Mesh& m = w.geo[g]; memcpy((char*)bPos.contents + v0[g] * 12, m.p.data(), m.p.size() * 12); memcpy((char*)bNrm.contents + v0[g] * 12, m.n.data(), m.n.size() * 12);
    memcpy((char*)bAux.contents + v0[g] * 16, m.a.data(), m.a.size() * 4);
  }

  void init(const char* shaderPath, const char* mosqPath) {
    dev = MTLCreateSystemDefaultDevice(); q = [dev newCommandQueue];
    double t0s = now();
    std::vector<V3> cp = chasePts(V3(8.3f, 0.3f, 12.1f), V3(0, 0, -1));
    buildWorld(w, mosqPath, cp, catPts());
    sim.build(w);
    { Mesh lm; sim.larvaeMesh(0, lm); w.gLarvae = w.add(std::move(lm)); }
    // abdomen axis from the scan: mean height of the body's vertices behind the thorax, per slice
    { abdC.assign(16, 0); std::vector<int> cnt(16, 0); const Mesh& b = w.bodyRest;
      for (const V3& p : b.p) if (p.x < -0.22f && p.x > -0.82f && fabsf(p.z) < 0.14f && p.y > 0.0f) { int k = std::min(15, (int)((-0.22f - p.x) / 0.6f * 16)); abdC[k] += p.y; cnt[k]++; }
      for (int k = 0; k < 16; k++) abdC[k] = cnt[k] ? abdC[k] / cnt[k] : (k ? abdC[k - 1] : 0.3f); }
    size_t nv = 0, nt = 0; for (auto& m : w.geo) { v0.push_back(nv); t0.push_back(nt); nv += m.p.size(); nt += m.ntri(); }
    bPos = [dev newBufferWithLength:nv * 12 options:MTLResourceStorageModeShared]; bNrm = [dev newBufferWithLength:nv * 12 options:MTLResourceStorageModeShared];
    bAux = [dev newBufferWithLength:nv * 16 options:MTLResourceStorageModeShared]; bIdx = [dev newBufferWithLength:nt * 12 options:MTLResourceStorageModeShared];
    bTm = [dev newBufferWithLength:nt * 4 options:MTLResourceStorageModeShared];
    for (size_t g = 0; g < w.geo.size(); g++) { const Mesh& m = w.geo[g]; upload((int)g);
      u32* ix = (u32*)bIdx.contents + t0[g] * 3; for (size_t i = 0; i < m.idx.size(); i++) ix[i] = m.idx[i] + (u32)v0[g];
      memcpy((u32*)bTm.contents + t0[g], m.tm.data(), m.tm.size() * 4); }
    blas.resize(w.geo.size()); blasArr = [NSMutableArray array];
    for (size_t g = 0; g < w.geo.size(); g++) { buildBlas((int)g); [blasArr addObject:blas[g]]; }
    nInst = w.inst.size() + 6 + 1 + 1 + 1 + 5 * NPH;
    bInst = [dev newBufferWithLength:nInst * sizeof(InstG) options:MTLResourceStorageModeShared];
    bInstDesc = [dev newBufferWithLength:nInst * sizeof(MTLAccelerationStructureInstanceDescriptor) options:MTLResourceStorageModeShared];
    bUni = [dev newBufferWithLength:sizeof(Uni) options:MTLResourceStorageModeShared];
    tdesc = [MTLInstanceAccelerationStructureDescriptor descriptor]; tdesc.instancedAccelerationStructures = blasArr; tdesc.instanceCount = nInst; tdesc.instanceDescriptorBuffer = bInstDesc;
    MTLAccelerationStructureSizes sz = [dev accelerationStructureSizesWithDescriptor:tdesc]; tlas = [dev newAccelerationStructureWithSize:sz.accelerationStructureSize];
    if (bScratch.length < sz.buildScratchBufferSize) bScratch = [dev newBufferWithLength:sz.buildScratchBufferSize options:MTLResourceStorageModePrivate];
    NSError* err = nil; NSString* src = [NSString stringWithContentsOfFile:[NSString stringWithUTF8String:shaderPath] encoding:NSUTF8StringEncoding error:&err];
    if (!src) { fprintf(stderr, "cannot read %s\n", shaderPath); exit(1); }
    MTLCompileOptions* opt = [MTLCompileOptions new]; opt.languageVersion = MTLLanguageVersion3_0;
    id<MTLLibrary> lib = [dev newLibraryWithSource:src options:opt error:&err];
    if (!lib) { fprintf(stderr, "shader: %s\n", err.localizedDescription.UTF8String); exit(1); }
    pipe = [dev newComputePipelineStateWithFunction:[lib newFunctionWithName:@"render"] error:&err];
    if (!pipe) { fprintf(stderr, "pipeline: %s\n", err.localizedDescription.UTF8String); exit(1); }
    fprintf(stderr, "world: %zu meshes, %zu vertices, %zu triangles, %zu instances; ready in %.1f s\n", w.geo.size(), nv, nt, nInst, now() - t0s);
  }
  void resize(int w_, int h_) { W = w_; H = h_; bAcc = [dev newBufferWithLength:(size_t)W * H * 16 options:MTLResourceStorageModeShared]; }

  // the abdomen fills: push its skin out from the axis, more underneath than on the back
  void swell(float blood, float probe) {
    Mesh& m = w.geo[w.gMosq[0]]; const Mesh& r = w.bodyRest;
    for (size_t i = 0; i < r.p.size(); i++) { V3 p = r.p[i]; float u = (-0.22f - p.x) / 0.6f;
      if (u > 0 && u < 1.05f) { float fk = clampf(u, 0, 0.999f) * 15; int k = (int)fk; float cy = lerpf(abdC[k], abdC[std::min(k + 1, 15)], fk - k);
        float dy = p.y - cy, dz = p.z, rr = sqrtf(dy * dy + dz * dz); float in = 1 - sstep(0.13f, 0.20f, rr);
        float prof = powf(sinf(PI * clampf(u, 0, 1) * 0.92f + 0.08f), 0.7f) * sstep(0.0f, 0.12f, u);
        float k2 = blood * prof * in * (dy < 0 ? 1.35f : 0.75f);
        p.y = cy + dy * (1 + k2) - blood * prof * in * 0.035f; p.z = dz * (1 + k2 * 0.9f); }
      m.p[i] = sim.poseBody(p, probe); }
    m.recomputeNormals(); upload(w.gMosq[0]); buildBlas(w.gMosq[0]);
  }

  float lastBlood = -1, lastProbe = -1; float murk[3] = {0.034f, 0.050f, 0.014f}; float murkK = 10.0f; float murkMac[3] = {0.040f, 0.100f, 0.012f};
  void setupFrame(const Frame& F) {
    if (F.scene < 0.5f) { Mesh lm; sim.larvaeMesh(F.t, lm); Mesh& d = w.geo[w.gLarvae]; d.p = lm.p; d.n = lm.n; upload(w.gLarvae); buildBlas(w.gLarvae); }
    if (F.blood != lastBlood || F.probe != lastProbe) { swell(F.blood, F.probe); lastBlood = F.blood; lastProbe = F.probe; }
    InstG* ig = (InstG*)bInst.contents; MTLAccelerationStructureInstanceDescriptor* id_ = (MTLAccelerationStructureInstanceDescriptor*)bInstDesc.contents; size_t n = 0;
    auto put = [&](int g, const M34& m, u32 mask, u32 seed) {
      InstG& I = ig[n]; for (int r = 0; r < 3; r++) { float* d = r == 0 ? I.r0 : r == 1 ? I.r1 : I.r2; d[0] = m.r[r * 3]; d[1] = m.r[r * 3 + 1]; d[2] = m.r[r * 3 + 2]; d[3] = r == 0 ? m.t.x : r == 1 ? m.t.y : m.t.z; }
      I.meta[0] = (u32)t0[g]; I.meta[1] = seed; I.meta[2] = I.meta[3] = 0;
      MTLAccelerationStructureInstanceDescriptor& D = id_[n]; memset(&D, 0, sizeof(D));
      for (int c = 0; c < 3; c++) D.transformationMatrix.columns[c] = MTLPackedFloat3Make(m.r[c], m.r[3 + c], m.r[6 + c]);
      D.transformationMatrix.columns[3] = MTLPackedFloat3Make(m.t.x, m.t.y, m.t.z);
      D.options = MTLAccelerationStructureInstanceOptionOpaque | MTLAccelerationStructureInstanceOptionDisableTriangleCulling; D.mask = mask; D.accelerationStructureIndex = (u32)g; n++; };
    const u32 ALL = 0xFFu;
    bool late = F.shot >= 5;
    for (const InstRec& r : w.inst) { if ((r.when == 1 && !late) || (r.when == 2 && late)) { M34 x = r.xf; x.t.y -= 300; put(r.geo, x, ALL, r.seed); } else put(r.geo, r.xf, ALL, r.seed); }
    put(w.gPaw, F.pawOn ? F.paw : M34::trans(V3(0, -100, 0)), ALL, 0);
    for (int i = 0; i < 6; i++) put(w.gCloth[i], F.cloth[i], ALL, 50 + i);
    put(w.gIV, M34::trans(V3(0, -100, 0)), ALL, 0);
    put(w.gLarvae, M34(), ALL, 0);
    for (int k = 0; k < NPH; k++) { u32 mk = 1u << k; if (F.shot == 4) put(w.gIV, F.ivPh[k], mk, 0); else put(w.gMosq[0], F.mBody[k], mk, 1); put(w.gMosq[1], F.mWing[0][k], mk, 0); put(w.gMosq[2], F.mWing[1][k], mk, 0); put(w.gMosq[3], F.mLeg[0][k], mk, 0); put(w.gMosq[4], F.mLeg[1][k], mk, 0); }
    id<MTLCommandBuffer> cb = [q commandBuffer]; id<MTLAccelerationStructureCommandEncoder> e = [cb accelerationStructureCommandEncoder];
    [e buildAccelerationStructure:tlas descriptor:tdesc scratchBuffer:bScratch scratchBufferOffset:0]; [e endEncoding]; [cb commit]; [cb waitUntilCompleted];
    Uni& U = *(Uni*)bUni.contents; memset(&U, 0, sizeof(U));
    auto camSet = [&](const CamPose& c, float* P, float* R, float* Uu, float* Fw) { V3 f = norm(c.f), r = norm(cross(f, c.u)), u = cross(r, f); set4(P, c.p); set4(R, r); set4(Uu, u); set4(Fw, f); };
    camSet(F.c0, U.camP0, U.camR0, U.camU0, U.camF0); camSet(F.c1, U.camP1, U.camR1, U.camU1, U.camF1);
    U.lens[0] = tanf(rad(F.c0.hfov) / 4); U.lens[1] = F.c0.aper; U.lens[2] = F.c0.focus; U.lens[3] = (float)H / W; U.lens2[0] = F.shot == 0 || F.shot == 5 ? 0.78f : 1.0f; // the cat's pupil is a slit
    set4(U.sunDir, SUN_DIR, cosf(0.017f)); U.sunCol[0] = 5.0f; U.sunCol[1] = 4.5f; U.sunCol[2] = 3.7f;
    U.misc[0] = (float)F.t; U.misc[1] = F.scene > 0.5f ? 6.0f : 10.0f; U.misc[2] = F.scene; U.misc[3] = 0.6f;
    // Close to the water the murk is richer and fades with depth; the wide and top-down views keep the flat look they were lit for.
    float mac = F.shot == 5 ? sim.dLean.at((float)(F.t - T_CAT2)) : F.shot == 6 ? 1 - sstep(0.3f, 2.2f, (float)(F.t - T_UP)) : 0;
    U.pool[0] = late ? 1 + mac : 0; for (int k = 0; k < 3; k++) U.pool[1 + k] = lerpf(murk[k], murkMac[k], mac); U.pool2[0] = PX0; U.pool2[1] = PX1; U.pool2[2] = PZ0; U.pool2[3] = PZ1; U.pool3[0] = POOL_M.x; U.pool3[1] = POOL_M.z; U.pool3[2] = murkK * mac; U.pool3[3] = POOL_WY;
    U.water[0] = TYRE_C.x; U.water[1] = late ? POOL_WY : WATER_Y; U.water[2] = TYRE_C.z; U.water[3] = 0.296f;
    U.mosq[0] = F.blood; U.mosq[1] = F.flush; set4(U.bite, F.biteP);
    memcpy(U.dimple, F.dimple, sizeof(U.dimple)); memcpy(U.ring, F.ring, sizeof(U.ring)); memcpy(U.light, F.light, sizeof(U.light));
    U.hosp[0] = 2.7f - 0.008f; U.hosp[1] = 0.29f; U.hosp[2] = 0.59f; U.hosp[3] = HOSP_X;
    U.counts[1] = N_LIGHTS; U.counts[3] = NPH; U.dims[0] = W; U.dims[1] = H; U.dims[3] = F.scene > 0.5f ? 5 : 4;
  }
  // accumulate spp samples per pixel; returns linear radiance, 3 floats per pixel
  void trace(int spp, int mode, u32 seedBase, std::vector<float>& img) {
    Uni& U = *(Uni*)bUni.contents; memset(bAcc.contents, 0, (size_t)W * H * 16); U.dims[2] = mode;
    int per = W * H > 600000 ? 2 : 8; int done = 0, pass = 0;
    while (done < spp) { int n = std::min(per, spp - done); U.counts[0] = seedBase * 131 + pass; U.counts[2] = n;
      id<MTLCommandBuffer> cb = [q commandBuffer]; id<MTLComputeCommandEncoder> e = [cb computeCommandEncoder]; [e setComputePipelineState:pipe];
      [e setBuffer:bAcc offset:0 atIndex:0]; [e setBuffer:bUni offset:0 atIndex:1]; [e setAccelerationStructure:tlas atBufferIndex:2];
      [e setBuffer:bIdx offset:0 atIndex:3]; [e setBuffer:bPos offset:0 atIndex:4]; [e setBuffer:bNrm offset:0 atIndex:5]; [e setBuffer:bAux offset:0 atIndex:6]; [e setBuffer:bTm offset:0 atIndex:7]; [e setBuffer:bInst offset:0 atIndex:8];
      for (id<MTLAccelerationStructure> b in blasArr) [e useResource:b usage:MTLResourceUsageRead];
      NSUInteger tw = pipe.threadExecutionWidth, th = pipe.maxTotalThreadsPerThreadgroup / tw;
      [e dispatchThreads:MTLSizeMake(W, H, 1) threadsPerThreadgroup:MTLSizeMake(tw, th, 1)]; [e endEncoding]; [cb commit]; [cb waitUntilCompleted];
      if (cb.error) { fprintf(stderr, "gpu: %s\n", cb.error.localizedDescription.UTF8String); exit(1); }
      done += n; pass++; }
    img.resize((size_t)W * H * 3); const float* a = (const float*)bAcc.contents;
    for (size_t i = 0; i < (size_t)W * H; i++) { float k = 1.0f / fmaxf(a[i * 4 + 3], 1); img[i * 3] = a[i * 4] * k; img[i * 3 + 1] = a[i * 4 + 1] * k; img[i * 3 + 2] = a[i * 4 + 2] * k; }
  }
};

static float logAvg(const std::vector<float>& img) { double s = 0; size_t n = img.size() / 3; for (size_t i = 0; i < n; i++) { float l = 0.2126f * img[i * 3] + 0.7152f * img[i * 3 + 1] + 0.0722f * img[i * 3 + 2]; s += logf(clampf(l, 0.002f, 30.0f)); } return expf((float)(s / n)); }

// ---- the camera body
static void boxDown(const std::vector<float>& s, int w, int h, std::vector<float>& d, int& w2, int& h2) {
  w2 = std::max(1, w / 2); h2 = std::max(1, h / 2); d.assign((size_t)w2 * h2 * 3, 0);
  for (int y = 0; y < h2; y++) for (int x = 0; x < w2; x++) for (int c = 0; c < 3; c++) { int x1 = std::min(x * 2 + 1, w - 1), y1 = std::min(y * 2 + 1, h - 1);
      d[((size_t)y * w2 + x) * 3 + c] = 0.25f * (s[((size_t)y * 2 * w + x * 2) * 3 + c] + s[((size_t)y * 2 * w + x1) * 3 + c] + s[((size_t)y1 * w + x * 2) * 3 + c] + s[((size_t)y1 * w + x1) * 3 + c]); }
}
static inline void bil(const std::vector<float>& s, int w, int h, float fx, float fy, float* o) {
  fx = clampf(fx, 0, w - 1.001f); fy = clampf(fy, 0, h - 1.001f); int x = (int)fx, y = (int)fy; float ax = fx - x, ay = fy - y; int x1 = std::min(x + 1, w - 1), y1 = std::min(y + 1, h - 1);
  for (int c = 0; c < 3; c++) o[c] = lerpf(lerpf(s[((size_t)y * w + x) * 3 + c], s[((size_t)y * w + x1) * 3 + c], ax), lerpf(s[((size_t)y1 * w + x) * 3 + c], s[((size_t)y1 * w + x1) * 3 + c], ax), ay);
}
static void blur3(std::vector<float>& s, int w, int h) { // small tent blur, keeps the pyramid from looking blocky
  std::vector<float> t(s.size());
  for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) for (int c = 0; c < 3; c++) { int xa = std::max(x - 1, 0), xb = std::min(x + 1, w - 1); t[((size_t)y * w + x) * 3 + c] = 0.25f * s[((size_t)y * w + xa) * 3 + c] + 0.5f * s[((size_t)y * w + x) * 3 + c] + 0.25f * s[((size_t)y * w + xb) * 3 + c]; }
  for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) for (int c = 0; c < 3; c++) { int ya = std::max(y - 1, 0), yb = std::min(y + 1, h - 1); s[((size_t)y * w + x) * 3 + c] = 0.25f * t[((size_t)ya * w + x) * 3 + c] + 0.5f * t[((size_t)y * w + x) * 3 + c] + 0.25f * t[((size_t)yb * w + x) * 3 + c]; }
}
static inline float tone(float x) { x = fmaxf(x, 0); return clampf((x * (2.51f * x + 0.03f)) / (x * (2.43f * x + 0.59f) + 0.14f), 0, 1); }
static inline float oetf(float x) { return x <= 0.0031308f ? 12.92f * x : 1.055f * powf(x, 1 / 2.4f) - 0.055f; }

struct Look { float exposure, lid, fade, white; int shot; u32 seed; bool raw; float dv = 0, soft = 0; };
static void develop(std::vector<float>& img, int W, int H, const Look& L, std::vector<uint8_t>& out) {
  size_t N = (size_t)W * H; out.resize(N * 3);
  if (L.raw) { for (size_t i = 0; i < N * 3; i++) out[i] = (uint8_t)(clampf(oetf(clampf(img[i], 0, 1)), 0, 1) * 255 + 0.5f); return; }
  float ex = L.exposure * powf(2.0f, 5.5f * L.white); const float hiClip = L.shot == 4 ? 5.0f : 60.0f; // the troffers are far over: clipped lower, or the lateral colour paints a yellow rim on them
  for (size_t i = 0; i < N * 3; i++) img[i] = fminf(img[i] * ex, hiClip);
  // bloom: a pyramid of soft copies added back; the bright sky and the sun on water spill a little
  std::vector<std::vector<float>> pyr; std::vector<int> pw_, ph_; { std::vector<float> cur = img; int w = W, h = H;
    for (int l = 0; l < 7 && w > 8 && h > 8; l++) { std::vector<float> d; int w2, h2; boxDown(cur, w, h, d, w2, h2); blur3(d, w2, h2); pyr.push_back(d); pw_.push_back(w2); ph_.push_back(h2); cur = d; w = w2; h = h2; } }
  static const float bw[7] = {0.012f, 0.016f, 0.020f, 0.022f, 0.022f, 0.020f, 0.018f}; float bsum = 0; for (size_t l = 0; l < pyr.size(); l++) bsum += bw[l];
  float haze = L.shot == 4 ? 2.6f : 1.0f; // the fevered eye smears light more
  std::vector<float> src0 = img; uint8_t* o = out.data(); const std::vector<std::vector<float>>* pyrP = &pyr; const int* pw = pw_.data(); const int* ph = ph_.data(); const std::vector<float>* srcP = &src0; size_t nl = pyr.size();
  dispatch_apply((size_t)H, dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^(size_t yy) { int y = (int)yy;
    for (int x = 0; x < W; x++) {
      float nx = (x + 0.5f) / W * 2 - 1, ny = ((y + 0.5f) / H * 2 - 1) * H / W; float r2 = nx * nx + ny * ny;
      // lateral colour: red and blue land at slightly different magnifications
      float ca = (L.shot == 4 ? 0.0007f : 0.0016f) * r2; float c[3]; float t3[3];
      float fx = x, fy = y, cx = (W - 1) * 0.5f, cy = (H - 1) * 0.5f;
      bil(*srcP, W, H, cx + (fx - cx) * (1 + ca), cy + (fy - cy) * (1 + ca), t3); c[0] = t3[0];
      c[1] = (*srcP)[((size_t)y * W + x) * 3 + 1];
      if (L.dv > 0) { float g3[3]; bil(*srcP, W, H, fx + L.dv * W, fy + 0.35f * L.dv * W, g3); for (int k = 0; k < 3; k++) c[k] = 0.64f * c[k] + 0.36f * g3[k]; } // the second, drifting image of a fevered eye
      if (L.soft > 0 && nl > 1) { float g3[3]; bil((*pyrP)[1], pw[1], ph[1], (x + 0.5f) * pw[1] / W - 0.5f, (y + 0.5f) * ph[1] / H - 0.5f, g3); for (int k = 0; k < 3; k++) c[k] = lerpf(c[k], g3[k], L.soft); }
      bil(*srcP, W, H, cx + (fx - cx) * (1 - ca), cy + (fy - cy) * (1 - ca), t3); c[2] = t3[2];
      float b[3] = {0, 0, 0};
      for (size_t l = 0; l < nl; l++) { float s[3]; bil((*pyrP)[l], pw[l], ph[l], (x + 0.5f) * pw[l] / W - 0.5f, (y + 0.5f) * ph[l] / H - 0.5f, s); for (int k = 0; k < 3; k++) b[k] += bw[l] * s[k]; }
      for (int k = 0; k < 3; k++) c[k] = c[k] * (1 - bsum * haze) + b[k] * haze;
      float vig = 1.0f / sqr(1 + 0.20f * r2); vig = lerpf(1, vig, 0.9f);
      // eyelids
      float lid = 1; if (L.lid < 0.999f) { float xx = nx, yn = (y + 0.5f) / H * 2 - 1; float op = L.lid;
        float yU = -op * 1.15f * (1.40f - 0.37f * xx * xx), yL = op * 1.15f * (1.30f - 0.30f * xx * xx); float soft = 0.10f + 0.22f * (1 - op);
        lid = sstep(0, soft, yn - yU) * sstep(0, soft, yL - yn); lid *= lid; }
      float m = vig * lid * L.fade;
      float lumv = 0.2126f * c[0] + 0.7152f * c[1] + 0.0722f * c[2];
      u32 hsh = pcg((u32)(x + y * W) * 3u + L.seed * 7919u); float g1 = (hsh >> 8) * (1.0f / 16777216.0f), g2 = (pcg(hsh) >> 8) * (1.0f / 16777216.0f); float gn = (g1 + g2 - 1.0f);
      for (int k = 0; k < 3; k++) { float v = c[k] * m; v = lerpf(lumv * m, v, 1.06f);            // a touch of saturation before the shoulder
        v = tone(v * 0.9f); v = lerpf(v, 1.0f, sstep(0.75f, 1.0f, L.white));
        v = oetf(v); v += gn * 0.010f * (0.35f + 0.65f * (1 - v)) * L.fade; o[((size_t)y * W + x) * 3 + k] = (uint8_t)(clampf(v, 0, 1) * 255 + 0.5f); }
    } });
}


// ---- guided denoise for the soft-light shots: an edge-stopping a-trous filter on radiance divided by first-hit albedo.
// Guides: albedo and normal passes (first hit, seen through water), and a per-pixel variance from two half-sample buffers.
static inline float lum3(const float* c) { return 0.2126f * c[0] + 0.7152f * c[1] + 0.0722f * c[2]; }
static void denoise(std::vector<float>& img, const std::vector<float>& hA, const std::vector<float>& hB, const std::vector<float>& alb, const std::vector<float>& nrm, int W, int H) {
  size_t N = (size_t)W * H; const float E0 = 0.03f;
  std::vector<float> cur(N * 3), nxt(N * 3), var(N), v2(N);
  for (size_t i = 0; i < N; i++) { float la = 0, lb = 0; for (int c = 0; c < 3; c++) { float k = 1.0f / (alb[i * 3 + c] + E0); cur[i * 3 + c] = img[i * 3 + c] * k; la += (c == 0 ? 0.2126f : c == 1 ? 0.7152f : 0.0722f) * hA[i * 3 + c] * k; lb += (c == 0 ? 0.2126f : c == 1 ? 0.7152f : 0.0722f) * hB[i * 3 + c] * k; }
    var[i] = 0.25f * sqr(la - lb); }
  { // the two-sample variance is itself noisy: spread it (clamped box blur, radius 3, twice)
    for (int pass = 0; pass < 2; pass++) { for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) { float s = 0; int n = 0; for (int d = -3; d <= 3; d++) { int xx = x + d; if (xx < 0 || xx >= W) continue; s += var[(size_t)y * W + xx]; n++; } v2[(size_t)y * W + x] = s / n; }
      for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) { float s = 0; int n = 0; for (int d = -3; d <= 3; d++) { int yy = y + d; if (yy < 0 || yy >= H) continue; s += v2[(size_t)yy * W + x]; n++; } var[(size_t)y * W + x] = s / n; } } }
  { // fireflies: a pixel far brighter than every neighbour is pulled down to the brightest of them
    nxt = cur; for (int y = 1; y < H - 1; y++) for (int x = 1; x < W - 1; x++) { size_t i = (size_t)y * W + x; float l = lum3(&nxt[i * 3]), m = 0; for (int dy = -1; dy <= 1; dy++) for (int dx = -1; dx <= 1; dx++) if (dx || dy) m = fmaxf(m, lum3(&nxt[(i + dy * W + dx) * 3]));
        if (l > 1.5f * m + 1e-3f) { float k = (1.5f * m + 1e-3f) / l; for (int c = 0; c < 3; c++) cur[i * 3 + c] *= k; } } }
  static const float hk[5] = {1 / 16.0f, 1 / 4.0f, 3 / 8.0f, 1 / 4.0f, 1 / 16.0f};
  __block float* curP = cur.data(); __block float* nxtP = nxt.data(); __block float* varP = var.data(); __block float* v2P = v2.data(); const float* aP = alb.data(); const float* nP = nrm.data();
  for (int it = 0; it < 5; it++) { int step = 1 << it;
    dispatch_apply((size_t)H, dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^(size_t yy) { int y = (int)yy;
      for (int x = 0; x < W; x++) { size_t p = (size_t)y * W + x; const float* cp = curP + p * 3; float lp = lum3(cp); float sd = sqrtf(fmaxf(varP[p], 0)) * 3.0f + 0.02f * lp + 1e-4f;
        const float* ap = aP + p * 3; const float* np_ = nP + p * 3; float am = fmaxf(ap[0], fmaxf(ap[1], ap[2]));
        float s[3] = {0, 0, 0}, ws = 0, vs = 0;
        for (int dy = -2; dy <= 2; dy++) { int qy = y + dy * step; if (qy < 0 || qy >= H) continue;
          for (int dx = -2; dx <= 2; dx++) { int qx = x + dx * step; if (qx < 0 || qx >= W) continue; size_t q = (size_t)qy * W + qx;
            const float* cq = curP + q * 3; const float* aq = aP + q * 3; const float* nq = nP + q * 3;
            float dn = sqr(np_[0] - nq[0]) + sqr(np_[1] - nq[1]) + sqr(np_[2] - nq[2]);
            float da = (fabsf(ap[0] - aq[0]) + fabsf(ap[1] - aq[1]) + fabsf(ap[2] - aq[2])) / (am + fmaxf(aq[0], fmaxf(aq[1], aq[2])) + 0.06f);
            float dl = fabsf(lp - lum3(cq));
            float w = hk[dx + 2] * hk[dy + 2] * expf(-dn * 45.0f - sqr(da * 3.2f) - dl / sd);
            s[0] += w * cq[0]; s[1] += w * cq[1]; s[2] += w * cq[2]; ws += w; vs += w * w * varP[q]; } }
        float k = 1.0f / ws; nxtP[p * 3] = s[0] * k; nxtP[p * 3 + 1] = s[1] * k; nxtP[p * 3 + 2] = s[2] * k; v2P[p] = vs * k * k; } });
    float* t = curP; curP = nxtP; nxtP = t; t = varP; varP = v2P; v2P = t; }
  for (size_t i = 0; i < N * 3; i++) img[i] = curP[i] * (alb[i] + E0);
}

static void writePNG(const char* path, const std::vector<uint8_t>& rgb, int W, int H) {
  CGColorSpaceRef cs = CGColorSpaceCreateWithName(kCGColorSpaceSRGB); CGDataProviderRef dp = CGDataProviderCreateWithData(nullptr, rgb.data(), rgb.size(), nullptr);
  CGImageRef im = CGImageCreate(W, H, 8, 24, W * 3, cs, kCGBitmapByteOrderDefault | kCGImageAlphaNone, dp, nullptr, false, kCGRenderingIntentDefault);
  CFURLRef url = CFURLCreateFromFileSystemRepresentation(nullptr, (const UInt8*)path, strlen(path), false);
  CGImageDestinationRef d = CGImageDestinationCreateWithURL(url, CFSTR("public.png"), 1, nullptr); CGImageDestinationAddImage(d, im, nullptr); CGImageDestinationFinalize(d);
  CFRelease(d); CFRelease(url); CGImageRelease(im); CGDataProviderRelease(dp); CGColorSpaceRelease(cs);
}

static const int CUTS[] = {0, 600, 870, 1050, 1080, 1260, 1440};
static const int NF = 1950; // frames the engine can draw (through T_MAP)
static float exposureFor(const Engine& E, int fi, const Frame& F, float selfAvg) {
  float key = F.shot == 4 ? 0.135f : F.shot == 2 ? 0.225f : 0.155f; float avg = selfAvg;
  if (!E.meter.empty() && fi < (int)E.meter.size() && E.meter[fi] > 0) { // the iris lags: one-pole filter over the metered frames, restarted at each cut
    int start = 0; for (int c : CUTS) if (c <= fi) start = c; float tau = F.shot == 1 ? 0.5f : 0.9f; double a = logf(E.meter[start]); for (int f = start + 1; f <= fi; f++) { float k = 1 - expf(-1.0f / (30 * tau)); a += (logf(fmaxf(E.meter[f], 1e-4f)) - a) * k; } avg = expf((float)a); }
  return key / fmaxf(avg, 0.004f);
}

static void timeline(const Engine& E, const char* path) {
  const Sim& S = E.sim; FILE* f = fopen(path, "w"); fprintf(f, "{\n\"fps\":30,\"lift\":%.3f,\"land\":%.3f,\"sting\":%.3f,\n\"steps\":[", T_LIFT, T_LAND, T_STING);
  for (size_t i = 0; i < S.steps.size(); i++) fprintf(f, "%s%.3f", i ? "," : "", S.steps[i]); fprintf(f, "],\n\"bumps\":[");
  for (size_t i = 0; i < S.bumps.size(); i++) fprintf(f, "%s%.3f", i ? "," : "", S.bumps[i]); fprintf(f, "],\n\"dives\":[");
  bool first = true; for (const Larva& L : S.larvae) for (double t = 0; t < 20; t += 1.0 / 30) { double st; if (S.diveAmount(L, t, &st) > 0 && fabs(st - t) < 0.5 / 30 + 1e-9) { fprintf(f, "%s[%.3f,%.3f]", first ? "" : ",", st, len(L.home - S.cam[(int)(std::min(t, 19.9) * FPS * SUB)].p)); first = false; } }
  fprintf(f, "],\n\"speed\":["); for (int fi = 0; fi < 600; fi++) { float sp = S.cDist.at(fi / 30.0f + 0.02f) - S.cDist.at(fi / 30.0f - 0.02f); fprintf(f, "%s%.3f", fi ? "," : "", sp / 0.04f); }
  fprintf(f, "],\n\"mosq\":[");  // per frame: distance to the camera (m), pan (-1 left .. 1 right), radial speed (m/s, positive = receding), wings beating
  for (int fi = 0; fi < 1050; fi++) { int i = fi * SUB; const CamPose& c = S.cam[i]; const MosqPose& m = S.mq[i]; V3 d = m.p - c.p; float dist = len(d); V3 r = norm(cross(norm(c.f), c.u));
    int j = std::min(i + SUB, S.N - 1); float d2 = len(S.mq[j].p - S.cam[j].p); float rv = (d2 - dist) * FPS; if (fabsf(rv) > 30) rv = 0;
    fprintf(f, "%s[%.4f,%.3f,%.3f,%d]", fi ? "," : "", dist, dot(d, r) / fmaxf(dist, 1e-5f), rv, m.wingsOn > 0.5f ? 1 : 0); }
  fprintf(f, "],\n\"cat2\":%.3f,\"paw\":%.3f,\"up\":%.3f,\"map\":%.3f,\n\"steps2\":[", T_CAT2, T_PAW, T_UP, T_MAP);
  for (size_t i = 0; i < S.steps2.size(); i++) fprintf(f, "%s%.3f", i ? "," : "", S.steps2[i]); fprintf(f, "],\n\"dives2\":[");
  first = true; for (const Larva& L : S.larvae2) for (double t = T_CAT2; t < T_UP; t += 1.0 / 30) { double st; if (S.diveAmount(L, t, &st) > 0 && fabs(st - t) < 0.5 / 30 + 1e-9) { fprintf(f, "%s[%.3f,%.3f]", first ? "" : ",", st, len(L.home - S.cam[(int)(t * FPS * SUB)].p)); first = false; } }
  fprintf(f, "]\n}\n"); fclose(f);
}

int main(int argc, char** argv) {
  @autoreleasepool {
    std::string dir = "video"; int W = 960, H = 540, spp = 32, mode = 0, step = 1, dnOn = 1; double still = -1; std::string out; int fa = -1, fb = -1; bool meterPass = false, haveFree = false; float fr[7]; std::string tl, single;
    float tipX = 0.5f, legSign = 1, bDown = -0.30f, bHead = 1; int meterFrom = 0; bool noPaw = false, haveMurk = false; float murkK = -1; bool haveMM = false; float mm[3] = {0, 0, 0}; float murk[3] = {0, 0, 0};
    for (int i = 1; i < argc; i++) { std::string a = argv[i]; auto nx = [&]() { return i + 1 < argc ? argv[++i] : (char*)"0"; };
      if (a == "--still") { still = atof(nx()); out = nx(); } else if (a == "--size") { W = atoi(nx()); H = atoi(nx()); } else if (a == "--spp") spp = atoi(nx()); else if (a == "--dn") dnOn = atoi(nx()); else if (a == "--mode") mode = atoi(nx());
      else if (a == "--frames") { fa = atoi(nx()); fb = atoi(nx()); } else if (a == "--step") step = atoi(nx()); else if (a == "--meter") meterPass = true; else if (a == "--meter-from") { meterPass = true; meterFrom = atoi(nx()); } else if (a == "--nopaw") noPaw = true; else if (a == "--murk") { for (int k = 0; k < 3; k++) murk[k] = atof(nx()); haveMurk = true; } else if (a == "--murkmac") { for (int k = 0; k < 3; k++) mm[k] = atof(nx()); haveMM = true; } else if (a == "--murkk") murkK = atof(nx()); else if (a == "--dir") dir = nx();
      else if (a == "--free") { for (int k = 0; k < 7; k++) fr[k] = atof(nx()); haveFree = true; } else if (a == "--timeline") tl = nx(); else if (a == "--single") single = nx(); else if (a == "--out") out = nx();
      else if (a == "--tip") tipX = atof(nx()); else if (a == "--bdown") bDown = atof(nx()); else if (a == "--bhead") bHead = atof(nx()); else if (a == "--legsign") legSign = atof(nx());
      else { fprintf(stderr, "unknown argument %s\n", a.c_str()); return 1; } }
    Engine E; E.sim.tipX = tipX; E.sim.legSign = legSign; E.sim.biteDown = bDown; E.sim.biteHead = bHead; E.sim.pawEnabled = !noPaw; if (haveMurk) for (int k = 0; k < 3; k++) E.murk[k] = murk[k]; if (murkK >= 0) E.murkK = murkK; if (haveMM) for (int k = 0; k < 3; k++) E.murkMac[k] = mm[k]; E.init((dir + "/src/render.metal").c_str(), (dir + "/work/mosquito.bin").c_str());
    std::string meterPath = dir + "/work/meter.bin";
    if (!tl.empty()) timeline(E, tl.c_str());
    if (meterPass) { E.resize(192, 108); std::vector<float> m(NF, 0), img; double t0 = now(); int from = 0;
      if (meterFrom > 0) { FILE* f = fopen(meterPath.c_str(), "rb"); if (f) { if (fread(m.data(), 4, meterFrom, f) == (size_t)meterFrom) from = meterFrom; fclose(f); } } // keep what the finished shots were exposed with
      for (int fi = from; fi < NF; fi++) { Frame F; E.sim.frame(fi, F); if (F.shot == 3) continue; E.setupFrame(F); E.trace(6, 0, fi + 1, img); m[fi] = logAvg(img); }
      FILE* f = fopen(meterPath.c_str(), "wb"); fwrite(m.data(), 4, m.size(), f); fclose(f); fprintf(stderr, "metered frames %d..%d in %.0f s\n", from, NF, now() - t0); return 0; }
    { FILE* f = fopen(meterPath.c_str(), "rb"); if (f) { E.meter.assign(NF, 0); if (fread(E.meter.data(), 4, NF, f) < 1260) E.meter.clear(); fclose(f); } }
    E.resize(W, H); std::vector<float> img, hA, hB, gAlb, gNrm, trail; int trailFi = -100; std::vector<uint8_t> rgb;
    auto shoot = [&](int fi, double t) { Frame F; E.sim.frame(fi, F); (void)t;
      if (haveFree) { CamPose c; c.p = V3(fr[0], fr[1], fr[2]); V3 tg(fr[3], fr[4], fr[5]); c.f = norm(tg - c.p); c.u = fabsf(c.f.y) > 0.98f ? V3(0, 0, 1) : V3(0, 1, 0); c.hfov = fr[6]; c.focus = len(tg - c.p); c.aper = 0; F.c0 = F.c1 = c; F.lid = 1; F.fade = 1; F.white = 0; F.scene = c.p.x > 100 ? 1 : 0; if (F.scene > 0.5f) F.shot = 4; }
      E.setupFrame(F);
      bool dn = dnOn && mode == 0 && !haveFree;
      if (dn) { int h1 = spp / 2; E.trace(h1, 0, fi + 1, hA); E.trace(spp - h1, 0, fi + 70001, hB); E.trace(24, 1, fi + 1, gAlb); E.trace(24, 2, fi + 1, gNrm);
        img.resize(hA.size()); for (size_t i = 0; i < img.size(); i++) img[i] = (hA[i] * h1 + hB[i] * (spp - h1)) / spp; denoise(img, hA, hB, gAlb, gNrm, W, H); }
      else E.trace(spp, mode, fi + 1, img);
      if (F.shot == 4 && mode == 0 && !haveFree) { // persistence: bright things leave a short trail on a tired retina
        if (trailFi != fi - 1 || trail.size() != img.size()) trail = img; else for (size_t i = 0; i < img.size(); i++) trail[i] = 0.58f * img[i] + 0.42f * trail[i];
        trailFi = fi; img = trail; }
      Look L; L.raw = mode == 1 || mode == 2; L.lid = F.lid; L.fade = F.fade; L.white = F.white; L.shot = F.shot; L.seed = fi + 1; if (F.shot == 4 && !L.raw) { float u = (float)(fi / 30.0 - T_HOSP); float br = 0.5f + 0.5f * sinf(u * 1.5f - 0.5f); float onBag = sstep(3.75f, 4.05f, u) * (1 - sstep(4.6f, 4.9f, u)); L.dv = (0.0035f + 0.0075f * powf(br, 2.0f)) * (1 - 0.8f * onBag); L.soft = (0.10f + 0.22f * powf(br, 2.0f)) * (1 - 0.8f * onBag); }
      L.exposure = exposureFor(E, haveFree ? 100000 : fi, F, L.raw ? 1 : logAvg(img)); develop(img, W, H, L, rgb); };
    if (still >= 0) { double t0 = now(); { int f0 = (int)llround(still * 30); if (f0 >= 1083 && f0 < 1260 && !haveFree) for (int f = f0 - 3; f < f0; f++) shoot(f, f / 30.0); } shoot((int)llround(still * 30), still); writePNG(out.c_str(), rgb, W, H); fprintf(stderr, "t=%.2f  %dx%d  %d spp  %.2f s\n", still, W, H, spp, now() - t0); return 0; }
    if (fa >= 0) {
      auto enc = [&](const std::string& path, int rate) { char cmd[1024]; snprintf(cmd, sizeof(cmd), "/opt/homebrew/bin/ffmpeg -loglevel error -y -f rawvideo -pix_fmt rgb24 -s %dx%d -r %d -i - -vf scale=out_color_matrix=bt709:out_range=tv -c:v libx264 -preset medium -crf 10 -pix_fmt yuv420p -color_primaries bt709 -color_trc bt709 -colorspace bt709 -color_range tv -f mp4 '%s'", W, H, rate, path.c_str()); return popen(cmd, "w"); };
      if (!single.empty()) { FILE* p = enc(single, 30 / step); double t0 = now(); for (int fi = fa; fi < fb; fi += step) { Frame F; E.sim.frame(fi, F); if (F.shot == 3) { rgb.assign((size_t)W * H * 3, 0); } else shoot(fi, fi / 30.0); fwrite(rgb.data(), 1, rgb.size(), p); } pclose(p); fprintf(stderr, "%s in %.0f s\n", single.c_str(), now() - t0); return 0; }
      std::string sd = out.empty() ? dir + "/work/seg" : out; mkdir(sd.c_str(), 0755);
      for (int s = fa / 30; s * 30 < fb; s++) { if ((s >= 35 && s < 36) || (s >= 42 && s < 48)) continue; char name[512], tmp[512]; snprintf(name, sizeof(name), "%s/seg_%03d.mp4", sd.c_str(), s); snprintf(tmp, sizeof(tmp), "%s/tmp_%03d.mp4", sd.c_str(), s);
        struct stat st; if (stat(name, &st) == 0 && st.st_size > 1000) continue; double t0 = now(); FILE* p = enc(tmp, 30);
        for (int fi = s * 30; fi < s * 30 + 30; fi++) { shoot(fi, fi / 30.0); fwrite(rgb.data(), 1, rgb.size(), p); }
        pclose(p); rename(tmp, name); fprintf(stderr, "segment %d done, %.1f s per frame\n", s, (now() - t0) / 30); fflush(stderr); }
      return 0; }
  }
  return 0;
}
