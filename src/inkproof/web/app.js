'use strict';
(()=>{
const pristine=document.documentElement.cloneNode(true);
pristine.querySelector('#payload').textContent='';
// All document strings stay in text nodes or pass through esc(). Images are
// self-contained PNGs. A static report never sends a request.
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const paths = {
  spot:'M21 12a9 9 0 11-18 0 9 9 0 0118 0M7 12l3 3 7-7',
  list:'M4 6h16M4 12h16M4 18h16',file:'M6 2h8l5 5v15H5V2zM14 2v6h5M9 12h6M9 16h5',
  folder:'M3 6V4h7l2 3h9v3M3 6v13h16l3-9H6l-3 9',
  undo:'M9 5l-6 6 6 6M3 11h11a6 6 0 016 6v2',redo:'M15 5l6 6-6 6m6-6H10a6 6 0 00-6 6v2',
  help:'M22 12a10 10 0 11-20 0 10 10 0 0120 0M9 9a3 3 0 116 0c0 3-3 2-3 5M12 17h.01',
  download:'M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5',
  close:'M6 6l12 12M6 18 18 6',search:'M18 10a7.5 7.5 0 11-15 0 7.5 7.5 0 0115 0M16 16l5 5',
  up:'M6 15l6-6 6 6',down:'M6 9l6 6 6-6',left:'M15 6l-6 6 6 6',right:'M9 6l6 6-6 6',
  type:'M4 7V4h16v3M12 4v16M8 20h8',layers:'M2 8l10-5 10 5-10 5zM2 12l10 5 10-5M2 16l10 5 10-5',
  heat:'M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6zM14 17h6M17 14v6',
  minus:'M5 12h14',plus:'M5 12h14M12 5v14',fit:'M9 3H3v6m12-6h6v6M3 15v6h6m6 0h6v-6M15 12a3 3 0 11-6 0 3 3 0 016 0',
  expand:'M14 4h6v6m-6 0 6-6M10 20H4v-6m6 0-6 6',
  sliders:'M3 7h3m4 0h11M3 17h11m4 0h3M10 7a2 2 0 11-4 0 2 2 0 014 0M18 17a2 2 0 11-4 0 2 2 0 014 0',
  check:'M4 12l5 5L20 6',pen:'M15 5l4 4M4 20l5-1L21 7l-4-4L5 15z',
  flag:'M12 3 2 21h20zM12 9v5M12 17h.01',abstain:'M12 2 2 12l10 10 10-10zM9 12h6',
  arrow:'M4 12h16m-6-6 6 6-6 6',compare:'M3 7h17l-4-4M21 17H4l4 4',
  eye:'M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12M15 12a3 3 0 11-6 0 3 3 0 016 0',
  code:'M8 6l-6 6 6 6m8-12 6 6-6 6m-3-14-2 16',copy:'M9 9h12v12H9zM5 15H3V3h12v2'
};
function icon(id,n=17){
  return `<svg width="${n}" height="${n}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[id] || paths.file}"/></svg>`;
}
for(const el of document.querySelectorAll('[data-ic]'))el.insertAdjacentHTML('afterbegin',icon(el.dataset.ic));
const live = document.documentElement.dataset.live==='true' && location.protocol==='http:' && ['127.0.0.1','localhost'].includes(location.hostname);
const nameOf = {flag:'Flagged',abstain:'Undecided',supported:'Supported',done:'Reviewed'};
const rank = {flag:0,abstain:1,supported:2};
let report, all, page, focus, chosen, work, zoom=1, fitMode=true;
let view='source', lens='overlay', reading=0, imageData, selected, history, rowByKey;
let cycle=0,paint=0, timer=0, pending=false, bySource=false;
const pages=new Map();
const reviewKey=(p,id)=>JSON.stringify([p,id]);
const editable=f=>f.text!==undefined && f.kind!=='region';
const displayed=f=>f.text===undefined?undefined:history.values.get(reviewKey(f.page,f.ids[0]));
const lookup=f=>rowByKey.get(reviewKey(f.page,f.ids[0]));
const label=f=>(f.kind==='point'||f.kind==='number'||f.kind==='text'||f.kind==='region'||f.kind==='blank'||f.kind==='omission')
  ? (lookup(f)?.label || f.ids[0] || 'Unclaimed ink') : f.kind[0].toUpperCase()+f.kind.slice(1);
const literal=f=>f.text===undefined?f.ids.join(' · '):f.text;
const status=f=>(f.text!==undefined && displayed(f))?'done':f.status;
const score=f=>f.evidence.review_score ?? (f.status==='flag'?1:0);
const say=message=>{$('live').textContent=message;};
function reviewState(log){
  const undo=[],redo=[];
  for(const event of log){
    if(event.action==='undo' && undo.length)redo.push(undo.pop());
    else if(event.action==='redo' && redo.length)undo.push(redo.pop());
    else if(event.action==='edit'||event.action==='keep'){undo.push(event);redo.length=0;}
    else throw new Error('Invalid review history.');
  }
  return {values:new Map(undo.map(e=>[reviewKey(e.page,e.id),e])),undo,redo};
}
function validate(r){
  if(!r || r.schema!=='inkproof.report/1'||!Array.isArray(r.pages)||!r.pages.length||r.pages.length>50)throw new Error('Choose an InkProof report with embedded pages.');
  let count=0;
  const unique=new Set(), keys=new Set(), fields=new Map();
  for(const p of r.pages){
    if(unique.has(p.page)||p.page<1||!Array.isArray(p.relations))throw new Error('Invalid page index or relations.');
    unique.add(p.page);
    if(!p.image?.startsWith('data:image/png;base64,')||!Array.isArray(p.words)||!Array.isArray(p.findings))throw new Error('This viewer needs a full report with embedded page images.');
    const [w,h]=p.size;
    if(![w,h,p.page].every(Number.isSafeInteger)||w<1||h<1||w*h>35000000)throw new Error('Invalid page dimensions.');
    count+=w*h;
    for(const word of p.words){
      const key=reviewKey(p.page,word.id);
      if(fields.has(key)||typeof word.id!=='string'||typeof word.text!=='string')throw new Error('Invalid claim.');
      fields.set(key,word.text);
    }
    for(const f of p.findings){
      if(!Object.hasOwn(rank,f.status)||typeof f.kind!=='string'||!Array.isArray(f.ids)||typeof f.key!=='string'||f.page!==p.page||!f.evidence)throw new Error('Invalid finding.');
      if(keys.has(f.key)||f.ids.some(id=>!fields.has(reviewKey(f.page,id)))||
         (f.text!==undefined && f.text!==fields.get(reviewKey(f.page,f.ids[0]))))throw new Error('Unknown or inconsistent field reference.');
      keys.add(f.key);
      const [x,y,r,b]=f.box;
      if(![x,y,r,b].every(Number.isSafeInteger)||x<0||y<0||x>=r||y>=b||r>w||b>h)throw new Error('Invalid source coordinates.');
    }
  }
  if(count>90000000 || !r.pages.some(p=>p.findings.length))throw new Error('No displayable findings, or document too large.');
  if(!Array.isArray(r.reviews))throw new Error('Missing review history.');
  for(const event of r.reviews){
    if(event.action!=='edit'&&event.action!=='keep')continue;
    const key=reviewKey(event.page,event.id);
    if(!fields.has(key)||typeof event.text!=='string'||event.text.length>256||
       (event.action==='keep'&&fields.get(key)!==event.text))throw new Error('Invalid review decision.');
  }
  reviewState(r.reviews);
  if("spotcheck" in r)InkCheck.resume(r);
}
function activate(r){
  validate(r);
  report=r;bySource=false;pages.clear();selected=null;page=null;imageData=null;view='source';lens='overlay';
  rowByKey=new Map();
  for(const p of r.pages)for(const w of p.words)rowByKey.set(reviewKey(p.page,w.id),w);
  all=r.pages.flatMap(p=>p.findings).sort((a,b)=>rank[a.status]-rank[b.status]||score(b)-score(a)||a.page-b.page);
  $('spotButton').hidden=!InkCheck.pool(r).length;
  $('spotButton').lastChild.textContent=r.spotcheck?'Resume spot check':'Spot check';
  $('title').textContent=r.title;
  document.title=String(r.title)+' · InkProof';
  $('sample').hidden=!r.example?.intervention && !['archive','wells','birr'].includes(r.example?.kind);
  $('sample').textContent=r.example?.kind==='wells'?'Explore cases':r.example?.kind==='birr'?'Test the reading':'Try blind';
  $('search').value='';
  $('filter').innerHTML=['all','flag','abstain','supported','done'].map(k=>`<option value="${k}">${nameOf[k]||'All findings'}</option>`).join('');
  history=reviewState(r.reviews);
  focus=(r.example?.target && all.find(f=>f.ids[0]===r.example.target&&!displayed(f)))||all.find(f=>!displayed(f))||all[0];
  refresh();
  selectItem(focus,true);
}
function refresh(){
  history=reviewState(report.reviews);
  $('undo').disabled=!history.undo.length;
  $('redo').disabled=!history.redo.length;
  const reviewable=all.filter(editable);
  const count=reviewable.filter(f=>displayed(f)).length,total=reviewable.length;
  $('progress').textContent=total?count+' of '+total+' reviewed':'Layout only';
  $('percent').textContent=(total?Math.round(100*count/total):0)+'%';
  $('meter').max=Math.max(1,total);$('meter').value=count;
  $('total').textContent=report.pages.reduce((n,p)=>n+p.words.length,0)+' fields';
  for(const el of $('filter').options){
    const n=el.value==='all'?all.length:all.filter(f=>status(f)===el.value).length;
    el.textContent=(nameOf[el.value]||'All findings')+' ('+n+')';
  }
  renderQueue();
}
function statusIcon(s){
  return s==='supported'?'<span class="dot"></span>':`<span class="${s}">${icon(s==='done'?'check':s,14)}</span>`;
}
function renderQueue(){
  const search=$('search').value.toLowerCase().trim(), filter=$('filter').value;
  work=all.filter(f=>(filter==='all'||status(f)===filter) && [label(f),literal(f),f.page,f.evidence.proposal,displayed(f)?.text,f.kind].join(' ').toLowerCase().includes(search));
  let html='';
  $('order').lastChild.textContent=bySource?'Page order':'Ranked findings';
  $('order').title=bySource?'Sort by priority':'Sort by source position';
  if(bySource){
    const position=new Map();
    for(const p of report.pages)p.words.forEach((w,i)=>position.set(reviewKey(p.page,w.id),i));
    work.sort((a,b)=>a.page-b.page||(position.get(reviewKey(a.page,a.ids[0]))??Infinity)-(position.get(reviewKey(b.page,b.ids[0]))??Infinity));
  }
  for(const state of (bySource?['page']:['flag','abstain','supported','done'])){
    const group=bySource?work:work.filter(f=>status(f)===state);
    if(!group.length)continue;
    if(!bySource)html+=`<h3>${nameOf[state]} · ${group.length}</h3>`;
    for(const f of group){
      const w=displayed(f),value=w?.text??literal(f);
      const show=(report.pages.length>1?'p'+f.page+' · ':'') + label(f);
      html+=`<button class="row" title="${esc(show+' · '+value)}" data-key="${esc(f.key)}" aria-current="${focus===f}" aria-label="${esc(nameOf[status(f)]+' '+show+' '+value)}">${statusIcon(status(f))}<span>${esc(show)}</span><span class="value">${esc(value||'∅')}</span></button>`;
    }
  }
  $('queue').innerHTML=html||'<p class="empty">No matches in this view.</p>';
  $('prev').disabled=$('next').disabled=!work.length;
}
function scrollToRow(){
  const row=$('queue').querySelector('[aria-current=true]');
  if(!row)return;
  const q=$('queue'),bounds=q.getBoundingClientRect(),a=row.getBoundingClientRect();
  if(a.top<bounds.top||a.bottom>bounds.bottom)q.scrollTop+=a.top-bounds.top-bounds.height/3;
}
function step(d){
  if(!work.length)return;
  const filtered=bySource?work:['flag','abstain','supported','done'].flatMap(s=>work.filter(f=>status(f)===s));
  let i=filtered.indexOf(focus);
  selectItem(filtered[i<0?0:(i+d+filtered.length)%filtered.length]);
}
function showRail(open){
  $('rail').classList.toggle('open',open);$('veil').hidden=!open;$('menu').setAttribute('aria-expanded',open);
  if(open)$('search').focus();
}
function setPage(delta){
  const available=report.pages.filter(p=>p.findings.length);
  const target=available[available.indexOf(page)+delta];
  if(target?.findings.length)selectItem(target.findings[0],true);
}
function getImage(uri){
  if(typeof uri!=='string'||!uri.startsWith('data:image/png;base64,'))return Promise.reject(new Error('Invalid embedded image.'));
  const im=new Image();im.src=uri;
  return im.decode().then(()=>im);
}
function buffer(width,height){
  const c=document.createElement('canvas');c.width=width;c.height=height;return c;
}
function subimage(im,box){
  const [x,y,r,b]=box,c=buffer(r-x,b-y);
  c.getContext('2d').drawImage(im,x,y,r-x,b-y,0,0,r-x,b-y);return c;
}
function values(c){
  const rgba=c.getContext('2d').getImageData(0,0,c.width,c.height).data;
  const data=new Uint8Array(c.width*c.height);
  for(let i=0;i<data.length;i++)data[i]=rgba[4*i];
  return data;
}
function pngCanvas(im){
  const c=buffer(im.width,im.height);c.getContext('2d').drawImage(im,0,0);return c;
}
async function selectItem(f,reset=false){
  const nonce=++cycle;
  focus=f;reading=0;
  const next=report.pages.find(p=>p.page===f.page),changed=page!==next;
  page=next;chosen=null;showRail(false);
  selected=lookup(f);
  if(changed||reset){fitMode=true;zoom=1;imageData=null;}
  resetAlign();edit(false);
  if(matchMedia('(max-width:800px)').matches && scrollY>40)window.scrollTo(0,0);
  for(const el of $('queue').querySelectorAll('[data-key]'))el.setAttribute('aria-current',el.dataset.key===f.key);
  scrollToRow();
  const idx=report.pages.indexOf(page);
  $('pageNo').textContent='Page '+page.page+(report.pages.length>1?' · '+(idx+1)+' of '+report.pages.length:'');
  $('pgprev').disabled=!report.pages.slice(0,idx).some(p=>p.findings.length);
  $('pgnext').disabled=!report.pages.slice(idx+1).some(p=>p.findings.length);
  $('position').textContent=f.box.join(', ')+' px';
  $('load').hidden=!!imageData;
  renderEvidence();
  try{
    const current=page;
    if(!pages.has(current))pages.set(current,getImage(current.image));
    const im=await pages.get(current);
    if(nonce!==cycle)return;
    if(im.width!==current.size[0]||im.height!==current.size[1])throw new Error('The embedded page dimensions are inconsistent.');
    imageData=im;
    const source=subimage(im,f.box);
    const rasters=await Promise.all((f.evidence.rasters||[]).map(s=>s?getImage(s).then(pngCanvas):null));
    if(nonce!==cycle)return;
    chosen={source,rasters};
    if(!rasters[0])lens='source';
    else if(reset)lens='overlay';
    $('load').hidden=true;
    updateLens();renderLinks();
    if(changed||reset||view!=='source')renderPage();
    if(reset && ['archive','wells','birr'].includes(report.example?.kind) && [report.example.target,report.example.missed].includes(f.ids[0])){
      fitMode=false;zoom=Math.max(.2,Math.min(2,$('scroll').clientWidth/560,$('scroll').clientHeight/210));
    }
    sizePage();if(!fitMode)centerSelection();
    say(label(f)+', '+nameOf[status(f)]+'. '+f.reason);
  }catch(err){fail(err);}
}
function sizePage(){
  if(!imageData)return;
  const stage=$('scroll'),padding=parseFloat(getComputedStyle(stage).paddingLeft)*2;
  const [w,h]=page.size;
  if(fitMode)zoom=Math.min((stage.clientWidth-padding)/w,(stage.clientHeight-padding)/h);
  zoom=Math.max(0.008,Math.min(zoom,16));
  $('paper').style.width=Math.round(w*zoom)+'px';
  $('paper').style.height=Math.round(h*zoom)+'px';
  $('zoom').textContent=Math.round(zoom*100)+'%';
  $('zoom').title=fitMode?'Actual size':'Fit page';
}
function centerSelection(){
  const [l,t,r,b]=focus.box,el=$('scroll');
  el.scrollLeft=(l+r)*zoom/2-el.clientWidth/2+16;
  el.scrollTop=(t+b)*zoom/2-el.clientHeight/2+16;
}
function zoomBy(mult){
  fitMode=false;zoom=Math.max(0.02,Math.min(16,zoom*mult));sizePage();centerSelection();
}
function renderLinks(){
  const [w,h]=page.size;
  $('links').innerHTML=page.findings.filter(f=>f.text!==undefined||f===focus||!f.ids.length).map(f=>{
    const [x,y,r,b]=f.box;
    const title=label(f)+' · '+(displayed(f)?.text??literal(f));
    return `<button class="hit ${status(f)} ${f.text===undefined?'geometry':''}" data-key="${esc(f.key)}" tabindex="-1" aria-label="${esc(title)}" title="${esc(title)}" aria-current="${f===focus}" style="left:${x/w*100}%;top:${y/h*100}%;width:${(r-x)/w*100}%;height:${(b-y)/h*100}%"></button>`;
  }).join('');
  if(focus.text===undefined && focus.ids.length>1){
    for(const id of focus.ids){
      const word=rowByKey.get(reviewKey(focus.page,id));
      if(!word)continue;
      const [x,y,r,b]=word.box;
      const outline=document.createElement('span');
      outline.className='anchorBox';
      outline.style.cssText='left:'+x/w*100+'%;top:'+y/h*100+'%;width:'+(r-x)/w*100+'%;height:'+(b-y)/h*100+'%';
      $('links').append(outline);
    }
  }
}
function rgbCanvas(w,h,at){
  const c=buffer(w,h),ctx=c.getContext('2d'),im=ctx.createImageData(w,h);
  for(let i=0;i<w*h;i++){
    const rgb=at(i);
    im.data[i*4]=rgb[0];im.data[i*4+1]=rgb[1];im.data[i*4+2]=rgb[2];im.data[i*4+3]=255;
  }
  ctx.putImageData(im,0,0);return c;
}
function comparedRegion(f){
  const scope=f.evidence.comparison?.models?.scope;
  if(!scope)return null;
  return scope.map((v,i)=>v-f.box[i%2]);
}
function overlay(src,render,mode,blend=.5,dx=0,dy=0,paper=255,scope=null){
  const {width:w,height:h}=src;
  if(!render||render.width!==w||render.height!==h)return src;
  const adjusted=buffer(w,h),ctx=adjusted.getContext('2d');
  ctx.fillStyle='rgb('+[paper,paper,paper].join(',')+')';ctx.fillRect(0,0,w,h);ctx.drawImage(render,dx,dy);
  const s=values(src),t=values(adjusted);
  return rgbCanvas(w,h,i=>{
    if(scope&&(i%w<scope[0]||i%w>=scope[2]||Math.floor(i/w)<scope[1]||Math.floor(i/w)>=scope[3])){
      const gray=mode==='heat'?255:s[i];return [gray,gray,gray];
    }
    const a=Math.max(0,(paper-s[i])/255),b=Math.max(0,(paper-t[i])/255);
    if(mode==='heat'){
      const diff=Math.min(1,Math.abs(a-b)*3.6);
      return [255-52*diff,255-226*diff,255-194*diff];
    }
    const u=a*Math.min(1,2*(1-blend)),v=b*Math.min(1,2*blend);
    // Common ink stays black. Only the unpaired fractions are chromatic.
    const shared=Math.min(u,v),scan=Math.min(1,Math.max(0,u-v)*1.8),print=Math.min(1,Math.max(0,v-u)*1.8);
    return [255-234*shared-248*scan-29*print,255-231*shared-160*scan-225*print,255-225*shared-22*scan-200*print];
  });
}
async function renderPage(){
  if(!imageData)return;
  const seq=++paint,cv=$('page'),[w,h]=page.size;
  cv.width=w;cv.height=h;
  const ctx=cv.getContext('2d'),im=imageData;
  ctx.drawImage(im,0,0);
  for(const btn of document.querySelectorAll('[data-view]'))btn.setAttribute('aria-pressed',btn.dataset.view===view);
  if(view==='source')return;
  if(view==='heat'){ctx.fillStyle='rgba(255,255,255,.55)';ctx.fillRect(0,0,w,h);}
  for(const f of page.findings){
    if(f.text===undefined||f.kind==='region')continue;
    const [x,y,r,b]=f.box;
    if(view==='text'){
      const val=displayed(f)?.text??f.text;
      const fs=(b-y)*.83;
      ctx.fillStyle='white';ctx.fillRect(x,y,r-x,b-y);
      ctx.font='500 '+fs+'px "IBM Plex Sans"';ctx.textBaseline='middle';ctx.textAlign='center';
      ctx.fillStyle=status(f)==='flag'?'#a32438':status(f)==='done'?'#20673e':'#193c6d';
      ctx.fillText(val,(x+r)/2,(y+b)/2,r-x);
    }else if(f.evidence.rasters?.[0]){
      const base=await getImage(f.evidence.rasters[f===focus?reading:0]||f.evidence.rasters[0]);
      if(seq!==paint||im!==imageData)return;
      const block=overlay(subimage(im,f.box),base,view,.5,0,0,f.evidence.comparison?.models?.paper,comparedRegion(f));
      ctx.drawImage(block,x,y);
    }
  }
}
function witnessPixels(){
  const rec=focus.evidence.comparison?.witness;
  if(!rec)return null;
  const [l,t,r,b]=rec.box;
  if(![l,t,r,b].every(Number.isSafeInteger)||l<focus.box[0]||r>focus.box[2]||t<focus.box[1]||b>focus.box[3]||r<=l||b<=t||(r-l)*(b-t)>1000000)return null;
  const [x,a,d]=rec.planes.map(s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0)));
  const area=(r-l)*(b-t);
  if(x.length!==area||a.length!==area||d.length!==area)return null;
  let delta=new Int32Array(x.length),gap=0,maximum=0;
  for(let i=0;i<x.length;i++){
    delta[i]=(x[i]-a[i])**2-(x[i]-d[i])**2;
    maximum=Math.max(maximum,Math.abs(delta[i]));gap+=delta[i];
  }
  if(gap!==rec.metrics.gap)return null;
  return {rec,x,a,d,w:r-l,h:b-t,delta,gap,maximum};
}
function gainImage(){
  const result=buffer(chosen.source.width,chosen.source.height),ctx=result.getContext('2d');
  ctx.drawImage(chosen.source,0,0);
  ctx.fillStyle='rgb(255 255 255/.78)';ctx.fillRect(0,0,result.width,result.height);
  const p=witnessPixels();
  if(!p)return result;
  const tile=rgbCanvas(p.w,p.h,i=>{
    const strength=Math.sqrt(Math.abs(p.delta[i])/Math.max(1,p.maximum)),bg=199+56*p.x[i]/255;
    const hue=p.delta[i]>0?[0,79,197]:[212,27,50];
    return hue.map(c=>bg*(1-strength)+c*strength);
  });
  ctx.drawImage(tile,p.rec.box[0]-focus.box[0],p.rec.box[1]-focus.box[1]);
  return result;
}
function drawInset(ctx,image,w,h,mainRight,area){
  const [x,y,r,b]=area;
  const side=Math.max(image.height*Math.min(0.75,(h-18)/image.height), Math.floor(Math.min(h-24,(w-mainRight)*.75)));
  const z=Math.max(1,Math.floor(side/Math.max(r-x,b-y)));
  const sw=(r-x)*z,sh=(b-y)*z,start=Math.floor(w-sw-32),top=Math.floor((h-sh)/2);
  if(sw<=0||sh<=0||start<mainRight+16||z<3)return;
  ctx.beginPath();ctx.moveTo(mainRight+8,h*.5);ctx.lineTo(start-14,h*.5);
  ctx.lineTo(start-19,h*.5-4);ctx.moveTo(start-14,h*.5);ctx.lineTo(start-19,h*.5+4);
  ctx.strokeStyle='#b1bbc2';ctx.lineWidth=1.1;ctx.stroke();
  ctx.imageSmoothingEnabled=false;ctx.drawImage(image,x,y,r-x,b-y,start,top,sw,sh);
  ctx.strokeStyle='#9faab4';ctx.lineWidth=1;ctx.strokeRect(start-.5,top-.5,sw+1,sh+1);
  ctx.strokeStyle='rgba(24,42,64,.12)';ctx.beginPath();
  for(let i=1;i<r-x;i++){ctx.moveTo(start+i*z+.5,top);ctx.lineTo(start+i*z+.5,top+sh);}
  for(let i=1;i<b-y;i++){ctx.moveTo(start,top+i*z+.5);ctx.lineTo(start+sw,top+i*z+.5);}
  ctx.lineWidth=.75;ctx.stroke();
}

