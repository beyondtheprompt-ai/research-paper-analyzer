import {PAGE_LIMIT,BYTE_LIMIT,TEXT_LIMIT,normalize,matchesFor,readingBrief} from './evidence.mjs';
import {positionedLines,sectionBlocks,imageRegions} from './page-structure.mjs';
const onHome=Boolean(document.getElementById('home-pdf'));
const by=id=>document.getElementById(onHome?'home-'+id:id);
const fileInput=by('pdf'),sampleButton=by('sample'),desk=by('desk'),status=by('status'),canvas=by('canvas');
const briefProvider=document.querySelector('meta[name="fieldnotes-ai-brief"]')?.content;
let briefRequest=null;
let pdfjs,engine,task,renderTask,doc,pages=[],page=1,activeItem,openSeq=0,renderSeq=0,clipped=false,mode='original',paintedPage=null,visualSeq=0;
const privacyOptions={
 enableXfa:false,isEvalSupported:false,disableFontFace:true,stopAtErrors:true,
 useWasm:false,useSystemFonts:false,useWorkerFetch:false,maxImageSize:16777216,
 canvasMaxAreaInBytes:33554432,
 standardFontDataUrl:new URL('./pdfjs/standard_fonts/',import.meta.url).href,
 cMapUrl:new URL('./pdfjs/cmaps/',import.meta.url).href,cMapPacked:true,
};
const msg=(s,error=false)=>{status.dataset.error=String(error);status.textContent=s;if(onHome)status.hidden=!s;};
function getEngine(){
 if(!engine)engine=import('./pdfjs/pdf.min.mjs').then(m=>{m.GlobalWorkerOptions.workerSrc=new URL('./pdfjs/pdf.worker.min.mjs',import.meta.url).href;return m;}).catch(()=>{engine=null;throw new Error('The PDF reader could not load. Try a current browser, or open the sample demo.');});
 return engine;
}
function resetUI(){
 if(briefRequest)briefRequest.abort();briefRequest=null;
 if(onHome&&by('liveBrief')){by('liveBrief').hidden=true;by('briefConsent').checked=false;by('makeBrief').disabled=true;by('briefStatus').textContent='';by('briefOutput').replaceChildren();}
 ++renderSeq;++visualSeq;paintedPage=null;setMode('original');
 renderTask?.cancel();renderTask=null;
 desk.hidden=true;canvas.width=0;canvas.height=0;canvas.removeAttribute('style');
 by('filename').textContent='';by('stats').textContent='';by('pageText').textContent='';
 by('visuals').replaceChildren();by('visuals').hidden=true;
 by('matches').replaceChildren();by('reset').hidden=true;by('query').value='';activeItem=null;
 doc=null;pages=[];clipped=false; page=1;
 const previous=task;task=null;
 return previous?.destroy().catch(()=>{});
}
async function openPDF(bytes,name,seq){
 if(seq!==openSeq)return;
 if(bytes.length>BYTE_LIMIT)throw new Error('Choose a PDF no larger than 20 MB.');
 const signature=new TextDecoder().decode(bytes.subarray(0,1024));
 if(!signature.includes('%PDF-'))throw new Error('This file is not a readable PDF.');
 task=pdfjs.getDocument({data:bytes,...privacyOptions});
 const live=task;
 // No password is stored or submitted. Locked files are not opened in this reader.
 live.onPassword=()=>{if(seq===openSeq){++openSeq;void resetUI();msg('This PDF is password-protected. Open an unlocked copy.',true)}};
 const opened=await live.promise;
 if(seq!==openSeq)return;
 if(opened.numPages<1||opened.numPages>PAGE_LIMIT)throw new Error('Choose a PDF with 1–100 pages.');
 doc=opened;
 let used=0,readable=0;
 for(let i=1;i<=doc.numPages;i++){
  const original=await opened.getPage(i);if(seq!==openSeq)return;
  let lines=[],rows=[];
  if(used<TEXT_LIMIT){
   const content=await original.getTextContent();if(seq!==openSeq)return;
   rows=positionedLines(content.items,original.getViewport({scale:1}).transform);
   lines=rows.map(r=>r.text);
  }
  const remaining=Math.max(0,TEXT_LIMIT-used);
  const full=normalize(lines.join(' '));
  const text=full.slice(0,remaining);
  if(text.length<full.length||(!remaining&&i>1)){clipped=true;lines=[];rows=[]}
  used+=text.length;if(text.length>=25)readable++;
  pages.push({page:i,lines,text,rows});
  if(i%8===0)msg('Indexing PDF text: '+i+' of '+opened.numPages+' pages…');
 }
 by('filename').textContent=name;
 by('stats').textContent=opened.numPages+' '+(opened.numPages===1?'page':'pages')+' · '+readable+' with searchable text'+(clipped?' · search index capped':'');
 by('query').disabled=readable===0;by('search').querySelector('button').disabled=readable===0;
 desk.hidden=false;renderBrief();
 if(onHome&&briefProvider&&readable){by('liveBrief').hidden=false;}
 const painted=await showPage(1);
 if(seq!==openSeq||painted!==true)return;
 msg(readable?'PDF ready. Nothing was uploaded.':'No usable text was found. You can view the pages, but scanned or image-only PDFs need OCR.');
 if(onHome){by('filename').focus({preventScroll:true});desk.scrollIntoView({block:'start',behavior:'instant'});}
}
async function start(getBytes,name){
 const seq=++openSeq;await resetUI();if(seq!==openSeq)return;
 msg('Opening your PDF in this browser…');
 try{pdfjs=await getEngine();if(seq!==openSeq)return;const bytes=await getBytes();if(seq===openSeq)await openPDF(bytes,name,seq);}
 catch(e){if(seq!==openSeq)return; await resetUI();if(seq!==openSeq)return;
 msg(e instanceof Error&&/^(Choose|This file|The sample|The PDF reader)/.test(e.message)?e.message:'Couldn’t open this PDF. Try another unlocked copy.',true);}
}
function display(items,title,empty,note){
 const matches=by('matches'),heading=document.createElement('h4');heading.textContent=title;
 matches.replaceChildren(heading);activeItem=null;
 if(!items.length){const text=document.createElement('p');text.textContent=empty;matches.append(text)}
 else{
  const ul=document.createElement('ul');
  for(const hit of items){const li=document.createElement('li'),button=document.createElement('button'),label=document.createElement('strong'),snippet=document.createElement('span');
   button.type='button';button.setAttribute('aria-pressed','false');label.textContent=hit.label;snippet.append(document.createTextNode(hit.parts[0]));
   if(hit.parts[1]){const mark=document.createElement('mark');mark.textContent=hit.parts[1];snippet.append(mark)}
   snippet.append(document.createTextNode(hit.parts[2]));button.append(label,snippet);li.append(button);ul.append(li);
   button.onclick=()=>{
    activeItem?.setAttribute('aria-pressed','false');activeItem=button;button.setAttribute('aria-pressed','true');
    setMode('original');void showPage(hit.page);
    if(matchMedia('(max-width:740px)').matches){by('page-title').focus({preventScroll:true});by('pagePane').scrollIntoView({block:'start',behavior:'instant'})}
   };
  }
  matches.append(ul);
 }
 if(note){const p=document.createElement('p');p.textContent=note;matches.append(p);}
}
function renderBrief(){
 by('reset').hidden=true;
 display(readingBrief(pages),'Reading brief','No recognizable methods, results, or limitations headings were found. Try searching for a phrase.','This view quotes text under recognized headings. It does not generate or interpret findings.');
}
async function showPage(target){
 if(!doc)return;
 const token=++renderSeq;const current=doc;renderTask?.cancel();renderTask=null;
 page=target;by('pageNumber').textContent=target+' / '+current.numPages;
 by('prev').disabled=target<=1;by('next').disabled=target>=current.numPages;
 paintedPage=null; ++visualSeq;by('visuals').replaceChildren();by('visuals').hidden=true;
 renderStructured(pages[target-1]?.rows??[],target);
 by('pagePane').removeAttribute('data-render-error');
 try{
  const original=await current.getPage(target);if(token!==renderSeq)return;
  const p=original.getViewport({scale:1});
  const available=Math.max(120,Math.min(800,by('pagePane').clientWidth-28));
  const zoom=Math.min(available/p.width,1440/p.height);
  const density=Math.min(devicePixelRatio||1,2);
  const viewport=original.getViewport({scale:zoom});
  canvas.width=Math.max(1,Math.ceil(viewport.width*density));canvas.height=Math.max(1,Math.ceil(viewport.height*density));
  canvas.style.width=viewport.width+'px';canvas.style.height='auto';
  canvas.setAttribute('aria-label','Rendered page '+target);
  const job=original.render({canvas,viewport,transform:[density,0,0,density,0,0],annotationMode:pdfjs.AnnotationMode.DISABLE});
  renderTask=job;
  await job.promise;
  if(token!==renderSeq)return false;
  paintedPage={original,viewport:original.getViewport({scale:1}),target};
  if(mode==='reading')void showVisuals();
  return true;
 }catch(e){if(token!==renderSeq||e?.name==='RenderingCancelledException')return;canvas.width=0;canvas.height=0;msg('This page could not be drawn. Try Reading view for its extracted text.',true);}
}
function renderStructured(rows,currentPage){
 const el=by('pageText');el.replaceChildren();
 const blocks=sectionBlocks(rows);
 if(!blocks.length){const notice=document.createElement('p');notice.textContent='No readable text was extracted from this page. Use Original page for scans, artwork, and the exact layout.';el.append(notice);return;}
 for(const block of blocks){
  const names={title:['h4','doc-title'],heading:['h5','doc-heading'],label:['p','doc-label'],caption:['p','doc-caption'],paragraph:['p','doc-body']};
  if(block.type==='list'){
   const list=document.createElement('ul');list.className='doc-list';
   for(const item of block.items){const li=document.createElement('li');li.textContent=item;list.append(li);}
   el.append(list);
  }else{const [tag,cls]=names[block.type],node=document.createElement(tag);node.className=cls;node.textContent=block.text;el.append(node);}
 }
}
function setMode(next){
 mode=next;const reading=next==='reading';
 by('readingView').setAttribute('aria-pressed',String(reading));
 by('originalView').setAttribute('aria-pressed',String(!reading));
 by('originalSheet').hidden=reading;by('readingSheet').hidden=!reading;
 if(reading)void showVisuals();
}
async function showVisuals(){
 const value=paintedPage;
 if(mode!=='reading'||!value||!canvas.width)return;
 const seq=++visualSeq, section=by('visuals');section.hidden=true;section.replaceChildren();
 try{
  const ops=await value.original.getOperatorList();
  if(seq!==visualSeq||mode!=='reading'||paintedPage!==value)return;
  const v=value.viewport, found=imageRegions(ops,pdfjs.OPS,v.transform,v.width,v.height);
  if(!found.length)return;
  const title=document.createElement('h4');title.textContent='Pictures from page '+value.target;
  const note=document.createElement('p');note.textContent='Cropped from the original page. Vector charts, tables, and other layouts remain in Original page.';
  const grid=document.createElement('div');grid.className='imageGrid';
  found.forEach((b,i)=>{
   const srcX=Math.floor(b.x*canvas.width),srcY=Math.floor(b.y*canvas.height);
   const srcW=Math.min(canvas.width-srcX,Math.max(1,Math.round(b.width*canvas.width)));
   const srcH=Math.min(canvas.height-srcY,Math.max(1,Math.round(b.height*canvas.height)));
   if(srcW<1||srcH<1)return;
   const figure=document.createElement('figure'), thumb=document.createElement('canvas'), caption=document.createElement('figcaption');
   const fit=Math.min(1,700/Math.max(srcW,srcH));
   thumb.width=Math.max(1,Math.round(srcW*fit));thumb.height=Math.max(1,Math.round(srcH*fit));
   thumb.setAttribute('role','img');thumb.setAttribute('aria-label','Embedded picture '+(i+1)+' cropped from page '+value.target);
   thumb.getContext('2d').drawImage(canvas,srcX,srcY,srcW,srcH,0,0,thumb.width,thumb.height);
   caption.textContent='Picture '+(i+1)+' · page '+value.target;figure.append(thumb,caption);grid.append(figure);
  });
  if(grid.childElementCount){section.append(title,note,grid);section.hidden=false;}
 }catch{/* A figure preview is optional. The complete original remains available. */}
}
by('readingView').addEventListener('click',()=>setMode('reading'));
by('originalView').addEventListener('click',()=>setMode('original'));
function choose(file){
 if(!file)return;
 if(!/\.pdf$/i.test(file.name)){msg('Choose a PDF file. Other file types are not supported.',true);return;}
 if(file.size>BYTE_LIMIT){msg('Choose a PDF no larger than 20 MB.',true);return;}
 void start(async()=>new Uint8Array(await file.arrayBuffer()),file.name);
}
fileInput.addEventListener('change',()=>{const file=fileInput.files?.[0];fileInput.value='';choose(file);});
sampleButton?.addEventListener('click',()=>void start(async()=>{
 const res=await fetch(new URL('./sample.pdf',import.meta.url));
 if(!res.ok)throw new Error('The sample PDF could not be loaded.');
 return new Uint8Array(await res.arrayBuffer());
},'Sample: Calibrating crop forecasts'));
const dropArea=document.querySelector('[data-local-drop]');
if(dropArea){
 const files=e=>Array.from(e.dataTransfer?.types??[]).includes('Files');
 for(const event of ['dragenter','dragover'])dropArea.addEventListener(event,e=>{
  if(!files(e))return;
  e.preventDefault();e.stopPropagation();dropArea.classList.add('is-dragging');
  if(e.dataTransfer)e.dataTransfer.dropEffect='copy';
 });
 dropArea.addEventListener('dragleave',e=>{e.stopPropagation();if(!(e.relatedTarget instanceof Node)||!dropArea.contains(e.relatedTarget))dropArea.classList.remove('is-dragging');});
 dropArea.addEventListener('drop',e=>{
  e.preventDefault();e.stopPropagation();dropArea.classList.remove('is-dragging');
  const incoming=e.dataTransfer?.files;
  if(incoming?.length===1)choose(incoming[0]);
  else msg('Drop one PDF at a time.',true);
 });
}
by('clear').addEventListener('click',()=>{++openSeq;void resetUI();msg('PDF closed and cleared.');fileInput.focus();if(onHome)dropArea?.scrollIntoView({block:'nearest',behavior:'instant'});});
by('search').addEventListener('submit',e=>{
 e.preventDefault();if(!doc)return;
 const q=normalize(by('query').value);if(q.length<2)return;
 const hits=matchesFor(pages,q);
 by('reset').hidden=false;
 display(hits.items,hits.total+' '+(hits.total===1?'match':'matches')+' across '+hits.pages+' '+(hits.pages===1?'page':'pages'),'No exact phrase matches. Try a shorter phrase.',
 [hits.total>hits.items.length?'Showing the first '+hits.items.length+' matches.':'',clipped?'Only the first '+TEXT_LIMIT.toLocaleString()+' text characters were indexed.':''].filter(Boolean).join(' '));
});
by('reset').addEventListener('click',()=>{by('query').value='';renderBrief();by('query').focus();});
by('prev').addEventListener('click',()=>{if(page>1){activeItem?.setAttribute('aria-pressed','false');void showPage(page-1);}});
by('next').addEventListener('click',()=>{if(doc&&page<doc.numPages){activeItem?.setAttribute('aria-pressed','false');void showPage(page+1);}});
let resizeTimer;addEventListener('resize',()=>{clearTimeout(resizeTimer);resizeTimer=setTimeout(()=>{if(doc&&!desk.hidden)void showPage(page)},160)},{passive:true});
fileInput.disabled=false;
if(sampleButton)sampleButton.disabled=false;

