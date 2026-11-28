// Renders filme.html to filme.mp4, frame by frame, in headless Chromium: the film's clock is held at each frame's
// time (TAMPA_FILM.seek), so the result does not depend on how fast the machine draws.
//
//   node prototypes/7-tampa/record.cjs                 # 1920x1080, 30 fps, the whole film -> filme.mp4
//   node prototypes/7-tampa/record.cjs --jobs 3        # three browsers at once
//   node prototypes/7-tampa/record.cjs --from 30 --to 40 --still   # JPEG frames only, no video
//   node prototypes/7-tampa/record.cjs --at 12.5,31,62 # single stills, into frames/still-<t>.jpg
//
// Needs Playwright (npm i -g playwright, or NODE_PATH pointing at it) with its Chromium, and ffmpeg. Serves the repo
// itself on a free port. Frames go to prototypes/7-tampa/frames/ (gitignored); one that exists is not drawn again,
// so a stopped run picks up where it was. Delete the folder after changing the film.
const { chromium } = require("playwright");
const http = require("http");
const fs = require("fs");
const path = require("path");
const { execFileSync } = require("child_process");

const HERE = __dirname, ROOT = path.resolve(HERE, "../..");
const arg = (k, d) => { const i = process.argv.indexOf("--" + k); return i < 0 ? d : process.argv[i + 1]; };
const has = (k) => process.argv.includes("--" + k);
const W = +arg("width", 1920), H = +arg("height", 1080), FPS = +arg("fps", 30), JOBS = +arg("jobs", 2);
const FRAMES = path.join(HERE, "frames"), OUT = path.join(HERE, arg("out", "filme.mp4"));
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".cjs": "text/javascript", ".css": "text/css", ".json": "application/json",
  ".glb": "model/gltf-binary", ".jpg": "image/jpeg", ".png": "image/png", ".svg": "image/svg+xml" };

function serve() {
  const srv = http.createServer((req, res) => {
    const p = path.normalize(path.join(ROOT, decodeURIComponent(req.url.split("?")[0])));
    if (!p.startsWith(ROOT) || !fs.existsSync(p) || fs.statSync(p).isDirectory()) { res.writeHead(404); return res.end(); }
    res.writeHead(200, { "Content-Type": TYPES[path.extname(p)] || "application/octet-stream" });
    fs.createReadStream(p).pipe(res);
  });
  return new Promise((ok) => srv.listen(0, "127.0.0.1", () => ok(srv)));
}

async function open(browser, url) {
  const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
  page.on("pageerror", (e) => console.error("page error:", e.message));
  await page.goto(url);
  await page.waitForFunction(() => window.TAMPA_FILM && window.TAMPA_FILM.isReady, null, { timeout: 300000 });
  await page.evaluate(() => document.fonts.ready);
  return page;
}
async function shoot(page, t, file) {
  await page.evaluate((t) => window.TAMPA_FILM.seek(t), t);
  await page.screenshot({ path: file, type: "jpeg", quality: 94 });
}

(async () => {
  fs.mkdirSync(FRAMES, { recursive: true });
  const srv = await serve();
  const url = `http://127.0.0.1:${srv.address().port}/prototypes/7-tampa/filme.html?record&q=${arg("quality", "high")}`;
  const browsers = [];
  try {
    if (arg("at")) {
      const b = await chromium.launch(); browsers.push(b);
      const page = await open(b, url);
      for (const t of arg("at").split(",").map(Number)) {
        const f = path.join(FRAMES, `still-${t}.jpg`);
        await shoot(page, t, f);
        console.log(f);
      }
      return;
    }
    const dur = await (async () => { const b = await chromium.launch(); browsers.push(b); const p = await b.newPage();
      await p.goto(url); const d = await p.evaluate(() => window.TAMPA_FILM.DURATION); await p.close(); return d; })();
    const first = Math.round(+arg("from", 0) * FPS), last = Math.round(+arg("to", dur) * FPS) - 1;
    const todo = [];
    for (let i = first; i <= last; i++) if (!fs.existsSync(path.join(FRAMES, `f${String(i).padStart(5, "0")}.jpg`))) todo.push(i);
    console.log(`${last - first + 1} frames, ${todo.length} to draw, ${JOBS} at a time`);
    let next = 0, done = 0;
    const t0 = Date.now();
    await Promise.all(Array.from({ length: Math.min(JOBS, todo.length) }, async () => {
      const b = await chromium.launch(); browsers.push(b);
      const page = await open(b, url);
      while (next < todo.length) {
        const i = todo[next++];
        const f = path.join(FRAMES, `f${String(i).padStart(5, "0")}.jpg`);
        await shoot(page, i / FPS, f + ".part");
        fs.renameSync(f + ".part", f);
        if (++done % 25 === 0) {
          const s = (Date.now() - t0) / 1000 / done;
          console.log(`${done}/${todo.length}  ${s.toFixed(2)} s a frame, ${((todo.length - done) * s / 60).toFixed(0)} min left`);
        }
      }
    }));
    if (has("still")) return;
    execFileSync("ffmpeg", ["-y", "-loglevel", "error", "-framerate", String(FPS), "-start_number", String(first),
      "-i", path.join(FRAMES, "f%05d.jpg"), "-frames:v", String(last - first + 1),
      "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", OUT], { stdio: "inherit" });
    console.log(OUT);
  } finally {
    await Promise.all(browsers.map((b) => b.close().catch(() => {})));
    srv.close();
  }
})().catch((e) => { console.error(e); process.exit(1); });