function lensCanvas(target){
  if(!chosen)return;
  const {source,rasters}=chosen;
  const rect=target.getBoundingClientRect();
  const dpr=window.devicePixelRatio||1;
  target.width=Math.max(1,Math.round(rect.width*dpr));target.height=Math.max(1,Math.round(rect.height*dpr));
  const ctx=target.getContext('2d');ctx.scale(dpr,dpr);
  const w=rect.width,h=rect.height;
  const cmp=focus.evidence.comparison;
  let image;
  if(lens==='gain')image=gainImage();
  else if(lens==='overlay')image=overlay(source,rasters[reading],'overlay',Number($('mix').value)/100,+$('dx').value,+$('dy').value,cmp?.models?.paper,comparedRegion(focus));
  else image=source;
  const scale=Math.max(.001,Math.min((w-36)/image.width,(h-8)/image.height));
  const inset=Boolean(w>=495 && focus.status==='flag' && cmp?.visible_difference && (cmp.box[2]-cmp.box[0])<source.width*.45 && image.width*scale<w*.6);
  const dx=Math.max(8,(w-image.width*scale-(inset?Math.min(w*.27,h*1.25):0))/2),dy=(h-image.height*scale)/2;
  ctx.fillStyle=lens==='source'?'#fafbfb':'white';ctx.fillRect(0,0,w,h);
  ctx.imageSmoothingEnabled=scale<3;ctx.drawImage(image,dx,dy,scale*image.width,scale*image.height);
  if(cmp?.box && focus.status==='flag' && cmp.visible_difference){
    const [a,b,c,d]=cmp.box;
    const left=dx+(a-focus.box[0])*scale,top=dy+(b-focus.box[1])*scale,width=(c-a)*scale,height=(d-b)*scale;
    ctx.strokeStyle='#135cab';ctx.lineWidth=1.5;ctx.beginPath();
    for(const [x,y,s,t] of [[left,top,1,1],[left+width,top,-1,1],[left,top+height,1,-1],[left+width,top+height,-1,-1]]){
      ctx.moveTo(x+Math.min(width/3,8)*s,y);ctx.lineTo(x,y);ctx.lineTo(x,y+Math.min(height/3,8)*t);
    }
    ctx.stroke();
    if(inset)drawInset(ctx,image,w,h,dx+image.width*scale,[a-focus.box[0],b-focus.box[1],c-focus.box[0],d-focus.box[1]]);
  }
}
function updateLens(){
  const present=Boolean(chosen?.rasters[0]);
  if(!present)lens='source';
  if(lens==='gain'&&!focus.evidence.comparison?.witness)lens=present?'overlay':'source';
  for(const btn of document.querySelectorAll('[data-lens]')){
    btn.disabled=btn.dataset.lens==='overlay'?!present:btn.dataset.lens==='gain'&&!focus.evidence.comparison?.witness;
    btn.setAttribute('aria-pressed',btn.dataset.lens===lens);
  }
  $('mixrow').hidden=$('align').hidden=lens!=='overlay';
  if(lens!=='overlay')$('adjust').hidden=true;
  $('detailTitle').textContent=lens==='gain'?'Pixel evidence':lens==='overlay'?'Registered detail':'Source detail';
  $('legend').innerHTML=lens==='source'?'Original pixels':lens==='gain'?'<span style="--key:var(--inkred)">Favors input</span><span style="--key:var(--scan)">Favors alternative</span>':
     `<span style="--key:var(--scan)">Source</span><span style="--key:var(--inkred)">${reading?'Alternative':'Input'}</span>`;
  $('mixout').textContent=$('mix').value+'%';
  for(const k of ['dx','dy'])$(k+'out').textContent=$(k).value+' px';
  lensCanvas($('lens'));
}
function resetAlign(){
  $('dx').value=$('dy').value='0';$('mix').value='50';$('adjust').hidden=true;
}
function fact(name,value){
  return `<div class="fact"><span>${esc(name)}</span><span>${esc(value)}</span></div>`;
}
function accordion(name,body){
  return `<details><summary>${esc(name)}${icon('right')}</summary>${body}</details>`;
}
function choice(label,text,idx){
  return `<button class="choice ${text.length>7?'long':''}" aria-pressed="${reading===idx}" data-reading="${idx}"><span>${label}</span><b>${esc(text||'∅')}</b></button>`;
}
function lead(f){
  const info=f.evidence;
  if(info.challenge)return info.challenge.kind==='opening'?'The stroke is open':'A faint mark at the edge';
  if(info.ownership)return 'Shared ink in these boxes';
  if(report.example?.kind==='wells' && report.example.missed===f.ids[0])return 'An incorrect support';
  if(report.example?.kind==='birr'&&report.example.target===f.ids[0])return 'A missed decimal point';
  if(f.kind==='point')return report.example?.target===f.ids[0]?'A point read as a dash':'Check the separator';
  if(report.example?.target && report.example.target===f.ids[0])return 'A missing decimal point';
  if(report.example?.control && report.example.control===f.ids[0])return 'The second 147';
  if(info.outside)return 'Ink outside the box';
  if(f.kind==='blank')return 'No visible text';
  if(f.kind==='omission'||f.kind==='unclaimed')return 'Unclaimed ink';
  if(f.kind==='field')return 'Extracted field';
  if(f.kind==='link')return 'Diagram connection';
  if(f.kind==='cell')return 'Table position';
  if(f.kind==='order')return 'Reading order';
  if(f.kind==='script')return 'Script position';
  if(f.kind==='region')return 'Layout anchor';
  if(f.status==='flag')return 'Conflicting readings';
  if(f.status==='supported')return 'Visual agreement';
  return 'Insufficient evidence';
}
function renderEvidence(){
  const f=focus,e=f.evidence,cmp=e.comparison,r=displayed(f),example=report.example;
  const engines=[...(example?.engines||[]),example?.later_reader].filter(o=>o?.predictions[f.ids[0]]);
  const s=status(f),name=esc(label(f));
  const archive=example?.kind==='archive',birr=example?.kind==='birr',wells=example?.kind==='wells';
  const anError=wells&&example.missed===f.ids[0];
  const target=!!example?.target && example.target===f.ids[0],control=!!example?.control && example.control===f.ids[0];
  const caption=target&&wells?'Both engines reported 4. A point to the left makes the printed number ten times smaller. Inspect the mark before deciding.':
    anError?'The submitted 5.87 is a planted error. The source reads 5.37. InkProof favored the wrong digit, even under every stability check. Inspect the openings in the 3.':
    target&&birr?'Three readers saw 197. A raised point before the 1 makes the printed entry a thousand times smaller. Check how few samples could change the result.':
    target&&archive?'A compact mark sits between the 8 and the last 0. It appears where the rest of the table predicts a raised point.':target?'A faint mark precedes the 1. If it is a decimal, the extracted delay is 1,000 times too large.':
    control?'This delay has the same three digits as A3, without the leading mark.':f.reason;
  let body=`<div class="line"><span class="status ${s}">${icon(s==='done'||s==='supported'?'check':s,16)}${nameOf[s]}</span><span class="meta">${name}</span></div><h2>${esc(lead(f))}</h2><p class="intro">${esc(caption)}</p>`;
  if(e.challenge){
    const c=e.challenge;
    body+='<section class="extraEvidence"><h3>Guarded review</h3>'+fact('Original assessment',nameOf[c.original_status])+
      fact('Inspect this reading',c.alternative)+
      (c.test?.source?'<button id="otherTest" class="comparelink">Inspect the challenge '+icon('right')+'</button>':'<p class="small">Use a detailed report to inspect the challenge.</p>')+
      '<p class="small">The original reconstruction is preserved below. The new test makes no automatic edit.</p></section>';
  }
  if(e.ownership){
    body+='<section class="extraEvidence"><h3>Guarded review</h3>'+fact('Original assessment',nameOf[e.ownership.original_status])+
      fact('Without contested strokes',nameOf[e.ownership.remeasured_status])+
      fact('Shared pixels per field',e.ownership.shared_ink_pixels.join(', '))+'</section>';
  }
  if(cmp?.labels?.length===2 && e.rasters?.[1]){
    body+=`<div class="readings">${choice(wells&&f.page===2?'Submitted':'Extracted',cmp.labels[0],0)}${icon('arrow',20)}${choice('Alternative',cmp.labels[1],1)}</div>
      <p class="small">Select a reading to inspect its reconstruction.</p>`;
  }else if(f.text!==undefined){body+=fact('Extracted',literal(f)||'∅');}
  if(birr&&target)body+='<button id="birrStudy" class="comparelink">Change a single sample '+icon('right')+'</button>';
  if(wells&&(target||anError))body+='<button id="wellStudy" class="comparelink">'+(target?'Vary the point contrast':'Trace the open strokes')+icon('right')+'</button>';
  if((live&&['number','point'].includes(f.kind)&&f.box[2]-f.box[0]<=512)||(target&&example?.ranking)){
    body+='<button id="rankReadings" class="comparelink">'+(live?'Rank alternative readings':'Compare the font fit')+icon('right')+'</button>';
  }
  if(['point','number'].includes(f.kind)&&/[0-9]/.test(f.text||'')&&f.box[2]-f.box[0]<=256&&f.box[3]-f.box[1]<=128&&String(f.text).replace(/[^0-9]/g,'').length<=12)
    body+='<button id="positionTest" class="comparelink">Test point placement '+icon('right')+'</button>';
  if(wells&&f.page===2)body+='<p class="small">Controlled trial. The submitted text can differ from both original readings.</p>';
  if(e.forecast)body+='<button id="forecastLink" class="comparelink">Cover this cell and predict the mark '+icon('right')+'</button>';
  if(f.kind==='point')body+='<p class="small">Only the separator is compared. Unchanged digits are shown for context.</p>';
  if(r && f.text!==undefined)body+=`<section><h3>Review decision</h3>${fact(r.action==='keep'?'Kept':'Edited',r.text||'∅')}<p class="small">Evidence refers to the original entry.</p></section>`;
  if(r && r.action==='edit' && f.text!==undefined && live)body+='<button id="recheck" class="comparelink">Recheck edited text '+icon('right')+'</button>';
  if(engines.length){
    body+='<section><h3>'+(engines.every(o=>o.predictions[f.ids[0]].text===engines[0].predictions[f.ids[0]].text)?'Extractor agreement':'Extractor readings')+'</h3><div class="model head"><span>Engine</span><span>Text</span><span>Score</span></div>';
    for(const o of engines){
      const v=o.predictions[f.ids[0]];
      body+=`<div class="model" title="${esc(o.version)}"><span>${esc(o.name)}</span><span>${esc(v.text)}</span><span>${v.score==null?'—':Number(v.score).toFixed(3)}</span></div>`;
    }
    body+='<p class="small">Raw scores on different scales. No score enters the visual check.</p>';
    if((archive||birr)&&engines[0].predictions[f.ids[0]].glyph_scores?.length)body+=fact('Weakest PP character',Math.min(...engines[0].predictions[f.ids[0]].glyph_scores).toFixed(3));
    if(example?.intervention&&(target||control))body+=`<button class="comparelink" id="twins">Compare A3 and B1 ${icon('compare')}</button>`;
    body+='</section>';
  }
  if(cmp?.witness){
    const stat=cmp.witness.metrics;
    const verdict=stat.gap>0?'Alternative':stat.gap<0?'Extracted':'Tie';
    body+=`<section><h3>Pixel comparison</h3>${fact('Closer fit',verdict)}${fact('Stable under shifts and blur',cmp.stable?'Yes':'No')}${fact('Pixels to tie or reverse · nominal',stat.flip_pixels)}${birr&&target&&example.samples?fact("Samples · any tested blend",example.samples.grid.lower):''}
      <button class="comparelink" id="sensitivity">Test the pixel evidence ${icon('right')}</button>
      <button class="comparelink" id="proofCrop">How much can we hide? ${icon('right')}</button></section>`;
  }
  if(e.ranking?.length>1){
    let rows='<p class="small">Lower cost means a better fit in this comparison set. Costs are not probabilities.</p>';
    for(const item of e.ranking)rows+=fact(item.text||'∅',Number(item.cost).toFixed(4));
    body+=accordion('Candidate ranking',rows);
  }
  if(cmp?.models){
    const m=cmp.models,refs=Array.from(new Map([...(m.a||[]),...(m.b||[]),{donors:m.column_donors||[]}].flatMap(a=>a.donors||[]).map(v=>[reviewKey(v.page,v.id)+'|'+v.mark,v])).values());
    let models=fact('Face',m.face)+fact('Fit',m.fit)+fact('Ink / paper',m.dark+' / '+m.paper);
    if(refs.length){
      models+=`<p class="small">${refs.length} reference marks from different regions. Click to inspect.</p><div class="donors">`;
      for(const ref of refs)models+=`<button class="outline" data-reference="${esc(reviewKey(ref.page,ref.id))}">p${esc(ref.page)} · ${esc(ref.id)} [${esc(ref.mark+1)}]</button>`;
      models+='</div>';
    }
    if(cmp.envelope)models+=fact('Fewest changes across all probes',cmp.envelope.uniform_flip_pixels)+fact('Most sensitive setting',cmp.envelope.first_failure);
    if(cmp.probes)models+='<p class="small">Signed squared-error gaps. Positive values favor the alternative.</p>'+Object.entries(cmp.probes).map(([n,v])=>fact(n,String(v))).join('');
    body+=accordion('Reconstruction details',models);
  }
  if(f.text===undefined){
    const links=f.ids.map(id=>rowByKey.get(reviewKey(f.page,id))).filter(Boolean);
    if(links.length){
      body+='<section><h3>Source fields</h3>'+links.map(w=>fact(w.label||w.id,w.text||'∅')).join('')+'</section>';
    }
    if(f.kind==='script')body+=fact('Submitted',e.position)+fact('Detected',e.observed);
    if(f.kind==='field')body+=fact('Submitted value',e.value)+fact('Cited text',e.transcription);
    body+=`<section><h3>Evidence</h3>${fact('Basis',String(e.basis).replaceAll('_',' '))}${fact('Fields',f.ids.join(', ')||'No field')}<details><summary>Measurements ${icon('right')}</summary><pre class="raw">${esc(JSON.stringify(e,null,2))}</pre></details></section>`;
  }
  body+=accordion('Source and coordinates',fact('Page',f.page)+fact('Inspected box',f.box.join(', '))+(f.input_box?fact('Supplied box',f.input_box.join(', ')):'')+fact('Origin','Top left · pixels')+fact('Location',page.localization.replaceAll('_',' '))+
       `<p class="small">SHA-256 of input</p><div class="raw">${esc(report.source.sha256)}</div>`+
       (wells?'<p class="small">USGS Water-Supply Paper 887, page '+(f.page===1?'120':'144')+'. Two cases selected after evaluation. The first page uses PP-OCRv6 readings. The second includes deliberate transcription errors.</p>':birr?'<p class="small">Selected after scoring. Only the punctuation gap is held out. '+esc(example.source_note)+'</p>':archive?'<p class="small">Selected after the first study. The table profile was developed with this example. The frozen verifier abstained. '+esc(example.source_note)+'</p>':example?'<p class="small">Selected synthetic example with deliberately faded punctuation. All readers saw the same crops. Apple Vision ran later. Its selection precludes estimating natural error rates.</p>':''));
  $('evidence').innerHTML=body;
  $('evidence').scrollTop=0;
  $('decisions').hidden=f.text===undefined||f.kind==='region';
  $('reviewNote').textContent=f.text===undefined||f.kind==='region'?'Layout evidence is read-only.':
    r?'Decision recorded · Undo available':'Edits stay in memory until you export.';
}

