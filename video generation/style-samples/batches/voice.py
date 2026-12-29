"""python batches/voice.py 10   sets up a batch (voice, music, sound) """
import json,subprocess,sys
N=1          # more workers at once ran the PC out of memory while pictures and films were being made
n=sys.argv[1]; k=sys.argv[2:] or list(json.load(open(f"batches/{n}.json",encoding="utf-8")))
P=[subprocess.Popen([sys.executable,"batch.py","setup",n,*k[i::N]],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding="utf-8",errors="replace") for i in range(N) if k[i::N]]
o="".join(p.communicate()[0] for p in P); ok=[x for x in k if f"\n{x} " in "\n"+o]; print("voiced",len(ok),"of",len(k)); 
if len(ok)<len(k): print([x for x in k if x not in ok], o[-1500:])
