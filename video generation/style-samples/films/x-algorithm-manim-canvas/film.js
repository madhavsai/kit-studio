export const fonts=['500 40px "EB Garamond"','600 40px "EB Garamond"','italic 500 40px "EB Garamond"'];const F={font:"EB Garamond",w:500};
const NX=22,NY=11,N=[],Ed=[];for(let j=0;j<NY;j++)for(let i=0;i<NX;i++){const a=i+j*97;N.push([130+i*79+(hash(a)-.5)*44,215+j*68+(hash(a+.3)-.5)*38])}
const hole=(i,j)=>(i==9||i==10)&&j>1&&j<8||i==15&&j>5;const ok=N.map((_,n)=>!hole(n%NX,Math.floor(n/NX)));
N.forEach((p,n)=>{const i=n%NX,j=Math.floor(n/NX);[[1,0],[0,1],[1,1]].forEach(([x,y],q)=>{const m=n+x+y*NX;if(i+x<NX&&j+y<NY&&ok[n]&&ok[m]&&(q<2||hash(n*1.9)>.62)&&hash(n*3.3+q)>.07)Ed.push([n,m,Math.hypot(p[0]-N[m][0],p[1]-N[m][1])])})});
const A=2+5*NX,B=19+4*NX,adj=N.map(()=>[]);Ed.forEach(([a,b,w])=>{adj[a].push([b,w]);adj[b].push([a,w])});const D=N.map(()=>1e9),pr=N.map(()=>-1),done=[],seen=new Set();D[A]=0;while(1){let b=-1;D.forEach((d,n)=>{if(!seen.has(n)&&d<1e9&&(b<0||d<D[b]))b=n});if(b<0)break;seen.add(b);done.push(b);adj[b].forEach(([m,w])=>{if(D[b]+w<D[m]){D[m]=D[b]+w;pr[m]=b}})}
const path=[];for(let n=B;n>=0;n=pr[n])path.unshift(n);const X=D[B];if(path[0]!=A)throw new Error("no path");const vis=done.filter(n=>D[n]<=X).length;
export function draw(t){const g=c.createRadialGradient(W/2,H/2,100,W/2,H/2,1100);g.addColorStop(0,"#4b1c96");g.addColorStop(1,"#1c0a45");c.fillStyle=g;c.fillRect(0,0,W,H);
const s=at(1,"starts"),m=at(3,"touches"),r=X*(t<at(2,"always")?.34*io(clamp((t-at(1,"spreads"))/(at(2,"always")-at(1,"spreads")))):lerp(.34,1,clamp((t-at(2,"always"))/(m-at(2,"always"))))),z=R(t,.2,1.4,x=>clamp(x)),bk=R(t,at(4,"back")-.4,2.2,io5);
Ed.forEach(([a,b],i)=>{const v=clamp(z*2-hash(i));if(v>0)trace([N[a],N[b]],v,"rgba(190,160,255,.28)",2.5)});
Ed.forEach(([a,b,w])=>{const lo=pr[b]==a?a:pr[a]==b?b:-1;if(lo<0)return;const hi=lo==a?b:a,k=(r-D[lo])/w;if(k>0){c.save();c.shadowBlur=14;c.shadowColor="#b9a3ff";trace([N[lo],N[hi]],k,`rgba(214,200,255,${1-bk*.65})`,4);c.restore()}});
let cnt=0;N.forEach((p,n)=>{if(!ok[n])return;const v=D[n]<=r&&t>s;if(v)cnt++;const f=Math.exp(-Math.abs(r-D[n])/38)*(bk>0?0:1);circ(...p,v?6+f*8:4*z,v?"#efe6ff":"#7d5bd0");if(v&&f>.3){c.globalAlpha=f*.4;circ(...p,28,"#c9b6ff");c.globalAlpha=1}});
if(bk>0){c.save();c.shadowBlur=30;c.shadowColor="#58c4ff";trace(path.map(n=>N[n]).reverse(),bk,"#58c4ff",14);c.restore()}
[[A,"you",0],[B,"home",.4]].forEach(([n,l,d])=>{const k=back(R(t,.5+d,.6,x=>clamp(x)));circ(...N[n],20*k,"#ffe066");circ(...N[n],34*k+Math.sin(t*4)*4,null,"#ffe066",4);txt(l,N[n][0],N[n][1]-46,{...F,size:54,st:"italic",col:"#ffe066",a:k,stroke:10,sc:"#2a0f62"})});
const ti=["Which way is home?","Spread out","Nearest corner first","Found it","The shortest trail"][scene(t,ST)[0]];txt(ti,W/2,120,{...F,size:80,w:600});if(t>s)txt(`${cnt} corners visited`,W/2,1030,{...F,size:52,st:"italic",col:"#cdbcff",a:R(t,s)})}