if(onHome&&briefProvider&&by('liveBrief')){
 const consent=by('briefConsent'),make=by('makeBrief'),s=by('briefStatus'),out=by('briefOutput');
 by('briefProvider').textContent="I agree to send extracted text to this private server and selected passages to "+briefProvider+" for this analysis. The original PDF stays in this browser. Do not send confidential material without permission.";
 consent.onchange=()=>{make.disabled=!consent.checked||Boolean(briefRequest);};
 const downloadBrief=(brief)=>{
  const lines=['# Fieldnotes reading brief','',by('filename').textContent,''];
  if(brief.question)lines.push(brief.question.kind==='author_aim'?'## Study aim (authors’ words)':'## Study question',brief.question.text,'Source: PDF page '+brief.question.source.page,'');
  if(brief.note)lines.push(brief.note,'');
  brief.findings.forEach((f,i)=>{
   lines.push('## '+(i+1)+'. '+f.finding,'');
   if(f.why)lines.push('Why it matters (interpretation): '+f.why,'');
   lines.push('Source: PDF page '+f.source.page,'> '+f.source.excerpt,'');
   if(f.limit_source)lines.push('Where the evidence stops: '+f.limit,'Source: PDF page '+f.limit_source.page,'> '+f.limit_source.excerpt,'');
  });
  if(brief.stated_limits?.length){lines.push('## Author-stated limitations','');brief.stated_limits.forEach(src=>lines.push('PDF page '+src.page,'> '+src.excerpt,''));}
  if(brief.visual_refs?.length){lines.push('## Figures and tables to check (not interpreted)','');brief.visual_refs.forEach(src=>lines.push('- '+src.label+' · PDF page '+src.page));}
  const url=URL.createObjectURL(new Blob([lines.join('\n')],{type:'text/markdown;charset=utf-8'}));
  const a=document.createElement('a');a.href=url;a.download='fieldnotes-reading-brief.md';a.click();setTimeout(()=>URL.revokeObjectURL(url),800);
 };
 const add=(parent,tag,value,cls)=>{const el=document.createElement(tag);if(value)el.textContent=value;if(cls)el.className=cls;parent.append(el);return el;};
 const jump=(parent,src,caption)=>{
   if(!src||!Number.isSafeInteger(src.page)||src.page<1||src.page>pages.length)return;
   const b=add(parent,'button',caption+' · Page '+src.page,'live-source');b.type='button';
   b.onclick=()=>{setMode('original');void showPage(src.page);by('page-title').focus({preventScroll:true});by('pagePane').scrollIntoView({block:'start',behavior:'instant'});};
 };
 const evidence=(parent,src)=>{
   if(!src)return;
   const d=add(parent,'details',null,'live-quote');add(d,'summary','Exact supporting passage · Page '+src.page);add(d,'blockquote',src.excerpt);
   jump(d,src,'See original page');
 };
 make.onclick=async()=>{
  if(!doc||!consent.checked||briefRequest)return;
  const rec=new AbortController();briefRequest=rec;const current=openSeq;make.disabled=true;out.replaceChildren();
  s.textContent='Checking the paper and verifying candidate findings…';
  try{
   const text=pages.map(p=>p.lines.length?p.lines.join('\n'):p.text);
   const response=await fetch('/api/workbench/brief',{method:'POST',signal:rec.signal,headers:{'Content-Type':'application/json'},body:JSON.stringify({pages:text,consent:true})});
   const b=await response.json();
   if(!response.ok)throw new Error(b.error||'Brief unavailable.');
   if(current!==openSeq||rec.signal.aborted)return;
   const cov=b.coverage;add(out,'p',cov.text_pages+' of '+cov.pages+' pages had readable text; '+cov.covered_pages+' contributed candidate passages.','live-meta');
   add(out,'h4',b.question?.kind==='author_aim'?'Study aim (authors’ words)':'What did the study ask?');add(out,'p',b.question?.text||'No research question passed the evidence check.');
   evidence(out,b.question?.source);
   if(b.note)add(out,'p',b.note,'live-meta');
   for(const [i,f] of b.findings.entries()){
    const c=add(out,'article',null,'live-card');
    add(c,'h4',(i+1)+'. What the authors found');add(c,'p',f.finding,'live-headline');
    if(f.why){add(c,'h5','Why it matters (interpretation)');add(c,'p',f.why);}
    add(c,'h5','Where the evidence stops');add(c,'p',f.limit||'No supporting limitation was found. Don’t generalize beyond the reported test.');
    evidence(c,f.source);if(f.limit_source)evidence(c,f.limit_source);jump(c,f.source,'Inspect finding');
   }
   if(b.stated_limits?.length){
    const limits=add(out,'article',null,'live-card');
    add(limits,'h4','Limitations the authors state');
    b.stated_limits.forEach(item=>evidence(limits,item));
   }
   if(b.visual_refs.length){
    const lead=add(out,'article',null,'live-card');add(lead,'h4','Figures and tables to check');
    add(lead,'p','These are page references for manual review, not results read from the chart or table.');
    for(const ref of b.visual_refs)jump(lead,ref,ref.label);
   }
   add(out,'p','The model checks whether each quote supports the finding, but it can be wrong. Verify the original page before relying on a claim.','live-meta');
   if(b.findings.length){
    const save=add(out,'button','Download brief (.md)','live-source');
    save.type='button';save.onclick=()=>downloadBrief(b);
   }
   s.textContent=b.findings.length?'Reading brief ready.':'No finding passed the evidence checks.';
  }catch(e){if(current===openSeq&&!rec.signal.aborted)s.textContent=e.message||'No AI brief was generated.';}
  finally{if(briefRequest===rec){briefRequest=null;make.disabled=!consent.checked;}}
 };
}