function pickReading(idx){
  reading=idx;lens='overlay';
  for(const el of document.querySelectorAll('[data-reading]'))el.setAttribute('aria-pressed',Number(el.dataset.reading)===idx);
  resetAlign();updateLens();
  if(view==='heat'||view==='overlay')renderPage();
}
function edit(enabled){
  $('editform').hidden=!enabled;
  $('decisions').hidden=enabled||focus.text===undefined||focus.kind==='region';
  if(enabled){
    $('editText').value=displayed(focus)?.text??focus.evidence.comparison?.labels?.[reading]??literal(focus);
    $('editText').focus();$('editText').select();
    $('reviewNote').textContent='Only your reviewed transcription will change.';
  }else $('reviewNote').textContent=displayed(focus)?'Decision recorded · Undo available':'Edits stay in memory until you export.';
}
function record(action){
  if(action==='edit'&&(/[\x00-\x1f]/.test($('editText').value)||$('editText').value.length>128)){
    $('reviewNote').textContent='Use at most 128 characters on a single line.';return;
  }
  if((action==='undo'&&!history.undo.length)||(action==='redo'&&!history.redo.length))return;
  const event={action};
  if(action==='keep'||action==='edit'){
    if(focus.text===undefined||focus.kind==='region')return;
    Object.assign(event,{page:focus.page,id:focus.ids[0],text:action==='keep'?focus.text:$('editText').value});
  }
  report.reviews.push(event);pending=true;
  edit(false);refresh();renderEvidence();scrollToRow();renderLinks();
  if(view==='text')renderPage();
  say(action==='edit'?'Correction saved':action==='keep'?'Kept the original entry':action==='undo'?'Undone':'Redone');
}
function modal(title,body,wide=false){
  $('modal').classList.remove('challenge','forecast','wells','sampling','tournament','spot','placement','twins');
  $('modalTitle').textContent=title;
  $('modalContent').innerHTML=body;
  $('modal').classList.toggle('wide',wide);
  if(!$('modal').open)$('modal').showModal();
  $('modal').scrollTop=0;
}
function fail(error){
  $('load').hidden=true;
  modal('Could not open this document',`<p class="error">${esc(error.message||error)}</p><button class="outline" id="again">Choose another file</button>`);
  $('again').onclick=openDialog;
}
function revealForecast(item){
  if(!item?.evidence?.forecast)return;
  showForecast({report,item,modal,close:()=>$('modal').close(),proof:cropProof,
    readImage:p=>pages.get(p)||getImage(p.image),jump:f=>selectItem(f,true),icon,esc,download}).catch(fail);
}
function wellChallenge(initial=0){
  showWells({report,initial,modal,proof:cropProof,readImage:p=>pages.get(p)||getImage(p.image),
    open:f=>{$('modal').close();selectItem(f,true);},icon,esc,download}).catch(fail);
}
function birrChallenge(initial=0){
  showBirr({report,initial,modal,proof:cropProof,readImage:p=>pages.get(p)||getImage(p.image),
    open:f=>{$('modal').close();selectItem(f,true);},icon,esc,download}).catch(fail);
}
function challenge(){
  if(report.example?.kind==='birr'){birrChallenge();return;}
  if(report.example?.kind==='wells'){wellChallenge();return;}
  if(report.example?.kind==='archive'){
    revealForecast(all.find(f=>f.ids[0]===report.example.target&&f.evidence.forecast));return;
  }
  if(!report.example?.intervention)return;
  const [a,b]=report.example.intervention.ids;
  const engines=report.example.engines;
  const matched=report.pages[0].words.filter(w=>engines.every(o=>o.predictions[w.id].text===w.text)).length;
  const agreement=engines.map(o=>`<div class="model"><span>${esc(o.name)}</span><span>${esc(o.predictions[a].text)}</span><span>${Number(o.predictions[a].score).toFixed(3)}</span></div>`).join('');
  const peer=engines.map(o=>`<div class="model"><span>${esc(o.name)}</span><span>${esc(o.predictions[b].text)}</span><span>${Number(o.predictions[b].score).toFixed(3)}</span></div>`).join('');
  modal('InkProof · Controlled example',`<div class="introcase">
    <img src="${esc(report.pages[0].image)}" alt="A synthetic relay calibration worksheet with eight channels and three timing values per channel.">
    <div><h3>Two readers agree</h3>
    <p>PP-OCRv6 and Tesseract returned the same text for all ${matched} fields. Look at the delays for A3 and B1.</p>
    <div class="model head"><span>A3 · Delay</span><span>Text</span><span>Score</span></div>${agreement}
    <div class="model head"><span>B1 · Delay</span><span>Text</span><span>Score</span></div>${peer}
    <button class="dark" id="reveal">Check the pixels ${icon('arrow')}</button>
    </div></div><p class="small">These are captured scores on identical source regions in a deliberately difficult synthetic test. These scores use different scales.${report.example.later_reader?' A later Apple Vision run distinguished '+esc(report.example.later_reader.predictions[a].text)+' from '+esc(report.example.later_reader.predictions[b].text)+'.':''}</p>`,true);
  $('modal').classList.add('challenge');
  $('reveal').focus({preventScroll:true});
  $('reveal').onclick=async()=>{
    const f=all.find(r=>r.ids[0]===a);
    if(f)await selectItem(f,true);
    await twins();
  };
}
async function twins(){
  const a=all.find(f=>f.ids[0]===report.example.target),b=all.find(f=>f.ids[0]===report.example.control);
  if(!a||!b)return;
  const im=await pages.get(page);
  const ca=subimage(im,a.box),cb=subimage(im,b.box);
  if(ca.width!==cb.width||ca.height!==cb.height)return;
  const left=values(ca),right=values(cb);
  const count=left.reduce((n,v,i)=>n+Number(v!==right[i]),0);
  const experiment=report.example.intervention;
  const runs=experiment?.conditions;
  const trialNames=['Original','Remove point','Copy point','Swap points'];
  modal('The point both readers missed',`<p>The delays read <b>.147</b> and <b>147</b> ms. Only <strong>${count} pixels</strong> differ between the source crops. The point changes the value by a factor of 1,000.</p>
    ${runs?`<div class="switch trialTabs" aria-label="Pixel transfer experiment">${trialNames.map((t,i)=>`<button data-trial="${i}" aria-pressed="${i===0}">${t}</button>`).join('')}</div>`:''}
    <div class="duo"><div><h3>A3 · Delay</h3><canvas id="twinA" aria-label="A3 source"></canvas><div id="aOutcome"></div></div>
    <div><h3>B1 · Delay</h3><canvas id="twinB" aria-label="B1 source"></canvas><div id="bOutcome"></div></div></div>
    <p class="small" id="intervention" aria-live="polite"></p>
    <div class="line"><button class="outline" id="blink" aria-pressed="false">Highlight differences</button><button class="outline" id="proofA3">Test the original A3</button><button class="dark" id="gotoTwin">Inspect ${focus===a?'B1':'A3'} ${icon('arrow')}</button></div>
    <p class="small">A selected stress test using a fictional worksheet. A3’s point was printed at 30% contrast. A faint spot on a real scan could also be damage.</p>`,true);
  let trial=0,show=false;
  function draw(){
    const run=runs?.[trial];
    const which=run?.source_indices||[0,1];
    const x=which[0]===0?left:right,y=which[1]===0?left:right;
    for(const [id,s,i] of [['twinA',x,0],['twinB',y,1]]){
      const patch=rgbCanvas(ca.width,ca.height,j=>show && x[j]!==y[j] && s[j]<Math.max(x[j],y[j])?[12,89,199]:[s[j],s[j],s[j]]);
      const cv=$(id);cv.width=patch.width*7;cv.height=patch.height*7;
      const ctx=cv.getContext('2d');ctx.imageSmoothingEnabled=false;ctx.drawImage(patch,0,0,cv.width,cv.height);
      const reading=run?.observations?.[i];
      if(reading && Object.hasOwn(nameOf,reading.status)){
        $(i?'bOutcome':'aOutcome').innerHTML=`<span class="status ${reading.status}">${icon(reading.status==='flag'?'flag':reading.status==='supported'?'check':'abstain')}${nameOf[reading.status]}</span> · ${esc(reading.proposal)}`;
      }
    }
    $('blink').disabled=which[0]===which[1];
    $('blink').setAttribute('aria-pressed',show);
    $('blink').textContent=show?'Show original pixels':'Highlight differences';
    if(run)$('intervention').textContent=trial===0?'The original scan. Change just the point above to see the result of rerunning InkProof.':'Edited source · '+run.changed_pixels+' pixels changed. InkProof reran with the original 24 claims. The OCR engines were not rerun.';
    for(const button of document.querySelectorAll('[data-trial]'))button.setAttribute('aria-pressed',+button.dataset.trial===trial);
  }
  draw();
  for(const button of document.querySelectorAll('[data-trial]'))button.onclick=()=>{trial=+button.dataset.trial;show=false;draw();};
  $('blink').onclick=()=>{show=!show;draw();};
  $('proofA3').onclick=()=>cropProof(a);
  $('gotoTwin').onclick=()=>{$('modal').close();selectItem(focus===a?b:a);};
}
function cropProof(focusItem){
  const cmp=focusItem.evidence.comparison;
  if(!cmp?.witness)return;
  const winner=cmp.labels[cmp.preference===1?1:0]||'∅';
  const rival=cmp.labels[cmp.preference===1?0:1]||'∅';
  let test,mode=1,tolerance=0,active;
  modal('How much can we hide?',`<div class="proofheader">
    <div><h3 id="kept"></h3><p id="claimProof" aria-live="polite"></p></div>
    <div id="proofCondition"><label><input type="checkbox" id="tolerate"> Allow ±4 gray levels</label></div></div>
    <div class="proofimages">
    <div><h3>Source</h3><canvas id="proofSource" aria-label="Source comparison region"></canvas></div>
    <div><h3>What stays visible</h3><canvas id="proofWindow" aria-label="Disclosed source pixels"></canvas></div>
    <div><h3>Worst fill at one setting</h3><canvas id="proofAdverse" aria-label="Simulated counterexample or adverse fill"></canvas></div></div>
    <div class="line proofchoices">
      <div class="switch" aria-label="How much of the source to keep"><button id="whole" data-crop="0">All pixels</button><button id="sufficient" data-crop="1">Proof crop</button><button id="trim" data-crop="2">Hide one row</button></div>
      <button id="saveProof" class="dark">Save proof ${icon('download')}</button>
    </div>
    <div class="proofdetails"><h3 id="proofHeading"></h3>
    <p id="proofDetail"></p><div id="proofFacts"></div></div>
    <p class="small">Only these two fixed renderings compete. They were fitted with more of the page visible. The bound cannot certify the transcription, rule out damage or predict a new fit. A proof file includes both readings, their templates and the visible source pixels.</p>
    <p id="proofError" role="alert" class="error"></p>`,true);
  const buttons=[...document.querySelectorAll('[data-crop]')];
  function image(id,source,info,rect,mask=false,outline=false){
    const {w,h}=test;
    const cv=$(id),scale=Math.max(1,Math.floor(Math.min(480/w,390/h)));
    cv.width=scale*w;cv.height=scale*h;
    cv.style.aspectRatio=w+'/'+h;
    const ctx=cv.getContext('2d');ctx.imageSmoothingEnabled=false;
    ctx.drawImage(rgbCanvas(w,h,i=>{
      if(mask&&!info.inside(i))return (Math.floor(i/w)+i%w)%2?[198,208,219]:[218,226,234];
      return [source[i],source[i],source[i]];
    }),0,0,cv.width,cv.height);
    if(scale>14){
      ctx.strokeStyle='rgba(20,35,52,.12)';ctx.lineWidth=1;
      for(let i=1;i<w;i++)ctx.strokeRect(i*scale,0,.1,cv.height);
      for(let j=1;j<h;j++)ctx.strokeRect(0,j*scale,cv.width,.1);
    }
    if(outline){
      const [l,t,r,b]=rect;
      ctx.strokeStyle='#1264c8';ctx.lineWidth=Math.min(4,scale*.6);
      ctx.strokeRect(l*scale+1,t*scale+1,(r-l)*scale-2,(b-t)*scale-2);
    }
  }
  function render(){
    const {w,h,first,sufficient,optimal,area}=test;
    const frame=[0,0,w,h],small=(sufficient||first||frame).slice();
    const canTrim=area(small)>1;
    if(mode===2&&!canTrim)mode=1;
    const trim=small.slice();
    if(trim[3]-trim[1]>1){trim[3]--;$('trim').textContent='Hide one row';}
    else{trim[2]--;$('trim').textContent='Hide one column';}
    const rect=[frame,small,trim][mode];
    active=test.assess(rect);
    const info=active,shown=area(rect),ok=info.floor>0,reversed=info.vertex<=0;
    image('proofSource',test.src,info,rect,false,true);
    image('proofWindow',test.src,info,rect,true);
    image('proofAdverse',info.completion,info,rect,false,true);
    $('kept').textContent=shown.toLocaleString()+' of '+(w*h).toLocaleString()+' pixels visible';
    $('claimProof').textContent=ok?'Every fill of the hidden pixels still favors '+winner+' over '+rival+'.':
      reversed?'The visible pixels leave room for a tie or a reversal.':'All six settings agree. The bound for blends is inconclusive.';
    $('proofHeading').textContent=ok?(optimal&&shown===area(first)?'No smaller rectangle suffices':'A sufficient rectangle'):
      reversed?'One way to break the preference':'No continuous guarantee';
    $('proofHeading').className=ok?'pass':reversed?'flag':'abstain';
    let detail;
    if(ok)detail='The positive margin holds for every shared blend of the original rendering, four half-pixel shifts and a blur. '+(optimal?
      'The minimum area is '+area(first)+' pixels.':'The minimum area is between '+area(first)+' and '+area(sufficient)+' pixels.');
    else if(reversed)detail='The simulated fill on the right '+(info.vertex===0?'ties the two readings':'favors '+rival)+' at '+info.probe+'. The actual source remains unchanged.';
    else detail='A negative cross term alone cannot show that any real blend would reverse the ranking.';
    $('proofDetail').textContent=detail;
    $('proofFacts').innerHTML=fact('Visible box on page',info.absolute.join(', '))+
      fact('Simulated margin · '+info.probe,info.vertex.toLocaleString())+
      fact('Lower bound across blends',info.floor.toLocaleString());
    $('proofError').textContent='';
    $('saveProof').disabled=!ok;
    $('sufficient').disabled=!sufficient&&!first;
    $('sufficient').textContent=sufficient?'Proof crop':'Six settings';
    $('trim').disabled=!canTrim;
    for(const button of buttons)button.setAttribute('aria-pressed',+button.dataset.crop===mode);
  }
  function run(){
    try{
      tolerance=$('tolerate').checked?4:0;
      test=InkWindow.solve(cmp,tolerance);
      if(!test.sufficient&&!test.first)mode=0;
      render();
    }catch(error){
      modal('No sufficient crop available','<p>'+esc(error.message)+'</p><p>Inspect the original page and both hypotheses before deciding.</p>');
    }
  }
  for(const button of buttons)button.onclick=()=>{mode=+button.dataset.crop;render();};
  $('tolerate').onchange=()=>{mode=1;run();};
  $('saveProof').onclick=async()=>{
    try{
      const certificate=await active.certificate();
      download(JSON.stringify(certificate,null,2),'application/json','inkproof-window.json');
    }catch(error){if($('proofError'))$('proofError').textContent=String(error.message||error);}
  };
  run();
}

