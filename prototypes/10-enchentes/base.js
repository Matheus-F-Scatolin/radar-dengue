/* Enchentes: helpers shared by the three versions. Classic script, no build step.
   window.ENCH comes from data.js (prep.py): the terrain grid and the routes of the bundled example. */
(function () {
  'use strict';
  var E = window.ENCH, SVG = 'http://www.w3.org/2000/svg';
  function el(name, attrs, parent) {
    var n = document.createElementNS(SVG, name);
    for (var k in attrs) n.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(n);
    return n;
  }
  function comma(n, d) { return n.toFixed(d == null ? 0 : d).replace('.', ','); }
  function cellAt(x, y) {                                   // image fraction -> grid values
    var j = Math.min(E.n - 1, Math.max(0, Math.floor(x * E.n))), i = Math.min(E.n - 1, Math.max(0, Math.floor(y * E.n)));
    return { hand: E.hand_dm[i * E.n + j] / 10, elev: E.elev_dm[i * E.n + j] / 10 };
  }
  // Height above the nearest stream, as three teal bands. bands = [[below this many metres, alpha 0..255], ...]
  var BANDS = [[2, 215], [5, 150], [10, 60]];
  function paintHand(canvas, bands) {
    bands = bands || BANDS;
    canvas.width = canvas.height = E.n;
    var ctx = canvas.getContext('2d'), im = ctx.createImageData(E.n, E.n), i, b, a;
    for (i = 0; i < E.n * E.n; i++) {
      a = 0;
      for (b = 0; b < bands.length; b++) if (E.hand_dm[i] < bands[b][0] * 10) { a = bands[b][1]; break; }
      im.data[i * 4] = 31; im.data[i * 4 + 1] = 138; im.data[i * 4 + 2] = 148; im.data[i * 4 + 3] = a;
    }
    ctx.putImageData(im, 0, 0);
  }
  // Fills a .fmap element: aerial image, terrain canvas, an svg in a 0..1000 box with streams and the 500 m ring.
  function map(root, opt) {
    opt = opt || {};
    var img = new Image(); img.alt = ''; img.decoding = 'async'; img.src = (opt.base || '../') + '../../demo/shared/aerial.jpg'; root.appendChild(img);
    var cv = document.createElement('canvas'); root.appendChild(cv); paintHand(cv, opt.bands);
    var svg = el('svg', { viewBox: '0 0 1000 1000', preserveAspectRatio: 'none', 'aria-hidden': 'true' }); root.appendChild(svg);
    var d = E.streams.map(function (s) { return 'M' + s[0] * 1000 + ' ' + s[1] * 1000 + 'L' + s[2] * 1000 + ' ' + s[3] * 1000; }).join('');
    el('path', { 'class': 'stream', d: d }, svg);
    el('circle', { 'class': 'ring', cx: 500, cy: 500, r: 500 / E.side_m * 1000 }, svg);
    return svg;
  }
  window.EN = { E: E, el: el, comma: comma, cellAt: cellAt, map: map, BANDS: BANDS };
})();
