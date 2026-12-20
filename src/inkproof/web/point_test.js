'use strict';
// In-browser inspection uses only the displayed gray samples. A digit count
// is supplied as a condition. Characters are placeholders for the slot labels.
async function makePointTest({focused, getPage, dialog, download, icon, back, initial}) {
  const $=id=>document.getElementById(id);
  const plane=(w,h)=>{
    const c=document.createElement('canvas');
    c.width=w;c.height=h;
    return c;
  };
  const read=(im,x,y,w,h)=>{
    const c=plane(w,h),ctx=c.getContext('2d');
    ctx.fillStyle='#fff';ctx.fillRect(0,0,w,h);
    ctx.drawImage(im,x,y,w,h,0,0,w,h);
    const rgba=ctx.getImageData(0,0,w,h).data;
    const gray=new Uint8Array(w*h);
    for(let i=0;i<gray.length;i++){
      const p=i*4;
      gray[i]=(19595*rgba[p]+38470*rgba[p+1]+7471*rgba[p+2]+32768)>>16;
    }
    return gray;
  };
  const positioned=focused && focused.box[2]-focused.box[0]<=256 &&
    focused.box[3]-focused.box[1]<=128 && focused.box[2]>focused.box[0] &&
    focused.box[3]>focused.box[1] && focused.labels.length<=12 && focused.labels.length;
  dialog('Where can the point go?',`<div id="pointTest">
    <div class="ptTop">
      <select id="ptCase" aria-label="Test image"></select>
      <button id="ptOpen" class="outline">${icon('folder',16)} Open image</button>
      <input type="file" id="ptFile" accept="image/png,image/jpeg,image/webp" hidden>
      <button id="ptSave" class="dark" disabled>Export test ${icon('download',15)}</button>
    </div>
    <div id="ptError" role="alert"></div>
    <div id="ptPicker" hidden></div>
    <div id="ptResults">
      <div id="ptContext" hidden>
        <div class="ptStory" aria-live="polite">
          <h3 id="ptContextTitle"></h3>
          <p id="ptContextNote"></p>
        </div>
        <div class="ptActions">
          <button id="ptWiden" class="dark" aria-pressed="false"></button>
          <button id="ptNext" class="outline" hidden>Next case ${icon('right',16)}</button>
        </div>
      </div>
      <div id="apMount" hidden></div>
      <div id="ptPlacement">
      <div class="ptGrid">
        <section class="ptVisual">
          <div class="ptLabel"><h3>Source</h3><span id="ptCredit"></span></div>
          <div class="ptViewport"><canvas id="ptSource" aria-label="Source crop, enlarged without smoothing"></canvas></div>
          <div class="ptLabel"><h3 id="ptCaption">Closest mask</h3>
            <div class="ptTabs">
              <button id="ptDelta" aria-pressed="true">Conflicts</button>
              <button id="ptMask" aria-pressed="false">Mask</button>
            </div>
          </div>
          <div class="ptViewport" id="ptLower">
            <canvas id="ptFit" aria-label="One attaining layout"></canvas>
            <span id="ptNoMask" hidden>No attainable layout</span>
          </div>
          <div class="ptLegend">
            <span class="ptMinus">Remove ink</span><span class="ptPlus">Add ink</span>
            <span class="ptBand">Point region</span>
            <span id="ptReadout"></span>
          </div>
        </section>
        <section class="ptChoices">
          <div id="ptStatus" role="status"></div>
          <div class="ptRow ptHead"><span>Position</span><span>Min. conflicts</span><span>Fits</span></div>
          <div id="ptRows" aria-label="Candidate positions"></div>
          <p class="small" id="ptDetail"></p>
        </section>
      </div>
      <div id="ptControls">
        <label>Digits
          <select id="ptDigits">${Array.from({length:12},(_,i)=>'<option>'+(i+1)+'</option>').join('')}</select>
        </label>
        <label>Point
          <select id="ptStyle"><option value="baseline">Low</option><option value="raised">Raised</option></select>
        </label>
        <label>Paper
          <select id="ptTone"><option value="auto">Standard</option><option value="pale">Pale</option></select>
        </label>
        <label>Faint pixels
          <select id="ptMethod">
            <option value="free">Independent</option>
            <option value="shared">Shared cutoff</option>
            <option value="soft">Shared ± drift</option>
          </select>
        </label>
        <label class="ptBudget">Allow <output id="ptNumber" for="ptBudget">2</output> <span id="ptUnit">conflicts</span>
          <input type="range" min="0" max="16" step="1" value="2" id="ptBudget" aria-label="Allowed pixel conflicts">
        </label>
      </div>
      <details id="ptAudit" hidden>
        <summary>Challenge the crop <span id="ptSummary"></span></summary>
        <div class="ptExtra">
          <section>
            <h3>Could the border belong elsewhere?</h3>
            <div class="ptViewport"><canvas id="ptOwner" aria-label="Source with edge-connected ink in red"></canvas></div>
            <p id="ptOwnerNote"></p>
            <p>Red marks possible ink linked to the outermost pixels. Test all ways to assign that ink to this field or to a neighbor. The table above uses the full crop.</p>
          </section>
          <section>
            <h3>Can the field begin with a full digit?</h3>
            <div class="ptViewport"><canvas id="ptStart" aria-label="First-stroke evidence"></canvas></div>
            <p id="ptStartNote"></p>
            <p id="ptStartKey"></p>
            <button class="outline" id="ptStartExport">Export first-stroke evidence</button>
          </section>
        </div>
      </details>
      <div id="ptFoot">
        <p id="ptNote"></p>
        <details><summary>How to interpret this test</summary>
          <p>It assumes one uninterrupted horizontal span for each digit, separated by blank columns, and at most one point before or between digits. It checks every legal split. The digit names are placeholders. Confirm the count and type style separately.</p>
          <p>Each disagreement with certain ink or paper costs one stored pixel. A faint pixel can go either way. The shared model requires one cutoff for the whole crop. Drift permits a small local variation around it. All cutoffs use a single fixed vertical frame.</p>
          <p>Inspect a row to see a closest mask. An integer layout can absorb a spot into a digit by adding ink between them. Alternative masks can tie. A unique position holds only under these assumptions. Changing the allowance after seeing a result is exploratory. A stain can look just like a mark. Repeated source samples can count several times.</p>
          <p class="mono" id="ptLevels"></p>
        </details>
      </div>
      </div>
    </div>
  </div>`,true);
  $('modal').classList.add('placement');
  const root=$('pointTest');
  if(back){
    const button=document.createElement('button');
    button.type='button';button.textContent='Back to 487';button.onclick=back;
    root.querySelector('.ptTop').prepend(button);
  }
  const fields=['ptDigits','ptStyle','ptTone','ptMethod','ptBudget'];
  const options=$('ptCase');
  const cases=PointExamples.map(d=>({...d,gray:Uint8Array.from(atob(d.gray),c=>c.charCodeAt(0))}));
  for(const item of TwinCases){
    const id=item.letter;
    const title=id==='rule'?'A line beside 750,7':'The 487 test · '+id;
    const {source_sha256,page_sha256,box}=item.origin;
    cases.push({key:'pair-'+id,title,credit:item.credit,style:item.style,labels:item.digits,
      gray:Uint8Array.from(atob(item.gray),c=>c.charCodeAt(0)),box,tone:'auto',budget:2,
      origin:{file_sha256:source_sha256,page_sha256,box,page:1,dpi:180},
      note:id==='rule'?'The printed field reads 750,7. Open Challenge the crop to see why the apparent fit is unsafe.':
        'Change the assumed style or the allowed conflicts to test the reading. The 487 challenge asks a separate question about the first stroke.'});
  }
  // The embedded cases have no PDF text layer or recognition model.
  // Only the reading for the current aperture is shown. Pixel comparisons
  // always recompute locally using the controls below.
  for(const rec of ApertureCases){
    const {key,origin,count,extended,reads,scan,label}=rec;
    const x=origin.box[0]-extended[0],w=origin.box[2]-origin.box[0];
    const sw=extended[2]-extended[0],h=extended[3]-extended[1];
    const pixels=Uint8Array.from(atob(rec.gray),c=>c.charCodeAt(0));
    const gray=new Uint8Array(w*h);
    for(let i=0;i<h;i++)gray.set(pixels.subarray(i*sw+x,i*sw+x+w),i*w);
    cases.push({key,origin,box:origin.box,gray,style:'baseline',budget:2,
      count,reads,label,controls:rec.controls,credit:'German Imperial Gazette · '+scan.slice(0,4),
      title:'Around '+reads[0].text+' · '+scan.slice(0,4),
      wider:{box:extended,gray:pixels},
      note:'These are recorded PP-OCRv6 readings. Scores are mean greedy glyph scores, not probabilities of correctness. The visual test assumes the published digit count and does not read the digits. On 600 fields, widening the crop reduced exact readings from 570 to 522.'});
  }
  const option=(id,title)=>options.add(new Option(title,id));
  if(positioned)option('selected','Selected field');
  for(const rec of cases)option(rec.key,rec.title);
  let input=null, result=null, picked=null,changes=true, local=null,job=0;
  let width,height,original=null,wide=false;
  const error=t=>{$('ptError').textContent=t;};
  const current=()=>result?.trials?.find(row=>row.position===picked);
  function colorImage(canvas,w,h,samples){
    // Use the same display scale for both apertures. The gray curtains
    // sit outside the arrays passed to the solver and receipt generator.
    const frame=(canvas.id==='ptSource'||canvas.id==='ptFit')&&original?.wider;
    const pad=frame?input.box[0]-frame.box[0]:0;
    canvas.width=frame?frame.box[2]-frame.box[0]:w;canvas.height=h;
    const ctx=canvas.getContext('2d'),data=ctx.createImageData(w,h);
    for(let j=0;j<w*h;j++){
      const v=samples(j);
      data.data.set(typeof v==='number'?[v,v,v,255]:[v[0],v[1],v[2],255],4*j);
    }
    if(frame){ctx.fillStyle='#d5dce4';ctx.fillRect(0,0,canvas.width,h);}
    ctx.putImageData(data,pad,0);
  }
  const setupCut=setupAperturePanel({download,icon,colorImage,error});
  function literal(slot){
    const n=Number($('ptDigits').value);
    const s=input.labels?.length===n?input.labels:'□'.repeat(n);
    const symbol=$('ptStyle').value==='raised'?'·':'.';
    return slot===-1?s:s.slice(0,slot)+symbol+s.slice(slot);
  }
  function draw(){
    const row=current(),canvas=$('ptFit'),ok=row?.mask!=null;
    $('ptMask').setAttribute('aria-pressed',String(!changes));
    $('ptDelta').setAttribute('aria-pressed',String(changes));
    canvas.hidden=!ok;$('ptNoMask').hidden=ok;
    $('ptLower').closest('section').classList.toggle('ptMuted',!ok||!changes);
    if(!ok){$('ptCaption').textContent='Closest mask';$('ptDetail').textContent='';return;}
    $('ptCaption').textContent=literal(picked)+'  ·  closest mask';
    const bits=atob(row.mask);
    const [lo,hi]=row.threshold==null?result.levels:[row.threshold-result.drift,row.threshold+result.drift+1];
    const span=picked<0?null:row.spans[picked];
    let removed=0,added=0;
    colorImage(canvas,width,height,i=>{
      const ink=(bits.charCodeAt(i>>3)>>(7-(i&7)))&1;
      const gray=input.gray[i];
      const x=i%width;
      if(!ink&&gray<=lo){
        removed++;return changes?[0,96,231]:255;
      }
      if(ink&&gray>=hi){
        added++;return changes?[220,38,48]:20;
      }
      const dot=span&&x>=span[0]&&x<span[1];
      if(!changes)return ink?20:255;
      if(ink)return gray<=lo?(dot?[21,88,69]:42):(dot?[80,157,132]:161);
      return dot?[210,240,229]:253;
    });
    $('ptFit').setAttribute('aria-label',`${literal(picked)}. Remove ${removed} ink pixels and add ${added}.`);
    $('ptDetail').textContent=`Remove ${removed} · Add ${added}${row.threshold==null?'':' · Cutoff '+row.threshold}`+
      (span?' · Mark in columns '+(input.box[0]+span[0])+'–'+(input.box[0]+span[1]-1):' · No separate point');
    $('ptLevels').textContent=`Ink ≤ ${result.levels[0]} · Paper ≥ ${result.levels[1]} · ${result.uncertain} uncertain pixels`+
      (result.thresholds?` · Shared ${result.thresholds.join('–')} ± ${result.drift}`:'');
  }
  function update(){
    const choice=$('ptStatus');
    const valid=result.compatible;
    let title,body;
    if(!result.trials.length){
      title='Insufficient detail';
      body='The crop is too short or has too little contrast to compare positions.';
    }else if(valid.length===0){
      title='No layout fits';
      body='Check the digit count, crop and print style. Leave the point unresolved.';
    }else if(valid.length>1){
      title=valid.length+' readings fit';
      body='More than one position is possible. The test abstains.';
    }else{
      title=valid[0]===-1?'Only the integer fits':valid[0]===0?'Only a leading point fits':'One point position fits';
      body='Under these assumptions, the only fit is '+literal(valid[0])+'. Digit identities remain unchecked.';
    }
    const h=document.createElement('h3'),p=document.createElement('p');
    h.textContent=title;p.textContent=body;choice.replaceChildren(h,p);
    const rows=$('ptRows');
    rows.replaceChildren();
    for(const row of result.trials){
      const k=row.position,inSet=valid.includes(k);
      const li=document.createElement('button');
      li.type='button';li.className='ptRow';li.disabled=row.distance==null;
      li.setAttribute('aria-pressed',String(k===picked));
      const name=k===-1?'No point':k===0?'Leading point':'Point after '+k;
      li.setAttribute('aria-label',name+(row.distance==null?' unavailable':`, ${row.distance} conflicts, ${inSet?'fits':'outside allowance'}`));
      const s=document.createElement('span'),q=document.createElement('span'),mark=document.createElement('span');
      s.textContent=literal(k);
      q.textContent=row.distance??'—';
      mark.textContent=inSet?'Yes':'—';
      li.classList.toggle('ptPass',inSet);
      li.append(s,q,mark);rows.appendChild(li);
      li.onclick=()=>{
        picked=k;
        for(const b of rows.children)b.setAttribute('aria-pressed',String(b===li));
        draw();
      };
    }
    $('ptSave').disabled=!result.levels;
    draw();
  }
  function challengeEdges(){
    const details=$('ptAudit');
    details.hidden=true;
    $('ptStartExport').onclick=null;
    if(!result?.zones||result.schema!=='inkproof.positions/1')return;
    const {flexible,removed,mask,affected,position}=PositionEngine.ownership(result);
    const start=FirstStroke.compute(input.gray,width,height,result.budget,result.levels,result.zones.body);
    const caution=result.status==='unique'&&position===null;
    details.hidden=false;
    details.classList.toggle('ptCaution',caution);
    $('ptSummary').textContent=caution?'Placement depends on edge ink':
      position!==null?'Same placement whenever a fit exists':'Border and first-stroke tests';
    if(caution){
      $('ptStatus').querySelector('h3').textContent='Check the border';
      $('ptStatus').querySelector('p').textContent='The full crop favors '+literal(result.position)+
        ', but letting edge ink belong elsewhere loses the unique fit. Abstain and inspect the boundary.';
    }
    colorImage($('ptOwner'),width,height,i=>{
      const v=input.gray[i];
      return mask[i]?[233,Math.min(228,Math.round(45+.75*v)),Math.min(232,Math.round(55+.74*v))]:v;
    });
    const readings=ids=>ids.length?ids.map(literal).join(' · '):'none';
    $('ptOwnerNote').textContent=affected+' certain ink pixels at risk. Possible readings across assignments include '+
       readings(flexible.compatible)+'. After releasing all edge ink, the fits are '+readings(removed.compatible)+'.';
    if(!start)return;
    const keep=new Set((start.optimal?.samples||[]).map(([x,y])=>x+y*width));
    const changes=new Set(start.edits.map(([x,y])=>x+y*width));
    colorImage($('ptStart'),width,height,i=>{
      const v=input.gray[i];
      if(start.optimal){
        if(keep.has(i))return v<=result.levels[0]?[15,65,142]:[255,255,251];
        return ((i%width+Math.floor(i/width))%2)?[170,181,195]:[179,190,203];
      }
      return changes.has(i)?[216,46,53]:start.mask[i]?[27,31,37]:[248,248,248];
    });
    const count=start.distance;
    $('ptStartNote').textContent=(start.forced?'A blank or full-height start is excluded. ':'A blank or full-height start can fit. ')+
      'The closest rival needs '+count+' conflict'+(count===1?'':'s')+'. '+(start.optimal?keep.size+' of '+(width*height)+' pixels suffice.':'');
    $('ptStartKey').textContent=(start.optimal?'Blue is ink, white is paper and gray stays hidden. ':'Red shows changes in one rival. Faint pixels may change for free. ')+
      'A short stroke can be a broken digit, stain or fragment.';
    $('ptStartExport').hidden=!start.receipt;
    $('ptStartExport').onclick=async()=>{
      try{
        const r=await start.export();
        if(r&&root.isConnected)download(JSON.stringify(r,null,2),'application/json','inkproof-first-run.json');
      }catch(e){error('Could not export the first-run test. '+e.message);}
    };
  }
  function measure(){
    if(!input)return;
    const budget=Number($('ptBudget').value),digits=Number($('ptDigits').value);
    const style=$('ptStyle').value,method=$('ptMethod').value;
    $('ptNumber').textContent=String(budget);
    $('ptUnit').textContent=budget===1?'conflict':'conflicts';
    $('ptLevels').textContent='';
    const levels=($('ptTone').value==='pale'?PositionEngine.band(input.gray):null)||PositionEngine.contrast(input.gray);
    const drift=method==='free'?null:(method==='soft'&&levels?Math.floor((levels[1]-levels[0])/8):0);
    error('');
    try{
      result=PositionEngine.solve(input.gray,width,height,digits,{style,levels,budget,drift});
      if(!current()?.mask){
        const ranked=result.trials.filter(t=>t.mask).sort((a,b)=>a.distance-b.distance);
        picked=ranked[0]?.position??null;
      }
      update();
      challengeEdges();
    }catch(e){
      $('ptAudit').hidden=true;
      result=null;picked=null;error(e.message);
      $('ptRows').replaceChildren();$('ptSave').disabled=true;
      $('ptStatus').textContent='Cannot run this comparison. Try a smaller crop or independent thresholds.';
      $('ptLevels').textContent='';draw();
    }
  }
  function addContext(rec,image){
    const [x,y,r,b]=rec.box;
    const step=Math.min(Math.floor((b-y)/2),Math.floor((256-(r-x))/2));
    const x0=Math.max(0,x-step),x1=Math.min(image.naturalWidth||image.width,r+step);
    if(step<1||(x0===x&&x1===r))return rec;
    const pixels=read(image,x0,y,x1-x0,b-y);
    for(let i=0;i<rec.gray.length;i++){
      if(pixels[Math.floor(i/(r-x))*(x1-x0)+x-x0+i%(r-x)]!==rec.gray[i])
        throw new Error('The center of the wider crop changed. Choose the source again.');
    }
    return {...rec,wider:{box:[x0,y,x1,b],gray:pixels}};
  }
  function show(rec){
    original=rec;
    display(false,true);
  }
  function display(useWide,reset=false){
    wide=Boolean(useWide&&original.wider);
    const rec=wide?{...original,...original.wider,
      origin:{...original.origin,box:original.wider.box}}:original;
    picked=null;input=rec;
    options.value=rec.key;
    $('ptPicker').replaceChildren();$('ptPicker').hidden=true;
    $('ptResults').hidden=false;
    const [x,y,r,b]=rec.box;
    width=r-x;height=b-y;
    $('ptCredit').textContent=rec.credit;
    $('ptNote').textContent=rec.note;
    if(reset){
      $('ptDigits').value=String(rec.count||rec.labels?.length||3);
      $('ptStyle').value=rec.style;
      $('ptMethod').value=rec.key==='quarter'?'soft':'free';
      $('ptTone').value=rec.tone||(rec.style==='raised'?'pale':'auto');
      $('ptBudget').value=String(rec.budget);
    }
    $('modalTitle').textContent=rec.reads?'What’s outside the crop?':'Where can the point go?';
    setupCut(original,wide);
    $('ptContext').hidden=!rec.wider;
    if(rec.wider){
      const [a,,c]=rec.wider.box,[l,,r0]=original.box;
      const info=wide?'Added '+(l-a)+' px left and '+(c-r0)+' px right.':'Gray bands are outside the test.';
      const next=$('ptNext');
      next.hidden=!rec.reads;
      if(rec.reads){
        const currentRead=rec.reads[wide?1:0];
        $('ptContextTitle').textContent=(wide?'Wider crop':'Original crop')+' · PP-OCRv6 reads '+currentRead.text+
          ' · '+currentRead.confidence.toFixed(5);
        const outcome=rec.reads[1].text===rec.label?'The final 8 comes into view.':'The comma vanishes from the reading even though the score goes up.';
        $('ptContextNote').textContent=wide?
          'Original '+rec.reads[0].text+' · Reference '+rec.label+'. '+outcome:
          'Is the whole number here? '+info;
      }else{
        $('ptCredit').textContent='Page '+rec.origin.page+' · '+rec.box.join(', ');
        $('ptContextTitle').textContent=wide?'Wider crop':'Original crop';
        $('ptContextNote').textContent=info+' Exports use the active crop. Your review stays unchanged.';
      }
      $('ptWiden').textContent=wide?'Restore original':'Widen crop';
      $('ptWiden').setAttribute('aria-pressed',String(wide));
    }
    const measureAt=e=>{
      const rect=e.target.getBoundingClientRect();
      const displayWidth=e.target.width;
      const scale=Math.min(rect.width/displayWidth,rect.height/height);
      const left=rect.left+(rect.width-displayWidth*scale)/2;
      const top=rect.top+(rect.height-height*scale)/2;
      const col=Math.floor((e.clientX-left)/scale)-(rec.wider?x-rec.wider.box[0]:0);
      const line=Math.floor((e.clientY-top)/scale);
      restore();
      if(col>=0&&line>=0&&col<width&&line<height)
        $('ptReadout').textContent=`(${x+col}, ${y+line}) · Gray ${rec.gray[line*width+col]}`;
    };
    const restore=()=>{$('ptReadout').textContent=`${width} × ${height} px`;};
    for(const el of [$('ptSource'),$('ptFit')]){
      el.onpointermove=measureAt;
      el.onpointerleave=restore;

    }
    restore();
    colorImage($('ptSource'),width,height,i=>rec.gray[i]);
    measure();
  }
  async function select(key){
    const currentJob=++job;
    if(key==='local')return show(local);
    if(key!=='selected')return show(cases.find(c=>c.key===key));
    try{
      if(focused.gray)return show({...focused,key});
      const im=await getPage();
      if(!root.isConnected||currentJob!==job)return;
      const [x,y,r,b]=focused.box;
      show(addContext({...focused,key,gray:read(im,x,y,r-x,b-y)},im));
    }catch(e){error(e.message);}
  }
  options.onchange=()=>select(options.value);
  $('ptWiden').onclick=()=>display(!wide);
  $('ptNext').onclick=()=>{
    const n=ApertureCases.findIndex(d=>d.key===original.key);
    select(ApertureCases[(n+1)%ApertureCases.length].key);
  };
  for(const id of fields)$(id).onchange=()=>{if(id!=='ptBudget')picked=null;measure();};
  $('ptBudget').oninput=measure;
  $('ptDelta').onclick=()=>{changes=true;draw();};
  $('ptMask').onclick=()=>{changes=false;draw();};
  $('ptSave').onclick=async()=>{
    if(!result||!input)return;
    const selected=result,origin=input.origin;
    try{
      const proof=await PositionEngine.receipt(selected);
      if(origin){
        // The same crop may come from a bundled case, a report or a local file.
        // Use the same field order so identical receipts have identical bytes.
        const {box,page,dpi,file_sha256,page_sha256}=origin;
        proof.origin={box,page,dpi,file_sha256,page_sha256};
      }
      if(root.isConnected)download(JSON.stringify(proof,null,2),'application/json','inkproof-position.json');
    }catch(e){error('Could not build the crop receipt. '+e.message);}
  };
  function picker(image,file){
    const pick=$('ptPicker');
    $('ptResults').hidden=true;$('ptSave').disabled=true;
    pick.hidden=false;
    pick.innerHTML=`<h3>Draw a box around one printed number</h3>
      <p>Include every mark and a little blank paper. Drag on the image or enter coordinates from its top left. Use up to 256 × 128 pixels.</p>
      <div class="ptFrame"><div><canvas id="ptSheet" aria-label="Local image. Use the crop coordinates below for keyboard selection."></canvas>
        <div id="ptSelection" hidden></div></div></div>
      <div class="ptForm">
       ${['Left','Top','Width','Height'].map((t,i)=>`<label>${t}<input id="ptCoord${i}" type="number" min="${i<2?0:1}" step="1"></label>`).join('')}
       <div class="ptAction"><button id="ptCancel">Cancel</button><button id="ptApply" class="dark">Use crop ${icon('right',16)}</button></div>
      </div><p class="small" id="ptHint" role="status"></p>`;
    const w=image.width,h=image.height,c=$('ptSheet'),rect=$('ptSelection');
    c.width=w;c.height=h;c.style.width='100%';
    c.getContext('2d').drawImage(image,0,0);
    const inputs=[0,1,2,3].map(i=>$('ptCoord'+i));
    const paint=()=>{
      const [x,y,a,b]=inputs.map(el=>el.valueAsNumber);
      const inside=[x,y,a,b].every(Number.isInteger)&&x>=0&&y>=0&&a>=1&&b>=1&&x+a<=w&&y+b<=h;
      const ok=inside&&a<=256&&b<=128;
      rect.hidden=!inside;
      if(inside)Object.assign(rect.style,{left:100*x/w+'%',top:100*y/h+'%',width:100*a/w+'%',height:100*b/h+'%'});
      $('ptApply').disabled=!ok;
      $('ptHint').textContent=!inside?'Select a rectangle fully inside the image.':ok?
        'Check the digit count and the point height after cropping.':'Use a smaller box, at most 256 × 128 pixels.';
      return ok?[x,y,a,b]:null;
    };
    const write=vals=>{inputs.forEach((el,i)=>{el.value=String(vals[i]);});paint();};
    inputs.forEach(el=>{el.oninput=paint;});
    const at=ev=>{
      const r=c.getBoundingClientRect();
      return [Math.min(w-1,Math.max(0,Math.floor(w*(ev.clientX-r.left)/r.width))),
        Math.min(h-1,Math.max(0,Math.floor(h*(ev.clientY-r.top)/r.height)))];
    };
    let anchor=null;
    c.onpointerdown=e=>{
      if(!e.isPrimary||e.button!==0)return;
      c.setPointerCapture(e.pointerId);
      anchor=at(e);write([...anchor,1,1]);
    };
    c.onpointermove=e=>{
      if(!anchor||!e.isPrimary||!c.hasPointerCapture(e.pointerId))return;
      const [x,y]=at(e),[a,b]=anchor;
      write([Math.min(x,a),Math.min(y,b),Math.abs(x-a)+1,Math.abs(y-b)+1]);
    };
    c.onpointerup=c.onpointercancel=c.onlostpointercapture=()=>{anchor=null;};
    if(w<=256&&h<=128)write([0,0,w,h]);else paint();
    $('ptCancel').onclick=()=>select(options.value);
    const hash=async bytes=>{
      const digest=await crypto.subtle.digest('SHA-256',bytes);
      return Array.from(new Uint8Array(digest),v=>v.toString(16).padStart(2,'0')).join('');
    };
    $('ptApply').onclick=async()=>{
      const v=paint();
      if(!v)return;
      const token=++job;
      const [x,y,a,b]=v,box=[x,y,x+a,y+b];
      const note=$('ptHint');
      note.textContent='Reading the image locally…';$('ptApply').disabled=true;
      try{
        const gray=read(c,x,y,a,b);
        const origin={box,page:1,dpi:180,
          file_sha256:await hash(await file.arrayBuffer()),
          page_sha256:await hash(read(c,0,0,w,h))};
        if(job!==token||!root.isConnected||!note.isConnected)return;
        local=addContext({key:'local',title:'Your image',credit:'Crop · '+box.join(', '),origin,
          gray,box,style:'baseline',budget:1,labels:'',
          note:'Choose the number of printed digits. The squares stand for any digit. This crop stays in the browser. Export a test to retain it.'},c);
        if(!options.querySelector('option[value="local"]'))option('local','Your image');
        show(local);
      }catch(e){
        if(!note.isConnected)return;
        note.textContent='Could not read the crop. '+e.message;paint();
      }
    };
  }
  $('ptOpen').onclick=()=>$('ptFile').click();
  $('ptFile').onchange=async event=>{
    const file=event.target.files?.[0];
    if(!file)return;
    const token=++job;
    event.target.value='';
    let image=null;
    try{
      error('');
      if(!['image/png','image/jpeg','image/webp'].includes(file.type)||file.size>24*1024*1024)
        throw Error('Choose a PNG, JPEG or WebP up to 24 MiB.');
      image=await createImageBitmap(file);
      if(job!==token||!root.isConnected)return;
      if(image.width*image.height>24000000||Math.max(image.width,image.height)>15000)
        throw Error('Choose a smaller image, up to 24 megapixels and 15,000 pixels per side.');
      picker(image,file);
    }catch(e){error('Could not read this image. '+e.message);}
    finally{image?.close();}
  };
  if(initial&&cases.some(c=>c.key===initial))options.value=initial;
  await select(options.value);
}
