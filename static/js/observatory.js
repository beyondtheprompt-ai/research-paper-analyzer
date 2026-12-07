(function () {
  "use strict";

const sources={method:['METHOD · PAGE 1','“The authors compared four crop monitoring methods using satellite observations across three growing seasons.”'],result:['FINDING · PAGE 2','“Under the test split, the calibrated model reduced error by 18 percent relative to the uncalibrated baseline.”'],limit:['SCOPE NOTE · PAGES 1 AND 2','“Independent replication will be needed before applying these results to another region.”']};
const scene=document.getElementById('scene'),map=document.getElementById('evidence-map'),button=document.getElementById('toggle'),label=document.getElementById('source-label'),excerpt=document.getElementById('source-text'),mode=document.getElementById('mode');
const nodes=[...map.querySelectorAll('button')];
function select(k){map.dataset.selected=k;nodes.forEach(n=>n.setAttribute('aria-pressed',String(n.dataset.source===k)));[label.textContent,excerpt.textContent]=sources[k];}
const workspace=document.getElementById('reader-workspace');
const track=document.getElementById('obs-track'),hero=track.querySelector('.hero'),hint=document.getElementById('scroll-hint');
const reduce=matchMedia('(prefers-reduced-motion: reduce)');
const leaves=['front','mid','back'].map(n=>scene.querySelector('.paper.'+n));
const state=[
  [[-50,-50,21,-18,-13,1],[-125,-39,7,0,-5,.75]],
  [[-76,-42,25,-11,-24,1],[-139,-44,0,0,-16,.73]],
  [[-23,-45,26,-13,14,1],[-113,-41,0,0,3,.73]]
];
let travel=0,stickyTop=0,hasScroll=false,staticOpen=false,open=false,raf=0,last=-1;
const clamp=x=>Math.min(1,Math.max(0,x));
const ease=x=>{x=clamp(x);return x*x*(3-2*x)};
function setAccessible(next){
 if(open===next)return;
 if(!next&&map.contains(document.activeElement))button.focus({preventScroll:true});
 open=next; map.inert=!next; button.setAttribute('aria-expanded',String(next));
 button.firstElementChild.textContent=next?'Refold the paper':'Show the evidence map';
 if(next){select(map.dataset.selected||'result');}
 else{nodes.forEach(n=>n.setAttribute('aria-pressed','false'));label.textContent='SAMPLE PAPER';excerpt.textContent=hasScroll?'Scroll to see the paper unfold into methods, findings and limitations.':'Open the sample to see the passages behind its findings.';}
}
function render(x){
 if(Math.abs(x-last)<.0001)return;
 last=x; scene.style.setProperty('--progress',x);
 scene.dataset.open=String(x>.76);setAccessible(x>.76);
 mode.textContent=x<.04?'Paper view':x>.94?'Evidence map':'Unfolding the paper';
 if(!hasScroll)return;
 const motion=ease(x/.89), branches=ease((x-.35)/.57), reveal=ease((x-.53)/.37);
 scene.style.setProperty('--orbit-opacity',Math.max(0,1-x*1.7));
 scene.style.setProperty('--map-opacity',reveal);
 scene.style.setProperty('--map-drift', (1-reveal)*15+'px');
 scene.style.setProperty('--wire-offset',1-branches);
 // Keep the wire fan visible before the label cards have completely arrived.
 scene.style.setProperty('--crease',-42*Math.sin(Math.PI*motion)+'deg');
 scene.style.setProperty('--crease-opacity',Math.sin(Math.PI*motion)*.92);
 leaves.forEach((leaf,i)=>{
   const t=ease((x-i*.045)/(.9-i*.02));
   const v=state[i][0].map((a,j)=>a+(state[i][1][j]-a)*t);
   const lift=Math.sin(Math.PI*t);
   leaf.style.transform=`translate(${v[0]}%, ${v[1]-lift*(i===0?8:4)}%) translateZ(${lift*(i===0?52:24)}px) rotateX(${v[2]-lift*(i===0?14:6)}deg) rotateY(${v[3]+lift*(i===0?27:-17)}deg) rotateZ(${v[4]}deg) scale(${v[5]})`;
 });
}
function frame(){
 raf=0;
 if(!track.offsetHeight)return;
 render(hasScroll?clamp((stickyTop+workspace.getBoundingClientRect().top-track.getBoundingClientRect().top)/travel):Number(staticOpen));
}
function requestFrame(){if(!raf)raf=requestAnimationFrame(frame)}
function layout(){
 if(!track.offsetHeight)return;
 const vh=workspace.clientHeight;
 hasScroll=!reduce.matches&&vh>=500;
 track.dataset.scroll=String(hasScroll);
 if(hasScroll){
    travel=Math.round(Math.max(340,Math.min(720,vh*.8)));
    stickyTop=Math.min(0,vh-hero.offsetHeight-8);
    track.style.setProperty('--travel',travel+'px');track.style.setProperty('--sticky-top',stickyTop+'px');
    track.parentElement.style.setProperty('--tail',Math.max(190,vh-hero.offsetHeight-stickyTop+58)+'px');
    hint.textContent='Scroll to unfold · scroll back to refold';
 }else{
    track.style.removeProperty('--travel');track.style.removeProperty('--sticky-top');
    leaves.forEach(l=>l.style.removeProperty('transform'));
    scene.style.removeProperty('--crease');scene.style.removeProperty('--crease-opacity');
    hint.textContent='Open the map to explore the example';
    if(!open)excerpt.textContent='Open the sample to see the passages behind its findings.';
 }
 last=-1;requestFrame();
}
function navigate(next){
 if(!hasScroll){staticOpen=next;requestFrame();return;}
 const start=workspace.scrollTop+track.getBoundingClientRect().top-workspace.getBoundingClientRect().top-stickyTop;
 const target=next?start+travel:start;
 workspace.scrollTo({top:target,behavior:'smooth'});
}
button.addEventListener('click',()=>navigate(!open));
nodes.forEach(n=>n.addEventListener('click',()=>select(n.dataset.source)));
map.addEventListener('keydown',e=>{if(e.key==='Escape'){button.focus({preventScroll:true});navigate(false);}});
workspace.addEventListener('scroll',requestFrame,{passive:true});
addEventListener('resize',layout,{passive:true});
reduce.addEventListener('change',()=>{staticOpen=open;layout();});
new MutationObserver(()=>{if(!document.getElementById('stateUpload').hidden)layout();}).observe(document.getElementById('stateUpload'),{attributes:true,attributeFilter:['hidden']});
layout();

})();
