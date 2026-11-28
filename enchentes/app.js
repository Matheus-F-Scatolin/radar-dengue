/* Radar Enchentes. Classic script, no build step.

   The server (api/flood.py, GET /flood) gives terrain, waterways and streets around a point rounded to ~110 m.
   Everything about the person happens here, in the browser: where they are, how high that is above the nearest
   drainage line, and the walk up to higher ground. When the spot is moved near the edge of what was read, the
   place around the new spot is asked for, again rounded. The exact spot is never sent anywhere. The rain forecast is
   asked from Open-Meteo with the spot rounded to two decimals.

   Units: metres east (x) and north (y) of the data centre. HAND = height above the nearest drainage line. */
(function () {
  'use strict';
  var $ = function (id) { return document.getElementById(id); };
  var app = $('app'), cv = $('cv'), ctx = cv.getContext('2d');
  var API = location.protocol === 'file:' ? 'http://localhost:8765' : '';
  var HIGH_M = 10;          // high ground: this far above the drainage line (our choice)
  var ENV_M = 50;           // ...everywhere within this distance, so a roof in the surface model is not taken for a hill
  var PATCH_HA = 5;         // ...over a patch at least this large
  var RING = 500, VIEW = 590, REACH = 750, WALK = 5000 / 60;   // metres; metres per minute at 5 km/h
  var R_EARTH = 6371008.8, DEG = Math.PI / 180;
  var DIRS = ['norte', 'nordeste', 'leste', 'sudeste', 'sul', 'sudoeste', 'oeste', 'noroeste'];
  var DAYS = ['dom', 'seg', 'ter', 'qua', 'qui', 'sex', 'sáb'];

  var D = null;             // the data in use
  var T = null;             // terrain derived from D: high ground, standing water
  var G = null;             // street graph built from D
  var spot = null;          // {x, y} of the person, metres from D.center
  var res = null;           // what was computed for the spot
  var req = 0, rainReq = 0, busy = false, rainKey = '', tell = false;

  function comma(n, d) { return n.toFixed(d || 0).replace('.', ','); }
  function setScreen(s) { app.setAttribute('data-screen', s); $('again').hidden = s === 'entry'; cv.tabIndex = s === 'result' ? 0 : -1; }
  function screen(s) { setScreen(s); play(s === 'result' ? '' : 'idle'); }

  /* ---------- terrain ----------
     The grids are D.n x D.n cells over D.side_m metres, row-major from the north-west corner. A reading at a point
     is interpolated between the four cell centres around it, as the map is. */
  function sample(a, x, y, miss) {
    var n = D.n, s = D.side_m / n, fx = (x + D.side_m / 2) / s - .5, fy = (D.side_m / 2 - y) / s - .5;
    if (fx < -.5 || fy < -.5 || fx > n - .5 || fy > n - .5) return NaN;
    fx = Math.max(0, Math.min(n - 1.001, fx)); fy = Math.max(0, Math.min(n - 1.001, fy));
    var j = Math.floor(fx), i = Math.floor(fy), u = fx - j, v = fy - i, k = i * n + j;
    var p = a[k], q = a[k + 1], r = a[k + n], t = a[k + n + 1];
    if (miss && (p < 0 || q < 0 || r < 0 || t < 0)) return NaN;
    return (p * (1 - u) + q * u) * (1 - v) + (r * (1 - u) + t * u) * v;
  }
  function cellOf(x, y) {
    var j = Math.floor((x + D.side_m / 2) / D.side_m * D.n), i = Math.floor((D.side_m / 2 - y) / D.side_m * D.n);
    return i < 0 || j < 0 || i >= D.n || j >= D.n ? -1 : i * D.n + j;
  }
  function hand(x, y) { return sample(D.hand_dm, x, y, true) / 10; }
  function elev(x, y) { return sample(D.elev_dm, x, y, false) / 10; }
  function isHigh(x, y) { var c = cellOf(x, y); return c >= 0 && T.high[c] === 1; }
  function waterAt(x, y) { var c = cellOf(x, y); return c < 0 ? 0 : T.water[c]; }   // 0 land, 1 water's rim, 2 its inside

  // High ground. The elevation model is a surface model: a block of towers reads like a hill. So a cell counts as
  // high only when the lowest reading within ENV_M of it is HIGH_M above the drainage line, and only in patches of
  // PATCH_HA or more.
  function terrain() {
    var n = D.n, h = D.hand_dm, cell = D.side_m / n, k = Math.max(1, Math.round(ENV_M / cell)), i, j, d, m;
    var row = new Int32Array(n * n), env = new Int32Array(n * n), high = new Uint8Array(n * n), water = new Uint8Array(n * n);
    for (i = 0; i < n; i++) for (j = 0; j < n; j++) { m = 1e9; for (d = Math.max(0, j - k); d <= Math.min(n - 1, j + k); d++) m = Math.min(m, h[i * n + d]); row[i * n + j] = m; }
    for (i = 0; i < n; i++) for (j = 0; j < n; j++) { m = 1e9; for (d = Math.max(0, i - k); d <= Math.min(n - 1, i + k); d++) m = Math.min(m, row[d * n + j]); env[i * n + j] = m; }
    for (i = 0; i < n * n; i++) { high[i] = env[i] >= HIGH_M * 10 ? 2 : 0; water[i] = D.water ? +D.water.charAt(i) : 0; }
    var need = PATCH_HA * 1e4 / (cell * cell), any = false;
    for (i = 0; i < n * n; i++) {
      if (high[i] !== 2) continue;
      var stack = [i], patch = [i]; high[i] = 3;
      while (stack.length) {
        var c = stack.pop(), ci = (c / n) | 0, cj = c % n, nb = [ci > 0 ? c - n : -1, ci < n - 1 ? c + n : -1, cj > 0 ? c - 1 : -1, cj < n - 1 ? c + 1 : -1];
        for (d = 0; d < 4; d++) if (nb[d] >= 0 && high[nb[d]] === 2) { high[nb[d]] = 3; stack.push(nb[d]); patch.push(nb[d]); }
      }
      var keep = patch.length >= need; any = any || keep;
      for (d = 0; d < patch.length; d++) high[patch[d]] = keep ? 1 : 4;
    }
    for (i = 0; i < n * n; i++) if (high[i] !== 1) high[i] = 0;
    // The scope's gain. Where much of a place is in the lowest band (under 2 m), the low bands are drawn smaller
    // and darker, so the brightest dots stay rare and the streets and the walk stay readable. `calm` runs from 0
    // (a tenth of the land or less is under 2 m) to 1 (three tenths or more). The bands' thresholds do not move.
    var land = 0, low = 0;
    for (i = 0; i < n * n; i++) if (!water[i] && h[i] >= 0) { land++; if (h[i] < 20) low++; }
    return { high: high, water: water, anyHigh: any, calm: step(.1, .3, land ? low / land : 0) };
  }

  /* ---------- geometry ---------- */
  function crosses(ax, ay, bx, by, s) {                    // segment a-b against s = [x1, y1, x2, y2]
    var d = (bx - ax) * (s[3] - s[1]) - (by - ay) * (s[2] - s[0]);
    if (Math.abs(d) < 1e-9) return false;
    var t = ((s[0] - ax) * (s[3] - s[1]) - (s[1] - ay) * (s[2] - s[0])) / d;
    var u = ((s[0] - ax) * (by - ay) - (s[1] - ay) * (bx - ax)) / d;
    return t >= 0 && t <= 1 && u >= 0 && u <= 1;
  }
  function nearOnSeg(px, py, ax, ay, bx, by) {             // closest point on a-b: {t, d}
    var dx = bx - ax, dy = by - ay, l2 = dx * dx + dy * dy;
    var t = l2 ? Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / l2)) : 0;
    return { t: t, d: Math.hypot(px - ax - t * dx, py - ay - t * dy), x: ax + t * dx, y: ay + t * dy };
  }

  /* ---------- the street graph ----------
     Nodes are street points (ways are cut every 12 m or less, so each piece has one HAND reading). An edge knows
     its length, whether it lies on low ground, and whether it passes over water or through a tunnel.
     "Over water" is one of two things, kept in e.over:
       a mapped waterway {name, kind, culvert};
       WATER: standing water as the elevation model has it (lake, wide river, sea), so the street is a bridge.
     A drainage line computed from the relief with no mapped waterway beside it (DEM_LINE) is never a crossing: on
     flat ground those lines follow railways and avenues, and between tall buildings a street reads as a valley.
     Where the relief shows a valley the line is drawn, dotted, and can be named as the nearest line. */
  var DEM_LINE = { dem: true }, WATER = { big: true };
  function buildGraph() {
    var water = [];                                         // lines a person should not walk over
    D.waterways.forEach(function (w) {
      for (var i = 1; i < w.pts.length; i++) water.push([w.pts[i - 1][0], w.pts[i - 1][1], w.pts[i][0], w.pts[i][1], w]);
    });
    var lines = [];
    D.drains.forEach(function (s) { if (!s[4] && s[5]) lines.push([s[0], s[1], s[2], s[3], DEM_LINE]); });
    water.forEach(function (s) { s.x0 = Math.min(s[0], s[2]); s.x1 = Math.max(s[0], s[2]); s.y0 = Math.min(s[1], s[3]); s.y1 = Math.max(s[1], s[3]); });

    var ids = {}, nodes = [], adj = [], edges = [], xs = [];
    function node(x, y) {
      var k = x.toFixed(1) + ',' + y.toFixed(1), id = ids[k];
      if (id == null) { id = ids[k] = nodes.length; nodes.push({ x: x, y: y, h: hand(x, y), z: elev(x, y), hi: isHigh(x, y), comp: -1 }); adj.push([]); }
      return id;
    }
    function edge(a, b, st) {
      var A = nodes[a], B = nodes[b], len = Math.hypot(B.x - A.x, B.y - A.y);
      if (!len) return;
      var mx = (A.x + B.x) / 2, my = (A.y + B.y) / 2, h = hand(mx, my), over = null;
      var x0 = Math.min(A.x, B.x), x1 = Math.max(A.x, B.x), y0 = Math.min(A.y, B.y), y1 = Math.max(A.y, B.y);
      for (var i = 0; i < water.length; i++) {
        var s = water[i];
        if (s.x1 < x0 || s.x0 > x1 || s.y1 < y0 || s.y0 > y1) continue;
        if (crosses(A.x, A.y, B.x, B.y, s)) { over = s[4]; break; }
      }
      if (!over && waterAt(mx, my) === 2) over = WATER;
      var e = { a: a, b: b, len: len, low: h < D.low_m, cross: !!over, over: over, tunnel: !!st.tunnel, deck: !!st.bridge, name: st.name || '', kind: st.kind };
      edges.push(e); adj[a].push(e); adj[b].push(e);
      if (over) xs.push({ x: mx, y: my, over: over });
    }
    D.streets.forEach(function (st) {
      for (var i = 1; i < st.pts.length; i++) {
        var p = st.pts[i - 1], q = st.pts[i], n = Math.max(1, Math.ceil(Math.hypot(q[0] - p[0], q[1] - p[1]) / 12)), prev = node(p[0], p[1]);
        for (var k = 1; k <= n; k++) {
          var cur = k === n ? node(q[0], q[1]) : node(p[0] + (q[0] - p[0]) * k / n, p[1] + (q[1] - p[1]) * k / n);
          edge(prev, cur, st); prev = cur;
        }
      }
    });
    // connected pieces of the street network: a path closed inside a block is no place to start a walk from
    var sizes = [];
    nodes.forEach(function (nd, i) {
      if (nd.comp >= 0) return;
      var c = sizes.length, stack = [i], count = 0; nd.comp = c;
      while (stack.length) { var u = stack.pop(); count++; adj[u].forEach(function (e) { var v = e.a === u ? e.b : e.a; if (nodes[v].comp < 0) { nodes[v].comp = c; stack.push(v); } }); }
      sizes.push(count);
    });
    // one mark per place where a street passes over water
    var marks = [];
    xs.forEach(function (c) { if (!marks.some(function (m) { return Math.hypot(m.x - c.x, m.y - c.y) < 30; })) marks.push(c); });
    return { nodes: nodes, adj: adj, edges: edges, water: water, lines: lines, marks: marks, sizes: sizes };
  }

  // Dijkstra from the spot to the first node on high ground that is also at least `need` metres of altitude: high
  // above its own drainage line and above the one the spot drains to (two lines can differ by metres, and ground
  // 10 m above a lower line may be level with the spot). `safe` forbids streets over water and tunnels and
  // makes a metre on low ground cost three, so the walk leaves low ground early. The piece of street the person
  // stands on is always usable: whatever it crosses, they have to step off it.
  function route(start, safe, need) {
    var n = G.nodes.length, dist = new Float64Array(n + 1).fill(Infinity), prev = new Array(n + 1), heap = [];
    function push(c, i) { heap.push([c, i]); for (var k = heap.length - 1; k > 0;) { var p = (k - 1) >> 1; if (heap[p][0] <= heap[k][0]) break; var t = heap[p]; heap[p] = heap[k]; heap[k] = t; k = p; } }
    function pop() {
      var top = heap[0], last = heap.pop();
      if (heap.length) { heap[0] = last; for (var k = 0; ;) { var l = 2 * k + 1, r = l + 1, m = k; if (l < heap.length && heap[l][0] < heap[m][0]) m = l; if (r < heap.length && heap[r][0] < heap[m][0]) m = r; if (m === k) break; var t = heap[m]; heap[m] = heap[k]; heap[k] = t; k = m; } }
      return top;
    }
    function cost(e) { return safe ? (e.cross || e.tunnel ? Infinity : e.len * (e.low ? 3 : 1)) : e.len; }
    start.links.forEach(function (l) {
      var len = l.e.len * l.f, c = len * (safe && l.e.low ? 3 : 1);
      if (c < dist[l.to]) { dist[l.to] = c; prev[l.to] = { from: n, e: l.e, len: len, first: true }; push(c, l.to); }
    });
    var end = -1;
    while (heap.length) {
      var it = pop(), u = it[1];
      if (it[0] > dist[u]) continue;
      if (G.nodes[u].hi && G.nodes[u].z >= need) { end = u; break; }
      var es = G.adj[u];
      for (var i = 0; i < es.length; i++) {
        var e = es[i], v = e.a === u ? e.b : e.a, c = it[0] + cost(e);
        if (c < dist[v]) { dist[v] = c; prev[v] = { from: u, e: e, len: e.len }; push(c, v); }
      }
    }
    if (end < 0) return null;
    var pts = [], steps = [];
    for (var v2 = end; v2 !== n; v2 = prev[v2].from) { pts.push(G.nodes[v2]); steps.push(prev[v2]); }
    pts.push({ x: start.x, y: start.y }); pts.reverse(); steps.reverse();
    var r = { pts: pts, dist: start.d, out: 0, cross: 0, tunnel: 0, over: [], names: [], end: G.nodes[end] }, runs = [];
    steps.forEach(function (s, i) {
      r.dist += s.len;
      if (s.e.low) r.out = r.dist;
      if (s.e.cross && !s.first) { r.cross++; if (r.over.indexOf(s.e.over) < 0) r.over.push(s.e.over); }
      if (s.e.tunnel && !s.first) r.tunnel++;
      if (s.e.name) { var last = runs[runs.length - 1]; if (last && last.name === s.e.name) { last.len += s.len; last.i1 = i; } else runs.push({ name: s.e.name, len: s.len, i0: i, i1: i }); }
    });
    // the streets walked, without the few metres of a corner
    runs.forEach(function (u) { if ((u.len >= 20 || runs.length === 1) && r.names[r.names.length - 1] !== u.name) r.names.push(u.name); });
    r.runs = runs;                                           // where each street lies along the walk, for the map's labels
    r.min = Math.max(1, Math.round(r.dist / WALK));
    r.climb = Math.round(r.end.z - elev(spot.x, spot.y));
    r.dir = dirWord(r.end.x - spot.x, r.end.y - spot.y);     // where the high ground is; the first steps may point elsewhere
    return r;
  }

  // The spot joined to the street nearest to it (within 80 m): two half edges to that street's ends. Streets that
  // are part of the main network and on the ground come first; a bridge deck, a tunnel or a closed path only when
  // nothing else is near.
  function snap(x, y) {
    var best = null, alt = null, big = Math.max.apply(null, G.sizes) / 20;
    G.edges.forEach(function (e) {
      var A = G.nodes[e.a], B = G.nodes[e.b];
      if (Math.min(A.x, B.x) - x > 80 || x - Math.max(A.x, B.x) > 80 || Math.min(A.y, B.y) - y > 80 || y - Math.max(A.y, B.y) > 80) return;
      var p = nearOnSeg(x, y, A.x, A.y, B.x, B.y), c = { d: p.d, e: e, t: p.t };
      if (e.tunnel || e.deck || G.sizes[A.comp] < big) { if (!alt || p.d < alt.d) alt = c; }
      else if (!best || p.d < best.d) best = c;
    });
    if (!best || best.d > 80) best = alt;
    if (!best || best.d > 80) return null;
    var A = G.nodes[best.e.a], B = G.nodes[best.e.b];
    return { x: A.x + (B.x - A.x) * best.t, y: A.y + (B.y - A.y) * best.t, d: best.d, street: best.e.name,
      links: [{ to: best.e.a, e: best.e, f: best.t }, { to: best.e.b, e: best.e, f: 1 - best.t }] };
  }

  /* ---------- what the panel says ---------- */
  function compute() {
    var x = spot.x, y = spot.y, h = hand(x, y), r = { hand: h, elev: elev(x, y), water: waterAt(x, y) > 0, high: isHigh(x, y) };
    // the nearest water: a mapped waterway, a drainage line the relief shows, or standing water
    var near = null, n = D.n, step = D.side_m / n;
    G.water.concat(G.lines).forEach(function (s) { var p = nearOnSeg(x, y, s[0], s[1], s[2], s[3]); if (!near || p.d < near.d) near = { d: p.d, w: s[4], x: p.x, y: p.y }; });
    // share of the land within 500 m under LOW_M, and the nearest low ground when the spot is high
    var low = 0, all = 0, nl = null;
    for (var i = 0; i < n; i++) for (var j = 0; j < n; j++) {
      var cx = (j + .5) * step - D.side_m / 2, cy = D.side_m / 2 - (i + .5) * step, d = Math.hypot(cx - x, cy - y), k = i * n + j;
      if (T.water[k]) { if (!near || d < near.d) near = { d: d, w: WATER, x: cx, y: cy }; if (d <= RING) r.wet = true; continue; }
      if (d > RING || D.hand_dm[k] < 0) continue;
      all++;
      if (D.hand_dm[k] < D.low_m * 10) { low++; if (!nl || d < nl.d) nl = { d: d, x: cx, y: cy }; }
    }
    r.near = near; r.share = all ? low / all : 0; r.nearLow = nl;
    // on a slope the patch test can miss a spot that is plainly high: there the readings right around it decide
    if (!r.high && h >= HIGH_M) {
      var m = Infinity, cell = D.side_m / n;
      for (var a = -1; a <= 1; a++) for (var b = -1; b <= 1; b++) m = Math.min(m, hand(x + a * cell, y + b * cell));
      r.high = m >= HIGH_M;
    }
    r.start = snap(x, y);
    if (r.start && !r.high && !r.water && !isNaN(h) && T.anyHigh) {
      var need = Math.max(r.elev - h + HIGH_M, r.elev);
      r.go = route(r.start, true, need);
      // the plain shortest walk: worth a word when it is clearly shorter and goes over water or through a tunnel,
      // and the only walk to show when every way up does
      r.fast = route(r.start, false, need);
      if (r.fast && r.go && (!(r.fast.cross || r.fast.tunnel) || r.fast.dist > r.go.dist * .8)) r.fast = null;
    }
    r.marks = G.marks.filter(function (m) { return Math.hypot(m.x - x, m.y - y) <= RING; });
    return r;
  }

  function dirWord(dx, dy) { return DIRS[Math.round(((Math.atan2(dx, dy) / DEG + 360) % 360) / 45) % 8]; }
  function metres(v) { return v < 9.95 ? comma(v, 1) + ' m' : Math.round(v) + ' m'; }
  function tens(v) { return Math.max(10, Math.round(v / 10) * 10) + ' m'; }
  // "o Rio das Pedras", "a linha de drenagem", "a água": what a street passes over, with its article
  function overName(o) {
    if (o === WATER) return 'a água';
    if (o === DEM_LINE) return 'a linha de drenagem';
    if (!o.name) return o.kind === 'canal' || o.kind === 'drain' || o.kind === 'ditch' ? 'um canal sem nome' : 'um córrego sem nome';
    return (/^(Vala|Lagoa|Laguna|Represa|Sanga|Baía|Galeria|Barragem)\b/.test(o.name) ? 'a ' : 'o ') + o.name;
  }
  function cap(t) { return t.charAt(0).toUpperCase() + t.slice(1); }
  function listed(a) { return a.length < 2 ? a.join('') : a.slice(0, -1).join(', ') + ' e ' + a[a.length - 1]; }
  function overList(os) { var out = []; os.forEach(function (o) { var t = overName(o); if (out.indexOf(t) < 0) out.push(t); }); return listed(out); }
  function via(r) { return r.names.slice(0, 4); }               // the streets walked, in order
  function obstacle(r) {
    var parts = [];
    if (r.cross) parts.push('passa por rua sobre ' + overList(r.over));
    if (r.tunnel) parts.push('passa por passagem subterrânea');
    return parts.join(' e ');
  }

  function render() {
    res = compute();
    var p = D.place, h = res.hand, big = '', line = '', by = null;
    $('place').textContent = (D === window.FLOOD_EXAMPLE && !spot.moved ? 'Exemplo: ' : '') + (p && p.name ? p.name + (p.city ? ', ' + p.city : '') : 'Ponto escolhido');

    // Saída
    var avoid = [];
    if (res.water) {
      big = 'O ponto está sobre a água'; line = 'Toque no radar em um ponto em terra.';
    } else if (isNaN(h)) {
      big = cellOf(spot.x, spot.y) < 0 ? 'Ponto fora da área lida' : 'Sem leitura do relevo neste ponto'; line = 'Toque em outro ponto do radar ou busque outro endereço.';
    } else if (res.high) {
      big = 'Você está em chão alto';
      line = res.nearLow ? 'O terreno baixo mais próximo fica a ' + tens(res.nearLow.d) + ', a ' + dirWord(res.nearLow.x - spot.x, res.nearLow.y - spot.y) + '.'
        : 'Não há terreno baixo nos 500 m em volta.';
    } else if (!T.anyHigh) {
      big = 'O relevo em volta é plano';
      line = 'Não há chão alto a até ' + REACH + ' m daqui. Em área plana o relevo não mostra para onde subir.';
    } else if (!res.start) {
      big = 'Sem rua mapeada perto do ponto'; line = 'Não deu para traçar um caminho a pé a partir daqui.';
    } else if (res.go) {
      var g = res.go;
      big = 'Chão alto a ' + g.dir + ': ' + tens(g.dist) + ', ' + g.min + ' min a pé';
      line = (h >= HIGH_M ? 'A menos de ' + ENV_M + ' m deste ponto o chão fica abaixo de ' + HIGH_M + ' m. ' : '') +
        (g.out > 20 ? 'Sai do terreno baixo aos ' + tens(g.out) + '. ' : '') + 'Chega a um chão ' + metres(g.end.h) + ' acima da linha de drenagem' +
        (g.climb > 0 ? ', ' + g.climb + ' m mais alto que o ponto de partida.' : '.');
      by = via(g);
      if (res.fast) avoid.push('O caminho mais curto até chão alto (' + tens(res.fast.dist) + ') ' + obstacle(res.fast) + '.');
    } else if (res.fast) {
      var f = res.fast;
      big = f.cross ? 'Todo caminho até chão alto passa sobre água' : 'Todo caminho até chão alto passa por passagem subterrânea';
      line = 'O mais curto tem ' + tens(f.dist) + ', ' + f.min + ' min a pé, e ' + obstacle(f) + '.';
      by = via(f);
    } else {
      big = 'Sem caminho até chão alto'; line = 'As ruas mapeadas em volta daqui não levam a um chão alto.';
    }
    $('outBig').textContent = big; $('outLine').textContent = line;
    if (tell) { tell = false; $('say').textContent = big + '. ' + line; }   // read out after the spot was moved
    // the walk as a list: where it starts, each street in order, where it ends
    var shown = res.go || (by ? res.fast : null), way = $('way');
    way.hidden = !shown; way.className = 'way' + (shown && !res.go ? ' cross' : ''); way.textContent = '';
    if (shown) {
      var item = function (t, cls, strong) {
        var li = document.createElement('li'); if (cls) li.className = cls;
        if (strong) { var s = document.createElement('b'); s.textContent = strong; li.appendChild(s); }
        li.appendChild(document.createTextNode(t)); way.appendChild(li);
      };
      item('Ponto de partida');
      by.forEach(function (n) { item(n); });
      item(', ' + tens(shown.dist) + ', ' + shown.min + ' min a pé', 'end', 'Chão alto');
    }
    if (res.marks.length) {
      avoid.push(res.marks.length + (res.marks.length === 1 ? ' trecho de rua que passa' : ' trechos de rua que passam') + ' sobre ' +
        overList(res.marks.map(function (m) { return m.over; })) + ' nos 500 m em volta, marcados com × no radar.');
    }
    if (res.share > 0) avoid.push('O terreno a menos de ' + D.low_m + ' m acima da linha de drenagem, de pontos maiores no radar.');
    $('avoid').hidden = !avoid.length;
    $('avoidList').innerHTML = avoid.map(function (t) { return '<li>' + t.replace(/</g, '&lt;') + '</li>'; }).join('');

    // Terreno
    var none = isNaN(h) || res.water;
    $('readGround').hidden = $('secGround').hidden = none;
    if (!none) {
      var nr = res.near, w = nr && nr.w;
      $('groundK').textContent = res.high ? 'Chão alto' : h < D.low_m ? 'Terreno baixo' : 'Terreno';
      $('groundNum').textContent = metres(h);
      $('groundWords').textContent = w === WATER ? 'acima da água mais próxima' : 'acima da linha de drenagem mais próxima';
      $('groundLine').textContent = !nr || nr.d > REACH ? '' :
        (w === WATER ? 'A água fica' : cap(overName(w)) + ' passa') +
        ' a ' + tens(nr.d) + ', a ' + dirWord(nr.x - spot.x, nr.y - spot.y) +
        (w === WATER ? '.' : w === DEM_LINE ? ', calculada do relevo.' : w.culvert ? ', em galeria fechada.' : ', a céu aberto.');
      $('groundShare').textContent = Math.round(res.share * 100) + '% do chão nos 500 m em volta fica a menos de ' + D.low_m + ' m acima da linha de drenagem.';
      $('shareFill').style.width = Math.round(res.share * 100) + '%';
      $('groundAlt').textContent = res.elev >= 1 ? 'Altitude do ponto: ' + Math.round(res.elev) + ' m.' : '';
      // the ruler runs from 0 to 14 m; a spot above that sits at its end
      var at = Math.max(0, Math.min(1, h / 14));
      $('gPin').style.left = (at * 100) + '%'; $('gPin').className = 'g-pin' + (at > .6 ? ' flip' : '');
      $('gPinText').textContent = 'o ponto, ' + metres(h);
    }
    $('keyWater').hidden = !res.wet; $('keyGo').hidden = !res.go; $('keyNo').hidden = !res.fast; $('keyX').hidden = !res.marks.length;
    plan();
  }

  /* ---------- the scope ----------
     The map is drawn as a radar scope: a round tube, a bezel of ticks with the compass on it, range rings at 250 and
     500 m, and the ground as dots. A dot's size and tone say how high that ground is above its drainage line: large
     and bright where it is lowest, small and pale on high ground. How bright the low bands get depends on the place
     (T.calm): where much of the ground is in the lowest band they are turned down, and the legend's swatches follow. Streets,
     waterways, the walk and its labels go on top. Teal is water. Amber is the instrument's own light: the beam and
     the walk it draws.

     Three layers keep a frame cheap: `handImg` (a soft glow under the dots, once per place), `base` (dots, streets
     and waterways, once per spot and size) and the frame itself (base, beam, rings, walk, labels). */
  var TAU = Math.PI * 2, PAPER = '250,248,244', BEAM = '255,184,107', DARK = 'rgba(14,12,10,';
  var handImg = null, base = document.createElement('canvas'), baseKey = '', serial = 0;
  var W = 0, H = 0, K = 1, DPR = 1, UP = 4, CX = 0, CY = 0, RS = 0;
  var M = { reveal: 1, walk: 1, beam: null, glow: 0, goal: 1, ping: 1 };   // what the frame being drawn shows
  function step(a, b, v) { var t = Math.max(0, Math.min(1, (v - a) / (b - a))); return t * t * (3 - 2 * t); }
  function rgba(c, a) { return 'rgba(' + c + ',' + Math.max(0, Math.min(1, a)).toFixed(3) + ')'; }
  function mix(a, b, t) { return 'rgb(' + a.map(function (v, i) { return Math.round(v + (b[i] - v) * t); }).join() + ')'; }
  // The three bands under 10 m: colour and dot radius (a share of the lattice pitch) at full gain and turned down.
  var BANDS = [{ c: [[143, 227, 234], [66, 166, 176]], r: [.39, .31] }, { c: [[63, 176, 186], [34, 112, 122]], r: [.27, .21] }, { c: [[35, 146, 156], [28, 94, 102]], r: [.17, .15] }];
  function bandCol(k) { return mix(BANDS[k].c[0], BANDS[k].c[1], T.calm); }
  function bandRad(k) { return BANDS[k].r[0] + (BANDS[k].r[1] - BANDS[k].r[0]) * T.calm; }
  function legend() {                                        // the swatches show the dots as this place draws them
    var st = $('legend').style;
    BANDS.forEach(function (b, k) { st.setProperty('--c' + k, bandCol(k)); st.setProperty('--r' + k, (bandRad(k) * 7).toFixed(2) + 'px'); });
  }
  // The glow under the dots, UP times finer than the grid: HAND is interpolated first and toned after, so it
  // follows smooth contours. Standing water is a flat dark teal.
  function paintHand() {
    var n = D.n, m = n * UP, s = D.side_m / m;
    handImg = document.createElement('canvas'); handImg.width = handImg.height = m;
    var c = handImg.getContext('2d'), im = c.createImageData(m, m), wet = D.water ? shore() : null;
    for (var i = 0; i < m; i++) for (var j = 0; j < m; j++) {
      var x = (j + .5) * s - D.side_m / 2, y = D.side_m / 2 - (i + .5) * s, o = (i * m + j) * 4;
      if (wet && sample(wet, x, y, false) >= .5) { im.data[o] = 14; im.data[o + 1] = 60; im.data[o + 2] = 70; im.data[o + 3] = 255; continue; }
      var v = hand(x, y), a = isNaN(v) ? 0 : (.30 - .12 * step(1.5, 2.5, v) - .11 * step(4.3, 5.7, v) - .07 * step(9, 11, v)) * (1 - .5 * T.calm);
      im.data[o] = 31; im.data[o + 1] = 138; im.data[o + 2] = 148; im.data[o + 3] = Math.round(a * 255);
    }
    c.putImageData(im, 0, 0);
  }
  // The water mask averaged twice over 3 x 3 cells: interpolated and cut at one half it gives a shore without steps.
  function shore() {
    var n = D.n, src = Float32Array.from(T.water, function (v) { return v ? 1 : 0; }), out = src;
    for (var pass = 0; pass < 2; pass++) {
      out = new Float32Array(n * n);
      for (var i = 0; i < n; i++) for (var j = 0; j < n; j++) {
        var sum = 0, cnt = 0;
        for (var a = Math.max(0, i - 1); a <= Math.min(n - 1, i + 1); a++) for (var b = Math.max(0, j - 1); b <= Math.min(n - 1, j + 1); b++) { sum += src[a * n + b]; cnt++; }
        out[i * n + j] = sum / cnt;
      }
      src = out;
    }
    return out;
  }
  function px(x, y) { var c = spot || { x: 0, y: 0 }; return [CX + (x - c.x) * K, CY - (y - c.y) * K]; }
  // The canvas bitmap always matches its box on the page. paint() checks before every frame, and a ResizeObserver
  // repaints when the layout changes the box (the panel opening, a phone turning). The scope is the largest circle
  // that leaves room for the bezel; its radius is VIEW metres.
  function fit() {
    var r = cv.getBoundingClientRect(), dpr = Math.min(window.devicePixelRatio || 1, 2);
    if (r.width === W && r.height === H && dpr === DPR && cv.width) return;
    W = r.width; H = r.height; DPR = dpr; cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
    CX = W / 2; CY = H / 2; RS = Math.max(40, Math.min(W, H) / 2 - (Math.min(W, H) < 520 ? 25 : 38)); K = RS / VIEW; baseKey = '';
  }
  function trace(c, pts) { c.beginPath(); pts.forEach(function (p, i) { var q = px(p.x != null ? p.x : p[0], p.y != null ? p.y : p[1]); if (i) c.lineTo(q[0], q[1]); else c.moveTo(q[0], q[1]); }); }

  // Dots, streets and waterways for the current spot, clipped to the tube.
  function buildBase() {
    var c = spot || { x: 0, y: 0 }, key = [serial, c.x, c.y, W, H, DPR].join();
    if (key === baseKey) return;
    baseKey = key; base.width = cv.width; base.height = cv.height;
    var b = base.getContext('2d'), a, i;
    b.setTransform(DPR, 0, 0, DPR, 0, 0); b.clearRect(0, 0, W, H);
    b.save(); b.beginPath(); b.arc(CX, CY, RS, 0, TAU); b.clip();
    a = px(-D.side_m / 2, D.side_m / 2);
    b.imageSmoothingEnabled = true; b.imageSmoothingQuality = 'high';
    b.drawImage(handImg, a[0], a[1], D.side_m * K, D.side_m * K);
    // the ground as dots on a triangular lattice fixed to the screen
    var pitch = Math.max(4.6, Math.min(7.5, RS / 60)), rowH = pitch * .866, rows = Math.ceil(RS / rowH), cols = Math.ceil(RS / pitch) + 1;
    var bands = [new Path2D(), new Path2D(), new Path2D(), new Path2D(), new Path2D()], wat = new Path2D();
    for (var r = -rows; r <= rows; r++) for (var q = -cols; q <= cols; q++) {
      var xx = q * pitch + (r & 1 ? pitch / 2 : 0), yy = r * rowH;
      if (xx * xx + yy * yy > (RS - 2) * (RS - 2)) continue;
      var wx = c.x + xx / K, wy = c.y - yy / K, X = CX + xx, Y = CY + yy;
      if (waterAt(wx, wy)) { wat.rect(X - pitch * .36, Y - .65, pitch * .72, 1.3); continue; }
      var v = hand(wx, wy), band, rad;
      if (isNaN(v)) continue;
      if (isHigh(wx, wy)) { band = 4; rad = pitch * .15; }
      else if (v >= 10) { band = 3; rad = pitch * .1; }
      else {                                                 // the radius eases from one band to the next, as the glow does
        band = v < 2 ? 0 : v < 5 ? 1 : 2;
        rad = pitch * (bandRad(2) + (bandRad(1) - bandRad(2)) * (1 - step(4.3, 5.7, v)) + (bandRad(0) - bandRad(1)) * (1 - step(1.5, 2.5, v)));
      }
      bands[band].moveTo(X + rad, Y); bands[band].arc(X, Y, rad, 0, TAU);
    }
    [bandCol(0), bandCol(1), bandCol(2), rgba(PAPER, .24), rgba(PAPER, .85)].forEach(function (col, k) { b.fillStyle = col; b.fill(bands[k]); });
    b.fillStyle = '#8FE3EA'; b.fill(wat);
    // streets: thin paper lines in a dark casing, so they cut clean channels through the dots
    b.lineCap = b.lineJoin = 'round';
    var thin = RS < 240 ? .8 : 1;
    [0, 1].forEach(function (pass) {
      D.streets.forEach(function (s) {
        var big = /^(primary|secondary|tertiary|trunk)/.test(s.kind), foot = /^(footway|path|steps|pedestrian|cycleway|track)$/.test(s.kind), w = (big ? 2.4 : foot ? .8 : 1.3) * thin;
        if (pass) { b.strokeStyle = rgba(PAPER, big ? .62 : foot ? .22 : .36); b.lineWidth = w; }
        else { if (foot) return; b.strokeStyle = DARK + '.7)'; b.lineWidth = w + 3; }
        trace(b, s.pts); b.stroke();
      });
    });
    // drainage: mapped waterways, and the DEM line where nothing is mapped and the relief shows a valley
    D.waterways.forEach(function (w) {
      trace(b, w.pts); b.setLineDash([]); b.strokeStyle = DARK + '.8)'; b.lineWidth = 5; b.stroke();
      b.setLineDash(w.culvert ? [7, 5] : []); b.strokeStyle = '#8FE3EA'; b.lineWidth = 2.2; b.stroke();
    });
    b.setLineDash([2, 5]); b.lineWidth = 1.6; b.strokeStyle = '#8FE3EA';
    D.drains.forEach(function (s) { if (!s[4] && s[5]) { trace(b, [[s[0], s[1]], [s[2], s[3]]]); b.stroke(); } });
    b.setLineDash([]);
    // Near its edge the data fades out. The edge is on screen only while the place around a moved spot is being
    // read; otherwise it lies at least REACH metres from the spot, beyond the tube.
    var e0 = px(-D.side_m / 2, D.side_m / 2), e1 = px(D.side_m / 2, -D.side_m / 2), fe = 150 * K, far = 4 * RS;
    b.globalCompositeOperation = 'destination-out';
    [[e0[0], 1, 0], [e1[0], -1, 0], [e0[1], 0, 1], [e1[1], 0, -1]].forEach(function (s) {   // west, east, north, south
      var at = s[0], g = s[1] ? b.createLinearGradient(at + s[1] * fe, 0, at, 0) : b.createLinearGradient(0, at + s[2] * fe, 0, at);
      g.addColorStop(0, 'rgba(0,0,0,0)'); g.addColorStop(1, 'rgba(0,0,0,1)'); b.fillStyle = g;
      if (s[1]) b.fillRect(s[1] > 0 ? at - far : at - fe, -far, far + fe, 2 * far + H); else b.fillRect(-far, s[2] > 0 ? at - far : at - fe, 2 * far + W, far + fe);
    });
    b.globalCompositeOperation = 'source-over';
    b.restore();
  }

  // Text on the scope. A label sits on a dark plate, takes the first free place around its anchor that lies inside
  // the tube, and is left out when there is none.
  var boxes = [];
  function hit(x0, y0, x1, y1) {
    for (var i = 0; i < boxes.length; i++) { var o = boxes[i]; if (x0 < o[2] && x1 > o[0] && y0 < o[3] && y1 > o[1]) return true; }
    return false;
  }
  function inTube(x, y) { return (x - CX) * (x - CX) + (y - CY) * (y - CY) <= (RS - 3) * (RS - 3); }
  function label(lines, ax, ay, gap, alpha) {                // lines: [[text, font, colour]]
    var w = 0, lh = 15, h = lines.length * lh, px0 = 6, py0 = 3, i, best = null;
    lines.forEach(function (l) { ctx.font = l[1]; w = Math.max(w, ctx.measureText(l[0]).width); });
    var spots = [];
    [gap, gap + 9, gap + 20, gap + 34, gap + 50].forEach(function (g) {
      var d = g * .7;
      spots.push([ax + g, ay - h / 2, 'left'], [ax - g - w, ay - h / 2, 'right'], [ax - w / 2, ay + g, 'center'], [ax - w / 2, ay - g - h, 'center'],
        [ax + d, ay - d - h, 'left'], [ax + d, ay + d, 'left'], [ax - d - w, ay - d - h, 'right'], [ax - d - w, ay + d, 'right']);
    });
    for (i = 0; i < spots.length && !best; i++) {
      var x0 = spots[i][0] - px0, y0 = spots[i][1] - py0, x1 = spots[i][0] + w + px0, y1 = spots[i][1] + h + py0;
      if (inTube(x0, y0) && inTube(x1, y0) && inTube(x0, y1) && inTube(x1, y1) && !hit(x0, y0, x1, y1)) best = spots[i];
    }
    if (!best) return false;
    boxes.push([best[0] - px0, best[1] - py0, best[0] + w + px0, best[1] + h + py0]);
    ctx.save(); ctx.globalAlpha = alpha == null ? 1 : alpha; ctx.textBaseline = 'middle'; ctx.textAlign = best[2];
    ctx.fillStyle = DARK + '.86)'; ctx.beginPath();
    if (ctx.roundRect) ctx.roundRect(best[0] - px0, best[1] - py0, w + 2 * px0, h + 2 * py0, 5); else ctx.rect(best[0] - px0, best[1] - py0, w + 2 * px0, h + 2 * py0);
    ctx.fill();
    var tx = best[2] === 'left' ? best[0] : best[2] === 'right' ? best[0] + w : best[0] + w / 2;
    lines.forEach(function (l, k) { ctx.font = l[1]; ctx.fillStyle = l[2]; ctx.fillText(l[0], tx, best[1] + lh * (k + .5) + .5); });
    ctx.restore();
    return true;
  }
  var F = '11.5px Figtree, system-ui, sans-serif';
  // The point a share f of the way along a line of screen points.
  function along(pts, f) {
    var tot = 0, k, acc = 0, sg = 0;
    for (k = 1; k < pts.length; k++) tot += Math.hypot(pts[k][0] - pts[k - 1][0], pts[k][1] - pts[k - 1][1]);
    for (k = 1; k < pts.length; k++) { sg = Math.hypot(pts[k][0] - pts[k - 1][0], pts[k][1] - pts[k - 1][1]); if (acc + sg >= tot * f) break; acc += sg; }
    k = Math.min(k, pts.length - 1);
    var t = sg ? (tot * f - acc) / sg : 0;
    return { x: pts[k - 1][0] + (pts[k][0] - pts[k - 1][0]) * t, y: pts[k - 1][1] + (pts[k][1] - pts[k - 1][1]) * t, len: tot };
  }
  // Where a walk's end is marked: at the end itself, or, when that lies beyond the tube, on the bezel where the
  // walk leaves the tube for the last time ({out: true, th: the angle there}).
  function endMark(r) {
    var e = px(r.end.x, r.end.y), i;
    if (Math.hypot(e[0] - CX, e[1] - CY) <= RS - 4) return { x: e[0], y: e[1], out: false };
    for (i = r.pts.length - 1; i > 0; i--) {
      var a = px(r.pts[i - 1].x, r.pts[i - 1].y), b = px(r.pts[i].x, r.pts[i].y), fx = a[0] - CX, fy = a[1] - CY;
      if (fx * fx + fy * fy >= RS * RS) continue;
      var dx = b[0] - a[0], dy = b[1] - a[1], A = dx * dx + dy * dy, B = 2 * (fx * dx + fy * dy), C = fx * fx + fy * fy - RS * RS;
      var t = A ? Math.max(0, Math.min(1, (-B + Math.sqrt(Math.max(0, B * B - 4 * A * C))) / (2 * A))) : 0;
      e = [a[0] + dx * t, a[1] + dy * t]; break;
    }
    var th = Math.atan2(e[1] - CY, e[0] - CX);
    return { x: CX + Math.cos(th) * RS, y: CY + Math.sin(th) * RS, out: true, th: th };
  }

  function paint() {
    fit();
    if (!W || !H) return;
    var scr = app.getAttribute('data-screen'), on = scr === 'result', data = D && scr !== 'loading', i, g, a, q;
    ctx.setTransform(DPR, 0, 0, DPR, 0, 0); ctx.clearRect(0, 0, W, H);
    ctx.lineCap = ctx.lineJoin = 'round'; ctx.setLineDash([]);
    // the tube
    g = ctx.createRadialGradient(CX, CY, 0, CX, CY, RS); g.addColorStop(0, '#1B1814'); g.addColorStop(1, '#13110E');
    ctx.fillStyle = g; ctx.beginPath(); ctx.arc(CX, CY, RS, 0, TAU); ctx.fill();
    if (data) {
      buildBase();
      ctx.save();
      if (M.reveal < 1) { ctx.beginPath(); ctx.moveTo(CX, CY); ctx.arc(CX, CY, RS + 2, -Math.PI / 2, -Math.PI / 2 + TAU * M.reveal); ctx.closePath(); ctx.clip(); }
      if (busy) ctx.globalAlpha = .45;
      ctx.drawImage(base, 0, 0, W, H);
      ctx.restore();
    }
    // the beam: a soft trail behind a bright leading edge
    if (M.beam != null && M.glow > 0) {
      var ca = M.beam - Math.PI / 2;
      ctx.save(); ctx.beginPath(); ctx.arc(CX, CY, RS, 0, TAU); ctx.clip();
      if (ctx.createConicGradient) {
        g = ctx.createConicGradient(ca, CX, CY);
        g.addColorStop(0, rgba(BEAM, 0)); g.addColorStop(.72, rgba(BEAM, 0)); g.addColorStop(.9, rgba(BEAM, .08 * M.glow)); g.addColorStop(1, rgba(BEAM, .34 * M.glow));
        ctx.globalCompositeOperation = 'lighter'; ctx.fillStyle = g; ctx.fillRect(CX - RS, CY - RS, RS * 2, RS * 2); ctx.globalCompositeOperation = 'source-over';
      }
      ctx.globalAlpha = M.glow; ctx.strokeStyle = 'rgb(255,238,214)'; ctx.lineWidth = 2; ctx.shadowColor = 'rgb(' + BEAM + ')'; ctx.shadowBlur = 14;
      ctx.beginPath(); ctx.moveTo(CX, CY); ctx.lineTo(CX + Math.cos(ca) * RS, CY + Math.sin(ca) * RS); ctx.stroke(); ctx.stroke();
      ctx.restore();
    }
    // range rings, named on the ring itself; the 500 m ring is the one the panel's numbers refer to
    boxes = [[CX - 13, CY - 13, CX + 13, CY + 13]];           // what a label must keep clear of: the spot, then more
    ctx.font = '600 ' + F; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    [250, 500].forEach(function (m) {
      var r = m * K, th = 28 * DEG, tx = CX + Math.sin(th) * r, ty = CY - Math.cos(th) * r, half = ctx.measureText(m + ' m').width / 2 + 5, gapA = half / r;
      boxes.push([tx - half, ty - half * .6, tx + half, ty + half * .6]);
      ctx.beginPath(); ctx.arc(CX, CY, r, th - Math.PI / 2 + gapA, th - Math.PI / 2 - gapA + TAU);
      ctx.strokeStyle = DARK + '.45)'; ctx.lineWidth = 3; ctx.stroke();
      ctx.strokeStyle = rgba(PAPER, m === RING ? .75 : .34); ctx.lineWidth = 1; ctx.setLineDash(m === RING ? [2, 4] : []); ctx.stroke(); ctx.setLineDash([]);
      ctx.save(); ctx.translate(tx, ty); ctx.rotate(th); ctx.lineWidth = 4; ctx.strokeStyle = DARK + '.85)'; ctx.strokeText(m + ' m', 0, .5); ctx.fillStyle = rgba(PAPER, m === RING ? .95 : .75); ctx.fillText(m + ' m', 0, .5); ctx.restore();
    });
    // the bezel: a tick every 5 degrees, the compass on it
    ctx.strokeStyle = rgba(PAPER, .7); ctx.lineWidth = 1; ctx.beginPath(); ctx.arc(CX, CY, RS, 0, TAU); ctx.stroke();
    for (i = 0; i < 72; i++) {
      var th2 = i * 5 * DEG, sx = Math.sin(th2), sy = -Math.cos(th2), len = i % 18 === 0 ? 0 : i % 9 === 0 ? 11 : i % 3 === 0 ? 8 : 5;
      if (!len) continue;
      ctx.strokeStyle = rgba(PAPER, i % 9 === 0 ? .9 : i % 3 === 0 ? .62 : .4);
      ctx.beginPath(); ctx.moveTo(CX + sx * (RS + 3), CY + sy * (RS + 3)); ctx.lineTo(CX + sx * (RS + 3 + len), CY + sy * (RS + 3 + len)); ctx.stroke();
    }
    ctx.font = '700 12px Figtree, system-ui, sans-serif'; ctx.fillStyle = rgba(PAPER, .92);
    ['N', 'L', 'S', 'O'].forEach(function (t, k) { var th3 = k * 90 * DEG; ctx.fillText(t, CX + Math.sin(th3) * (RS + 13), CY - Math.cos(th3) * (RS + 13) + .5); });
    if (ring) { ctx.strokeStyle = '#FAF8F4'; ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(CX, CY, RS + 4, 0, TAU); ctx.stroke(); }   // keyboard focus
    if (!on) return;

    if (res && !busy && M.reveal >= 1) {
      ctx.save(); ctx.beginPath(); ctx.arc(CX, CY, RS, 0, TAU); ctx.clip();
      // streets over water
      res.marks.forEach(function (m) {
        var p = px(m.x, m.y), s = 4.5;
        boxes.push([p[0] - 7, p[1] - 7, p[0] + 7, p[1] + 7]);
        ctx.beginPath(); ctx.moveTo(p[0] - s, p[1] - s); ctx.lineTo(p[0] + s, p[1] + s); ctx.moveTo(p[0] + s, p[1] - s); ctx.lineTo(p[0] - s, p[1] + s);
        ctx.strokeStyle = '#0E0C0A'; ctx.lineWidth = 5; ctx.stroke(); ctx.strokeStyle = '#FAF8F4'; ctx.lineWidth = 2; ctx.stroke();
      });
      // the walk to avoid, dashed; then the walk to take, drawn from the spot to its end
      if (res.fast) {
        trace(ctx, res.fast.pts); ctx.strokeStyle = DARK + '.8)'; ctx.lineWidth = 6; ctx.stroke();
        ctx.strokeStyle = rgba(PAPER, .9); ctx.lineWidth = 2; ctx.setLineDash([3, 6]); ctx.stroke(); ctx.setLineDash([]);
        res.fast.pts.forEach(function (p, k) { if (k % 2) return; var s = px(p.x, p.y); boxes.push([s[0] - 4, s[1] - 4, s[0] + 4, s[1] + 4]); });
      }
      if (res.go) {
        var len2 = 0, prev = null;
        res.go.pts.forEach(function (p) { var s = px(p.x, p.y); if (prev) len2 += Math.hypot(s[0] - prev[0], s[1] - prev[1]); prev = s; boxes.push([s[0] - 5, s[1] - 5, s[0] + 5, s[1] + 5]); });
        trace(ctx, res.go.pts); ctx.setLineDash([len2 * M.walk, len2 + 20]);
        ctx.strokeStyle = DARK + '.9)'; ctx.lineWidth = 9; ctx.stroke();
        ctx.save(); ctx.shadowColor = rgba(BEAM, .7); ctx.shadowBlur = 12; ctx.strokeStyle = 'rgb(' + BEAM + ')'; ctx.lineWidth = 4; ctx.stroke(); ctx.restore();
        ctx.setLineDash([]);
      }
      ctx.restore();
      // Where each walk ends: a disc at the end, or an arrow on the bezel where the walk leaves the tube.
      var end = function (r, go) {
        var e = endMark(r), near = Math.hypot(e.x - CX, e.y - CY) < 44, rad = go ? (near ? 6.5 : 9) : 5;   // a short walk keeps some line between its two ends
        boxes.push([e.x - rad - 3, e.y - rad - 3, e.x + rad + 3, e.y + rad + 3]);
        if (go && M.goal < 1 && M.goal > 0) { ctx.strokeStyle = rgba(BEAM, 1 - M.goal); ctx.lineWidth = 1.5; ctx.beginPath(); ctx.arc(e.x, e.y, rad + 26 * M.goal, 0, TAU); ctx.stroke(); }
        if (go && M.walk < 1) return e;
        ctx.fillStyle = go ? 'rgb(' + BEAM + ')' : '#14110E'; ctx.strokeStyle = go ? '#16130F' : '#FAF8F4'; ctx.lineWidth = 2;
        if (e.out) {
          var s = go ? 1 : .7;
          ctx.save(); ctx.translate(e.x, e.y); ctx.rotate(e.th);
          ctx.beginPath(); ctx.moveTo(15 * s, 0); ctx.lineTo(-5 * s, -9 * s); ctx.lineTo(-1 * s, 0); ctx.lineTo(-5 * s, 9 * s); ctx.closePath(); ctx.fill(); ctx.stroke();
          ctx.restore();
          return e;
        }
        ctx.beginPath(); ctx.arc(e.x, e.y, rad, 0, TAU); ctx.fill(); ctx.stroke();
        if (go) { var c = rad / 9; ctx.strokeStyle = '#16130F'; ctx.lineWidth = 2.2 * c; ctx.beginPath(); ctx.moveTo(e.x - 4 * c, e.y + 2 * c); ctx.lineTo(e.x, e.y - 3 * c); ctx.lineTo(e.x + 4 * c, e.y + 2 * c); ctx.stroke(); }
        return e;
      };
      if (res.fast) q = end(res.fast, false);
      if (res.go) q = end(res.go, true);
      if (M.walk >= 1) {
        var fade = Math.min(1, M.goal * 2), shown = res.go || res.fast;
        if (shown) {
          label([['Chão alto', '700 13px Figtree, system-ui, sans-serif', res.go ? 'rgb(' + BEAM + ')' : '#FAF8F4'],
            [tens(shown.dist) + ', ' + shown.min + ' min', '600 ' + F, '#FAF8F4']],
            q.out ? q.x - Math.cos(q.th) * 30 : q.x, q.out ? q.y - Math.sin(q.th) * 30 : q.y, q.out ? 8 : 15, fade);   // beside the arrow, inside the tube
        }
        if (res.go) {
          // the streets of the walk, each named once: at the middle of its stretch, or a little to either side
          var seen = {};
          res.go.runs.forEach(function (u) {
            if (seen[u.name] || res.go.names.indexOf(u.name) < 0 || res.go.names.indexOf(u.name) > 3) return;
            var pts = res.go.pts.slice(u.i0, u.i1 + 2).map(function (p) { return px(p.x, p.y); });
            if (along(pts, .5).len < 28) return;
            var name = u.name.replace(/^Rua /, 'R. ').replace(/^Avenida /, 'Av. ').replace(/^Travessa /, 'Tv. ').replace(/^Praça /, 'Pç. ');
            [.5, .3, .7].some(function (f) {
              var m = along(pts, f);
              if (Math.hypot(m.x - CX, m.y - CY) > RS - 6) return false;
              if (label([[name, '500 ' + F, rgba(PAPER, .95)]], m.x, m.y, 9, fade)) seen[u.name] = 1;
              return seen[u.name];
            });
          });
        }
        // the nearest named waterway, once
        var w = res.near && res.near.w;
        if (w && w.name && Math.hypot(res.near.x - spot.x, res.near.y - spot.y) * K < RS - 10) { a = px(res.near.x, res.near.y); label([[w.name, '600 ' + F, '#8FE3EA']], a[0], a[1], 9, fade); }
      }
    }
    // the spot
    if (M.ping < 1) { ctx.strokeStyle = rgba(PAPER, 1 - M.ping); ctx.lineWidth = 1.5; ctx.beginPath(); ctx.arc(CX, CY, 10 + 30 * M.ping, 0, TAU); ctx.stroke(); }
    ctx.beginPath(); ctx.arc(CX, CY, 10, 0, TAU); ctx.fillStyle = '#FAF8F4'; ctx.fill();
    ctx.beginPath(); ctx.arc(CX, CY, 7.5, 0, TAU); ctx.fillStyle = '#16130F'; ctx.fill();
    ctx.beginPath(); ctx.arc(CX, CY, 4.5, 0, TAU); ctx.fillStyle = '#FAF8F4'; ctx.fill();
  }

  /* ---------- motion ----------
     One loop, running only while something moves:
       'idle'  the beam turns (entry, loading, a new place being read after the spot moved);
       'open'  a new reading: the beam goes round once and uncovers the ground, then the walk draws itself from
               the spot to high ground and its end lights up;
       'move'  the spot was moved inside what was already read: only the walk draws.
     With reduced motion, or ?still=1, every state is drawn once, settled. ?still=0.4 freezes 'open' at that
     fraction of its length, for looking at a frame. */
  var STILL = new URLSearchParams(location.search).get('still'), calm = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : { matches: false };
  var motion = null, raf = 0, next = '', SWEEP = 1500, DRAW = 900, PING = 600, TURN = 4200;
  function ease(t) { t = Math.max(0, Math.min(1, t)); return 1 - Math.pow(1 - t, 3); }
  function settle() { M.reveal = 1; M.walk = 1; M.beam = null; M.glow = 0; M.goal = 1; M.ping = 1; }
  function timeline(kind, t) {                               // sets M for time t; true when the motion is over
    settle();
    if (kind === 'idle') { M.beam = (t % TURN) / TURN * TAU; M.glow = 1; return false; }
    if (kind === 'move') { M.walk = ease(t / 500); M.ping = Math.min(1, t / 500); M.goal = Math.max(0, Math.min(1, (t - 500) / PING)); return t >= 500 + PING; }
    M.reveal = Math.min(1, t / SWEEP); M.beam = t / SWEEP * TAU; M.glow = t < SWEEP ? 1 : Math.max(0, 1 - (t - SWEEP) / 350);
    M.walk = ease((t - SWEEP - 100) / DRAW); M.goal = Math.max(0, Math.min(1, (t - SWEEP - 100 - DRAW) / PING));
    return t >= SWEEP + 100 + DRAW + PING;
  }
  function tick(now) {
    raf = 0;
    if (!motion) return;
    if (motion.t0 == null) motion.t0 = now;
    var over = timeline(motion.kind, now - motion.t0);
    if (over) { motion = null; settle(); }
    paint();
    if (motion) raf = requestAnimationFrame(tick);
  }
  function play(kind) {
    if (raf) cancelAnimationFrame(raf);
    raf = 0; motion = null; settle();
    if (kind && (STILL != null || calm.matches)) {
      if (kind === 'idle') { M.beam = TAU * .14; M.glow = 1; }
      else if (kind === 'open' && STILL != null && +STILL > 0 && +STILL < 1) timeline('open', +STILL * (SWEEP + 100 + DRAW + PING));
    } else if (kind) { motion = { kind: kind, t0: null }; raf = requestAnimationFrame(tick); }
    paint();
  }
  // After the panel is written: the motion that fits what just happened.
  function plan() { var k = next; next = ''; play(busy ? 'idle' : k); }

  /* ---------- rain: Open-Meteo, asked from the browser with a point rounded to two decimals ----------
     `precipitation` at time T is the total of the hour that ends at T, so the next 48 hours are p[i0+1 .. i0+48]
     where t[i0] is the start of the current hour. Times are wall-clock strings in the place's own zone. */
  function rain(lat, lon) {
    var my = ++rainReq, la = Math.round(lat * 100) / 100, lo = Math.round(lon * 100) / 100;
    var url = 'https://api.open-meteo.com/v1/forecast?latitude=' + la + '&longitude=' + lo + '&hourly=precipitation&past_days=3&forecast_days=3&timezone=auto';
    ['rainLine', 'rainBand', 'rainSrc', 'rainWords', 'plot', 'axis', 'plotTop'].forEach(function (id) { $(id).textContent = ''; });
    $('rainNum').textContent = '…'; $('chart').hidden = true;
    function ok(v) { return typeof v === 'number' && isFinite(v); }
    function mm(v) { return comma(v, v < 9.95 ? 1 : 0) + ' mm'; }
    function wall(s) { return { dow: new Date(Date.UTC(+s.slice(0, 4), +s.slice(5, 7) - 1, +s.slice(8, 10))).getUTCDay(), h: +s.slice(11, 13) }; }
    fetch(url).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }).then(function (d) {
      if (my !== rainReq) return;
      var t = d.hourly.time, p = d.hourly.precipitation, local = new Date(Date.now() + d.utc_offset_seconds * 1000).toISOString();
      var i0 = t.indexOf(local.slice(0, 13) + ':00'); if (i0 < 0) throw new Error('hour');
      var next = p.slice(i0 + 1, i0 + 49), past = i0 + 1 >= 72 ? p.slice(i0 - 71, i0 + 1) : [], valid = next.filter(ok);
      if (!valid.length) throw new Error('empty');
      var peak = Math.max.apply(null, valid), pi = next.indexOf(peak), a = wall(t[i0 + pi]), b = wall(t[i0 + pi + 1]);
      var day = next.slice(0, 24).filter(ok).reduce(function (s, v) { return s + v; }, 0);
      $('rainNum').textContent = mm(peak);
      $('rainWords').textContent = peak > 0 ? 'na hora mais forte, ' + DAYS[a.dow] + ' das ' + a.h + ' às ' + b.h + ' h' : 'Nenhuma chuva prevista';
      $('rainLine').textContent = mm(day) + ' somados nas próximas 24 horas' +
        (past.length === 72 && past.every(ok) ? ' e ' + mm(past.reduce(function (s, v) { return s + v; }, 0)) + ' nas 72 horas anteriores, pela previsão arquivada.' : '.');
      $('rainBand').textContent = peak >= 60 ? 'A hora mais forte está na faixa do aviso vermelho do INMET (acima de 60 mm/h).'
        : peak >= 30 ? 'A hora mais forte está na faixa do aviso laranja do INMET (30 a 60 mm/h).'
        : peak >= 20 ? 'A hora mais forte está na faixa do aviso amarelo do INMET (20 a 30 mm/h).'
        : 'O aviso amarelo de chuvas intensas do INMET começa em 20 mm/h.';
      var top = Math.max(10, Math.ceil(peak * 1.2 / 5) * 5), plot = $('plot'), axis = $('axis');
      $('chart').hidden = false; $('plotTop').textContent = top + ' mm por hora';
      next.forEach(function (v, k) {
        var s = wall(t[i0 + k]), bar = document.createElement('div'), fill = document.createElement('i'), pct = ok(v) ? v / top * 100 : 0;
        bar.className = 'b' + (s.h === 0 && k ? ' day' : '') + (peak > 0 && k === pi ? ' peak' + (k > 40 ? ' right' : '') : ''); fill.style.height = pct + '%';
        bar.title = DAYS[s.dow] + ', ' + s.h + ' h: ' + (ok(v) ? mm(v) : 'sem dado'); bar.appendChild(fill);
        if (peak > 0 && k === pi) { var tag = document.createElement('span'); tag.textContent = mm(v); tag.style.bottom = pct + '%'; bar.appendChild(tag); }
        plot.appendChild(bar);
        var lab = document.createElement('span'); if (s.h === 0 && k) { lab.textContent = DAYS[s.dow]; lab.className = 'day'; } else if (k === 0) lab.textContent = 'agora'; else if (s.h === 12 && k > 5) lab.textContent = '12 h'; axis.appendChild(lab);
      });
      [20, 30, 60].forEach(function (v) { if (v <= top) { var l = document.createElement('div'); l.className = 'ref'; l.style.bottom = (v / top * 100) + '%'; l.innerHTML = '<span>' + v + ' mm/h</span>'; plot.appendChild(l); } });
      $('rainSrc').textContent = 'Open-Meteo, lido às ' + local.slice(11, 16) + '. Barras em mm por hora, escala até ' + top + ' mm. A previsão vale para uma célula de modelo de vários quilômetros.';
    }).catch(function () {
      if (my !== rainReq) return;
      $('rainNum').textContent = ''; $('rainWords').textContent = 'Sem previsão agora'; $('rainLine').textContent = 'O Open-Meteo não respondeu.';
    });
  }

  /* ---------- loading a place ---------- */
  function scale() { return { kx: Math.cos(D.center.lat * DEG) * R_EARTH * DEG, ky: R_EARTH * DEG }; }
  function latLon(p) { var k = scale(); return { lat: D.center.lat + p.y / k.ky, lon: D.center.lon + p.x / k.kx }; }
  // The data must reach REACH metres around the spot on every side: room for the ring, the fade beyond it and a walk.
  function covered(p) { return Math.max(Math.abs(p.x), Math.abs(p.y)) <= D.side_m / 2 - REACH; }
  function use(data) { D = data; res = null; serial++; T = terrain(); paintHand(); legend(); G = buildGraph(); }
  function show(data, lat, lon, moved) {                    // lat, lon: the exact spot, or null for the example's own
    use(data);
    var k = scale();
    if (lat == null) {
      // the example opens at the low street point farthest from high ground, within 180 m of the centre
      var best = null, highs = G.nodes.filter(function (n) { return n.hi; });
      G.nodes.forEach(function (n) {
        if (!(n.h < 2) || Math.hypot(n.x, n.y) > 180) return;
        var d = Infinity; for (var i = 0; i < highs.length; i += 3) d = Math.min(d, Math.hypot(highs[i].x - n.x, highs[i].y - n.y));
        if (!best || d > best.d) best = { d: d, n: n };
      });
      spot = best ? { x: best.n.x, y: best.n.y } : { x: 0, y: 0 };
    } else spot = { x: (lon - D.center.lon) * k.kx, y: (lat - D.center.lat) * k.ky, moved: !!moved };
    setBusy(false);
    stage('saida');
    next = 'open'; setScreen('result'); render();
    var ll = latLon(spot), key = ll.lat.toFixed(2) + ',' + ll.lon.toFixed(2);
    if (key !== rainKey) { rainKey = key; rain(ll.lat, ll.lon); }
    if (!moved) { $('s-result').scrollTop = 0; window.scrollTo(0, 0); $('outBig').focus({ preventScroll: true }); }   // a screen reader starts at the verdict
  }
  function stage(k) {
    var seen = false;
    [].forEach.call($('stages').children, function (li) {
      var me = li.getAttribute('data-k') === k; if (me) seen = true;
      li.className = me ? 'on' : seen ? '' : 'done';
    });
  }
  // Ask the server for the place around a point. `back` is set when the spot was moved on the map: the map stays
  // on screen while the new place is read, and the spot goes back to `back` if it cannot be.
  function load(lat, lon, back) {
    var my = ++req, la = lat.toFixed(3), lo = lon.toFixed(3);   // the server only ever sees this rounded point
    if (back) { setBusy(true, 'Lendo o lugar em volta do novo ponto…'); play('idle'); } else { screen('loading'); stage('ruas'); $('h-loading').focus({ preventScroll: true }); }
    (function poll() {
      fetch(API + '/flood?lat=' + la + '&lon=' + lo).then(function (r) { return r.json().then(function (j) { return { code: r.status, j: j }; }); }).then(function (r) {
        if (my !== req) return;
        if (r.code === 200) return show(r.j, lat, lon, !!back);
        if (r.code === 202) { if (r.j.stage === 'relevo') stage('relevo'); return setTimeout(poll, 1500); }
        fail(r.j.message || 'Não deu para ler este lugar agora.', back);
      }).catch(function () { if (my === req) fail(back ? 'O servidor do Radar não respondeu.' : 'O servidor do Radar não respondeu. Veja o exemplo enquanto isso.', back); });
    })();
  }
  var noteTimer = null;
  function setBusy(on, text) {
    busy = !!on; clearTimeout(noteTimer);
    app.classList.toggle('busy', busy); $('s-result').setAttribute('aria-busy', busy ? 'true' : 'false');
    $('busy').hidden = !on; if (text) $('busy').textContent = text;
  }
  function fail(msg, back) {
    if (back) {                                             // the map stays as it was, with a word about why
      spot = back; setBusy(false); render();
      $('busy').textContent = msg; $('busy').hidden = false; noteTimer = setTimeout(function () { $('busy').hidden = true; }, 6000);
      return;
    }
    screen('entry'); $('entryMsg').textContent = msg; $('useLoc').disabled = false; $('useLoc').focus({ preventScroll: true });
  }

  /* ---------- entry ---------- */
  $('useLoc').addEventListener('click', function () {
    if (!navigator.geolocation) return fail('Este navegador não informa a localização. Digite um endereço.');
    var b = this, my = ++req; b.disabled = true; $('entryMsg').textContent = 'Pedindo a localização…';
    // an answer that comes after the person went on to something else (the example, an address) is dropped
    navigator.geolocation.getCurrentPosition(function (p) { b.disabled = false; if (my !== req) return; $('entryMsg').textContent = ''; load(p.coords.latitude, p.coords.longitude); },
      function () { b.disabled = false; if (my === req) fail('Não deu para obter a localização. Digite um endereço.'); }, { enableHighAccuracy: true, timeout: 15000 });
  });
  $('tryExample').addEventListener('click', function () { ++req; show(window.FLOOD_EXAMPLE, null, null); });
  $('again').addEventListener('click', function () { ++req; $('entryMsg').textContent = ''; preview(); screen('entry'); window.scrollTo(0, 0); $('useLoc').focus({ preventScroll: true }); });

  // The address field is a combobox: arrows walk the suggestions, Enter takes the marked one (or the first).
  var addr = $('addr'), list = $('addrList'), typing = null, found = [], sel = -1, asked = 0;
  function mark(i) {
    sel = i;
    [].forEach.call(list.children, function (li, k) { li.setAttribute('aria-selected', k === i ? 'true' : 'false'); });
    if (i >= 0) { addr.setAttribute('aria-activedescendant', 'addr-' + i); list.children[i].scrollIntoView({ block: 'nearest' }); } else addr.removeAttribute('aria-activedescendant');
  }
  function openList(on) { list.hidden = !on; addr.setAttribute('aria-expanded', on ? 'true' : 'false'); if (!on) mark(-1); }
  function pick(i) { var r = found[i]; if (!r) return; openList(false); addr.value = r.main; found = []; load(r.lat, r.lon); }
  function search(q, first) {                                // first: take the first result as soon as it comes
    var my = ++asked;
    fetch(API + '/suggest?q=' + encodeURIComponent(q)).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }).then(function (j) {
      if (my !== asked || app.getAttribute('data-screen') !== 'entry') return;
      found = j.results || [];
      list.innerHTML = found.map(function (r, i) { return '<li role="option" id="addr-' + i + '" data-i="' + i + '"><b></b><span></span></li>'; }).join('');
      [].forEach.call(list.children, function (li, i) { li.children[0].textContent = found[i].main; li.children[1].textContent = found[i].sub || ''; });
      $('entryMsg').textContent = found.length ? '' : 'Nenhum endereço encontrado.';
      if (first && found.length) return pick(0);
      openList(found.length > 0);
    }).catch(function () { if (my === asked) $('entryMsg').textContent = 'A busca de endereços não respondeu. Tente de novo ou veja o exemplo.'; });
  }
  addr.addEventListener('input', function () {
    clearTimeout(typing); ++asked; found = []; openList(false); var q = addr.value.trim();
    if (q.length >= 3) typing = setTimeout(function () { search(q); }, 350);
  });
  addr.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') return openList(false);
    if (e.key === 'Enter') {
      e.preventDefault();
      if (found.length) return pick(Math.max(0, sel));
      var q = addr.value.trim(); clearTimeout(typing);         // Enter before the suggestions came: search now
      if (q.length >= 3) search(q, true);
      return;
    }
    if ((e.key === 'ArrowDown' || e.key === 'ArrowUp') && found.length) {
      e.preventDefault(); if (list.hidden) openList(true);
      mark(((sel < 0 ? (e.key === 'ArrowDown' ? -1 : 0) : sel) + (e.key === 'ArrowDown' ? 1 : -1) + found.length) % found.length);
    }
  });
  list.addEventListener('click', function (e) { var li = e.target.closest('li'); if (li) pick(+li.getAttribute('data-i')); });
  document.addEventListener('click', function (e) { if (!list.hidden && !e.target.closest('.addr')) openList(false); });

  /* ---------- the scope: tap, or use the arrow keys, to move the spot ---------- */
  var HINT = $('hint').textContent, ring = false;            // ring: the scope has keyboard focus
  function moveBy(dx, dy) {                                  // metres east and north of the current spot
    var old = spot;
    spot = { x: old.x + dx, y: old.y + dy, moved: true }; next = 'move'; tell = true;
    if (covered(spot)) return render();
    // the new spot is too near the edge of what was read: ask for the place around it, scope still on screen
    var ll = latLon(spot); res = null; load(ll.lat, ll.lon, old);
  }
  cv.addEventListener('click', function (e) {
    if (app.getAttribute('data-screen') !== 'result' || busy) return;
    fit();
    var r = cv.getBoundingClientRect(), dx = e.clientX - r.left - CX, dy = e.clientY - r.top - CY;
    if (Math.hypot(dx, dy) <= RS) { $('hint').hidden = true; moveBy(dx / K, -dy / K); }   // a tap outside the tube does nothing
  });
  cv.addEventListener('keydown', function (e) {
    var d = { ArrowUp: [0, 1], ArrowDown: [0, -1], ArrowLeft: [-1, 0], ArrowRight: [1, 0] }[e.key];
    if (!d || app.getAttribute('data-screen') !== 'result') return;
    e.preventDefault();                                      // the arrows never scroll the page from the scope
    if (!busy) moveBy(d[0] * (e.shiftKey ? 100 : 25), d[1] * (e.shiftKey ? 100 : 25));
  });
  cv.addEventListener('focus', function () {
    ring = !cv.matches || cv.matches(':focus-visible');
    if (ring) { $('hint').textContent = 'As setas movem o ponto 25 m. Com Shift, 100 m.'; $('hint').hidden = false; }
    paint();
  });
  cv.addEventListener('blur', function () { ring = false; $('hint').textContent = HINT; paint(); });
  if (window.ResizeObserver) new ResizeObserver(paint).observe(cv); else window.addEventListener('resize', paint);
  // A handle for checks by hand in the console and for test pages. Nothing in the app reads it.
  window.__flood = { moveBy: moveBy, state: function () { return { spot: spot, res: res, data: D }; } };

  // Behind the entry screen: the example's terrain, with nobody on it.
  function preview() { res = null; spot = null; rainKey = ''; setBusy(false); if (window.FLOOD_EXAMPLE) use(window.FLOOD_EXAMPLE); }
  preview(); play('idle');
  var q = new URLSearchParams(location.search);
  if (q.get('start') === 'example' && window.FLOOD_EXAMPLE) show(window.FLOOD_EXAMPLE, null, null);
  else if (q.get('start') === 'locate') $('useLoc').click();
  else if (q.get('lat') && q.get('lon') && isFinite(+q.get('lat')) && isFinite(+q.get('lon'))) {   // a link to a place: read it, then drop it from the address bar
    load(+q.get('lat'), +q.get('lon')); history.replaceState(null, '', location.pathname);
  }
})();
