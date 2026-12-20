'use strict';
// A selected field in the printed January 1873 table. The editable plane
// below lives in this dialog only. We never change the source or the report.
async function showBirr({report,initial,modal,proof,readImage,open,icon,esc,download}){
  const $=id=>document.getElementById(id);
  const ex=report.example, page=report.pages[0];
  const f=page.findings.find(i=>i.ids[0]===ex.target), cmp=f?.evidence?.comparison;
  if(!cmp||!ex.samples||!ex.engines||f.box.join(',')!=='1364,994,1414,1020')
    throw Error('The selected 1873 field is missing.');
  const data=InkWindow.prepare(cmp);
  const {src,w,h,x,y,a,z}=data, refs=cmp.models.b[0].donors;
  if(w!==14||h!==26||x!==1364||y!==994||refs.length!==16)throw Error('Unexpected source grid.');
  const tag='Birr Castle · 4 January 1873';
  modal(tag,`<div id="well" class="birr">
    <div class="forecastRail" aria-label="Investigation steps">
      ${['The claim','The scan','The samples'].map((s,i)=>`<button data-birr="${i}" aria-pressed="false"><span>${i+1}</span> ${s}</button>`).join('')}
    </div>
    <div class="caseGrid">
      <section id="casePicture"></section>
      <section class="caseStory"><h3 id="caseHeading" tabindex="-1"></h3><div id="caseWords"></div><div id="caseActions"></div></section>
    </div>
    <div class="caseFoot"><span>Quarterly Weather Report · January 1873 · p. 18</span>
      <button id="caseOpen" class="outline">Open this field ${icon('right',15)}</button>
    </div></div>`,true);
  const box=$('well'), dialog=$('modal');
  dialog.classList.add('challenge','wells');
  const im=await readImage(page);
  if(!box.isConnected||!dialog.open)return;
  const picture=$('casePicture'), story=$('caseWords'), head=$('caseHeading'),actions=$('caseActions');
  const red='#b12035',blue='#125eb7',black='#141922';
  const canvas=(id,alt)=>`<canvas id="${id}" aria-label="${alt}"></canvas>`;
  const caption=(l,r)=>`<div class="caseCaption"><span>${l}</span><span class="mono">${r}</span></div>`;
  const ctx=(id,width,height)=>{
    const c=$(id);c.width=width;c.height=height;
    const g=c.getContext('2d');g.imageSmoothingEnabled=false;return g;
  };
  function action(name,fn,primary=true){
    const b=document.createElement('button');
    b.className=primary?'dark':'caseLink';
    b.innerHTML=esc(name)+(primary?icon('right',17):'');
    b.onclick=fn;actions.appendChild(b);
  }
  function context(reveal){
    const l=1180,t=reveal?921:796,cw=346,ch=reveal?166:265,k=4;
    const g=ctx('birrPage',cw*k,ch*k);
    g.scale(k,k);g.translate(-l,-t);
    g.drawImage(im,l,t,cw,ch,l,t,cw,ch);
    const [u,v,r,b]=f.box;
    g.lineWidth=1.6;
    // Keep the original height and leading edge of the crop.
    if(!reveal){
      g.fillStyle='#e9f2ff';g.fillRect(u,v,r-u,b-v);
      g.fillStyle=blue;g.font='600 14px "IBM Plex Mono"';g.textAlign='center';g.fillText('?',(u+r)/2,v+18);
    }
    g.strokeStyle=reveal?red:blue;g.strokeRect(u-2,v-2,r-u+4,b-v+4);
  }
  function claim(){
    head.textContent='Three readers agree';
    const list=ex.engines.map(o=>{
      const v=o.predictions[ex.target];
      const score=v.score==null?'—':Number(v.score).toFixed(o.name==='PP-OCRv6'?5:2);
      return `<div class="model"><span>${esc(o.name)}</span><span>${esc(v.text)}</span><span>${score}</span></div>`;
    }).join('');
    picture.innerHTML=canvas('birrPage','Original pressure table with the target cell covered')+caption('Tension of vapour · Midnight','4 Jan · inches');
    context(false);
    story.innerHTML=`<p>Three systems read this entry as <strong>197</strong>. Two give it a score above 0.99. Would you accept it?</p>
      <div class="model head"><span>Reader</span><span>Text</span><span>Score</span></div>${list}
      <p class="small">All three saw the same field. Apple Vision ran later. The scores use different scales. InkProof receives only the first reading and the page.</p>`;
    action('Uncover the entry',()=>scene(1));
  }
  function reveal(){
    head.textContent='The mark before the 1';
    const judge=judgeFor(ex,'197','·197');
    picture.innerHTML=canvas('birrPage','The uncovered original table. A small spot precedes 197.')+
      caption('Scan · selected entry in red','x 1364, y 994')+
      `<div class="birrDetails">${canvas('birrNumber','The complete 50 by 26 crop with the raised point outlined')}${canvas('birrRefs','A grid of sixteen source marks used to estimate the point')}</div>`+
      caption('The selected field','16 other marks');
    context(true);
    const g=ctx('birrNumber',750,390);
    g.drawImage(im,x,y,50,26,0,0,750,390);
    g.strokeStyle=red;g.lineWidth=6;g.strokeRect(11,11,98,98);
    const d=ctx('birrRefs',416,416);
    d.fillStyle='#fff';d.fillRect(0,0,416,416);
    refs.forEach((r,i)=>{
      const [u,v,a,b]=r.box;
      d.drawImage(im,Math.round((u+a)/2)-5,Math.round((v+b)/2)-5,10,10,i%4*104+3,Math.floor(i/4)*104+3,98,98);
    });
    story.innerHTML=`<div class="fFinding"><del>197</del> ${icon('arrow',21)} <strong>·197</strong></div>
      <p>The small mark fits a raised point better than blank paper. Reading it as a decimal makes the value <b>0.197 inches</b>, a factor of 1,000 smaller.</p>
      <p>The digits locate a gap. Sixteen marks elsewhere on this page supply its shape. Only that gap is tested.</p>
      ${judge?`<p class="small">A separate verifier, Jev, rejected both readings at 0.5. It scored 197 at ${judge.original} and ·197 at ${judge.other}.</p>`:''}
      <p class="small">Selected after scoring. Both blind visual checks saw the point, one with uncertainty. A column rule could also flag this entry.</p>`;
    action('How fragile is the evidence?',()=>scene(2));
    action('Test a smaller crop',()=>proof(f),false);
  }
  function samples(){
    head.textContent='One sample can tip the result';
    picture.innerHTML=canvas('birrGrid','The field enlarged on the exact 25 by 13 sample grid. The changed blocks are outlined.')+
      caption('<span id="birrGridLabel">Original field</span>','25 × 13 blocks')+
      `<div class="birrLedger">
        <div><span>Gap on scan</span><strong id="birrBefore"></strong></div>
        <div>${icon('arrow',17)}</div>
        <div><span>Gap after edit</span><strong id="birrAfter"></strong></div>
        <div id="birrWinner" role="status"></div>
      </div>
      <p class="small">Positive favors a point. Negative favors blank paper. The gap is the difference of squared pixel errors. The OCR and fitting stages stay fixed.</p>`;
    story.innerHTML=`<p>The scan repeats each value in a 2 × 2 square. Four changed pixels can amount to one changed sample.</p>
      <div class="birrModes" aria-label="Hypothetical changes">
        <button id="turnWhite" aria-pressed="true">One sample</button>
        <button id="paperEdits" aria-pressed="false">Two samples</button>
      </div>
      <p id="birrLimit"></p>
      <div class="wellSlider"><label for="birrValue">Replace with gray</label><output id="birrReadout" for="birrValue"></output></div>
      <input id="birrValue" type="range" min="0" max="255" value="255">
      <div class="wellPresets"><button id="undoGrid">Original</button><button id="usePaper">Paper · 216</button><button id="useWhite">White · 255</button></div>
      <p class="small" id="birrSetting"></p>`;
    let preset='grid';
    const grid=ctx('birrGrid',1250,650);
    const val=$('birrValue');
    const signed=n=>(n<0?'−':n>0?'+':'')+Math.abs(n).toLocaleString('en-US');
    function recalc(){
      const result=ex.samples[preset], test=result.reversal;
      const choice=Number(val.value), img=src.slice();
      const j=preset==='grid'?1:0;
      const groups=test.changes;
      for(const [gx,gy] of groups){
        for(let i=0;i<w*h;i++)if(Math.floor((x+i%w)/2)===gx&&Math.floor((y+Math.floor(i/w))/2)===gy)img[i]=choice;
      }
      const gap=v=>v.reduce((s,p,i)=>s+(p-a[j][i])**2-(p-z[j][i])**2,0);
      const v=val.dataset.original==='yes'?src:img,score=gap(v);
      grid.drawImage(im,x,y,50,26,0,0,1250,650);
      for(let r=0;r<13;r++)for(let c=0;c<25;c++){
        const l=c*50,t=r*50;
        if(c<7){
          const shade=v[r*2*w+c*2];
          grid.fillStyle=`rgb(${shade},${shade},${shade})`;grid.fillRect(l,t,50,50);
        }
        grid.strokeStyle='rgba(30,45,60,.11)';grid.lineWidth=1.8;grid.strokeRect(l,t,50,50);
      }
      grid.strokeStyle=blue;grid.lineWidth=4;grid.setLineDash([11,10]);
      grid.strokeRect(3,3,344,644);grid.setLineDash([]);
      let changes=0;
      for(const [gx,gy] of groups){
        const c=gx-x/2,r=gy-y/2;
        if(v[r*2*w+c*2]!==src[r*2*w+c*2])changes++;
        grid.strokeStyle=red;grid.lineWidth=5;grid.strokeRect(c*50+2,r*50+2,46,46);
      }
      $('birrGridLabel').textContent=changes?`Experiment · ${changes} changed`:'Original field';
      $('birrReadout').textContent=val.dataset.original==='yes'?'Original':String(choice);
      $('birrBefore').textContent=signed(gap(src));$('birrAfter').textContent=signed(score);
      $('birrAfter').style.color=score>0?blue:score<0?red:black;
      $('birrWinner').textContent=score>0?'Point wins':score<0?'Blank wins':'Tie';
      $('birrWinner').style.color=$('birrAfter').style.color;
    }
    function edit(v){
      val.dataset.original=v==null?'yes':'no';
      val.value=v??144;recalc();
    }
    function select(key){
      preset=key;
      const single=key==='grid';
      $('turnWhite').setAttribute('aria-pressed',single);
      $('paperEdits').setAttribute('aria-pressed',!single);
      $('birrLimit').textContent=single?'With a half-pixel shift, changing one sample to pure white reverses the fit. Try the paper shade instead.':'With replacements fixed at the paper shade, one change never suffices. Two suffice even without a shift.';
      $('birrSetting').textContent=(single?'Template shifted ½ pixel right.':'Original registration.')+' Blue outlines the comparison. Red shows the selected samples. The proof covers the preset, independent of the slider.';
      edit(single?255:216);
    }
    $('turnWhite').onclick=()=>select('grid');
    $('paperEdits').onclick=()=>select('paper');
    $('undoGrid').onclick=()=>edit(null);
    $('usePaper').onclick=()=>edit(216);
    $('useWhite').onclick=()=>edit(255);
    val.oninput=()=>edit(val.value);
    select(preset);
    action('Save preset proof',()=>download(JSON.stringify(ex.samples[preset],null,2),'application/json','inkproof-samples-'+preset+'.json'));
    action('Inspect the original',()=>open(f),false);
  }
  function scene(i,focus=true){
    for(const t of box.querySelectorAll('[data-birr]'))t.setAttribute('aria-pressed',Number(t.dataset.birr)===i);
    actions.replaceChildren();
    [claim,reveal,samples][i]();
    if(focus)head.focus({preventScroll:true});
    $('modalContent').scrollTop=0;dialog.scrollTop=0;
  }
  box.querySelectorAll('[data-birr]').forEach(t=>t.onclick=()=>scene(Number(t.dataset.birr)));
  $('caseOpen').onclick=()=>open(f);
  scene(initial,false);
}
