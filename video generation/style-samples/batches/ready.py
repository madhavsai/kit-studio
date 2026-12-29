"""python batches/ready.py 09   lists the films of a batch that need no more pictures and have no film yet"""
import json,os,sys
B=json.load(open(f"batches/{sys.argv[1]}.json",encoding="utf-8"))
print(*[k for k,b in B.items() if not os.path.exists(f"out/{k}.mp4") and all(os.path.exists(f"films/{k}/src/p{i+1}.png") for i in range(len(b.get("pics",[]))))])
