"""Create the matching GitHub share card, without embedding volatile book counts.

python3 -I scripts/social_preview.py catalog.json /tmp/social.html
npx playwright screenshot --viewport-size=1280,640 file:///tmp/social.html docs/social-preview.png
Upload the resulting PNG under Settings → Social preview after visual changes.
"""
import json
import sys
from pathlib import Path

catalog = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
grades = {b['grade'] for b in catalog['books']}
if grades != set(range(1, 10)):
    raise SystemExit('Update the grade range in the preview for this catalog.')

html = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<title>中小学教材库</title>
<style>*{margin:0}canvas{display:block}</style>
<canvas width="1280" height="640"></canvas>
<script>
const c=document.querySelector('canvas').getContext('2d');
let seed=716;const rand=()=>((seed=Math.imul(1664525,seed)+1013904223>>>0)/4294967296);
function dot(x,y,r,ink,opacity){c.globalAlpha=opacity;c.fillStyle=ink;c.beginPath();c.arc(x,y,r,0,Math.PI*2);c.fill()}
function glow(x,y,r,ink,a){
let g=c.createRadialGradient(x,y,0,x,y,r);g.addColorStop(0,ink);g.addColorStop(1,ink+'00');c.fillStyle=g;c.globalAlpha=a;c.fillRect(x-r,y-r,2*r,2*r)
}
c.fillStyle='#080a0e';c.fillRect(0,0,1280,640);
let colors=['#ff9868','#ed74c9','#af99ff','#6b94ff','#4cd5ff','#59dac4','#80dc94','#d5d769','#ffbf68'];
c.globalCompositeOperation='lighter';
for(let i=0;i<590;i++){let x=rand()*1260+10,y=rand()*640,b=colors[Math.floor(rand()*colors.length)],q=(x>497?.8:.09)*rand();glow(x,y,rand()*6+2,b,.21*q);dot(x,y,rand()*1.1,b,.56*q)}
c.save();
c.translate(938,312);c.scale(1.27,1.53);c.translate(-799,-126);
glow(675,127,133,'#453393',.15);glow(855,122,147,'#285a7e',.15);
function spark(x,y,b,r,a){glow(x,y,r*4.1,b,.29*a);dot(x,y,r,b,a);if(r>1.2)dot(x,y,r*.48,'#eeffff',.72*a)}
const cx=799;
for(let side of [-1,1]){
 for(let k=0;k<4;k++){
 let shade=[1,.55,.4,.25][k],count=k===0?16:2;
 for(let row=0;row<count;row++){
 let v=k===0?row/(count-1):.94+.06*row;
 for(let j=0;j<=57;j++){
 let u=j/57;
 let x=cx+side*(u*(162+v*24+k*8)+1.3);
 let y=106+100*v - Math.sin(u*Math.PI*.94)*(39+9*(1-v))+u*(-25+19*v)+k*u*5.2;
 if(side===1)y-=13*u*(1-v);
 let idx=Math.max(0,Math.min(colors.length-1,Math.round((side*u+1)*4+v*.52-.15)));
 let col=colors[idx],edge=j===57||row===0||v===1||j===0;
 if(!edge&&rand()<.18)continue;
 let jit=edge?.53:1.4;
 spark(x+(rand()-.5)*jit,y+(rand()-.5)*jit,col,(edge?1.65:1.17)*(.48+.78*rand()),shade*(edge?.95:.38+.48*rand()));
 if(rand()<.13){spark(x+(rand()-.5)*25,y-rand()*33,col,rand()*1.1,.6*rand())}
 }
 }
 }
}

c.restore();
c.globalCompositeOperation='source-over';c.globalAlpha=1;
function label(text,x,y,font,color,spacing=0){
  c.font=font;c.fillStyle=color;c.letterSpacing=spacing+'px';c.fillText(text,x,y);
}
const gold='#e9c887',white='#ebeff4';
c.fillStyle=gold;c.fillRect(80,155,34,2);dot(80,156,4,gold,1);
label('CHINA TEXTBOOK NEW',132,165,'500 24px Menlo, monospace',gold,3);
label('中小学教材库',72,298,'bold 94px "PingFang SC", sans-serif',white,1);
label('一至九年级  ·  教材 PDF',78,379,'600 44px "PingFang SC", sans-serif',white);
label('按版本找书',80,499,'500 34px "PingFang SC", sans-serif',gold);
c.fillStyle='#725e40';c.fillRect(279,472,2,30);
label('逐课查课标',310,499,'500 34px "PingFang SC", sans-serif',gold);
label('kebiao.org',878,525,'500 23px Menlo, monospace','#c3cad6',1.1);
</script></html>"""
Path(sys.argv[2]).write_text(html, encoding='utf-8')
