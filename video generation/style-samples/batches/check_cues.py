"""python batches/check_cues.py 08   every word a film waits for (on-screen words and sounds) must be in its line"""
import json,re,sys
from pathlib import Path
for n in sys.argv[1:]:
    for k,b in json.loads((Path(__file__).parent/f"{n}.json").read_text(encoding="utf-8")).items():
        for w in b.get("look",{}).get("words",[])+b["fx"]:
            t=[x.strip('.,!?\'"“”:').lower() for x in re.split(r"\s+",b["lines"][w[0]])]
            if not any(x.startswith(str(w[1]).lower()) for x in t): print(n,k,w[:3],b["lines"][w[0]])
