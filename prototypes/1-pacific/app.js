/* Prototype 1 "Pacific to your block": one scroll-driven camera move.
   Classic scripts only (no modules, no fetch), so the page works from file:// and as a hosted artifact.
   Data: window.RD from ../shared/data.js. Map: window.WORLD from world.js (world-atlas@2.0.2, countries-110m). */
(function () {
  "use strict";
  var RD = window.RD, WORLD = window.WORLD;
  if (!RD || !window.d3 || !window.topojson) {
    document.body.insertAdjacentHTML("afterbegin", "<p style='padding:20px'>Data or d3 failed to load.</p>");
    return;
  }
  var reduce = !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);

  var COL = { bg: "#0F0D0B", globe: "#16130F", ink: "#FAF8F4", heat: "#E8501F", heatSoft: "#F4A57F", grey: "#C9C2B6", muted: "#52514e" };
  var EARTH_M = 6371000;
  var scan = RD.scan, seasons = RD.seasons, caps = RD.capitals;
  var HOLD = seasons.findIndex(function (s) { return s.season === "2023-24"; });
  var RING_F = scan.radius_m / scan.image_side_m;   // 500 m ring radius as a fraction of the image side

  // camera targets (geo centres, [lon, lat])
  var PACIFIC = [-150, -2], BRAZIL = [-53, -14.5], BLOCK = [scan.lon, scan.lat];
  // scroll timeline (T = section index + progress through it)
  var Z0 = 4.0, Z1 = 4.6;          // the zoom from Brazil into the block
  var SCAN_ON = 4.97, SCAN_OFF = 4.88, SWEEP_S = 1.3;

  var clamp = function (v, a, b) { return Math.max(a === undefined ? 0 : a, Math.min(b === undefined ? 1 : b, v)); };
  var lerp = function (a, b, t) { return a + (b - a) * t; };
  var ease = d3.easeCubicInOut, easeOut = d3.easeCubicOut;
  var seg = function (T, a, b) { return clamp((T - a) / (b - a)); };
  var toBrazil = d3.geoInterpolate(PACIFIC, BRAZIL), toBlock = d3.geoInterpolate(BRAZIL, BLOCK);

  /* ---------- static text from data ---------- */
  var place = scan.place.replace(/\s*\(example\)\s*/i, "");
  var strong = seasons.filter(function (s) { return s.band === "strong"; });
  var others = seasons.filter(function (s) { return s.band !== "strong"; }).map(function (s) { return s.capitals_bad; });
  document.getElementById("strongCounts").textContent =
    strong.slice(0, -1).map(function (s) { return s.capitals_bad; }).join(", ") + " and " + strong[strong.length - 1].capitals_bad;
  document.getElementById("otherMedian").textContent = d3.median(others);
  document.getElementById("place").textContent = "Example block: " + place;
  document.getElementById("credit").textContent = "Imagery: " + scan.image_source + ", " + fmtDate(scan.image_date) +
    " · Example block: " + place;
  var sign = scan.heat_anom_c >= 0 ? "+" : "−";
  document.getElementById("heat").textContent = sign + Math.abs(scan.heat_anom_c).toFixed(1) + " °C";
  document.getElementById("heatTxt").textContent = "built ground here runs hotter than " + scan.heat_percentile +
    "% of the built area within ~10 km (Landsat).";
  document.getElementById("low").textContent = Math.round(scan.low_ground_share * 100) + "%";
  document.getElementById("lowTxt").textContent = "of the built ground sits less than 5 m above a stream (Copernicus DEM).";
  document.getElementById("cPool").textContent = scan.counts.pool;
  document.getElementById("cTank").textContent = scan.counts.tank;
  document.getElementById("cTarp").textContent = scan.counts.tarp;

  function fmtDate(iso) {
    var d = new Date(iso + "T12:00:00Z");
    return d.getUTCDate() + " " + ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][d.getUTCMonth()] + " " + d.getUTCFullYear();
  }

  document.getElementById("locate").addEventListener("click", function () {
    location.href = "../../demo/index.html?start=locate";
  });

  /* ---------- season bars (the scrub's timeline) ---------- */
  var BW = 340 / seasons.length, BH = 38;
  var barSel = d3.select("#bars").selectAll("g").data(seasons).join("g")
    .attr("transform", function (d, i) { return "translate(" + (i * BW) + ",0)"; });
  barSel.append("rect").attr("class", "b").attr("x", 2).attr("width", BW - 4)
    .attr("y", function (d) { return BH - Math.max(1, d.capitals_bad / 27 * BH); })
    .attr("height", function (d) { return Math.max(1, d.capitals_bad / 27 * BH); });
  barSel.filter(function (d) { return d.band === "strong"; }).append("text")
    .attr("x", BW / 2).attr("y", 50).attr("text-anchor", "middle").text(function (d) { return "▲ " + d.season.slice(2); });

  function paintBars(si) {
    barSel.select("rect.b")
      .attr("fill", function (d, i) { return i === si ? COL.heat : i < si ? COL.heatSoft : "none"; })
      .attr("fill-opacity", function (d, i) { return i === si ? 1 : 0.45; })
      .attr("stroke", function (d, i) { return i > si ? COL.muted : "none"; })
      .attr("stroke-width", 1);
  }

  /* ---------- scan markers (HTML on the final image box) ---------- */
  var mBox = document.getElementById("markers");
  var sites = scan.sites.slice().sort(function (a, b) { return a.dist_m - b.dist_m; });
  var mEls = sites.map(function (s) {
    var el = document.createElement("div");
    el.className = "m " + s.kind;
    el.style.left = (s.x * 100) + "%";
    el.style.top = (s.y * 100) + "%";
    // pop in when the sweep (radius = easeOutCubic of time) passes the site's distance
    var f = clamp(s.dist_m / scan.radius_m);
    el.style.setProperty("--d", reduce ? "0s" : (SWEEP_S * (1 - Math.cbrt(1 - f))).toFixed(3) + "s");
    el.title = s.kind + ", " + s.dist_m + " m";
    mBox.appendChild(el);
    return el;
  });
  var ringLabel = document.getElementById("ringlabel");
  var lp = 0.5 + (RING_F + 0.045) * Math.SQRT1_2;          // just outside the ring, bottom right (no sites there)
  ringLabel.style.left = (lp * 100) + "%"; ringLabel.style.top = (lp * 100) + "%";

  /* ---------- map + aerial image (all local, no fetch) ---------- */
  var land = null, brazil = null;
  if (WORLD && WORLD.objects) {
    land = topojson.feature(WORLD, WORLD.objects.land);
    var bz = WORLD.objects.countries.geometries.filter(function (g) { return g.id === "076"; })[0];
    brazil = bz ? topojson.feature(WORLD, bz) : null;
  }

  // the aerial, pre-feathered once so its square edge melts into the dark instead of a hard cut
  var aerialC = null;
  var img = new Image();
  img.onload = function () {
    var n = img.naturalWidth, c = document.createElement("canvas");
    c.width = n; c.height = img.naturalHeight;
    var g = c.getContext("2d");
    g.drawImage(img, 0, 0);
    g.globalCompositeOperation = "destination-in";
    var rg = g.createRadialGradient(n / 2, n / 2, n * 0.47, n / 2, n / 2, n * 0.71);
    rg.addColorStop(0, "rgba(0,0,0,1)"); rg.addColorStop(1, "rgba(0,0,0,0)");
    g.fillStyle = rg; g.fillRect(0, 0, n, n);
    aerialC = c;
    request();
  };
  img.src = "../shared/aerial.jpg";

  /* ---------- layout ---------- */
  var canvas = document.getElementById("globe"), ctx = canvas.getContext("2d");
  var proj = d3.geoOrthographic().clipAngle(90);
  var path = d3.geoPath(proj, ctx);
  var grat = d3.geoGraticule10();
  var aer = document.getElementById("aerial");
  var brpanel = document.getElementById("brpanel"), brsrc = document.getElementById("brsrc"), brmsg = document.getElementById("brmsg");
  var heroCard = document.querySelector(".card.hero"), scanCard = document.querySelector("#s-scan .card");
  var sections = Array.prototype.slice.call(document.querySelectorAll("#story > section"));
  var secTop = [], secH = [];
  var W, H, wide, cx, cy0, cy1, R0, R1, R2, S2, PF, P0;

  function resize() {
    var dpr = Math.min(2, window.devicePixelRatio || 1);
    W = window.innerWidth; H = window.innerHeight;
    canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr);
    canvas.style.width = W + "px"; canvas.style.height = H + "px";
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    wide = W >= 900;

    if (wide) {
      var colR = 0.05 * W + Math.min(420, 0.36 * W);           // right edge of the copy column
      var area = W - colR;
      cx = colR + area / 2;
      var A = Math.min(area * 0.95, H * 0.85);
      R0 = A * 0.5; cy0 = H * 0.53;
      R1 = Math.min(A * 1.05, (area / 2 - 24) / 0.36, (H * 0.44) / 0.36); cy1 = H * 0.55;
      S2 = Math.min(H * 0.76, area - 64);
      PF = [cx, H * 0.5];
    } else {
      // phones: fit the globe / map / image into the space the fixed copy leaves free
      var heroTop = heroCard.getBoundingClientRect().top;
      cy0 = Math.min(H * 0.33, heroTop / 2 + 4);
      R0 = Math.min((W - 32) * 0.47, cy0 - 16);
      var hudBot = brsrc.getBoundingClientRect().bottom, msgTop = brmsg.getBoundingClientRect().top;
      cy1 = (hudBot + msgTop) / 2;
      R1 = Math.min((W - 32) * 1.05, ((msgTop - hudBot) / 2 - 10) / 0.36);
      var scanTop = scanCard.getBoundingClientRect().top;
      S2 = Math.max(200, Math.min(W - 32, H * 0.46, scanTop - 18 - 34));
      PF = [W / 2, 18 + S2 / 2];
      cx = W / 2;
    }
    R2 = S2 * EARTH_M / scan.image_side_m;                       // the scale at which the image is S2 px wide

    // where the block sits on the Brazil view: the zoom starts from there
    proj.rotate([-BRAZIL[0], -BRAZIL[1], 0]).scale(R1).translate([cx, cy1]);
    P0 = proj(BLOCK);
    proj.clipExtent([[-40, -40], [W + 40, H + 40]]);

    aer.style.width = S2 + "px"; aer.style.height = S2 + "px";
    aer.style.transform = "translate(" + (PF[0] - S2 / 2).toFixed(1) + "px," + (PF[1] - S2 / 2).toFixed(1) + "px)";

    var y0 = window.scrollY;
    sections.forEach(function (s, i) { var r = s.getBoundingClientRect(); secTop[i] = r.top + y0; secH[i] = r.height; });
  }

  /* ---------- scroll -> T, one rAF per change ---------- */
  var Tcur = 0, Ttarget = 0, raf = 0, t0 = performance.now();
  function readScroll() {
    var y = window.scrollY, T = 0;
    for (var i = 0; i < sections.length; i++) if (y >= secTop[i]) T = i + clamp((y - secTop[i]) / secH[i]);
    Ttarget = T;
    request();
  }
  function request() { if (!raf) raf = requestAnimationFrame(frame); }
  function frame(now) {
    raf = 0;
    var d = Ttarget - Tcur;
    // ease toward the scroll; a far jump (reload restoring the scroll, End key) cuts instead of replaying the story
    Tcur = Math.abs(d) < 0.0005 || Math.abs(d) > 1.5 ? Ttarget : Tcur + d * 0.14;
    var busy = render(Tcur, (now - t0) / 1000, now);
    if (Tcur !== Ttarget || busy) request();
  }

  /* ---------- the camera ---------- */
  // The globe turns on its own before any scroll: a quick settle from the east, then a slow sway.
  function idleLon(t) { return reduce ? 0 : 45 * Math.exp(-t / 1.4) - 10 * Math.sin(2 * Math.PI * t / 44); }

  function applyCamera(T, t) {
    var centre, R, tx, ty, ue = 0;
    if (T < 1.05) {
      var w = 1 - ease(seg(T, 0.12, 1.0));
      centre = [PACIFIC[0] + w * idleLon(t), PACIFIC[1]]; R = R0; tx = cx; ty = cy0;
    } else if (T < Z0) {
      var e = ease(seg(T, 1.05, 1.9));
      centre = toBrazil(e);
      R = Math.exp(lerp(Math.log(R0), Math.log(R1), e));
      tx = cx; ty = lerp(cy0, cy1, e);
    } else {
      // One continuous move: scale in log space with easing, rotation settles on the block in the first half,
      // and the translate is solved every frame so the block itself glides from P0 to PF without a jump.
      ue = ease(seg(T, Z0, Z1));
      centre = toBlock(ease(clamp(ue / 0.5)));
      R = Math.exp(lerp(Math.log(R1), Math.log(R2), ue));
      proj.rotate([-centre[0], -centre[1], 0]).scale(R).translate([0, 0]);
      var q = proj(BLOCK);
      tx = lerp(P0[0], PF[0], ue) - q[0]; ty = lerp(P0[1], PF[1], ue) - q[1];
    }
    proj.rotate([-centre[0], -centre[1], 0]).scale(R).translate([tx, ty]).precision(R > R1 * 6 ? 0 : 0.6);
    return { centre: centre, R: R, ue: ue, p: proj(BLOCK) || PF, side: scan.image_side_m * R / EARTH_M };
  }

  /* ---------- the warm Pacific (illustration, not data) ---------- */
  var streaks = d3.range(16).map(function (i) {
    return { lat: -7 + 14 * ((i * 0.618) % 1), ph: (i * 0.37) % 1, len: 8 + 6 * ((i * 0.41) % 1), sp: 6 + 3 * ((i * 0.53) % 1) };
  });
  function drawAnomaly(cam, t, a) {
    var E = reduce ? -78 : -195 + 117 * easeOut(clamp(t / 2.6));      // the warm tongue spreads east on load
    var pf = reduce ? -999 : -205 + 130 * ((t % 4.5) / 4.5);           // a pulse running east toward the coast
    var breathe = reduce ? 1 : 0.85 + 0.15 * Math.sin(t * 1.6);
    ctx.save();
    ctx.beginPath(); path({ type: "Sphere" }); ctx.clip();
    ctx.globalCompositeOperation = "lighter";
    for (var lon = -200; lon <= -80; lon += 3) {
      var m = clamp((E - lon) / 14);
      if (m <= 0) continue;
      var lat = -1 + 3 * Math.sin((lon + 200) / 20) + (reduce ? 0 : 0.7 * Math.sin(t * 0.9 + lon * 0.15));
      var pt = [lon, lat];
      if (d3.geoDistance(pt, cam.centre) > Math.PI / 2 - 0.05) continue;
      var q = proj(pt); if (!q) continue;
      var k = Math.exp(-Math.pow((lon + 125) / 50, 2));                 // strongest in the central-east Pacific
      var pulse = 0.6 * Math.exp(-Math.pow((lon - pf) / 11, 2)) * (0.4 + 0.6 * k);
      var kk = m * (k * breathe + pulse);
      var rad = cam.R * (0.12 + 0.09 * k) * (1 + (reduce ? 0 : 0.06 * Math.sin(t * 2.3 + lon * 0.4)));
      var g = ctx.createRadialGradient(q[0], q[1], 0, q[0], q[1], rad);
      g.addColorStop(0, "rgba(232,80,31," + (0.30 * kk * a) + ")");
      g.addColorStop(0.45, "rgba(232,80,31," + (0.10 * kk * a) + ")");
      g.addColorStop(1, "rgba(232,80,31,0)");
      ctx.fillStyle = g;
      ctx.beginPath(); ctx.ellipse(q[0], q[1], rad * 1.4, rad, 0, 0, 2 * Math.PI); ctx.fill();
    }
    // faint warm streaks drifting east along the equator, with a little shimmer
    if (!reduce) {
      ctx.lineCap = "round"; ctx.lineWidth = Math.max(1, cam.R / 260);
      streaks.forEach(function (s, i) {
        var x = -200 + ((s.ph * 120 + t * s.sp) % 120);
        if (x > E) return;
        var env = Math.sin(Math.PI * (x + 200) / 120);
        var la = s.lat + 0.8 * Math.sin(t * 1.3 + i);
        ctx.beginPath();
        var started = false;
        for (var j = 0; j <= 4; j++) {
          var p2 = [x + s.len * j / 4, la + 0.5 * Math.sin(t * 2 + j + i)];
          if (d3.geoDistance(p2, cam.centre) > Math.PI / 2 - 0.08) { started = false; continue; }
          var q2 = proj(p2); if (!q2) continue;
          if (started) ctx.lineTo(q2[0], q2[1]); else { ctx.moveTo(q2[0], q2[1]); started = true; }
        }
        ctx.strokeStyle = "rgba(244,165,127," + (0.22 * env * a) + ")";
        ctx.stroke();
      });
    }
    ctx.restore();
    var lq = proj([-128, -24]);
    if (lq) {
      ctx.globalAlpha = a * 0.9;
      ctx.fillStyle = COL.heatSoft; ctx.font = "12px system-ui, sans-serif"; ctx.textAlign = "center";
      ctx.fillText("Pacific running warm (illustration)", lq[0], lq[1]);
      ctx.globalAlpha = 1;
    }
  }

  /* ---------- zoom grid: 1°, 0.1°, 0.01° lat/lon lines stream outward, so the long dive never looks frozen ---------- */
  function drawZoomGrid(cam, a) {
    if (a <= 0.01) return;
    var ppd = cam.R * Math.PI / 180;                               // px per degree of latitude near the centre
    var c = proj.invert([W / 2, H / 2]); if (!c) return;
    var kx = Math.cos(c[1] * Math.PI / 180);
    var hLon = (W / 2 + 40) / (ppd * kx), hLat = (H / 2 + 40) / ppd;
    ctx.lineWidth = 1;
    [1, 0.1, 0.01].forEach(function (step) {
      var sp = step * ppd;
      var al = a * clamp((sp - 24) / 60) * (1 - clamp((sp - 500) / 700));
      if (al <= 0.01) return;
      ctx.strokeStyle = "rgba(250,248,244," + (0.11 * al).toFixed(3) + ")";
      ctx.beginPath();
      var x, q1, q2;
      for (x = Math.floor((c[0] - hLon) / step) * step; x <= c[0] + hLon; x += step) {
        q1 = proj([x, c[1] - hLat]); q2 = proj([x, c[1] + hLat]);
        if (q1 && q2) { ctx.moveTo(q1[0], q1[1]); ctx.lineTo(q2[0], q2[1]); }
      }
      for (x = Math.floor((c[1] - hLat) / step) * step; x <= c[1] + hLat; x += step) {
        q1 = proj([c[0] - hLon, x]); q2 = proj([c[0] + hLon, x]);
        if (q1 && q2) { ctx.moveTo(q1[0], q1[1]); ctx.lineTo(q2[0], q2[1]); }
      }
      ctx.stroke();
    });
  }

  /* ---------- per-frame state ---------- */
  var glow = caps.map(function () { return 0; });
  var hudSeason = document.getElementById("hudSeason"), hudCount = document.getElementById("hudCount"),
      hudFlag = document.getElementById("hudFlag"), hudOni = document.getElementById("hudOni");
  var msgScrub = document.getElementById("msgScrub"), msgHold = document.getElementById("msgHold");
  var lastSi = -2, scanOn = false, scanStart = 0, lastMsg = "";
  var fades = Array.prototype.slice.call(document.querySelectorAll(".card.fade")).map(function (el) {
    var t = el.getAttribute("data-t").split(",");
    return { el: el, a: +t[0], b: +t[1], o: -1 };
  });
  fades.push({ el: brpanel, a: 1.8, b: 4.0, o: -1 });
  var landCol = d3.interpolateRgb("#302A23", "#1B1814");

  function render(T, t, now) {
    var busy = false;
    var cam = applyCamera(T, t);
    var p = cam.p, side = cam.side, ue = cam.ue;
    var globeA = 1 - clamp((side - S2 * 0.25) / (S2 * 0.6));
    var si = T < 1.75 ? -1 : T >= 2.9 ? HOLD : Math.round(seg(T, 2.0, 2.85) * HOLD);

    /* ---- globe ---- */
    ctx.globalAlpha = 1; ctx.globalCompositeOperation = "source-over";
    ctx.fillStyle = COL.bg; ctx.fillRect(0, 0, W, H);
    if (globeA > 0.001) {
      ctx.save();
      ctx.globalAlpha = globeA;
      if (cam.R < Math.max(W, H) * 2) {
        var c0 = proj.translate(), atm = ctx.createRadialGradient(c0[0], c0[1], cam.R * 0.96, c0[0], c0[1], cam.R * 1.12);
        atm.addColorStop(0, "rgba(250,248,244,0.10)"); atm.addColorStop(1, "rgba(250,248,244,0)");
        ctx.fillStyle = atm; ctx.beginPath(); ctx.arc(c0[0], c0[1], cam.R * 1.12, 0, 2 * Math.PI); ctx.fill();
      }
      ctx.beginPath(); path({ type: "Sphere" }); ctx.fillStyle = COL.globe; ctx.fill();
      ctx.beginPath(); path(grat); ctx.strokeStyle = "rgba(250,248,244," + (0.06 * (1 - ue)) + ")"; ctx.lineWidth = 0.8; ctx.stroke();
      if (land) { ctx.beginPath(); path(land); ctx.fillStyle = landCol(ease(seg(ue, 0.1, 0.55))); ctx.fill(); }
      var bA = seg(T, 1.2, 1.8) * (1 - seg(ue, 0, 0.4));
      if (brazil && bA > 0) {
        ctx.beginPath(); path(brazil);
        ctx.fillStyle = "rgba(201,194,182," + (0.10 * bA) + ")"; ctx.fill();
        ctx.strokeStyle = "rgba(201,194,182," + (0.55 * bA) + ")"; ctx.lineWidth = 1; ctx.stroke();
      }

      var nA = 1 - seg(T, 1.1, 1.7);
      if (nA > 0) { drawAnomaly(cam, t, nA); if (!reduce) busy = true; }

      // the 27 capitals
      var dA = seg(T, 1.45, 1.9) * (1 - seg(T, Z0, Z0 + 0.1));
      if (dA > 0) {
        caps.forEach(function (c, i) {
          var target = si >= 0 && c.bad[si] ? 1 : 0;
          glow[i] += (target - glow[i]) * 0.18;
          if (Math.abs(target - glow[i]) < 0.01) glow[i] = target; else busy = true;
          var q = proj([c.lon, c.lat]); if (!q) return;
          var gI = glow[i];
          if (gI > 0.02) {
            var gr = ctx.createRadialGradient(q[0], q[1], 0, q[0], q[1], 18);
            gr.addColorStop(0, "rgba(232,80,31," + (0.55 * gI * dA) + ")"); gr.addColorStop(1, "rgba(232,80,31,0)");
            ctx.fillStyle = gr; ctx.beginPath(); ctx.arc(q[0], q[1], 18, 0, 2 * Math.PI); ctx.fill();
          }
          ctx.beginPath(); ctx.arc(q[0], q[1], 3 + 2.2 * gI, 0, 2 * Math.PI);
          ctx.fillStyle = gI > 0.5 ? "rgba(232,80,31," + dA + ")" : "rgba(201,194,182," + (0.55 * dA) + ")";
          ctx.fill();
        });
      }

      // target reticle on the example block, just before the zoom
      var rA = seg(T, 3.82, 3.95) * (1 - seg(T, Z0, Z0 + 0.08));
      if (rA > 0) {
        ctx.globalAlpha = globeA * rA;
        ctx.strokeStyle = COL.ink; ctx.lineWidth = 1.5;
        ctx.beginPath(); ctx.arc(p[0], p[1], 14, 0, 2 * Math.PI); ctx.stroke();
        ctx.fillStyle = COL.ink; ctx.font = "13px system-ui, sans-serif"; ctx.textAlign = "left";
        ctx.fillText("Belo Horizonte", p[0] + 20, p[1] + 4);
      }
      ctx.restore();
    }

    /* ---- the zoom: the image grows from the point, drawn from the same projection ---- */
    if (T > Z0) {
      var zA = seg(T, Z0, Z0 + 0.05);
      drawZoomGrid(cam, zA * (1 - clamp((side - S2 * 0.3) / (S2 * 0.5))));
      // a soft light around the target so the eye follows it while the land dims
      var hr = Math.max(side * 0.9, 70);
      var halo = ctx.createRadialGradient(p[0], p[1], 0, p[0], p[1], hr);
      halo.addColorStop(0, "rgba(250,248,244," + (0.07 * zA * globeA) + ")"); halo.addColorStop(1, "rgba(250,248,244,0)");
      ctx.fillStyle = halo; ctx.beginPath(); ctx.arc(p[0], p[1], hr, 0, 2 * Math.PI); ctx.fill();

      var imgA = clamp((side - 3) / 30) * zA;
      if (aerialC && imgA > 0) {
        ctx.globalAlpha = imgA;
        ctx.drawImage(aerialC, p[0] - side / 2, p[1] - side / 2, side, side);
        ctx.globalAlpha = 1;
      }
      // a square frame marks the block while the image is still small
      var fA = zA * (1 - clamp((side - S2 * 0.3) / (S2 * 0.3)));
      if (fA > 0) {
        var fs = Math.max(side * 0.9, 12);
        ctx.strokeStyle = "rgba(250,248,244," + (0.75 * fA) + ")"; ctx.lineWidth = 1.5;
        ctx.strokeRect(p[0] - fs / 2, p[1] - fs / 2, fs, fs);
      }
    }

    /* ---- the 500 m circle (camera is static from Z1 on) ---- */
    var draw = ease(seg(T, Z1, Z1 + 0.25));
    if (draw > 0) {
      var rr = RING_F * side;
      // darken outside the circle more, inside a little, so the markers pop
      ctx.fillStyle = "rgba(10,9,8," + (0.55 * draw) + ")";
      ctx.beginPath(); ctx.rect(0, 0, W, H); ctx.moveTo(p[0] + rr, p[1]); ctx.arc(p[0], p[1], rr, 0, 2 * Math.PI, true); ctx.fill("evenodd");
      ctx.fillStyle = "rgba(10,9,8," + (0.18 * draw) + ")";
      ctx.beginPath(); ctx.arc(p[0], p[1], rr, 0, 2 * Math.PI); ctx.fill();
      ctx.save();
      ctx.shadowColor = "rgba(0,0,0,.7)"; ctx.shadowBlur = 6;
      ctx.strokeStyle = COL.ink; ctx.lineWidth = 2.5;
      ctx.beginPath(); ctx.arc(p[0], p[1], rr, -Math.PI / 2, -Math.PI / 2 + 2 * Math.PI * draw); ctx.stroke();
      var cA = seg(T, Z1 + 0.06, Z1 + 0.2);
      if (cA > 0) {
        ctx.globalAlpha = cA; ctx.fillStyle = COL.ink;
        ctx.beginPath(); ctx.arc(p[0], p[1], 4.5, 0, 2 * Math.PI); ctx.fill();
      }
      ctx.restore();
    }

    /* ---- scan: sweep + staggered markers, timed (not scrubbed) so they always pop in order ---- */
    if (!scanOn && T >= SCAN_ON) {
      scanOn = true; scanStart = now;
      mEls.forEach(function (el) { el.classList.add("on"); });
    } else if (scanOn && T < SCAN_OFF) {
      scanOn = false;
      mEls.forEach(function (el) { el.classList.remove("on"); });
    }
    if (scanOn && !reduce) {
      var se = (now - scanStart) / 1000 / SWEEP_S;
      if (se < 1) {
        var sr = RING_F * side * easeOut(se);
        ctx.fillStyle = "rgba(250,248,244," + (0.07 * (1 - se)) + ")";
        ctx.beginPath(); ctx.arc(p[0], p[1], sr, 0, 2 * Math.PI); ctx.fill();
        ctx.strokeStyle = "rgba(250,248,244," + (0.75 * (1 - se * se)) + ")"; ctx.lineWidth = 2;
        ctx.stroke();
        busy = true;
      }
    }
    aer.style.opacity = seg(T, Z1, Z1 + 0.1).toFixed(3);
    ringLabel.style.opacity = seg(T, Z1 + 0.2, Z1 + 0.3).toFixed(3);

    /* ---- Brazil panel ---- */
    var sh = Math.max(0, si);
    if (sh !== lastSi) {
      lastSi = sh;
      var s = seasons[sh];
      hudSeason.textContent = s.season;
      hudCount.textContent = s.capitals_bad;
      hudFlag.classList.toggle("on", s.band === "strong");
      hudOni.textContent = "ONI " + (s.oni >= 0 ? "+" : "−") + Math.abs(s.oni).toFixed(1);
      paintBars(si < 0 ? 0 : sh);
    }
    var msg = T >= 2.9 ? "hold" : "scrub";
    if (msg !== lastMsg) {
      lastMsg = msg;
      msgScrub.classList.toggle("on", msg === "scrub");
      msgHold.classList.toggle("on", msg === "hold");
    }

    /* ---- fixed copy: fade by T, no layout involved ---- */
    fades.forEach(function (f) {
      var o = Math.min(f.a < 0 ? 1 : seg(T, f.a, f.a + 0.13), 1 - seg(T, f.b - 0.13, f.b));
      if (Math.abs(o - f.o) > 0.003 || (o === 0) !== (f.o === 0)) {
        f.o = o;
        f.el.style.opacity = o.toFixed(3);
        f.el.style.visibility = o < 0.005 ? "hidden" : "visible";
        f.el.style.transform = o < 1 ? "translateY(" + ((1 - o) * 10).toFixed(1) + "px)" : "";
      }
    });
    return busy;
  }

  window.addEventListener("scroll", readScroll, { passive: true });
  window.addEventListener("resize", function () { resize(); readScroll(); });
  resize();
  readScroll();
  Tcur = Ttarget;     // start where the page is (reload mid-page), no fly-through
})();