function sensitivity(){
  const p=witnessPixels();if(!p)return;
  const direction=Math.sign(p.gap),stat=p.rec.metrics;
  const list=[];
  for(let i=0;i<p.x.length;i++){
    const slope=2*(p.d[i]-p.a[i])*direction;
    const value=slope>0?0:255;
    const capacity=slope*(p.x[i]-value);
    if(capacity>0)list.push({i,value,capacity});
  }
  list.sort((a,b)=>b.capacity-a.capacity);
  let minimum=0,available=0;
  while(available<Math.abs(p.gap)&&minimum<list.length)available+=list[minimum++].capacity;
  modal('What would change the result?',`<p>Change the most influential pixels in a copy of the scan. Each replacement works against the closer of two fixed reconstructions.</p>
   <div class="duo"><div><h3>Observed region</h3><canvas id="realPixels"></canvas></div><div><h3>Simulated change</h3><canvas id="fakePixels"></canvas></div></div>
   <label for="nChanges" id="changeLabel"></label><input id="nChanges" min="0" max="${Math.min(list.length,minimum+2)}" value="0" type="range">
   <div class="line"><output id="reGap" aria-live="polite"></output><button class="outline" id="flip">Show minimum change</button></div>
   <div class="group">${fact('Fewest changes to tie or reverse',minimum)}${fact('Smallest square that could do it',stat.flip_patch?stat.flip_patch.side+' × '+stat.flip_patch.side+' px':'Tie')}${fact('Fewest pixels to hold fixed to preserve the lead',stat.pin_pixels)}</div>
   ${focus.evidence.comparison.envelope ? fact('Fewest changes to break agreement across the six tested settings',focus.evidence.comparison.envelope.uniform_flip_pixels) : ''}
   <p class="small">This test uses the unshifted pair of images. It keeps the crop, registration and type unchanged. It cannot certify the full algorithm or the truth of the text.</p>`,true);
  function update(){
    const k=+$('nChanges').value,t=p.x.slice();
    for(const item of list.slice(0,k))t[item.i]=item.value;
    const gap=t.reduce((s,v,i)=>s+(v-p.a[i])**2-(v-p.d[i])**2,0);
    for(const [id,arr] of [['realPixels',p.x],['fakePixels',t]]){
      const c=$(id),sc=Math.max(1,Math.floor(Math.min(380/p.w,228/p.h)));
      c.width=p.w*sc;c.height=p.h*sc;
      const ctx=c.getContext('2d');
      ctx.imageSmoothingEnabled=false;
      ctx.drawImage(rgbCanvas(p.w,p.h,i=>[arr[i],arr[i],arr[i]]),0,0,c.width,c.height);
      if(arr===t){
        ctx.strokeStyle='#d9293d';ctx.lineWidth=1.5;
        for(const item of list.slice(0,k))ctx.strokeRect((item.i%p.w)*sc+1,Math.floor(item.i/p.w)*sc+1,Math.max(1,sc-2),Math.max(1,sc-2));
      }
    }
    $('changeLabel').textContent=k+' of '+p.x.length+' pixels changed';
    $('reGap').textContent=(gap>0?'Alternative leads':gap<0?'Extracted text leads':'Tie')+' · gap '+gap.toLocaleString();
  }
  $('nChanges').oninput=update;
  $('flip').onclick=()=>{$('nChanges').value=minimum;update();};update();
}
async function recheck(){
  if(!live)return;
  const current=focus;
  const claimPage=reviewed().pages.find(r=>r.page===current.page);
  const original=page;
  const word=claimPage.words.find(w=>w.id===current.ids[0]);
  if(!word)return;
  if(word.text.length>128 || /[\x00-\x1f]/.test(word.text)){
    modal('Split the field','<p>Use a single-line field of up to 128 characters for a new check.</p>');return;
  }
  modal('Recheck the edited page','<p id="checking" role="status">Comparing the edited text against the original pixels…</p>');
  const loading=$('checking');
  const payload={source:original.image.split(',')[1],claims:{...claimPage,page:1},title:report.title,
    adapt:report.settings.adapt,check_edges:report.settings.check_edges,profile:report.settings.profile==='guarded/1'?'guarded':report.settings.profile==='table/1'?'table':'visual'};
  try{
    const response=await fetch('/api/verify',{method:'POST',headers:{'Content-Type':'application/json','X-InkProof':'1'},body:JSON.stringify(payload)});
    const next=await response.json();
    if(!loading.isConnected||!$('modal').open)return;
    if(!response.ok)throw new Error(next.error);
    const pageResult=next.pages[0];
    if(pageResult.sha256!==original.sha256)throw new Error('Source pixels changed while rechecking.');
    const result=pageResult.findings.find(f=>f.text!==undefined && f.ids[0]===word.id);
    modal('Edited reading',fact('Original',current.text||'∅')+fact('Reviewed',result.text||'∅')+
      fact('New assessment',nameOf[result.status])+
      '<p class="group">'+esc(result.reason)+'</p><p class="small">This is a new check on this page only. The original evidence and your edit history have not changed.</p>'+
      '<button class="outline" id="saveCheck">Save separate page report '+icon('download')+'</button>');
    $('saveCheck').onclick=()=>download(JSON.stringify(next),'application/json','inkproof-recheck.json');
  }catch(error){if(loading.isConnected)loading.textContent=String(error.message||error);}
}


