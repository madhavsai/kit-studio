"""python batches/after.py 07 08   wait until batch 07 has all its pictures, then make batch 08's pictures and still sheets"""
import json,os,subprocess,sys,time
a,b=sys.argv[1:3]
def left(n):
    B=json.load(open(f"batches/{n}.json",encoding="utf-8"))
    return sum(not os.path.exists(f"films/{k}/src/p{i+1}.{'png'}") for k,f in B.items() for i in range(len(f["pics"])))
while left(a): time.sleep(20)
time.sleep(15)
subprocess.run([sys.executable,"pictures.py",f"batches/{b}.json"],check=True)
sys.exit(subprocess.run([sys.executable,"batch.py","render",b,"--stills"]).returncode)
