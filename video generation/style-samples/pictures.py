"""python pictures.py batches/04.json [film ids]   makes the pictures of picture films: films/<id>/src/p1.png ... (ComfyUI on port 8199)
A batch entry has "pics" [scene, ...], "cuts" [character on its own, ...] and "art" (the style, added to every scene). Pictures already there are kept; delete one to redo it.
An older file {film id: [prompt, ...]} also works."""
import json, shutil, sys
from pathlib import Path
import numpy as np
from PIL import Image
import comfy
D = Path(__file__).parent
def make(prompt, out, w, h, seed):
    g = comfy.still(1, seed=seed); g["4"]["inputs"]["text"] = prompt; g["7"]["inputs"].update(width=w, height=h); g["10"]["inputs"]["filename_prefix"] = "tmp"
    return comfy.post(g), out
def key(p):
    """Take the plain green away and trim to the character."""
    a = np.asarray(Image.open(p).convert("RGB")).astype(np.float32); r, g, b = a[..., 0], a[..., 1], a[..., 2]
    e = g - np.maximum(r, b); al = np.clip(1 - (e - 24) / 60, 0, 1); a[..., 1] = np.minimum(g, np.maximum(r, b) + 6)
    im = Image.fromarray(np.dstack([a, al * 255]).astype(np.uint8), "RGBA"); box = Image.fromarray((al > .3).astype(np.uint8) * 255).getbbox(); im.crop(box).save(p)
todo, only = [], sys.argv[2:]; comfy.FRONT = bool(only)   # a few films named: they go first
for id, s in json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")).items():
    if only and id not in only: continue
    d = D / "films" / id / "src"; d.mkdir(parents=True, exist_ok=True)
    if isinstance(s, list): s = {"pics": s, "art": ""}
    if "pics" not in s: continue
    for n, p in enumerate(s["pics"], 1):
        if p and not (d / f"p{n}.png").exists() and not (d / f"p{n}.jpg").exists(): todo.append((*make(p + ". " + s["art"], d / f"p{n}.png", 1536, 864, s.get("seed", 0) + 70 + n), 0))
    for n, p in enumerate(s.get("cuts", []), 1):
        if not (d / f"c{n}.png").exists(): todo.append((*make(p + ", full body, centered, alone, on a solid flat bright chroma green background, no shadow. " + s["art"], d / f"c{n}.png", 1024, 1024, 170 + n), 1))
for i, o, cut in todo:
    r = comfy.wait(i)["10"]["images"][0]; shutil.move(str(comfy.SRC / r["filename"]), o)
    if cut: key(o)
print(len(todo), "pictures")
