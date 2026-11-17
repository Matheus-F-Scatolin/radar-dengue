/* Prototype 5 · Headlines. Plain script (no modules) so it runs from file://. Data: window.RD from ../shared/data.js */
(function () {
  var RD = window.RD, SC = RD.scan, SEASONS = RD.seasons;
  var $ = function (id) { return document.getElementById(id); };
  var stage = $('stage'), track = $('track'), pileEl = $('pile'), chartEl = $('chart'), plotEl = $('plot'), chipsEl = $('chips');

  // ---------- helpers ----------
  function clamp(x) { return x < 0 ? 0 : x > 1 ? 1 : x; }
  function seg(p, a, b) { return clamp((p - a) / (b - a)); }
  function lerp(a, b, t) { return a + (b - a) * t; }
  function ease(t) { return t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2; }
  function fmtDate(iso) {
    var m = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'], d = iso.split('-');
    return (+d[2]) + ' ' + m[+d[1] - 1] + ' ' + d[0];
  }
  function bars(n) { // fake body text
    var h = '';
    for (var c = 0; c < 3; c++) {
      h += '<div>';
      if (c === 1 && n % 2) h += '<i class="pic"></i>';
      for (var k = 0; k < 26; k++) h += '<i style="width:' + (k % 7 === 6 ? 55 : 92 + ((k * 37 + c * 11 + n) % 9)) + '%"></i>';
      h += '</div>';
    }
    return '<div class="cols">' + h + '</div>';
  }

  // ---------- 1. Front pages (invented masthead, facts from docs/storyline.md) ----------
  var PAGES = [
    { r: -5.5, off: [-14, 10], html:
      '<div class="mast">The Season</div><div class="dateline"><span>Brazil</span><span>2015 · Year in review</span></div>' +
      '<h2 class="hl">Brazil records 1.65 million probable dengue cases</h2>' +
      '<div class="wx">In the Pacific: strong El Niño, 2015-16</div>' +
      '<div class="psrc">Source: Health Ministry</div>' + bars(1) },
    { r: 4, off: [12, -6], html:
      '<div class="mast">The Season</div><div class="dateline"><span>Brazil</span><span>2024 · Year in review</span></div>' +
      '<h2 class="hl">Worst dengue year on record: about 6.5 million probable cases</h2>' +
      '<p class="deck"><b id="n23">23 of 27</b> state capitals had a bad dengue year.</p>' +
      '<div class="wx">In the Pacific: strong El Niño, 2023-24</div>' +
      '<div class="psrc">Sources: Health Ministry; InfoDengue</div>' + bars(2) },
    { r: -2.2, off: [-6, -14], html:
      '<div class="mast">The Season</div><div class="dateline"><span>Brazil</span><span>Thursday, 12 November 2026</span></div>' +
      '<h2 class="hl sm">Strong-to-very-strong El Niño likely through early 2027</h2>' +
      '<p class="deck">Over 79% chance it lasts through January–March 2027, and about a 60% chance it is the strongest since 1950.</p>' +
      '<div class="psrc">Source: NOAA Climate Prediction Center, 12 Nov 2026</div>' +
      '<h3 class="hl2">Health Ministry expects 20% to 40% more dengue cases in 2027</h3>' +
      '<p class="deck">Said to the press on 4 November. No data were given.</p>' +
      '<div class="psrc">Source: Health Ministry, via Folhapress, 4 Nov 2026</div>' + bars(3) },
    { r: 2.6, off: [4, 4], blank: true, html:
      '<div class="mast">The Season</div><div class="dateline"><span>Brazil</span><span>2027</span></div>' +
      '<h2 class="hl">Dengue, 2027: <span class="gap"></span><span class="caret"></span></h2>' +
      '<p class="deck">Not printed yet.</p>' + bars(4) }
  ];
  var slots = PAGES.map(function (pg, i) {
    var slot = document.createElement('div');
    slot.className = 'slot';
    slot.style.zIndex = i === 3 ? 12 : i + 1;
    slot.innerHTML = '<div class="page' + (pg.blank ? ' blank' : '') + '" style="--r:' + pg.r + 'deg;--d:' + [0.3, 1.8, 3.3, 5.1][i] + 's">' +
      '<div class="content">' + pg.html + '</div>' + (pg.blank ? aerialHTML() : '') + '</div>';
    pileEl.appendChild(slot);
    return slot;
  });
  var content4 = slots[3].querySelector('.content'), aerial = slots[3].querySelector('.aerial');

  // ---------- 3/4. Aerial block inside the 2027 page ----------
  function aerialHTML() {
    var R = 500 / SC.image_side_m * 1000; // circle radius in a 1000-unit square
    var top = 500 - R, bot = 500 + R;
    var mk = SC.sites.map(function (s) {
      return '<i class="mk ' + s.kind + '" data-d="' + s.dist_m + '" style="left:' + (s.x * 100) + '%;top:' + (s.y * 100) + '%" title="' +
        s.kind + ', ' + s.dist_m + ' m from the point"></i>';
    }).join('');
    return '<div class="aerial"><img src="../shared/' + SC.image + '" alt="Aerial image of an example block in ' + SC.place + '">' +
      '<svg viewBox="0 0 1000 1000" preserveAspectRatio="xMidYMid slice">' +
      '<path id="dim" fill="#16130F" fill-opacity="0" fill-rule="evenodd" d="M-500 -500H1500V1500H-500Z M500 ' + top + 'A' + R + ' ' + R + ' 0 1 0 500 ' + bot + 'A' + R + ' ' + R + ' 0 1 0 500 ' + top + 'Z"/>' +
      '<circle id="shade" cx="500" cy="500" r="' + R + '" fill="#16130F" fill-opacity="0"/>' +
      '<circle id="ring" cx="500" cy="500" r="' + R + '" fill="none" stroke="#FAF8F4" stroke-width="3" vector-effect="non-scaling-stroke" pathLength="100" stroke-dasharray="100" stroke-dashoffset="100" transform="rotate(-90 500 500)"/>' +
      '<circle id="sweep" cx="500" cy="500" r="0" fill="#FAF8F4" fill-opacity=".10" stroke="#FAF8F4" stroke-opacity=".9" stroke-width="1.5" vector-effect="non-scaling-stroke" opacity="0"/>' +
      '<g id="r-label" opacity="0"><text x="500" y="' + (top - 14) + '" text-anchor="middle" font-family="Inter, sans-serif" font-weight="600" font-size="30" fill="#FAF8F4" stroke="#16130F" stroke-width="5" paint-order="stroke">500 m</text></g>' +
      '<g id="centre" opacity="0"><circle cx="500" cy="500" r="9" fill="#16130F" stroke="#FAF8F4" stroke-width="3" vector-effect="non-scaling-stroke"/></g>' +
      '</svg>' + mk + '<div class="credit">Imagery: Esri World Imagery, ' + fmtDate(SC.image_date) + '</div></div>';
  }
  var markers = [].slice.call(aerial.querySelectorAll('.mk'));
  var ring = aerial.querySelector('#ring'), sweep = aerial.querySelector('#sweep'), dim = aerial.querySelector('#dim'), shade = aerial.querySelector('#shade'),
      rLabel = aerial.querySelector('#r-label'), centre = aerial.querySelector('#centre');
  var RUNITS = 500 / SC.image_side_m * 1000;

  // product copy
  $('pr-place').textContent = 'An example block · ' + SC.place.replace(/\s*\(example\)\s*/i, '');
  $('pr-heat').innerHTML = 'Built ground here runs <span class="heat">' + SC.heat_anom_c.toFixed(1) + ' °C hotter</span> than the area around it. <small>Landsat surface temperature.</small>';
  $('pr-low').innerHTML = '<b>' + Math.round(SC.low_ground_share * 100) + '%</b> of the built area sits on low ground near a stream (under 5 m above it). <small>Copernicus DEM.</small>';
  $('pr-credit').textContent = 'Imagery: Esri World Imagery, ' + fmtDate(SC.image_date) + '. The image may be months old; it does not show today.';
  $('locate').addEventListener('click', function () { location.href = "../../demo/index.html?start=locate"; });

  // ---------- 2. Chart ----------
  var others = SEASONS.filter(function (s) { return s.band !== 'strong'; }).map(function (s) { return s.capitals_bad; }).sort(function (a, b) { return a - b; });
  var mid = others.length / 2, median = others.length % 2 ? others[Math.floor(mid)] : (others[mid - 1] + others[mid]) / 2;
  var strongVals = SEASONS.filter(function (s) { return s.band === 'strong'; }).map(function (s) { return s.capitals_bad; });
  $('ch-note').textContent = 'Strong El Niño seasons: ' + strongVals.slice(0, -1).join(', ') + ' and ' + strongVals[strongVals.length - 1] + ' of 27. All other seasons: median ' + median + '.';

  var barEls = [], labEls = [], chipEls = [];
  SEASONS.forEach(function (s) {
    var b = document.createElement('div'); b.className = 'bar ' + s.band; plotEl.appendChild(b); barEls.push(b);
    var l = document.createElement('div'); l.className = 'slab'; l.innerHTML = '<span>' + s.season.slice(2) + '</span>'; plotEl.appendChild(l); labEls.push(l);
    var c = document.createElement('div'); c.className = 'chip'; c.textContent = s.capitals_bad; chipsEl.appendChild(c); chipEls.push(c);
  });
  var gridEls = [0, 10, 20, 27].map(function (v) {
    var g = document.createElement('div'); g.className = 'grid' + (v === 27 ? ' top' : '');
    g.innerHTML = v === 27 ? '<span>27</span><em>all 27 capitals</em>' : '<span>' + v + '</span>';
    plotEl.appendChild(g); return { el: g, v: v };
  });
  var I23 = SEASONS.findIndex(function (s) { return s.season === '2023-24'; });

  // ---------- layout ----------
  var L = {};
  function rand(i) { var x = Math.sin(i * 91.7 + 13.3) * 43758.5453; return x - Math.floor(x); }

  function layout() {
    var vw = stage.clientWidth, vh = stage.clientHeight;
    var pw = Math.min(vw * 0.78, 420, (vh * 0.74) / 1.32), ph = pw * 1.32;
    stage.style.setProperty('--pw', pw + 'px');
    L = { vw: vw, vh: vh, pw: pw, ph: ph, cx: vw / 2, cy: vh / 2 - vh * 0.03 };
    var narrow = vw < 860;

    // park spot for the 2027 page while the chart is up: small, top right
    L.kp = narrow ? 0.17 : 0.22;
    L.park = { x: vw - 14 - pw * L.kp / 2 - 6, y: 54 + ph * L.kp / 2 };

    // chart box
    var cw = Math.min(vw - 32, 980), top = narrow ? 50 : 56;
    chartEl.style.left = (vw - cw) / 2 + 'px';
    chartEl.style.width = cw + 'px';
    chartEl.style.top = top + 'px';
    chartEl.style.height = (vh - top - 14) + 'px';
    chartEl.querySelector('.ch-head').style.paddingRight = (pw * L.kp + 14) + 'px';
    chartEl.style.transform = '';
    var sr = stage.getBoundingClientRect(), pr = plotEl.getBoundingClientRect();
    var plot = { left: pr.left - sr.left, top: pr.top - sr.top, w: pr.width, h: pr.height };
    var axisW = 26, baseB = 34, n = SEASONS.length;
    var slotW = (plot.w - axisW) / n, barW = slotW * 0.64, plotH = plot.h - baseB - 22;
    chartEl.classList.toggle('narrow', slotW < 38);
    L.bars = SEASONS.map(function (s, i) {
      var x = axisW + slotW * (i + 0.5), h = s.capitals_bad / 27 * plotH;
      barEls[i].style.left = (x - barW / 2) + 'px'; barEls[i].style.width = barW + 'px'; barEls[i].style.height = h + 'px';
      labEls[i].style.left = (x - slotW / 2) + 'px'; labEls[i].style.width = slotW + 'px';
      return { x: plot.left + x, y: plot.top + plot.h - baseB - h - 4 };
    });
    gridEls.forEach(function (g) { g.el.style.top = (plot.h - baseB - g.v / 27 * plotH) + 'px'; });
    L.chipFont = slotW < 26 ? 11 : slotW < 40 ? 13 : 16;

    // aerial square + copy box
    var S, ax, ay, copy;
    if (!narrow) {
      S = Math.min(vh - 100, vw * 0.52, 780);
      var cwid = Math.min(430, vw - S - 100), total = S + 48 + cwid;
      ax = (vw - total) / 2; ay = (vh - S) / 2 + 12;
      copy = { left: ax + S + 48, top: Math.max(56, ay), width: cwid, height: Math.min(S, vh - 70) };
    } else {
      S = Math.min(vw - 32, vh * 0.46);
      ax = (vw - S) / 2; ay = 44;
      copy = { left: 16, top: ay + S + 14, width: vw - 32, height: vh - (ay + S + 14) - 8 };
    }
    L.sq = { x: ax + S / 2, y: ay + S / 2, s: S };
    ['turn', 'product'].forEach(function (id) {
      var e = $(id);
      e.style.left = copy.left + 'px'; e.style.top = copy.top + 'px'; e.style.width = copy.width + 'px'; e.style.maxHeight = copy.height + 'px';
      e.style.display = 'flex'; e.style.flexDirection = 'column'; e.style.justifyContent = narrow ? 'flex-start' : 'center';
    });
    var mkSize = narrow ? 15 : 19;
    markers.forEach(function (m) { m.style.width = m.style.height = (m.classList.contains('tarp') ? mkSize - 3 : mkSize) + 'px'; });

    // chip start points: scattered over the pile, the 2023-24 one from the "23 of 27" in the 2024 headline
    L.chipStart = SEASONS.map(function (s, i) {
      return { x: L.cx + (rand(i) - .5) * pw * .8, y: L.cy + (rand(i + 40) - .5) * ph * .75 };
    });
    L.n23 = null;
    render();
  }

  function measureN23() {
    var e = $('n23'); if (!e) return;
    var r = e.getBoundingClientRect(), sr = stage.getBoundingClientRect();
    if (r.width) L.n23 = { x: r.left - sr.left + r.width * 0.25, y: r.top - sr.top + r.height * 0.9 };
  }

  // ---------- render on scroll ----------
  function progress() {
    var max = track.offsetHeight - stage.clientHeight;
    return clamp(window.scrollY / max);
  }

  var lastShown = -1;
  function render() {
    var p = progress(), vw = L.vw, vh = L.vh, pw = L.pw, ph = L.ph;

    // intro fades as soon as you scroll
    $('intro').style.opacity = 1 - seg(p, .015, .06);

    // B: the pile breaks apart (p .06 → .30)
    var q = seg(p, .06, .30);
    if (p < .06) measureN23();
    var dirs = [[-1.1, -.3, -40], [-.9, .9, 35], [1.1, .6, 30]];
    for (var i = 0; i < 3; i++) {
      var e = ease(seg(q, i * .06, .4 + i * .06)), d = dirs[i], o = PAGES[i].off;
      var s = slots[i];
      s.style.left = (L.cx - pw / 2 + o[0]) + 'px'; s.style.top = (L.cy - ph / 2 + o[1]) + 'px';
      s.style.width = pw + 'px'; s.style.height = ph + 'px';
      s.style.transform = 'translate(' + d[0] * e * vw * .75 + 'px,' + d[1] * e * vh * .8 + 'px) rotate(' + d[2] * e + 'deg)';
      s.style.opacity = 1 - e;
      s.style.visibility = e >= 1 ? 'hidden' : 'visible';
    }

    // 2027 page: pile → park (top right) → square aerial
    var e4 = ease(seg(q, .05, .5)), m = ease(seg(p, .42, .55));
    var o4 = PAGES[3].off;
    var c0x = L.cx + o4[0], c0y = L.cy + o4[1];
    var cx = lerp(lerp(c0x, L.park.x, e4), L.sq.x, m), cy = lerp(lerp(c0y, L.park.y, e4), L.sq.y, m);
    var w = lerp(lerp(pw, pw * L.kp, e4), L.sq.s, m), h = lerp(lerp(ph, ph * L.kp, e4), L.sq.s, m);
    var s4 = slots[3];
    s4.style.left = (cx - w / 2) + 'px'; s4.style.top = (cy - h / 2) + 'px'; s4.style.width = w + 'px'; s4.style.height = h + 'px';
    s4.style.transform = 'rotate(' + (-PAGES[3].r * m + 5 * e4 * (1 - m)) + 'deg)';
    content4.style.transform = 'scale(' + (w / pw) + ',' + (h / ph) + ')';
    content4.style.opacity = 1 - seg(p, .44, .52);
    aerial.style.opacity = seg(p, .45, .54);

    // chart in (q) and out (p .40 → .47)
    var out = seg(p, .40, .47);
    var chartIn = seg(q, .15, .55);
    chartEl.style.opacity = chartIn * (1 - out);
    chartEl.style.transform = 'translateY(' + (-out * 40) + 'px)';
    chipsEl.style.opacity = 1 - out;
    chipsEl.style.transform = 'translateY(' + (-out * 40) + 'px)';
    for (var k = 0; k < chipEls.length; k++) {
      var tc = ease(seg(q, .02 + k * .025, .45 + k * .025));
      var tb = ease(seg(q, .3 + k * .025, .6 + k * .025));
      var st = (k === I23 && L.n23) ? L.n23 : L.chipStart[k], en = L.bars[k];
      var fs = lerp(pw * .11, L.chipFont, tc);
      var c = chipEls[k];
      c.style.opacity = seg(q, 0, .03 + k * .004);
      c.style.fontSize = fs + 'px';
      c.style.transform = 'translate(' + lerp(st.x, en.x, tc) + 'px,' + lerp(st.y, en.y, tc) + 'px) translate(-50%,-100%) rotate(' + (1 - tc) * (rand(k + 7) - .5) * 40 + 'deg)';
      barEls[k].style.transform = 'scaleY(' + tb + ')';
    }

    // E: the 500 m circle draws (p .55 → .63)
    var cd = seg(p, .55, .63);
    ring.setAttribute('stroke-dashoffset', 100 * (1 - cd));
    dim.setAttribute('fill-opacity', (.74 * cd).toFixed(3)); shade.setAttribute('fill-opacity', (.1 * cd).toFixed(3));
    rLabel.setAttribute('opacity', seg(p, .61, .64));
    centre.setAttribute('opacity', seg(p, .55, .57));

    var tIn = seg(p, .56, .61) * (1 - seg(p, .69, .72));
    $('turn').style.opacity = tIn; $('turn').classList.toggle('live', tIn > .5);
    var pIn = seg(p, .72, .76);
    $('product').style.opacity = pIn; $('product').classList.toggle('live', pIn > .5);

    // G: scan sweep reveals the places to check (p .73 → .88)
    var g = seg(p, .73, .88), rad = g * 500;
    sweep.setAttribute('r', g * RUNITS);
    sweep.setAttribute('opacity', g > 0 && g < 1 ? 1 : 0);
    var counts = { pool: 0, tank: 0, tarp: 0 }, n = 0;
    markers.forEach(function (mk) {
      var on = g > 0 && +mk.dataset.d <= rad;
      mk.classList.toggle('on', on);
      if (on) { counts[mk.classList[1]]++; n++; }
    });
    if (n !== lastShown) {
      lastShown = n;
      $('pr-n').textContent = n; $('c-pool').textContent = counts.pool; $('c-tank').textContent = counts.tank; $('c-tarp').textContent = counts.tarp;
    }
  }

  var queued = false;
  window.addEventListener('scroll', function () {
    if (queued) return; queued = true;
    requestAnimationFrame(function () { queued = false; render(); });
  }, { passive: true });
  slots[1].firstChild.addEventListener('animationend', function () { if (progress() < .06) measureN23(); });
  window.addEventListener('resize', layout);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(layout);
  layout();
})();
