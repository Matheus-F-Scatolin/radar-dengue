/* Prototype 6 "O mergulho": one scroll-driven camera from the warm Pacific down to one block.
   Classic script, no modules or fetch, so the page also works from file://.
   Data: window.OCEAN (ocean.js: NOAA OISST anomaly + GFS wind), window.RD (../shared/data.js),
   window.WORLD (../1-pacific/world.js, Natural Earth 110m). */
(function () {
  "use strict";
  var OCEAN = window.OCEAN, RD = window.RD, WORLD = window.WORLD;
  if (!OCEAN || !RD || !WORLD || !window.d3 || !window.topojson) {
    document.body.insertAdjacentHTML("afterbegin", "<p style='padding:20px;position:relative;z-index:9'>Falha ao carregar dados ou bibliotecas.</p>");
    return;
  }
  var reduce = !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  var $ = function (id) { return document.getElementById(id); };
  var clamp = function (v, a, b) { return Math.max(a === undefined ? 0 : a, Math.min(b === undefined ? 1 : b, v)); };
  var lerp = function (a, b, t) { return a + (b - a) * t; };
  var seg = function (T, a, b) { return clamp((T - a) / (b - a)); };
  var smooth = function (t) { return t * t * (3 - 2 * t); };
  var ease = d3.easeCubicInOut;
  var nf = function (v, d) { return v.toFixed(d === undefined ? 1 : d).replace(".", ","); };
  var EARTH_M = 6371000, DEG = Math.PI / 180;

  var scan = RD.scan, seasons = RD.seasons, caps = RD.capitals;
  var BLOCK = [scan.lon, scan.lat];
  var RING_F = scan.radius_m / scan.image_side_m;          // ring radius as a fraction of the image side
  var MONTHS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
  function fmtDate(iso) { var d = new Date(iso + "T12:00:00Z"); return d.getUTCDate() + " " + MONTHS[d.getUTCMonth()] + " " + d.getUTCFullYear(); }

  /* ---------- copy from data ---------- */
  var sst = OCEAN.sst, wind = OCEAN.wind;
  var d1 = new Date(sst.from + "T12:00:00Z"), d2 = new Date(sst.to + "T12:00:00Z");
  var weekTxt = d1.getUTCDate() + " a " + d2.getUTCDate() + " " + MONTHS[d2.getUTCMonth()];
  var n34 = sst.nino34;
  $("ninoVal").textContent = (n34 >= 0 ? "+" : "−") + nf(Math.abs(n34)) + " °C";
  $("ninoBig").textContent = nf(Math.abs(n34)) + " °C";
  $("ninoSub").textContent = "acima do normal · média de " + weekTxt;
  var strong = seasons.filter(function (s) { return s.band === "strong"; });
  var others = seasons.filter(function (s) { return s.band !== "strong"; }).map(function (s) { return s.capitals_bad; });
  $("strongCounts").textContent = strong.slice(0, -1).map(function (s) { return s.capitals_bad; }).join(", ") + " e " + strong[strong.length - 1].capitals_bad;
  $("otherMedian").textContent = d3.median(others);
  var place = scan.place.replace(/\s*\(example\)\s*/i, "");
  $("place").textContent = "Exemplo: " + place + ". Imagem de " + fmtDate(scan.image_date) + ".";
  $("heat").textContent = (scan.heat_anom_c >= 0 ? "+" : "−") + nf(Math.abs(scan.heat_anom_c)) + " °C";
  $("heatTxt").textContent = "o chão construído aqui é mais quente que " + scan.heat_percentile + "% da área construída num raio de ~10 km (Landsat).";
  $("low").textContent = Math.round(scan.low_ground_share * 100) + "%";
  $("lowTxt").textContent = "da área construída fica a menos de 5 m acima de um córrego (Copernicus DEM).";
  var creditGlobe = "Temperatura do mar: NOAA OISST v2.1, média de " + weekTxt + " " + d2.getUTCFullYear() +
    " · Vento a 10 m: NOAA GFS, " + fmtDate(wind.date) + ", 00 UTC · Mapa: Natural Earth";
  var creditBlock = "Imagem: " + scan.image_source + ", " + fmtDate(scan.image_date) + " · Exemplo: " + place;
  $("footSrc").textContent = creditGlobe + " · " + creditBlock + " · Capitais: InfoDengue e NOAA ONI, análise nossa.";

  /* ---------- season bars ---------- */
  var BW = 340 / seasons.length, BH = 40;
  var bars = d3.select("#bars").selectAll("g").data(seasons).join("g")
    .attr("transform", function (d, i) { return "translate(" + (i * BW) + ",0)"; });
  bars.append("rect").attr("x", 2).attr("width", BW - 4)
    .attr("y", function (d) { return BH - Math.max(1.5, d.capitals_bad / 27 * BH); })
    .attr("height", function (d) { return Math.max(1.5, d.capitals_bad / 27 * BH); }).attr("rx", 1);
  bars.filter(function (d) { return d.band === "strong"; }).append("text")
    .attr("x", BW / 2).attr("y", 54).attr("text-anchor", "middle").text(function (d) { return "▲" + d.season.slice(2, 4); });
  d3.select("#bars").append("text").attr("class", "yr").attr("x", 0).attr("y", 62).text("2009–10");
  d3.select("#bars").append("text").attr("class", "yr").attr("x", 340).attr("y", 62).attr("text-anchor", "end").text("2025–26");
  var lastSi = -1;
  function paintBars(si) {
    if (si === lastSi) return;
    lastSi = si;
    bars.select("rect")
      .attr("fill", function (d, i) { return i === si ? "#FF8A3D" : i < si ? (d.band === "strong" ? "#E8501F" : "#6b5d50") : "rgba(243,239,232,.08)"; });
    var s = seasons[si];
    $("seasonK").textContent = "TEMPORADA " + s.season.replace("-", "–") + (s.band === "strong" ? " · EL NIÑO FORTE" : "");
    $("seasonN").textContent = s.capitals_bad;
    $("seasonTag").style.borderLeftColor = s.band === "strong" ? "#FF8A3D" : "rgba(243,239,232,.3)";
  }

  /* ---------- layout ---------- */
  var W, H, DPR, R0, mobile, zBlock, sideBlock;
  var glC = $("gl"), ovC = $("ov"), paC = $("parts");
  var ov = ovC.getContext("2d"), pa = paC.getContext("2d");
  function layout() {
    W = window.innerWidth; H = window.innerHeight;
    DPR = Math.min(window.devicePixelRatio || 1, 2);
    mobile = W < 820;
    [glC, ovC, paC].forEach(function (c) { c.width = Math.round(W * DPR); c.height = Math.round(H * DPR); });
    R0 = mobile ? Math.min(W * 0.47, H * 0.3) : Math.min(W * 0.27, H * 0.42);
    sideBlock = mobile ? Math.min(W * 1.15, H * 0.6) : Math.min(H * 0.92, W * 0.58);
    zBlock = (sideBlock * EARTH_M / scan.image_side_m) / R0;
    pa.setTransform(1, 0, 0, 1, 0, 0); pa.clearRect(0, 0, paC.width, paC.height);
    buildKeys();
    if (gl) gl.viewport(0, 0, glC.width, glC.height);
  }

  /* ---------- camera keyframes (T = section index + progress through it) ---------- */
  var KEYS;
  function K(T, lon, lat, z, o) {
    return Object.assign({ T: T, c: [lon, lat], z: z, cx: mobile ? 0.5 : 0.63, cy: mobile ? 0.36 : 0.5,
      focus: 0, ocean: 1, part: 1, cap: 0 }, o || {});
  }
  function buildKeys() {
    KEYS = [
      K(0.00, -98, 3, 1),
      K(0.75, -98, 3, 1),
      K(1.30, -142, -1, 1.65, { focus: 1 }),
      K(1.75, -142, -1, 1.65, { focus: 1 }),
      K(2.35, -110, -7, 1.3, { focus: 0.55 }),
      K(2.70, -110, -7, 1.3, { focus: 0.55 }),
      K(3.20, -54, -15, mobile ? 2.6 : 3.1, { ocean: 0.22, part: 0.4, cap: 1 }),
      K(4.00, -54, -15, mobile ? 2.6 : 3.1, { ocean: 0.22, part: 0.4, cap: 1 }),
      K(4.45, BLOCK[0], BLOCK[1], zBlock, { ocean: 0, part: 0, cap: 0, cx: mobile ? 0.5 : 0.66, cy: mobile ? 0.36 : 0.5 }),
      K(9.00, BLOCK[0], BLOCK[1], zBlock, { ocean: 0, part: 0, cap: 0, cx: mobile ? 0.5 : 0.66, cy: mobile ? 0.36 : 0.5 }),
    ];
  }
  function camera(T) {
    var i = 0;
    while (i < KEYS.length - 2 && T > KEYS[i + 1].T) i++;
    var a = KEYS[i], b = KEYS[i + 1];
    var t = ease(seg(T, a.T, b.T));
    var dive = b.z / a.z > 50;                       // the long zoom: aim first, then fall
    var tc = dive ? ease(clamp(seg(T, a.T, b.T) * 1.7)) : t;
    var c = d3.geoInterpolate(a.c, b.c)(tc);
    var z = Math.exp(lerp(Math.log(a.z), Math.log(b.z), t));
    return { c: c, z: z, R: R0 * z, cx: lerp(a.cx, b.cx, t) * W, cy: lerp(a.cy, b.cy, t) * H,
      focus: lerp(a.focus, b.focus, t), ocean: lerp(a.ocean, b.ocean, t), part: lerp(a.part, b.part, t), cap: lerp(a.cap, b.cap, t) };
  }

  /* ---------- WebGL globe: SST anomaly sampled per pixel ---------- */
  var gl = glC.getContext("webgl", { premultipliedAlpha: true, alpha: true, antialias: false });
  var glReady = false, U = {};
  var VS = "attribute vec2 p; void main(){ gl_Position = vec4(p, 0.0, 1.0); }";
  var FS = [
    "precision highp float;",
    "uniform vec2 u_c; uniform float u_R, u_lon0, u_lat0, u_focus, u_ocean, u_time, u_alpha;",
    "uniform sampler2D u_tex;",
    "const float PI = 3.14159265;",
    "vec3 ramp(float a){",
    "  vec3 c0 = vec3(.310,.702,.784), c1 = vec3(.122,.333,.408), c2 = vec3(.078,.090,.098), c3 = vec3(.20,.105,.07),",
    "       c4 = vec3(.47,.17,.075), c5 = vec3(.91,.314,.122), c6 = vec3(1.0,.62,.30), c7 = vec3(1.0,.93,.80);",
    "  if (a < -1.5) return mix(c0, c1, clamp((a + 3.0) / 1.5, 0.0, 1.0));",
    "  if (a < 0.0) return mix(c1, c2, (a + 1.5) / 1.5);",
    "  if (a < 1.0) return mix(c2, c3, a);",
    "  if (a < 2.0) return mix(c3, c4, a - 1.0);",
    "  if (a < 3.0) return mix(c4, c5, a - 2.0);",
    "  if (a < 4.0) return mix(c5, c6, a - 3.0);",
    "  return mix(c6, c7, clamp(a - 4.0, 0.0, 1.0));",
    "}",
    "void main(){",
    "  vec2 p = (gl_FragCoord.xy - u_c) / u_R;",
    "  float r2 = dot(p, p);",
    "  if (r2 > 1.0) discard;",
    "  float pz = sqrt(1.0 - r2);",
    "  float cl = cos(u_lat0), sl = sin(u_lat0);",
    "  float x = pz * cl - p.y * sl;",
    "  float z = p.y * cl + pz * sl;",
    "  float lon = atan(p.x, x) + u_lon0;",
    "  float lat = asin(clamp(z, -1.0, 1.0));",
    "  vec4 t = texture2D(u_tex, vec2(fract((lon + PI) / (2.0 * PI)), (PI / 2.0 - lat) / PI));",
    "  float a = t.r * 255.0 / 25.4 - 5.0;",
    "  float lonD = mod(degrees(lon) + 180.0, 360.0) - 180.0, latD = degrees(lat);",
    "  vec2 q = max(vec2(abs(lonD + 145.0) - 25.0, abs(latD) - 5.0), 0.0);",
    "  float spot = exp(-dot(q, q) / (2.0 * 16.0 * 16.0));",
    "  float dim = mix(1.0, 0.28 + 0.72 * spot, u_focus);",
    "  vec3 sea = ramp(a);",
    "  float hot = smoothstep(1.2, 3.5, a) * spot * u_focus;",
    "  sea += vec3(1.0, .42, .12) * hot * (0.16 + 0.12 * sin(u_time * 2.0 - lonD * 0.22));",
    "  sea = mix(vec3(.075, .078, .082), sea, u_ocean);",
    "  vec3 land = vec3(.118, .106, .094);",
    "  vec3 col = mix(land, sea, t.g) * dim;",
    "  col *= 0.5 + 0.5 * pz;",
    "  col += vec3(.30, .36, .42) * pow(1.0 - pz, 4.0) * 0.5;",
    "  gl_FragColor = vec4(col * u_alpha, u_alpha);",
    "}"].join("\n");
  function initGL() {
    if (!gl) return;
    function sh(type, src) { var s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s)); return s; }
    var prog = gl.createProgram();
    gl.attachShader(prog, sh(gl.VERTEX_SHADER, VS)); gl.attachShader(prog, sh(gl.FRAGMENT_SHADER, FS));
    gl.linkProgram(prog); gl.useProgram(prog);
    var buf = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
    var loc = gl.getAttribLocation(prog, "p"); gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    ["u_c", "u_R", "u_lon0", "u_lat0", "u_focus", "u_ocean", "u_time", "u_alpha", "u_tex"].forEach(function (n) { U[n] = gl.getUniformLocation(prog, n); });
    var img = new Image();
    img.onload = function () {
      var c = document.createElement("canvas"); c.width = sst.w; c.height = sst.h;
      var cx = c.getContext("2d"); cx.drawImage(img, 0, 0);
      var src = cx.getImageData(0, 0, sst.w, sst.h).data, px = new Uint8Array(sst.w * sst.h * 4);
      for (var i = 0; i < sst.w * sst.h; i++) {
        var v = src[i * 4], land = v === 255;
        px[i * 4] = land ? 127 : v; px[i * 4 + 1] = land ? 0 : 255; px[i * 4 + 2] = 0; px[i * 4 + 3] = 255;
      }
      var tex = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, sst.w, sst.h, 0, gl.RGBA, gl.UNSIGNED_BYTE, px);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      gl.uniform1i(U.u_tex, 0);
      glReady = true;
    };
    img.src = sst.uri;
  }
  function drawGL(cam, time, alpha) {
    if (!glReady) return;
    gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
    if (alpha <= 0.001) return;
    gl.uniform2f(U.u_c, cam.cx * DPR, (H - cam.cy) * DPR);
    gl.uniform1f(U.u_R, cam.R * DPR);
    gl.uniform1f(U.u_lon0, cam.c[0] * DEG); gl.uniform1f(U.u_lat0, cam.c[1] * DEG);
    gl.uniform1f(U.u_focus, cam.focus); gl.uniform1f(U.u_ocean, cam.ocean);
    gl.uniform1f(U.u_time, time); gl.uniform1f(U.u_alpha, alpha);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
  }

  /* ---------- vector overlay: coasts, borders, graticule, Niño box, capitals ---------- */
  var land = topojson.feature(WORLD, WORLD.objects.countries);
  var borders = topojson.mesh(WORLD, WORLD.objects.countries, function (a, b) { return a !== b; });
  var graticule = d3.geoGraticule10();
  var box = { type: "LineString", coordinates: [] };
  (function () {
    var c = box.coordinates, x;
    for (x = -170; x <= -120; x++) c.push([x, 5]);
    for (x = -120; x >= -170; x--) c.push([x, -5]);
    c.push([-170, 5]);
  })();
  var proj = d3.geoOrthographic().clipAngle(90).precision(0.3);
  var path = d3.geoPath(proj, ov);
  var capVal = caps.map(function () { return 0; });

  function drawOverlay(cam, time, T, si) {
    ov.setTransform(DPR, 0, 0, DPR, 0, 0);
    ov.clearRect(0, 0, W, H);
    var globeA = 1 - smooth(seg(Math.log(cam.z), Math.log(zBlock / 40), Math.log(zBlock / 3)));
    drawReticle(cam, time, T);
    if (globeA <= 0.001) return globeA;
    ov.globalAlpha = globeA;
    // atmosphere
    var g = ov.createRadialGradient(cam.cx, cam.cy, cam.R * 0.98, cam.cx, cam.cy, cam.R * 1.12);
    g.addColorStop(0, "rgba(140,170,190,.16)"); g.addColorStop(1, "rgba(140,170,190,0)");
    ov.fillStyle = g; ov.beginPath(); ov.arc(cam.cx, cam.cy, cam.R * 1.12, 0, 2 * Math.PI); ov.fill();
    // graticule
    ov.beginPath(); path(graticule); ov.strokeStyle = "rgba(243,239,232,.05)"; ov.lineWidth = 0.6; ov.stroke();
    // land tint + coasts + borders
    ov.beginPath(); path(land); ov.fillStyle = "rgba(20,18,16,.55)"; ov.fill();
    ov.strokeStyle = "rgba(243,239,232,.32)"; ov.lineWidth = 0.7; ov.stroke();
    ov.beginPath(); path(borders); ov.strokeStyle = "rgba(243,239,232,.12)"; ov.lineWidth = 0.5; ov.stroke();
    // Niño 3.4 box
    if (cam.focus > 0.02) {
      ov.save();
      ov.globalAlpha = globeA * clamp(cam.focus * 1.4);
      ov.beginPath(); path(box);
      ov.shadowColor = "rgba(255,138,61,.9)"; ov.shadowBlur = 14;
      ov.strokeStyle = "#FF8A3D"; ov.lineWidth = 1.6;
      ov.setLineDash([6, 5]); ov.lineDashOffset = reduce ? 0 : -time * 18;
      ov.stroke();
      ov.restore();
    }
    // capitals as light pillars
    if (cam.cap > 0.02) {
      var s = seasons[si];
      ov.save();
      ov.globalAlpha = globeA * cam.cap;
      var colH = mobile ? 34 : 46;
      caps.forEach(function (c, i) {
        capVal[i] += ((c.bad[si] ? 1 : 0) - capVal[i]) * (reduce ? 1 : 0.14);
        if (d3.geoDistance([c.lon, c.lat], cam.c) > Math.PI / 2 - 0.05) return;
        var p = proj([c.lon, c.lat]), v = capVal[i];
        ov.fillStyle = "rgba(243,239,232,.45)";
        ov.beginPath(); ov.arc(p[0], p[1], 1.8, 0, 2 * Math.PI); ov.fill();
        if (v > 0.02) {
          var h = colH * v, hot = s.band === "strong";
          var lg = ov.createLinearGradient(0, p[1], 0, p[1] - h);
          lg.addColorStop(0, hot ? "rgba(255,138,61,.95)" : "rgba(232,80,31,.85)"); lg.addColorStop(1, "rgba(232,80,31,0)");
          ov.fillStyle = lg; ov.fillRect(p[0] - 1.6, p[1] - h, 3.2, h);
          ov.shadowColor = "rgba(255,120,40,.95)"; ov.shadowBlur = hot ? 18 : 10;
          ov.fillStyle = hot ? "#FFE2B0" : "#FF8A3D";
          ov.beginPath(); ov.arc(p[0], p[1], 2.2 + 2.4 * v, 0, 2 * Math.PI); ov.fill();
          ov.shadowBlur = 0;
        }
      });
      ov.restore();
    }
    ov.globalAlpha = 1;
    return globeA;
  }

  // During the dive: a lock-on bracket around the 500 m block, so the fall has a target
  function drawReticle(cam, time, T) {
    var a = seg(T, 3.98, 4.08) * (1 - seg(T, 4.36, 4.46));
    if (a <= 0.001) return;
    var p = proj(BLOCK), side = scan.image_side_m * cam.R / EARTH_M;
    var hs = Math.max(side / 2, 22) + 10 * (1 - seg(T, 3.98, 4.2)), k = Math.min(16, hs * 0.5);
    ov.save();
    ov.globalAlpha = a;
    ov.strokeStyle = "#3FC1C9"; ov.lineWidth = 1.4; ov.shadowColor = "rgba(63,193,201,.8)"; ov.shadowBlur = 10;
    ov.beginPath();
    [[-1, -1], [1, -1], [1, 1], [-1, 1]].forEach(function (d) {
      var x = p[0] + d[0] * hs, y = p[1] + d[1] * hs;
      ov.moveTo(x, y - d[1] * k); ov.lineTo(x, y); ov.lineTo(x - d[0] * k, y);
    });
    ov.stroke();
    // radar ping
    var ph = reduce ? 0.5 : (time * 0.8) % 1;
    ov.globalAlpha = a * (1 - ph) * 0.8; ov.shadowBlur = 0;
    ov.beginPath(); ov.arc(p[0], p[1], 6 + ph * 60, 0, 2 * Math.PI); ov.stroke();
    ov.globalAlpha = a; ov.fillStyle = "#3FC1C9";
    ov.beginPath(); ov.arc(p[0], p[1], 2.5, 0, 2 * Math.PI); ov.fill();
    ov.font = "600 11px 'JetBrains Mono', monospace"; ov.fillStyle = "rgba(243,239,232,.9)";
    ov.fillText("UM QUARTEIRÃO · 500 M", p[0] + hs + 12, p[1] - hs + 10);
    ov.fillStyle = "rgba(201,194,182,.8)";
    ov.fillText(place.toUpperCase(), p[0] + hs + 12, p[1] - hs + 26);
    ov.restore();
  }

  /* ---------- wind particles ---------- */
  var U8 = function (b64) { var s = atob(b64), a = new Int8Array(s.length); for (var i = 0; i < s.length; i++) a[i] = s.charCodeAt(i) << 24 >> 24; return a; };
  var WU = U8(wind.u), WV = U8(wind.v), WW = wind.w, WH = wind.h;
  function windAt(lon, lat) {
    var x = ((lon + 180) % 360 + 360) % 360, y = clamp(90 - lat, 0, WH - 1.001);
    var x0 = Math.floor(x), y0 = Math.floor(y), fx = x - x0, fy = y - y0, x1 = (x0 + 1) % WW;
    var i00 = y0 * WW + x0, i10 = y0 * WW + x1, i01 = (y0 + 1) * WW + x0, i11 = (y0 + 1) * WW + x1;
    var u = (WU[i00] * (1 - fx) + WU[i10] * fx) * (1 - fy) + (WU[i01] * (1 - fx) + WU[i11] * fx) * fy;
    var v = (WV[i00] * (1 - fx) + WV[i10] * fx) * (1 - fy) + (WV[i01] * (1 - fx) + WV[i11] * fx) * fy;
    return [u * wind.scale, v * wind.scale];
  }
  var NP = 0, P = [];
  function spawn(p, cam) {
    for (var k = 0; k < 6; k++) {
      var a = Math.random() * 2 * Math.PI, r = Math.sqrt(Math.random()) * cam.R;
      var sx = cam.cx + r * Math.cos(a), sy = cam.cy + r * Math.sin(a);
      if (sx < -20 || sx > W + 20 || sy < -20 || sy > H + 20) continue;
      var ll = proj.invert([sx, sy]);
      if (ll && isFinite(ll[0])) { p.lon = ll[0]; p.lat = ll[1]; p.age = 0; p.max = 50 + Math.random() * 90; return true; }
    }
    p.age = p.max = 0; return false;
  }
  function initParticles() {
    NP = reduce ? 0 : Math.round(clamp(W * H / 260, 1500, 5200));
    P = [];
    for (var i = 0; i < NP; i++) P.push({ lon: 0, lat: 0, age: 1, max: 0 });
  }
  var lastCam = null;
  var BUCKETS = [0.18, 0.36, 0.6, 0.9];
  function drawParticles(cam, alpha) {
    var moved = !lastCam || Math.abs(cam.R - lastCam.R) / cam.R > 0.003 || d3.geoDistance(cam.c, lastCam.c) > 0.0008 ||
      Math.abs(cam.cx - lastCam.cx) > 0.5;
    lastCam = cam;
    pa.setTransform(DPR, 0, 0, DPR, 0, 0);
    pa.globalCompositeOperation = "destination-in";
    pa.fillStyle = "rgba(0,0,0," + (moved ? 0.6 : 0.92) + ")";
    pa.fillRect(0, 0, W, H);
    pa.globalCompositeOperation = "source-over";
    if (alpha <= 0.01 || !NP) { if (alpha <= 0.01) pa.clearRect(0, 0, W, H); return; }
    var k = 0.028 / Math.pow(cam.z, 0.75);
    var paths = BUCKETS.map(function () { return []; });
    for (var i = 0; i < NP; i++) {
      var p = P[i];
      if (p.age++ >= p.max) { spawn(p, cam); continue; }
      var w = windAt(p.lon, p.lat), sp = Math.hypot(w[0], w[1]);
      var a = proj([p.lon, p.lat]);
      var nlon = p.lon + w[0] * k / Math.max(0.2, Math.cos(p.lat * DEG)), nlat = clamp(p.lat + w[1] * k, -89, 89);
      if (!a || d3.geoDistance([nlon, nlat], cam.c) > Math.PI / 2 - 0.02) { p.age = p.max; continue; }
      var b = proj([nlon, nlat]);
      p.lon = nlon; p.lat = nlat;
      var bi = sp < 3 ? 0 : sp < 6 ? 1 : sp < 10 ? 2 : 3;
      paths[bi].push(a[0], a[1], b[0], b[1]);
    }
    pa.lineWidth = 0.9; pa.lineCap = "round";
    for (var j = 0; j < BUCKETS.length; j++) {
      var arr = paths[j]; if (!arr.length) continue;
      pa.strokeStyle = "rgba(250,246,238," + (BUCKETS[j] * alpha).toFixed(3) + ")";
      pa.beginPath();
      for (var m = 0; m < arr.length; m += 4) { pa.moveTo(arr[m], arr[m + 1]); pa.lineTo(arr[m + 2], arr[m + 3]); }
      pa.stroke();
    }
  }

  /* ---------- the block: aerial, 500 m ring, the flight, the scan ---------- */
  var blockEl = $("block"), sweepEl = $("sweep"), mosqEl = $("mosq");
  var bsvg = d3.select("#bsvg").attr("viewBox", "0 0 1000 1000").attr("preserveAspectRatio", "none");
  var ringR = RING_F * 1000;
  var ring = bsvg.append("circle").attr("cx", 500).attr("cy", 500).attr("r", ringR).attr("fill", "none")
    .attr("stroke", "#F3EFE8").attr("stroke-width", 1.6).attr("vector-effect", "non-scaling-stroke").attr("stroke-dasharray", "4 6");
  var ringLen = 2 * Math.PI * ringR;
  var ringFill = bsvg.insert("circle", ":first-child").attr("cx", 500).attr("cy", 500).attr("r", ringR)
    .attr("fill", "rgba(10,9,8,.0)");
  var ringLbl = bsvg.append("text").attr("x", 500).attr("y", 500 - ringR - 12).attr("text-anchor", "middle")
    .attr("fill", "#F3EFE8").attr("font-family", "JetBrains Mono, monospace").attr("font-size", 22).attr("letter-spacing", "3").text("500 m");
  var you = bsvg.append("g").attr("transform", "translate(500,500)");
  you.append("circle").attr("r", 9).attr("fill", "#E8501F").attr("stroke", "#fff").attr("stroke-width", 2).attr("vector-effect", "non-scaling-stroke");

  // the flight: a seeded wander from a water tank that stays inside the ring
  var tank = scan.sites.filter(function (s) { return s.kind === "tank"; }).sort(function (a, b) { return a.dist_m - b.dist_m; })[0] || scan.sites[0];
  var rng = d3.randomLcg(7);
  var mPerU = scan.image_side_m / 1000;
  var pts = [[tank.x * 1000, tank.y * 1000]], hd = rng() * 2 * Math.PI;
  for (var s = 0; s < 46; s++) {
    var last = pts[pts.length - 1], tries = 0, nx, ny;
    do {
      hd += (rng() - 0.5) * 1.6;
      nx = last[0] + Math.cos(hd) * 22; ny = last[1] + Math.sin(hd) * 22;
      tries++;
    } while (Math.hypot(nx - 500, ny - 500) > ringR * 0.86 && tries < 20);
    pts.push([nx, ny]);
  }
  var flight = bsvg.append("path").attr("d", d3.line().curve(d3.curveCatmullRom.alpha(0.5))(pts)).attr("fill", "none")
    .attr("stroke", "rgba(243,239,232,.75)").attr("stroke-width", 1.4).attr("stroke-dasharray", "2 5").attr("vector-effect", "non-scaling-stroke");
  var flightNode = flight.node(), flightLen = flightNode.getTotalLength();
  var tankMark = bsvg.append("g").attr("transform", "translate(" + pts[0][0] + "," + pts[0][1] + ")").attr("opacity", 0);
  tankMark.append("rect").attr("x", -8).attr("y", -8).attr("width", 16).attr("height", 16).attr("rx", 2)
    .attr("fill", "#1F8A94").attr("stroke", "#fff").attr("stroke-width", 2).attr("vector-effect", "non-scaling-stroke");
  tankMark.append("text").attr("x", 16).attr("y", 6).attr("fill", "#fff").attr("font-size", 20).attr("font-family", "Inter, sans-serif")
    .attr("font-weight", 600).attr("paint-order", "stroke").attr("stroke", "rgba(0,0,0,.7)").attr("stroke-width", 4).text("caixa-d'água");

  // scan pins (pools and tanks; tarps stay off, see docs/decisions.md 19 Nov)
  var pins = scan.sites.filter(function (s) { return s.kind === "pool" || s.kind === "tank"; }).map(function (s) {
    var dx = s.x - 0.5, dy = s.y - 0.5;
    return Object.assign({ ang: (Math.atan2(dx, -dy) / DEG + 360) % 360 }, s);
  });
  var pinSel = bsvg.append("g").selectAll("g").data(pins).join("g")
    .attr("transform", function (d) { return "translate(" + d.x * 1000 + "," + d.y * 1000 + ")"; }).attr("opacity", 0);
  pinSel.append("circle").attr("class", "halo").attr("r", 16).attr("fill", "none").attr("stroke", "#3FC1C9").attr("stroke-width", 1.5)
    .attr("vector-effect", "non-scaling-stroke");
  pinSel.each(function (d) {
    var g = d3.select(this);
    if (d.kind === "pool") g.append("circle").attr("r", 7).attr("fill", "#1F8A94").attr("stroke", "#fff").attr("stroke-width", 1.6).attr("vector-effect", "non-scaling-stroke");
    else g.append("rect").attr("x", -7).attr("y", -7).attr("width", 14).attr("height", 14).attr("rx", 2).attr("fill", "#1F8A94").attr("stroke", "#fff").attr("stroke-width", 1.6).attr("vector-effect", "non-scaling-stroke");
  });
  sweepEl.style.left = (50 - RING_F * 100) + "%"; sweepEl.style.top = (50 - RING_F * 100) + "%";
  sweepEl.style.width = sweepEl.style.height = (RING_F * 200) + "%";

  function drawBlock(cam, T) {
    var side = scan.image_side_m * cam.R / EARTH_M;
    var a = smooth(seg(Math.log(cam.z), Math.log(zBlock / 40), Math.log(zBlock / 4)));
    blockEl.style.opacity = a;
    if (a <= 0.001) { blockEl.style.visibility = "hidden"; mosqEl.style.opacity = 0; return; }
    blockEl.style.visibility = "visible";
    blockEl.style.width = blockEl.style.height = side.toFixed(1) + "px";
    blockEl.style.transform = "translate3d(" + (cam.cx - side / 2).toFixed(1) + "px," + (cam.cy - side / 2).toFixed(1) + "px,0)";
    // ring draws, then the flight, then the sweep
    var tr = seg(T, 4.38, 4.5);
    ring.attr("stroke-dasharray", tr < 1 ? (ringLen * tr) + " " + ringLen : "4 6").attr("opacity", tr > 0 ? 1 : 0);
    ringLbl.attr("opacity", seg(T, 4.45, 4.52));
    var tf = seg(T, 4.5, 4.88);
    tankMark.attr("opacity", seg(T, 4.45, 4.5) * (1 - seg(T, 5.0, 5.1)));
    var L = flightLen * ease(tf);
    flight.attr("opacity", tf > 0 ? 1 - seg(T, 5.0, 5.1) : 0);
    flightNode.setAttribute("stroke-dasharray", dashUpTo(L));
    var mA = tf > 0 && T < 5.05 ? 1 - seg(T, 4.95, 5.05) : 0;
    mosqEl.style.opacity = mA;
    var meterA = clamp(seg(T, 4.48, 4.54) * (1 - seg(T, 4.95, 5.03)));
    $("meter").style.opacity = meterA;
    if (mA > 0) {
      var pt = flightNode.getPointAtLength(L), pt2 = flightNode.getPointAtLength(Math.min(flightLen, L + 2));
      var ang = Math.atan2(pt2.y - pt.y, pt2.x - pt.x) / DEG;
      mosqEl.style.transform = "translate3d(" + (pt.x / 1000 * side).toFixed(1) + "px," + (pt.y / 1000 * side).toFixed(1) + "px,0) rotate(" + ang.toFixed(1) + "deg)";
      $("meterV").textContent = Math.round(Math.hypot(pt.x - pts[0][0], pt.y - pts[0][1]) * mPerU);
    }
    // the scan: one sweep of the radar, pins appear as it passes
    var ts = seg(T, 5.1, 5.6), deg = ts * 360;
    sweepEl.style.opacity = ts > 0 && ts < 1 ? 1 : 0;
    sweepEl.style.setProperty("--a", (deg - 360) + "deg");
    var nPool = 0, nTank = 0;
    pinSel.attr("opacity", function (d) { var on = ts > 0 && d.ang <= deg; if (on) { if (d.kind === "pool") nPool++; else nTank++; } return on ? 1 : 0; });
    pinSel.select(".halo").attr("r", function (d) { var age = (deg - d.ang) / 40; return 9 + 26 * clamp(age); })
      .attr("opacity", function (d) { return 1 - clamp((deg - d.ang) / 40); });
    ringFill.attr("fill", "rgba(63,193,201," + (0.06 * seg(T, 5.05, 5.2)) + ")");
    $("counts").style.opacity = seg(T, 5.05, 5.12);
    $("cPool").textContent = nPool; $("cTank").textContent = nTank;
  }
  function dashUpTo(L) { return L <= 0 ? "0 " + (flightLen + 10) : dashPattern(L); }
  function dashPattern(L) {
    // a dotted line (2 on, 5 off) that stops at length L
    var on = 2, off = 5, n = Math.floor(L / (on + off)), rest = L - n * (on + off), out = [];
    for (var i = 0; i < n; i++) out.push(on, off);
    out.push(Math.min(on, rest), flightLen + 10);
    return out.join(" ");
  }

  /* ---------- scroll → T ---------- */
  var steps = Array.prototype.slice.call(document.querySelectorAll(".step"));
  function scrollT() {
    var T = 0;
    for (var i = 0; i < steps.length; i++) {
      var r = steps[i].getBoundingClientRect();   // a step's card is centred at T = i + 0.5
      if (r.top <= H * 0.5 || i === 0) T = i + clamp((H * 0.5 - r.top) / r.height);
    }
    return T;
  }

  /* ---------- HUD ---------- */
  var tagN = $("ninoTag"), tagS = $("seasonTag"), legend = $("legend"), credit = $("credit"), coords = $("coords");
  function hud(cam, T, globeA) {
    var c = cam.c;
    var km = W / cam.R * EARTH_M / 1000;   // width of the screen at the centre of view
    var wtxt = km >= 10 ? d3.format(",.0f")(km).replace(/,/g, ".") + " km" : km >= 1 ? nf(km) + " km" : Math.round(km * 1000) + " m";
    coords.textContent = nf(Math.abs(c[1])) + "° " + (c[1] < 0 ? "S" : "N") + " · " + nf(Math.abs(c[0])) + "° " + (c[0] < 0 ? "O" : "L") + " · ↔ " + wtxt;
    legend.style.opacity = clamp(1 - cam.cap * 1.6) * globeA;
    credit.textContent = globeA > 0.5 ? creditGlobe : creditBlock;
    // Niño tag beside the box's east end
    var corner = [-121, 4], vis = d3.geoDistance(corner, c) < Math.PI / 2 - 0.1;
    var tA = vis ? clamp((cam.focus - 0.45) * 2.2) : 0;
    tagN.style.opacity = tA;
    if (tA > 0) {
      var p = proj(corner);
      var x = mobile ? 16 : p[0] + 14, y = mobile ? 64 : p[1] - 92;
      tagN.style.transform = "translate3d(" + x + "px," + y + "px,0)";
    }
    var sA = clamp((cam.cap - 0.6) * 2.5) * globeA;
    tagS.style.opacity = sA;
    if (sA > 0) {
      var q = proj([-33, -4]);
      var sx = mobile ? 16 : Math.min(q[0] + 10, W - 260), sy = mobile ? 64 : q[1] - 100;
      tagS.style.transform = "translate3d(" + sx + "px," + sy + "px,0)";
    }
  }

  /* ---------- loop ---------- */
  var Ts = 0, t0 = performance.now();
  function frame(now) {
    var T = scrollT();
    Ts = reduce ? T : Ts + (T - Ts) * 0.11;
    if (Math.abs(T - Ts) < 0.0004) Ts = T;
    var time = (now - t0) / 1000;
    var cam = camera(Ts);
    proj.scale(cam.R).translate([cam.cx, cam.cy]).rotate([-cam.c[0], -cam.c[1]]);
    var si = Math.min(seasons.length - 1, Math.floor(seg(Ts, 3.25, 3.9) * seasons.length));
    paintBars(si);
    var globeA = drawOverlay(cam, time, Ts, si);
    drawGL(cam, time, globeA);
    drawParticles(cam, cam.part * globeA);
    drawBlock(cam, Ts);
    hud(cam, Ts, globeA);
    requestAnimationFrame(frame);
  }

  layout();
  Ts = scrollT();
  initGL();
  initParticles();
  window.addEventListener("resize", function () { layout(); initParticles(); });
  requestAnimationFrame(frame);
})();
