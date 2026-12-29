"""python fixer.py edits.json : {film id: [[old, new], ...]} exact replacements in films/<id>/film.js; stops if an old text is missing"""
import json,sys; from pathlib import Path
for k,rs in json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")).items():
    p=Path(__file__).parent/"films"/k/"film.js"; s=p.read_text(encoding="utf-8")
    for a,b in rs:
        if a not in s: sys.exit(f"{k}: not found: {a[:80]}")
        s=s.replace(a,b)
    p.write_text(s,encoding="utf-8",newline="\n")
