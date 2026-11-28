// The landing page as a film (filme.html). A clock replaces the scroll: KEYS maps seconds to app.js's T (screens
// scrolled on index.html), and the cards hold still while the scene moves. A card rises from below and pushes the
// one before it out in PUSH seconds, so each one is still for almost all of its time on screen.
// In a browser it plays once the scene has loaded: space pauses, R starts again. ?at=SECONDS starts there.
// record.cjs sets the clock frame by frame (TAMPA_FILM.seek) and screenshots each one.
(function () {
  "use strict";
  const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
  const seg = (x, a, b) => clamp((x - a) / (b - a));
  const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);   // cubic in-out

  // [seconds, T]. The beats of app.js (B, E, DROP_KEYS) are in T; see its header for what happens where.
  const KEYS = [
    [0, 0], [3.4, 0.04],                      // she climbs out of the gap (app.js plays this on the clock)
    [5.2, 0.24], [8.2, 0.97], [10.2, 1.1],    // in to the macro view and the species label
    [16.6, 2.72],                             // she flies off; the camera rises over the rooftops
    [22.2, 3.5], [24.4, 4.1],                 // the 2024 card while she flies on; back to the tank
    [26.6, 4.72], [27.4, 4.86],               // through the gap into the dark
    [31.4, 5.96],                             // the Earth grows, turns to the Pacific; the anomaly, the box
    [57.8, 8.05],                             // three cards while it turns slowly
    [59.6, 8.42], [60.2, 8.62],               // onto the water as its reflection; the drop forms
    [60.8, 8.68], [61.15, 8.76], [61.5, 8.96],   // the drop at its own speed (app.js DROP_KEYS)...
    [64.9, 9.82],                             // ...and the splash, 4 s per screen (DROP_K): the dark lifts, the larvae
    [67.4, 10.0], [68.8, 10.25],              // out of the gap
    [71.4, 10.95],                            // up high, the rest of her flight
    [79.6, 11.55],                            // the 500 m ring closes
    [86.8, 12.55],                            // the radar sweep lights up the places
    [89.4, 13.0], [96, 13.0],                 // the ring becomes the button
  ];
  const DURATION = KEYS[KEYS.length - 1][0];
  // [card, in, out] in seconds. A card whose in equals the out of the one before it pushes that one out.
  const CARDS = [
    ["hero", 0.3, 4.8],
    ["y2024", 16.0, 22.4],
    ["noaa", 30.6, 40.6], ["ministry", 40.6, 48.6], ["capitals", 48.6, 58.0],
    ["slogan", 61.9, 67.6],
    ["m500", 70.6, 79.8], ["places", 79.8, 88.0], ["cta", 88.0, 99],
  ];
  const PUSH = 0.7;          // seconds a push takes
  const GAP = 28;            // design px between two cards during a push
  const LONE = 70;           // design px a card travels when it comes in or leaves on its own
  const CREDIT = [89.4, 99];

  // Monotone cubic interpolation (Fritsch-Carlson): no overshoot, no stop at every key.
  const n = KEYS.length, xs = KEYS.map((k) => k[0]), ys = KEYS.map((k) => k[1]);
  const dk = [], m = [];
  for (let i = 0; i < n - 1; i++) dk.push((ys[i + 1] - ys[i]) / (xs[i + 1] - xs[i]));
  m[0] = dk[0]; m[n - 1] = dk[n - 2];
  for (let i = 1; i < n - 1; i++) m[i] = dk[i - 1] * dk[i] <= 0 ? 0 : (dk[i - 1] + dk[i]) / 2;
  for (let i = 0; i < n - 1; i++) {
    if (dk[i] === 0) { m[i] = m[i + 1] = 0; continue; }
    const a = m[i] / dk[i], b = m[i + 1] / dk[i], h = a * a + b * b;
    if (h > 9) { const t = 3 / Math.sqrt(h); m[i] = t * a * dk[i]; m[i + 1] = t * b * dk[i]; }
  }
  function T(t) {
    if (t <= xs[0]) return ys[0];
    if (t >= xs[n - 1]) return ys[n - 1];
    let i = 0;
    while (t > xs[i + 1]) i++;
    const h = xs[i + 1] - xs[i], s = (t - xs[i]) / h, s2 = s * s, s3 = s2 * s;
    return (2 * s3 - 3 * s2 + 1) * ys[i] + (s3 - 2 * s2 + s) * h * m[i] + (-2 * s3 + 3 * s2) * ys[i + 1] + (s3 - s2) * h * m[i + 1];
  }

  /* ---------- cards ---------- */
  let cards = null, unit = 1;
  function setup() {
    cards = CARDS.map(([id, a, b]) => ({ id, a, b, el: document.querySelector(`[data-card="${id}"]`), h: 0 }));
    cards.forEach((c, i) => {
      c.prev = i > 0 && cards[i - 1].b === c.a ? cards[i - 1] : null;
      c.next = i < cards.length - 1 && cards[i + 1].a === c.b ? cards[i + 1] : null;
    });
    measure();
  }
  function measure() {
    unit = Math.min(innerWidth / 1920, innerHeight / 1080);
    for (const c of cards) c.h = c.el.offsetHeight;
  }
  function place(c, y, op) {
    if (op <= 0.001) {
      if (c.on !== false) { c.el.style.visibility = "hidden"; c.on = false; }
      return;
    }
    if (c.on !== true) { c.el.style.visibility = "visible"; c.on = true; }
    c.el.style.opacity = op.toFixed(3);
    c.el.style.setProperty("--y", y.toFixed(1) + "px");
  }
  function drawCards(t) {
    for (const c of cards) {
      if (t < c.a || t > c.b + PUSH) { place(c, 0, 0); continue; }
      if (t < c.a + PUSH) {                                   // coming in
        const p = ease(seg(t, c.a, c.a + PUSH));
        if (c.prev) place(c, (1 - p) * (c.prev.h / 2 + GAP * unit + c.h / 2), smoothstep(seg(p, 0, 0.45)));
        else place(c, (1 - p) * LONE * unit, p);
      } else if (t < c.b) place(c, 0, 1);                     // still
      else {                                                  // going out
        const p = ease(seg(t, c.b, c.b + PUSH));
        if (c.next) place(c, -p * (c.h / 2 + GAP * unit + c.next.h / 2), 1 - smoothstep(seg(p, 0.3, 1)));
        else place(c, -p * LONE * unit, 1 - p);
      }
    }
  }
  const smoothstep = (x) => x * x * (3 - 2 * x);

  /* ---------- clock ---------- */
  const q = new URLSearchParams(location.search);
  const recording = q.has("record");
  let started = null, pausedAt = null, offset = Math.max(0, parseFloat(q.get("at")) || 0), clock = null;
  let curtain = null, credit = null;
  function now(ms) {
    if (clock !== null) return clock;
    if (started === null) return 0;
    if (pausedAt !== null) return pausedAt;
    return Math.min(DURATION, offset + (ms - started) / 1000);
  }
  function restart(at) { offset = at || 0; started = performance.now(); pausedAt = null; }

  window.TAMPA_FILM = {
    DURATION,
    T,
    time: now,
    ready() {
      setup();
      curtain = document.getElementById("curtain");
      credit = document.querySelector(".credit");
      addEventListener("resize", measure);
      document.fonts && document.fonts.ready.then(measure);
      if (!recording) restart(offset);
      window.TAMPA_FILM.isReady = true;
    },
    // called by app.js after each frame it draws
    frame(t) {
      if (!cards) return;
      drawCards(t);
      curtain.style.opacity = (1 - seg(t, 0.1, 0.9) + seg(t, DURATION - 0.8, DURATION)).toFixed(3);
      credit.style.opacity = (seg(t, CREDIT[0], CREDIT[0] + 0.6) * (1 - seg(t, DURATION - 0.8, DURATION))).toFixed(3);
    },
    // the recorder: stop the loop and draw one frame with the clock at t (app.js sets draw)
    manual: recording,
    quality: q.get("q") === "low" ? "low" : "high",     // the film uses the full city unless ?q=low
    seek(t) {
      clock = t;
      window.TAMPA_FILM.draw(performance.now());
    },
  };

  addEventListener("keydown", (e) => {
    if (recording || started === null) return;
    if (e.key === " ") { e.preventDefault(); if (pausedAt === null) pausedAt = now(performance.now()); else restart(pausedAt); }
    if (e.key === "r" || e.key === "R") restart(0);
  });
})();
