"""python pictures.py <film id> prompts.json   realistic pictures for a film: films/<id>/src/p1.png ... (ComfyUI on port 8199)"""
import json,sys,shutil; from pathlib import Path; import comfy
for id,ps in json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")).items():
    d=Path(__file__).parent/"films"/id/"src"; d.mkdir(parents=True,exist_ok=True)
    for n,p in enumerate(ps,1):
        if not p: continue  # empty = keep the picture
        g=comfy.still(1,seed=70+n); g["4"]["inputs"]["text"]=p; g["7"]["inputs"].update(width=1536,height=864); g["10"]["inputs"]["filename_prefix"]="tmp"
        o=comfy.wait(comfy.post(g))["10"]["images"][0]; shutil.move(str(comfy.SRC/o["filename"]),d/f"p{n}.png")
    print(id,len(ps))
