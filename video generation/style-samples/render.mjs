// node render.mjs <film> [--stills 1,5,9]   draws films/<film>/index.html frame by frame
import fs from "node:fs"; import path from "node:path"; import http from "node:http"; import { spawn } from "node:child_process"; import { createRequire } from "node:module"; import { fileURLToPath } from "node:url";
const HERE = path.dirname(fileURLToPath(import.meta.url)), SRC = [path.join(HERE, "../style-sources/explainer-video"), HERE].find(d => fs.existsSync(d + "/node_modules")) ?? HERE;
const { chromium } = createRequire(SRC + "/package.json")("playwright-core");
const id = process.argv[2], si = process.argv.indexOf("--stills"), dir = path.join(HERE, "films", id);
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".json": "application/json", ".jpg": "image/jpeg", ".png": "image/png" };
const srv = http.createServer((q, r) => { if (q.url == '/favicon.ico') { r.writeHead(204); return r.end() } const u = decodeURIComponent(q.url.split("?")[0]), f = u.startsWith("/three/") ? path.join(SRC, "node_modules/three/build", path.basename(u)) : path.join(HERE, path.normalize(u)); if (!f.startsWith(path.resolve(HERE, "..")) || !fs.existsSync(f)) { r.writeHead(404); return r.end() } r.writeHead(200, { "content-type": TYPES[path.extname(f)] || "application/octet-stream" }); fs.createReadStream(f).pipe(r) }).listen(0, "127.0.0.1", async () => {
  const T = JSON.parse(fs.readFileSync(path.join(dir, "timing.json"))), b = await chromium.launch({ channel: "chrome", args: ["--use-angle=d3d11", "--enable-gpu", "--ignore-gpu-blocklist"] });
  let code = 0;
  try {
    const p = await b.newPage({ viewport: { width: T.w, height: T.h } }), errs = []; p.on("pageerror", e => errs.push(e.message)); p.on("console", m => m.type() == "error" && errs.push(m.text()));
    await p.addInitScript(t => { window.TIMING = t }, T); await p.goto(`http://127.0.0.1:${srv.address().port}/films/${id}/index.html?cap`);
    await p.waitForFunction(() => window.READY, null, { timeout: 40000 }).catch(() => { throw new Error("not ready: " + errs.join(" | ")) });
    if (si > 0) { const n = process.argv[si + 1].split(",").map(Number); fs.mkdirSync(path.join(HERE, "stills"), { recursive: true }); for (const [i, t] of n.entries()) { await p.evaluate(t => window.seekTo(t), t); await p.screenshot({ path: path.join(HERE, "stills", `${id}-${String(i).padStart(2, "0")}.jpg`), type: "jpeg", quality: 80 }) } }
    else { if (!fs.existsSync(path.join(dir, "mix.wav"))) throw new Error("no mix.wav: run python sound.py " + id); const FPS = 30, ff = spawn("ffmpeg", ["-v", "error", "-y", "-f", "image2pipe", "-c:v", "mjpeg", "-framerate", FPS, "-i", "-", "-i", path.join(dir, "mix.wav"), "-c:v", "libx264", "-preset", "fast", "-crf", "19", "-maxrate", "14M", "-bufsize", "28M", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", path.join(HERE, "out", id + ".mp4")], { stdio: ["pipe", "inherit", "inherit"] }), done = new Promise(k => ff.on("close", k)); let dead = false; ff.on("close", () => dead = true); ff.stdin.on("error", () => { });
      for (let f = 0; f < T.dur * FPS && !dead; f++) { await p.evaluate(t => window.seekTo(t), f / FPS); if (!ff.stdin.write(await p.screenshot({ type: "jpeg", quality: 93 }))) await Promise.race([new Promise(k => ff.stdin.once("drain", k)), done]) } ff.stdin.end(); code = await done }
    if (code) console.error(id, "VIDEO NOT WRITTEN: ffmpeg stopped with", code); else if (errs.length) { console.error(id, errs.slice(0, 4).join(" | ")); code = 1 } else console.log(id, "ok", T.dur)
  } catch (e) { console.error(id, e.message.slice(0, 600)); code = 1 }
  await b.close(); srv.close(); process.exit(code) });
