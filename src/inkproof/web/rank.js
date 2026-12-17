'use strict';
// A fixed comparison set. A user can inspect each rendering independently
// of the overall discovery profile or any active review decision.
function compareReadings({f,page,loaded,live,dialog,esc,icon,download,rgb,overlay}){
  const $=id=>document.getElementById(id), [l,t,r,b]=f.box, w=r-l,h=b-t;
  if(w<1||h<1||w*h>16384||Math.max(w,h)>512)throw Error('This field exceeds the comparison limit.');
  const nearby=page.words.filter(v=>v.id!==f.ids[0]&&['auto','number'].includes(v.mode)&&
    (v.box[2]-v.box[0])*(v.box[3]-v.box[1])<=16384&&Math.max(v.box[2]-v.box[0],v.box[3]-v.box[1])<=512);
  const distance=q=>Math.hypot(l-q.box[0],t-q.box[1]);
  const context=nearby.sort((q,s)=>distance(q)-distance(s)).slice(0,48).map(q=>q.box);
  const candidates=Array.from(new Set(loaded?.choices||[f.text,f.evidence.proposal,...(f.evidence.ranking||[]).map(c=>c.text)]))
    .filter(s=>typeof s==='string'&&s.length<=32&&/[0-9]/.test(s)&&/^[0-9.,·+− -]+$/.test(s)).slice(0,12);
  dialog('Rank alternative readings',`<section id="tournament">
    ${live?`<form id="chooseSet">
      <label for="rankInput">Give one possible reading per line</label>
      <textarea id="rankInput" rows="4" spellcheck="false" placeholder="147&#10;.147&#10;1.47">${esc(candidates.join('\n'))}</textarea>
      <div class="line">
        <label for="useNeighbors" ${context.length?'':'hidden'}><input id="useNeighbors" type="checkbox"> Use ${context.length} nearby boxes</label>
        <button id="runRank" class="dark" type="submit">Rank readings ${icon('right')}</button>
      </div></form><p class="small" id="rankMessage" role="status">Two to twelve different numbers. Keep leading zeros and printed punctuation.</p>`:''}
    <div id="rankSet"></div>
  </section>`,true);
  const container=$('tournament'),area=$('rankSet');
  $('modal').classList.add('tournament');
  const num=v=>Number(v).toLocaleString('en-US');
  function render(rec){
    if(!rec||rec.schema!=='inkproof.rank/1'||rec.box.join(',')!==f.box.join(',')||
      rec.source.page_sha256!==page.sha256||rec.ranking.length>12)throw Error('The reading test does not match this field.');
    const rows=rec.ranking;
    if(!rows.length){area.innerHTML='<h3>Undecided</h3><p>'+esc(rec.reason)+'</p>';return;}
    const challenges=rec.comparisons;
    const weakest=rec.minimum_changes;
    const mark=rec.decision?`Preferred in this set · <b>${esc(rec.decision)}</b>`:'Undecided';
    const reasons={tie:'Two or more renderings tie.',short:'The digits are very small.',digit_count:'The readings and visible digits differ in count.',
      touching:'Some strokes touch.',alignment:'The fit contains unresolved marks.',unstable:'The lead can vanish or lacks a proof against a single sample change.'};
    const text=rec.decision?'The first reading wins against every listed rival, even after a single sample changes.':
      rec.blocked.map(v=>Object.hasOwn(reasons,v)?reasons[v]:'This reading has a fit warning.').join(' ');
    const lower=num(weakest.lower),upper=weakest.upper==null?'?':num(weakest.upper);
    const bounds=weakest.lower===weakest.upper?lower:lower+'–'+upper;
    area.innerHTML=`<h3 id="rankResult">${mark}</h3><p>${esc(text)}</p>
      <div class="rankGrid">
        <div>
          <div class="rankRow"><span>Reading</span><span>Squared loss</span><span>Gap</span></div>
          ${rows.map((d,i)=>`<button class="rankRow" data-rank="${i}" aria-pressed="false"><span>${esc(d.text)}</span><span>${num(d.loss)}</span><span>+${num(d.loss-rows[0].loss)}</span></button>`).join('')}
        </div>
        <div id="rankPicture" aria-live="polite"></div>
      </div>
      <p class="small">Lower loss fits better. Each candidate uses the entire field. ${rec.context.length?'The fit used '+Number(rec.context.length)+' unlabeled page regions.':'The fit uses this field alone, with no neighboring references.'} The result tests only the listed options. All may be wrong.</p>
      <div class="line rankFoot"><span>Samples needed to lose the lead · <b>${esc(bounds)}</b></span><button id="saveRank" class="outline">Export test ${icon('download',15)}</button></div>`;
    function choose(i){
      const item=rows[i], holder=$('rankPicture');
      for(const button of area.querySelectorAll('[data-rank]'))button.setAttribute('aria-pressed',Number(button.dataset.rank)===i);
      // The top image is shared by every strict pair. Tied readings
      // need no numerical proof and may lack an independently saved plane.
      const trial=i?challenges.find(c=>c.rival===item.text):challenges.find(c=>c.certificate);
      if(!trial?.certificate){holder.textContent='Equal nominal error. No strict comparison is certified.';return;}
      const wit=trial.certificate.witness;
      if(wit.box.join(',')!==f.box.join(',')||wit.labels[i?1:0]!==item.text)throw Error('The ranking has inconsistent image data.');
      const plane=s=>{
        if(typeof s!=='string'||s.length!==4*Math.ceil(w*h/3))throw Error('Unexpected raster');
        const vals=atob(s);
        if(vals.length!==w*h)throw Error('Missing samples');
        return rgb(w,h,j=>[vals.charCodeAt(j),vals.charCodeAt(j),vals.charCodeAt(j)]);
      };
      const source=plane(wit.planes[0]),fit=plane(wit.planes[i?2:1]);
      const combined=overlay(source,fit,'overlay',.5,0,0,rec.paper);
      holder.replaceChildren();
      for(const [image,label] of [[fit,'Rendered · '+item.text],[combined,'Blue source · red reconstruction']]){
        const wrap=document.createElement('div');
        image.setAttribute('aria-label',label);
        wrap.append(image,document.createTextNode(label));holder.appendChild(wrap);
      }
    }
    area.querySelectorAll('[data-rank]').forEach(el=>el.onclick=()=>choose(Number(el.dataset.rank)));
    $('saveRank').onclick=()=>download(JSON.stringify(rec,null,2),'application/json','inkproof-ranking.json');
    choose(0);
  }
  if(live)$('chooseSet').onsubmit=async event=>{
    event.preventDefault();
    const button=$('runRank'),msg=$('rankMessage');
    button.disabled=true;
    area.replaceChildren();
    msg.textContent='Fitting typography and checking the competing readings…';
    try{
      const readings=$('rankInput').value.split(/\r?\n/).filter(s=>s.trim());
      const request={source:page.image.split(',')[1],box:f.box,readings,context_boxes:$('useNeighbors').checked?context:[]};
      const response=await fetch('/api/rank',{method:'POST',headers:{'Content-Type':'application/json','X-InkProof':'1'},body:JSON.stringify(request)});
      const value=await response.json();
      if(!container.isConnected)return;
      if(!response.ok)throw Error(value.error);
      render(value);msg.textContent='Separate test on the original page pixels. The review has not changed.';
      $('rankResult').scrollIntoView({block:'nearest'});
    }catch(e){msg.textContent=e.message||'Could not compare these readings.';}
    finally{button.disabled=false;}
  };
  if(loaded)render(loaded);
}
