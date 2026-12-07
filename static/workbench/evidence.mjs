export const PAGE_LIMIT=100, BYTE_LIMIT=20*1024*1024, TEXT_LIMIT=450_000;
export const normalize = s => s.replace(/\s+/gu,' ').trim();
const escapePattern=s=>s.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
export function matchesFor(pages,query,max=40){
 const term=normalize(query);
 if(term.length<2||term.length>160)return {items:[],pages:0,total:0};
 const needle=new RegExp(escapePattern(term),'giu');
 const items=[];let total=0, matchedPages=0;
 for(const {page,text} of pages){
  needle.lastIndex=0;
  let matchedPage=false;
  for(const m of text.matchAll(needle)){
   matchedPage=true;total++;
   if(items.length>=max)continue;
   const i=m.index,n=m[0].length,before=text.slice(Math.max(0,i-82),i),after=text.slice(i+n,i+n+108);
   items.push({page,label:'Page '+page,parts:[(i>82?'…':'')+before,m[0],after+(i+n+108<text.length?'…':'')]});
  }
  if(matchedPage)matchedPages++;
 }
 return {items,pages:matchedPages,total};
}
export function readingBrief(pages){
 const out=[];
 const labels=[['Methods',/^(?:(?:\d+(?:\.\d+)*\s*[.)/:\-]?|[IVX]+\.)\s*)?(?:research design|materials (?:and|&) methods|methods?|methodology|experimental setup)$/iu],
 ['Results',/^(?:(?:\d+(?:\.\d+)*\s*[.)/:\-]?|[IVX]+\.)\s*)?(?:reported results|results(?: (?:and|&) discussion)?|findings|evaluation results)$/iu],
 ['Limitations',/^(?:(?:\d+(?:\.\d+)*\s*[.)/:\-]?|[IVX]+\.)\s*)?(?:limitations|study limitations|threats to validity)$/iu]];
 for(const [label,rule] of labels){
  for(const p of pages){
   const i=p.lines.findIndex(l=>rule.test(normalize(l)));
   if(i<0)continue;
   const rest=[];
   for(const line of p.lines.slice(i+1)){
    const v=normalize(line);
    if(labels.some(([,r])=>r.test(v))||/^(?:conclusions?|abstract|references|acknowledgments|discussion)$/iu.test(v))break;
    rest.push(v);
    if(normalize(rest.join(' ')).length>=280)break;
   }
   const text=normalize(rest.join(' '));
   if(text.length>=28){const cut=text.slice(0,300);out.push({page:p.page,label:label+' · page '+p.page,parts:[cut+(text.length>300?'…':''),'','']});break}
  }
 }
 return out;
}
