"""Cuts films/real-footage from the two public-domain films (see CREDITS.txt)."""
import json, subprocess
from pathlib import Path
D=Path(__file__).resolve().parent; F=D/"films/real-footage"; T=json.loads((F/"timing.json").read_text())
L=T["lines"]; at=lambda i,w:next(x[1] for x in L[i]["words"] if x[0].lower().startswith(w))
S,A=F/"src/street.webm",F/"src/after.ogv"
cut=[(0,S,196),(at(0,"in")-.1,S,258),(L[1]["s"]-.2,S,0),(at(1,"let")-.1,S,118),(L[2]["s"]-.2,S,296),(at(2,"boys")-.2,S,276.5),(L[3]["s"]-.2,S,404),(L[4]["s"]-.1,S,455),(at(4,"earthquake")+.45,A,5),(L[5]["s"]-.2,A,24.5),(at(5,"most")-.1,A,53),(at(5,"was")-.1,A,90)]
parts,flt=[],[]
for i,(t,src,ss) in enumerate(cut):
    end=cut[i+1][0] if i+1<len(cut) else T["dur"]; n=end-t
    parts+=["-ss",str(ss),"-t",f"{n+.2:.3f}","-i",str(src)]
    flt.append(f"[{i}:v]fps=30,crop=iw:iw*9/16:0:(ih-oh)*{.55 if src==S else .5},scale=1920:1080:flags=lanczos,setsar=1,eq=contrast=1.12:brightness=0.02,curves=r='0/0.03 1/1':b='0/0.01 1/0.88',trim=0:{n:.3f},setpts=PTS-STARTPTS{",drawbox=c=black:t=fill" if i==7 else ""}[v{i}]")
font="C\\:/Windows/Fonts/georgia.ttf"; it="C\\:/Windows/Fonts/georgiai.ttf"
def say(s,a,b,y,size=54,f=font): return f"drawtext=fontfile='{f}':text='{s}':fontsize={size}:fontcolor=0xF4EEDC:shadowx=2:shadowy=3:shadowcolor=black@0.75:x=120:y={y}:enable='between(t,{a:.2f},{b:.2f})':alpha='min(1,(t-{a:.2f})/0.5)'"
q=at(4,"earthquake")
txt=",".join([say("Market Street, San Francisco",at(0,"in"),L[0]["e"]+.3,880,66),say("April 1906",at(0,"april"),L[0]["e"]+.3,960,46,it),say("Filmed by the Miles Brothers",at(1,"let"),L[1]["e"],930,46,it),
 say("18 April 1906",L[4]["s"],q+.35,860,70),say("5\\:12 am",at(4,"5"),q+.35,945,56,it),say("After the earthquake and fire",L[5]["s"],L[5]["s"]+2.6,930,46,it)])
fx=f"{''.join(f'[v{i}]' for i in range(len(cut)))}concat=n={len(cut)}[a];[a]crop=iw-40:ih-24:'20+if(between(t,{q:.2f},{q+.45:.2f}),18*sin(t*90),0)':'12+if(between(t,{q:.2f},{q+.45:.2f}),11*sin(t*117),0)',scale=1920:1080,vignette=PI/5,noise=alls=7:allf=t,{txt},fade=in:0:15,fade=out:st={T['dur']-1:.2f}:d=1[o]"
subprocess.run(["ffmpeg","-v","error","-y",*parts,"-i",str(F/"mix.wav"),"-filter_complex",";".join(flt)+";"+fx,"-map","[o]","-map",f"{len(cut)}:a","-c:v","libx264","-preset","fast","-crf","20","-maxrate","14M","-bufsize","28M","-pix_fmt","yuv420p","-c:a","aac","-b:a","192k","-t",str(T["dur"]),"-movflags","+faststart",str(D/"out/real-footage.mp4")],check=True)
(F/"CREDITS.txt").write_text("Both films are public domain, from Wikimedia Commons:\nA Trip down market street (1906).webm, Miles Brothers\nSan Francisco Earthquake aftermath, 1906.ogv\n",encoding="utf-8")
