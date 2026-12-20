'use strict';
// Render the observations actually saved during the withheld-cell experiment.
// All source imagery comes from the embedded page. The reveal is a replay.
// The comparison run was recorded separately. A validator has a different
// role from an OCR reader and no vote changes the pixel comparison.
function judgeFor(example,claim,alternative){
  const j=example?.judge;
  if(!j||j.id!==example.target||j.claim!==claim||j.alternative!==alternative||
      ![j.score,j.other].every(v=>typeof v==='number'&&v>=0&&v<=1))return null;
  return {original:j.score.toFixed(3),other:j.other.toFixed(3),higher:j.score>j.other};
}
async function showForecast({report,item,modal,close,proof,readImage,jump,icon,esc,download}){
  const $=id=>document.getElementById(id);
  const evidence=item.evidence, p=evidence.forecast;
  if(!p||p.status!=='predicted')return;
  const example=report.example;
  const isArchive=example?.kind==='archive'&&example.target===item.ids[0];
  const label=isArchive?'Aberdeen · 13 March 1922':'Withheld cell · page '+item.page;
  const engines=example?.engines?.filter(e=>e.predictions[item.ids[0]])||[];
  const table=engines.map(e=>{
    const reading=e.predictions[item.ids[0]];
    return `<div class="model"><span>${esc(e.name)}</span><span>${esc(reading.text)}</span><span>${reading.score==null?"—":Number(reading.score).toFixed(3)}</span></div>`;
  }).join('');
  const word=evidence.comparison.labels[0], answer=evidence.comparison.labels[1];
  const judge=isArchive?judgeFor(example,word,answer):null;
  const page=report.pages.find(r=>r.page===item.page);
  const [x,y,r,b]=item.box,cx=(x+r)/2,cy=(y+b)/2;
  const px=(p.x[0]+p.x[1])/2,py=(p.y[0]+p.y[1])/2;
  const [sl,st,sr,sb]=p.box;
  const width=sr-sl,height=sb-st;
  if(width*height>65536||width<1||height<1||p.row.length>16||p.column.length>16)throw new Error('Unexpected mark dimensions.');
  const layers=p.half_ink.map(s=>{
    const d=Uint8Array.from(atob(s),c=>c.charCodeAt(0));
    if(d.length!==4*width*height)throw new Error('Invalid forecast raster.');
    return new DataView(d.buffer);
  });
  const footprint=document.createElement('canvas');footprint.width=width;footprint.height=height;
  const fg=footprint.getContext('2d'),plane=fg.createImageData(width,height);
  for(let i=0;i<width*height;i++){
    const alpha=layers.reduce((sum,d)=>sum+d.getFloat32(i*4,true),0)/layers.length;
    plane.data.set([11,85,190,Math.round(255*alpha)],i*4);
  }
  fg.putImageData(plane,0,0);
  const stamp=`<div class="model head"><span>Source</span><span>Claim</span><span>Score</span></div>${table}`;
  const heading=isArchive?'Three readers, one dash':'Check a printed mark';
  modal(label,`<section id="forecast">
    <div class="forecastRail">
      <button data-show="0" aria-pressed="true">1 &nbsp; Hide</button>
      <button data-show="1" aria-pressed="false">2 &nbsp; Predict</button>
      <button data-show="2" aria-pressed="false">3 &nbsp; Reveal</button>
    </div>
    <div class="forecastGrid">
      <div>
        <canvas id="fContext" aria-label="Table around the selected cell"></canvas>
        <div class="line fLegend"><span id="fGuide"></span><span class="mono" id="fCoordinates"></span></div>
        <div id="fPatches">
          <div><h4 id="fLeftLabel">Submitted</h4><canvas id="fLeft" aria-label="First view of the cell"></canvas></div>
          <div><h4 id="fRightLabel">Masked source</h4><canvas id="fRight" aria-label="Second view of the cell"></canvas></div>
        </div>
      </div>
      <div class="fStory">
        <h3 id="fHeading"></h3>
        <div id="fNote" aria-live="polite"></div>
        <div id="fAction"></div>
      </div>
    </div>
    <div class="line fFooter"><span>${isArchive?'Selected field · The Observatories’ Year Book · Table 15 · p. 25':'One mark compared. Other characters were not tested here.'}</span>
      <button id="saveForecast" class="outline">Forecast JSON ${icon('download',15)}</button></div>
  </section>`,true);
  const modalNode=$('modal');modalNode.classList.add('challenge','forecast');
  const container=$('forecast');
  const im=await readImage(page);
  if(!container.isConnected||!modalNode.open)return;

  let state=0;
  const hx=Math.max(4,(r-x)*.08),hy=Math.max(2,(b-y)*.08);
  function context(){
    const canvas=$('fContext');
    const cw=Math.min(im.width,Math.max((r-x)*6,Math.min((b-y)*24,690)));
    const ch=Math.min(im.height,cw*.47);
    const l=Math.max(0,Math.min(im.width-cw,cx-.5*cw)),top=Math.max(0,Math.min(im.height-ch,cy-.5*ch));
    const scale=1440/cw;
    canvas.width=1440;canvas.height=Math.round(ch*scale);
    const ctx=canvas.getContext('2d');
    ctx.scale(scale,scale);ctx.translate(-l,-top);
    ctx.drawImage(im,0,0);
    const blue='#0d61bf',red='#b02937';
    ctx.lineWidth=2/scale;
    if(state>0){
      ctx.fillStyle='rgba(20,101,205,.08)';
      ctx.fillRect(l,y-3,cw,b-y+6);
      ctx.fillRect(x-3,top,r-x+6,ch);
      const guides=(records,color,horizontal)=>{
        const pts=records.map(m=>[(m.box[0]+m.box[2])/2,(m.box[1]+m.box[3])/2]);
        pts.sort((a,b)=>a[horizontal?0:1]-b[horizontal?0:1]);
        ctx.beginPath();ctx.setLineDash([6/scale,6/scale]);ctx.strokeStyle=color;
        for(const [a,d] of pts)ctx.lineTo(a,d);
        ctx.stroke();ctx.setLineDash([]);
        for(const [a,d] of pts){
          ctx.beginPath();ctx.arc(a,d,Math.max(5,(b-y)*.23),0,Math.PI*2);
          ctx.lineWidth=3.5/scale;ctx.stroke();
        }
      };
      guides(p.row,blue,true);guides(p.column,red,false);
    }
    if(state!==2){
      ctx.fillStyle=state?'white':'#e4edf9';ctx.fillRect(x,y,r-x,b-y);
      if(state===1)ctx.drawImage(footprint,sl,st);
      if(!state){
        ctx.fillStyle=blue;ctx.textAlign='center';ctx.textBaseline='middle';
        ctx.font='600 '+Math.max(8,(b-y)*.7)+'px "IBM Plex Sans"';ctx.fillText('?',cx,cy);
      }
    }
    const color=state===2?red:blue;
    ctx.lineWidth=4/scale;ctx.strokeStyle=color;
    ctx.strokeRect(x-hx/2,y-hy/2,r-x+hx,b-y+hy);
    if(state>0){
      ctx.lineWidth=2.3/scale;
      ctx.beginPath();ctx.arc(px,py,Math.max(5,(b-y)*.27),0,2*Math.PI);
      ctx.stroke();
    }
  }
  function patch(id,type){
    const c=$(id), w=r-x, h=b-y;
    c.width=680;c.height=245;
    const ctx=c.getContext('2d'),scale=Math.min(600/w,198/h);
    ctx.fillStyle='#fafbfc';ctx.fillRect(0,0,c.width,c.height);ctx.imageSmoothingEnabled=false;
    ctx.translate(340,122);ctx.scale(scale,scale);ctx.translate(-cx,-cy);
    ctx.fillStyle='#fff';ctx.fillRect(x,y,w,h);
    if(type==='letter'){
      ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillStyle='#1a2026';
      ctx.font='500 '+.95*h+'px "IBM Plex Mono"';ctx.fillText(word,cx,cy,w*.96);
    }
    if(type==='source')ctx.drawImage(im,x,y,w,h,x,y,w,h);
    if(type==='mask'){
      ctx.fillStyle='#e4edf9';ctx.fillRect(x,y,w,h);
      ctx.strokeStyle='#c2d5ea';ctx.lineWidth=.5;
      for(let t=0;t<w+h;t+=4){
        ctx.beginPath();ctx.moveTo(x+Math.min(t,w),y+Math.max(0,t-w));
        ctx.lineTo(x+Math.max(0,t-h),y+Math.min(t,h));ctx.stroke();
      }
    }
    if(type==='point')ctx.drawImage(footprint,sl,st);
    if(type==='point'||type==='source'){
      ctx.lineWidth=3/scale;ctx.strokeStyle=type==='source'?'#bd303d':'#0b5eba';
      ctx.strokeRect(sl-.4,Math.max(y,py-5),width+.8,Math.min(10,h));
    }
    if(type==='point'){
      ctx.setLineDash([7/scale,6/scale]);ctx.strokeStyle='#7794b1';ctx.lineWidth=1.6/scale;
      ctx.beginPath();ctx.moveTo(x,py);ctx.lineTo(sl,py);ctx.moveTo(sr,py);ctx.lineTo(r,py);ctx.stroke();
    }
    ctx.strokeStyle='#cdd4de';ctx.lineWidth=1.2/scale;ctx.strokeRect(x,y,w,h);
  }

  function draw(){
    const tabs=container.querySelectorAll('[data-show]');
    for(const tab of tabs)tab.setAttribute('aria-pressed',+tab.dataset.show===state);
    context();
    $('fGuide').textContent=['The entire cell is covered','Blue row · Red column','Source pixels revealed'][state];
    $('fCoordinates').textContent=state?px.toFixed(1)+', '+py.toFixed(1)+' px':(r-x)+' × '+(b-y)+' px';
    $('fLeftLabel').textContent=state===2?'Predicted point':'Extracted text';
    $('fRightLabel').textContent=['Masked source','Predicted point','Original scan'][state];
    patch('fLeft',state===2?'point':'letter');
    patch('fRight',['mask','point','source'][state]);
    $('fHeading').textContent=[heading,'A point in the gap','What the paper shows'][state];
    let content;
    if(!state){
      content=isArchive?`<p>Three readers agree on the March minimum. We covered the whole cell. Would you keep the dash?</p>${stamp}
        ${judge?`<div class="jDecision"><strong>Verifier · MiniCPM-OCR Jev</strong><span>${judge.original}</span></div>`:''}
        <p class="small">Separate runs on the same crop. Scores use different scales. The dash alone scored 0.584 in PP-OCRv6.${judge?' Jev scored consistency with the scan.':''}</p>`:
        `<p>We covered the complete field. The visible rows and columns can still help locate a mark inside it. This is a replay of that check.</p>`;
    }else if(state===1){
      content=`<p>InkProof uses ${p.row.length} marks across the row and ${p.column.length} down the column to predict where a point would land.</p>
      <p>Two disjoint groups put its center at</p>
      <div class="raw">${p.x.map((v,i)=>Number(v).toFixed(2)+', '+Number(p.y[i]).toFixed(2)+' px').join('\n')}</div>
      <p class="small">The fitted coordinates and shape use the supplied field boxes and surrounding pixels only. Neither OCR text nor the cell’s contents enter this prediction.</p>`;
    }else{
      content=`<div class="fFinding"><del>${esc(word)}</del> ${icon('arrow',21)} <strong>${esc(answer)}</strong></div>
        <p>A compact mark is visible at the predicted position. It fits the point better than the tested alternative. The comparison concerns that mark alone.</p>
        ${judge?`<p>Jev rated the dash <b>${judge.original}</b> and the point <b>${judge.other}</b>. Both passed its 0.5 cutoff.${judge.higher?' The dash scored higher.':''}</p>`:''}
        ${isArchive?'<p class="small">A format rule could also flag this dash. The page says to omit the first 1 in readings above 1,000 mb. Keep the printed 028·0 separate from an interpretation of 1028.0 mb.</p>':''}`;
    }
    $('fNote').innerHTML=content;
    $('fAction').innerHTML=state<2?`<button class="dark" id="fAdvance">${state?'Reveal the scan':'Predict the mark'} ${icon('arrow')}</button>`:
      `<button class="dark" id="fAdvance">Inspect the evidence ${icon('arrow')}</button> <button id="fInspect">Open the field</button>`;
    $('fAdvance').onclick=()=>{if(state===2){proof(item);return;}state++;draw();};
    if($('fInspect'))$('fInspect').onclick=()=>{close();jump(item);};
  }
  for(const el of container.querySelectorAll('[data-show]'))el.onclick=()=>{state=+el.dataset.show;draw();};
  $('saveForecast').onclick=()=>download(JSON.stringify(p,null,2),'application/json','inkproof-forecast.json');
  draw();
}
