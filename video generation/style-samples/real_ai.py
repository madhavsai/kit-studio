"""Joins the five AI clips in films/real-ai/src into out/real-ai.mp4 (made by comfy.py)."""
import json, subprocess
from pathlib import Path
D=Path(__file__).resolve().parent; F=D/"films/real-ai"; T=json.loads((F/"timing.json").read_text()); L=T["lines"]
starts=[0]+[l["s"]-.25 for l in L[1:]]; f="C\\:/Windows/Fonts/georgiai.ttf"
parts,flt=[],[]
for i,t in enumerate(starts):
    n=(starts[i+1] if i<4 else T["dur"])-t; v=sorted((F/"src").glob(f"clip{i+1}_*.mp4"))[-1]
    have=float(subprocess.run(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",str(v)],capture_output=True,text=True).stdout)
    slow=max(1,(n+.05)/have); assert slow<1.35,(i,slow)
    parts+=["-i",str(v)]; flt.append(f"[{i}:v]setpts=PTS*{slow:.4f},fps=30,scale=1920:-2:flags=lanczos,crop=1920:804,unsharp=5:5:0.5,trim=0:{n:.3f},setpts=PTS-STARTPTS,setsar=1[v{i}]")
g="".join(f"[v{i}]" for i in range(5))+("concat=n=5[a];[a]eq=contrast=1.05:saturation=.94,noise=alls=5:allf=t,vignette=PI/6,pad=1920:1080:0:138:black,"
  f"drawtext=fontfile='{f}':text='People and places made with AI':fontsize=30:fontcolor=0xBBB5A8:x=(w-tw)/2:y=994,fade=in:0:18,fade=out:st={T['dur']-1:.2f}:d=1[o]")
subprocess.run(["ffmpeg","-v","error","-y",*parts,"-i",str(F/"mix.wav"),"-filter_complex",";".join(flt)+";"+g,"-map","[o]","-map","5:a","-c:v","libx264","-preset","fast","-crf","19","-maxrate","14M","-bufsize","28M","-pix_fmt","yuv420p","-c:a","aac","-b:a","192k","-t",str(T["dur"]),"-movflags","+faststart",str(D/"out/real-ai.mp4")],check=True)
