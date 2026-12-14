/* Radar Dengue, Direction B: Triage. Classic script, no modules, works from file://. */
(function () {
  'use strict';

  // The page language (demo/lang.js): T('pt', 'en') picks the text this file writes; tr(s) looks up text that
  // comes from the scanner or the bundled example in the demo/en.js table. Fixed for the page load.
  var LANG = window.RadarLang || { en: false, T: function (pt) { return pt; }, tr: function (s) { return s; } };
  var T = LANG.T, tr = LANG.tr, EN = LANG.en;
  // Data text with a date, a decimal or a count in it ("Esri World Imagery, 25 dez 2025", "10 passagens do
  // Landsat"): the table first, else the known patterns are rewritten here, else it stays as it came.
  var MONTHS_EN = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  var MES_I = { jan: 0, fev: 1, mar: 2, abr: 3, mai: 4, jun: 5, jul: 6, ago: 7, set: 8, out: 9, nov: 10, dez: 11 };
  function trd(s) {
    if (!EN || s == null) return s;
    var v = tr(s);
    if (v !== s) return v;
    return String(s)
      .replace(/\b(\d{1,2}) (jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez)\.? (\d{4})\b/g, function (m, d, mo, y) { return MONTHS_EN[MES_I[mo]] + ' ' + d + ', ' + y; })
      .replace(/\b(jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez)\.? (\d{4})\b/g, function (m, mo, y) { return MONTHS_EN[MES_I[mo]] + ' ' + y; })
      .replace(/(\d),(\d)/g, '$1.$2')
      .replace(/ (c?m) por pixel\b/g, ' $1 per pixel')
      .replace(/^Obra parada \(mapeada em (\d{4})\)$/, 'Stalled construction site (mapped in $1)')
      .replace(/^Possível obra \(mapeada em (\d{4})\)$/, 'Possible construction site (mapped in $1)')
      .replace(/^(\d+) passage(m|ns) do Landsat$/, function (m, n) { return n + ' Landsat pass' + (n === '1' ? '' : 'es'); });
  }

  // The bundled Venda Nova scan (api/build_example.py) is the example; any other point is scanned by api/server.py.
  var EXAMPLE = window.DEMO;
  var API = location.protocol === 'file:' ? 'http://127.0.0.1:8765' : '';
  // A static copy with no scanner behind it (deploy/vercel/build.sh sets window.RADAR_STATIC): only the example
  // opens, with its street route and health units read from shared/; a new spot gets the liveNote notice instead.
  var STATIC = !!window.RADAR_STATIC;
  var ESRI_TILE = 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/';
  // Street map: the OpenStreetMap standard tiles (no key; fine for a prototype under the OSMF tile policy, a product
  // needs its own or a paid tile provider). Street names over the image: Esri's transportation reference layer.
  // Swap these two URLs to change provider. {z} {x} {y} as usual.
  var STREET_TILE = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png';
  var LABEL_TILE = 'https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Transportation/MapServer/tile/{z}/{y}/{x}';
  var ROUND = 3;                        // decimals sent to the scanner (~110 m); the exact spot stays in this page
  // The circle, sweep and places are 500 m around the exact spot. The scanner works around the rounded point,
  // up to 0.0005° (~55 m) per axis away, so it is asked for 580 m and the page keeps what is within 500 m of you.
  var VIEW_R = 500, SCAN_R = 580;
  var D, BASE, SIDE, RING;              // current scan, its asset base, frame side (m), circle radius (share of side)
  var B = 1000;                         // world base size in px
  var F = null;                         // frame: world [0,1] square around the scan centre {lat, lon, side}
  var SPOT = null;                      // the chosen spot {lat, lon, example}

  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var mqReduce = window.matchMedia('(prefers-reduced-motion: reduce)');
  var mqDesk = window.matchMedia('(min-width: 960px)');
  var reduced = function () { return mqReduce.matches; };
  var app = $('#app');

  /* ---------- Icons ---------- */
  var ICON = {
    locate: '<circle cx="12" cy="12" r="3.2"/><circle cx="12" cy="12" r="7.5"/><path d="M12 2v2.5M12 19.5V22M2 12h2.5M19.5 12H22"/>',
    search: '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/>',
    map: '<path d="M9 4.5L3.5 6.5v13L9 17.5l6 2 5.5-2v-13L15 6.5z"/><path d="M9 4.5v13M15 6.5v13"/>',
    pin: '<path d="M12 21s6.5-5.8 6.5-11.5a6.5 6.5 0 1 0-13 0C5.5 15.2 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.4"/>',
    next: '<path d="M5 12h13"/><path d="M13 6.5l5.5 5.5-5.5 5.5"/>',
    back: '<path d="M15 5l-7 7 7 7"/>',
    undo: '<path d="M9 14L4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/>',
    cards: '<rect x="7" y="3.5" width="12" height="15" rx="2"/><path d="M4 7.5v11a2 2 0 0 0 2 2h9"/>',
    list: '<path d="M9.5 6.5h10M9.5 12h10M9.5 17.5h10"/><circle cx="5" cy="6.5" r="1.1"/><circle cx="5" cy="12" r="1.1"/><circle cx="5" cy="17.5" r="1.1"/>',
    house: '<path d="M4 11.5L12 4.5l8 7"/><path d="M6.5 10v9.5h11V10"/><path d="M9.5 14.8l2 2 3.5-3.8"/>',
    flag: '<path d="M5.5 21V4"/><path d="M5.5 4.5h11.5l-2.2 4.2 2.2 4.3H5.5"/>',
    slash: '<circle cx="12" cy="12" r="8.2"/><path d="M6.3 17.7L17.7 6.3"/>',
    later: '<path d="M4.5 15.5a8 8 0 0 1 14.2-5.3"/><path d="M19.5 5v5.5H14"/>',
    eye: '<path d="M2.5 12s3.5-6.5 9.5-6.5 9.5 6.5 9.5 6.5-3.5 6.5-9.5 6.5S2.5 12 2.5 12z"/><circle cx="12" cy="12" r="2.8"/>',
    treated: '<path d="M12 3.5s6 6.3 6 10.7a6 6 0 0 1-12 0c0-4.4 6-10.7 6-10.7z"/><path d="M9.3 14.4l2 2 3.5-3.8"/>',
    door: '<path d="M6.5 20.5V4h11v16.5"/><path d="M3.5 20.5h17"/><circle cx="14.3" cy="12.5" r=".9" fill="currentColor" stroke="none"/>',
    share: '<circle cx="18" cy="5.5" r="2.4"/><circle cx="6" cy="12" r="2.4"/><circle cx="18" cy="18.5" r="2.4"/><path d="M8.2 10.8l7.6-4.1M8.2 13.2l7.6 4.1"/>',
    send: '<path d="M20.5 3.5L10 14"/><path d="M20.5 3.5l-6.5 17-4-6.5-6.5-4z"/>',
    close: '<path d="M6 6l12 12M18 6L6 18"/>',
    check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    copy: '<rect x="8.5" y="8.5" width="11" height="11" rx="2"/><path d="M15.5 8.5V6a1.5 1.5 0 0 0-1.5-1.5H6A1.5 1.5 0 0 0 4.5 6v8A1.5 1.5 0 0 0 6 15.5h2.5"/>',
    chat: '<path d="M4 20l1.2-3.8A8 8 0 1 1 8 18.8z"/>',
    thermo: '<path d="M10 4.5a2 2 0 0 1 4 0v9.3a4 4 0 1 1-4 0z"/><path d="M12 9v7.5"/>',
    valley: '<path d="M2.5 7l5.5 6.5h8L21.5 7"/><path d="M5 18c2.3 1.3 4.7 1.3 7 0s4.7-1.3 7 0"/>',
    pool: '<rect x="3.5" y="5" width="17" height="14" rx="3"/><path d="M6.5 11c1.3.9 2.7.9 4 0s2.7-.9 4 0 2.4.9 3 .4"/><path d="M6.5 14.8c1.3.9 2.7.9 4 0s2.7-.9 4 0 2.4.9 3 .4"/>',
    tank: '<ellipse cx="12" cy="6" rx="6.5" ry="2.4"/><path d="M5.5 6v11.5c0 1.3 2.9 2.4 6.5 2.4s6.5-1.1 6.5-2.4V6"/>',
    tarp: '<path d="M3 8.5l4.5-3 4.5 3 4.5-3 4.5 3v9l-4.5-3-4.5 3-4.5-3-4.5 3z"/>',
    walk: '<circle cx="13" cy="4.5" r="1.8"/><path d="M10 21l2-6 3 3v3M9 12l2-4.5 3.5 1L17 12M11 7.5L8 9.5 7 13"/>',
    route: '<circle cx="6" cy="18.5" r="2"/><circle cx="18" cy="5.5" r="2"/><path d="M8 18.5h7.5a3.5 3.5 0 0 0 0-7h-7a3.5 3.5 0 0 1 0-7H16"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    layers: '<path d="M12 4l8.5 4.5L12 13 3.5 8.5z"/><path d="M3.5 12.5L12 17l8.5-4.5"/><path d="M3.5 16.2L12 20.7l8.5-4.5"/>',
    minus: '<path d="M5 12h14"/>',
    pond: '<path d="M3 9c1.5 1 3 1 4.5 0s3-1 4.5 0 3 1 4.5 0 3-1 4.5 0"/><path d="M3 14c1.5 1 3 1 4.5 0s3-1 4.5 0 3 1 4.5 0 3-1 4.5 0"/><path d="M6 19c1.5 1 3 1 4.5 0s3-1 4.5 0 2.5.8 3.5.4"/>',
    spot: '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3"/>',
    play: '<path d="M7.5 4.8v14.4L19 12z" fill="currentColor"/>'
  };
  /* ---------- HTML built from data ----------
     Every template that takes text from a scan, the bundled example or an API answer is written as h`...`: each
     ${value} in it is escaped, unless it is markup this file built itself, wrapped in raw() (h`` and icon() return
     that already). An array is joined, a null or false leaves nothing. h`` returns a Raw, which innerHTML takes as
     its string; do not join two of them with + into a string and interpolate that (it would be escaped again). */
  var ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
  function esc(t) { return String(t).replace(/[&<>"']/g, function (c) { return ESC[c]; }); }
  function Raw(s) { this.html = s; }
  Raw.prototype.toString = function () { return this.html; };
  function raw(s) { return s instanceof Raw ? s : new Raw(s == null ? '' : String(s)); }
  function htmlOf(v) {
    if (v instanceof Raw) return v.html;
    if (Array.isArray(v)) return v.map(htmlOf).join('');
    return v == null || v === false ? '' : esc(v);
  }
  function h(parts) {
    var out = parts[0];
    for (var i = 1; i < parts.length; i++) out += htmlOf(arguments[i]) + parts[i];
    return new Raw(out);
  }
  // A URL from data, for src, href or a CSS url(): relative to this page or https (and the local scanner when the
  // page is opened from disk). Any other scheme, or a protocol-relative //host, gives ''.
  function safeUrl(u) {
    u = String(u == null ? '' : u).trim();
    if (/^https:\/\//i.test(u) || (API && u.indexOf(API + '/') === 0)) return u;
    return /^[a-z][a-z0-9+.-]*:/i.test(u) || /^[\/\\]{2}/.test(u) ? '' : u;
  }
  // The same, as a CSS url(): quotes, brackets, backslashes and spaces percent-encoded so it cannot leave the url()
  function cssUrl(u) {
    return 'url("' + safeUrl(u).replace(/["'()\\\s<>]/g, function (c) { return '%' + ('0' + c.charCodeAt(0).toString(16).toUpperCase()).slice(-2); }) + '")';
  }
  function icon(n, cls) {
    return h`<svg class="ic${cls ? ' ' + cls : ''}" viewBox="0 0 24 24" aria-hidden="true">${raw(ICON[n] || '')}</svg>`;
  }
  function fillIcons(root) {
    $$('.ic-slot[data-icon]', root || document).forEach(function (el) {
      if (!el.firstChild) el.innerHTML = icon(el.getAttribute('data-icon'));
    });
  }

  /* ---------- Data prep ---------- */
  var DIRS = EN ? ['north', 'northeast', 'east', 'southeast', 'south', 'southwest', 'west', 'northwest']
    : ['ao norte', 'a nordeste', 'a leste', 'a sudeste', 'ao sul', 'a sudoeste', 'a oeste', 'a noroeste'];
  var DIRS_S = EN ? ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'] : ['N', 'NE', 'L', 'SE', 'S', 'SO', 'O', 'NO'];
  function dirName(b) { return DIRS[Math.round(((b % 360) + 360) % 360 / 45) % 8]; }
  function dirShort(b) { return DIRS_S[Math.round(((b % 360) + 360) % 360 / 45) % 8]; }
  function bearing(dx, dy) { return (Math.atan2(dx, -dy) * 180 / Math.PI + 360) % 360; }
  function walkMin(m) { return Math.max(1, Math.round(m / 75)); }

  var QUESTION = { tarp: T('Tem água de chuva parada nas dobras?', 'Is rainwater standing in the folds?') };
  var KIND_ICON = { pool: 'pool', tank: 'tank', water_tank: 'tank', tarp: 'tarp', pond: 'pond' };
  var KIND_PLURAL = EN ? {
    pool: ['pool', 'pools'], tank: ['water tank or small pool', 'water tanks or small pools'], water_tank: ['water tank', 'water tanks'],
    tarp: ['tarp or plastic cover', 'tarps or plastic covers'], pond: ['pond', 'ponds'], tyres: ['tire shop', 'tire shops'], scrap_yard: ['scrapyard', 'scrapyards'],
    recycling: ['recycling or waste depot', 'recycling or waste depots'], cemetery: ['cemetery', 'cemeteries'], landfill: ['mapped waste area', 'mapped waste areas'],
    construction: ['possible construction site', 'possible construction sites'], brownfield: ['vacant lot', 'vacant lots'], car_repair: ['auto repair shop', 'auto repair shops']
  } : {
    pool: ['piscina', 'piscinas'], tank: ["caixa-d'água ou piscina pequena", "caixas-d'água ou piscinas pequenas"], water_tank: ["caixa-d'água", "caixas-d'água"],
    tarp: ['lona ou cobertura plástica', 'lonas ou coberturas plásticas'], pond: ['lagoa', 'lagoas'], tyres: ['borracharia', 'borracharias'], scrap_yard: ['ferro-velho', 'ferros-velhos'],
    recycling: ['depósito de reciclagem ou resíduos', 'depósitos de reciclagem ou resíduos'], cemetery: ['cemitério', 'cemitérios'], landfill: ['área de resíduos mapeada', 'áreas de resíduos mapeadas'],
    construction: ['possível obra', 'possíveis obras'], brownfield: ['terreno baldio', 'terrenos baldios'], car_repair: ['oficina mecânica', 'oficinas mecânicas']
  };
  var KIND_ORDER = ['pool', 'tank', 'water_tank', 'tarp', 'pond', 'tyres', 'scrap_yard', 'recycling', 'cemetery', 'landfill', 'construction', 'brownfield', 'car_repair'];
  var POINT_KINDS = ['tyres', 'scrap_yard', 'recycling', 'cemetery', 'landfill', 'construction', 'brownfield', 'car_repair'];
  function kindIcon(k) { return KIND_ICON[k] || 'spot'; }
  // Map layers and result lists: what the image shows, and the places a register lists.
  var GROUPS = [
    { key: 'pool', label: T('Piscinas', 'Pools') }, { key: 'tank', label: T("Caixas-d'água", 'Water tanks') }, { key: 'pond', label: T('Lagoas', 'Ponds') },
    { key: 'tarp', label: T('Lonas', 'Tarps') }, { key: 'strategic', label: T('Lugares listados', 'Listed places') }
  ];
  function groupOf(s) {
    if (s.group) return s.group;
    if (POINT_KINDS.indexOf(s.kind) > -1) return 'strategic';
    return s.kind === 'water_tank' || s.kind === 'tank' ? 'tank' : s.kind;
  }
  // Map glyphs, drawn to stay readable at 11 px: two waves for a pool, a lidded cylinder for a water tank.
  var GLYPH = {
    pool: '<path d="M2.5 9.2c2.2-2.6 4.1-2.6 6.3 0s4.1 2.6 6.4 0 4.1-2.6 6.3 0M2.5 16.2c2.2-2.6 4.1-2.6 6.3 0s4.1 2.6 6.4 0 4.1-2.6 6.3 0"/>',
    tank: '<path d="M5 8.2v9.3c0 1.7 3.1 3 7 3s7-1.3 7-3V8.2" /><ellipse cx="12" cy="7.2" rx="7" ry="3" class="lid"/>'
  };
  function glyph(g) { return GLYPH[g] ? '<svg class="pin-ic" viewBox="0 0 24 24" aria-hidden="true">' + GLYPH[g] + '</svg>' : ''; }
  function pinHTML(g) { return '<span class="pin-dot">' + glyph(g) + '</span><span class="pin-n"></span>'; }
  function plural(k, n) { var p = KIND_PLURAL[k] || [k.replace(/_/g, ' '), k.replace(/_/g, ' ')]; return p[n === 1 ? 0 : 1]; }

  /* ---------- Geo frame: world [0,1] is a square of F.side metres around the scan centre (Web Mercator) ---------- */
  var R_EARTH = 6378137;
  function merc(lat) { return Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360)); }
  function toWorld(lat, lon) {
    var k = Math.cos(F.lat * Math.PI / 180) * R_EARTH / F.side;
    return { x: 0.5 + (lon - F.lon) * Math.PI / 180 * k, y: 0.5 - (merc(lat) - merc(F.lat)) * k };
  }
  function fromWorld(x, y) {
    var k = Math.cos(F.lat * Math.PI / 180) * R_EARTH / F.side;
    var lon = F.lon + (x - 0.5) / k * 180 / Math.PI;
    var m = merc(F.lat) - (y - 0.5) / k;
    return { lat: (2 * Math.atan(Math.exp(m)) - Math.PI / 2) * 180 / Math.PI, lon: lon };
  }
  function roundPt(p) { var f = Math.pow(10, ROUND); return { lat: Math.round(p.lat * f) / f, lon: Math.round(p.lon * f) / f }; }

  var sites = [], byId = {}, nearOrder = [], routeOrder = [], legs = {}, routeLen = 0, roundMin = 0, counts = {};
  var routePaths = {}, routeSrc = 'straight', YOU = { x: 0.5, y: 0.5, mx: 0, my: 0 };

  // Walking route for the agent: nearest neighbour from the start, then 2-opt on an open path (straight lines).
  function straightRoute() {
    var left = sites.slice(), path = [], cx = 0, cy = 0;
    while (left.length) {
      var bi = 0, bd = Infinity;
      left.forEach(function (s, i) { var d = Math.hypot(s.mx - cx, s.my - cy); if (d < bd) { bd = d; bi = i; } });
      var n = left.splice(bi, 1)[0]; path.push(n); cx = n.mx; cy = n.my;
    }
    var P = [{ mx: 0, my: 0 }].concat(path);
    var dist = function (a, b) { return Math.hypot(a.mx - b.mx, a.my - b.my); };
    var improved = true, guard = 0;
    while (improved && guard++ < 50) {
      improved = false;
      for (var i = 1; i < P.length - 1; i++) {
        for (var k = i + 1; k < P.length; k++) {
          var a = P[i - 1], b = P[i], c = P[k], d = P[k + 1];
          var before = dist(a, b) + (d ? dist(c, d) : 0);
          var after = dist(a, c) + (d ? dist(b, d) : 0);
          if (after < before - 0.5) {
            var seg = P.slice(i, k + 1).reverse();
            P.splice.apply(P, [i, seg.length].concat(seg));
            improved = true;
          }
        }
      }
    }
    return P.slice(1).map(function (s) { return s.id; });
  }
  function setRoute(order, rlegs) {
    routeOrder = order; legs = {}; routeLen = 0; routePaths = {};
    routeOrder.forEach(function (id, i) {
      var s = byId[id], p = i ? byId[routeOrder[i - 1]] : YOU, L = rlegs && rlegs[i];
      var d = L ? L.distance_m : Math.hypot(s.mx - p.mx, s.my - p.my);
      var path = L && L.path ? L.path.map(function (q) { return toWorld(q[0], q[1]); }) : null;
      // The scanner routes from the rounded point (up to ~80 m from the spot, which stays in this page), so the
      // first leg's path can start on another street. Start it where it passes closest to the spot instead,
      // and measure the walk from there.
      if (!i && path && path.length) {
        // nearest point on the path's segments, not only its vertices (a long straight street has none near the spot)
        var k = 0, best = Math.hypot(path[0].x - YOU.x, path[0].y - YOU.y), foot = path[0];
        for (var j0 = 1; j0 < path.length; j0++) {
          var a = path[j0 - 1], b2 = path[j0], vx = b2.x - a.x, vy = b2.y - a.y, vv = vx * vx + vy * vy;
          var t = vv ? Math.max(0, Math.min(1, ((YOU.x - a.x) * vx + (YOU.y - a.y) * vy) / vv)) : 0;
          var f = { x: a.x + t * vx, y: a.y + t * vy }, e = Math.hypot(f.x - YOU.x, f.y - YOU.y);
          if (e < best) { best = e; k = j0; foot = f; }
        }
        path = [foot].concat(path.slice(k));
        var len = best;
        for (var j = 1; j < path.length; j++) len += Math.hypot(path[j].x - path[j - 1].x, path[j].y - path[j - 1].y);
        len += Math.hypot(s.x - path[path.length - 1].x, s.y - path[path.length - 1].y);
        d = len * SIDE;
      }
      legs[id] = { n: i + 1, d: d, b: bearing(s.mx - p.mx, s.my - p.my), prev: i ? routeOrder[i - 1] : null };
      if (path) routePaths[id] = path;
      routeLen += d;
    });
    roundMin = Math.round(routeLen / 75 + sites.length * 5);
    groupProps();
  }
  // Stops that sit within PROP_M of each other along the route are taken as one property (a pool and the tanks
  // of the same building): an approximation, the scan has no lot boundaries. The national guidelines count an
  // agent's day in properties, 20 to 25 a day (Diretrizes Nacionais para a Prevenção e Controle de Epidemias
  // de Dengue, Ministério da Saúde, 2009), so the route is cut into days of PER_DAY properties.
  var PROP_M = 30, PER_DAY = 25, nProps = 0;
  function groupProps() {
    var anchor = null; nProps = 0;
    routeOrder.forEach(function (id) {
      var s = byId[id];
      // a different street, when the router named both, is a different property even if it is close
      var other = anchor && s.street && anchor.street && s.street !== anchor.street;
      if (!anchor || other || Math.hypot(s.mx - anchor.mx, s.my - anchor.my) > PROP_M) { anchor = s; nProps++; }
      legs[id].prop = nProps;
      legs[id].day = Math.ceil(nProps / PER_DAY);
      legs[id].line = Math.round(Math.hypot(s.mx - (legs[id].prev ? byId[legs[id].prev].mx : 0), s.my - (legs[id].prev ? byId[legs[id].prev].my : 0)));
    });
  }
  function nDays() { return Math.ceil(nProps / PER_DAY); }
  // Street route from the scanner (OSRM, foot). Only replaces the straight-line order before the round starts.
  // The nearest named street of each stop, from the router: the closest thing to an address the scan has.
  function setStreets(rt) {
    var ids = rt && rt.streets && (rt.ids || (D.sites || []).map(function (s) { return s.id; }));
    if (!ids || ids.length !== rt.streets.length) return;
    ids.forEach(function (id, i) { if (byId[id] && rt.streets[i]) byId[id].street = rt.streets[i].name; });
  }
  function streetOf(s) { return s.addr ? T('Endereço aproximado: ', 'Approximate address: ') + s.addr : s.street ? T('Rua mais próxima: ', 'Nearest street: ') + s.street : ''; }
  function nearOf(s) { return s.addr || s.street || ''; }
  // An approximate street address (street and number) for a place, asked of the scanner the first time its card
  // or sheet shows. The scanner answers only when it has a geocoding key; without one the street name stays.
  var addrOff = false;
  function wantAddress(s) {
    if (!s || addrOff || !D.key || s.addr !== undefined || location.protocol === 'file:') return;
    s.addr = null;
    var d = D;
    fetch(API + '/address?key=' + encodeURIComponent(D.key) + '&id=' + encodeURIComponent(s.id)).then(function (r) {
      if (r.status === 404) addrOff = true;
      return r.ok ? r.json() : null;
    }).then(function (a) {
      if (!a || !a.address || d !== D) return;
      s.addr = a.address;
      $$('[data-addr="' + CSS.escape(s.id) + '"]').forEach(function (el) { el.hidden = false; $('.addr-txt', el).textContent = streetOf(s); });
    }).catch(function () { /* the street name stays */ });
  }
  function applyStreetRoute(rt) {
    setStreets(rt);
    if (!rt || !rt.order || !rt.legs || rt.order.length !== sites.length || !sites.length) return false;
    if (S && S.P.agent.hist.length) return false;
    // rt.ids: the stops a page-made route was asked for; a scanner route is in the order of D.sites
    var ids = rt.ids || D.sites.map(function (s) { return s.id; });
    if (ids.length !== sites.length || !ids.every(function (id) { return byId[id]; })) return false;
    setRoute(rt.order.map(function (i) { return ids[i]; }), rt.legs);
    routeSrc = 'street';
    if (S) S.P.agent = mkP(routeOrder);
    return true;
  }
  var routeReq = 0;
  function requestStreetRoute() {
    var my = ++routeReq, d = D, ids = sites.map(function (s) { return s.id; });
    (STATIC ? fetch('shared/route.json') : fetch(API + '/route', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      // starts at the rounded scan centre: the exact spot is never sent
      body: JSON.stringify({ start: [d.center.lat, d.center.lon], stops: sites.map(function (s) { return [s.lat, s.lon]; }) })
    })).then(function (r) { return r.ok ? r.json() : null; }).then(function (rt) {
      if (rt && rt.order) { rt.ids = ids; d.route = rt; }   // rt.ids: reused as is when this scan loads again
      if (my !== routeReq || d !== D) return;
      var applied = applyStreetRoute(rt);
      if (!applied && !(rt && rt.streets)) return;
      if (applied) { drawRoute(); paintPins(); }
      if (S.screen === 'result') renderResult();
      if (S.screen === 'deck') {   // cards drawn before the street names came: draw them again
        Object.keys(cardEls).forEach(function (k) { cardEls[k].remove(); delete cardEls[k]; });
        renderDeck();
      }
    }).catch(function () { /* keep the straight-line order */ });
  }

  // Load a scan (the bundled example or one from the scanner) into the page.
  // A live scan's aerial.jpg is 4096 px, 64 MB once decoded; with the map's mask (since removed) and the scan's
  // fade on top, an iPhone ran out of memory and Safari killed the tab (black screen, or the start screen after a
  // reload). Phones and tablets take the scanner's 2048 px copy. The bundled example's aerial.jpg is 2048 px
  // already; its phone copy (api/build_example.py) is 1536 px, 0.8 MB instead of 1.4 MB.
  var SMALL_IMG = window.matchMedia('(pointer: coarse), (max-width: 959px)').matches;
  function aerialUrl(base, src) { return SMALL_IMG && src === 'aerial.jpg' ? base + 'aerial-2k.jpg' : base + src; }
  // The start screen shows the example's image dark and blurred: it gets a small copy made for that
  // (api/build_example.py), so opening the page does not fetch the 1.4 MB image. Any other screen gets the full one,
  // and a start screen that already has it keeps it. The small copy is dropped before the full one is asked for, so
  // it never shows, enlarged and without the start screen's filter, while that one loads.
  var ENTRY_IMG = 'shared/aerial-entry.jpg';
  function setAerial(url) {
    var im = $('#aerial'), cur = im.getAttribute('src');
    var src = S.screen === 'entry' && D === EXAMPLE && cur !== url ? ENTRY_IMG : url;
    if (src === cur) return;
    if (cur === ENTRY_IMG) im.removeAttribute('src');
    im.src = src;
  }
  function setData(d, base) {
    D = d; BASE = base;
    setFrame({ lat: d.center.lat, lon: d.center.lon, side: d.image.side_m }, VIEW_R);
    counts = d.counts || {};
    var you = SPOT && !SPOT.example ? toWorld(SPOT.lat, SPOT.lon) : { x: 0.5, y: 0.5 };
    YOU = { x: you.x, y: you.y, mx: 0, my: 0 };
    placeRing();
    sites = d.sites.map(function (s) {
      var o = Object.assign({}, s);
      o.priority = Math.min(s.priority || 2, 2);
      o.mx = (s.x - you.x) * SIDE;                // metres from your spot
      o.my = (s.y - you.y) * SIDE;
      o.dist_m = Math.round(Math.hypot(o.mx, o.my));
      o.bearing = bearing(o.mx, o.my);
      o.sweep = o.bearing;                        // the sweep turns around your spot
      // the text a person reads, in the page's language (tr: demo/en.js; the scan's own fields stay as they came)
      o.label = trd(s.label); o.fix = trd(s.fix); o.how = trd(s.how); o.src = trd(s.src);
      var q = s.check.indexOf('?');
      if (q > -1) { o.q = trd(s.check.slice(0, q + 1)); o.why = trd(s.check.slice(q + 1).trim()); }
      else { o.q = QUESTION[s.kind] || T('Tem água parada ali?', 'Is water standing there?'); o.why = trd(s.check); }
      o.group = groupOf(s);
      if (o.group === 'strategic' && s.how) o.why = o.how + ' ' + o.why;
      return o;
    }).filter(function (o) { return o.dist_m <= VIEW_R; });   // the scan reaches a bit past your circle
    byId = {};
    sites.forEach(function (s) { byId[s.id] = s; });
    nearOrder = sites.slice().sort(function (a, b) { return a.dist_m - b.dist_m; }).map(function (s) { return s.id; });
    nearRank = {};
    nearOrder.forEach(function (id, i) { nearRank[id] = i; });
    routeSrc = 'straight';
    setRoute(straightRoute());
    if (S) resetRound();
    // The scanner's route covers every site it listed; when the page keeps fewer (the 500 m circle around your
    // own spot), that order does not fit and the page asks for a street route of the stops it kept.
    if (!(d.route && d.route.order && applyStreetRoute(d.route) && d.route.streets) && sites.length) requestStreetRoute();
    setAerial(aerialUrl(base, d.image.src));
    setOverlay('#ovHeat', d.overlays.heat); setOverlay('#ovLow', d.overlays.low);
    app.classList.toggle('heat-flat', !heatHot());
    buildPins();
    drawRoute();
    placeTexts();
    renderGroupChips();
    setAttrib();
  }
  // The aerial image's day, as data.js or the scanner wrote it ("25 dez 2025"), or from its ISO day
  function imgDate(im) { return im.date_label ? trd(im.date_label) : fmtDate(im.date); }
  function imageLine() {
    var im = D && D.image;
    if (!im || !im.date) return '';
    return T('Imagem aérea ', 'Aerial image ') + imgDate(im) + ' · ' + (im.source || 'Esri World Imagery');
  }
  function attribText() {
    var im = D && D.image;
    if (S && baseNow() === 'street') return GOOGLE ? T('Dados do mapa © ', 'Map data © ') + new Date().getFullYear() + ' Google' : T('Mapa © colaboradores do OpenStreetMap', 'Map © OpenStreetMap contributors');
    return T('Imagens: ', 'Imagery: ') + (im && im.source ? im.source + (im.date ? ', ' + imgDate(im) : '') : 'Esri World Imagery') +
      (GOOGLE ? T(' · Ruas © ', ' · Streets © ') + new Date().getFullYear() + ' Google' : T(' · Nomes de ruas: Esri', ' · Street names: Esri')) + T(' · Dados do mapa © colaboradores do OpenStreetMap', ' · Map data © OpenStreetMap contributors');
  }
  // The start screen draws its own copy of the credit: the map's sits under the screen's dark gradient there
  function setAttrib() { var t = attribText(); $$('.attrib, .entry-attrib').forEach(function (e) { e.textContent = t; }); }
  function groupCounts() { var c = {}; sites.forEach(function (s) { c[s.group] = (c[s.group] || 0) + 1; }); return c; }
  // One chip per group on the map: hides or shows that group's pins.
  function renderGroupChips() {
    var box = $('#groupChips'), gc = groupCounts();
    box.innerHTML = GROUPS.filter(function (g) { return gc[g.key]; }).map(function (g) {
      var on = !S || !S.hide[g.key];
      return '<button class="chip chip-g g-' + g.key + '" data-group="' + g.key + '" aria-pressed="' + on + '"><i>' + glyph(g.key) + '</i>' + g.label + ' <b>' + gc[g.key] + '</b></button>';
    }).join('');
    $$('[data-group]', box).forEach(function (b) {
      b.addEventListener('click', function () {
        var g = b.getAttribute('data-group'), on = b.getAttribute('aria-pressed') !== 'true';
        S.hide[g] = !on;
        b.setAttribute('aria-pressed', String(on));
        app.classList.toggle('hide-' + g, !on);
        packPins();
        buzz(6);
        if (S.screen === 'deck') { renderDeck(); updateProgress(); paintPins(); }
      });
    });
    if (S) GROUPS.forEach(function (g) { app.classList.toggle('hide-' + g.key, !!S.hide[g.key] && !!gc[g.key]); });
  }
  function setOverlay(sel, src) { var el = $(sel); if (src) el.src = BASE + src; else el.removeAttribute('src'); }
  // A new spot with no scan yet: frame around it, no image, no places.
  function clearData(c) {
    closeSheet();
    if (S) S.hide = {};   // a new spot starts with every layer shown
    D = { center: c, radius_m: SCAN_R, place: null, image: { side_m: 2 * (SCAN_R + 60) }, overlays: {}, counts: {}, context: {}, sites: [], pending: true };
    BASE = '';
    setFrame({ lat: c.lat, lon: c.lon, side: 2 * (SCAN_R + 60) }, VIEW_R);
    sites = []; byId = {}; nearOrder = []; counts = {};
    var you = toWorld(SPOT.lat, SPOT.lon);
    YOU = { x: you.x, y: you.y, mx: 0, my: 0 };
    placeRing();
    setRoute([]);
    resetRound();
    $('#aerial').removeAttribute('src'); setOverlay('#ovHeat', null); setOverlay('#ovLow', null);
    syncExampleLabel();
    buildPins();
    drawRoute();
    renderGroupChips();
    setAttrib();
  }
  function resetRound() {
    S.P = { resident: mkP(nearOrder), agent: mkP(routeOrder) };
    S.mineDone = {}; S.reported = false; S.scanned = false; S.cap = STEP;
    Object.keys(cardEls).forEach(function (k) { cardEls[k].remove(); delete cardEls[k]; });
  }
  // tr: the scanner names a spot with no place name "Esta área"
  function placeName() { return D && D.place && D.place.name ? tr(D.place.name) : T('Sua região', 'Your area'); }
  function placeFull() {
    var p = D && D.place;
    if (!p) return T('Sua região', 'Your area');
    var tail = [p.city, p.state].filter(Boolean).join(', ');
    return tr(p.name) + (tail && tail.indexOf(p.name) !== 0 ? ' · ' + tail : '');
  }
  function placeTexts() {
    $('#resultEyebrow').textContent = placeName() + T(' · 500 m em volta do seu ponto', ' · 500 m around your spot');
    syncExampleLabel();
  }
  // The bundled example is a stored scan, not one made now: while it is open its screens say what each of its two
  // dates is, the day it was scanned (data.js "built", written by api/build_example.py) and the day of its aerial
  // image, and its plan and reports carry those instead of today.
  function exampleBuilt() { return D && D === EXAMPLE && /^\d{4}-\d\d-\d\d$/.test(EXAMPLE.built || '') ? EXAMPLE.built : ''; }
  var CITY_SHORT = { 'Belo Horizonte': 'BH', 'São Paulo': 'SP', 'Rio de Janeiro': 'Rio' };
  function exampleDates() {
    var b = exampleBuilt(), im = (D && D.image) || {};
    if (!b) return '';
    var img = im.date_label || im.date ? imgDate(im) : '';
    if (EN) return 'scanned ' + fmtDate(b) + (img ? ' · image from ' + img : '');
    return 'varredura de ' + fmtDate(b) + (img ? ' · imagem de ' + img : '');
  }
  function exampleLabel() {
    var t = exampleDates(), p = (D && D.place) || {};
    if (!t) return '';
    var city = EN ? p.city : CITY_SHORT[p.city] || p.city;
    return T('Exemplo', 'Example') + (p.name ? T(' de ', ': ') + p.name + (city ? ', ' + city : '') : '') + ' · ' + t;
  }
  function syncExampleLabel() {
    var t = exampleLabel();
    $$('[data-ex-label]').forEach(function (el) { el.textContent = t; el.hidden = !t; });
  }
  // The day a plan or a report is about: the example's day, or today for a scan made now
  function planDay() { var t = exampleDates(); return t ? T('exemplo · ', 'example · ') + t : today(); }

  /* ---------- Decisions ---------- */
  var DEFS = {
    resident: [
      { key: 'mine', label: T('É meu, vou checar', "It's mine, I'll check"), short: T('Meu', 'Mine'), done: T('Para você checar', 'For you to check'), icon: 'house', dir: 'right', keys: ['ArrowRight', 'm', '1'], tier: 'primary' },
      { key: 'report', label: T('Não é meu, vou avisar', "Not mine, I'll report it"), short: T('Avisar', 'Report'), done: T('Para avisar', 'To report'), icon: 'flag', dir: 'left', keys: ['ArrowLeft', 'r', '2'], tier: 'primary' },
      { key: 'notsite', label: T('Não é criadouro', 'Not a site'), short: T('Descartado', 'Dismissed'), done: T('Não é criadouro', 'Not a breeding site'), icon: 'slash', dir: 'up', keys: ['ArrowUp', 'n', '3'], tier: 'secondary' },
      { key: 'skip', label: T('Pular', 'Skip'), short: T('Pular', 'Skip'), done: T('Pulado', 'Skipped'), icon: 'later', dir: 'down', keys: ['ArrowDown', 's', '4'], tier: 'secondary' }
    ],
    agent: [
      { key: 'visited', label: T('Visitado', 'Visited'), short: T('Visitado', 'Visited'), done: T('Visitado', 'Visited'), icon: 'eye', dir: 'right', keys: ['ArrowRight', 'v', '1'], tier: 'primary' },
      { key: 'treated', label: T('Tratado', 'Treated'), short: T('Tratado', 'Treated'), done: T('Tratado', 'Treated'), icon: 'treated', dir: 'down', keys: ['ArrowDown', 't', '2'], tier: 'primary' },
      { key: 'nobody', label: T('Casa fechada', 'Nobody home'), short: T('Fechada', 'Closed'), done: T('Casa fechada', 'Nobody home'), icon: 'door', dir: 'left', keys: ['ArrowLeft', 'h', '3'], tier: 'secondary' },
      { key: 'notsite', label: T('Não é criadouro', 'Not a site'), short: T('Descartado', 'Dismissed'), done: T('Não é criadouro', 'Not a breeding site'), icon: 'slash', dir: 'up', keys: ['ArrowUp', 'n', '4'], tier: 'secondary' }
    ]
  };
  // Primary pair order on screen: the left button maps to the left swipe.
  var LAYOUT = { resident: ['report', 'mine', 'notsite', 'skip'], agent: ['nobody', 'visited', 'notsite', 'treated'] };
  function def(key, persona) { return DEFS[persona || S.persona].filter(function (d) { return d.key === key; })[0]; }

  /* ---------- State ---------- */
  function mkP(order) { return { order: order.slice(), dec: {}, hist: [], pass: 1 }; }
  var S = {
    persona: 'resident',
    screen: 'entry',
    P: { resident: mkP(nearOrder), agent: mkP(routeOrder) },
    layers: { heat: false, low: false, streets: true },
    base: 'street',                     // what the picker shows: 'street' (map) or 'sat' (aerial image)
    hide: {},
    scanned: false,
    mapOpen: false,
    listOpen: false,
    mineDone: {},
    reported: false,
    cap: 10,
    cam: { cx: 0.5, cy: 0.5, span: 1.05 }
  };
  function P() { return S.P[S.persona]; }
  // A resident's round is the nearest few places, not all of them: 200 cards one at a time is a list nobody
  // finishes. S.cap grows by STEP when they ask for more. An agent's round is always the whole route.
  var STEP = 10, nearRank = {};
  function capped() { return S.persona === 'resident' && sites.length > S.cap; }
  function inRound(id) {
    if (S.hide && byId[id] && S.hide[byId[id].group]) return false;
    return !(S.persona === 'resident' && nearRank[id] >= S.cap);
  }
  function pending(p) { p = p || P(); return p.order.filter(function (id) { return !p.dec[id] && inRound(id); }); }
  function currentId() { return pending()[0] || null; }

  /* ---------- Feedback ---------- */
  function buzz(ms) { try { if (navigator.vibrate) navigator.vibrate(ms || 8); } catch (e) { /* no-op */ } }
  var live = $('#live');
  function say(t) { live.textContent = ''; setTimeout(function () { live.textContent = t; }, 30); }

  var toastEl = $('#toast'), toastTxt = $('.toast-txt', toastEl), toastAct = $('.toast-act', toastEl), toastT = 0, toastFn = null;
  function toast(text, action, fn) {
    toastTxt.textContent = text;
    toastFn = fn || null;
    toastAct.hidden = !action;
    if (action) toastAct.textContent = action;
    placeToast();
    toastEl.classList.add('show');
    clearTimeout(toastT);
    toastT = setTimeout(function () { toastEl.classList.remove('show'); }, action ? 4000 : 2400);
  }
  // On a phone the deck's toast went under the header, over the tally chips and Novo scan: there it now sits
  // just above the action buttons (on a laptop the stylesheet puts it at the bottom of the map). On the summary
  // and the plan it sat over their sticky buttons, on a phone and on a laptop: there it sits just above those.
  var PHONE = window.matchMedia('(max-width: 959px)');
  // A phone on its side: the deck's buttons are a column beside the card (style.css), so there the toast sits
  // at the foot of the card, centred on it, instead of above the column, where it covered the card's middle
  var LAND = window.matchMedia('(max-width: 959px) and (max-height: 500px) and (orientation: landscape)');
  function placeToast() {
    var side = S.screen === 'deck' && LAND.matches;
    var a = S.screen === 'deck' ? PHONE.matches && $(side ? '#stack' : '#actions') : $('#s-' + S.screen + ' .cta-bar');
    var r = a && a.getBoundingClientRect();
    toastEl.style.left = ''; toastEl.style.maxWidth = '';
    if (r && r.height) {
      // placed from the top: in iOS Safari innerHeight is shorter than the box fixed elements sit in, so a
      // bottom offset worked out from it landed the toast over the buttons
      toastEl.style.bottom = 'auto';
      if (side) {
        toastEl.style.left = Math.round(r.left + r.width / 2) + 'px';
        toastEl.style.maxWidth = Math.round(r.width - 16) + 'px';
        toastEl.style.top = Math.round(r.bottom - toastEl.offsetHeight - 12) + 'px';
      } else {
        toastEl.style.top = Math.round(r.top - toastEl.offsetHeight - 14) + 'px';
      }
    } else {
      toastEl.style.top = ''; toastEl.style.bottom = '';
    }
  }
  toastAct.addEventListener('click', function () {
    toastEl.classList.remove('show');
    if (toastFn) toastFn();
  });

  /* ---------- Map ---------- */
  var mapEl = $('#map'), world = $('#world'), pinsEl = $('#pins'), tilesEl = $('#tiles');

  var pinEls = {};
  // Pins a live scan placed before its final list came in, by siteKey: { el, x, y }
  var livePins = {};
  function siteKey(s) { return s.kind + '|' + (+s.lat).toFixed(6) + '|' + (+s.lon).toFixed(6); }
  var youPin = document.createElement('div');
  youPin.className = 'you';
  youPin.innerHTML = '<span class="you-dot"></span><span class="you-lbl">' + T('Você', 'You') + '</span>';
  pinsEl.appendChild(youPin);
  var pickPin = $('.crosshair');
  function buildPins() {
    Object.keys(pinEls).forEach(function (id) { pinEls[id].remove(); });
    pinEls = {};
    sites.forEach(function (s) {
      var b = document.createElement('button');
      b.className = 'pin p' + s.priority + ' k-' + s.kind + ' g-' + s.group;
      b.setAttribute('data-id', s.id);
      b.setAttribute('aria-label', s.label + ', ' + s.dist_m + ' m ' + dirName(s.bearing));
      b.tabIndex = -1;
      b.innerHTML = '<span class="pin-ping"></span>' + pinHTML(s.group);
      b.addEventListener('click', function (e) { e.stopPropagation(); onPin(s.id); });
      pinsEl.appendChild(b);
      pinEls[s.id] = b;
    });
    if (S) setCam(S.cam, true);
  }

  // Move the world to a new frame, keeping the camera on the same ground point.
  function setFrame(f, radius) {
    var old = F && S ? fromWorld(S.cam.cx, S.cam.cy) : null;
    F = f; SIDE = f.side; RING = radius / SIDE;
    resetTiles();
    if (old) { var w = toWorld(old.lat, old.lon); setCam({ cx: w.x, cy: w.y, span: S.cam.span, cover: S.cam.cover }, true); }
  }

  // The circle, its dimmed outside, the sweep and the fade mask sit on your spot (YOU), not on the scan centre.
  var dimHole = 'M500 53.35A446.65 446.65 0 1 0 500.01 53.35Z', dimBox = null;
  function placeRing() {
    var rp = RING * B, cx = YOU.x * B, cy = YOU.y * B, top = cy - rp;
    dimHole = 'M' + cx.toFixed(2) + ' ' + top.toFixed(2) + 'A' + rp.toFixed(2) + ' ' + rp.toFixed(2) + ' 0 1 0 ' + (cx + 0.01).toFixed(2) + ' ' + top.toFixed(2) + 'Z';
    dimBox = null;
    if (S) placeDim(camPlace(S.cam));
    var ring = $('.vec .ring');
    ring.setAttribute('cx', cx.toFixed(2)); ring.setAttribute('cy', cy.toFixed(2)); ring.setAttribute('r', rp.toFixed(2));
    var sw = $('#sweep');
    sw.style.left = (cx - rp).toFixed(2) + 'px'; sw.style.top = top.toFixed(2) + 'px';
    sw.style.width = sw.style.height = (2 * rp).toFixed(2) + 'px';
    world.style.setProperty('--rx', cx.toFixed(2) + 'px');
    world.style.setProperty('--ry', cy.toFixed(2) + 'px');
    world.style.setProperty('--rr', rp.toFixed(2) + 'px');
  }

  // The circle's dimmed outside is a box with the circle cut out. A fixed box (7 km wide) showed its edges as a
  // dark rectangle at city zoom; a huge one would make the map layer huge too (see FIT_MIN). So the box
  // covers what is on screen, with a margin, and the circle; it is redrawn only when the view leaves it.
  function placeDim(p) {
    if (!p) return;
    var m = mapSize(), x0 = -p.tx / p.k, y0 = -p.ty / p.k, x1 = (m.w - p.tx) / p.k, y1 = (m.h - p.ty) / p.k;
    var rp = RING * B, cx = YOU.x * B, cy = YOU.y * B;
    if (dimBox && x0 >= dimBox[0] && y0 >= dimBox[1] && x1 <= dimBox[2] && y1 <= dimBox[3] &&
        dimBox[2] - dimBox[0] < 4 * Math.max(x1 - x0, 2 * rp + 100)) return;   // and not far bigger than needed
    var mx = (x1 - x0) * 0.5, my = (y1 - y0) * 0.5;
    dimBox = [Math.min(x0 - mx, cx - rp - 50), Math.min(y0 - my, cy - rp - 50), Math.max(x1 + mx, cx + rp + 50), Math.max(y1 + my, cy + rp + 50)]
      .map(function (v) { return Math.round(v); });
    $('.vec .dim').setAttribute('d', 'M' + dimBox[0] + ' ' + dimBox[1] + 'H' + dimBox[2] + 'V' + dimBox[3] + 'H' + dimBox[0] + 'Z ' + dimHole);
  }

  function mapSize() { return { w: mapEl.clientWidth, h: mapEl.clientHeight }; }
  // The screen length the camera's span fits into. Never under FIT_MIN px: on a phone the map's height slides to
  // 0 when the cards come up (Começar pelo mais perto, Voltar aos cartões) and back, and a span fitted to those
  // last few pixels zoomed the world out ~1000x, so the map asked for zoom-12 tiles thousands of px wide across
  // a 170,000 px wide masked layer, frame after frame. On an iPhone that was enough for Safari to kill the
  // page, which then reloaded on the start screen with the scan gone. A short map now just crops the view.
  var FIT_MIN = 200, FIT_PAD = 22;
  function fitPx(m, cover) { return cover ? Math.max(m.w, m.h) : Math.min(m.w, Math.max(m.h, FIT_MIN)); }
  function camPlace(c) {
    var m = mapSize();
    if (!m.w || !m.h) return null;
    var k = fitPx(m, c.cover) / (c.span * B);
    return { k: k, tx: m.w / 2 - c.cx * B * k, ty: m.h / 2 - c.cy * B * k };
  }
  // A camera move is animated here, frame by frame, not by CSS transitions: the pins and the number badges are
  // placed for each frame's camera, so they stay on their ground points while the map moves. (With transitions,
  // a badge made for the new zoom appeared at once at its end point and the map slid under it.)
  // packK: while the camera moves, the badges are grouped at one fixed zoom (the wider end of the move), so they
  // do not merge and split on every frame; they regroup once, when the move ends
  var camAnim = 0, packK = 0;
  function setCam(c, instant) {
    if (camAnim) {
      if (instant && c === S.cam) { applyCam(S.cam, 'frame'); return; }   // a re-layout mid-move: keep moving
      cancelAnimationFrame(camAnim); camAnim = 0; packK = 0;
    }
    var from = S.cam && camPlace(S.cam), to = camPlace(c);
    if (instant || reduced() || !from || !to) { applyCam(c, true); return; }
    // Prefetch the end view's tiles, so a zoom out does not show black edges on the way
    var cur = S.cam;
    S.cam = c; renderTiles(); S.cam = cur;
    var m = mapSize(), t0 = performance.now(), DUR = 700;
    mapEl.classList.add('no-anim');
    packK = Math.min(from.k, to.k);
    function frame(now) {
      var t = Math.min(1, (now - t0) / DUR), e = 1 - Math.pow(1 - t, 3);
      if (t >= 1) { camAnim = 0; packK = 0; applyCam(c, true); return; }
      // the same path the old CSS transition took: translate and scale move linearly (eased) on screen
      var k = from.k + (to.k - from.k) * e, tx = from.tx + (to.tx - from.tx) * e, ty = from.ty + (to.ty - from.ty) * e;
      applyCam({ cx: (m.w / 2 - tx) / (B * k), cy: (m.h / 2 - ty) / (B * k), span: fitPx(m) / (B * k) }, 'frame');
      camAnim = requestAnimationFrame(frame);
    }
    camAnim = requestAnimationFrame(frame);
  }
  // mode: true = jump (no transitions), 'frame' = one frame of setCam's animation (no tile requests)
  function applyCam(c, mode) {
    S.cam = { cx: c.cx, cy: c.cy, span: c.span, cover: c.cover, fit: c.fit };
    var p = camPlace(S.cam);
    // Zoomed out past the scan circle (a health unit 2 km off, or the city): the circle is smaller on screen than
    // the part of the map no control covers. Then the fade to black lifts and the map around shows, dimmed.
    // (Measured on screen, not by span: on a phone the summary's fitted view has a span over 1 and is not wide.)
    var ring = p ? 2 * RING * B * p.k / (freeShort() - 2 * FIT_PAD) : 1;
    app.classList.toggle('map-wide', ring < 0.85);
    app.classList.toggle('wide', S.screen !== 'entry' && S.screen !== 'picker' && ring < 0.875);
    if (!p) return;
    if (mode !== 'frame') mapEl.classList.add('no-anim');
    world.style.transform = 'translate(' + p.tx + 'px,' + p.ty + 'px) scale(' + p.k + ')';
    var place = function (el, x, y) {
      el.style.transform = 'translate(' + (p.tx + x * B * p.k) + 'px,' + (p.ty + y * B * p.k) + 'px)';
    };
    place(youPin, YOU.x, YOU.y);
    if (S.pick) place(pickPin, S.pick.x, S.pick.y);
    sites.forEach(function (s) { if (pinEls[s.id]) place(pinEls[s.id], s.x, s.y); });
    Object.keys(livePins).forEach(function (k) { place(livePins[k].el, livePins[k].x, livePins[k].y); });
    care.forEach(function (u) { if (u.el) place(u.el, u.x, u.y); });
    mapEl.style.setProperty('--k', p.k);
    placeDim(p);
    packPins();
    if (mode === 'frame') return;
    void mapEl.offsetWidth; mapEl.classList.remove('no-anim');
    scheduleTiles();
    spanMin();
  }

  // The part of the map no control covers: the layer chips (and the group chips on a laptop) along the top, the
  // credit line, the legend and "Voltar aos cartões" along the bottom, the zoom buttons at the bottom right. On a
  // phone the summary framed the circle in the whole map, and pins sat under the chips, the credit and the zoom
  // buttons. Rectangles in px from the map's top left, for a map h px tall: the top controls keep their distance
  // from the top edge and the bottom ones from the bottom edge, so a map still sliding to its height can be
  // planned for its end height. Two ways round the zoom column: beside it, or above it.
  var OVER_TOP = '.layers, .groups', OVER_BOTTOM = '.attrib, .legend, .map-close', OVER_SIDE = '.zoom';
  function overRects(sel) {
    return $$(sel, mapEl).map(function (el) { return el.getBoundingClientRect(); }).filter(function (r) { return r.width > 0 && r.height > 0; });
  }
  function freeRects(h) {
    var mr = mapEl.getBoundingClientRect(), w = mr.width, top = 0, bot = 0, side = 0, sideTop = h;
    overRects(OVER_TOP).forEach(function (r) { top = Math.max(top, r.bottom - mr.top); });
    overRects(OVER_BOTTOM).forEach(function (r) { bot = Math.max(bot, mr.bottom - r.top); });
    overRects(OVER_SIDE).forEach(function (r) { side = Math.max(side, mr.right - r.left); sideTop = Math.min(sideTop, h - (mr.bottom - r.top)); });
    var list = [{ x0: 0, y0: top, x1: w - side, y1: h - bot }];
    if (side) list.push({ x0: 0, y0: top, x1: w, y1: Math.min(h - bot, sideTop) });
    return list;
  }
  // The free part's short side for the map as it is now. applyCam asks on every frame of a move, so it is kept
  // until the screen, the map's size or the controls shown change.
  var freeMemo = { key: '', v: 0 };
  function freeShort() {
    var m = mapSize(), key = S.screen + m.w + 'x' + m.h + app.className.replace(/\b(map-)?wide\b/g, '');
    if (freeMemo.key !== key) {
      freeMemo.key = key;
      freeMemo.v = Math.max.apply(null, freeRects(m.h).map(function (r) { return Math.min(r.x1 - r.x0, r.y1 - r.y0); }));
    }
    return Math.max(freeMemo.v, FIT_MIN);
  }
  // The map's height once it stops sliding: on a phone each screen sets it (--map-h) and the map eases to it.
  var mapProbe = document.createElement('div');
  mapProbe.setAttribute('aria-hidden', 'true');
  mapProbe.style.cssText = 'position:absolute;left:0;top:0;width:0;height:var(--map-h,0px);visibility:hidden;pointer-events:none';
  app.appendChild(mapProbe);
  // A phone on its side puts the confirm, scan and summary maps beside the panel at full height (style.css), so
  // there --map-h is not the map's height: the summary fitted to a map a third as tall fell back to the plain view.
  function mapHeightEnd() {
    var side = LAND.matches && /^(confirm|scan|result)$/.test(S.screen);
    return (PHONE.matches && !side && mapProbe.offsetHeight) || mapEl.clientHeight;
  }
  // A camera that shows the box x0..x1, y0..y1 (world units) inside the free part of the map, with room for the
  // pins' dots and the number badges at its edges (FIT_PAD). fit: the camera follows when the map's size changes.
  function fitBox(x0, y0, x1, y1) {
    var w = mapEl.clientWidth, h = mapHeightEnd(), best = null;
    if (!w || !h) return null;
    var bw = Math.max(x1 - x0, 1e-4) * B, bh = Math.max(y1 - y0, 1e-4) * B;
    freeRects(h).forEach(function (r) {
      var fw = r.x1 - r.x0 - 2 * FIT_PAD, fh = r.y1 - r.y0 - 2 * FIT_PAD;
      if (fw < 60 || fh < 60) return;
      var k = Math.min(fw / bw, fh / bh);
      if (!best || k > best.k) best = { k: k, fx: (r.x0 + r.x1) / 2, fy: (r.y0 + r.y1) / 2 };
    });
    if (!best) return null;
    var k = best.k;
    return { cx: (x0 + x1) / 2 - (best.fx - w / 2) / (B * k), cy: (y0 + y1) / 2 - (best.fy - h / 2) / (B * k),
             span: fitPx({ w: w, h: h }) / (B * k), fit: 1 };
  }
  // The summary, the deck's map and the end: every place and your spot in view. A few places close by do not
  // zoom in past a bit under the circle's radius.
  function fitPlaces() {
    var x0 = YOU.x, x1 = YOU.x, y0 = YOU.y, y1 = YOU.y, r = RING * 0.4;
    sites.forEach(function (s) { x0 = Math.min(x0, s.x); x1 = Math.max(x1, s.x); y0 = Math.min(y0, s.y); y1 = Math.max(y1, s.y); });
    var cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
    x0 = Math.min(x0, cx - r); x1 = Math.max(x1, cx + r); y0 = Math.min(y0, cy - r); y1 = Math.max(y1, cy + r);
    return (RING && fitBox(x0, y0, x1, y1)) || { cx: YOU.x, cy: YOU.y, span: 0.95 };
  }
  var CAM = {
    entry: { cx: 0.5, cy: 0.5, span: 0.78, cover: true },
    picker: function () { return { cx: YOU.x, cy: YOU.y, span: S.pickSpan || 0.55 }; },
    confirm: function () { return { cx: YOU.x, cy: YOU.y, span: 0.26 }; },
    // On a phone the counter pill sits over the scan map's top and the strip of found crops and the credit over
    // its bottom: the circle is sized and lifted to fit the gap between them (46 px kept above, 104 px below)
    scan: function () {
      var m = mapSize();
      if (!PHONE.matches || !m.h || !RING) return { cx: YOU.x, cy: YOU.y, span: 0.95 };
      var f = fitPx(m), gap = Math.max(m.h - 150, 120), span = Math.max(0.95, 2 * RING * f / gap);
      return { cx: YOU.x, cy: YOU.y + (m.h / 2 - 46 - gap / 2) * span / f, span: span };
    },
    result: fitPlaces,
    deck: fitPlaces,
    end: fitPlaces
  };
  // The phone scan camera depends on the map's height, which slides in from the confirm screen's: refit it. A
  // fitted camera the person has not moved is fitted again too (a phone turned, the toolbar of Safari hiding).
  function refit() {
    if (S.screen === 'scan' && PHONE.matches) setCam(CAM.scan(), true);
    else if (S.cam.fit && typeof CAM[S.screen] === 'function' && !camAnim) setCam(CAM[S.screen](), true);
    else setCam(S.cam, true);
  }
  if (window.ResizeObserver) new ResizeObserver(refit).observe(mapEl);
  else window.addEventListener('resize', refit);

  /* Live map tiles. Four layers share one renderer: the aerial base (Esri) or the street map under the scan
     image, and over it the orthophoto's detail tiles (when the scan has them) and the street names. Shown as a
     web map, never stored by the page. */
  function tileUrl(get) {
    return function (z, x, y) { return get().replace('{z}', z).replace('{x}', x).replace('{y}', y); };
  }
  // With a Google Maps key on the scanner, the street map and the street names come from Google (the scanner
  // passes the tiles on, so the key never reaches this page). Without one: OpenStreetMap and Esri.
  var GOOGLE = false;
  function streetTpl() { return GOOGLE ? API + '/gmap/roadmap/{z}/{x}/{y}' : STREET_TILE; }
  function labelTpl() { return GOOGLE ? API + '/gmap/labels/{z}/{x}/{y}' : LABEL_TILE; }
  if (!STATIC) fetch(API + '/health').then(function (r) { return r.ok ? r.json() : null; }).then(function (h) {
    if (!h || !h.google) return;
    GOOGLE = true;
    LAYERS[1].max = 21; LAYERS[3].max = 21;
    resetTiles(); scheduleTiles();
    setAttrib();
  }).catch(function () { /* opened from disk with no scanner: the open maps stay */ });
  var LAYERS = [
    { el: tilesEl, url: function (z, x, y) { return ESRI_TILE + z + '/' + y + '/' + x; }, min: 3, max: 19, dpr: true, esri: true,
      on: function () { return baseNow() === 'sat'; } },
    { el: tilesEl, cls: ' t-street', url: tileUrl(streetTpl), min: 3, max: 19,
      on: function () { return baseNow() === 'street'; } },
    // inside the scan square only, and only once zoomed past what aerial.jpg holds
    { el: $('#tilesHi'), url: function (z, x, y) { return API + D.image.tiles + z + '/' + x + '/' + y + '.jpg'; }, dpr: true, clip: true,
      min: 20, max: 20, on: function () { return !!(D && D.image && D.image.tiles) && !D.pending && RESULT_MAP[S.screen]; } },
    { el: $('#tilesLbl'), cls: ' t-label', url: tileUrl(labelTpl), min: 12, max: 19,
      on: function () { return S.screen !== 'entry' && baseNow() === 'sat' && S.layers.streets; } }
  ];
  LAYERS.forEach(function (L) { L.els = {}; L.key = ''; });
  var RESULT_MAP = { scan: 1, result: 1, deck: 1, end: 1 };
  // The street map is for finding a spot; once there is a scan, the image the scanner read is the map.
  function baseNow() { return (S.screen === 'picker' || S.screen === 'confirm') && S.base === 'street' ? 'street' : 'sat'; }
  function resetTiles() { LAYERS.forEach(function (L) { L.els = {}; L.key = ''; L.el.innerHTML = ''; }); }
  var tileRaf = 0;
  function scheduleTiles() { if (!tileRaf) tileRaf = requestAnimationFrame(function () { tileRaf = 0; renderTiles(); }); }
  function tileLat(y, n) { return Math.atan(Math.sinh(Math.PI * (1 - 2 * y / n))) * 180 / Math.PI; }
  // Past the deepest zoom Esri has at a spot (18 in many places, 17 in some) it answers a grey "Map data not
  // yet available" tile, not an error. Its tilemap says which tiles exist, 32 x 32 at a time: a missing tile is
  // drawn from its nearest ancestor that exists, scaled up, so zooming in keeps the last real image.
  var ESRI_TILEMAP = ESRI_TILE.replace(/\/tile\/$/, '/tilemap/');
  var AV_MIN = 14, AV_N = 32, avail = {};   // 'z/row/col' of a block: its tilemap, 0 while asked, null = unknown
  function esriHas(z, y, x) {   // true, false, or undefined while the tilemap is on its way
    if (z < AV_MIN) return true;
    var r0 = y - y % AV_N, c0 = x - x % AV_N, k = z + '/' + r0 + '/' + c0, a = avail[k];
    if (a === undefined) {
      avail[k] = 0;
      var done = function (j) { avail[k] = j && j.data && j.location ? j : null; LAYERS[0].key = ''; scheduleTiles(); };
      fetch(ESRI_TILEMAP + k + '/' + AV_N + '/' + AV_N).then(function (r) { return r.ok ? r.json() : null; }).then(done, function () { done(null); });
      return undefined;
    }
    if (a === 0) return undefined;
    if (a === null) return true;   // no answer: ask for the tile as before
    var L = a.location;
    if (y < L.top || x < L.left || y >= L.top + L.height || x >= L.left + L.width) return true;
    return !!a.data[(y - L.top) * L.width + (x - L.left)];
  }
  // The tile to draw for zoom-z tile (x, y): itself or its nearest ancestor with imagery; null while unknown
  function esriBest(z, x, y) {
    for (var zz = z; zz > AV_MIN; zz--) {
      var h = esriHas(zz, y, x);
      if (h === undefined) return null;
      if (h) return { z: zz, x: x, y: y };
      x = Math.floor(x / 2); y = Math.floor(y / 2);
    }
    return { z: zz, x: x, y: y };
  }
  // The start screen shows only the example's dark, blurred image, which covers the whole screen: the map's
  // tiles (about 35 Esri tiles, 800 KB on a phone) start once the person leaves it, and then stay on.
  var mapLive = false;
  function renderTiles() {
    if (!mapLive) { if (S.screen === 'entry') return; mapLive = true; }
    var p = F && camPlace(S.cam), m = mapSize();
    if (!p) return;
    app.setAttribute('data-base', baseNow());
    var u = B * p.k;
    var vx0 = -p.tx / u, vy0 = -p.ty / u, vx1 = (m.w - p.tx) / u, vy1 = (m.h - p.ty) / u;
    var zRaw = Math.log2(u / F.side * 156543.03392 * Math.cos(F.lat * Math.PI / 180));
    LAYERS.forEach(function (L) {
      var want = {}, on = L.on();
      var zWant = Math.round(zRaw + (L.dpr ? Math.log2(Math.min(2, window.devicePixelRatio || 1)) : 0));
      if (on && L.clip && zWant < L.min) on = false;
      var key = 'off';
      if (on) {
        var z = clamp(zWant, L.min, L.max), n = Math.pow(2, z), tc = function (v) { return clamp(Math.floor(v), 0, n - 1); };
        var x0 = vx0, y0 = vy0, x1 = vx1, y1 = vy1;
        if (L.clip) { x0 = Math.max(x0, 0); y0 = Math.max(y0, 0); x1 = Math.min(x1, 1); y1 = Math.min(y1, 1); }
        var nw = fromWorld(x0, y0), se = fromWorld(x1, y1);
        var tx0 = tc((nw.lon + 180) / 360 * n), tx1 = tc((se.lon + 180) / 360 * n);
        var ty0 = tc((1 - merc(nw.lat) / Math.PI) / 2 * n), ty1 = tc((1 - merc(se.lat) / Math.PI) / 2 * n);
        if (x1 <= x0 || y1 <= y0 || (tx1 - tx0 + 1) * (ty1 - ty0 + 1) > 160) return;
        key = [z, tx0, tx1, ty0, ty1].join('/');
        if (key === L.key) return;
        var list = [], seen = {}, wait = false;
        for (var x = tx0; x <= tx1; x++) {
          for (var y = ty0; y <= ty1; y++) {
            var t = L.esri ? esriBest(z, x, y) : { z: z, x: x, y: y };
            if (!t) { wait = true; continue; }
            var tid = t.z + '/' + t.y + '/' + t.x;
            if (!seen[tid]) { seen[tid] = 1; list.push(t); }
          }
        }
        if (wait) return;   // a tilemap is on its way: keep what is drawn, draw again when it lands
        list.forEach(function (t) {
          var z = t.z, x = t.x, y = t.y, n = Math.pow(2, z);
          var id = z + '/' + y + '/' + x, el = L.els[id];
          want[id] = 1;
          if (el) return;
          var a = toWorld(tileLat(y, n), x / n * 360 - 180), b = toWorld(tileLat(y + 1, n), (x + 1) / n * 360 - 180);
          el = document.createElement('img');
          el.className = 'map-tile' + (L.cls || ''); el.alt = ''; el.draggable = false; el.decoding = 'async';
          el.style.cssText = 'left:' + (a.x * B).toFixed(2) + 'px;top:' + (a.y * B).toFixed(2) + 'px;width:' + ((b.x - a.x) * B + (L.cls === ' t-label' ? 0 : 0.4)).toFixed(2) +
            'px;height:' + ((b.y - a.y) * B + (L.cls === ' t-label' ? 0 : 0.4)).toFixed(2) + 'px;z-index:' + z;
          el.onerror = function () {   // one more try, then leave the gap
            var im = this;
            if (im.getAttribute('data-retry')) { im.style.visibility = 'hidden'; return; }
            im.setAttribute('data-retry', '1');
            setTimeout(function () { var u = im.src; im.src = u + (u.indexOf('?') < 0 ? '?' : '&') + 'r=1'; }, 700);
          };
          el.src = L.url(z, x, y);
          L.el.appendChild(el);
          L.els[id] = el;
        });
      } else if (L.key === 'off') return;
      L.key = key;
      // keep the old zoom underneath until the new tiles have had time to load (names go at once: two sizes of
      // the same name on top of each other read as a blur)
      var drop = function () {
        if (L.key !== key) return;
        Object.keys(L.els).forEach(function (id) { if (!want[id]) { L.els[id].remove(); delete L.els[id]; } });
      };
      if (!on || L.cls === ' t-label') drop(); else setTimeout(drop, 900);
    });
  }

  // Heat is drawn (card colour, map layer) only when the built ground here is hotter than around it: the layer
  // shows only the hotter patches, so on a cooler area it read as the opposite of the card.
  function heatHot() { var h = D && D.context && D.context.heat_anom_c; return h != null && h >= 0.3; }
  // A share as the nearest plain fraction: 0.64 -> "2 in 3"

  function setLayer(name, on) {
    if (name === 'heat' && on && !heatHot()) on = false;
    S.layers[name] = on;
    app.classList.toggle('show-' + name, on);
    if (name === 'streets') scheduleTiles();
    $$('[data-layer="' + name + '"]').forEach(function (b) {
      b.setAttribute('aria-pressed', String(on));
      var t = $('.trait-show', b);
      if (t) t.textContent = on ? T('No mapa · ocultar', 'On the map · hide') : T('Mostrar no mapa', 'Show on the map');
    });
  }
  $$('[data-layer]').forEach(function (b) {
    b.addEventListener('click', function () {
      var n = b.getAttribute('data-layer');
      if (n === 'heat' && !heatHot()) return;
      setLayer(n, !S.layers[n]);
      buzz(6);
      if (b.classList.contains('trait') && S.layers[n] && !mqDesk.matches) {
        $('#s-result .sc-body').scrollTo({ top: 0, behavior: reduced() ? 'auto' : 'smooth' });
      }
    });
  });

  // Route line in world coordinates: from your spot, along the streets when the router answered.
  function wpt(p) { return (p.x * B).toFixed(1) + ',' + (p.y * B).toFixed(1); }
  function routePts(ids) {
    var pts = [wpt(YOU)];
    ids.forEach(function (id) {
      (routePaths[id] || []).forEach(function (q) { pts.push(wpt(q)); });
      pts.push(wpt(byId[id]));
    });
    return pts.join(' ');
  }
  function drawRoute() {
    $('#routeLine').setAttribute('points', routeOrder.length ? routePts(routeOrder) : '');
    $('#routeDone').setAttribute('points', '');
  }

  function paintPins() {
    var p = P(), cur = currentId();
    sites.forEach(function (s) {
      var el = pinEls[s.id], d = p.dec[s.id];
      if (!el) return;
      el.className = 'pin p' + s.priority + ' k-' + s.kind + ' g-' + s.group + (S.scanned || el.classList.contains('is-found') ? ' is-found' : '') +
        (d ? ' is-done d-' + d : '') + (s.id === cur && S.screen === 'deck' ? ' is-current' : '');
      $('.pin-n', el).textContent = S.persona === 'agent' && legs[s.id] ? legs[s.id].n : '';
      el.tabIndex = S.scanned && (S.screen === 'deck' || S.screen === 'result' || S.screen === 'end') ? 0 : -1;
    });
    // aim line to the current place
    var aim = $('#aimLine');
    if (cur && S.screen === 'deck') {
      var c = byId[cur], from = S.persona === 'agent' && legs[cur].prev ? byId[legs[cur].prev] : YOU;
      aim.setAttribute('x1', from.x * B); aim.setAttribute('y1', from.y * B);
      aim.setAttribute('x2', c.x * B); aim.setAttribute('y2', c.y * B);
      aim.classList.add('on');
    } else aim.classList.remove('on');
    // done part of the route
    var done = [];
    for (var i = 0; i < routeOrder.length; i++) { if (S.P.agent.dec[routeOrder[i]]) done.push(routeOrder[i]); else break; }
    $('#routeDone').setAttribute('points', done.length ? routePts(done) : '');
    packPins();   // the class names above were rewritten
    saveSoon();
  }

  /* ---------- Map picking: drag to pan, tap to drop the pin, wheel or pinch to zoom ---------- */
  // The pin stays on its ground point while the map moves under it; a tap moves the pin, not the map.
  function dropPick(x, y) {
    S.pick = { x: x, y: y };
    setCam(S.cam, true);
    pickPin.classList.remove('is-dropped'); void pickPin.offsetWidth; pickPin.classList.add('is-dropped');
  }
  var SPAN_MIN = 0.045, SPAN_MAX = 120;   // about 55 m to 150 km across
  var NAV = { picker: 1, confirm: 1, scan: 1, result: 1, deck: 1, end: 1 };   // screens where the map pans and zooms
  // On the aerial image, zooming in stops one step past the deepest zoom Esri is known to have at the map's
  // centre (as it does at zoom 19), so a spot with only zoom 17 or 18 is not blown up into a blur. The
  // scanner's own close-up tiles go deeper. Also called after each camera move, to ask for the tilemaps early.
  function spanMin() {
    if (!F || !NAV[S.screen] || baseNow() !== 'sat' || (RESULT_MAP[S.screen] && D && D.image && D.image.tiles)) return SPAN_MIN;
    var c = fromWorld(S.cam.cx, S.cam.cy), z = 19, n = Math.pow(2, z);
    var x = Math.floor((c.lon + 180) / 360 * n), y = Math.floor((1 - merc(c.lat) / Math.PI) / 2 * n);
    if (!(x >= 0 && x < n && y >= 0 && y < n)) return SPAN_MIN;
    while (z > AV_MIN && esriHas(z, y, x) !== true) { z--; x = Math.floor(x / 2); y = Math.floor(y / 2); }
    return SPAN_MIN * Math.pow(2, 19 - z);
  }
  function zoomTo(span, sx, sy) {
    span = clamp(span, Math.min(spanMin(), S.cam.span), S.screen === 'picker' ? SPAN_MAX : 14);   // around a scan: out to about 18 km
    var m = mapSize(), p = camPlace(S.cam);
    if (!p) return;
    if (sx == null) { sx = m.w / 2; sy = m.h / 2; }
    var wx = (sx - p.tx) / (B * p.k), wy = (sy - p.ty) / (B * p.k);
    var k2 = fitPx(m) / (span * B);
    setCam({ cx: wx - (sx - m.w / 2) / (B * k2), cy: wy - (sy - m.h / 2) / (B * k2), span: span }, true);
    if (S.screen === 'picker') S.pickSpan = span;
  }
  (function () {
    var drag = null, ptrs = {};
    var count = function () { return Object.keys(ptrs).length; };
    var gap = function () { var k = Object.keys(ptrs); return Math.hypot(ptrs[k[0]].x - ptrs[k[1]].x, ptrs[k[0]].y - ptrs[k[1]].y); };
    // A finger lifting over a pin at the end of a pinch or a pan counted as a tap and opened its sheet (iOS).
    // Every finger on the map is counted here, pins included; a click on a pin, a badge or a health unit is
    // dropped while two fingers have touched, and for a moment after a gesture ends. A plain tap still opens it.
    var fingers = {}, multi = false, quietUntil = 0;
    var gestureEnd = function () { quietUntil = performance.now() + 350; };
    mapEl.addEventListener('pointerdown', function (e) {
      if (e.isPrimary) { fingers = {}; multi = false; }   // a new gesture: forget a finger whose lift was missed
      fingers[e.pointerId] = 1;
      if (Object.keys(fingers).length > 1) multi = true;
    }, true);
    var lift = function (e) {
      delete fingers[e.pointerId];
      if (!Object.keys(fingers).length && multi) { multi = false; gestureEnd(); }
    };
    mapEl.addEventListener('pointerup', lift, true);
    mapEl.addEventListener('pointercancel', lift, true);
    mapEl.addEventListener('click', function (e) {
      if ((multi || performance.now() < quietUntil) && e.target.closest('.pin, .pack, .care')) {
        e.stopPropagation(); e.preventDefault();
      }
    }, true);
    mapEl.addEventListener('pointerdown', function (e) {
      if (e.target.closest('.pin, .map-ui button')) return;
      if (S.screen === 'entry') { drag = { tapOnly: true, x: e.clientX, y: e.clientY }; return; }
      if (!NAV[S.screen]) return;
      ptrs[e.pointerId] = { x: e.clientX, y: e.clientY };
      mapEl.setPointerCapture(e.pointerId);
      if (count() === 2) { drag = { pinch: true, d0: Math.max(10, gap()), span0: S.cam.span }; return; }
      var p = camPlace(S.cam);
      drag = { x: e.clientX, y: e.clientY, cx: S.cam.cx, cy: S.cam.cy, k: p.k, moved: false };
    });
    mapEl.addEventListener('pointermove', function (e) {
      if (ptrs[e.pointerId]) ptrs[e.pointerId] = { x: e.clientX, y: e.clientY };
      if (!drag || drag.tapOnly) return;
      if (drag.pinch) { if (count() === 2) zoomTo(drag.span0 * drag.d0 / Math.max(10, gap())); return; }
      var dx = e.clientX - drag.x, dy = e.clientY - drag.y;
      if (Math.hypot(dx, dy) > 4 && !drag.moved) { drag.moved = true; mapEl.classList.add('is-panning'); }
      if (!drag.moved) return;
      setCam({ cx: drag.cx - dx / (B * drag.k), cy: drag.cy - dy / (B * drag.k), span: S.cam.span }, true);
    });
    function up(e) {
      delete ptrs[e.pointerId];
      if (!drag) return;
      var d = drag;
      mapEl.classList.remove('is-panning');
      if (d.pinch) { if (!count()) drag = null; return; }
      drag = null;
      if (d.moved) gestureEnd();
      if (e.type !== 'pointerup') return;
      if (d.tapOnly) {
        if (Math.hypot(e.clientX - d.x, e.clientY - d.y) < 8) { buzz(6); go('picker'); }
        return;
      }
      if (!d.moved && S.screen === 'picker') {
        var r = mapEl.getBoundingClientRect(), p = camPlace(S.cam);
        dropPick((e.clientX - r.left - p.tx) / (B * p.k), (e.clientY - r.top - p.ty) / (B * p.k));
        buzz(6);
      }
    }
    mapEl.addEventListener('pointerup', up);
    mapEl.addEventListener('pointercancel', up);
    mapEl.addEventListener('wheel', function (e) {
      if (!NAV[S.screen]) return;
      e.preventDefault();
      var r = mapEl.getBoundingClientRect();
      zoomTo(S.cam.span * Math.exp(e.deltaY * (e.deltaMode ? 0.05 : 0.0022)), e.clientX - r.left, e.clientY - r.top);
    }, { passive: false });
    $('#zoomIn').addEventListener('click', function () { buzz(4); zoomTo(S.cam.span / 2); });
    $('#zoomOut').addEventListener('click', function () { buzz(4); zoomTo(S.cam.span * 2); });
    $('#baseBtn').addEventListener('click', function () { buzz(6); setBase(S.base === 'street' ? 'sat' : 'street'); });
  })();
  function clamp(v, a, b) { return Math.max(a, Math.min(b, v)); }
  // The picker's base: the street map, or the aerial image with street names. The button names the other one.
  function setBase(b) {
    S.base = b;
    var btn = $('#baseBtn');
    btn.setAttribute('aria-pressed', String(b === 'sat'));
    $('.base-lbl', btn).textContent = b === 'street' ? T('Satélite', 'Satellite') : T('Mapa', 'Map');
    setAttrib();
    scheduleTiles();
  }

  function onPin(id) {
    buzz(6);
    openDetail(id);
  }

  /* ---------- Packing: pins that would sit on top of each other show as one badge with their count ----------
     Worked out again on every camera move, in screen pixels, so zooming in unfolds a badge into its pins and
     zooming out folds them back. A click on a badge lists its places as cards; the pins of a hidden group are left
     out. The current card's pin stays in its group, so the badges hold still while the cards go by; it is drawn on
     top of its badge instead of folding into it. During a scan the live pins fold the same way, but cannot be opened. */
  var packEls = {}, PACK_PX = 30, packOpen = null, packMemo = null;
  // A badge's half width on screen, as style.css draws it: 30 px for 2-9, 36 px for 10-99, wider for 100+
  function packR(n) { return n < 2 ? 12 : n < 10 ? 16 : n < 100 ? 19 : 22; }
  function packGroups(items, f) {
    var ids = items.map(function (s) { return s.id; }).join(',');
    if (packMemo && packMemo.f === f && packMemo.ids === ids) return packMemo.out;
    // First pass: pins within PACK_PX of a seed pin fold into one group
    var cl = [], left = items.slice(), r2 = PACK_PX * PACK_PX;
    while (left.length) {
      var seed = left.shift(), g = [seed], rest = [];
      left.forEach(function (s) { var dx = (s.x - seed.x) * f, dy = (s.y - seed.y) * f; (dx * dx + dy * dy < r2 ? g : rest).push(s); });
      left = rest;
      cl.push(g);
    }
    // Second pass: a badge sits at its group's centre, so it could still cover another badge or a pin ("15" half
    // over "88" at an in-between zoom). The closest pair that would touch merges, until none does.
    var at = function (g) {
      var x = 0, y = 0;
      g.forEach(function (s) { x += s.x; y += s.y; });
      return { x: x / g.length * f, y: y / g.length * f };
    };
    var pos = cl.map(at);
    for (;;) {
      var best = null, bd = Infinity;
      for (var i = 0; i < cl.length; i++) {
        for (var j = i + 1; j < cl.length; j++) {
          if (cl[i].length < 2 && cl[j].length < 2) continue;   // two lone pins: the first pass decided
          var d = Math.hypot(pos[i].x - pos[j].x, pos[i].y - pos[j].y);
          if (d < packR(cl[i].length) + packR(cl[j].length) + 2 && d < bd) { bd = d; best = [i, j]; }
        }
      }
      if (!best) break;
      cl[best[0]] = cl[best[0]].concat(cl[best[1]]); pos[best[0]] = at(cl[best[0]]);
      cl.splice(best[1], 1); pos.splice(best[1], 1);
    }
    var out = cl.filter(function (g) { return g.length > 1; });
    packMemo = { f: f, ids: ids, out: out };
    return out;
  }
  function packPins() {
    var p = F && S && camPlace(S.cam), live = Object.keys(livePins);
    var shown = p && (S.screen === 'scan' || S.screen === 'result' || S.screen === 'deck' || S.screen === 'end');
    var items = [];
    if (shown && S.scanned) {
      items = sites.filter(function (s) {
        var el = pinEls[s.id];
        return el && el.classList.contains('is-found') && !el.classList.contains('is-gone') &&
          !app.classList.contains('hide-' + s.group);
      });
    } else if (shown && live.length) {
      items = live.map(function (k) { return { id: k, x: livePins[k].x, y: livePins[k].y, group: (livePins[k].el.className.match(/g-(\w+)/) || [])[1], live: true }; });
    }
    var groups = shown ? packGroups(items, B * (packK || p.k)) : [], packed = {}, keep = {};
    groups.forEach(function (g) {
      var ids = g.map(function (s) { return s.id; }), key = ids.slice().sort().join(','), x = 0, y = 0;
      var same = g.every(function (s) { return s.group === g[0].group; }) ? g[0].group : 'mix';
      g.forEach(function (s) { if (!pinEls[s.id] || !pinEls[s.id].classList.contains('is-current')) packed[s.id] = 1; x += s.x / g.length; y += s.y / g.length; });
      var el = packEls[key];
      if (!el) {
        el = packEls[key] = document.createElement('button');
        el.innerHTML = '<span class="pack-dot"></span>';
        el.addEventListener('click', function (e) { e.stopPropagation(); if (el._ids) { buzz(6); openPack(el._ids); } });
        pinsEl.appendChild(el);
      }
      el._ids = g[0].live ? null : ids;
      el.className = 'pack g-' + same + (g[0].live ? ' is-live' : '') + (g.length > 9 ? ' big' : '');
      el.tabIndex = g[0].live ? -1 : 0;
      el.setAttribute('aria-label', g.length + T(' lugares juntos neste ponto do mapa', ' places together at this point on the map') + (g[0].live ? '' : T(', abrir a lista', ', open the list')));
      $('.pack-dot', el).textContent = g.length;
      el.style.transform = 'translate(' + (p.tx + x * B * p.k) + 'px,' + (p.ty + y * B * p.k) + 'px)';
      keep[key] = 1;
    });
    Object.keys(packEls).forEach(function (k) { if (!keep[k]) { packEls[k].remove(); delete packEls[k]; } });
    sites.forEach(function (s) {
      var el = pinEls[s.id];
      if (!el) return;
      el.classList.toggle('is-packed', !!packed[s.id]);
      if (packed[s.id]) el.tabIndex = -1;
    });
    live.forEach(function (k) { livePins[k].el.classList.toggle('is-packed', !!packed[k]); });
  }
  // The cards of one badge: nearest first for a resident, in route order for a health agent.
  function openPack(ids) {
    var agent = S.persona === 'agent', p = P();
    var list = ids.map(function (id) { return byId[id]; }).filter(Boolean);
    list.sort(function (a, b) { return agent && legs[a.id] && legs[b.id] ? legs[a.id].n - legs[b.id].n : a.dist_m - b.dist_m; });
    if (!list.length) return;
    var c = {}, order = [];
    list.forEach(function (s) { if (!c[s.kind]) order.push(s.kind); c[s.kind] = (c[s.kind] || 0) + 1; });
    packOpen = ids;
    openSheet(
      h`<h2 id="sheetTitle">${list.length}${T(' lugares juntos', ' places together')}</h2>` +
      h`<p class="muted small">${order.map(function (k) { return nOf(k, c[k]); }).join(' · ')}${T('. Aproxime o mapa para ver cada um.', '. Zoom in on the map to see each one.')}</p>` +
      h`<ul class="pack-list">${list.map(function (s) {
        var d = p.dec[s.id], leg = legs[s.id];
        return raw(h`<li><button class="pk${d ? ' is-done' : ''}" data-id="${s.id}">` +
          h`<span class="pk-img" style="background-image:${cssUrl(BASE + s.crop)}"></span>` +
          h`<span class="pk-txt"><b>${agent && leg ? T('Parada ', 'Stop ') + leg.n + ' · ' : ''}${s.label}</b>` +
          h`<small>${s.dist_m} m ${dirName(s.bearing)}${s.priority === 1 ? T(' · checar primeiro', ' · check first') : ''}</small>` +
          (nearOf(s) ? h`<small>${nearOf(s)}</small>` : '') +
          (d ? h`<span class="pk-st">${icon(def(d).icon)}${def(d).done}</span>` : '') + '</span>' +
          icon('next', 'pk-go') + '</button></li>');
      })}</ul>`,
      'sheet-pack at-left'
    );
    $$('.pk', sheetBody).forEach(function (b) {
      var id = b.getAttribute('data-id'), pin = pinEls[id];
      var peek = function (on) { if (pin) pin.classList.toggle('is-peek', on); };
      b.addEventListener('mouseenter', function () { peek(true); });
      b.addEventListener('mouseleave', function () { peek(false); });
      b.addEventListener('focus', function () { peek(true); });
      b.addEventListener('blur', function () { peek(false); });
      b.addEventListener('click', function () {
        buzz(6); peek(false);
        openDetail(id);
        // the place opens in the same panel, with the way back to the list on top
        $('#sheet').classList.add('at-left');
        sheetBody.insertAdjacentHTML('afterbegin', '<button class="pack-back">' + icon('back') + list.length + T(' lugares juntos', ' places together') + '</button>');
        $('.pack-back', sheetBody).addEventListener('click', function () { buzz(6); openPack(ids); });
      });
    });
  }


  /* ---------- Where to seek care: health units near the scan, from the server's /care (OpenStreetMap) ----------
     Asked for the scan's rounded centre, as the scan itself; distances are worked out here, from the exact spot,
     which stays in the browser. The advice shown with a unit is the Health Ministry's text, verbatim (MOH). */
  var CARE_KIND = EN ? { upa: 'UPA (urgent care)', ps: 'Emergency room', ubs: 'Primary care clinic (UBS)', hospital: 'Hospital' }
    : { upa: 'UPA', ps: 'Pronto-socorro', ubs: 'Unidade básica de saúde', hospital: 'Hospital' };
  var CARE_SHORT = { upa: 'UPA', ps: 'PS', ubs: 'UBS', hospital: 'H' };
  var CARE_CROSS = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9.2 3.5h5.6v5.7h5.7v5.6h-5.7v5.7H9.2v-5.7H3.5V9.2h5.7z"/></svg>';
  var care = [], careEls = [], careReq = 0;
  function kmTxt(m) { return m < 950 ? Math.round(m / 10) * 10 + ' m' : dec(m / 1000, 1) + ' km'; }
  function clearCare() {
    careReq++; care = [];
    app.classList.remove('has-care');
    careEls.forEach(function (el) { el.remove(); }); careEls = [];
    $('#careSec').hidden = true; $('#careBox').innerHTML = '';
  }
  function loadCare() {
    clearCare();
    if (!D || !D.center || !window.fetch) return;
    var my = careReq, c = D.center, url = STATIC ? 'shared/care.json' : API + '/care?lat=' + c.lat.toFixed(3) + '&lon=' + c.lon.toFixed(3);
    $('#careSec').hidden = false;
    $('#careBox').innerHTML = '<p class="muted small">' + T('Procurando unidades de saúde por perto…', 'Looking for health facilities nearby…') + '</p>';
    // The server answers 202 while it asks OpenStreetMap in the background (it can take a minute): ask again every
    // 3 s, for up to 3 min. The public Overpass servers fail now and then (502): one fresh try, then the section stays out
    var wait = function (ms) {
      return new Promise(function (ok) { setTimeout(ok, ms); }).then(function () { if (my !== careReq) throw new Error('stale'); });
    };
    var t0 = Date.now(), failed = 0;
    var get = function () {
      return fetch(url).then(function (r) {
        if (r.status === 202 && Date.now() - t0 < 180000) return wait(3000).then(get);
        if (!r.ok) {
          if (++failed > 1 || r.status === 202) throw new Error('care');
          return wait(4000).then(get);
        }
        return r.json();
      }, function () {   // network error: once more after a pause
        if (++failed > 1) throw new Error('care');
        return wait(4000).then(get);
      });
    };
    get()
      .then(function (j) {
        if (my !== careReq) return;
        care = (j.units || []).map(function (u, i) {
          var w = toWorld(u.lat, u.lon);
          return { i: i, name: u.name, kind: u.kind, pub: !!u.public, lat: u.lat, lon: u.lon, x: w.x, y: w.y,
                   d: Math.hypot(w.x - YOU.x, w.y - YOU.y) * SIDE };
        }).sort(function (a, b) { return a.d - b.d; });
        renderCare();
      })
      .catch(function () { if (my === careReq) { $('#careSec').hidden = true; } });   // offline or opened from disk: no list
  }
  function renderCare() {
    careEls.forEach(function (el) { el.remove(); }); careEls = [];
    if (!care.length) { $('#careBox').innerHTML = '<p class="muted small">' + T('O OpenStreetMap não lista hospital, UPA nem unidade básica a até 3 km daqui.', 'OpenStreetMap lists no hospital, urgent care (UPA) or primary care clinic within 3 km of here.') + '</p>'; return; }
    care.forEach(function (u) {
      var b = document.createElement('button');
      b.className = 'care k-' + u.kind;
      b.setAttribute('aria-label', CARE_KIND[u.kind] + ': ' + u.name + T(', a ', ', ') + kmTxt(u.d) + T('', ' away'));
      b.innerHTML = h`<span class="care-dot">${raw(CARE_CROSS)}</span><span class="care-lbl">${CARE_SHORT[u.kind] || ''}</span>`;
      b.addEventListener('click', function (e) { e.stopPropagation(); buzz(6); openCare(u); });
      pinsEl.appendChild(b);
      careEls.push(b); u.el = b;
    });
    $('#careBox').innerHTML = care.slice(0, 4).map(function (u) {
      return h`<button class="care-row" data-i="${u.i}"><span class="care-dot">${raw(CARE_CROSS)}</span>` +
        h`<span class="care-txt"><b>${u.name}</b><small>${CARE_KIND[u.kind] || ''} · ${kmTxt(u.d)}${T(' do seu ponto', ' from your spot')}</small></span>` +
        icon('next', 'pk-go') + '</button>';
    }).join('') + '<p class="care-src">' + T('Fonte: OpenStreetMap. Confirme se a unidade atende pelo SUS e o horário antes de ir.',
      "Source: OpenStreetMap. Check that the facility serves SUS (Brazil's public health system) patients, and its hours, before you go.") + '</p>';
    $$('.care-row', $('#careBox')).forEach(function (b) {
      b.addEventListener('click', function () {
        var u = care.filter(function (x) { return String(x.i) === b.getAttribute('data-i'); })[0];
        buzz(6); showCare(u); openCare(u);
      });
    });
    app.classList.add('has-care');
    setCam(S.cam, true);
  }
  $('#careChip').addEventListener('click', function () {
    var on = this.getAttribute('aria-pressed') !== 'true';
    this.setAttribute('aria-pressed', String(on));
    app.classList.toggle('hide-care', !on);
    buzz(6);
  });
  // Frame the circle around your spot and the unit together, in the part of the map no control covers. The heat
  // and low-ground layers stay as they are: they are clipped to the circle, so from far out they do not read as a box.
  function showCare(u) {
    var c = fitBox(Math.min(u.x, YOU.x - RING), Math.min(u.y, YOU.y - RING), Math.max(u.x, YOU.x + RING), Math.max(u.y, YOU.y + RING));
    if (!c) {
      var span = Math.max(Math.abs(u.x - YOU.x), Math.abs(u.y - YOU.y)) * 1.5 + 0.5;
      c = { cx: (u.x + YOU.x) / 2, cy: (u.y + YOU.y) / 2, span: span };
    }
    c.fit = 0;
    c.span = clamp(c.span, 0.5, 14);
    setCam(c);
  }
  function openCare(u) {
    var q = MOH.quotes[0];
    openSheet(
      h`<div class="det-head"><span class="care-dot big">${raw(CARE_CROSS)}</span><div><h2 id="sheetTitle">${u.name}</h2>` +
        h`<p class="where"><span class="where-main">${CARE_KIND[u.kind] || ''}</span> · ${kmTxt(u.d)}${T(' do seu ponto, em linha reta', ' from your spot, in a straight line')}</p></div></div>` +
      '<div class="det-block"><h4>' + q.t + '</h4>' + MOH_NOTE + '<blockquote class="care-q"' + MOH_LANG + '>“' + q.pt + '”</blockquote>' +
        '<p class="care-src"><a href="' + MOH.url + '" target="_blank" rel="noopener">' + MOH.label + '</a></p></div>' +
      '<div class="det-block"><h4>' + T('Fonte', 'Source') + '</h4><p>OpenStreetMap' + (u.pub ? T(', que marca esta unidade como pública', ', which marks this facility as public') : '') +
        T('. O mapa não informa se ela atende pelo SUS nem se está aberta agora: confirme antes de ir.',
          '. The map does not say whether it serves SUS (public health system) patients or whether it is open now: check before you go.') + '</p></div>' +
      '<div class="det-acts"><button class="act act-primary act-mine" id="careShow">' + icon('map') + T('Ver no mapa', 'See on the map') + '</button>' +
        h`<a class="act act-secondary" href="https://www.google.com/maps/dir/?api=1&amp;destination=${+u.lat},${+u.lon}" target="_blank" rel="noopener">${icon('next')}${T('Abrir rota', 'Open route')}</a></div>`,
      'sheet-care'
    );
    $('#careShow').addEventListener('click', function () {
      closeSheet();
      // opening the deck's map frames all the places on the next frame: frame the unit after that
      if (S.screen === 'deck' && !S.mapOpen) { setMapOpen(true); requestAnimationFrame(function () { showCare(u); }); }
      else showCare(u);
    });
  }

  /* ---------- Screens ---------- */
  // Where "home" is: the landing page (the story), served at / (its canonical address). Opened from disk, its file.
  var HOME = { href: location.protocol === 'file:' ? '../landing/index.html' : '/', label: T('Voltar à página inicial', 'Back to the home page') };
  function homeLine() { return '<p class="home-line"><a href="' + HOME.href + '">' + HOME.label + '</a></p>'; }
  var BACK = { picker: 'entry', confirm: 'entry', scan: 'confirm', result: 'entry', deck: 'result', end: 'deck' };
  var backBtn = $('#backBtn');
  backBtn.innerHTML = icon('back');
  backBtn.addEventListener('click', function () { buzz(6); stepBack(); });
  $('#scanCancel').addEventListener('click', function () { buzz(6); stepBack(); });

  // Browser history: one entry per step deeper along BACK, so the phone's Back button walks the same path
  // as the in-app one instead of leaving the page. depth(screen) = steps from entry; the hash names the
  // screen and the rounded scan point (3 decimals, as sent to the scanner), never the exact spot.
  function depth(name) { var d = 0; while (BACK[name] && d < 9) { name = BACK[name]; d++; } return d; }
  var hDepth = 0, hSkip = null;
  function hashFor(name) {
    var c = D && D.center && name !== 'entry' && !(SPOT && SPOT.example) ? '@' + D.center.lat.toFixed(3) + ',' + D.center.lon.toFixed(3) : '';
    return '#' + name + c;
  }
  function syncHistory(name) {
    var d = depth(name), st = { screen: name, d: d };
    try {
      if (d > hDepth) { history.pushState(st, '', hashFor(name)); hDepth = d; }
      else if (d < hDepth) { hSkip = st; history.go(d - hDepth); hDepth = d; }   // replaced once popstate lands
      else history.replaceState(st, '', hashFor(name));
    } catch (e) { /* file:// or a sandbox: the in-app Back still works */ }
  }
  function stepBack() {
    if (S.screen === 'deck' && S.mapOpen) { setMapOpen(false); return; }
    if (!BACK[S.screen]) return;
    if (hDepth > 0) history.back();      // popstate does the step
    else go(BACK[S.screen], { back: true });
  }
  window.addEventListener('popstate', function (e) {
    if (hSkip) { var st = hSkip; hSkip = null; history.replaceState(st, '', hashFor(st.screen)); return; }
    var d = e.state && typeof e.state.d === 'number' ? e.state.d : 0;
    if (d > hDepth) { history.go(hDepth - d); return; }   // Forward: stay where the page is
    var keep = { screen: S.screen, d: hDepth };
    // A sheet or the deck's map is closed first, and the page stays on its screen
    if (!sheetWrap.hidden || (S.screen === 'deck' && S.mapOpen)) {
      if (!sheetWrap.hidden) closeSheet(); else setMapOpen(false);
      history.pushState(keep, '', hashFor(S.screen));
      return;
    }
    hDepth = d;
    var t = BACK[S.screen];
    if (t) go(t, { back: true, fromPop: true });
  });

  function go(name, opt) {
    opt = opt || {};
    var prev = S.screen;
    S.screen = name;
    if (prev === 'scan' && name !== 'scan' && !S.scanned) stopScan();   // Cancel or Back: the scanner keeps it cached
    keepPending(name, prev, opt);
    if (!opt.fromPop) syncHistory(name);
    else hDepth = depth(name);
    if (prev !== name) { clearTimeout(toastT); toastEl.classList.remove('show'); }
    if (name !== 'deck') { setMapOpen(false); setListOpen(false); }
    // Choosing a spot shows the plain image: the last scan's heat and low-ground layers belong to that scan.
    if (name === 'entry' || name === 'picker' || name === 'confirm') { setLayer('heat', false); setLayer('low', false); }
    app.setAttribute('data-screen', name);
    $('.topbar .persona').hidden = name === 'entry';   // the start screen has its own switch; text extractors read one
    if (D === EXAMPLE) setAerial(aerialUrl(BASE, D.image.src));   // leaving the start screen: the full image
    setAttrib();
    $$('.screen').forEach(function (s) {
      var on = s.id === 's-' + name;
      s.classList.toggle('is-active', on);
      s.classList.toggle('from-back', on && !!opt.back);
      // inert first: it drops the focus out of the screen being left, so aria-hidden never hides a focused button
      if (on) s.removeAttribute('inert'); else s.setAttribute('inert', '');
      s.setAttribute('aria-hidden', String(!on));
    });
    backBtn.hidden = !BACK[name];
    app.classList.toggle('has-back', !!BACK[name]);
    var enter = ENTER[name];
    if (enter) enter(prev, opt);
    var cam = CAM[name];
    if (cam) requestAnimationFrame(function () { setCam(typeof cam === 'function' ? cam() : cam); });
    paintPins();
    var h = $('#s-' + name + ' [tabindex="-1"]');
    if (h && prev !== name) setTimeout(function () { try { h.focus({ preventScroll: true }); } catch (e) { h.focus(); } }, 60);
  }

  // A spot on its way to a scan (confirm and scan screens) is kept in localStorage, on this device and never
  // sent, so a reload, or iOS Safari reloading a tab it had dropped, comes back to the same point instead of the
  // start screen; the scan screen polls /scan for the same rounded point, which the server's running job answers
  // (no second scan). Not sessionStorage: a person who leaves Safari during the ~2 min scan can come back to a
  // tab iOS rebuilt without it (the start screen, scan lost). Replaying a finished scan is not kept: rd-last-scan
  // reopens that one.
  var PEND_KEY = 'rd-scan-pending', PEND_MAX_MS = 30 * 60 * 1000, pendVia = '';
  function keepPending(name, prev, opt) {
    if (name === 'confirm' && opt.via) pendVia = opt.via;
    var keep = SPOT && (name === 'confirm' || (name === 'scan' && D && (D.pending || prev !== 'result')));
    try {
      if (keep) localStorage.setItem(PEND_KEY, JSON.stringify({ spot: { lat: SPOT.lat, lon: SPOT.lon }, example: !!SPOT.example,
        via: pendVia, screen: name, at: Date.now() }));
      else localStorage.removeItem(PEND_KEY);
    } catch (e) { /* private mode: a reload starts over */ }
  }
  // On load: the kept spot, only when the address still names its screen (a reload or a restored tab keeps the
  // hash; a fresh visit to the page has none) and, for a real spot, the same rounded point.
  function readPending(hash) {
    var p = null;
    try { p = JSON.parse(localStorage.getItem(PEND_KEY) || 'null'); } catch (e) { return null; }
    if (!p || !p.spot || !isFinite(p.spot.lat) || !isFinite(p.spot.lon) || !(Date.now() - p.at < PEND_MAX_MS)) return null;
    var m = /^#(confirm|scan)(?:@(-?\d+\.\d+),(-?\d+\.\d+))?$/.exec(hash || '');
    if (!m || m[1] !== p.screen) return null;
    if (!p.example) {
      var c = roundPt(p.spot);
      if (!m[2] || +m[2] !== c.lat || +m[3] !== c.lon) return null;
    }
    return p;
  }
  function resumePending(p) {
    if (p.example) chooseSpot(EXAMPLE.center, p.via || T('Exemplo', 'Example'), true);
    else chooseSpot({ lat: +p.spot.lat, lon: +p.spot.lon }, p.via || T('Seu ponto', 'Your spot'));
    if (p.screen === 'scan') go('scan');
  }

  var ENTER = {
    entry: function () { resetEntry(); },
    // The pin starts on the current spot; it is placed at once so it travels with the map, not from a corner.
    picker: function () { dropPick(YOU.x, YOU.y); },
    confirm: function (prev, opt) {
      $('#confirmVia').textContent = opt.via || T('Seu ponto', 'Your spot');
      app.classList.remove('pin-drop'); void app.offsetWidth; app.classList.add('pin-drop');
    },
    scan: function () { startScan(); },
    result: function () { renderResult(); },
    deck: function () { renderDeck(true); },
    end: function () { renderEnd(); }
  };

  /* ---------- Entry: choose a spot ---------- */
  // The exact spot stays in the browser. Only a point rounded to ~110 m goes to the scanner.
  function chooseSpot(ll, via, isExample) {
    if (STATIC && !isExample) { openLiveNote(); return; }
    SPOT = { lat: ll.lat, lon: ll.lon, example: !!isExample };
    if (isExample) setData(EXAMPLE, 'shared/');
    else {
      var c = roundPt(ll);
      if (D && !D.pending && D !== EXAMPLE && D.center.lat === c.lat && D.center.lon === c.lon) setData(D, BASE);
      else clearData(c);
    }
    showPlace();
    go('confirm', { via: via });
  }
  var placeReq = 0;
  function showPlace() {
    var el = $('#confirmPlace'), d = D, my = ++placeReq;
    var paint = function () {
      var p = d.place, tail = p ? [p.city, p.state].filter(Boolean).join(', ') : '';
      // The scanner only works in Brazil and on land (the server refuses too): say so before the scan starts
      var c = d.center, w = p && p.where;
      if (c && (c.lat < -33.8 || c.lat > 5.3 || c.lon < -74.1 || c.lon > -34.7)) w = 'abroad';
      var warn = w === 'abroad' ? T('Este ponto fica fora do Brasil. O Radar Dengue só faz a varredura de lugares no Brasil.', 'This spot is outside Brazil. Radar Dengue only scans places in Brazil.')
        : w === 'sea' ? T('Este ponto parece estar no mar ou em água aberta. Mova o marcador para a terra.', 'This spot seems to be at sea or on open water. Move the marker onto land.') : '';
      $('#confirmWarn').textContent = warn;
      $('#confirmWarn').hidden = !warn;
      $('#confirmGo').disabled = !!warn;
      el.innerHTML = '';
      var b = document.createElement('b');
      b.textContent = p ? tr(p.name) : T('Buscando o lugar…', 'Finding the place…');
      el.appendChild(b);
      if (tail && tail.indexOf(p.name) !== 0) el.appendChild(document.createTextNode(' · ' + tail));
    };
    paint();
    if (d.place && (d.place.where || d === EXAMPLE)) return;
    // A place named by the address search still needs `where` (land in Brazil, abroad, or open water)
    fetch(API + '/place?lat=' + d.center.lat.toFixed(ROUND) + '&lon=' + d.center.lon.toFixed(ROUND))
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (p) {
        if (my !== placeReq) return;
        if (d.place) { if (p && p.where) { d.place.where = p.where; paint(); } return; }
        d.place = p && p.name ? p : { name: T('Sua região', 'Your area'), city: '', state: '' };
        paint(); placeTexts();
      })
      .catch(function () { if (my === placeReq) { d.place = { name: T('Sua região', 'Your area'), city: '', state: '' }; paint(); } });
  }

  var useLoc = $('#useLoc'), locReq = 0;
  function resetEntry() {
    locReq++;
    useLoc.classList.remove('is-busy'); useLoc.disabled = false;
    $('.lbl', useLoc).textContent = T('Usar minha localização', 'Use my location');
  }
  useLoc.addEventListener('click', function () {
    if (useLoc.classList.contains('is-busy')) return;
    if (STATIC) { openLiveNote(); return; }
    if (!navigator.geolocation) { toast(T('A localização não está disponível aqui. Digite um endereço.', 'Location is not available here. Type an address.')); return; }
    buzz(8);
    useLoc.classList.add('is-busy');
    $('.lbl', useLoc).textContent = T('Localizando você…', 'Finding you…');
    var my = ++locReq;
    navigator.geolocation.getCurrentPosition(function (pos) {
      if (my !== locReq || S.screen !== 'entry') return;
      resetEntry();
      chooseSpot({ lat: pos.coords.latitude, lon: pos.coords.longitude }, T('Achamos você', 'We found you'));
    }, function (err) {
      if (my !== locReq) return;
      resetEntry();
      if (err.code === 1) openLocNote();
      else toast(T('Não foi possível localizar você. Digite um endereço ou toque no mapa.', 'Could not find your location. Type an address or tap the map.'));
    }, { enableHighAccuracy: true, timeout: 15000, maximumAge: 60000 });
  });

  // Location refused (PERMISSION_DENIED). A page cannot make the browser ask again: with location off for
  // sites (iOS: Location Services > Safari Websites = Never) or a site refused before, the browser answers
  // "denied" at once and shows no prompt. So say where to turn it on, for this kind of device. 30 Nov 2026:
  // the owner's iPhone had Safari Websites on Never and only ever got "A localização está bloqueada".
  var locNote = $('#locNote');
  function locSteps() { return EN ? locStepsEn() : locStepsPt(); }
  function locStepsPt() {
    var ua = navigator.userAgent;
    var ios = /iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1);
    var site = 'no botão à esquerda do endereço';
    if (ios) {
      var app = /CriOS/.test(ua) ? 'Chrome' : /FxiOS/.test(ua) ? 'Firefox' : /EdgiOS/.test(ua) ? 'Edge' : '';
      var safari = !app && /Safari\//.test(ua);   // in-app browsers (Instagram, Facebook...) have no Safari/ token
      var where = 'Abra os <b>Ajustes</b> do iPhone › <b>Privacidade e Segurança</b> › <b>Serviços de Localização</b> e confira se estão ligados.';
      if (safari) return {
        steps: [where,
          'Na mesma tela, toque em <b>Sites do Safari</b> e escolha qualquer opção diferente de <b>Nunca</b>.',
          'Volte aqui e toque em <b>Tentar de novo</b>. O Safari vai perguntar; toque em <b>Permitir</b>.'],
        alt: 'Já estava ligado? Toque ' + site + ' › <b>Ajustes do Site</b> › <b>Localização</b> › <b>Perguntar</b>.'
      };
      if (app) return {
        steps: [where,
          'Na mesma tela, toque em <b>' + app + '</b> e escolha qualquer opção diferente de <b>Nunca</b>.',
          'Volte aqui e toque em <b>Tentar de novo</b>.'],
        alt: ''
      };
      return {
        steps: ['Este link abriu dentro de outro app, que não libera a localização.',
          'Toque no menu do app (<b>⋯</b> ou <b>↗</b>) e escolha <b>Abrir no Safari</b>.',
          'No Safari, toque em <b>Usar minha localização</b> de novo.'],
        alt: '', inApp: true
      };
    }
    if (/Android/.test(ua)) {
      if (/; wv\)/.test(ua)) return {
        steps: ['Este link abriu dentro de outro app, que não libera a localização.',
          'Toque no menu do app (<b>⋮</b>) e escolha <b>Abrir no navegador</b> ou <b>Abrir no Chrome</b>.',
          'No navegador, toque em <b>Usar minha localização</b> de novo.'],
        alt: '', inApp: true
      };
      return {
        steps: ['Toque no ícone à esquerda do endereço › <b>Permissões</b> › <b>Localização</b> e escolha <b>Permitir</b>.',
          'Confira se a localização do celular está ligada: deslize a barra do topo para baixo e ligue <b>Localização</b>.',
          'Volte aqui e toque em <b>Tentar de novo</b>.'],
        alt: ''
      };
    }
    return {
      steps: ['Clique no ícone à esquerda do endereço e permita a <b>localização</b> para este site.',
        'No Mac, confira também <b>Ajustes do Sistema</b> › <b>Privacidade e Segurança</b> › <b>Serviços de Localização</b>, ligado para o seu navegador.',
        'Volte aqui e clique em <b>Tentar de novo</b>.'],
      alt: ''
    };
  }
  function locStepsEn() {
    var ua = navigator.userAgent;
    var ios = /iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1);
    var site = 'the button to the left of the address';
    if (ios) {
      var app = /CriOS/.test(ua) ? 'Chrome' : /FxiOS/.test(ua) ? 'Firefox' : /EdgiOS/.test(ua) ? 'Edge' : '';
      var safari = !app && /Safari\//.test(ua);   // in-app browsers (Instagram, Facebook...) have no Safari/ token
      var where = 'Open the iPhone <b>Settings</b> › <b>Privacy &amp; Security</b> › <b>Location Services</b> and check that they are on.';
      if (safari) return {
        steps: [where,
          'On the same screen, tap <b>Safari Websites</b> and pick any option other than <b>Never</b>.',
          'Come back here and tap <b>Try again</b>. Safari will ask; tap <b>Allow</b>.'],
        alt: 'Was it on already? Tap ' + site + ' › <b>Website Settings</b> › <b>Location</b> › <b>Ask</b>.'
      };
      if (app) return {
        steps: [where,
          'On the same screen, tap <b>' + app + '</b> and pick any option other than <b>Never</b>.',
          'Come back here and tap <b>Try again</b>.'],
        alt: ''
      };
      return {
        steps: ['This link opened inside another app, which does not allow location.',
          'Tap the app\'s menu (<b>⋯</b> or <b>↗</b>) and choose <b>Open in Safari</b>.',
          'In Safari, tap <b>Use my location</b> again.'],
        alt: '', inApp: true
      };
    }
    if (/Android/.test(ua)) {
      if (/; wv\)/.test(ua)) return {
        steps: ['This link opened inside another app, which does not allow location.',
          'Tap the app\'s menu (<b>⋮</b>) and choose <b>Open in browser</b> or <b>Open in Chrome</b>.',
          'In the browser, tap <b>Use my location</b> again.'],
        alt: '', inApp: true
      };
      return {
        steps: ['Tap the icon to the left of the address › <b>Permissions</b> › <b>Location</b> and choose <b>Allow</b>.',
          'Check that the phone\'s location is on: swipe down from the top bar and turn on <b>Location</b>.',
          'Come back here and tap <b>Try again</b>.'],
        alt: ''
      };
    }
    return {
      steps: ['Click the icon to the left of the address and allow <b>location</b> for this site.',
        'On a Mac, also check <b>System Settings</b> › <b>Privacy &amp; Security</b> › <b>Location Services</b>, on for your browser.',
        'Come back here and click <b>Try again</b>.'],
      alt: ''
    };
  }
  function openLocNote() {
    var s = locSteps();
    $('#locNoteSteps').innerHTML = s.steps.map(function (t) { return '<li>' + t + '</li>'; }).join('');
    $('#locNoteAlt').innerHTML = s.alt;
    $('#locNoteAlt').hidden = !s.alt;
    // inside another app's browser the location never works: no "try again", typing an address is the way on
    var addr = $('#locNoteAddr');
    $('#locNoteRetry').hidden = !!s.inApp;
    addr.classList.toggle('btn-primary', !!s.inApp);
    addr.classList.toggle('btn-outline', !s.inApp);
    openNote(locNote, s.inApp ? '#locNoteAddr' : '#locNoteRetry');
  }
  $('#locNoteAddr').addEventListener('click', function () { buzz(6); closeNote(locNote); addrInput.focus(); });
  $('#locNoteRetry').addEventListener('click', function () { buzz(6); closeNote(locNote); useLoc.click(); });

  // Address search as you type (/suggest: Google Places Autocomplete when the server has a key, else Photon):
  // streets, neighbourhoods, cities and places by name. Google's results come without a point; picking one
  // asks /pick for it with the same session token, so Google bills the typing and the pick as one session.
  // It waits for a short pause in typing; Enter takes the highlighted or first result. If Photon fails,
  // Enter falls back to /geocode (Nominatim, one request per search). Results belong to the text they were
  // found for (addrQ): once the text changes they are stale, cannot be picked, and Enter searches again and
  // takes the first new result.
  var addrInput = $('#addrInput'), addrList = $('#addrList'), addrReq = 0, addrRes = [], addrT = 0, addrAbort = null, addrDown = false;
  var addrQ = '', addrPickFirst = false, addrPicking = 0;
  function newSession() {
    var a = new Uint8Array(16); (window.crypto || window.msCrypto).getRandomValues(a);
    return Array.prototype.map.call(a, function (b) { return ('0' + b.toString(16)).slice(-2); }).join('');
  }
  var addrSession = newSession();
  function addrStale() { return addrInput.value.trim() !== addrQ; }
  function gotAddr(q, res) {
    addrQ = q; addrRes = res;
    addrList.classList.remove('stale');
    if (addrPickFirst && res.length) { addrPickFirst = false; pickAddr(0); return true; }
    addrPickFirst = false;
    return false;
  }
  var SUGGEST_MS = 250;
  // The list opens upwards over the entry card. Keep it within the part of the screen still visible above
  // the field: on a phone the keyboard takes the bottom half, and the entry screen is fixed, so a list
  // taller than that could never be scrolled into view.
  function fitAddr() {
    if (!addrList.classList.contains('on')) return;
    // how far the visible part sits below the layout viewport (Safari reports offsetTop as the page scroll)
    var vv = window.visualViewport, top = vv ? Math.max(0, vv.pageTop - window.scrollY) : 0;
    var room = searching()
      ? top + (vv ? vv.height : window.innerHeight) - addrList.getBoundingClientRect().top - 12   // opens down, above the keyboard
      : addrInput.getBoundingClientRect().top - top - 6 - 12;                                     // opens up, over the card
    addrList.style.setProperty('--addr-max', Math.max(120, Math.round(room)) + 'px');
  }
  // On a phone the field moves to the top while it has focus and the results open below it, in the space
  // above the keyboard. A list opening upwards from a field at the bottom made Safari pan the page to show
  // the field, and a drag on the list then panned the page or picked a result instead of scrolling.
  var entryEl = $('#s-entry'), entryScroll = $('#entryScroll'), phoneQ = window.matchMedia('(max-width: 959px)');
  function searching() { return entryEl.classList.contains('searching'); }
  function startSearch() {
    if (!phoneQ.matches) return;
    entryEl.classList.add('searching');
    window.scrollTo(0, 0); entryScroll.scrollTop = 0;
  }
  function endSearch() { entryEl.classList.remove('searching'); }
  if (window.visualViewport) {
    window.visualViewport.addEventListener('resize', fitAddr);
    window.visualViewport.addEventListener('scroll', fitAddr);
  }
  window.addEventListener('resize', fitAddr);
  function closeAddr() {
    addrList.classList.remove('on');
    addrInput.setAttribute('aria-expanded', 'false');
    addrInput.removeAttribute('aria-activedescendant');
  }
  function addrTip(t, cls) {
    addrList.innerHTML = '<li class="addr-tip' + (cls ? ' ' + cls : '') + '">' + t + '</li>';
    addrList.classList.add('on'); fitAddr();
    addrInput.setAttribute('aria-expanded', 'false');
  }
  // The typed words in bold inside a result, like a search box does (accents ignored).
  function markTyped(text, q) {
    var fold = function (t) { return t.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase(); };
    var words = fold(q).split(/\s+/).filter(function (w) { return w.length > 1; });
    var f = fold(text), hit = [];
    if (f.length !== text.length) return esc(text);
    words.forEach(function (w) {
      for (var i = f.indexOf(w); i >= 0; i = f.indexOf(w, i + 1)) {
        if (i === 0 || /[\s,.\-(]/.test(f[i - 1])) for (var j = i; j < i + w.length; j++) hit[j] = true;
      }
    });
    var out = '', on = false;
    for (var k = 0; k < text.length; k++) {
      if (!!hit[k] !== on) { out += hit[k] ? '<b>' : '</b>'; on = !!hit[k]; }
      out += esc(text[k]);
    }
    return out + (on ? '</b>' : '');
  }
  function renderAddr() {
    if (addrRes.length) { showAddr(); return; }
    if (addrInput.value.trim().length < 3) addrTip(T('Digite uma rua, um lugar ou um bairro', 'Type a street, a place or a neighborhood'));
  }
  function showAddr() {
    var q = addrInput.value.trim();
    addrList.innerHTML = addrRes.map(function (r, i) {
      // markTyped escapes the text itself and adds only <b> tags
      return h`<li role="option" id="addrOpt${i}" aria-selected="false" class="addr-opt" data-i="${i}">` +
        icon(r.kind === 'area' ? 'map' : 'pin') +
        h`<span><span class="addr-main">${raw(markTyped(String(r.main || ''), q))}</span><small>${r.sub || ''}</small></span></li>`;
    }).join('');
    addrList.classList.add('on'); fitAddr(); addrList.scrollTop = 0;
    addrInput.setAttribute('aria-expanded', 'true');
    addrInput.removeAttribute('aria-activedescendant');
    $$('.addr-opt', addrList).forEach(function (li) {
      li.addEventListener('mousedown', function (e) { e.preventDefault(); });
      li.addEventListener('click', function () { pickAddr(+li.getAttribute('data-i')); });
    });
  }
  // A rough area to rank nearby results first: the last spot scanned, to 1 decimal (~11 km). Never the
  // exact spot, and nothing before a spot was chosen.
  function addrBias() {
    if (!SPOT || SPOT.example || !D || !D.center) return '';
    return '&lat=' + D.center.lat.toFixed(1) + '&lon=' + D.center.lon.toFixed(1);
  }
  function suggestAddr(now) {
    clearTimeout(addrT);
    var q = addrInput.value.trim(), my = ++addrReq;
    if (addrAbort) { addrAbort.abort(); addrAbort = null; }
    if (q.length < 3) { addrRes = []; renderAddr(); return; }
    var run = function () {
      if (!addrRes.length) addrTip(T('Buscando…', 'Searching…'), 'searching');
      addrAbort = window.AbortController ? new AbortController() : null;
      fetch(API + '/suggest?q=' + encodeURIComponent(q) + addrBias() + '&s=' + addrSession, addrAbort ? { signal: addrAbort.signal } : undefined)
        .then(function (r) { return r.ok ? r.json() : Promise.reject(r.status); })
        .then(function (b) {
          if (my !== addrReq) return;
          addrDown = false;
          if (gotAddr(q, b.results || [])) return;
          if (addrRes.length) showAddr(); else addrTip(T('Nada encontrado. Tente incluir a cidade.', 'Nothing found. Try adding the city.'));
        })
        .catch(function (e) {
          if (my !== addrReq || (e && e.name === 'AbortError')) return;
          addrDown = true; addrRes = []; addrQ = '';
          if (addrPickFirst) { searchAddr(); return; }
          addrTip(T('Sugestões indisponíveis. Aperte Enter para buscar ou toque no mapa.', 'Suggestions unavailable. Press Enter to search or tap the map.'));
        });
    };
    if (now) run(); else addrT = setTimeout(run, SUGGEST_MS);
  }
  // Fallback when Photon does not answer: Nominatim, on Enter only (its policy rules out search-as-you-type).
  function searchAddr() {
    var q = addrInput.value.trim(), my = ++addrReq;
    if (q.length < 3) { addrTip(T('Digite um pouco mais', 'Type a little more')); return; }
    addrTip(T('Buscando…', 'Searching…'), 'searching');
    fetch(API + '/geocode?q=' + encodeURIComponent(q))
      .then(function (r) { return r.ok ? r.json() : Promise.reject(r.status); })
      .then(function (b) {
        if (my !== addrReq) return;
        if (gotAddr(q, (b.results || []).map(function (r) { r.kind = 'address'; return r; }))) return;
        if (addrRes.length) showAddr(); else addrTip(T('Nada encontrado. Tente uma rua e uma cidade.', 'Nothing found. Try a street and a city.'));
      })
      .catch(function () { if (my === addrReq) addrTip(T('A busca não está disponível. Toque no mapa.', 'Search is not available. Tap the map.')); });
  }
  function pickAddr(i) {
    var r = addrRes[i];
    if (!r || addrStale()) return;   // a result for older text: never jump to the wrong place
    buzz(8); closeAddr(); addrInput.blur();
    var via = r.kind === 'place' ? r.main : T('Endereço encontrado', 'Address found');
    if (r.lat != null) { chooseSpot(r, via); return; }
    var my = ++addrPicking, s = addrSession;
    addrSession = newSession();   // the pick ends this session; the next search starts a new one
    fetch(API + '/pick?id=' + encodeURIComponent(r.id) + '&s=' + s)
      .then(function (x) { return x.ok ? x.json() : Promise.reject(x.status); })
      .then(function (p) { if (my === addrPicking) chooseSpot({ lat: p.lat, lon: p.lon }, via); })
      .catch(function () { if (my === addrPicking) toast(T('Não foi possível abrir esse lugar. Tente outro resultado ou toque no mapa.', 'Could not open that place. Try another result or tap the map.')); });
  }
  function hiAddr(nx) {
    var opts = $$('.addr-opt', addrList);
    opts.forEach(function (o, i) { o.classList.toggle('is-hi', i === nx); o.setAttribute('aria-selected', String(i === nx)); });
    if (opts[nx]) { addrInput.setAttribute('aria-activedescendant', opts[nx].id); opts[nx].scrollIntoView({ block: 'nearest' }); }
  }
  addrInput.addEventListener('focus', function () { startSearch(); renderAddr(); });
  addrInput.addEventListener('blur', function () { setTimeout(function () { if (document.activeElement !== addrInput) { closeAddr(); endSearch(); } }, 180); });
  addrInput.addEventListener('input', function () {
    addrPickFirst = false;
    addrList.classList.toggle('stale', addrStale() && addrRes.length > 0);
    $$('.addr-opt.is-hi', addrList).forEach(function (o) { o.classList.remove('is-hi'); });
    suggestAddr(false);
  });
  addrInput.addEventListener('keydown', function (e) {
    if (e.key === 'Enter') {
      e.preventDefault();
      var hi = $('.addr-opt.is-hi', addrList);
      if (addrStale() || !addrRes.length) {
        if (addrInput.value.trim().length < 3) { addrTip(T('Digite um pouco mais', 'Type a little more')); return; }
        addrPickFirst = true;            // search the text as it is now, then take the first result
        if (addrDown) searchAddr(); else suggestAddr(true);
      }
      else if (hi && addrList.classList.contains('on')) pickAddr(+hi.getAttribute('data-i'));
      else pickAddr(0);
    }
    if ((e.key === 'ArrowDown' || e.key === 'ArrowUp') && addrRes.length && !addrStale()) {
      e.preventDefault();
      if (!addrList.classList.contains('on')) showAddr();
      var opts = $$('.addr-opt', addrList), cur = opts.findIndex(function (o) { return o.classList.contains('is-hi'); });
      hiAddr((cur + (e.key === 'ArrowDown' ? 1 : -1) + opts.length) % opts.length);
    }
    if (e.key === 'Escape') { closeAddr(); addrInput.blur(); }
  });
  $('#pickMap').addEventListener('click', function () { buzz(6); go('picker'); });
  function useExample() { chooseSpot(EXAMPLE.center, T('Exemplo', 'Example'), true); }
  $('#tryExample').addEventListener('click', function () { buzz(8); useExample(); });
  // Below the start screen's fold: scrolled to in place, so the hash (which names the screens) is left alone
  $('.entry-more-link').addEventListener('click', function (e) {
    e.preventDefault();
    $('#sobre').scrollIntoView({ behavior: reduced() ? 'auto' : 'smooth' });
  });
  $('#pickGo').addEventListener('click', function () {
    buzz(8);
    var p = S.pick || { x: S.cam.cx, y: S.cam.cy };
    chooseSpot(fromWorld(p.x, p.y), T('Sua escolha', 'Your choice'));
  });
  $('#confirmMove').addEventListener('click', function () { go('picker'); });
  $('#confirmGo').addEventListener('click', function () { buzz(10); go('scan'); });

  /* ---------- Scan ---------- */
  var STAGES = [
    { key: 'image', label: T('Baixando a imagem aérea', 'Downloading the aerial image') },
    { key: 'pool', label: T("Procurando piscinas e caixas-d'água", 'Looking for pools and water tanks') },
    { key: 'pond', label: T('Checando lagoas na última passagem do Sentinel-2', 'Checking ponds in the latest Sentinel-2 pass') },
    { key: 'osm', label: T('Listando borracharias, oficinas e ferros-velhos', 'Listing tire shops, auto repair shops and scrapyards') },
    { key: 'heat', label: T('Medindo o calor da superfície', 'Measuring surface heat') },
    { key: 'low', label: T('Mapeando terreno baixo perto de córregos', 'Mapping low ground near streams') },
    { key: 'build', label: T('Preparando o mapa e as fotos', 'Preparing the map and the photos') }
  ];
  var STAGE_MS = { image: 1400, pool: 2800, tarp: 2600, pond: 900, osm: 900, heat: 1200, low: 1200 };
  var STAGE_EXP = { image: 60, pool: 90, tarp: 3, pond: 25, osm: 30, heat: 70, low: 50, build: 5 };   // seconds, cold scan
  var REVEAL_GROUPS = { pool: ['pool', 'tank'], tarp: ['tarp'], pond: ['pond'], osm: ['strategic'] };
  var scan = null, scanReq = 0;
  function kindCounts() { var c = {}; sites.forEach(function (s) { c[s.kind] = (c[s.kind] || 0) + 1; }); return c; }
  function nOf(k, n) { return n + ' ' + plural(k, n); }
  var STAGE_RESULT = {
    image: function () { return D.image.date ? T('Imagem de ', 'Image from ') + fmtDate(D.image.date) : T('Pronto', 'Done'); },
    pool: function (c) { c = c || kindCounts(); return nOf('pool', c.pool || 0) + ' · ' + nOf(c.tank ? 'tank' : 'water_tank', (c.tank || 0) + (c.water_tank || 0)); },
    tarp: function () { return nOf('tarp', kindCounts().tarp || 0); },
    pond: function () {
      var n = kindCounts().pond || 0;
      if (n) return nOf('pond', n);
      var src = D.sources || {};
      return src.sentinel2_error ? T('Indisponível', 'Unavailable') : src.sentinel2_note ? T('Sem passagem limpa', 'No clear pass') : T('Nenhuma encontrada', 'None found');
    },
    osm: function () {
      var n = groupCounts().strategic || 0;
      var src = D.sources || {};
      if (n) return n + (n === 1 ? T(' lugar listado', ' listed place') : T(' lugares listados', ' listed places'));
      if (src.osm_error && src.places_error) return T('Não checado: nenhuma fonte respondeu', 'Not checked: no source answered');
      if (src.osm_error) return T('Não checado: o OpenStreetMap não respondeu', 'Not checked: OpenStreetMap did not answer');
      return T('Nenhum por perto', 'None nearby');
    },
    heat: function () { var h = D.context && D.context.heat_anom_c; return h == null ? T('Sem passagem limpa', 'No clear pass') : signedC(h); },
    low: function () { var l = D.context && D.context.low_ground_share; return l == null ? T('Indisponível', 'Unavailable') : Math.round(l * 100) + T('% da área construída', '% of the built-up area'); },
    build: function () { return T('Pronto', 'Done'); }
  };
  function signedC(h) { return (h > 0.05 ? '+' : h < -0.05 ? '−' : '') + dec(Math.abs(h), 1) + ' °C'; }
  // A number with a decimal comma, as written in Brazil: 1.5 -> "1,5" (a decimal point in English)
  function dec(v, n) { return EN ? v.toFixed(n) : v.toFixed(n).replace('.', ','); }
  // Short date, "25 dez 2025" ("Dec 25, 2025" in English): takes an ISO day ("2025-12-25") or a Date
  var MESES = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
  function fmtDate(iso) {
    if (/^\d{4}$/.test(String(iso))) return String(iso);   // an orthophoto survey: only the year is known
    var d = iso instanceof Date ? iso : new Date(iso + 'T12:00:00');
    if (EN) return MONTHS_EN[d.getMonth()] + ' ' + d.getDate() + ', ' + d.getFullYear();
    return d.getDate() + ' ' + MESES[d.getMonth()] + ' ' + d.getFullYear();
  }

  function stopScan() {
    scanReq++;
    if (scan) { cancelAnimationFrame(scan.raf); clearTimeout(scan.poll); }
    scan = null;
    closeLowRes();
    clearLive();
    $('#sweep').classList.remove('spin', 'on');
  }
  function renderStages(list) {
    $('#stages').innerHTML = list.map(function (st) {
      return h`<li class="stage" data-k="${st.key}"><span class="st-mark" aria-hidden="true"><i></i></span>` +
        h`<span class="st-txt"><span class="st-lbl">${tr(st.label)}</span><span class="st-sub">${trd(st.detail) || ''}</span></span>` +
        '<span class="st-res"></span><span class="st-bar"><i></i></span></li>';
    }).join('');
    return $$('#stages .stage');
  }
  function stageDone(li, key) {
    li.setAttribute('data-s', 'done');
    $('.st-res', li).textContent = STAGE_RESULT[key] ? STAGE_RESULT[key]() : '';
    if (key === 'image') app.classList.add('img-ready');
    if (key === 'heat' && D.overlays.heat && heatHot()) setLayer('heat', true);
    if (key === 'low' && D.overlays.low && !S.layers.heat) setLayer('low', true);   // one layer at a time: heat when hot, else low ground
  }
  function setFound(n) {
    $('#foundN').textContent = n;
    $('#foundLbl').textContent = n === 1 ? T('lugar para checar até agora', 'place to check so far') : T('lugares para checar até agora', 'places to check so far');
  }
  function startScan() {
    stopScan();
    S.scanned = false;
    clearCare();
    setLayer('heat', false); setLayer('low', false);
    sites.forEach(function (s) { if (pinEls[s.id]) pinEls[s.id].classList.remove('is-found'); });
    app.classList.add('scanning');
    app.classList.remove('scan-done', 'img-ready', 'scan-failed');
    $('#scanErr').hidden = true;
    $('#scanCancel').hidden = true;
    $('#scanTime').hidden = true;
    setFound(0);
    if (D.pending) liveScan(); else playScan();
  }

  // A scan already in hand (the example, or a point scanned before): play it back.
  function playScan() {
    var t = 0, tl = [];
    (D.stages || STAGES).forEach(function (st) { var ms = STAGE_MS[st.key] || 1000; tl.push({ key: st.key, a: t, b: t + ms, st: st }); t += ms; });
    var total = t, reveal = [];
    tl.forEach(function (seg) {
      var groups = REVEAL_GROUPS[seg.key] || [];
      sites.filter(function (s) { return groups.indexOf(s.group) > -1; }).forEach(function (s) {
        reveal.push({ id: s.id, at: seg.a + 150 + (s.sweep / 360) * (seg.b - seg.a - 300) });
      });
    });
    reveal.sort(function (a, b) { return a.at - b.at; });
    var stageEls = renderStages(tl.map(function (x) { return x.st; }));
    $('#scanSkip').hidden = false;
    var start = performance.now(), ri = 0, lastStage = -1, found = 0, sweep = $('#sweep');
    scan = { skip: false };
    function frame(now) {
      var el = scan.skip ? total + 1 : now - start;
      for (var i = 0; i < tl.length; i++) {
        var seg = tl[i], li = stageEls[i];
        var state = el >= seg.b ? 'done' : el >= seg.a ? 'on' : 'todo';
        if (li.getAttribute('data-s') !== state) {
          if (state === 'done') stageDone(li, seg.key); else li.setAttribute('data-s', state);
          if (state === 'on' && i !== lastStage) { lastStage = i; say(tr(seg.st.label)); }
        }
        if (state === 'on') $('.st-bar i', li).style.transform = 'scaleX(' + ((el - seg.a) / (seg.b - seg.a)).toFixed(3) + ')';
      }
      var cur = tl.filter(function (s) { return el >= s.a && el < s.b; })[0];
      if (cur && (cur.key === 'pool' || cur.key === 'tarp')) {
        sweep.style.transform = 'rotate(' + ((el - cur.a - 150) / (cur.b - cur.a - 300) * 360) + 'deg)';
        sweep.classList.add('on');
      } else sweep.classList.remove('on');
      if (el > tl[0].b - 500) app.classList.add('img-ready');
      while (ri < reveal.length && reveal[ri].at <= el) {
        var s = byId[reveal[ri].id];
        pinEls[s.id].classList.add('is-found');
        found++;
        ri++;
      }
      setFound(found);
      if (el < total) scan.raf = requestAnimationFrame(frame);
      else finishScan();
    }
    scan.raf = requestAnimationFrame(frame);
  }

  // A new point: ask the scanner, show its stages while it works (about 2 minutes cold), then reveal.
  // A finished stage shows what it found so far (from the batches); a stage past its usual time says it is
  // still working instead of a bar that stops short. Network hiccups and 5xx answers are retried with backoff.
  var LIVE_RES = {
    image: function () { return T('Pronto', 'Done'); },
    pool: function (c) { return STAGE_RESULT.pool(c); },
    pond: function (c, src) { return src['sentinel-2'] == null ? T('Indisponível', 'Unavailable') : (c.pond ? nOf('pond', c.pond) : T('Nenhuma encontrada', 'None found')); },
    osm: function (c, src) {
      if (src.osm == null && src.places == null) return T('Não checado', 'Not checked');
      var n = (src.osm || 0) + (src.places || 0);
      return n + (n === 1 ? T(' lugar listado', ' listed place') : T(' lugares listados', ' listed places'));
    }
  };
  var RETRY_MS = [2000, 4000, 8000, 15000, 15000];
  var BUSY_MSG = T('Muitas buscas agora. Tente de novo em um minuto.', 'Too many scans right now. Try again in a minute.');
  function clock(sec) { sec = Math.max(0, Math.floor(sec)); return Math.floor(sec / 60) + ':' + ('0' + sec % 60).slice(-2); }
  function liveScan() {
    var my = scanReq, c = D.center, stageEls = renderStages(STAGES), sweep = $('#sweep'), timeEl = $('#scanTime');
    var cur = -1, curT = performance.now(), sweepA = 0, lastT = curT, fails = 0, lastTxt = '';
    var srvT = 0, pollT = performance.now();
    $('#scanSkip').hidden = true;
    $('#scanCancel').hidden = false;
    timeEl.hidden = false; timeEl.textContent = T('0:00 · costuma levar uns 2 min', '0:00 · usually takes about 2 min');
    sweep.classList.add('on', 'spin');
    scan = { live: true, batches: [] };
    function liveCounts() {
      var kinds = {}, src = {};
      scan.batches.forEach(function (bt) { src[bt.source] = 0; });
      Object.keys(livePins).forEach(function (k) {
        var lp = livePins[k];
        kinds[lp.kind] = (kinds[lp.kind] || 0) + 1;
        if (lp.src) src[lp.src] = (src[lp.src] || 0) + 1;
      });
      return { kinds: kinds, src: src };
    }
    function setStage(key, stageS) {
      var i = STAGES.findIndex(function (st) { return st.key === key; });
      if (i < 0 || i <= cur) return;
      var lc = liveCounts();
      for (var j = Math.max(cur, 0); j < i; j++) {
        var k = STAGES[j].key;
        stageEls[j].setAttribute('data-s', 'done');
        stageEls[j].classList.remove('slow');
        $('.st-res', stageEls[j]).textContent = LIVE_RES[k] ? LIVE_RES[k](lc.kinds, lc.src) : T('Pronto', 'Done');
      }
      cur = i; curT = performance.now() - (stageS || 0) * 1000;
      stageEls[i].setAttribute('data-s', 'on');
      $('.st-res', stageEls[i]).textContent = '';
      say(STAGES[i].label);
    }
    setStage('image');
    function frame(now) {
      if (my !== scanReq) return;
      var li = stageEls[cur], exp = STAGE_EXP[STAGES[cur].key] * 1000, t = now - curT;
      var slow = !scan.queued && t > exp * 1.5;
      if (li.classList.contains('slow') !== slow) {
        li.classList.toggle('slow', slow);
        $('.st-res', li).textContent = slow ? T('Ainda trabalhando…', 'Still working…') : '';
      }
      $('.st-bar i', li).style.transform = 'scaleX(' + (scan.queued ? 0 : 0.92 * (1 - Math.exp(-t / exp))).toFixed(3) + ')';
      var sec = srvT + (now - pollT) / 1000, txt;
      if (scan.lost) txt = T('Sem contato com o scanner. Tentando de novo…', 'No contact with the scanner. Trying again…');
      else if (scan.queued) txt = T('Outra varredura está em andamento', 'Another scan is running') + (scan.ahead > 1 ? T(' (' + scan.ahead + ' na frente)', ' (' + scan.ahead + ' ahead)') : '') + T('. A sua começa em seguida.', '. Yours starts next.');
      else txt = clock(sec) + (sec > 240 ? T(' · está demorando mais que o normal', ' · taking longer than usual') : T(' · costuma levar uns 2 min', ' · usually takes about 2 min'));
      if (txt !== lastTxt) { timeEl.textContent = txt; lastTxt = txt; }
      sweepA = (sweepA + (now - lastT) * 0.12) % 360; lastT = now;
      sweep.style.transform = 'rotate(' + sweepA + 'deg)';
      scan.raf = requestAnimationFrame(frame);
    }
    scan.raf = requestAnimationFrame(frame);
    function retry() {
      if (fails >= RETRY_MS.length) { failScan(T('Sem contato com o scanner. Confira sua conexão e tente de novo.', 'No contact with the scanner. Check your connection and try again.')); return; }
      scan.lost = true;
      scan.poll = setTimeout(poll, RETRY_MS[fails++]);
    }
    function progress(b) {
      fails = 0; scan.lost = false;
      var wasQueued = scan.queued;
      scan.queued = b.status === 'queued'; scan.ahead = b.ahead || 0;
      if (scan.queued) { $('.st-res', stageEls[0]).textContent = T('Na fila', 'In line'); curT = performance.now(); return; }
      if (wasQueued) $('.st-res', stageEls[0]).textContent = '';
      srvT = b.elapsed_s || 0; pollT = performance.now();
      scan.batches = b.batches || [];
      showLive(b);
      setStage(b.stage, b.stage_s);
      if (lowResImage(b.image)) askLowRes();
    }
    var pollN = 0;
    function poll() {
      var n = ++pollN;   // only the latest poll's answer counts (kick() can start one while another is out)
      fetch(API + '/scan?lat=' + c.lat.toFixed(ROUND) + '&lon=' + c.lon.toFixed(ROUND) + '&radius=' + SCAN_R)
        .then(function (r) {
          return r.json().then(function (b) { return { st: r.status, b: b }; }, function () { return { st: r.status, b: null }; });
        })
        .then(function (res) {
          if (my !== scanReq || n !== pollN) return;
          if (S.screen !== 'scan') { stopScan(); return; }
          var b = res.b;
          if (res.st === 202 && b) { progress(b); scan.poll = setTimeout(poll, 1500); return; }
          if (res.st === 200 && b && b.sites) {
            if (lowResImage(b.image)) askLowRes();
            // the notice is still open: the result waits until the person chooses to go on
            if (!lowRes.hidden) { scan.lowLand = function () { if (my === scanReq) landScan(b, stageEls); }; return; }
            landScan(b, stageEls); return;
          }
          if (b && (b.status === 'error' || b.status === 'refused')) { failScan(tr(b.message) || T('A varredura falhou. Tente de novo em um minuto.', 'The scan failed. Try again in a minute.')); return; }
          // 429: too many scans at once, or from this address (api/server.py, SCAN_LIMITS)
          if (res.st === 429) { failScan(tr(b && b.message) || BUSY_MSG); return; }
          retry();   // a 5xx or a reply that is not ours: the server may be restarting
        })
        .catch(function () { if (my === scanReq && n === pollN) retry(); });
    }
    // Back from Safari's back/forward cache: a poll frozen mid-flight may never answer; ask again now
    scan.kick = function () { if (my !== scanReq) return; clearTimeout(scan.poll); fails = 0; poll(); };
    poll();
  }
  // No zoom-19 imagery at this spot (Esri has only zoom 18 in many places): the detectors, trained at 0.28 m/px,
  // do not run. Say so over the whole screen as soon as the scanner knows the zoom, once per scan; the scan
  // keeps going underneath. The person goes on with this spot or switches to the bundled example.
  var lowRes = $('#lowRes');
  function lowResImage(im) { return !!(im && im.zoom && im.zoom < 19); }
  function askLowRes() {
    if (!scan || scan.lowAsked) return;
    scan.lowAsked = true;
    lowRes.hidden = false;
    void lowRes.offsetWidth;
    lowRes.classList.add('open');
    setTimeout(function () { $('#lowResDemo').focus({ preventScroll: true }); }, 60);
    say($('#lowResTitle').textContent + '. ' + $('#lowResMsg').textContent);
  }
  function closeLowRes() { lowRes.classList.remove('open'); lowRes.hidden = true; }
  $('#lowResGo').addEventListener('click', function () {
    buzz(8);
    closeLowRes();
    if (scan && scan.lowLand) { var land = scan.lowLand; scan.lowLand = null; land(); }
  });
  $('#lowResDemo').addEventListener('click', function () { buzz(8); closeLowRes(); showExample(); });
  // keep Tab between the notice's two buttons
  lowRes.addEventListener('keydown', function (e) {
    if (e.key !== 'Tab') return;
    var a = $('#lowResGo'), b = $('#lowResDemo');
    if (e.shiftKey && document.activeElement === a) { e.preventDefault(); b.focus(); }
    else if (!e.shiftKey && document.activeElement === b) { e.preventDefault(); a.focus(); }
  });

  // While the scanner works: show its aerial square as soon as it exists, and pop each place as its source ends.
  // Places sit at the scanner's x, y in that square, as the final list will; only those within VIEW_R of you.
  function showLive(b) {
    if (b.image && !scan.img) {
      scan.img = true;
      BASE = API + '/scans/' + encodeURIComponent(b.key) + '/';
      var im = $('#aerial');
      im.addEventListener('load', function onLoad() { im.removeEventListener('load', onLoad); app.classList.add('img-ready'); });
      im.src = aerialUrl(BASE, b.image.src);
    }
    // Distances as setData will measure them: in the image's own frame (side_m), not this placeholder one
    var side = b.image ? b.image.side_m : SIDE, f = SIDE / side, added = 0;
    var yx = 0.5 + (YOU.x - 0.5) * f, yy = 0.5 + (YOU.y - 0.5) * f;
    (b.sites || []).forEach(function (s) {
      var k = siteKey(s), bt = (b.batches || [])[s.batch - 1];
      if (livePins[k] || Math.round(Math.hypot((s.x - yx) * side, (s.y - yy) * side)) > VIEW_R) return;
      var el = document.createElement('button');
      el.className = 'pin p' + Math.min(s.priority || 2, 2) + ' k-' + s.kind + ' g-' + s.group;
      el.tabIndex = -1;
      el.setAttribute('aria-hidden', 'true');
      el.innerHTML = '<span class="pin-ping"></span>' + pinHTML(s.group);
      pinsEl.appendChild(el);
      livePins[k] = { el: el, x: s.x, y: s.y, kind: s.kind, src: bt && bt.source };
      added++;
    });
    if (!added) return;
    setCam(S.cam, true);
    Object.keys(livePins).forEach(function (k) { livePins[k].el.classList.add('is-found'); });
    setFound(Object.keys(livePins).length);
  }
  function clearLive() {
    Object.keys(livePins).forEach(function (k) { livePins[k].el.remove(); });
    livePins = {};
  }
  function landScan(body, stageEls) {
    var my = scanReq;
    var place = D.place;
    var shown = livePins;
    livePins = {};
    cancelAnimationFrame(scan.raf);
    setData(body, API + '/scans/' + encodeURIComponent(body.key) + '/');
    if (!D.place && place) D.place = place;
    placeTexts(); showPlace();
    app.classList.add('scanning');
    STAGES.forEach(function (st, i) {
      $('.st-bar i', stageEls[i]).style.transform = '';
      var d = (D.stages || []).filter(function (x) { return x.key === st.key; })[0];
      if (d && d.detail) $('.st-sub', stageEls[i]).textContent = trd(d.detail);
      stageDone(stageEls[i], st.key);
    });
    // Places a live scan already showed keep their pin (no second pop); the ones the final list drops fade out.
    var kept = 0, keep = {};
    sites.forEach(function (s) {
      var k = siteKey(s);
      if (!shown[k]) return;
      keep[k] = true;
      $('.pin-dot', pinEls[s.id]).style.animation = $('.pin-ping', pinEls[s.id]).style.animation = 'none';
      pinEls[s.id].classList.add('is-found');
      kept++;
    });
    Object.keys(shown).forEach(function (k) {
      var el = shown[k].el;
      if (keep[k]) { el.remove(); return; }
      el.classList.add('is-gone');
      setTimeout(function () { el.remove(); }, 400);
    });
    // One full turn of the sweep reveals the places it passes; after a live scan, a short one for the rest.
    var sweep = $('#sweep'), order = sites.filter(function (s) { return !keep[siteKey(s)]; }).sort(function (a, b) { return a.sweep - b.sweep; });
    var t0 = performance.now(), dur = reduced() ? 300 : Object.keys(shown).length ? 700 : 2400, ri = 0;
    sweep.classList.remove('spin'); sweep.classList.add('on');
    function frame(now) {
      if (my !== scanReq) return;
      var a = Math.min(1, (now - t0) / dur) * 360;
      sweep.style.transform = 'rotate(' + a + 'deg)';
      while (ri < order.length && order[ri].sweep <= a) {
        pinEls[order[ri].id].classList.add('is-found');
        ri++;
      }
      setFound(kept + ri);
      if (a < 360) scan.raf = requestAnimationFrame(frame);
      else { sweep.classList.remove('on'); finishScan(); }
    }
    // A hidden tab gets no animation frames: a scan that lands while the person is in another app finishes now,
    // so it is saved before iOS can drop the tab
    if (document.hidden) frame(t0 + dur);
    else scan.raf = requestAnimationFrame(frame);
  }
  function failScan(msg) {
    stopScan();
    app.classList.add('scan-failed');
    $$('#stages .stage[data-s="on"]').forEach(function (li) { li.setAttribute('data-s', 'todo'); });
    $('#scanErrMsg').textContent = msg;
    $('#scanErr').hidden = false;
    $('#scanCancel').hidden = true;
    $('#scanTime').hidden = true;
    // on a phone the sheet can hold the error below the fold
    requestAnimationFrame(function () { $('#scanErr').scrollIntoView({ block: 'nearest', behavior: reduced() ? 'auto' : 'smooth' }); });
    say(msg);
  }
  $('#scanRetry').addEventListener('click', function () { buzz(8); startScan(); });
  // From the scan screen straight to the example: go('scan') again, so the camera, the map tiles and the address
  // bar move to the example too (startScan alone played it over the old spot's frame, on a black map).
  function showExample() { SPOT = { lat: EXAMPLE.center.lat, lon: EXAMPLE.center.lon, example: true }; setData(EXAMPLE, 'shared/'); showPlace(); go('scan'); }
  $('#scanExample').addEventListener('click', function () { buzz(8); showExample(); });
  function finishScan() {
    S.scanned = true;
    app.classList.remove('scanning');
    app.classList.add('scan-done');
    $('#scanSkip').hidden = true;
    $('#scanCancel').hidden = true;
    $('#scanTime').hidden = true;
    $('#foundN').textContent = sites.length;
    $('#foundLbl').textContent = sites.length === 1 ? T('lugar para checar', 'place to check') : T('lugares para checar', 'places to check');
    say(sites.length + (sites.length === 1 ? T(' lugar para checar', ' place to check') : T(' lugares para checar', ' places to check')));
    buzz([10, 40, 10]);
    paintPins();
    loadCare();
    saveScan();
    setTimeout(function () { if (S.screen === 'scan') go('result'); }, reduced() ? 500 : 1100);
  }
  $('#scanSkip').addEventListener('click', function () { if (scan) scan.skip = true; });

  /* ---------- Result ---------- */
  function renderResult() {
    var agent = S.persona === 'agent', n = sites.length, c = kindCounts();
    placeTexts();
    $('#h-result').textContent = !n ? T('Nada visto de cima', 'Nothing seen from above') : agent ? n + (n === 1 ? T(' parada no seu roteiro', ' stop on your route') : T(' paradas no seu roteiro', ' stops on your route')) : n + (n === 1 ? T(' lugar para checar', ' place to check') : T(' lugares para checar', ' places to check'));
    $('#resultLede').textContent = !n
      ? T('Nada num raio de 500 m na imagem aérea, no Sentinel-2 ou nos cadastros.', 'Nothing within 500 m in the aerial image, in Sentinel-2 or in the registers.')
      : agent
        ? EN
          ? 'In walking order: ' + km(routeLen) + (routeSrc === 'street' ? ' along the streets' : ' in a straight line') + '. About ' + nProps + (nProps === 1 ? ' property' : ' properties') +
            ', ' + (nDays() === 1 ? '1 day' : nDays() + ' days') + ' for one agent at ' + PER_DAY + " properties a day (National Guidelines, Brazil's Ministry of Health, 2009)."
          : 'Na ordem da caminhada: ' + km(routeLen) + (routeSrc === 'street' ? ' pelas ruas' : ' em linha reta') + '. Cerca de ' + nProps + (nProps === 1 ? ' imóvel' : ' imóveis') +
            ', ' + (nDays() === 1 ? '1 dia' : nDays() + ' dias') + ' de um agente a ' + PER_DAY + ' imóveis por dia (Diretrizes Nacionais, Ministério da Saúde, 2009).'
        : (n > STEP ? T('Comece pelos ' + STEP + ' mais perto de você. ', 'Start with the ' + STEP + ' closest to you. ') : T('O mais perto primeiro. ', 'The closest first. ')) +
          T('Um cartão por vez: é seu, de outra pessoa ou nem é criadouro.', "One card at a time: it's yours, someone else's, or not a breeding site at all.");
    setResidentText($('#resultGoLbl'), n > STEP ? T('Começar pelos ' + STEP + ' mais perto', 'Start with the ' + STEP + ' closest') : T('Começar pelo mais perto', 'Start with the closest'));
    $('#foundGroups').innerHTML = n ? foundGroupsHTML() : '';
    renderRun();
    wantContext();
    $('#resultGo').hidden = !n;
    var ctx = D.context || {}, h = ctx.heat_anom_c, lowShare = ctx.low_ground_share;
    var heatBtn = $('.trait-heat'), lowBtn = $('.trait-low');
    heatBtn.parentNode.hidden = h == null;
    if (h != null) {
      var hot = h >= 0.3, cool = h <= -0.3;
      heatBtn.classList.toggle('is-flat', !hot);
      $('#heatName').textContent = hot ? T('Superfície mais quente', 'Hotter surface') : cool ? T('Superfície mais fresca', 'Cooler surface') : T('Calor da superfície', 'Surface heat');
      $('#heatVal').textContent = signedC(h);
      $('#readHeat').textContent = hot
        ? T('O chão construído aqui é mais quente que a área construída em volta. Chão mais quente está comumente associado a mais dengue.',
            'The built ground here is hotter than the built-up area around it. Hotter ground is commonly associated with more dengue.')
        : cool ? T('O chão construído aqui é mais fresco que a área construída em volta.', 'The built ground here is cooler than the built-up area around it.')
          : T('O chão construído aqui tem mais ou menos o mesmo calor que a área construída em volta.', 'The built ground here is about as hot as the built-up area around it.');
      $('#srcHeat').textContent = heatSource();
    }
    lowBtn.parentNode.hidden = lowShare == null;
    if (lowShare != null) {
      var low = Math.round(lowShare * 100);
      $('#lowVal').textContent = low + '%';
      $('#readLow').textContent = low < 5
        ? T('Pouco da área construída aqui fica em terreno baixo perto de córrego.', 'Little of the built-up area here is on low ground near a stream.')
        : low + T('% da área construída aqui fica em terreno baixo perto de córrego. Terreno baixo perto de córrego está comumente associado a mais dengue.',
          '% of the built-up area here is on low ground near a stream. Low ground near a stream is commonly associated with more dengue.');
      $('#srcLow').textContent = LOW_SOURCE;
    }
  }
  // Sources of the two area numbers (scanner/context.py): Landsat 8/9 thermal band over the last 540 days,
  // height above the nearest stream from Copernicus DEM, built-up cells from ESA WorldCover.
  var LOW_SOURCE = T('Copernicus DEM (altura acima do córrego) · ESA WorldCover (área construída)', 'Copernicus DEM (height above the stream) · ESA WorldCover (built-up area)');
  function heatSource() {
    var n = D.context && D.context.landsat_scenes;
    return T('Temperatura da superfície, Landsat 8/9', 'Surface temperature, Landsat 8/9') + (n ? ', ' + n + (n === 1 ? T(' passagem limpa', ' clear pass') : T(' passagens limpas', ' clear passes')) + T(' nos últimos 18 meses', ' in the last 18 months') : '');
  }
  // "Ver de onde vem": the per-city numbers behind the two area traits (research/satellite/05-other-cities.md).
  // Partial Spearman rho between the trait and dengue incidence by district or bairro, at the same literacy,
  // house share, log population and regional fixed effects; heat as the chronic rank over seasons. The cities
  // where it did not hold are drawn too.
  var EVIDENCE = {
    heat: {
      title: T('Chão mais quente, mais dengue', 'Hotter ground, more dengue'),
      lede: T('Comparamos o calor do chão construído de cada bairro com os casos de dengue de várias temporadas, em cinco cidades. A comparação é entre bairros de renda, tipo de moradia e população parecidos.',
        'We compared the heat of each neighborhood’s built ground with its dengue cases over several seasons, in five cities. The comparison is between neighborhoods with similar income, housing type and population.'),
      rows: [['Recife', 0.47, T('12 de 13', '12 of 13')], ['São Paulo', 0.43, T('9 de 9', '9 of 9')], [T('BH', 'Belo Horizonte'), 0.28, T('7 de 7', '7 of 7')], ['Rio', 0.27, T('8 de 10', '8 of 10')], ['Campinas', 0.12, null, T('sem sinal claro', 'no clear signal')]],
      seasons: true,
      read: T('Em quatro das cinco cidades, os bairros com chão mais quente tiveram mais dengue, quase todo ano.', 'In four of the five cities, neighborhoods with hotter ground had more dengue, almost every year.'),
      src: T('Calor: Landsat 8/9, um verão por cidade. Casos: dados das prefeituras e do SINAN, por bairro ou distrito. Análise nossa.',
        'Heat: Landsat 8/9, one summer per city. Cases: city hall data and SINAN, by neighborhood or district. Our analysis.')
    },
    low: {
      title: T('Terreno baixo perto de córrego, mais dengue', 'Low ground near a stream, more dengue'),
      lede: T('Medimos quanto da área construída de cada bairro fica pouco acima do córrego mais próximo e comparamos com os casos de dengue, em cinco cidades. A comparação é entre bairros de renda, tipo de moradia e população parecidos.',
        'We measured how much of each neighborhood’s built-up area sits just above the nearest stream and compared it with dengue cases, in five cities. The comparison is between neighborhoods with similar income, housing type and population.'),
      rows: [['Recife', 0.25], [T('BH', 'Belo Horizonte'), 0.20], ['Rio', 0.18], ['São Paulo', 0, null, T('sem sinal', 'no signal')], ['Campinas', 0, null, T('sem sinal', 'no signal')]],
      read: T('Em três das cinco cidades, bairros com mais casas em terreno baixo tiveram mais dengue. A relação é mais fraca que a do calor.',
        'In three of the five cities, neighborhoods with more homes on low ground had more dengue. The link is weaker than heat’s.'),
      src: T('Terreno: Copernicus DEM (altura acima do córrego) e ESA WorldCover. Casos: dados das prefeituras e do SINAN, por bairro ou distrito. Análise nossa.',
        'Terrain: Copernicus DEM (height above the stream) and ESA WorldCover. Cases: city hall data and SINAN, by neighborhood or district. Our analysis.')
    }
  };
  function evidenceChart(k) {
    var e = EVIDENCE[k], W = 300, rowH = 30, top = 8, lx = 74, max = 0.5, bw = W - lx - 44;
    var h = top + e.rows.length * rowH + 22;
    var out = '<svg class="ev-chart ev-' + k + '" viewBox="0 0 ' + W + ' ' + h + '" role="img" aria-label="' +
      esc(e.rows.map(function (r) { return r[0] + ': ' + (r[3] || '+' + dec(r[1], 2)); }).join('; ')) + '">';
    [0, 0.25, 0.5].forEach(function (t) {
      var x = lx + t / max * bw;
      out += '<line class="ev-grid" x1="' + x + '" x2="' + x + '" y1="' + top + '" y2="' + (h - 18) + '"/>' +
        '<text class="ev-tick" x="' + x + '" y="' + (h - 4) + '" text-anchor="middle">' + (EN ? String(t) : String(t).replace('.', ',')) + '</text>';
    });
    e.rows.forEach(function (r, i) {
      var y = top + i * rowH, weak = !!r[3], wpx = r[1] / max * bw;
      out += '<text class="ev-city" x="' + (lx - 8) + '" y="' + (y + 19) + '" text-anchor="end">' + r[0] + '</text>';
      if (wpx) out += '<rect class="ev-bar' + (weak ? ' is-weak' : '') + '" x="' + lx + '" y="' + (y + 6) + '" width="' + wpx.toFixed(1) + '" height="18" rx="4"/>';
      out += '<text class="ev-val' + (weak ? ' is-weak' : '') + '" x="' + (lx + wpx + 6) + '" y="' + (y + 19) + '">' +
        (weak ? r[3] : '+' + dec(r[1], 2)) + '</text>';
    });
    return out + '</svg>';
  }
  function openEvidence(k) {
    var e = EVIDENCE[k];
    var seasons = e.seasons ? '<ul class="ev-seasons">' + e.rows.filter(function (r) { return r[2]; }).map(function (r) {
      return '<li><b>' + r[2] + '</b>' + T(' temporadas no mesmo sentido em ', ' seasons in the same direction in ') + r[0] + '</li>';
    }).join('') + '</ul>' : '';
    openSheet('<p class="eyebrow">' + T('De onde vem isso', 'Where this comes from') + '</p><h2 id="sheetTitle">' + e.title + '</h2>' +
      '<p class="ev-lede">' + e.lede + '</p>' +
      '<h3 class="ev-h">' + T('Força da relação com os casos, por cidade', 'Strength of the link with cases, by city') + '</h3>' + evidenceChart(k) +
      '<p class="ev-note">' + T('0 é nenhuma relação; 1 seria uma relação perfeita. Correlação de Spearman parcial, por bairro.', '0 is no link; 1 would be a perfect link. Partial Spearman correlation, by neighborhood.') + '</p>' +
      '<p class="ev-read">' + e.read + '</p>' + seasons +
      '<p class="ev-src">' + e.src + '</p>', 'sheet-ev');
  }
  $$('[data-evidence]').forEach(function (b) {
    b.addEventListener('click', function () { buzz(6); openEvidence(b.getAttribute('data-evidence')); });
  });
  function kindItems(list) {
    var c = {};
    list.forEach(function (s) { c[s.kind] = (c[s.kind] || 0) + 1; });
    return KIND_ORDER.filter(function (k) { return c[k]; }).concat(Object.keys(c).filter(function (k) { return KIND_ORDER.indexOf(k) < 0; }))
      .map(function (k) { return h`<li class="kind k-${k}">${icon(kindIcon(k))}<b>${c[k]}</b><span>${plural(k, c[k])}</span></li>`; }).join('');
  }
  var SRC_NAME = { 'pbh-atividade-economica': T('cadastro municipal de atividades econômicas (PBH)', 'city register of business activities (Belo Horizonte city hall)'), overture: 'Overture Maps Places', osm: 'OpenStreetMap' };
  function foundGroupsHTML() {
    var seen = sites.filter(function (s) { return s.group !== 'strategic'; });
    var listed = sites.filter(function (s) { return s.group === 'strategic'; });
    var out = '';
    if (seen.length) {
      var ponds = seen.some(function (s) { return s.group === 'pond'; });
      out += '<div class="fg"><h3 class="sec">' + T('Vistos de cima', 'Seen from above') + '<span class="sec-n">' + seen.length + '</span></h3>' +
        h`<p class="fg-src">${imageLine() || T('Imagem aérea', 'Aerial image')}${ponds ? T(' · lagoas do Sentinel-2', ' · ponds from Sentinel-2') : ''}</p>` +
        '<ul class="kinds">' + kindItems(seen) + '</ul></div>';
    }
    if (listed.length) {
      var bs = {};
      listed.forEach(function (s) { bs[s.source] = (bs[s.source] || 0) + 1; });
      out += '<div class="fg"><h3 class="sec">' + T('Listados por perto', 'Listed nearby') + '<span class="sec-n">' + listed.length + '</span></h3>' +
        h`<p class="fg-src">${T('Fontes: ', 'Sources: ')}${Object.keys(bs).map(function (k) { return bs[k] + T(' do ', ' from ') + (SRC_NAME[k] || k); }).join(', ')}</p>` +
        '<ul class="kinds">' + kindItems(listed) + '</ul></div>';
    }
    if (D.credits && D.credits.length) out += h`<p class="credits">${T('Créditos: ', 'Credits: ')}${D.credits.map(trd).join(' · ')}</p>`;
    return out;
  }
  // The run on the result screen: every step the scanner took, what it read and what came out, in the order
  // it ran. The scan screen shows the same steps going by; this is where they stay.
  var RUN_NAME = {
    image: T('Imagem aérea', 'Aerial image'), pool: T("Piscinas e caixas-d'água", 'Pools and water tanks'), tarp: T('Lonas', 'Tarps'), pond: T('Lagoas', 'Ponds'),
    osm: T('Borracharias, oficinas e ferros-velhos', 'Tire shops, auto repair shops and scrapyards'), heat: T('Calor da superfície', 'Surface heat'), low: T('Terreno baixo perto de córregos', 'Low ground near streams')
  };
  var RUN_READ = {
    image: function () { return D.image.source || 'Esri World Imagery'; },
    pond: function (st) { return 'Sentinel-2' + (st.detail ? T(', passagem de ', ', pass of ') + trd(st.detail) : ''); },
    heat: function () { return heatSource(); },
    low: function () { return LOW_SOURCE; }
  };
  function renderRun() {
    var box = $('#runBox');
    if (!D || D.pending) { box.innerHTML = ''; return; }
    var fails = [];
    box.innerHTML = '<h3 class="sec">' + T('O que foi analisado', 'What was analyzed') + '</h3><ol class="stages run-list">' + (D.stages || STAGES).map(function (st) {
      var read = RUN_READ[st.key] ? RUN_READ[st.key](st) : (trd(st.detail) || '');
      if (st.key === 'image' && st.detail) read += ' · ' + trd(st.detail);
      var res = st.key === 'image' ? '' : (STAGE_RESULT[st.key] ? STAGE_RESULT[st.key]() : '');
      var failed = /^(Não checado|Indisponível|Not checked|Unavailable)/.test(res);
      if (failed) fails.push(RUN_NAME[st.key] || tr(st.label));
      var cool = st.key === 'heat' && D.context && D.context.heat_anom_c < 0.3 ? ' is-cool' : '';
      return h`<li class="stage${cool}" data-k="${st.key}" data-s="${failed ? 'fail' : 'done'}"><span class="st-mark" aria-hidden="true"><i></i></span>` +
        h`<span class="st-txt"><span class="st-lbl">${RUN_NAME[st.key] || tr(st.label)}</span><span class="st-sub">${read}</span></span>` +
        h`<span class="st-res">${res}</span></li>`;
    }).join('') + '</ol><button class="text-btn run-again" id="runAgain">' + icon('play') + 'Rever a varredura</button>';
    box.innerHTML = notes() + box.innerHTML;
    $('#runAgain').addEventListener('click', function () { buzz(6); go('scan'); });
    var rs = $('#rescan');
    if (rs) rs.addEventListener('click', function () {
      buzz(8);
      var c = D.center;
      // fresh=1: the scanner drops its cached answer for this point and scans again
      fetch(API + '/scan?lat=' + c.lat.toFixed(ROUND) + '&lon=' + c.lon.toFixed(ROUND) + '&radius=' + SCAN_R + '&fresh=1')
        .then(function (r) {
          if (r.status === 429) return r.json().then(function (b) { toast(tr(b.message) || BUSY_MSG); }, function () { toast(BUSY_MSG); });
          clearData(c); go('scan');
        })
        .catch(function () { toast(T('Sem contato com o scanner. Tente de novo.', 'No contact with the scanner. Try again.')); });
    });
    // A step that did not run is an error state, said before the list. (No caveat notes: owner, 17 Nov 2026.)
    function notes() {
      var out = '';
      if (fails.length) {
        out += '<div class="note note-warn" role="status"><p><b>' + (fails.length === 1 ? T('Uma etapa não rodou.', 'One step did not run.') : fails.length + T(' etapas não rodaram.', ' steps did not run.')) + '</b> ' +
          h`${fails.join(', ')}` + (fails.length === 1 ? T(': a fonte não respondeu, então a lista não inclui esses lugares.', ': the source did not answer, so the list does not include those places.')
            : T(': as fontes não responderam, então a lista não inclui esses lugares.', ': the sources did not answer, so the list does not include those places.')) + '</p>' +
          (D.key ? '<button class="btn btn-outline" id="rescan">' + T('Varrer de novo', 'Scan again') + '</button>' : '') + '</div>';
      }
      return out;
    }
  }
  // Two official numbers for the city and the point, each with its source and no reading of ours on top: the
  // week's dengue alert level and reported cases (InfoDengue, Fiocruz and FGV), and the rain of the last 14 days
  // (Open-Meteo). Nothing here is a forecast.
  var INFODENGUE_COR = EN ? { 1: 'green', 2: 'yellow', 3: 'orange', 4: 'red' } : { 1: 'verde', 2: 'amarelo', 3: 'laranja', 4: 'vermelho' };
  // InfoDengue's week as the scanner writes it, "48 de 2026"
  function epiWeek(w) {
    var m = EN && /^(\d+) de (\d{4})$/.exec(String(w));
    return m ? 'epidemiological week ' + m[1] + ' of ' + m[2] : EN ? 'epidemiological week ' + w : 'semana epidemiológica ' + w;
  }
  function wantContext() {
    var box = $('#ctxBox'), d = D;
    if (!box) return;
    if (!d || d.pending || !d.key || location.protocol === 'file:') { box.innerHTML = ''; return; }
    if (d.ctx) { box.innerHTML = ctxHTML(d.ctx); return; }
    box.innerHTML = '';
    fetch(API + '/context?lat=' + d.center.lat.toFixed(ROUND) + '&lon=' + d.center.lon.toFixed(ROUND))
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (c) { if (c && d === D) { d.ctx = c; box.innerHTML = ctxHTML(c); } })
      .catch(function () { /* the block stays out */ });
  }
  function ctxHTML(c) {
    var rows = '';
    if (c.dengue) {
      var g = c.dengue;
      rows += h`<li><span class="ctx-k">Dengue · ${g.city}</span><span class="ctx-v">` +
        h`${g.level ? T('Nível ', 'Level ') + g.level + T(' de 4', ' of 4') + (INFODENGUE_COR[g.level] ? ' (' + INFODENGUE_COR[g.level] + ')' : '') : T('Sem nível', 'No level')}` +
        h`${g.cases != null ? ' · ' + g.cases + (g.cases === 1 ? T(' caso notificado', ' reported case') : T(' casos notificados', ' reported cases')) + T(' na semana', ' in the week') : ''}</span>` +
        h`<span class="ctx-s">${T('InfoDengue (Fiocruz e FGV), ', 'InfoDengue (Fiocruz and FGV), ')}${epiWeek(g.week)}${T('. Dado da cidade inteira, não deste bairro. ', '. Data for the whole city, not this neighborhood. ')}<a href="https://info.dengue.mat.br/" target="_blank" rel="noopener">info.dengue.mat.br</a></span></li>`;
    }
    if (c.rain) {
      rows += h`<li><span class="ctx-k">${T('Chuva aqui', 'Rain here')}</span><span class="ctx-v">${dec(+c.rain.mm, 0)}${T(' mm nos últimos ', ' mm in the last ')}${c.rain.days}${T(' dias', ' days')}` +
        h`${c.rain.wet_days != null ? ' · ' + c.rain.wet_days + (c.rain.wet_days === 1 ? T(' dia com chuva', ' day with rain') : T(' dias com chuva', ' days with rain')) : ''}</span>` +
        h`<span class="ctx-s">${T('Open-Meteo, até ', 'Open-Meteo, up to ')}${fmtDate(c.rain.until)}. <a href="https://open-meteo.com/" target="_blank" rel="noopener">open-meteo.com</a></span></li>`;
    }
    return rows ? '<h3 class="sec">' + T('Na cidade e no tempo', 'In the city and the weather') + '</h3><ul class="ctx">' + rows + '</ul>' : '';
  }
  function km(m) { return dec(m / 1000, 1) + ' km'; }
  function hm(min) { var h = Math.floor(min / 60), m = min % 60; return (h ? h + ' h ' : '') + (m ? m + ' min' : ''); }
  $('#resultGo').addEventListener('click', function () { buzz(8); go('deck'); });
  $('#resultMap').addEventListener('click', function () {
    buzz(6);
    if (mqDesk.matches) { go('deck'); return; }
    go('deck'); setMapOpen(true);
  });

  /* ---------- Deck ---------- */
  var stack = $('#stack');
  var cardEls = {};   // key: persona-id

  function cardKey(id) { return S.persona + '-' + id; }

  function cropM(s) { return s.crop_m || 40; }
  function ringOf(s) { return s.area_m2 ? clamp((2 * Math.sqrt(s.area_m2 / Math.PI)) / cropM(s) * 100 + 10, 20, 58) : 34; }
  function scaleHTML(s) { return '<span class="scale" style="--sc:' + (10 / cropM(s)).toFixed(3) + '"><i></i>10 m</span>'; }
  function cardHTML(s) {
    var agent = S.persona === 'agent', leg = legs[s.id];
    var ringPct = ringOf(s);
    var where = agent
      ? '<span class="where-main">' + leg.line + ' m ' + dirName(leg.b) + ' ' + (leg.prev ? T('da parada ', 'of stop ') + (leg.n - 1) : T('do ponto de partida', 'of the starting point')) + '</span>' +
        (routeSrc === 'street' && Math.round(leg.d) > leg.line + 15 ? '<span class="where-sub">' + icon('walk') + Math.round(leg.d) + T(' m a pé', ' m on foot') + '</span>' : '') +
        '<span class="where-sub prop">' + T('Imóvel ', 'Property ') + leg.prop + (nDays() > 1 ? T(' · dia ', ' · day ') + leg.day : '') + '</span>'
      : '<span class="where-main">' + s.dist_m + ' m ' + dirName(s.bearing) + '</span><span class="where-sub">' + icon('walk') + walkMin(s.dist_m) + T(' min a pé', ' min walk') + '</span>';
    var prio = s.priority === 1
      ? '<span class="prio p1"><i></i>' + T('Checar primeiro', 'Check first') + '</span>'
      : '<span class="prio p2"><i></i>' + T('Vale olhar', 'Worth a look') + '</span>';
    return '' +
      '<div class="card-photo">' +
        h`<img src="${safeUrl(BASE + s.crop)}" alt="${T('Vista de perto, de cima: ', 'Close-up view from above: ')}${String(s.label).toLowerCase()}" draggable="false">` +
        '<span class="target" style="--d:' + ringPct.toFixed(1) + '"></span>' +
        prio +
        (agent ? '<span class="stopno">' + T('Parada ', 'Stop ') + leg.n + '</span>' : '') +
        scaleHTML(s) +
        '<span class="stamp st-right"></span><span class="stamp st-left"></span><span class="stamp st-up"></span><span class="stamp st-down"></span>' +
      '</div>' +
      '<div class="card-info">' +
        '<div class="card-top">' +
          h`<div class="card-kind">${icon(kindIcon(s.kind), 'kind-ic g-' + s.group)}<div><h3>${s.label}</h3><p class="where">${raw(where)}</p></div></div>` +
          miniMap(s) +
        '</div>' +
        streetHTML(s) +
        h`<p class="q">${s.q}</p>` +
        h`<p class="why">${s.why}</p>` +
        h`<p class="fix"><b>${agent ? T('No local', 'On site') : T('Se sim', 'If so')}</b>${s.fix}</p>` +
        (s.src ? h`<p class="card-src">${s.src}</p>` : '') +
      '</div>';
  }
  // The street line of a card or a sheet; filled in later by wantAddress (textContent) when the address comes
  function streetHTML(s) {
    return h`<p class="street" data-addr="${s.id}"${raw(streetOf(s) ? '' : ' hidden')}>${icon('pin')}<span class="addr-txt">${streetOf(s)}</span></p>`;
  }
  function miniMap(s) {
    var R = 25, c = 30, f = R / VIEW_R;
    var x = c + s.mx * f, y = c + s.my * f;
    var agent = S.persona === 'agent', leg = legs[s.id];
    var from = agent && leg.prev ? byId[leg.prev] : null;
    var fx = from ? c + from.mx * f : c, fy = from ? c + from.my * f : c;
    var lbl = agent ? (from ? T('Da parada ', 'From stop ') + (leg.n - 1) : T('Da partida', 'From start')) : dirShort(s.bearing);
    return '<div class="mini" aria-hidden="true"><svg viewBox="0 0 60 60">' +
      '<circle class="mm-ring" cx="30" cy="30" r="' + R + '"/>' +
      '<path class="mm-n" d="M30 2.5l2.4 4.2h-4.8z"/>' +
      '<line class="mm-line" x1="' + fx.toFixed(1) + '" y1="' + fy.toFixed(1) + '" x2="' + x.toFixed(1) + '" y2="' + y.toFixed(1) + '"/>' +
      (from ? '<circle class="mm-from" cx="' + fx.toFixed(1) + '" cy="' + fy.toFixed(1) + '" r="2.6"/>' : '') +
      '<circle class="mm-you" cx="30" cy="30" r="3"/>' +
      '<circle class="mm-site" cx="' + x.toFixed(1) + '" cy="' + y.toFixed(1) + '" r="4"/>' +
      '</svg><span>' + lbl + '</span></div>';
  }

  function renderDeck(entering) {
    var agent = S.persona === 'agent';
    renderActions();
    // remove cards from another persona
    Object.keys(cardEls).forEach(function (k) {
      if (k.indexOf(S.persona + '-') !== 0) { cardEls[k].remove(); delete cardEls[k]; }
    });
    var ids = pending().slice(0, 3);
    var keep = {};
    ids.forEach(function (id, depth) {
      var k = cardKey(id), el = cardEls[k];
      keep[k] = true;
      if (!el) {
        el = document.createElement('article');
        el.className = 'card';
        el.setAttribute('data-id', id);
        el.innerHTML = cardHTML(byId[id]);
        el.style.zIndex = 10 - depth;
        el.classList.add('d' + Math.min(depth + 1, 3), 'pre');
        stack.appendChild(el);
        cardEls[k] = el;
        void el.offsetWidth;
        el.classList.remove('pre');
      }
      el.classList.remove('d0', 'd1', 'd2', 'd3');
      el.classList.add('d' + depth);
      el.style.zIndex = 10 - depth;
      el.setAttribute('aria-hidden', depth ? 'true' : 'false');
      el.tabIndex = depth ? -1 : 0;
      if (!depth) el.setAttribute('aria-label', cardLabel(byId[id]));
    });
    Object.keys(cardEls).forEach(function (k) {
      if (!keep[k] && !cardEls[k].classList.contains('leaving')) { cardEls[k].remove(); delete cardEls[k]; }
    });
    var top = topCard();
    ids.forEach(function (id) { wantAddress(byId[id]); });   // the card on top and the two under it
    if (top) bindDrag(top);
    stack.classList.toggle('empty', !ids.length);
    updateProgress();
    paintPins();
    renderWorklist();
    if (entering && top && !mqDesk.matches) { /* keep focus on heading */ }
  }
  function cardLabel(s) {
    var agent = S.persona === 'agent';
    return (agent ? T('Parada ', 'Stop ') + legs[s.id].n + '. ' : '') + s.label + ', ' + s.dist_m + T(' metros ', ' meters ') + dirName(s.bearing) + '. ' + s.q;
  }
  function topCard() {
    var id = currentId();
    return id ? cardEls[cardKey(id)] : null;
  }

  function renderActions() {
    var box = $('#actions');
    if (box.getAttribute('data-p') === S.persona) return;
    box.setAttribute('data-p', S.persona);
    var defs = LAYOUT[S.persona].map(function (k) { return def(k); });
    box.innerHTML = defs.map(function (d, i) {
      return '<button class="act act-' + d.tier + ' act-' + d.key + '" data-key="' + d.key + '" aria-keyshortcuts="' + d.keys[0] + '">' +
        icon(d.icon) + actLabel(d) + '<kbd>' + kbd(d.keys[0]) + '</kbd></button>';
    }).join('');
    $$('.act', box).forEach(function (b) {
      b.addEventListener('click', function () { decide(b.getAttribute('data-key')); });
    });
  }
  function actLabel(d) {
    var i = d.label.indexOf(', ');
    if (i < 0) return '<span class="act-lbl">' + d.label + '</span>';
    return '<span class="act-lbl two"><b>' + d.label.slice(0, i) + '</b><small>' + d.label.slice(i + 2) + '</small></span>';
  }
  function kbd(k) { return { ArrowRight: '→', ArrowLeft: '←', ArrowUp: '↑', ArrowDown: '↓' }[k] || k.toUpperCase(); }

  // The deck's title stays on one line: where the full text does not fit (a phone in agent mode, which has one
  // more tool button), the count of stops done is left out; the tally chips under it still count each decision.
  function fitDeckTitle() {
    var h = $('#h-deck');
    if (!h._full) return;
    h.textContent = h._full;
    if (h.clientWidth && h.scrollWidth > h.clientWidth + 1) h.textContent = h._short;
  }
  if (window.ResizeObserver) new ResizeObserver(fitDeckTitle).observe($('#h-deck'));
  function updateProgress() {
    var p = P(), shown = p.order.filter(inRound), total = shown.length, done = shown.filter(function (id) { return p.dec[id]; }).length;
    var agent = S.persona === 'agent';
    // The current card's place in the order, not done + 1: a stop decided out of turn would shift that.
    var cur = currentId(), n = cur ? shown.indexOf(cur) + 1 : total;
    var left = pending(p).length;
    var head = agent ? T('Parada ' + n + ' de ' + total, 'Stop ' + n + ' of ' + total) : n + T(' de ', ' of ') + total;
    var txt = done >= total ? T('Concluído: ' + total + ' de ' + total, 'Done: ' + total + ' of ' + total)
      : (p.pass > 1 ? (left === 1 ? T('Falta 1 pulado', '1 skipped left') : T('Faltam ' + left + ' pulados', left + ' skipped left'))
        : head + (done ? ' · ' + done + (EN ? ' done' : agent ? (done === 1 ? ' feita' : ' feitas') : (done === 1 ? ' feito' : ' feitos')) : ''));
    var h = $('#h-deck');
    h._full = txt; h._short = done < total && p.pass <= 1 ? head : txt;
    fitDeckTitle();
    $('#progFill').style.transform = 'scaleX(' + (total ? done / total : 0).toFixed(3) + ')';
    $('#undoBtn').disabled = !p.hist.length;
    // tally
    var defs = DEFS[S.persona];
    var cnt = {};
    Object.keys(p.dec).forEach(function (id) { cnt[p.dec[id]] = (cnt[p.dec[id]] || 0) + 1; });
    var tally = $('#tally');
    if (tally.getAttribute('data-p') !== S.persona) {
      tally.setAttribute('data-p', S.persona);
      tally.innerHTML = defs.map(function (d) {
        return '<span class="t t-' + d.key + '" title="' + d.done + '">' + icon(d.icon) + '<b>0</b><span class="t-lbl">' + d.short + '</span></span>';
      }).join('');
    }
    defs.forEach(function (d) {
      var el = $('.t-' + d.key + ' b', tally), v = String(cnt[d.key] || 0);
      if (el.textContent !== v) {
        el.textContent = v;
        var t = el.parentNode; t.classList.remove('bump'); void t.offsetWidth; t.classList.add('bump');
      }
      el.parentNode.classList.toggle('zero', !cnt[d.key]);
    });
  }

  var FLY = {
    right: function (w) { return 'translate(' + (w * 1.4) + 'px, 40px) rotate(24deg)'; },
    left: function (w) { return 'translate(' + (-w * 1.4) + 'px, 40px) rotate(-24deg)'; },
    up: function (w, h) { return 'translate(0, ' + (-h * 1.2) + 'px) rotate(-3deg)'; },
    down: function (w, h) { return 'translate(0, ' + (h * 0.9) + 'px) scale(.9)'; }
  };

  function decide(key, opt) {
    opt = opt || {};
    var p = P(), id = opt.id || currentId();
    if (!id) return;
    var d = def(key);
    var isTop = id === currentId();
    var el = isTop ? topCard() : null;
    p.hist.push({ id: id, prev: p.dec[id], dir: d.dir, persona: S.persona });
    p.dec[id] = key;
    buzz(key === 'skip' ? 5 : 12);
    flashAct(key);
    if (el) {
      var k = cardKey(id);
      delete cardEls[k];
      el.classList.add('leaving', 'stamp-' + d.dir);
      el.setAttribute('data-stamp', d.short);
      $('.st-' + d.dir, el).innerHTML = icon(d.icon) + d.short;
      var r = el.getBoundingClientRect();
      el.style.transition = reduced() ? 'opacity .15s' : 'transform ' + (opt.fast ? 220 : 300) + 'ms cubic-bezier(.3,.6,.4,1), opacity 300ms';
      el.style.transform = reduced() ? '' : FLY[d.dir](r.width, r.height);
      el.style.opacity = '0';
      setTimeout(function () { el.remove(); }, 340);
    }
    renderDeck();
    var s = byId[id];
    toast(d.done + ' · ' + s.label, T('Desfazer', 'Undo'), undo);
    say(d.done + '. ' + (currentId() ? cardLabel(byId[currentId()]) : T('Tudo pronto.', 'All done.')));
    if (!pending().length) {
      setTimeout(function () { if (S.screen === 'deck' && !pending().length) go('end'); }, reduced() ? 200 : 650);
    }
  }
  function flashAct(key) {
    var b = $('#actions .act-' + key);
    if (!b) return;
    b.classList.remove('flash'); void b.offsetWidth; b.classList.add('flash');
  }

  function undo() {
    var p = P(), h = p.hist.pop();
    if (!h) return;
    if (h.prev) p.dec[h.id] = h.prev; else delete p.dec[h.id];
    buzz(6);
    if (S.screen !== 'deck') go('deck');
    // bring the card back from where it left
    var k = cardKey(h.id);
    if (cardEls[k]) { cardEls[k].remove(); delete cardEls[k]; }
    if (h.id === currentId()) {
      var el = document.createElement('article');
      el.className = 'card d0 returning';
      el.setAttribute('data-id', h.id);
      el.innerHTML = cardHTML(byId[h.id]);
      el.style.zIndex = 11;
      stack.appendChild(el);
      cardEls[k] = el;
      if (!reduced()) {
        el.style.transition = 'none';
        el.style.transform = FLY[h.dir](stack.clientWidth, stack.clientHeight);
        void el.offsetWidth;
        el.style.transition = 'transform 320ms cubic-bezier(.2,.9,.3,1.15)';
        el.style.transform = '';
        setTimeout(function () { el.style.transition = ''; el.classList.remove('returning'); }, 340);
      } else el.classList.remove('returning');
    }
    renderDeck();
    toast(T('Desfeito', 'Undone'));
    say(T('Desfeito. ', 'Undone. ') + cardLabel(byId[h.id]));
  }

  /* Drag with a little physics: follow the finger, tilt, then fling or spring back.
     The move and lift are read on window, not only on the card: a card that lost its pointer capture (the cursor
     over the map, a release outside the window, a card redrawn mid-drag) stopped following and, with the lift
     missed, stuck to the cursor with the grabbing hand (laptop test, 30 Nov 2026). A move with no button down,
     a lost capture or the window losing focus now ends the drag as a release; reaching the window's edge in the
     drag's direction decides the card at once. */
  var EDGE = 8;
  function bindDrag(el) {
    if (el._drag) return;
    el._drag = true;
    var st = null;
    el.addEventListener('dragstart', function (e) { e.preventDefault(); });
    el.addEventListener('pointerdown', function (e) {
      if (el.classList.contains('leaving') || e.button > 0 || st) return;
      st = { x: e.clientX, y: e.clientY, t: performance.now(), dx: 0, dy: 0, vx: 0, vy: 0, lx: e.clientX, ly: e.clientY, lt: performance.now(), moved: false, id: e.pointerId, mouse: e.pointerType === 'mouse' };
      try { el.setPointerCapture(e.pointerId); } catch (err) { /* window listeners still follow it */ }
      el.style.transition = 'none';
      window.addEventListener('pointermove', move, true);
      window.addEventListener('pointerup', end, true);
      window.addEventListener('pointercancel', end, true);
      window.addEventListener('blur', end);
      el.addEventListener('lostpointercapture', end);
      document.documentElement.addEventListener('mouseleave', leave);
    });
    function unbind() {
      window.removeEventListener('pointermove', move, true);
      window.removeEventListener('pointerup', end, true);
      window.removeEventListener('pointercancel', end, true);
      window.removeEventListener('blur', end);
      el.removeEventListener('lostpointercapture', end);
      document.documentElement.removeEventListener('mouseleave', leave);
    }
    function move(e) {
      if (!st || e.pointerId !== st.id) return;
      if (st.mouse && !e.buttons) { end(e); return; }   // the button came up where we did not hear it
      var now = performance.now();
      st.dx = e.clientX - st.x; st.dy = e.clientY - st.y;
      var dt = Math.max(1, now - st.lt);
      st.vx = 0.7 * st.vx + 0.3 * ((e.clientX - st.lx) / dt);
      st.vy = 0.7 * st.vy + 0.3 * ((e.clientY - st.ly) / dt);
      st.lx = e.clientX; st.ly = e.clientY; st.lt = now;
      if (!st.moved && Math.hypot(st.dx, st.dy) > 6) { st.moved = true; el.classList.add('dragging'); }
      if (!st.moved) return;
      el.style.transform = 'translate(' + st.dx + 'px,' + st.dy + 'px) rotate(' + (st.dx * 0.05) + 'deg)';
      var w = el.clientWidth, dir = intent(st, w);
      el.setAttribute('data-hint', dir || '');
      var amt = dir ? Math.min(1, reach(st, dir) / (w * 0.35)) : 0;
      el.style.setProperty('--hint', amt.toFixed(2));
      if (dir) setStampText(el, dir);
      var next = stack.querySelector('.card.d1');
      if (next) next.style.setProperty('--lift', Math.min(1, Math.hypot(st.dx, st.dy) / (w * 0.5)).toFixed(2));
      hintAct(dir, amt);
      if (dir && atEdge(e.clientX, e.clientY, dir)) finish(true);
    }
    // the cursor left the window mid-drag: decide it if it was heading somewhere, else spring back
    function leave() { if (st && st.moved) finish(!!intent(st, el.clientWidth)); }
    function end(e) {
      if (!st || (e && e.pointerId != null && e.pointerId !== st.id)) return;
      finish(false);
    }
    function finish(force) {
      var s = st; st = null;
      unbind();
      try { el.releasePointerCapture(s.id); } catch (err) { /* already gone */ }
      el.classList.remove('dragging');
      hintAct(null, 0);
      var next = stack.querySelector('.card.d1');
      if (next) next.style.removeProperty('--lift');
      if (!el.isConnected) return;
      if (!s.moved) {
        el.style.transition = ''; el.style.transform = '';
        openDetail(el.getAttribute('data-id'));
        return;
      }
      var w = el.clientWidth;
      var dir = intent(s, w);
      var far = dir && reach(s, dir) > w * 0.32;
      var flung = (dir === 'right' && s.vx > 0.55) || (dir === 'left' && s.vx < -0.55) ||
        (dir === 'up' && s.vy < -0.55) || (dir === 'down' && s.vy > 0.55);
      var key = dir && dirKey(dir);
      if ((force || far || flung) && key) {
        decide(key, { fast: force || flung });
      } else {
        el.style.transition = 'transform 380ms cubic-bezier(.2,1.4,.4,1)';
        el.style.transform = '';
        el.removeAttribute('data-hint');
        el.style.setProperty('--hint', 0);
      }
    }
    el.addEventListener('keydown', function (e) {
      if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); openDetail(el.getAttribute('data-id')); }
    });
  }
  function intent(st, w) {
    if (st.dy < -40 && Math.abs(st.dy) > Math.abs(st.dx) * 1.2) return 'up';
    if (st.dy > 40 && st.dy > Math.abs(st.dx) * 1.2) return 'down';
    if (Math.abs(st.dx) > 24) return st.dx > 0 ? 'right' : 'left';
    return null;
  }
  function reach(st, dir) { return dir === 'up' ? -st.dy : dir === 'down' ? st.dy : Math.abs(st.dx); }
  function atEdge(x, y, dir) {
    return dir === 'left' ? x <= EDGE : dir === 'right' ? x >= window.innerWidth - EDGE :
      dir === 'up' ? y <= EDGE : y >= window.innerHeight - EDGE;
  }
  function dirKey(dir) {
    var d = DEFS[S.persona].filter(function (x) { return x.dir === dir; })[0];
    return d && d.key;
  }
  function setStampText(el, dir) {
    var k = dirKey(dir), d = k && def(k), st = $('.st-' + dir, el);
    if (d && st && !st.textContent) st.innerHTML = icon(d.icon) + d.short;
  }
  function hintAct(dir, amt) {
    var k = dir && dirKey(dir);
    $$('#actions .act').forEach(function (b) {
      var on = k && b.getAttribute('data-key') === k && amt > 0.25;
      b.classList.toggle('hint', !!on);
    });
  }

  $('#undoBtn').addEventListener('click', undo);
  $('#finishBtn').addEventListener('click', function () { buzz(6); go('end'); });

  function setMapOpen(on) {
    S.mapOpen = on;
    app.classList.toggle('map-open', on);
    var b = $('#viewBtn');
    b.innerHTML = icon(on ? 'cards' : 'map');
    b.setAttribute('aria-label', on ? T('Mostrar cartões', 'Show cards') : T('Mostrar mapa', 'Show map'));
    if (on) { setListOpen(false); requestAnimationFrame(function () { setCam(CAM.deck()); }); }
  }
  $('#viewBtn').addEventListener('click', function () { buzz(6); setMapOpen(!S.mapOpen); });
  $('#mapClose').addEventListener('click', function () { buzz(6); setMapOpen(false); });

  function setListOpen(on) {
    S.listOpen = on;
    app.classList.toggle('list-open', on);
    var b = $('#listBtn');
    b.innerHTML = icon(on ? 'cards' : 'list');
    b.setAttribute('aria-pressed', String(on));
    b.setAttribute('aria-label', on ? T('Mostrar cartões', 'Show cards') : T('Mostrar lista de visitas', 'Show the visit list'));
    if (on) { app.classList.remove('map-open'); S.mapOpen = false; $('#viewBtn').innerHTML = icon('map'); renderWorklist(); }
  }
  $('#listBtn').addEventListener('click', function () { buzz(6); setListOpen(!S.listOpen); });

  var STATUS_TXT = EN ? { visited: 'Visited', treated: 'Treated', nobody: 'Nobody home', notsite: 'Not a breeding site' }
    : { visited: 'Visitado', treated: 'Tratado', nobody: 'Casa fechada', notsite: 'Não é criadouro' };
  function renderWorklist() {
    if (S.persona !== 'agent') return;
    var p = S.P.agent, cur = currentId();
    var lastDay = 0;
    $('#worklist').innerHTML = routeOrder.map(function (id) {
      var s = byId[id], leg = legs[id], d = p.dec[id], head = '';
      if (nDays() > 1 && leg.day !== lastDay) {
        lastDay = leg.day;
        var first = (leg.day - 1) * PER_DAY + 1, last = Math.min(nProps, leg.day * PER_DAY);
        head = '<li class="wl-day">' + T('Dia ' + leg.day + ' · imóveis ' + first + ' a ' + last, 'Day ' + leg.day + ' · properties ' + first + ' to ' + last) + '</li>';
      }
      return head + h`<li><button class="wl${id === cur ? ' is-current' : ''}${d ? ' is-done' : ''}" data-id="${id}">` +
        '<span class="wl-n">' + leg.n + '</span>' +
        h`<span class="wl-img" style="background-image:${cssUrl(BASE + s.crop)}"></span>` +
        h`<span class="wl-txt"><b>${s.label}</b><small>${T('Imóvel ', 'Property ')}${leg.prop} · ${leg.line} m ${dirName(leg.b)}${leg.prev ? T(' da anterior', ' of the previous one') : T(' da partida', ' of the start')}${nearOf(s) ? ' · ' + nearOf(s) : ''}${s.priority === 1 ? T(' · checar primeiro', ' · check first') : ''}</small></span>` +
        '<span class="wl-st' + (d ? ' st-' + d : '') + '">' + (d ? icon(def(d, 'agent').icon) + STATUS_TXT[d] : (id === cur ? T('Próxima', 'Next') : '')) + '</span>' +
        '</button></li>';
    }).join('');
    $$('#worklist .wl').forEach(function (b) {
      b.addEventListener('click', function () { buzz(6); openDetail(b.getAttribute('data-id')); });
    });
  }

  /* ---------- Detail sheet (inspect a place) ---------- */
  var sheetWrap = $('#sheetWrap'), sheetBody = $('#sheetBody'), lastFocus = null;
  function openSheet(html, cls) {
    lastFocus = document.activeElement;
    sheetBody.innerHTML = html;
    $('#sheet').className = 'sheet' + (cls ? ' ' + cls : '');
    fillIcons(sheetBody);
    sheetWrap.hidden = false;
    placeSheetX();
    void sheetWrap.offsetWidth;
    sheetWrap.classList.add('open');
    // never a text field: on a phone that opens the keyboard over the sheet before anyone asked to type
    setTimeout(function () {
      var f = $('[autofocus], .sheet-body button', sheetWrap);
      if (f) f.focus({ preventScroll: true });
    }, 60);
  }
  // A place's sheet: the close button sits 8 px inside the photo's top-right corner. The photo can be narrower
  // than the sheet (a short screen), and a CSS guess from vh left it 4 px past the photo's edge in iOS Safari:
  // it is placed from the photo's measured edge instead.
  function placeSheetX() {
    var x = $('.sheet-x'), ph = $('.det-photo', sheetBody);
    if (!ph) { x.style.right = ''; return; }
    var sr = $('#sheet').getBoundingClientRect(), pr = ph.getBoundingClientRect();
    if (pr.width) x.style.right = Math.max(6, Math.round(sr.right - pr.right + 8)) + 'px';
  }
  window.addEventListener('resize', function () { if (!sheetWrap.hidden) placeSheetX(); });
  function closeSheet() {
    if (sheetWrap.hidden) return;
    sheetWrap.classList.remove('open');
    setTimeout(function () { sheetWrap.hidden = true; sheetBody.innerHTML = ''; }, reduced() ? 0 : 240);
    if (lastFocus && document.contains(lastFocus)) try { lastFocus.focus({ preventScroll: true }); } catch (e) { /* no-op */ }
  }
  $$('[data-close]', sheetWrap).forEach(function (b) { b.addEventListener('click', closeSheet); });
  $('.sheet-x').innerHTML = icon('close');

  function openDetail(id) {
    var s = byId[id], p = P(), d = p.dec[id], agent = S.persona === 'agent', leg = legs[id];
    var defs = LAYOUT[S.persona].map(function (k) { return def(k); });
    var ringPct = ringOf(s);
    var credit = s.group === 'strategic' ? '' : (D.credits || []).filter(function (c) { return /UFMG/.test(c); })[0];
    openSheet(
      h`<div class="det-photo"><img src="${safeUrl(BASE + s.crop)}" alt="${T('Vista de perto, de cima', 'Close-up view from above')}"><span class="target" style="--d:${ringPct.toFixed(1)}"></span>${raw(scaleHTML(s))}</div>` +
      h`<div class="det-head">${icon(kindIcon(s.kind), 'kind-ic g-' + s.group)}<div><h2 id="sheetTitle">${agent ? T('Parada ', 'Stop ') + leg.n + ' · ' : ''}${s.label}</h2>` +
        h`<p class="where"><span class="where-main">${s.dist_m} m ${dirName(s.bearing)}${T(' do seu ponto', ' of your spot')}</span>${s.area_m2 ? T(' · cerca de ', ' · about ') + Math.round(s.area_m2) + ' m²' : ''}</p></div>` +
        (d ? '<span class="det-st">' + icon(def(d).icon) + def(d).done + '</span>' : '') + '</div>' +
      h`<div class="det-block"><h4>${T('Checar', 'Check')}</h4><p><b>${s.q}</b> ${s.why}</p></div>` +
      h`<div class="det-block"><h4>${T('Fazer', 'Do')}</h4><p>${s.fix}</p></div>` +
      // a listed place already says how it is known under Checar (see the site mapping), so Fonte gives only the source
      (s.src ? h`<div class="det-block"><h4>${T('Fonte', 'Source')}</h4><p>${s.group === 'strategic' ? '' : (s.how || '') + ' '}${s.src}${s.source === 'detector' && credit ? T('. Dados de treino do detector: ', '. Detector training data: ') + trd(credit) : ''}.</p></div>` : '') +
      streetHTML(s) +
      h`<a class="go-maps" target="_blank" rel="noopener" href="https://www.google.com/maps/dir/?api=1&amp;travelmode=walking&amp;destination=${(+s.lat).toFixed(6)},${(+s.lon).toFixed(6)}">${icon('route')}${T('Abrir o caminho no Google Maps', 'Open the way in Google Maps')}</a>` +
      '<p class="coords">' + s.lat.toFixed(5) + ', ' + s.lon.toFixed(5) + (s.priority === 1 ? T(' · checar primeiro', ' · check first') : '') + '</p>' +
      '<div class="det-acts">' + defs.map(function (x) {
        return '<button class="act act-' + x.tier + (d === x.key ? ' is-chosen' : '') + '" data-key="' + x.key + '">' + icon(x.icon) + actLabel(x) + '</button>';
      }).join('') + '</div>',
      'sheet-detail'
    );
    wantAddress(s);
    $$('.det-acts .act', sheetBody).forEach(function (b) {
      b.addEventListener('click', function () {
        var key = b.getAttribute('data-key');
        closeSheet();
        if (S.screen !== 'deck') { decideQuiet(id, key); return; }
        if (id === currentId()) setTimeout(function () { decide(key); }, 120);
        else decideQuiet(id, key);
      });
    });
  }
  function decideQuiet(id, key) {
    var p = P(), d = def(key);
    p.hist.push({ id: id, prev: p.dec[id], dir: d.dir });
    p.dec[id] = key;
    buzz(10);
    if (S.screen === 'deck') renderDeck(); else { paintPins(); if (S.screen === 'end') renderEnd(); }
    toast(d.done + ' · ' + byId[id].label, T('Desfazer', 'Undo'), undo);
  }

  /* ---------- End ---------- */
  // Health guidance is only the Health Ministry's text, quoted verbatim in Portuguese with a link to the
  // source page (docs/narrative.md). The titles are ours.
  var MOH = {
    url: 'https://www.gov.br/saude/pt-br/assuntos/saude-de-a-a-z/d/dengue',
    label: T('Ministério da Saúde, “Dengue” (Saúde de A a Z), acesso em 10 nov 2026', "Brazil's Ministry of Health, “Dengue” (Saúde de A a Z), accessed Nov 10, 2026"),
    quotes: [
      { t: T('Quando procurar atendimento', 'When to seek care'),
        pt: 'Todo indivíduo que apresentar febre (39°C a 40°C) de início repentino e apresentar pelo menos duas das seguintes manifestações - dor de cabeça, prostração, dores musculares e/ou articulares e dor atrás dos olhos – deve procurar imediatamente um serviço de saúde, a fim de obter tratamento oportuno.' },
      { t: T('Sinais de alarme da dengue grave', 'Warning signs of severe dengue'),
        pt: 'Dor na barriga intensa; Vômitos frequentes; Tontura ou sensação de desmaio; Dificuldade de respirar; Sangramento no nariz, gengivas e fezes; Cansaço e/ou irritabilidade.' },
      { t: T('Em casa', 'At home'),
        pt: 'Não se automedicar e procurar imediatamente o serviço de urgência em caso de sangramentos ou surgimento de pelo menos um sinal de alarme.' }
    ]
  };
  // In English the quotes stay in Portuguese, marked as such, with one line before them that says so
  var MOH_LANG = EN ? ' lang="pt-BR"' : '';
  var MOH_NOTE = EN ? '<p class="muted small">Official guidance, quoted in Portuguese:</p>' : '';
  function mohHTML() {
    return '<h3 class="sec">' + T('Do Ministério da Saúde', "From Brazil's Ministry of Health") + '</h3><div class="moh">' + MOH_NOTE + MOH.quotes.map(function (q) {
      return '<div class="moh-q"><b>' + q.t + '</b><blockquote' + MOH_LANG + '>“' + q.pt + '”</blockquote></div>';
    }).join('') + '<p class="moh-src">' +
      '<a href="' + MOH.url + '" target="_blank" rel="noopener">' + MOH.label + '</a></p></div>';
  }

  function tallyAll(persona) {
    var p = S.P[persona], c = {};
    sites.forEach(function (s) { var d = p.dec[s.id]; c[d || 'none'] = (c[d || 'none'] || 0) + 1; });
    return c;
  }
  function idsWith(persona, key) {
    var p = S.P[persona], order = persona === 'agent' ? routeOrder : nearOrder;
    return order.filter(function (id) { return p.dec[id] === key; });
  }

  function renderEnd() {
    if (S.persona === 'agent') renderEndAgent(); else renderEndResident();
    fillIcons($('#s-end'));
  }

  function renderEndResident() {
    var c = tallyAll('resident');
    var mine = idsWith('resident', 'mine'), rep = idsWith('resident', 'report'), skipped = idsWith('resident', 'skip');
    // "left" counts only the places of the round so far; the ones beyond it come with "Ver os próximos"
    var untouched = sites.filter(function (s) { return !S.P.resident.dec[s.id] && inRound(s.id); }).length;
    var beyond = Math.max(0, sites.length - S.cap);
    var html = '' +
      h`<p class="eyebrow">${placeName()}${T(' · seu plano', ' · your plan')}</p>` + exampleLine() +
      '<h2 id="h-end" class="big" tabindex="-1">' + (mine.length ? mine.length + (mine.length === 1 ? T(' lugar para checar', ' place to check') : T(' lugares para checar', ' places to check')) : T('Seu plano', 'Your plan')) + '</h2>' +
      '<div class="sum">' +
        sumTile('house', mine.length, T('Meus', 'Mine')) + sumTile('flag', rep.length, T('Para avisar', 'To report')) +
        sumTile('slash', c.notsite || 0, T('Não é criadouro', 'Not a breeding site')) + sumTile('later', (c.skip || 0) + untouched, T('Restantes', 'Left')) +
      '</div>';
    if (skipped.length || untouched) {
      var nLeft = skipped.length + untouched;
      html += '<button class="btn btn-outline btn-block again" id="again">' + icon('cards') + (nLeft === 1 ? T('Ver o que falta', 'See the one left') : T('Ver os ' + nLeft + ' que faltam', 'See the ' + nLeft + ' left')) + '</button>';
    }
    if (beyond) {
      var nx = Math.min(STEP, beyond);
      html += '<button class="btn btn-outline btn-block again" id="more">' + icon('next') + T('Ver os próximos ' + nx, 'See the next ' + nx) + ' · ' + (beyond === 1 ? T('falta 1 mais longe', '1 more farther away') : T('faltam ' + beyond + ' mais longe', beyond + ' more farther away')) + '</button>';
    }
    if (mine.length) {
      html += '<h3 class="sec">' + T('Para você checar', 'For you to check') + '</h3><ul class="plist">' + mine.map(function (id) {
        var s = byId[id], done = S.mineDone[id];
        return h`<li><button class="prow${done ? ' is-done' : ''}" data-mine="${id}" aria-pressed="${!!done}">` +
          h`<span class="prow-img" style="background-image:${cssUrl(BASE + s.crop)}"></span>` +
          h`<span class="prow-txt"><b>${s.label} · ${s.dist_m} m ${dirShort(s.bearing)}</b><small>${s.fix}</small></span>` +
          '<span class="tick">' + icon('check') + '</span></button></li>';
      }).join('') + '</ul>';
    }
    html += '<h3 class="sec">' + T('Avisar a prefeitura', 'Tell city hall') + '</h3>';
    if (rep.length) {
      html += '<div class="report-box"><div class="thumbs">' + rep.slice(0, 5).map(function (id) {
        return h`<span style="background-image:${cssUrl(BASE + byId[id].crop)}"></span>`;
      }).join('') + (rep.length > 5 ? '<span class="more">+' + (rep.length - 5) + '</span>' : '') + '</div>' +
        '<p>' + (rep.length === 1 ? T('1 lugar que não é seu.', "1 place that isn't yours.") : rep.length + T(' lugares que não são seus.', " places that aren't yours.")) +
        (S.reported ? T(' Lista copiada ou compartilhada.', ' List copied or shared.') : '') + '</p>' +
        '<button class="btn btn-primary" id="reportBtn">' + icon('flag') + T('Montar a lista para enviar', 'Build the list to send') + '</button></div>';
    } else {
      html += '<p class="muted small">' + T('Nada para avisar ainda. Arraste para a esquerda um lugar que não é seu.', "Nothing to report yet. Swipe left on a place that isn't yours.") + '</p>';
    }
    html += mohHTML();
    $('#endPad').innerHTML = html + homeLine();
    $('#endCta').innerHTML = '<button class="btn btn-outline" id="restart">' + T('Recomeçar', 'Start over') + '</button>' +
      '<button class="btn btn-primary grow" id="shareBtn">' + icon('share') + T('Compartilhar com vizinhos', 'Share with neighbors') + '</button>';
    bindEnd();
  }

  function renderEndAgent() {
    var c = tallyAll('agent');
    var nobody = idsWith('agent', 'nobody'), treated = idsWith('agent', 'treated');
    var untouched = c.none || 0;
    var html = '' +
      h`<p class="eyebrow">${T('Roteiro · ', 'Route · ')}${planDay()}</p>` +
      '<h2 id="h-end" class="big" tabindex="-1">' + (sites.length - untouched) + T(' de ', ' of ') + sites.length + (sites.length === 1 ? T(' parada feita', ' stop done') : T(' paradas feitas', ' stops done')) + '</h2>' +
      '<div class="sum sum-5">' +
        sumTile('eye', c.visited || 0, T('Visitados', 'Visited')) + sumTile('treated', c.treated || 0, T('Tratados', 'Treated')) +
        sumTile('door', c.nobody || 0, T('Casa fechada', 'Nobody home')) + sumTile('slash', c.notsite || 0, T('Não é criadouro', 'Not a breeding site')) +
        sumTile('route', untouched, T('Não alcançados', 'Not reached')) +
      '</div>';
    html += confirmedHTML();
    if (untouched) html += '<button class="btn btn-outline btn-block again" id="again">' + icon('route') + T('Continuar o roteiro · ', 'Continue the route · ') + (untouched === 1 ? T('falta 1', '1 left') : T('faltam ' + untouched, untouched + ' left')) + '</button>';
    if (nobody.length) {
      html += '<h3 class="sec">' + T('Visitas de retorno', 'Return visits') + '</h3><ul class="plist">' + nobody.map(function (id) { return rowAgent(id); }).join('') + '</ul>';
    }
    if (treated.length) {
      html += '<h3 class="sec">' + T('Tratados hoje', 'Treated today') + '</h3><ul class="plist">' + treated.map(function (id) { return rowAgent(id); }).join('') + '</ul>';
    }
    html += mohHTML();
    $('#endPad').innerHTML = html + homeLine();
    $('#endCta').innerHTML = '<button class="btn btn-outline" id="restart">' + T('Recomeçar', 'Start over') + '</button>' +
      '<button class="btn btn-primary grow" id="supBtn">' + icon('send') + T('Enviar ao supervisor', 'Send to supervisor') + '</button>';
    bindEnd();
  }
  // Of the places an agent could look at (visited, treated, or dismissed as not a breeding site), how many
  // were what the scan said. Closed houses are left out: nobody saw them. This is the round on this device,
  // not a measured accuracy.
  function confirmed() {
    var p = S.P.agent, by = {};
    sites.forEach(function (s) {
      var d = p.dec[s.id];
      if (d !== 'visited' && d !== 'treated' && d !== 'notsite') return;
      var g = by[s.group] = by[s.group] || { seen: 0, ok: 0 };
      g.seen++; if (d !== 'notsite') g.ok++;
    });
    return by;
  }
  function confirmedHTML() {
    var by = confirmed(), keys = GROUPS.filter(function (g) { return by[g.key]; });
    if (!keys.length) return '';
    var seen = 0, ok = 0;
    keys.forEach(function (g) { seen += by[g.key].seen; ok += by[g.key].ok; });
    return '<h3 class="sec">' + T('Confirmados no local', 'Confirmed on site') + '</h3><div class="conf"><p class="conf-all"><b>' + ok + T(' de ', ' of ') + seen + '</b>' + T(' lugares vistos eram o que a varredura indicou', ' places seen were what the scan pointed to') +
      ' (' + Math.round(ok / seen * 100) + '%).</p><ul>' + keys.map(function (g) {
        var x = by[g.key];
        return '<li><span>' + g.label + '</span><span class="conf-bar"><i style="width:' + Math.round(x.ok / x.seen * 100) + '%"></i></span><b>' + x.ok + T(' de ', ' of ') + x.seen + '</b></li>';
      }).join('') + '</ul><p class="conf-note">' + T('Só esta rodada, neste aparelho. Casas fechadas ficam de fora: ninguém viu o lugar.', 'Only this round, on this device. Closed houses are left out: nobody saw the place.') + '</p>' +
      '<div class="row-btns"><button class="btn btn-outline" id="expCsv">' + T('Baixar CSV', 'Download CSV') + '</button><button class="btn btn-outline" id="expGeo">' + T('Baixar GeoJSON', 'Download GeoJSON') + '</button></div></div>';
  }
  var OUTCOME = EN ? { visited: 'visited', treated: 'treated', nobody: 'nobody home', notsite: 'not a breeding site' }
    : { visited: 'visitado', treated: 'tratado', nobody: 'casa fechada', notsite: 'não é criadouro' };
  function exportRows() {
    var p = S.P.agent;
    return routeOrder.map(function (id) {
      var s = byId[id], leg = legs[id];
      if (EN) return { stop: leg.n, property: leg.prop, day: leg.day, type: s.label, result: OUTCOME[p.dec[id]] || '', approximate_address: nearOf(s),
        lat: +s.lat.toFixed(6), lon: +s.lon.toFixed(6), source: s.src || '' };
      return { parada: leg.n, imovel: leg.prop, dia: leg.day, tipo: s.label, resultado: OUTCOME[p.dec[id]] || '', endereco_aproximado: nearOf(s),
        lat: +s.lat.toFixed(6), lon: +s.lon.toFixed(6), fonte: s.src || '' };
    });
  }
  function download(name, mime, text) {
    var a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([text], { type: mime }));
    a.download = name;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(function () { URL.revokeObjectURL(a.href); }, 2000);
  }
  function exportCsv() {
    var rows = exportRows(), cols = Object.keys(rows[0] || {});
    var q = function (v) { v = String(v == null ? '' : v); return /[",;\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v; };
    download(T('radar-dengue-roteiro.csv', 'radar-dengue-route.csv'), 'text/csv;charset=utf-8', '\ufeff' + cols.join(';') + '\n' + rows.map(function (r) { return cols.map(function (c) { return q(r[c]); }).join(';'); }).join('\n'));
  }
  function exportGeo() {
    var fc = { type: 'FeatureCollection', features: exportRows().map(function (r) {
      var props = Object.assign({}, r); delete props.lat; delete props.lon;
      return { type: 'Feature', geometry: { type: 'Point', coordinates: [r.lon, r.lat] }, properties: props };
    }) };
    download(T('radar-dengue-roteiro.geojson', 'radar-dengue-route.geojson'), 'application/geo+json', JSON.stringify(fc));
  }
  function rowAgent(id) {
    var s = byId[id], leg = legs[id];
    return h`<li><button class="prow" data-open="${id}"><span class="prow-img" style="background-image:${cssUrl(BASE + s.crop)}"></span>` +
      h`<span class="prow-txt"><b>${T('Parada ', 'Stop ')}${leg.n} · ${s.label}</b><small>${nearOf(s) ? nearOf(s) + ' · ' : ''}${s.lat.toFixed(5)}, ${s.lon.toFixed(5)}</small></span>` +
      '<span class="prow-go">' + icon('next') + '</span></button></li>';
  }
  function sumTile(ic, n, lbl) {
    return '<div class="tile' + (n ? '' : ' zero') + '">' + icon(ic) + '<b>' + n + '</b><span>' + lbl + '</span></div>';
  }
  function today() { return fmtDate(new Date()); }
  function exampleLine() { var t = exampleLabel(); return t ? h`<p class="ex-label">${t}</p>` : ''; }

  function bindEnd() {
    $$('[data-mine]').forEach(function (b) {
      b.addEventListener('click', function () {
        var id = b.getAttribute('data-mine'), on = !S.mineDone[id];
        S.mineDone[id] = on;
        b.classList.toggle('is-done', on);
        b.setAttribute('aria-pressed', String(on));
        buzz(on ? 10 : 4);
        if (on) toast(T('Checado · ', 'Checked · ') + byId[id].label);
      });
    });
    $$('[data-open]').forEach(function (b) {
      b.addEventListener('click', function () { openDetail(b.getAttribute('data-open')); });
    });
    var ec = $('#expCsv'), eg = $('#expGeo');
    if (ec) ec.addEventListener('click', function () { buzz(6); exportCsv(); });
    if (eg) eg.addEventListener('click', function () { buzz(6); exportGeo(); });
    var more = $('#more');
    if (more) more.addEventListener('click', function () { buzz(8); S.cap += STEP; go('deck'); });
    var again = $('#again');
    if (again) again.addEventListener('click', function () {
      var p = P();
      if (S.persona === 'resident') {
        var left = nearOrder.filter(function (id) { return !p.dec[id] || p.dec[id] === 'skip'; });
        left.forEach(function (id) { if (p.dec[id] === 'skip') delete p.dec[id]; });
        p.order = left; p.pass++; p.hist = [];
      }
      go('deck');
    });
    var rb = $('#reportBtn'); if (rb) rb.addEventListener('click', openReport);
    var sb = $('#shareBtn'); if (sb) sb.addEventListener('click', openShare);
    var sup = $('#supBtn'); if (sup) sup.addEventListener('click', openSupervisor);
    $('#restart').addEventListener('click', newScan);
  }
  // Recomeçar and Novo scan: forget this scan (the saved copy too) and go back to the start screen
  function newScan() {
    clearSaved();
    S.P.resident = mkP(nearOrder); S.P.agent = mkP(routeOrder);
    S.mineDone = {}; S.reported = false;
    Object.keys(cardEls).forEach(function (k) { cardEls[k].remove(); delete cardEls[k]; });
    setLayer('heat', false); setLayer('low', false);
    go('entry', { back: true });
  }
  $$('[data-new-scan]').forEach(function (b) { b.addEventListener('click', newScan); });

  /* Report to the city: a prefilled list the person copies or shares. Radar Dengue sends nothing itself. */
  function reportText(note) {
    var rep = idsWith('resident', 'report');
    return T('Lugares que podem acumular água parada, perto de ', 'Places that may hold standing water, near ') + placeFull() +
      T(' (encontrados com o Radar Dengue em imagem aérea e cadastros públicos):\n', ' (found with Radar Dengue in aerial imagery and public registers):\n') +
      rep.map(function (id, i) {
        var s = byId[id];
        return (i + 1) + '. ' + s.label + (s.addr ? ' · ' + s.addr + T(' (aproximado)', ' (approximate)') : s.street ? T(' · perto da ', ' · near ') + s.street : '') + ' · ' + s.lat.toFixed(5) + ', ' + s.lon.toFixed(5) + ' · https://www.openstreetmap.org/?mlat=' +
          s.lat.toFixed(5) + '&mlon=' + s.lon.toFixed(5) + '#map=19/' + s.lat.toFixed(5) + '/' + s.lon.toFixed(5);
      }).join('\n') + (note ? T('\nObservação: ', '\nNote: ') + note : '');
  }
  // Where a resident reports a breeding site, city by city. There is no national channel and no portal that
  // takes a prefilled report, so this names the channel and the person pastes the list. From web research on
  // 23 Nov 2026 (search results, not each city's page): check a city before relying on its line.
  var CITY_CHANNEL = EN ? {
    'São Paulo|SP': 'In São Paulo: phone 156, the SP156 portal or the SP156 service on WhatsApp (option "Foco de dengue").',
    'Porto Alegre|RS': 'In Porto Alegre: phone 156, the 156 website or the 156+POA app.',
    'Belo Horizonte|MG': 'In Belo Horizonte: phone 156, the BHSIM app or the services portal. The report can be anonymous.',
    'Vitória|ES': 'In Vitória: phone 156.',
    'Rio de Janeiro|RJ': 'In Rio de Janeiro: Central 1746, by phone, website or app.'
  } : {
    'São Paulo|SP': 'Em São Paulo: telefone 156, Portal SP156 ou o atendimento SP156 no WhatsApp (opção "Foco de dengue").',
    'Porto Alegre|RS': 'Em Porto Alegre: telefone 156, o site do 156 ou o aplicativo 156+POA.',
    'Belo Horizonte|MG': 'Em Belo Horizonte: telefone 156, o aplicativo BHSIM ou o portal de serviços. A denúncia pode ser anônima.',
    'Vitória|ES': 'Em Vitória: telefone 156.',
    'Rio de Janeiro|RJ': 'No Rio de Janeiro: Central 1746, por telefone, site ou aplicativo.'
  };
  function channelLine() {
    var p = D && D.place, k = p ? p.city + '|' + p.state : '';
    return CITY_CHANNEL[k] || T('Procure o telefone 156 ou a vigilância em saúde da sua prefeitura.', "Look for phone 156 or your city hall's health surveillance service.");
  }
  function openReport() {
    var rep = idsWith('resident', 'report');
    openSheet(
      '<h2 id="sheetTitle">' + T('Avisar a prefeitura', 'Tell city hall') + '</h2>' +
      '<p class="muted small">' + T('O Radar Dengue não envia avisos. Copie ou compartilhe esta lista e mande para o serviço de saúde da sua cidade.',
        "Radar Dengue doesn't send reports. Copy or share this list and send it to your city's health service.") + '</p>' +
      h`<p class="channel">${icon('send')}<span>${channelLine()}</span></p>` +
      '<div class="form-row"><span class="form-lbl">' + T('Lugares', 'Places') + '</span><ul class="rep-list">' + rep.map(function (id) {
        var s = byId[id];
        return h`<li><span class="rep-img" style="background-image:${cssUrl(BASE + s.crop)}"></span><span><b>${s.label}</b><small>${nearOf(s) ? nearOf(s) + ' · ' : ''}${s.dist_m} m ${dirName(s.bearing)} · ${s.lat.toFixed(5)}, ${s.lon.toFixed(5)}</small></span></li>`;
      }).join('') + '</ul></div>' +
      '<label class="form-row" for="repNote"><span class="form-lbl">' + T('Observação', 'Note') + '</span><textarea id="repNote" rows="2" placeholder="' + T('ex.: a casa parece vazia', 'e.g. the house looks empty') + '"></textarea></label>' +
      sendButtons(T('Compartilhar a lista', 'Share the list')),
      'sheet-form'
    );
    bindSend(function () { return reportText($('#repNote').value.trim()); }, function () { S.reported = true; });
  }

  // Copy, and a real hand-over: the phone's share sheet where there is one, else a WhatsApp link with the
  // text filled in (wa.me, the person picks the chat). Nothing is sent from here, so nothing says "Sent".
  function sendButtons(shareLbl) {
    var native = !!navigator.share;
    return '<div class="row-btns"><button class="btn btn-outline" id="copyBtn">' + icon('copy') + '<span class="lbl">' + T('Copiar', 'Copy') + '</span></button>' +
      (native ? '<button class="btn btn-primary grow" id="shareNative">' + icon('share') + '<span class="lbl">' + shareLbl + '</span></button>'
              : '<a class="btn btn-primary grow" id="waLink" target="_blank" rel="noopener" href="#">' + icon('chat') + '<span class="lbl">' + T('Abrir no WhatsApp', 'Open in WhatsApp') + '</span></a>') +
      '</div>';
  }
  function bindSend(getText, onDone) {
    var copy = $('#copyBtn'), nat = $('#shareNative'), wa = $('#waLink');
    copy.addEventListener('click', function () {
      var t = getText();
      var ok = function () { $('.lbl', copy).textContent = T('Copiado', 'Copied'); buzz(6); if (onDone) onDone(); };
      var no = T('Não deu para copiar', 'Could not copy');
      try {
        if (navigator.clipboard) navigator.clipboard.writeText(t).then(ok, function () { $('.lbl', copy).textContent = no; });
        else $('.lbl', copy).textContent = no;
      } catch (e) { $('.lbl', copy).textContent = no; }
    });
    if (nat) nat.addEventListener('click', function () {
      navigator.share({ text: getText() }).then(function () { if (onDone) onDone(); closeSheet(); if (S.screen === 'end') renderEnd(); }, function () { /* cancelled */ });
    });
    if (wa) {
      var fill = function () { wa.href = 'https://wa.me/?text=' + encodeURIComponent(getText()); };
      fill();
      wa.addEventListener('pointerdown', fill);
      wa.addEventListener('focus', fill);
      wa.addEventListener('click', function () { fill(); if (onDone) onDone(); });
    }
  }

  /* Area lines for share and hand-over texts */
  function heatC() { return D.context ? D.context.heat_anom_c : null; }
  function lowPct() { var l = D.context ? D.context.low_ground_share : null; return l == null ? null : Math.round(l * 100); }
  function kindsLine() {
    var c = kindCounts();
    return KIND_ORDER.filter(function (k) { return c[k]; }).concat(Object.keys(c).filter(function (k) { return KIND_ORDER.indexOf(k) < 0; }))
      .map(function (k) { return nOf(k, c[k]); }).join(', ');
  }
  function areaLine() {
    var h = heatC(), l = lowPct(), parts = [], n = D.context && D.context.landsat_scenes;
    if (h != null && Math.abs(h) >= 0.3) parts.push(EN
      ? 'the built ground here is ' + dec(Math.abs(h), 1) + ' °C ' + (h > 0 ? 'hotter' : 'cooler') + ' than the built-up area around it (Landsat' + (n ? ', ' + n + (n === 1 ? ' pass' : ' passes') : '') + ')'
      : 'o chão construído aqui é ' + dec(Math.abs(h), 1) + ' °C ' + (h > 0 ? 'mais quente' : 'mais fresco') + ' que a área construída em volta (Landsat' + (n ? ', ' + n + (n === 1 ? ' passagem' : ' passagens') : '') + ')');
    if (l != null) parts.push(l + T('% da área construída fica em terreno baixo perto de córrego (Copernicus DEM, ESA WorldCover)', '% of the built-up area is on low ground near a stream (Copernicus DEM, ESA WorldCover)'));
    if (!parts.length) return '';
    var t = parts.join(T(', e ', ', and ')) + '.';
    return t.charAt(0).toUpperCase() + t.slice(1);
  }

  /* Share (simulated WhatsApp) */
  function shareText() {
    var mine = idsWith('resident', 'mine').length;
    var area = areaLine();
    return T('Radar Dengue · perto de ', 'Radar Dengue · near ') + placeFull() + (exampleBuilt() ? ' · ' + planDay() : '') + '\n' +
      (sites.length ? sites.length + (sites.length === 1 ? T(' lugar', ' place') : T(' lugares', ' places')) + T(' para checar num raio de 500 m: ', ' to check within 500 m: ') + kindsLine() + '.\n'
                    : T('Nada visto de cima num raio de 500 m.\n', 'Nothing seen from above within 500 m.\n')) +
      (area ? area + '\n' : '') +
      (mine ? T('Estou checando ' + mine + ' deles.\n', "I'm checking " + mine + ' of them.\n') : '') +
      T('Dengue: quando procurar atendimento, segundo o Ministério da Saúde: ', "Dengue: when to seek care, according to Brazil's Ministry of Health (in Portuguese): ") + MOH.url;
  }
  function openShare() {
    var mine = idsWith('resident', 'mine').length;
    var txt = shareText();
    openSheet(
      '<h2 id="sheetTitle">' + T('Compartilhar com vizinhos', 'Share with neighbors') + '</h2>' +
      '<div class="share-card">' +
        h`<div class="sc-map" style="background-image:${cssUrl(BASE + D.image.src)}"><span class="sc-ring"></span>` +
          sites.map(function (s) { return '<i style="left:' + (s.x * 100).toFixed(1) + '%;top:' + (s.y * 100).toFixed(1) + '%"></i>'; }).join('') +
        '</div>' +
        h`<div class="sc-txt"><span class="sc-brand">Radar Dengue</span><b>${sites.length ? sites.length + (sites.length === 1 ? T(' lugar', ' place') : T(' lugares', ' places')) + T(' para checar perto de ', ' to check near ') : T('Nada visto de cima perto de ', 'Nothing seen from above near ')}${placeName()}</b>` +
          '<span class="sc-traits">' + (heatC() != null ? '<em class="h">' + T('Chão ', 'Ground ') + signedC(heatC()) + ' · Landsat</em>' : '') + (lowPct() != null ? '<em class="w">' + lowPct() + T('% da área construída em terreno baixo · Copernicus DEM', '% of the built-up area on low ground · Copernicus DEM') + '</em>' : '') + '</span>' +
          (mine ? '<span class="sc-mine">' + T('Estou checando ' + mine, "I'm checking " + mine) + '</span>' : '') + '</div>' +
      '</div>' +
      h`<pre class="share-msg">${txt}</pre>` +
      sendButtons(T('Compartilhar', 'Share')),
      'sheet-share'
    );
    bindSend(function () { return txt; });
  }

  /* Supervisor summary (agent) */
  function supText() {
    var c = tallyAll('agent');
    var nobody = idsWith('agent', 'nobody').map(function (id) { return legs[id].n; });
    var treated = idsWith('agent', 'treated');
    var tk = {};
    treated.forEach(function (id) { var k = byId[id].kind; tk[k] = (tk[k] || 0) + 1; });
    var tparts = Object.keys(tk).map(function (k) { return tk[k] + ' ' + plural(k, tk[k]); });
    if (EN) return 'Route · micro-area ' + placeName() + ' · ' + planDay() + '\n' +
      'Visited: ' + (c.visited || 0) + ', treated: ' + (c.treated || 0) + ', not a breeding site: ' + (c.notsite || 0) + ', nobody home: ' + (c.nobody || 0) + '. Not reached: ' + (c.none || 0) + '.\n' +
      (nobody.length ? (nobody.length > 1 ? 'Return visits: stops ' : 'Return visit: stop ') + nobody.join(', ') + '.\n' : '') +
      (tparts.length ? 'Treated: ' + tparts.join(', ') + '.\n' : '') +
      (areaLine() ? 'Area: ' + areaLine() : '');
    return 'Roteiro · microárea ' + placeName() + ' · ' + planDay() + '\n' +
      'Visitados: ' + (c.visited || 0) + ', tratados: ' + (c.treated || 0) + ', não é criadouro: ' + (c.notsite || 0) + ', casa fechada: ' + (c.nobody || 0) + '. Não alcançados: ' + (c.none || 0) + '.\n' +
      (nobody.length ? (nobody.length > 1 ? 'Visitas de retorno: paradas ' : 'Visita de retorno: parada ') + nobody.join(', ') + '.\n' : '') +
      (tparts.length ? 'Tratados: ' + tparts.join(', ') + '.\n' : '') +
      (areaLine() ? 'Área: ' + areaLine() : '');
  }
  function openSupervisor() {
    var txt = supText();
    openSheet(
      '<h2 id="sheetTitle">' + T('Enviar ao supervisor', 'Send to supervisor') + '</h2>' +
      '<p class="muted small">' + (exampleBuilt() ? T('O roteiro do exemplo', "The example's route") : T('O roteiro de hoje', "Today's route")) +
        T(', pronto para copiar ou compartilhar. O Radar Dengue não envia nada.', ', ready to copy or share. Radar Dengue sends nothing.') + '</p>' +
      h`<pre class="share-msg">${txt}</pre>` +
      sendButtons(T('Compartilhar', 'Share')),
      'sheet-share'
    );
    bindSend(function () { return txt; });
  }

  /* ---------- Persona ---------- */
  // Text that differs by persona: the served HTML holds the resident's words (the default persona) and the agent's
  // wait in data-agent, so a crawler or screen reader meets one text, never both glued together. The resident's
  // words are kept on the element (_res) the first time, and textContent swaps between the two.
  // Elements that belong to one persona only (#listBtn, data-for) are hidden from sight, screen readers and text
  // extractors (aria-hidden as well as hidden: some extractors read hidden text but skip aria-hidden).
  function personaText(el) {
    if (el._res == null) el._res = el.textContent;
    var t = S.persona === 'agent' ? tr(el.getAttribute('data-agent')) : el._res;   // data-agent: Portuguese, looked up in demo/en.js
    if (el.textContent !== t) el.textContent = t;
  }
  // The resident's words of a data-agent element, set from code (renderResult's start button)
  function setResidentText(el, t) { el._res = t; personaText(el); }
  function syncPersonaText() {
    $$('[data-agent]').forEach(personaText);
    $$('[data-for]').forEach(function (el) {
      var off = el.getAttribute('data-for') !== S.persona;
      el.hidden = off;
      if (off) el.setAttribute('aria-hidden', 'true'); else el.removeAttribute('aria-hidden');
    });
  }
  $$('.persona button, .seg-entry button').forEach(function (b) {
    b.addEventListener('click', function () { setPersona(b.getAttribute('data-persona')); });
  });
  function setPersona(p) {
    if (p === S.persona) return;
    S.persona = p;
    try { localStorage.setItem('rd-persona', p); } catch (e) { /* private mode: not kept */ }
    app.setAttribute('data-persona', p);
    syncPersonaText();
    $$('.persona button, .seg-entry button').forEach(function (b) { b.setAttribute('aria-checked', String(b.getAttribute('data-persona') === p)); });
    buzz(8);
    if (S.screen !== 'entry') toast(p === 'agent' ? T('Modo agente de saúde', 'Health agent mode') : T('Modo morador', 'Resident mode'));
    if (S.screen === 'result') renderResult();
    if (S.screen === 'deck') { setListOpen(false); renderDeck(true); }
    if (S.screen === 'end') {
      // The plan is rebuilt for the other persona: its scroll offset kept, the page seemed to jump to some
      // unrelated row of a different list. It opens at its top instead, with a short fade (#endPad.swap).
      var endBody = $('#s-end .sc-body'), endPad = $('#endPad');
      renderEnd();
      endBody.scrollTop = 0;
      requestAnimationFrame(function () { endBody.scrollTop = 0; });   // iOS ignores it during a momentum scroll
      endPad.classList.remove('swap'); void endPad.offsetWidth; endPad.classList.add('swap');
    }
    paintPins();
  }

  /* ---------- Keyboard ---------- */
  document.addEventListener('keydown', function (e) {
    if (e.metaKey || e.ctrlKey || e.altKey) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'z' && S.screen === 'deck') { e.preventDefault(); undo(); }
      return;
    }
    if (!lowRes.hidden) { if (e.key === 'Escape') $('#lowResGo').click(); return; }
    if (!sheetWrap.hidden) { if (e.key === 'Escape') closeSheet(); return; }
    var tag = (e.target.tagName || '').toLowerCase();
    if (tag === 'input' || tag === 'textarea') return;
    if (S.screen !== 'deck') return;
    var k = e.key.length === 1 ? e.key.toLowerCase() : e.key;
    if (k === 'z' || k === 'u' || k === 'Backspace') { e.preventDefault(); undo(); return; }
    if (k === 'g') { setMapOpen(!S.mapOpen); return; }
    if (k === 'Escape' && S.mapOpen) { setMapOpen(false); return; }
    if (S.mapOpen || S.listOpen) return;
    var d = DEFS[S.persona].filter(function (x) { return x.keys.indexOf(k) > -1; })[0];
    if (d) { e.preventDefault(); decide(d.key); }
  });

  /* ---------- Opening radar ---------- */
  // Decoration on the entry screen: a beam turns over a drawn neighbourhood and lights its roofs; two pools and
  // two water tanks show with the same badges as the map pins. Nothing here is scanned; blocks and places are made up.
  (function entryRadar() {
    var cv = $('#entryRadar'); if (!cv) return;
    var ctx = cv.getContext('2d'), TAU = Math.PI * 2, PERIOD = 4200, ROT = -.31, S = 0, dpr = 0, drawn = false;
    var PAPER = '250,248,244', AMBER = '255,170,96';
    function bearing(dx, dy) { return (Math.atan2(dx, -dy) + TAU) % TAU; }       // clockwise from the top
    function lag(a, th) { return ((a - th) % TAU + TAU) % TAU; }                  // how long ago the beam passed
    function rgba(c, a) { return 'rgba(' + c + ',' + Math.max(0, Math.min(1, a)).toFixed(3) + ')'; }
    var seed = 7, rnd = function () { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296; };
    // Roofs: a street grid turned a little off north, each block cut into two rows of lots. Units of the radius.
    var LOTS = [], bx = .37, by = .285, st = .055, pad = .012, i, j, c, row;
    for (i = -4; i <= 3; i++) for (j = -5; j <= 4; j++) {
      var n = 3 + (rnd() > .55 ? 1 : 0), w = (bx - st) / n, h = (by - st) / 2;
      for (c = 0; c < n; c++) for (row = 0; row < 2; row++) {
        if (rnd() < .1) continue;
        var d = h * (.62 + .38 * rnd()), x = i * bx + st / 2 + c * w + pad, y = j * by + st / 2 + (row ? 2 * h - d : pad);
        var lw = w - pad * 2, lh = d - pad, mx = x + lw / 2, my = y + lh / 2;
        var X = mx * Math.cos(ROT) - my * Math.sin(ROT), Y = mx * Math.sin(ROT) + my * Math.cos(ROT);
        if (Math.hypot(X, Y) < 1.06) LOTS.push({ x: x, y: y, w: lw, h: lh, th: bearing(X, Y) });
      }
    }
    var PLACES = [{ x: .36, y: -.40, g: 'pool' }, { x: .56, y: .32, g: 'tank' }, { x: -.40, y: .48, g: 'pool' }, { x: -.52, y: -.32, g: 'tank' }];
    PLACES.forEach(function (p) { p.th = bearing(p.x, p.y); });
    // The pin glyphs (GLYPH above), as canvas paths in their 24-unit box.
    var WAVES = new Path2D('M2.5 9.2c2.2-2.6 4.1-2.6 6.3 0s4.1 2.6 6.4 0 4.1-2.6 6.3 0M2.5 16.2c2.2-2.6 4.1-2.6 6.3 0s4.1 2.6 6.4 0 4.1-2.6 6.3 0');
    var TANK = new Path2D('M5 8.2v9.3c0 1.7 3.1 3 7 3s7-1.3 7-3V8.2'), LID = new Path2D(); LID.ellipse(12, 7.2, 7, 3, 0, 0, TAU);

    // A badge as on the map: pool = teal disc with waves, water tank = dark rounded square with a lidded cylinder.
    function badge(x, y, g, s, alpha) {
      ctx.save(); ctx.globalAlpha = alpha; ctx.translate(x, y);
      ctx.beginPath();
      if (g === 'pool') ctx.arc(0, 0, s / 2, 0, TAU); else ctx.roundRect(-s / 2, -s / 2, s, s, s * .28);
      ctx.fillStyle = g === 'pool' ? '#1F8A94' : '#2b3a55'; ctx.fill();
      ctx.strokeStyle = '#fff'; ctx.lineWidth = 1.5; ctx.stroke();
      var u = s * .72 / 24; ctx.scale(u, u); ctx.translate(-12, -12);
      ctx.lineWidth = 3.2; ctx.lineCap = ctx.lineJoin = 'round';
      if (g === 'pool') ctx.stroke(WAVES);
      else { ctx.stroke(TANK); ctx.fillStyle = 'rgba(255,255,255,.35)'; ctx.fill(LID); ctx.stroke(LID); }
      ctx.restore();
    }
    function draw(a) {
      var cx = S / 2, cy = S / 2, k = S / 300, R = S * .43, i;
      ctx.clearRect(0, 0, S, S);
      ctx.save();
      ctx.beginPath(); ctx.arc(cx, cy, R, 0, TAU); ctx.clip();
      ctx.fillStyle = 'rgba(24,20,16,.7)'; ctx.fillRect(0, 0, S, S);
      if (ctx.createConicGradient) {                                              // the trail behind the beam
        var g = ctx.createConicGradient(a - Math.PI / 2, cx, cy);
        g.addColorStop(0, rgba(AMBER, 0)); g.addColorStop(.7, rgba(AMBER, 0)); g.addColorStop(.88, rgba(AMBER, .1)); g.addColorStop(1, rgba(AMBER, .38));
        ctx.fillStyle = g; ctx.fillRect(0, 0, S, S);
      }
      ctx.translate(cx, cy); ctx.rotate(ROT); ctx.scale(R, R);
      for (i = 0; i < LOTS.length; i++) {
        var L = LOTS[i], gl = Math.exp(-lag(a, L.th) * 1.05);
        ctx.fillStyle = rgba(PAPER, .09 + .5 * gl); ctx.fillRect(L.x, L.y, L.w, L.h);
        if (gl > .25) { ctx.fillStyle = rgba(AMBER, .85 * gl * gl * gl); ctx.fillRect(L.x, L.y, L.w, L.h); }
      }
      ctx.restore();
      ctx.strokeStyle = rgba(PAPER, .2); ctx.lineWidth = 1; ctx.setLineDash([4 * k, 5 * k]);
      ctx.beginPath(); ctx.arc(cx, cy, R * .5, 0, TAU); ctx.stroke(); ctx.setLineDash([]);
      ctx.strokeStyle = rgba(PAPER, .6); ctx.lineWidth = 1.2; ctx.beginPath(); ctx.arc(cx, cy, R, 0, TAU); ctx.stroke();
      for (i = 0; i < 24; i++) {
        var th = i / 24 * TAU, sx = Math.sin(th), sy = -Math.cos(th), r1 = R + (i % 6 ? 9 : 13) * k;
        ctx.strokeStyle = rgba(PAPER, i % 6 ? .3 : .7);
        ctx.beginPath(); ctx.moveTo(cx + sx * (R + 5 * k), cy + sy * (R + 5 * k)); ctx.lineTo(cx + sx * r1, cy + sy * r1); ctx.stroke();
      }
      ctx.save();                                                                 // the beam
      ctx.strokeStyle = 'rgb(255,232,205)'; ctx.lineWidth = 2.6 * k; ctx.lineCap = 'round'; ctx.shadowColor = 'rgb(255,130,50)'; ctx.shadowBlur = 16 * k;
      ctx.beginPath(); ctx.moveTo(cx, cy); ctx.lineTo(cx + Math.sin(a) * R, cy - Math.cos(a) * R); ctx.stroke(); ctx.stroke();
      ctx.restore();
      // a place lights when the beam passes, sends one ring out, then settles until the next pass
      PLACES.forEach(function (p) {
        var l = lag(a, p.th) / TAU, x = cx + p.x * R, y = cy + p.y * R, hit = Math.exp(-l * 9), ping = Math.min(1, l * 3.2);
        var s = Math.max(15, 19 * k) * (1 + .22 * hit);
        if (ping < 1) { ctx.strokeStyle = rgba(PAPER, (1 - ping) * .8); ctx.lineWidth = 1.5; ctx.beginPath(); ctx.arc(x, y, s / 2 + 2 + 18 * k * ping, 0, TAU); ctx.stroke(); }
        badge(x, y, p.g, s, .45 + .55 * Math.exp(-l * 2.2));
      });
      ctx.fillStyle = '#FAF8F4'; ctx.beginPath(); ctx.arc(cx, cy, 9 * k, 0, TAU); ctx.fill();      // your spot
      ctx.fillStyle = '#16130F'; ctx.beginPath(); ctx.arc(cx, cy, 7 * k, 0, TAU); ctx.fill();
      ctx.fillStyle = '#FAF8F4'; ctx.beginPath(); ctx.arc(cx, cy, 4 * k, 0, TAU); ctx.fill();
    }
    function tick(t) {
      requestAnimationFrame(tick);
      var s = cv.clientWidth, r = Math.min(window.devicePixelRatio || 1, 2);
      if (!s || app.getAttribute('data-screen') !== 'entry') return;              // hidden: nothing to draw
      if (s !== S || r !== dpr) { S = s; dpr = r; cv.width = cv.height = Math.round(s * r); ctx.setTransform(r, 0, 0, r, 0, 0); drawn = false; }
      if (reduced()) { if (!drawn) { draw(TAU * .62); drawn = true; } return; }   // still: one frame, every place lit
      draw((t % PERIOD) / PERIOD * TAU);
    }
    requestAnimationFrame(tick);
  })();

  /* ---------- The last scan, kept in this browser ---------- */
  // A finished scan is saved in localStorage (results, the spot, the screen, the decisions), so a reload, or
  // coming back another day, opens it again instead of the start screen. It stays on the device: nothing new
  // is sent, the scanner still gets only the rounded point. The example never replaces a real scan.
  var SAVE_KEY = 'rd-last-scan', SAVE_FMT = 1;
  var SCAN_V = 10;   // DATA_V in api/server.py: a scan saved under another version is ignored (the server drops it too)
  var SAVE_AT = { scan: 1, result: 1, deck: 1, end: 1 }, saveT = 0;   // scan: once it has finished (S.scanned)
  function saveSoon() { clearTimeout(saveT); saveT = setTimeout(saveScan, 250); }
  function saveScan() {
    clearTimeout(saveT);
    if (!S.scanned || !SAVE_AT[S.screen] || !D || D.pending || !SPOT) return;
    var ex = !!SPOT.example;
    if (ex) { var old = readSaved(); if (old && !old.example) return; }
    var rec = { fmt: SAVE_FMT, example: ex, spot: { lat: SPOT.lat, lon: SPOT.lon }, screen: S.screen, persona: S.persona,
      P: S.P, mineDone: S.mineDone, reported: S.reported, cap: S.cap, hide: S.hide, at: Date.now() };
    if (!ex) rec.d = D;
    try { localStorage.setItem(SAVE_KEY, JSON.stringify(rec)); } catch (e) { /* private mode or full: not kept */ }
  }
  function readSaved() {
    var r = null;
    try { r = JSON.parse(localStorage.getItem(SAVE_KEY) || 'null'); } catch (e) { return null; }
    if (!r || r.fmt !== SAVE_FMT || !r.spot || !isFinite(r.spot.lat) || !isFinite(r.spot.lon)) return null;
    if (!r.example && !(r.d && r.d.v === SCAN_V && r.d.key && r.d.center && r.d.image && Array.isArray(r.d.sites))) return null;
    return r;
  }
  function clearSaved() { clearTimeout(saveT); try { localStorage.removeItem(SAVE_KEY); } catch (e) { /* private mode */ } }
  // pagehide does not fire when iOS drops a tab in the background; leaving for another app does hide the page
  window.addEventListener('pagehide', saveScan);
  document.addEventListener('visibilitychange', function () { if (document.hidden) saveScan(); });
  function restoreScan(r) {
    SPOT = { lat: +r.spot.lat, lon: +r.spot.lon, example: !!r.example };
    if (r.example) setData(EXAMPLE, 'shared/');
    else setData(r.d, API + '/scans/' + encodeURIComponent(r.d.key) + '/');
    if (r.persona === 'agent' || r.persona === 'resident') setPersona(r.persona);
    var okP = function (p) { return p && Array.isArray(p.order) && p.dec && Array.isArray(p.hist) && p.order.every(function (id) { return byId[id]; }); };
    if (r.P && okP(r.P.resident) && okP(r.P.agent)) S.P = r.P;
    S.mineDone = r.mineDone || {}; S.reported = !!r.reported;
    if (r.cap > 0) S.cap = r.cap;
    if (r.hide) { S.hide = r.hide; renderGroupChips(); }
    S.scanned = true;
    app.classList.add('scan-done', 'img-ready');
    showPlace();
    loadCare();
    // The server keeps scans in a cache that can be gone (a new instance): then scan the rounded point again
    if (!r.example) {
      var d = D, im = $('#aerial');
      var kept = function () { im.removeEventListener('error', gone); };
      var gone = function () {
        im.removeEventListener('load', kept);
        if (D !== d) return;
        clearData(d.center);
        go('scan');
      };
      im.addEventListener('error', gone, { once: true });
      im.addEventListener('load', kept, { once: true });
    }
    go('result');
    if (r.screen === 'deck' || r.screen === 'end') go('deck');
    if (r.screen === 'end') go('end');
  }

  /* ---------- Phones ---------- */
  // A phone (touch, short screen; not a tablet) gets a lighter scan screen (.app.phone in style.css) and, once
  // per tab, a notice that a computer suits the demo better. iOS Safari closes a page that uses too much memory
  // with no event the page can catch, then reloads it; a second crash ends on "A problem repeatedly occurred". So
  // 'rd-open' is set while the page is shown and cleared whenever it is left or hidden (a reload, another page,
  // another app, the lock screen): a load that still finds it follows a crash. 30 Nov 2026: an iPhone with less
  // memory than the owner's closed the scan screen three times in 10 s, each reload resuming the scan.
  var IS_PHONE = window.matchMedia('(pointer: coarse)').matches && Math.min(screen.width, screen.height) < 600;
  var OPEN_KEY = 'rd-open', crashed = false;
  app.classList.toggle('phone', IS_PHONE);
  try { crashed = IS_PHONE && !!localStorage.getItem(OPEN_KEY); } catch (e) { /* private mode: never known */ }
  function markOpen(on) {
    try { if (on) localStorage.setItem(OPEN_KEY, String(Date.now())); else localStorage.removeItem(OPEN_KEY); } catch (e) { /* private mode */ }
  }
  markOpen(!document.hidden);
  window.addEventListener('pagehide', function () { markOpen(false); });
  window.addEventListener('pageshow', function (e) { if (e.persisted) markOpen(!document.hidden); });
  document.addEventListener('visibilitychange', function () { markOpen(!document.hidden); });
  function openNote(el, focus) {
    el.hidden = false;
    void el.offsetWidth;
    el.classList.add('open');
    setTimeout(function () { $(focus).focus({ preventScroll: true }); }, 60);
    say($('.lowres-title', el).textContent + '. ' + $('.lowres-title + p', el).textContent);
  }
  function closeNote(el) { el.classList.remove('open'); el.hidden = true; }

  /* ---------- Boot ---------- */
  var bootPending = readPending(location.hash);   // before go('entry') rewrites the hash
  fillIcons();
  syncPersonaText();
  setData(EXAMPLE, 'shared/');
  go('entry');
  setCam(CAM.entry, true);

  /* Arriving from a landing page: ?start=locate|example, optional &as=agent, optional &from=historia */
  var q = new URLSearchParams(location.search);
  // The way back: the brand in the top bar and the link on the last screen return to the page the person came
  // from. Kept for the tab, because the query is dropped just below and a reload must not forget it.
  var from = q.get('from');
  try { if (from) sessionStorage.setItem('rd-from', from); else from = sessionStorage.getItem('rd-from'); } catch (e) { /* private mode */ }
  if (from === 'historia') HOME.href += '#cta';
  $('#homeLink').href = HOME.href;
  $('#homeLink').setAttribute('aria-label', 'Radar Dengue, ' + HOME.label.toLowerCase());
  // The base entry: no query (a reload does not start again) and no hash (a scan is not resumed from it)
  try { history.replaceState({ screen: 'entry', d: 0 }, '', location.pathname); } catch (e) { /* file:// */ }
  var keptPersona = null;
  try { keptPersona = localStorage.getItem('rd-persona'); } catch (e) { /* private mode */ }
  if (q.get('as') === 'agent') setPersona('agent');
  else if (keptPersona === 'agent' || keptPersona === 'resident') setPersona(keptPersona);
  // A ?start= link (from the landing page) wins over a saved scan and keeps it saved; without one, the saved
  // scan opens on its own screen
  var liveNote = $('#liveNote');
  function openLiveNote() { openNote(liveNote, '#liveNoteDemo'); }
  if (STATIC) addrInput.addEventListener('focus', function () { addrInput.blur(); openLiveNote(); });
  $('#liveNoteGo').addEventListener('click', function () { buzz(8); closeNote(liveNote); });
  $('#liveNoteDemo').addEventListener('click', function () { buzz(8); closeNote(liveNote); useExample(); });
  function bootStart() {
    if (q.get('start') === 'locate') useLoc.click();
    else if (q.get('start') === 'example') useExample();
    else if (!q.get('start')) {
      var saved = readSaved();
      if (bootPending) resumePending(bootPending);   // a reload mid-scan: the newer of the two
      else if (saved) restoreScan(saved);
    }
  }
  // A phone: after a crash, say so and start nothing (resuming the scan crashed again, in a loop). The notice that
  // recommended a computer before anything started was removed (owner, 12 Dec 2026).
  var crashNote = $('#crashNote');
  if (crashed) {
    try { localStorage.removeItem(PEND_KEY); } catch (e) { /* private mode */ }
    clearSaved();   // a scan that crashed the result screen would crash it again when reopened
    openNote(crashNote, '#crashNoteDemo');
  } else bootStart();
  $('#crashNoteGo').addEventListener('click', function () { buzz(8); closeNote(crashNote); });
  $('#crashNoteDemo').addEventListener('click', function () { buzz(8); closeNote(crashNote); useExample(); });
  // Safari restores a page from its back/forward cache as it was, timers and all; a live scan's poll is asked again
  window.addEventListener('pageshow', function (e) {
    if (e.persisted && S.screen === 'scan' && scan && scan.kick) scan.kick();
  });

  // iOS Safari ignores user-scalable=no; its gesture events let a pinch outside the map be stopped. The map
  // handles its own pinch with pointer events, so it is left alone.
  ['gesturestart', 'gesturechange'].forEach(function (t) {
    document.addEventListener(t, function (e) { if (!(e.target.closest && e.target.closest('#map'))) e.preventDefault(); }, { passive: false });
  });

  // iOS Safari ignores user-scalable=no; its gesture events let a pinch outside the map be stopped. The map
  // handles its own pinch with pointer events, so it is left alone.
  ['gesturestart', 'gesturechange'].forEach(function (t) {
    document.addEventListener(t, function (e) { if (!(e.target.closest && e.target.closest('#map'))) e.preventDefault(); }, { passive: false });
  });

  window.__triage = { S: S, go: go, decide: decide, setPersona: setPersona, undo: undo, chooseSpot: chooseSpot };
})();
