"""Helper for drawn films (draw.js). D(id, css fonts, mood, look, rows) where a row is (spoken line, scene). save(nn) writes batches/nn.json."""
import json,re
from pathlib import Path
B={}
ROLE=dict(rsvp="tick",type="hit",num="coin",bars="tick",race="riser",line="riser",map="swell",flow="pop",icon="pop",crowd="tick",vs="hit",time="tick",stack="land.light",list="pop",clock="tick",net="pop",term="key",sheet="key",ui="click",chat="pop",stick="pop",tac="whoosh.short",size="land.light",parts="swell",wave="swell",gears="tock",ring="riser",morph="whoosh.short",iso="land.light",galton="tick",domino="tick",shapes="pop",pic="swell",solid="swell",terrain="swell",flap="tick",button="click",radial="hit",blob="swell",logo="riser",split="key",grid="pop",prism="swell",card="whoosh.short")
def words(l): return [w.strip(".,!?'\"“”:;").lower() for w in l.split()]
def D(id,css,mood,look,rows,fx=None,speed=.98,gap=.5,tail=2.2,art="",snd={}):
    mood={"light":"upbeat","dark":"calm"}.get(mood,mood)
    css=[css] if isinstance(css,str) else css; sc=[]; pics=[]
    for l,s in rows:
        s=dict(s)
        if "art" in s: pics.append(s.pop("art")); s["p"]=len(pics); 
        if s["k"]!="pic" and "p" in s and type(s["p"]) is int and s["k"]!="ring": s["pic"]=1
        sc.append(s)
    if fx is None:
        fx=[]
        for i,(l,s) in enumerate(rows):
            w=[x for x in words(l) if len(x)>3 and re.fullmatch("[a-z]+",x)]; r=snd.get(s["k"],ROLE[s["k"]])
            if w and r and (i%3 or i==0): fx.append([i,w[min(len(w)-1,1)],r])
    b=dict(css=css,mood=mood,speed=speed,gap=gap,tail=tail,target=55,look=look,lines=[r[0] for r in rows],scenes=sc,fx=fx)
    if pics: b["pics"]=pics; b["art"]=art+", no text, no letters, no watermark"
    if any(ord(x)>0x1f000 for x in json.dumps(sc,ensure_ascii=False)): b["css"]=css+["Noto Color Emoji"]
    B[id]=b
def save(n):
    (Path(__file__).parent/f"{n}.json").write_text(json.dumps(B,ensure_ascii=False,indent=1),encoding="utf-8"); print(n,len(B),"films",sum(len(b.get("pics",[])) for b in B.values()),"pictures")
def L(*n): return dict(n=[list(x) for x in n])
