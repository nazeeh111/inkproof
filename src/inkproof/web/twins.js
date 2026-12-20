'use strict';

// A and B are stored as lossless luminance samples. Recompute the geometry
// locally on every visit, without the OCR text or a shared fit.
function openPair({dialog,icon,download,tryField,esc}) {
  const $=id=>document.getElementById(id);
  const unpack=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0));
  const cases=TwinCases.map(v=>({...v,gray:unpack(v.gray)}));
  const [a,b,adverse]=cases;
  let step=0,choice='',budget=2,view='sparse',released=false,copies=false;
  function raster(id,bytes,w,h,shade){
    const canvas=$(id),ctx=canvas.getContext('2d');
    canvas.width=w;canvas.height=h;
    const data=ctx.createImageData(w,h);
    for(let i=0;i<w*h;i++){
      const v=bytes[i],color=shade&&shade(i,v);
      data.data.set(color?[...color,255]:[v,v,v,255],4*i);
    }
    ctx.putImageData(data,0,0);
    return canvas;
  }
  const test=rec=>FirstStroke.compute(rec.gray,...rec.size,2);
  const scores=(r,more=false)=>`<dl class="twScores">
    <div><dt>PP-OCRv6</dt><dd>487 <span>${r.pp.toFixed(5)}</span></dd></div>
    <div><dt>Apple Vision</dt><dd>487 <span>${r.vision.toFixed(5)}</span></dd></div>
    ${more?`<div><dt>Tesseract</dt><dd>${esc(r.tesseract)} <span>${r.third_score.toFixed(2)}</span></dd></div>`:''}
    </dl>`;
  function slide(n) {
    step=n;
    const wrap=$('twMain');
    for(const btn of document.querySelectorAll('[data-tw-step]')){
      if(Number(btn.dataset.twStep)===n)btn.setAttribute('aria-current','step');
      else btn.removeAttribute('aria-current');
    }
    [ask,reveal,disclose,trap][n]();
    if(n>0)wrap.querySelector('h2').focus({preventScroll:true});
    $('modal').scrollTop=0;
  }
  function heading(title,body){
    return `<div class="twTitle"><h2 tabindex="-1">${title}</h2><p>${body}</p></div>`;
  }
  function footer(note,button) {
    return `<div class="twFoot"><p>${note}</p><button class="dark" id="twNext">${button} ${icon('right',16)}</button></div>`;
  }
  function ask(){
    $('twMain').innerHTML=heading('Which 487 would you reopen?',
      'Two readers returned the same three digits on both scans. The dark labels cover the original fields.')+
      `<div class="twColumns">${[a,b].map(r=>{
        const [x,y,u,v]=r.origin.box,[l,t,right,bottom]=r.frame;
        const width=right-l,height=bottom-t;
        const style=`left:${100*(x-l)/width}%;top:${100*(y-t)/height}%;width:${100*(u-x)/width}%;height:${100*(v-y)/height}%`;
        return `<article>
          <h3><span>${r.letter}</span>${r.credit}</h3>
          <div class="twPaper"><canvas id="tw${r.letter}" aria-label="Surrounding scan with the target field concealed"></canvas>
            <span class="twCover" style="${style}">487</span>
          </div>
          ${scores(r)}
          <button class="outline twPick" data-choose="${r.letter}">Reopen ${r.letter} ${icon('right',15)}</button>
        </article>`;
      }).join('')}</div>`+
      footer('Higher scores indicate more confident readings within each system. These scores use different scales.','Reveal both scans');
    for(const r of [a,b]){
      const [x,y,right,bottom]=r.frame;
      raster('tw'+r.letter,unpack(r.context),right-x,bottom-y);
    }
    for(const btn of document.querySelectorAll('[data-choose]'))btn.onclick=()=>{choice=btn.dataset.choose;slide(1);};
    $('twNext').onclick=()=>{choice='';slide(1);};
  }
  function reveal(){
    const A=test(a),B=test(b);
    if(A.distance!==0||B.distance!==4)throw Error('The bound no longer agrees with its public receipt.');
    $('twMain').innerHTML=heading('B has a leading point.',
      (choice?'You reopened '+choice+'. ':'')+
      'InkProof asks whether the first uninterrupted stretch of ink could reach every required row of a digit. It uses the same rule on both crops.')+
      `<div class="twColumns">${[a,b].map((r,i)=>`<article>
        <h3><span>${r.letter}</span>${r.credit}</h3>
        <div class="twReading"><canvas id="twScan${i}" aria-label="${i?'The raised point is left of the 4':'The printed integer 487'}"></canvas></div>
        <div class="twResult"><strong>${r.label}</strong><span>${i?'4 conflicts':'0 conflicts'}</span></div>
        <p>${i?'A short stroke precedes the 4. Four stored pixels would have to disagree to permit a full-height start.':'A full-height first digit is possible without contradicting any certain pixels. Other marks remain a separate question.'}</p>
        <button class="outline twPick" id="twField${i}">Test all positions ${icon('right',15)}</button>
      </article>`).join('')}</div>
      <details class="twDetails"><summary>Readers, locations and limits</summary>
        <div class="twColumns">${[a,b].map(r=>`<section>${scores(r,true)}
          <span class="mono">${r.letter} · ${r.origin.box.join(', ')}</span> <span>px</span></section>`).join('')}</div>
        <p>A is on scan 1918_72_0794. B is the 5 May 1873 entry on printed page 20. Coordinates start at the top left of each original spread. Both examples were selected after looking at results. The Tesseract reading on B differs from the other two.</p>
        <p>InkProof uses the middle band of the observed ink height and fixed grayscale cutoffs. This first test requires neither the transcription nor the digit count. A disconnected piece of a digit or a stain can have the same effect as a point. Verify the mark and its meaning separately.</p>
        <p>Testing every position assumes three digits and a low point on A or a raised point on B. Change those assumptions in the test. A raised mark can also fit inside A if its point style is left open.</p>
        <p>Sources include Mannheim University Library, Reichsanzeiger-GT by Schmidt, Kamlah, Weil and Shigapov (CC BY 4.0), and the British Meteorological Office, Birr Castle observations from the 1873 Quarterly Weather Report. These are cropped, enlarged source samples.</p>
      </details>`+
      footer('The question now is how much of B we could hide and still exclude a full-height start.','Hide the rest');
    [a,b].forEach((r,i)=>{
      raster('twScan'+i,r.gray,...r.size);
      $('twField'+i).onclick=()=>tryField(r,'487');
    });
    $('twNext').onclick=()=>slide(2);
  }
  function shrink(rec){
    function parts(length,across){
      for(const offset of [0,1]){
        let matches=true;
        for(let t=offset;t<length-1&&matches;t+=2)for(let j=0;j<across;j++){
          const [p,q]=length===rec.size[0]?[j*length+t,1]:[t*across+j,across];
          if(rec.gray[p]!==rec.gray[p+q]){matches=false;break;}
        }
        if(matches)return Array.from({length},(_,i)=>i).filter(i=>i===0||i%2===offset);
      }
      return Array.from({length},(_,i)=>i);
    }
    const [w,h]=rec.size,xs=parts(w,h),ys=parts(h,w);
    return {gray:Uint8Array.from(ys.flatMap(y=>xs.map(x=>rec.gray[y*w+x]))),size:[xs.length,ys.length]};
  }
  function disclose(){
    $('twMain').innerHTML=heading('How much ink do we need?',
      'See only the samples needed to exclude a full-height start on B. Hidden pixels can be either ink or paper.')+
      `<div class="twColumns twProof"><section>
        <div class="twStage"><canvas id="twProof" aria-label="Minimum evidence for B"></canvas></div>
        <div class="twKey"><span><i></i>Ink</span><span><i></i>Paper</span><span><i></i>Hidden</span><span id="twDims"></span></div>
        <div class="twSwitch" aria-label="Evidence view">
          <button data-tw-view="sparse">Minimum</button><button data-tw-view="source">Source</button>
          <button data-tw-view="rival">Closest rival</button>
        </div>
      </section>
      <section class="twFacts">
        <div id="twVerdict" aria-live="polite"></div>
        <div class="twBudget"><label for="twSlider">Allowed conflicts</label><output for="twSlider" id="twValue">2</output></div>
        <input type="range" id="twSlider" min="0" max="4" step="1" value="${budget}">
        <label class="twCheck"><input type="checkbox" id="twCollapse" ${copies?'checked':''}> Count identical copies once</label>
        <div id="twExplanation"></div>
        <button class="outline" id="twExport">Export evidence ${icon('download',14)}</button>
      </section></div>`+
      footer('A minimum is conditional on the selected grid, cutoffs and fixed row band. A short start alone cannot identify a point.','Try a false alarm');
    const redraw=()=>{
      const data=copies?shrink(b):b,[w,h]=data.size;
      const proof=FirstStroke.compute(data.gray,w,h,budget);
      const {optimal,forced,body,levels,mask,distance}=proof;
      const sites=new Set((optimal?.samples||[]).map(([x,y])=>x+y*w));
      const edits=new Set(proof.edits.map(([x,y])=>x+y*w));
      const isRival=view==='rival'||(!optimal&&view==='sparse');
      const shown=isRival?'rival':view;
      const canvas=raster('twProof',data.gray,w,h,(i,v)=>{
        if(isRival)return edits.has(i)?[216,46,53]:mask[i]?[27,31,37]:[252,252,248];
        if(view==='source')return null;
        if(sites.has(i))return v<=levels[0]?[12,63,140]:[255,255,251];
        return ((i%w+Math.floor(i/w))%2)?[170,181,195]:[179,190,203];
      });
      canvas.setAttribute('aria-label',isRival?'Closest rival with '+distance+' changed sites in red':view==='source'?'Original field B':'Disclosed evidence on B');
      for(const el of document.querySelectorAll('[data-tw-view]')){
        el.setAttribute('aria-pressed',String(el.dataset.twView===shown));
        el.disabled=el.dataset.twView==='sparse'&&!optimal;
      }
      $('twDims').textContent=w+' × '+h+' px';
      const legend=$('twProof').parentElement.nextElementSibling;
      legend.classList.toggle('isRival',isRival);
      legend.classList.toggle('isRaw',shown==='source');
      legend.children[2].lastChild.nodeValue=isRival?'Changed':'Hidden';
      $('twValue').value=budget;
      $('twVerdict').innerHTML=optimal?
        `<strong>${sites.size}<small> of ${(w*h).toLocaleString('en-US')} pixels</small></strong>
        <p>${(100*(1-sites.size/(w*h))).toFixed(1)}% can stay hidden. This many visible samples are necessary and sufficient.</p>`:
        `<strong>${forced?'Size unresolved':'A digit can fit'}</strong>
        <p>${forced?'No minimum is shown at this setting.':'The closest rival needs '+distance+' conflicts. There is no exclusion at this allowance.'}</p>`;
      $('twExplanation').innerHTML=`<p>${isRival?
          'Red shows paid changes. Faint pixels may also change for free. The rival need only reach the required rows.':
          'The first digit would need ink in rows '+body[0]+'–'+(body[1]-1)+'. The blue samples force ink. White rows limit its height, and white columns separate it from any later strokes.'}</p>
          <p class="mono">Ink ≤ ${levels[0]} · Paper ≥ ${levels[1]}</p>`;
      $('twExport').disabled=!proof.receipt;
      $('twExport').onclick=async()=>{
        const r=await proof.export();
        if(r)download(JSON.stringify(r,null,2),'application/json','inkproof-first-run.json');
      };
    };
    $('twSlider').oninput=e=>{budget=Number(e.target.value);redraw();};
    $('twCollapse').onchange=e=>{copies=e.target.checked;redraw();};
    for(const el of document.querySelectorAll('[data-tw-view]'))el.onclick=()=>{view=el.dataset.twView;redraw();};
    $('twNext').onclick=()=>slide(3);
    redraw();
  }
  function trap(){
    const r=adverse,[w,h]=r.size;
    const raw=PositionEngine.solve(r.gray,w,h,4,{budget:2,style:'baseline'});
    const owner=PositionEngine.ownership(raw);
    if(!owner.flexible.trials.every((t,i)=>t.distance===r.envelope[i]))throw Error('Unexpected crop attribution.');
    const names=['7507',',7507','7,507','75,07','750,7'];
    $('twMain').innerHTML=heading('The table rule that became a digit',
      'Here the OCR was right. The scan reads 750,7. Count the vertical line on the right as part of the field and InkProof puts the comma in the wrong place.')+
      `<div class="twColumns twProof"><section>
        <div class="twStage twTrap"><canvas id="twTrap" aria-label="Printed 750 comma 7 with the table line visible on the right"></canvas></div>
        <div class="twMarks" id="twMarks" aria-label="Spans of one fitting layout"></div>
        <p id="twOwnerText"></p>
        <button id="twOwnership" class="outline"></button>
      </section>
      <section class="twFacts">
        <div id="twAlert" aria-live="polite"></div>
        <div id="twTable"></div>
        <p class="small">At most two conflicts. The digit names come from the submitted string. Only placement is being tested.</p>
      </section></div>`+
      footer('German Imperial Gazette, 1906. This example was chosen after inspecting errors. A geometric proof cannot establish what a stroke means.','Start again');
    function render(){
      const bank=released?owner.flexible:raw;
      const chosen=bank.trials[released?4:3];
      raster('twTrap',r.gray,w,h,(i,v)=>{
        if(released&&owner.mask[i])return [241,Math.min(223,Math.round(57+.75*v)),Math.min(223,Math.round(65+.7*v))];
        return null;
      });
      $('twMarks').innerHTML=chosen.spans.map(([x,right],i)=>{
        const width=100*(right-x)/w;
        return `<span class="${i===chosen.position?'point':''}" style="left:${100*x/w}%;width:${width}%"><b>${names[chosen.position+1][i]}</b></span>`;
      }).join('');
      $('twOwnerText').textContent=released?
        'Ink touching an edge may belong elsewhere. In red are the affected components. An accurate placement now fits without any conflicts.':
        'The spans show how the model merges strokes on the left, uses the third run as the point and treats the table rule as a fourth digit.';
      $('twOwnership').textContent=released?'Count the border again':'Release edge ink';
      $('twOwnership').setAttribute('aria-pressed',String(released));
      $('twAlert').innerHTML=released?'<strong>Abstain</strong><p>Several placements fit.</p>':
        '<strong class="twIncorrect">75,07</strong><p>Wrong placement under the original model.</p>';
      $('twTable').innerHTML='<div><span>Reading</span><span>Conflicts</span><span>Fits</span></div>'+
        bank.trials.map((v,i)=>`<div class="${bank.compatible.includes(v.position)?'inside':''}">
          <span>${names[i]}</span><span>${v.distance}</span><span>${bank.compatible.includes(v.position)?'Yes':'—'}</span></div>`).join('');
    }
    $('twOwnership').onclick=()=>{released=!released;render();};
    $('twNext').onclick=()=>{choice='';budget=2;view='sparse';released=false;copies=false;slide(0);};
    render();
  }
  dialog('The 487 test',`<div id="twSteps" role="group" aria-label="Investigation steps">
    ${['Compare','Reveal','Minimum proof','A false alarm'].map((s,i)=>`<button data-tw-step="${i}"><span>${i+1}</span> ${s}</button>`).join('')}
    </div><div id="twMain"></div>`,true);
  $('modal').classList.add('twins');
  for(const btn of document.querySelectorAll('[data-tw-step]'))btn.onclick=()=>slide(Number(btn.dataset.twStep));
  slide(step);
}