function pointTest(fromField=true,initial){
  const here=page,box=focus?.box,labels=String(focus?.text||'').replace(/[^0-9]/g,'');
  const style=['birr','archive'].includes(report.example?.kind)||String(focus?.text||'').includes('·')?'raised':'baseline';
  const focused=fromField&&here&&box?{
    labels,style,box,budget:style==='raised'?2:1,
    credit:'Page '+here.page+' · '+box.join(', '),
    origin:{box,page:here.page,dpi:report.source.dpi,page_sha256:here.sha256,file_sha256:report.source.sha256},
    note:'The digit count comes from the submitted field. Confirm it independently. This test does not identify the digits and makes no change to the review.'
  }:null;
  makePointTest({focused,initial,getPage:()=>pages.get(here)||getImage(here.image),
    dialog:modal,download,icon}).catch(fail);
}
function comparePair(){
  function tryField(r,labels){
    const values={gray:r.gray,labels,style:r.style,box:r.origin.box,budget:2,tone:'auto',
      credit:r.credit+' · '+r.origin.box.join(', '),
      origin:{box:r.origin.box,page:1,dpi:180,file_sha256:r.origin.source_sha256,page_sha256:r.origin.page_sha256},
      note:'The 487 test uses standard paper. The placement check adds a digit count and a point style. Change either to challenge the fit.'};
    makePointTest({focused:values,getPage:null,dialog:modal,download,icon,back:()=>comparePair()}).catch(fail);
  }
  openPair({dialog:modal,icon,download,tryField,esc});
}
function route(){
  if(location.hash==='#twins'){comparePair();return;}
  if(location.hash==='#challenge')challenge();
  else if(location.hash==='#positions')pointTest(false);
  else if(location.hash==='#field')pointTest(true);
  else if(location.hash==='#aperture')pointTest(false,'crop-1');
}

