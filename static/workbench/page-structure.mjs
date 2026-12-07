// Reflow positioning and typography without summarizing or generating any text.
const clean=s=>s.replace(/\s+/gu,' ').trim();
const identity=[1,0,0,1,0,0];
export const multiply=(a,b)=>[
 a[0]*b[0]+a[2]*b[1],a[1]*b[0]+a[3]*b[1],
 a[0]*b[2]+a[2]*b[3],a[1]*b[2]+a[3]*b[3],
 a[0]*b[4]+a[2]*b[5]+a[4],a[1]*b[4]+a[3]*b[5]+a[5]
];
export function positionedLines(items,viewport=identity){
 const lines=[];let row=null;
 const flush=()=>{if(row?.text.trim())lines.push({...row,text:clean(row.text)});row=null;};
 for(const t of items){
  if(typeof t.str!=='string'||!Array.isArray(t.transform))continue;
  if(!t.str.trim()){
   if(row&&t.str)row.text+=t.str;
   if(t.hasEOL)flush();
   continue;
  }
  const a=multiply(viewport,t.transform),x=a[4],y=a[5],size=Math.max(1,Math.hypot(a[2],a[3])||Number(t.height)||10);
  if(![x,y,size].every(Number.isFinite))continue;
  const gap=row?x-row.right:0;
  if(row&&(Math.abs(y-row.y)>Math.max(2,size*.22)||gap>Math.max(38,size*3.4)||x<row.x-size*.6))flush();
  if(!row)row={text:'',x,y,right:x,size};
  const addSpace=row.text&&!/\s$/u.test(row.text)&&!/^\s/u.test(t.str)&&x-row.right>size*.10;
  row.text+=(addSpace?' ':'')+t.str;
  row.right=Math.max(row.right,x+Math.abs(Number(t.width)||0));
  row.size=Math.max(row.size,size);
  if(t.hasEOL)flush();
 }
 flush();
 return lines;
}
const bullet=/^(?:[•●▪◦‣–]\s*|[-*]\s+)(.+)$/u;
const numbered=/^(?:\d+(?:\.\d+)*\.?|[IVX]+\.)\s+\p{L}/u;
const named=/^(?:abstract|introduction|methods?|methodology|materials and methods|results?|discussion|limitations|conclusion|references|acknowledg(?:e)?ments)$/iu;
const caption=/^(?:fig(?:ure)?\.?|table|chart)\s+[A-Z]?\d+(?:[.:]|\s|-)/iu;
const terminal=/[.!?]["'’”)]?$/u;
function upper(t){return /\p{Lu}/u.test(t)&&!(/\p{Ll}/u.test(t));}
function bodySize(rows){
 const count=new Map();
 for(const l of rows){if(l.text.length>=12){const k=Math.round(l.size*2)/2;count.set(k,(count.get(k)||0)+Math.min(l.text.length,110));}}
 return [...count].sort((a,b)=>b[1]-a[1]||a[0]-b[0])[0]?.[0]||11;
}
function kind(l,body){
 const t=l.text,small=t.length<115;
 if(bullet.test(t))return 'bullet';
 if(caption.test(t))return 'caption';
 if(upper(t)&&small&&l.size<body*1.2)return 'label';
 if(small&&(named.test(t)||(numbered.test(t)&&t.length<96&&!terminal.test(t)&&l.size>=body*.97)))return 'heading';
 if(t.length<150&&l.size>=body*1.25)return l.size>=body*1.63?'title':'heading';
 return 'paragraph';
}
function separate(a,b,body){
 if(!a||b.y<a.y-2)return true;
 const dy=b.y-a.y;
 if(dy<1.5&&Math.abs(a.x-b.x)>body*2)return true;
 return dy>Math.max(body,Math.min(a.size,b.size))*1.90;
}
export function sectionBlocks(rows){
 const body=bodySize(rows),out=[];let previous=null,active=null;
 for(const row of rows){
  const l={...row,text:clean(row.text)};
  if(!l.text)continue;
  const type=kind(l,body),breakBefore=separate(previous,l,body);
  const headingFlow=active&&['heading','title','label'].includes(active.type)&&!breakBefore&&
    Math.abs(previous.size-l.size)<Math.max(1.8,previous.size*.12)&&Math.abs(previous.x-l.x)<body*1.2&&
    l.y-previous.y<previous.size*1.48&&!terminal.test(previous.text)&&!numbered.test(l.text)&&
    (active.type===type||(active.type==='label'&&type==='paragraph'&&!/\p{Ll}/u.test(l.text)));
  if(headingFlow){active.text+=' '+l.text;previous=l;continue;}
  if(type==='bullet'){
   const raw=l.text.match(bullet)[1];const prev=active?.type==='list'&&!breakBefore;
   if(!prev){active={type:'list',items:[]};out.push(active);}
   active.items.push(raw);
  }else if(type==='paragraph'&&active?.type==='list'&&!breakBefore&&l.x>=previous.x-body*.7){
   active.items[active.items.length-1]+=' '+l.text;
  }else if(type==='paragraph'&&active?.type==='paragraph'&&!breakBefore){
   active.text+=' '+l.text;
  }else{active={type:type==='paragraph'?'paragraph':type,text:l.text};out.push(active);}
  previous=l;
 }
 return out;
}
export function imageRegions(ops,codes,viewport,w,h){
 let m=identity,stack=[],found=[];
 const project=mat=>{
  const a=multiply(viewport,mat);
  const xs=[a[4],a[4]+a[0],a[4]+a[2],a[4]+a[0]+a[2]];
  const ys=[a[5],a[5]+a[1],a[5]+a[3],a[5]+a[1]+a[3]];
  const l=Math.max(0,Math.min(...xs)),t=Math.max(0,Math.min(...ys)),r=Math.min(w,Math.max(...xs)),b=Math.min(h,Math.max(...ys));
  if(![l,t,r,b].every(Number.isFinite))return;
  const x=l/w,y=t/h,width=(r-l)/w,height=(b-t)/h,area=width*height;
  if(width<.09||height<.05||area<.012||area>.92)return;
  if(!found.some(v=>Math.abs(x-v.x)<.015&&Math.abs(y-v.y)<.015&&Math.abs(width-v.width)<.025&&Math.abs(height-v.height)<.025))found.push({x,y,width,height});
 };
 for(let i=0;i<ops.fnArray.length&&found.length<24;i++){
  const op=ops.fnArray[i],a=ops.argsArray[i]??[];
  if(op===codes.save)stack.push(m);
  else if(op===codes.restore||op===codes.paintFormXObjectEnd||op===codes.endGroup)m=stack.pop()??identity;
  else if(op===codes.transform&&a.length===6)m=multiply(m,a);
  else if(op===codes.paintFormXObjectBegin||op===codes.beginGroup){stack.push(m);const t=op===codes.beginGroup?a[0]?.matrix:a[0];if(t?.length===6)m=multiply(m,t);}
  else if(op===codes.paintImageXObject||op===codes.paintInlineImageXObject)project(m);
  else if(op===codes.paintInlineImageXObjectGroup)for(const v of (a[1]??[]).slice(0,24))if(v.transform?.length===6)project(multiply(m,v.transform));
  else if(op===codes.paintImageXObjectRepeat){const [,sx,sy,xy]=a;for(let j=0;xy&&j+1<xy.length&&j<48;j+=2)project(multiply(m,[sx,0,0,sy,xy[j],xy[j+1]]));}
 }
 return found.sort((a,b)=>a.y-b.y||a.x-b.x).slice(0,6);
}
