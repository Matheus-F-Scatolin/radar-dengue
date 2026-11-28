/* Version 02. Draws height above the drainage line (HAND) and reads it at one point of the map. Every number comes
   from data.js (prep.py) or from the example scan (demo/shared/data.js), except the Belo Horizonte reference below
   and the cell counts and OpenStreetMap distances written in index.html (checked on 23 Nov 2026). */
(function () {
  'use strict';
  var E = EN.E, D = window.DEMO, $ = function (id) { return document.getElementById(id); };
  var AREAS = ' das 152 áreas de abrangência de centros de saúde de Belo Horizonte';
  // low_ground_level is graded in scanner/context.py (_pct) against BH_REF: percentiles 20, 50 and 80 of the same
  // share in Belo Horizonte's 152 health-centre catchments (7.8%, 14.2%, 21.7%). The page states the bracket.
  var LEVEL = {
    'alto': 'Acima do percentil 80 (21,7%)' + AREAS,
    'acima da média': 'Entre os percentis 50 (14,2%) e 80 (21,7%)' + AREAS,
    'abaixo da média': 'Entre os percentis 20 (7,8%) e 50 (14,2%)' + AREAS,
    'baixo': 'Abaixo do percentil 20 (7,8%)' + AREAS
  };
  $('where').textContent = 'Exemplo: ' + E.place.name + ', ' + E.place.city;
  var svg = EN.map($('map'));
  // Lowest and highest cell of the whole square (not the circle). Each end is rounded first, so the three numbers
  // on the page add up.
  var lo = Math.round(Math.min.apply(null, E.elev_dm) / 10), hi = Math.round(Math.max.apply(null, E.elev_dm) / 10);
  $('fRange').textContent = (hi - lo) + ' m';
  $('fRangeRef').textContent = 'De ' + lo + ' a ' + hi + ' m de altitude, contando telhados e copas.';
  $('fSide').textContent = EN.comma(E.side_m / 1000, 1);
  if (D && D.context && D.context.low_ground_share != null) {
    $('fShare').textContent = Math.round(D.context.low_ground_share * 100) + '%';
    $('fShareRef').textContent = LEVEL[D.context.low_ground_level] ? LEVEL[D.context.low_ground_level] + '.' : '';
  }
  var dot = EN.el('circle', { 'class': 'probe-dot', r: 7, cx: -50, cy: -50 }, svg);
  function probe(x, y) {
    var c = EN.cellAt(x, y);
    dot.setAttribute('cx', x * 1000); dot.setAttribute('cy', y * 1000);
    $('fProbe').textContent = EN.comma(c.hand, c.hand < 10 ? 1 : 0) + ' m';
    $('fProbeElev').textContent = 'Altitude ' + Math.round(c.elev) + ' m.';
  }
  function onPointer(e) {
    var r = $('map').getBoundingClientRect();
    probe(Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), Math.min(1, Math.max(0, (e.clientY - r.top) / r.height)));
  }
  $('map').addEventListener('pointermove', onPointer);
  $('map').addEventListener('pointerdown', onPointer);   // a tap moves the point too
  probe(E.origin.x, E.origin.y);
})();