function openDialog(){
  const instructions=live?'Choose a scan and its transcription. For a PDF with embedded text, you can leave the transcription empty.':
    'Open a saved InkProof JSON report. To check a new source, start the local workbench with the command below.';
  modal('Open a document',`<p>${instructions}</p>
    ${live?'<label for="inputPage">Image, PDF or saved report</label><input id="inputPage" type="file" accept=".json,.pdf,.jpg,.jpeg,.png,.tif,.tiff,.webp,.bmp"><label for="inputClaims">Transcription file</label><input type="file" id="inputClaims" accept=".json,.tsv,.txt,.xml,.alto"><label for="plain">Or paste text</label><textarea id="plain" rows="3" placeholder="One line per source line" spellcheck="false"></textarea><label><input type="checkbox" id="coverage"> Check for unclaimed ink across the page</label><label for="profile">Verification</label><select id="profile"><option value="visual">Standard · text and layout</option><option value="table">Tables · repeated marks</option><option value="guarded">Guarded · challenge the fit</option></select><p id="profileHint" class="small">Compare fitted text with the source. See help for the limits of support.</p>':'<pre class="raw">inkproof serve</pre><label for="inputPage">Report JSON</label><input id="inputPage" type="file" accept=".json">'}
    <div id="error" class="error" role="alert"></div>
    <div class="line group"><span class="small">${live?'Processed on this device':'Offline report'}</span><button id="submitFile" class="dark">${live?'Open and verify':'Open report'}</button></div>`);
  $('modalContent').insertAdjacentHTML('beforeend','<div class="group"><button id="ptQuick" class="option">Test a decimal on any image '+icon('right')+'</button><p class="small">Crop a number and compare all point positions directly in your browser.</p></div>');
  $('ptQuick').onclick=()=>pointTest(false);
  $('ptQuick').parentElement.insertAdjacentHTML('beforeend','<button id="twQuick" class="option">Compare two readings of 487 '+icon('right')+'</button>');
  $('twQuick').onclick=comparePair;
  $('twQuick').insertAdjacentHTML('afterend','<button id="ptMargins" class="option">Look beyond a cropped number '+icon('right')+'</button>');
  $('ptMargins').onclick=()=>pointTest(false,'crop-1');
  if(location.origin==='https://nazeeh111.github.io' && !live){
    $('modalContent').insertAdjacentHTML('beforeend','<div class="group"><h3>Try another example</h3><p><a href="./birr.html#challenge">Three readers and one raised point</a> · <a href="./wells.html#challenge">A tenfold error in a well record</a> · <a href="./aberdeen.html#challenge">A masked cell from 1922</a> · <a href="./#challenge">The missing decimal</a> · <a href="./science.html">Scientific notation and layout</a></p><p class="small"><a href="https://github.com/nazeeh111/inkproof">Get the local workbench</a> to verify your own scans.</p></div>');
  }
  if(live){
    $('profile').onchange=()=>{
      $('profileHint').textContent={
        visual:'Compare each reading with the source, including embedded text on PDFs.',
        table:'Learn additional digit shapes and test the placement of small marks across a table.',
        guarded:'Start with the table profile. Check faint marks at edges, open loops and overlapping cells. Experimental and slower.'
      }[$('profile').value];
    };
    $('modalContent').insertAdjacentHTML('beforeend','<section class="group"><h3>Explore a case</h3><div id="samples"><button data-case="birr" class="option">Birr Castle · 1873 '+icon('right')+'</button><button data-case="wells" class="option">Well measurements · 1942 '+icon('right')+'</button><button data-case="aberdeen" class="option">Air pressure · 1922 '+icon('right')+'</button><button data-case="relay" class="option">Relay calibration · Synthetic '+icon('right')+'</button></div></section>');
    $('samples').onclick=async event=>{
      const button=event.target.closest('[data-case]');
      if(!button||!button.isConnected)return;
      if(pending&&!window.confirm('Open another report and discard unexported decisions?'))return;
      const name=button.dataset.case;
      modal('Open an example','<p role="status" id="preparing">Comparing the recorded readings with the original scans…</p>');
      const preparing=$('preparing');
      try{
        const response=await fetch('/api/examples/'+name);
        const data=await response.json();
        if(!preparing.isConnected||!$('modal').open)return;
        if(!response.ok)throw new Error(data.error);
        activate(data);pending=false;
        challenge();
      }catch(error){if(preparing.isConnected)fail(error);}
    };
  }
  $('submitFile').onclick=async()=>{
    const file=$('inputPage').files[0],btn=$('submitFile'),err=$('error');
    err.textContent='';
    if(!file){err.textContent='Choose a source file.';return;}
    if(pending&&!window.confirm('Open another report and discard unexported decisions?'))return;
    btn.disabled=true;btn.textContent='Opening…';
    try{
      let data;
      if(file.name.toLowerCase().endsWith('.json')){
        if(file.size>180*1024*1024)throw new Error('Report is too large for this viewer.');
        data=JSON.parse(await file.text());
      }else{
        if(!live)throw new Error('Choose a saved JSON report.');
        if(file.size>32*1024*1024)throw new Error('Use the CLI for files larger than 32 MiB.');
        const source=await new Promise((resolve,reject)=>{
          const reader=new FileReader();reader.onerror=reject;
          reader.onload=()=>resolve(reader.result.split(',')[1]);reader.readAsDataURL(file);
        });
        const attachment=$('inputClaims').files[0];
        if(attachment && attachment.size>8*1024*1024)throw new Error('Use a claim file of at most 8 MiB.');
        const claims=attachment?await attachment.text():$('plain').value.trim()||null;
        const format=attachment?attachment.name.split('.').pop().toLowerCase():'auto';
        const result=await fetch('/api/verify',{method:'POST',headers:{'Content-Type':'application/json','X-InkProof':'1'},body:JSON.stringify({source,claims,format,title:file.name,coverage:$('coverage').checked||null,profile:$('profile').value})});
        data=await result.json();
        if(!result.ok)throw new Error(data.error);
      }
      if(!$('modal').open||!btn.isConnected)return;
      activate(data);pending=false;$('modal').close();
    }catch(error){err.textContent='Could not open the document. '+error.message;btn.disabled=false;btn.textContent='Try again';}
  };
}
function download(data,mime,filename){
  const url=URL.createObjectURL(new Blob([data],{type:mime}));
  const link=document.createElement('a');link.href=url;link.download=filename;link.click();
  setTimeout(()=>URL.revokeObjectURL(url),60000);
}
function reviewed(){
  return {pages:report.pages.map(p=>({page:p.page,size:p.size,coverage:p.coverage,relations:p.relations,
    words:p.words.map(w=>({...w,text:history.values.get(reviewKey(p.page,w.id))?.text??w.text}))}))};
}
function exportMenu(){
  const options=[
    ['archive','file','Interactive HTML','Take the source, evidence and review history offline.'],
    ['json','code','Verification JSON','Replay the original comparisons and review events.'],
    ['claims','type','Corrected claims','Use reviewed text and original coordinates for a new verification.'],
    ['witness','eye','Selected pixel comparison','Export the small pair of fixed rasters and its arithmetic.']
  ];
  modal('Export review',`<p class="small">The HTML and verification JSON include source images. Keep them with the same care as the original.</p>`+options.filter(([s])=>s!=='witness'||focus.evidence.comparison?.witness).map(([s,i,t,n])=>`<button class="option" id="opt-${s}">${icon(i)}<span><strong>${t}</strong><span class="small">${n}</span></span></button>`).join(''));
  $('opt-json').onclick=()=>{download(JSON.stringify(report),'application/json','inkproof-report.json');pending=false;};
  $('opt-claims').onclick=()=>download(JSON.stringify(reviewed(),null,2),'application/json','inkproof-claims.json');
  if($('opt-witness'))$('opt-witness').onclick=()=>download(JSON.stringify(focus.evidence.comparison.witness),'application/json','inkproof-witness.json');
  $('opt-archive').onclick=()=>{
    const clone=pristine.cloneNode(true);clone.dataset.live='false';
    const csp=clone.querySelector('meta[http-equiv="Content-Security-Policy"]');
    csp.content=csp.content.replace("connect-src 'self'","connect-src 'none'");
    clone.querySelector('#payload').textContent=JSON.stringify(report).replaceAll('<','\\u003c').replaceAll('>','\\u003e').replaceAll('&','\\u0026');
    download('<!doctype html>\n'+clone.outerHTML,'text/html','inkproof-review.html');pending=false;
  };
}
function help(){
  modal('Review against the source',`<p>Select a field in the transcription or on the page. <b>Source</b> shows the original. <b>Text</b> replaces cited regions with the transcription. <b>Overlay</b> puts the fitted type over the scan. The <b>Heatmap</b> shows absolute disagreement.</p>
    <p>In the magnifier, black marks overlap. Blue is source ink and red is reconstructed ink. <b>Dispute</b> isolates pixels that favor a specific reading. Click a candidate to change the preview.</p>
    <p>A flag invites review. Undecided means the evidence is weak. Support applies only to the tested comparisons. The verifier cannot establish factual correctness.</p>
    <p>Choose <b>Spot check</b> under the transcription list for a random review of original word claims. The plan is separate from corrections. Save your whole report to resume without losing a draw.</p>
    <div class="small">${fact('Next / previous','J / K')}${fact('Find a field','/')}${fact('Focus / fit','F')}${fact('Keep / edit','A / E')}${fact('Undo / redo','⌘ or Ctrl Z / Shift Z')}</div>
    <p class="small">Edits stay in memory until you export. A saved report contains the immutable source and review history. Use corrected claims as new input to check edits.</p>
    <p class="small">InkProof ${esc(report.version)} · ${live?'Local workbench':'Offline report'}</p>`);
}
$('order').onclick=()=>{bySource=!bySource;renderQueue();scrollToRow();};
$('sample').onclick=challenge;
$('pairTry').onclick=comparePair;
$('search').oninput=renderQueue;$('filter').onchange=renderQueue;
$('menu').onclick=()=>showRail(true);$('closeRail').onclick=$('veil').onclick=()=>showRail(false);
$('queue').onclick=$('links').onclick=e=>{const el=e.target.closest('[data-key]');if(el)selectItem(all.find(f=>f.key===el.dataset.key));};
$('next').onclick=()=>step(1);$('prev').onclick=()=>step(-1);
$('pgprev').onclick=()=>setPage(-1);$('pgnext').onclick=()=>setPage(1);
$('less').onclick=()=>zoomBy(.8);$('more').onclick=()=>zoomBy(1.25);
$('zoom').onclick=()=>{fitMode=!fitMode;zoom=1;sizePage();centerSelection();};
$('fit').onclick=()=>{
  if(!fitMode){fitMode=true;sizePage();return;}
  const [l,t,r,b]=focus.box;fitMode=false;
  zoom=Math.min($('scroll').clientWidth/(r-l)*.65,$('scroll').clientHeight/(b-t)*.55);
  sizePage();centerSelection();
};
for(const b of document.querySelectorAll('[data-view]'))b.onclick=()=>{view=b.dataset.view;renderPage();};
for(const b of document.querySelectorAll('[data-lens]'))b.onclick=()=>{lens=b.dataset.lens;updateLens();};
for(const key of ['dx','dy','mix'])$(key).oninput=updateLens;
$('align').onclick=()=>{$('adjust').hidden=!$('adjust').hidden;sizePage();};
$('resetAlign').onclick=()=>{resetAlign();updateLens();sizePage();};
$('enlarge').onclick=()=>{
  modal('Magnified evidence','<canvas id="huge" style="width:100%;height:min(50dvh,380px)"></canvas><p class="small">Blue brackets mark the region where the candidate images differ, with a small margin.</p>',true);
  lensCanvas($('huge'));
};
$('evidence').onclick=e=>{
  const choice=e.target.closest('[data-reading]'),ref=e.target.closest('[data-reference]');
  if(choice)pickReading(+choice.dataset.reading);
  if(ref){
    const link=all.find(f=>reviewKey(f.page,f.ids[0])===ref.dataset.reference);
    if(link)selectItem(link);
  }
  if(e.target.closest('#twins'))twins();
  if(e.target.closest('#positionTest'))pointTest();
  if(e.target.closest('#otherTest')){
    try{presentChallenge({item:focus,modal,esc,fact,icon,download});}catch(error){fail(error);}
  }
  if(e.target.closest('#rankReadings')){
    try{
      const loaded=report.example?.target===focus.ids[0]?report.example.ranking:null;
      compareReadings({f:focus,page,loaded,live,dialog:modal,esc,icon,download,rgb:rgbCanvas,overlay});
    }catch(err){fail(err);}
  }
  if(e.target.closest('#birrStudy'))birrChallenge(2);
  if(e.target.closest('#wellStudy'))wellChallenge(focus.page===1?1:3);
  if(e.target.closest('#forecastLink'))revealForecast(focus);
  if(e.target.closest('#recheck'))recheck();
  if(e.target.closest('#sensitivity'))sensitivity();
  if(e.target.closest('#proofCrop'))cropProof(focus);
};
$('edit').onclick=()=>edit(true);$('cancelEdit').onclick=()=>edit(false);$('saveEdit').onclick=()=>record('edit');
$('keep').onclick=()=>record('keep');$('undo').onclick=()=>record('undo');$('redo').onclick=()=>record('redo');
$('spotButton').onclick=()=>{
  showRail(false);
  try{
    openSpotCheck({report,current:focus,modal,esc,icon,readImage:p=>pages.get(p)||getImage(p.image),
      jump:row=>{
        const item=all.find(v=>v.page===row.page&&v.text!==undefined&&v.ids[0]===row.id);
        if(item){$('modal').close();selectItem(item,true);}
      },
      changed:()=>{pending=true;$('spotButton').lastChild.textContent='Resume spot check';},
      download:(...args)=>{download(...args);pending=false;}
    });
  }catch(error){fail(error);}
};
$('open').onclick=openDialog;$('export').onclick=exportMenu;$('help').onclick=help;
$('closeModal').onclick=()=>$('modal').close();
window.addEventListener('beforeunload',e=>{if(pending){e.preventDefault();e.returnValue=true;}});
window.addEventListener('hashchange',route);
document.addEventListener('keydown',e=>{
  if($('modal').open)return;
  if(e.target===$('editText')&&e.key==='Enter'){e.preventDefault();record('edit');return;}
  if(e.key==='Escape'){edit(false);showRail(false);$('search').blur();return;}
  if(/^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName))return;
  const key=e.key.toLowerCase();
  if(e.ctrlKey||e.metaKey){
    if(key==='z'){e.preventDefault();record(e.shiftKey?'redo':'undo');}
    return;
  }
  if(e.altKey)return;
  if(key==='/'){e.preventDefault();if(innerWidth<=1070)showRail(true);$('search').focus();}
  if(key==='j'||key==='k'){e.preventDefault();step(key==='j'?1:-1);}
  if(key==='a')$('keep').click();
  if(key==='e'&&!$('decisions').hidden)edit(true);
  if(key==='f')$('fit').click();
  if(key==='?')help();
});
window.addEventListener('resize',()=>{
  clearTimeout(timer);
  timer=setTimeout(()=>{if(innerWidth>1070)showRail(false);sizePage();if(!fitMode&&imageData)centerSelection();updateLens();},100);
});
try{activate(JSON.parse($('payload').textContent));route();}catch(error){fail(error);}

})();
