"""Numbered films (one per style in style-library/numbers.json). A batch is batches/<n>.json: {style id: {mood, speed, lines, fx}}.
python batch.py setup 01   writes script.json and index.html for each film, then the voice and sound
python batch.py render 01 [--stills]   films (three at a time), or a sheet of stills in stills/"""
import json, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent
PAGE = '''<!doctype html><meta charset=utf-8><title>%s</title><link rel=stylesheet href="https://fonts.googleapis.com/css2?%s&display=block"><style>body{margin:0;background:#000;overflow:hidden}</style><script type=importmap>{"imports":{"three":"/three/three.module.js"}}</script><script type=module>
import * as K from "/kit.js";Object.assign(window,K);window.ST=K.L.map((l,i)=>i?l.s-.2:0);
const f=await import("./film.js");if(f.init)await f.init();await K.go(f.fonts,f.draw)</script>'''
mode, n = sys.argv[1:3]; B = json.loads((D / f"batches/{n}.json").read_text(encoding="utf-8")); only = [a for a in sys.argv[3:] if not a.startswith("--")] or list(B)
def run(*a): return subprocess.run(a, cwd=D, capture_output=True, text=True, encoding="utf-8", errors="replace")
if mode in ("setup", "look"):        # look: only the drawing data, the voice stays
    for k in only:
        s = B[k]; p = D / "films" / k; p.mkdir(parents=True, exist_ok=True)
        (p / "script.json").write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
        if "scenes" in s: (p / "film.js").write_text('export * from "/draw.js"\n')          # a drawn film: see draw.js
        elif "pics" in s: (p / "film.js").write_text('export * from "/paint.js"\n')          # a picture film: see paint.js
        (p / "index.html").write_text(PAGE % (k, "&".join("family=" + x.replace(" ", "+") for x in s["css"])), encoding="utf-8")
    if mode == "look": sys.exit()
    r = run(sys.executable, "sound.py", *only); print(r.stdout, r.stderr[-1500:])
else:
    still = "--stills" in sys.argv
    def one(k):
        T = json.loads((D / f"films/{k}/timing.json").read_text()); assert T["dur"] < 60, (k, T["dur"])
        if not still:
            r = run("node", "render.mjs", k); v = D / f"out/{k}.mp4"
            e = run("ffmpeg", "-v", "error", "-i", str(v), "-f", "null", "-").stderr if v.exists() else "no file"
            return k, r.stdout.strip(), r.stderr.strip()[:400], e[:200] or "plays"
        t = [round((l["s"] + (l["e"] - l["s"]) * f), 2) for l in T["lines"] for f in ((.45, .95) if len(T["lines"]) < 5 else (.8,))][:11] + [T["dur"] - .5]
        r = run("node", "render.mjs", k, "--stills", ",".join(map(str, t)))
        run("ffmpeg", "-v", "error", "-y", "-i", f"stills/{k}-%02d.jpg", "-frames:v", "1", "-vf", "scale=480:-1,tile=4x3" if not T["w"] < T["h"] else "scale=240:-1,tile=8x2", f"stills/{k}.png")
        return k, r.stdout.strip(), r.stderr.strip()[:500]
    with ThreadPoolExecutor(3) as x:
        for r in x.map(one, only): print(*r, flush=True)
