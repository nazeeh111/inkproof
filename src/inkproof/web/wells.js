'use strict';
// A trace of two registered cases. All reported outcomes were captured in Python.
// The page viewer, graph traversal and manual interventions execute offline.
async function showWells({report,initial,modal,proof,readImage,open,icon,esc,download}){
  const $=id=>document.getElementById(id);
  const data=report.example, exp=data.experiment, graph=data.opening;
  const items=report.pages.flatMap(p=>p.findings);
  const hit=items.find(f=>f.ids[0]===data.target), miss=items.find(f=>f.ids[0]===data.missed);
  const controls=items.find(f=>f.ids[0]==='wsp887-120-r15c05');
  if(!hit||!miss||!controls||!graph||graph.schema!=='inkproof.opening/1'||
     exp.runs?.length!==6||!graph.paths||graph.paths.length!==graph.k)throw Error('Incomplete well record.');
  const sourceName='U.S. Geological Survey · Water-Supply Paper 887 · 1942';
  modal('Well records · 1942',`<div id="well">
    <div class="forecastRail" aria-label="Investigation steps">
     ${['The reading','The point','The failure','The paths'].map((s,i)=>`<button data-scene="${i}" aria-pressed="false"><span>${i+1}</span> ${s}</button>`).join('')}
    </div>
    <div class="caseGrid">
     <div id="casePicture"></div>
     <section class="caseStory"><h3 id="caseHeading" tabindex="-1"></h3><div id="caseWords"></div><div id="caseActions"></div></section>
    </div>
    <div class="caseFoot"><span>${sourceName} <span id="caseFolio"></span></span>
     <button class="outline" id="caseOpen">Open this field ${icon('right',15)}</button></div></div>`,true);
  const container=$('well'),dialog=$('modal');
  dialog.classList.add('challenge','wells');
  const imgs=await Promise.all(report.pages.map(readImage));
  if(!container.isConnected||!dialog.open)return;
  const ctxOf=(id,w,h)=>{
    const c=$(id);c.width=w;c.height=h;
    const ctx=c.getContext('2d');ctx.imageSmoothingEnabled=false;
    ctx.fillStyle='#fff';ctx.fillRect(0,0,w,h);
    return ctx;
  };
  const blue='#125eb7',red='#ab283c',ink='#171a1d';
  const caption=(l,r)=>`<div class="caseCaption"><span>${l}</span><span class="mono">${r}</span></div>`;
  const canvas=(id,description)=>`<canvas id="${id}" aria-label="${description}"></canvas>`;
  const picture=$('casePicture'),story=$('caseWords'),actions=$('caseActions');
  const stage=$('caseHeading');
  let current;
  function row(name,reading,score){
    return `<div class="model"><span>${esc(name)}</span><span>${esc(reading)}</span><span>${esc(score)}</span></div>`;
  }
  function engines(run){
    return '<div class="model head"><span>Reader</span><span>Text</span><span>Score</span></div>'+
    row('PP-OCRv6',run.readers.ppocr.text,Number(run.readers.ppocr.score).toFixed(5))+
    row('Tesseract',run.readers.tesseract.text,Number(run.readers.tesseract.score).toFixed(2));
  }
  function button(label,action,primary=false){
    const b=document.createElement('button');
    b.className=primary?'dark':'caseLink';
    b.innerHTML=esc(label)+(primary?icon('right',16):'');
    b.onclick=action;actions.appendChild(b);
  }
  function field(id,f,mask=false){
    const [x,y,r,b]=f.box,im=imgs[f.page-1],w=r-x,h=b-y;
    const vw=f===hit?574:308, vh=f===hit?238:138, scale=4;
    const l=Math.round((x+r-vw)/2),top=Math.round((y+b-vh)/2);
    const ctx=ctxOf(id,vw*scale,vh*scale);ctx.scale(scale,scale);
    ctx.drawImage(im,l,top,vw,vh,0,0,vw,vh);ctx.translate(-l,-top);
    if(mask){
      ctx.fillStyle='#e4edf9';ctx.fillRect(x-2,y-2,w+4,h+4);
      ctx.fillStyle=blue;ctx.font='600 15px "IBM Plex Sans"';ctx.textAlign='center';
      ctx.textBaseline='middle';ctx.fillText('?',(x+r)/2,(y+b)/2);
    }
    ctx.lineWidth=.95;ctx.strokeStyle=mask?blue:red;
    ctx.strokeRect(x-2.5,y-2.5,w+5,h+5);
  }
  function enlarge(id,f,level=100,pad=0){
    const [x,y,r,b]=f.box,w=r-x,h=b-y,im=imgs[f.page-1];
    const patch=document.createElement('canvas');patch.width=w+2*pad;patch.height=h+2*pad;
    const pc=patch.getContext('2d');
    pc.drawImage(im,x-pad,y-pad,patch.width,patch.height,0,0,patch.width,patch.height);
    if(f===hit&&level!==100){
      const [left,top,right,bottom]=exp.mark;
      pc.fillStyle='rgba(255,255,255,'+(1-level/100)+')';
      pc.fillRect(left-x+pad,top-y+pad,right-left,bottom-top);
    }
    const ctx=ctxOf(id,1020,480),s=Math.floor(Math.min(924/patch.width,415/patch.height));
    ctx.fillStyle='#f1f3f5';ctx.fillRect(0,0,1020,480);
    ctx.translate((1020-patch.width*s)/2,(480-patch.height*s)/2);ctx.scale(s,s);
    ctx.drawImage(patch,0,0);
    ctx.strokeStyle=pad?blue:'#a9b3bd';ctx.lineWidth=2/s;ctx.strokeRect(0,0,patch.width,patch.height);
    if(pad){ctx.setLineDash([.35,.35]);ctx.strokeStyle='#929ca6';ctx.strokeRect(pad,pad,w,h);}
  }
  function submission(){
    stage.textContent='Is the reading complete?';
    picture.innerHTML=canvas('caseScene','Surrounding well measurements with one entry hidden')+
      caption('One field hidden','30 × 24 px')+
      '<div class="caseClaim"><div><span>Extracted value</span><strong>4 <i>ft</i></strong></div><div>Height of measuring point<br>above land surface</div></div>';
    field('caseScene',hit,true);
    story.innerHTML='<p>Two OCR engines read the same number in this well table. One gave its only character a score above 0.999.</p>'+
      engines(exp.runs[0])+
      '<p class="small">These are the actual scores on the original crop. They use different scales. Neither score entered InkProof.</p>';
    button('Uncover the scan',()=>go(1),true);
  }
  function contrast(){
    stage.textContent='A tenfold difference';
    picture.innerHTML=canvas('wellSource','Source crop at the selected point contrast and margin')+
      '<div id="whichImage"></div><div class="wellSlider"><label for="fade">Point contrast</label><output id="fadeOut" for="fade"></output></div>'+
      '<input id="fade" type="range" min="0" max="100" step="20" value="100">'+
      '<div class="wellPresets"><button id="erased">Erase</button><button id="weak">Try 40%</button><button id="original">Original</button></div>'+
      '<label class="caseBorder"><input id="wellMargin" type="checkbox"> Include one pixel of paper around the box</label>';
    story.innerHTML=`<div class="fFinding"><del>4</del>${icon('arrow')}<strong>.4</strong></div>
      <div id="scoreReadings"></div><div id="inkFinding" role="status"></div>
      <p id="contrastNote"></p><p class="small">Replay of six OCR runs on tight crops. The margin option changes InkProof’s inspection box only.</p>`;
    const update=()=>{
      const level=Number($('fade').value),pad=Number($('wellMargin').checked);
      const run=exp.runs.find(r=>r.contrast===level);
      const outcome=pad?run.borders[0]:run;
      const flag=outcome.status==='flag';
      enlarge('wellSource',hit,level,pad);
      $('fadeOut').textContent=level+'%';
      stage.textContent=level===0?'The point has been erased':'A tenfold difference';
      story.querySelector('.fFinding').hidden=level===0;
      $('fade').setAttribute('aria-valuetext',level+' percent, '+(level===100?'original scan':'edited copy'));
      $('whichImage').innerHTML=caption(level===100?'Original page pixels':'Edited copy · 22 pixels changed',pad?'32 × 26 px':'30 × 24 px');
      $('scoreReadings').innerHTML=engines(run);
      $('inkFinding').innerHTML=`<span>InkProof</span><strong class="${flag?'flag':'supported'}">${flag?'Flagged':'Supported'} · ${esc(outcome.proposal)}</strong>`;
      let note='A small mark at the lower left changes 4 feet to 0.4 feet. The point occupies 22 dark pixels.';
      if(level===0)note='With the mark erased, the digit stands alone. Both engines read 4, and InkProof supports it.';
      else if(level<=40)note=pad?'The added border contains 112 white pixels. The mark now falls inside the crop. InkProof flags it and withholds a correction.':'Both scores exceed 0.95. InkProof also misses the faint point. Try including one pixel of paper around the box.';
      else if(level<100)note='Tesseract now reads the point. PP-OCRv6 still omits it. InkProof flags the original claim of 4.';
      $('contrastNote').textContent=note;
      for(const [id,n] of [['weak',40],['original',100],['erased',0]])$(id).setAttribute('aria-pressed',level===n);
    };
    $('fade').oninput=$('wellMargin').onchange=update;
    for(const [id,n] of [['weak',40],['original',100],['erased',0]])$(id).onclick=()=>{$('fade').value=n;update();};
    update();
    button('When InkProof is wrong',()=>go(2),true);
    button('Proof on the original',()=>proof(hit));
  }
  const decode=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0));
  const [lx,ty,rx,by]=graph.box,gw=rx-lx,gh=by-ty;
  if(gw!==16||gh!==25||graph.k!==6)throw Error('Expected the registered 16 × 25 case.');
  function stamp(id,bytes,invert=false){
    const c=ctxOf(id,gw,gh),z=decode(bytes);
    if(z.length!==gw*gh)throw Error('Expected a complete glyph plane.');
    for(const [i,n] of z.entries()){
      const g=invert?255-n:n;
      c.fillStyle=`rgb(${g},${g},${g})`;c.fillRect(i%gw,Math.floor(i/gw),1,1);
    }
  }
  function failure(){
    stage.textContent='The wrong digit won';
    picture.innerHTML=canvas('caseScene','Unedited measurements centered on 5.37')+caption('Original scan','Page 144')+
      '<div id="sourceFigures">'+
      ['Source','Fitted 8','Fitted 3'].map((s,i)=>`<div>${canvas('native'+i,s)}<span>${s}</span></div>`).join('')+'</div>';
    field('caseScene',miss);
    const ref=graph.references[0];stamp('native0',graph.source);stamp('native1',ref.a,true);stamp('native2',ref.b,true);
    const stat=miss.evidence.comparison.witness.metrics;
    story.innerHTML=`<p>Here both readers got <b>5.37</b> right. The benchmark deliberately changed the 3 to an 8. InkProof supported the planted <b>5.87</b>.</p>
      <div class="caseErrors">${row('Fitted 8',Number(stat.loss_a).toLocaleString('en'),'Closer')}${row('Fitted 3',Number(stat.loss_b).toLocaleString('en'),'')}</div>
      <p class="small">Squared error against the source. Lower wins.</p>
      <p>The 8 stays ahead even after small shifts and blur. A valid proof can preserve a wrong answer. Look at the left edge of the digit.</p>`;
    button('Trace the openings',()=>go(3),true);button('Inspect the proof',()=>proof(miss));
  }
  // The observed binary image is immutable. Blue is evidence, red is a hypothetical barrier.
  function paths(){
    stage.textContent='Six ways out';
    picture.innerHTML=`<div class="wellTest">
      <div class="tracePanel"><canvas id="walk" width="384" height="600" tabindex="0" aria-label="Digit grid. Use the arrow keys and Space to toggle a paper pixel." aria-describedby="gridHelp"></canvas></div>
      <div class="traceTools">
      <div class="tracePreview">${canvas('seedPreview','Fitted eight with shared paper locations highlighted')}<span>Fitted 8</span></div>
      <button id="paperPaths" class="outline" aria-pressed="true">Trace paths</button>
      <button id="agreePaths" class="outline" aria-pressed="false">Compare fits</button>
      <button id="sealPaper" class="outline">Block exits</button>
      <button id="resetPaper">Reset</button></div></div>
      <div id="walkStatus" role="status"></div>
      <p class="small" id="gridHelp">Click a paper pixel or use arrows and Space to try a barrier. The source stays unchanged.</p>`;
    story.innerHTML=`<p>Across the tested fonts and shifts, the 8 encloses 39 shared paper pixels. The 3 leaves them open to the edge.</p>
      <p>In this scan, six separate paths lead out. To seal the openings while preserving those 39 pixels, at least six others must darken. Try <b>Block exits</b> to see a cut of exactly six.</p>
      <div class="small" id="strongNote" hidden>Each of the three paths shown stays clear in all 48 renderings of 3. The orange squares cross ink in all 48 renderings of 8. The bank uses seven faces plus the fitted pair, with six settings each.</div>
      <details><summary>Where this check can fail</summary>
        <p class="small">Chosen after seeing the mistake. Widening the template threshold range from 115–140 to 102–153 leaves no shared pixels. Damaged print can open a real 8 too. Below is 184.9 on the other sheet.</p>${canvas('damaged','A damaged eight in 184.9 at the original coordinates')}</details>`;
    const source=decode(graph.source),index=([x,y])=>(y-ty)*gw+x-lx;
    const starts=new Set(graph.seeds.map(index));
    const traces=graph.paths.map(path=>path.map(index));
    const cut=graph.cut.map(index);
    if(source.length!==gw*gh||starts.size!==39||[...starts,...traces.flat(),...cut].some(i=>!Number.isInteger(i)||i<0||i>=gw*gh||source[i]!==255))throw Error('Changed paper paths.');
    const seed=$('seedPreview');stamp('seedPreview',graph.references[0].a,true);
    const seedCtx=seed.getContext('2d');seedCtx.fillStyle='#5ba3ff';
    for(const n of starts)seedCtx.fillRect(n%gw,Math.floor(n/gw),1,1);
    enlarge('damaged',controls);
    const canvasNode=$('walk'),g=canvasNode.getContext('2d'),s=24;
    const block=new Set();
    let show=true,strong=false,active=cut[0];
    const center=i=>[(i%gw+.5)*s,(Math.floor(i/gw)+.5)*s];
    function accessible(){
      const queue=[],seen=new Set();
      function add(i){
        if(i>=0&&i<gw*gh&&source[i]===255&&!seen.has(i)&&!block.has(i)){
          seen.add(i);queue.push(i);
        }
      }
      for(let i=0;i<gw*gh;i++){
        if(!Math.min(i%gw,gw-1-i%gw,Math.floor(i/gw),gh-1-Math.floor(i/gw)))add(i);
      }
      for(const i of queue){
        if(i%gw)add(i-1);
        if(i%gw!==gw-1)add(i+1);
        add(i+gw);add(i-gw);
      }
      return [...starts].filter(i=>seen.has(i)).length;
    }
    function draw(){
      for(const [i,v] of source.entries()){
        const [x,y]=center(i);
        g.fillStyle=v===0?ink:block.has(i)?red:starts.has(i)?'#bad9ff':'white';
        g.fillRect(x-s/2,y-s/2,s,s);g.strokeStyle=v===0?'#ffffff1c':'#15254b20';
        g.lineWidth=1;g.strokeRect(x-s/2,y-s/2,s,s);
      }
      const routes=strong?graph.shared.paths.map(p=>p.map(index)):traces;
      if(show)for(const path of routes){
        let i=0;g.lineWidth=5;g.strokeStyle=blue;g.beginPath();g.lineJoin='round';
        for(;i<path.length&&!block.has(path[i]);i++)g.lineTo(...center(path[i]));
        if(i===path.length)g.lineTo(0,center(path[i-1])[1]);g.stroke();
        g.beginPath();g.fillStyle=blue;g.arc(...center(path[0]),6,0,2*Math.PI);g.fill();
      }
      if(strong)for(const mark of graph.shared.crossings){
        const [x,y]=center(index(mark.point));g.fillStyle='#f8aa25';g.fillRect(x-7,y-7,14,14);
        g.strokeStyle='#593810';g.lineWidth=2;g.strokeRect(x-7,y-7,14,14);
      }
      if(document.activeElement===canvasNode){
        const [x,y]=center(active);
        g.strokeStyle='#f29500';g.lineWidth=3;g.strokeRect(x-s/2+1.5,y-s/2+1.5,s-3,s-3);
      }
      const count=accessible();
      $('walkStatus').textContent=(count?count+' of 39 still reach an edge':'All 39 sealed')+' · '+block.size+(block.size===1?' pixel darkened':' pixels darkened');
      if(strong)$('walkStatus').textContent='3 paths match every tested 3 · 48 settings';
      $('paperPaths').setAttribute('aria-pressed',show);
      $('agreePaths').setAttribute('aria-pressed',strong);
      $('strongNote').hidden=!strong;
      $('gridHelp').textContent=strong?'Orange squares are white in the source but dark in every tested 8. Turn off Compare fits to edit a barrier.':
        'Click a paper pixel or use arrows and Space to try a barrier. The source stays unchanged.';
      $('paperPaths').disabled=$('sealPaper').disabled=strong;
      $('sealPaper').textContent=block.size?'Clear barrier':'Block exits';
      canvasNode.setAttribute('aria-description','Column '+(active%gw+1)+', row '+(Math.floor(active/gw)+1)+'. '+
        (source[active]===0?'Source ink.':starts.has(active)?'Protected paper.':block.has(active)?'Barrier.':'Paper.'));
    }
    function toggle(i){
      if(strong)return;
      if(!starts.has(i)&&source[i]===255){
        if(block.has(i))block.delete(i);else block.add(i);
      }
      draw();
    }
    canvasNode.onclick=e=>{
      const px=Math.floor((e.offsetX/canvasNode.clientWidth)*gw),py=Math.floor((e.offsetY/canvasNode.clientHeight)*gh);
      if(px>=0&&px<gw&&py>=0&&py<gh){active=py*gw+px;toggle(active);}
    };
    canvasNode.onkeydown=e=>{
      const a=e.key;if(!['ArrowLeft','ArrowRight','ArrowDown','ArrowUp',' ','Enter'].includes(a))return;
      e.preventDefault();
      if(a===' '||a==='Enter'){toggle(active);return;}
      if(a==='ArrowLeft'&&active%gw)active--;
      if(a==='ArrowRight'&&active%gw<gw-1)active++;
      if(a==='ArrowUp'&&active>=gw)active-=gw;
      if(a==='ArrowDown'&&active<(gh-1)*gw)active+=gw;
      draw();
    };
    canvasNode.onfocus=canvasNode.onblur=draw;
    $('agreePaths').disabled=!graph.shared;
    $('agreePaths').onclick=()=>{strong=!strong;block.clear();show=true;draw();};
    $('paperPaths').onclick=()=>{show=!show;draw();};
    $('sealPaper').onclick=()=>{if(block.size)block.clear();else cut.forEach(i=>block.add(i));draw();};
    $('resetPaper').onclick=()=>{block.clear();show=true;strong=false;draw();};draw();
    button('Review the digit',()=>open(miss),true);
    button('Save path evidence',()=>download(JSON.stringify(graph),'application/json','inkproof-opening.json'));
  }
  function go(i){
    current=i<2?hit:miss;
    actions.replaceChildren();
    $('caseFolio').textContent=i<2?'· p. 120':'· p. 144';
    container.querySelectorAll('[data-scene]').forEach(b=>b.setAttribute('aria-pressed',Number(b.dataset.scene)===i));
    [submission,contrast,failure,paths][i]();
    dialog.scrollTop=0;
    if(i!==initial)stage.focus({preventScroll:true});
  }
  $('caseOpen').onclick=()=>open(current);
  for(const b of container.querySelectorAll('[data-scene]'))b.onclick=()=>go(Number(b.dataset.scene));
  go(initial);
}
