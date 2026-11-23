/* Radar platform page. Classic script, no build step.
   Data comes from two files that other pages already build: window.TAMPA (../7-tampa/data.js: this week's sea
   anomaly and the 17 seasons) and window.DEMO (../../demo/shared/data.js: the bundled example scan). Nothing here
   computes a number; it only draws what those files hold. */
(function () {
  'use strict';
  var T = window.TAMPA || null, D = window.DEMO || null;
  var reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var $ = function (id) { return document.getElementById(id); };
  var SVG = 'http://www.w3.org/2000/svg';
  document.documentElement.classList.add('js');

  var MONTHS = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
  var MONTHS_LONG = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'];
  function comma(n, d) { return n.toFixed(d).replace('.', ','); }

  /* ---------- Menu sheet (phones) ---------- */
  var burger = $('burger'), sheet = $('sheet');
  function setSheet(open) {
    sheet.classList.toggle('open', open);
    sheet.inert = !open;
    burger.setAttribute('aria-expanded', String(open));
    burger.setAttribute('aria-label', open ? 'Fechar o menu' : 'Abrir o menu');
  }
  burger.addEventListener('click', function () { setSheet(!sheet.classList.contains('open')); });
  sheet.addEventListener('click', function (e) { if (e.target.closest('a')) setSheet(false); });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') setSheet(false); });

  /* ---------- Hero slides ---------- */
  var hero = $('hero'), pager = hero.querySelectorAll('.pager button'), current = 0, timer = null, held = false;
  function go(i, byUser) {
    current = (i + 3) % 3;
    hero.dataset.slide = current;
    pager.forEach(function (b, k) { b.setAttribute('aria-pressed', String(k === current)); });
    hero.querySelectorAll('.slide').forEach(function (s, k) { s.inert = k !== current; });
    if (byUser) held = true;
    schedule();
  }
  function schedule() {
    clearTimeout(timer);
    if (reduce || held) return;
    timer = setTimeout(function () { if (!document.hidden && !hero.matches(':hover, :focus-within')) go(current + 1); else schedule(); }, 7000);
  }
  pager.forEach(function (b) { b.addEventListener('click', function () { go(+b.dataset.go, true); }); });
  // ?slide=2 opens on that slide and holds it, for review and screenshots.
  var asked = parseInt(new URLSearchParams(location.search).get('slide'), 10);
  if (asked >= 1 && asked <= 3) go(asked - 1, true); else go(0);

  /* ---------- Sea anomaly, drawn as a dot matrix ---------- */
  var sea = $('sea'), ninoBox = $('ninoBox'), brTag = $('brTag');
  var grid = null;        // Uint8Array of the anomaly raster, 255 = land
  var dots = null, still = null, view = null;

  function loadSea() {
    if (!T || !T.sst) return;
    var s = T.sst, im = new Image();
    im.onload = function () {
      var c = document.createElement('canvas'); c.width = s.w; c.height = s.h;
      var x = c.getContext('2d', { willReadFrequently: true }); x.drawImage(im, 0, 0);
      var px = x.getImageData(0, 0, s.w, s.h).data;
      grid = new Uint8Array(s.w * s.h);
      for (var i = 0; i < grid.length; i++) grid[i] = px[i * 4];
      layoutSea(); requestAnimationFrame(tick);
    };
    im.src = s.uri;
  }

  function layoutSea() {
    if (!grid) return;
    var s = T.sst, W = sea.clientWidth, H = sea.clientHeight;
    if (!W || !H) return;
    var dpr = Math.min(window.devicePixelRatio || 1, 2), phone = W < 768;
    sea.width = Math.round(W * dpr); sea.height = Math.round(H * dpr);
    // Desktop: the whole Pacific with South America on the right. Phones: the Niño 3.4 box and the coast of Peru,
    // in the upper part of the hero, above the text.
    var k = phone ? Math.max(W / 100, H / 200) : Math.max(W / 215, H / 125);   // px per degree
    var lon0 = phone ? -125 : -150, lat0 = phone ? -0.2 * H / k : -8;           // phones: equator a third of the way down
    var step = phone ? 6 : Math.max(7, Math.round(W / 190));
    view = { W: W, H: H, dpr: dpr, k: k, lon0: lon0, lat0: lat0, step: step };
    dots = [];
    still = document.createElement('canvas'); still.width = sea.width; still.height = sea.height;
    var g = still.getContext('2d'); g.scale(dpr, dpr);
    for (var y = step / 2; y < H; y += step) {
      for (var x = step / 2; x < W; x += step) {
        var lon = lon0 + (x - W / 2) / k, lat = lat0 - (y - H / 2) / k;
        if (lat > 89 || lat < -89) continue;
        var cx = Math.floor((((lon - s.lon0) / s.step) % s.w + s.w) % s.w), cy = Math.floor((s.lat0 - lat) / s.step);
        var v = grid[cy * s.w + cx];
        if (v === 255) { g.fillStyle = '#6e6e6e'; g.fillRect(x - 1.25, y - 1.25, 2.5, 2.5); continue; }
        var a = v / s.scale + s.offset;                            // °C against normal
        var t = Math.max(0, Math.min(1, (a - 0.6) / 2.9));
        if (t > 0) dots.push({ x: x, y: y, t: t, lon: lon });
        else { g.fillStyle = '#1e1e1e'; g.fillRect(x - .75, y - .75, 1.5, 1.5); }
      }
    }
    // The glow: the warm dots again, on a canvas a sixth of the size; CSS blurs it.
    var glow = $('glow'), q = 6;
    glow.width = Math.ceil(W / q); glow.height = Math.ceil(H / q);
    var gg = glow.getContext('2d'), r = step / q;
    dots.forEach(function (d) {
      gg.fillStyle = 'rgba(255,' + Math.round(112 + 80 * d.t) + ',' + Math.round(28 + 110 * d.t * d.t) + ',' + Math.pow(d.t, 1.5).toFixed(3) + ')';
      gg.fillRect(d.x / q - r / 2, d.y / q - r / 2, r + .5, r + .5);
    });
    place(ninoBox, -170, 5, -120, -5);
    var b = toXY(-52, -11); brTag.style.left = b[0] + 'px'; brTag.style.top = b[1] + 'px';
    brTag.style.display = b[0] > 0 && b[0] < W - 30 ? '' : 'none';
    draw(0);
  }
  function toXY(lon, lat) { return [view.W / 2 + (lon - view.lon0) * view.k, view.H / 2 - (lat - view.lat0) * view.k]; }
  function place(el, w, n, e, s) {
    var a = toXY(w, n), b = toXY(e, s);
    el.style.left = a[0] + 'px'; el.style.top = a[1] + 'px';
    el.style.width = (b[0] - a[0]) + 'px'; el.style.height = (b[1] - a[1]) + 'px';
  }
  function draw(time) {
    var g = sea.getContext('2d'), v = view;
    g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, sea.width, sea.height); g.drawImage(still, 0, 0);
    g.setTransform(v.dpr, 0, 0, v.dpr, 0, 0);
    for (var i = 0; i < dots.length; i++) {
      var d = dots[i];
      // A slow wave runs east along the warm water; it changes the dot size a little, never the data.
      var w = reduce ? 1 : .86 + .14 * Math.sin(time / 900 - d.lon * .09);
      var size = 1.5 + d.t * w * (v.step - 2.5), m = Math.pow(d.t, .7);
      g.fillStyle = 'rgb(' + Math.round(60 + 195 * m) + ',' + Math.round(60 + 45 * m) + ',' + Math.round(60 - 40 * m) + ')';
      g.fillRect(d.x - size / 2, d.y - size / 2, size, size);
    }
  }
  var last = 0;
  function tick(time) {
    if (!reduce && current === 0 && !document.hidden && time - last > 50 && hero.getBoundingClientRect().bottom > 0) { last = time; draw(time); }
    if (!reduce) requestAnimationFrame(tick);
  }
  var rz = null;
  window.addEventListener('resize', function () { clearTimeout(rz); rz = setTimeout(layoutSea, 150); });
  loadSea();

  /* ---------- Numbers and captions from the data files ---------- */
  if (T && T.sst) {
    var f = T.sst.from.split('-'), t = T.sst.to.split('-');
    var n = '+' + comma(T.sst.nino34, 1) + ' °C';
    $('ninoTag').textContent = 'Niño 3.4 · ' + n;
    $('ninoBig').textContent = n;
    $('ninoWhen').textContent = 'no mar da faixa Niño 3.4, acima do normal, de ' + (+f[2]) + ' a ' + (+t[2]) + ' de ' + MONTHS_LONG[+t[1] - 1] + ' de ' + t[0] + '.';
  }

  /* ---------- Places to check and the walking route, from the example scan ---------- */
  function square(svg, x, y, size, cls) {
    var r = document.createElementNS(SVG, 'rect');
    r.setAttribute('x', x - size / 2); r.setAttribute('y', y - size / 2); r.setAttribute('width', size); r.setAttribute('height', size);
    if (cls) r.setAttribute('class', cls);
    svg.appendChild(r);
  }
  if (D && D.sites) {
    // Pools and water tanks: the app's badges, shared by every landing page (../shared/icon-*.svg).
    // Places from a register or a map: outlined squares.
    var BADGE = { pool: 'pool', tank: 'tank', water_tank: 'tank' };
    [[$('scopePins'), 26, 11], [$('tilePins'), 22, 7]].forEach(function (p) {
      D.sites.forEach(function (s) {
        var k = BADGE[s.kind];
        if (!k) { square(p[0], s.x * 1000, s.y * 1000, p[2], 'o'); return; }
        var im = document.createElementNS(SVG, 'image');
        im.setAttribute('href', '../shared/icon-' + k + '.svg');
        im.setAttribute('x', s.x * 1000 - p[1] / 2); im.setAttribute('y', s.y * 1000 - p[1] / 2);
        im.setAttribute('width', p[1]); im.setAttribute('height', p[1]);
        p[0].appendChild(im);
      });
    });
  }
  if (D && D.route && D.route.legs) {
    var svg = $('tileRoute'), side = D.image.side_m, c = D.center, cos = Math.cos(c.lat * Math.PI / 180);
    var xy = function (p) { return [(.5 + (p[1] - c.lon) * 111320 * cos / side) * 1000, (.5 - (p[0] - c.lat) * 110574 / side) * 1000]; };
    var path = '';
    D.route.legs.forEach(function (leg) {
      leg.path.forEach(function (p, i) { var q = xy(p); path += (i ? 'L' : 'M') + q[0].toFixed(1) + ' ' + q[1].toFixed(1); });
    });
    var el = document.createElementNS(SVG, 'path'); el.setAttribute('d', path); svg.appendChild(el);
    D.route.legs.forEach(function (leg) { var q = xy(leg.path[leg.path.length - 1]); square(svg, q[0], q[1], 9); });
  }

  /* ---------- Chart: capitals in a bad dengue year, per season ---------- */
  var bars = $('bars');
  if (T && T.seasons && bars) {
    var other = T.seasons.filter(function (s) { return s.band === 'none'; }).map(function (s) { return s.capitals_bad; }).sort(function (a, b) { return a - b; });
    var med = other.length % 2 ? other[(other.length - 1) / 2] : (other[other.length / 2 - 1] + other[other.length / 2]) / 2;
    $('otherMedian').textContent = comma(med, med % 1 ? 1 : 0);
    var line = document.createElement('div'); line.className = 'median'; line.style.setProperty('--v', med); bars.appendChild(line);
    T.seasons.forEach(function (s, i) {
      var b = document.createElement('div'); b.className = 'bar ' + s.band; b.style.setProperty('--v', s.capitals_bad);
      b.style.transitionDelay = (i * 30) + 'ms';
      var yy = s.season.slice(2).replace('-', '/');
      b.innerHTML = '<b>' + s.capitals_bad + '</b><i><span class="l">' + yy + '</span><span class="s">' + (s.band === 'strong' || i === 0 || i === T.seasons.length - 1 ? yy : '') + '</span></i>';
      bars.appendChild(b);
    });
  } else if (bars) { bars.closest('figure').hidden = true; }

  /* ---------- Reveal on scroll ---------- */
  var watched = document.querySelectorAll('.rv, .bars');
  if ('IntersectionObserver' in window && !reduce) {
    var io = new IntersectionObserver(function (es) {
      es.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); } });
    }, { rootMargin: '0px 0px -8% 0px' });
    watched.forEach(function (el) { io.observe(el); });
  } else { watched.forEach(function (el) { el.classList.add('in'); }); }
})();
