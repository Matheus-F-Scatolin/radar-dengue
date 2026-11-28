/* Version 03. Draws the walking routes that prep.py scored: one to follow, two to avoid.
   The list measures are derived here from data.js: where a route leaves low ground (the flags in pts), whether its
   polyline really crosses the drainage line (segment intersection, not prep.py's 30 m cell count) and the metres
   it walks within NEAR_M of that line. NEAR_M is 30 m because the DEM line sits up to 29 m from the mapped stream. */
(function () {
  'use strict';
  var E = EN.E, $ = function (id) { return document.getElementById(id); }, NEAR_M = 30;
  $('where').textContent = 'Exemplo: ' + E.place.name + ', ' + E.place.city;
  var svg = EN.map($('map'), { bands: [[E.low_m, 120]] }), ways = $('ways'), LET = ['A', 'B', 'C'];
  function line(r) { return r.pts.map(function (p, i) { return (i ? 'L' : 'M') + p[0] * 1000 + ' ' + p[1] * 1000; }).join(''); }

  function side(a, b, c) { return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]); }
  function crosses(p, q, s) {                                  // route step p-q against stream segment s
    var a = [s[0], s[1]], b = [s[2], s[3]];
    return side(a, b, p) * side(a, b, q) <= 0 && side(p, q, a) * side(p, q, b) <= 0 && (side(a, b, p) !== 0 || side(a, b, q) !== 0);
  }
  function toLine(x, y) {                                      // metres from a point to the drainage line
    var best = Infinity;
    E.streams.forEach(function (s) {
      var dx = s[2] - s[0], dy = s[3] - s[1], l = dx * dx + dy * dy;
      var t = l ? Math.max(0, Math.min(1, ((x - s[0]) * dx + (y - s[1]) * dy) / l)) : 0;
      best = Math.min(best, Math.hypot(x - s[0] - t * dx, y - s[1] - t * dy));
    });
    return best * E.side_m;
  }
  function measure(r) {
    var m = { out: 0, near: 0, crossAt: null }, walked = 0;
    for (var i = 0; i < r.pts.length - 1; i++) {
      var p = r.pts[i], q = r.pts[i + 1], len = Math.hypot(q[0] - p[0], q[1] - p[1]) * E.side_m;
      if (m.crossAt === null && E.streams.some(function (s) { return crosses(p, q, s); })) m.crossAt = walked;
      if (toLine((p[0] + q[0]) / 2, (p[1] + q[1]) / 2) < NEAR_M) m.near += len;
      walked += len;
      if (p[2]) m.out = walked;                                // the last step flagged as low ground ends here
    }
    return m;
  }

  E.routes.slice().reverse().forEach(function (r) {            // the one to follow is drawn last, on top
    var go = r.kind === 'go', d = line(r);
    EN.el('path', { 'class': 'halo', d: d }, svg);
    EN.el('path', { 'class': 'way ' + (go ? 'go' : 'no'), d: d }, svg);
  });
  var ends = [];
  E.routes.forEach(function (r, i) {
    var go = r.kind === 'go', end = r.pts[r.pts.length - 1], m = measure(r);
    ends.push(r.end_hand_m);
    var g = EN.el('g', { 'class': 'tag ' + (go ? 'go' : 'no'), transform: 'translate(' + end[0] * 1000 + ' ' + end[1] * 1000 + ')' }, svg);
    EN.el('rect', { x: -20, y: -20, width: 40, height: 40 }, g);
    EN.el('text', { x: 0, y: 1 }, g).textContent = LET[i];
    var li = document.createElement('li'); li.className = go ? 'go' : 'no';
    var min = Math.max(1, Math.round(r.dur_s / 60));
    li.innerHTML = '<span class="l">' + LET[i] + '</span><b>' + (go ? 'Siga' : 'Evite') + '</b>' +
      '<span class="d">' + r.dist_m + ' m, ' + min + ' min a pé, sobe ' + r.climb_m + ' m. ' +
      'Sai do terreno baixo aos ' + Math.round(m.out) + ' m. ' +
      (m.crossAt === null ? 'Não cruza a linha de drenagem' : 'Cruza a linha de drenagem aos ' + Math.round(m.crossAt) + ' m') +
      ' e passa ' + Math.round(m.near) + ' m a menos de ' + NEAR_M + ' m dela.</span>';
    ways.appendChild(li);
  });
  $('tried').textContent = E.tried;
  $('ends').textContent = EN.comma(Math.min.apply(null, ends), 1) + ' e ' + EN.comma(Math.max.apply(null, ends), 1) + ' m';
  EN.el('circle', { 'class': 'start', cx: E.origin.x * 1000, cy: E.origin.y * 1000, r: 11 }, svg);
})();
