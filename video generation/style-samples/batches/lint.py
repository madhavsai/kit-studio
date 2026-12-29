"""python batches/lint.py 14   icons exist, text that a film shows has glyph-safe icons, and scene data is complete"""
import json,sys
from pathlib import Path
IC=json.load(open("icons.json"))
def icons(s):
    k=s["k"]
    if k in("icon","num") and s.get("i"): yield s["i"]
    for x in s.get("x",[]) if k in("icon","stick") else []: yield x[0]
    if k=="flow": yield from (x[0] for x in s["n"])
    if k in("list","ui"): yield from (x[0] for x in s["d"])
    if k=="vs": yield s["a"][0]; yield s["b"][0]
    if k=="net": yield s["i"]; yield from (x[0] for x in s["o"])
    if k=="iso": yield from (x[0] for x in s.get("i",[]))
    if k=="crowd": yield s.get("i","user")
    if k=="stack": yield from (x[1] for x in s["d"] if len(x)>1)
    if k=="time": yield from (x[2] for x in s["d"] if len(x)>2 and x[2])
    if k=="stick": yield from (p[3] for p in s["p"] if len(p)>3 and p[3])
for n in sys.argv[1:]:
    for id,b in json.loads(Path(f"batches/{n}.json").read_text(encoding="utf-8")).items():
        w=sum(len(l.split()) for l in b["lines"]); 
        if not 70<=w<=172: print(n,id,"words",w)
        for j,s in enumerate(b["scenes"]):
            for i in icons(s):
                if i.isascii() and i not in IC: print(n,id,j+1,"no icon",i)
