'use strict';
// Inspect a cut independently from the geometry of a particular transcription.
// The optional reader controls come only from released, bundled cases.
function setupAperturePanel({download,icon,colorImage,error}) {
  const $=id=>document.getElementById(id);
  const names={original:'Original',paper:'Paper',left:'Left only',right:'Right only',wide:'Both'};
  const sides=['left','right'];
  const costs={gap:'Blank gap',rule:'Table rule',sparse:'Sparse ink',unaligned:'Different rows'};
  const labels={left:'Left',right:'Right'};
  $('apMount').innerHTML=`
    <button type="button" id="apToggle" aria-expanded="false" aria-controls="apBoard">
      <span><strong>Boundary test</strong> <span id="apLine"></span></span>
      <span id="apAction">Inspect margins</span>
    </button>
    <div id="apBoard" hidden>
      <div class="ptGrid">
        <section class="ptVisual">
          <div class="ptLabel"><h3>Source margins</h3><span id="apCredit"></span></div>
          <div class="ptViewport">
            <canvas id="apSource" aria-label="Source with the selected margins exposed"></canvas>
          </div>
          <div class="apViews" aria-label="Visible margins">
            ${Object.entries(names).map(([k,v])=>'<'+'button data-view="'+k+'" aria-pressed="false">'+v+'</button>').join('')}
          </div>
          <div id="apRead" aria-live="polite">
            <span id="apOutcome"></span><span id="apScores"></span>
          </div>
          <div class="ptLabel"><h3 id="apMaskTitle">Original cut</h3>
            <div class="ptTabs">
              <button id="apRival" aria-pressed="false">Closest fit</button>
              <button id="apSubset" aria-pressed="false">Evidence</button>
            </div>
          </div>
          <div class="ptViewport">
            <canvas id="apMask" aria-label="Evidence around the original boundary"></canvas>
          </div>
          <p id="apKey"></p>
        </section>
        <section class="ptChoices">
          <div class="apSides" aria-label="Edge to inspect">
            <button id="apLeft">Left cut</button><button id="apRight">Right cut</button>
          </div>
          <h3 id="apStatus"></h3><p id="apWhy"></p>
          <div id="apCosts"></div>
          <p id="apRule"></p>
          <button class="dark" id="apExport" hidden>Export edge evidence ${icon('download',14)}</button>
          <p id="apLimit"></p>
        </section>
      </div>
      <details id="apHelp"><summary>What the two tests measure</summary>
        <p>The first image lets you reveal either margin while keeping the center fixed. Paper fills both margins with white. Original removes them entirely. The bundled examples include five recorded PP-OCRv6 readings using portable resizing. Those scores may differ from native resizing. No model runs in this page.</p>
        <p>Literal sums the model’s alignment mass for the original greedy string. Window also allows extra tokens that begin outside the original field on an assumed uniform frame grid. Neither value is a probability that the transcription is right.</p>
        <p>The second image always tests the original cut on the whole available context, independent of the displayed margins, OCR, digit count and point-test settings. The dashed marker indicates the cut. The test considers a wide enough gap, a thin nearly continuous rule, too few ink-bearing rows, or too few rows with ink on both sides. A conflict changes one definite sample. Faint samples are free.</p>
        <p id="apParams"></p>
      </details>
    </div>`;
  let state=null,serial=0;
  const board=$('apBoard');
  const views=board.querySelectorAll('[data-view]');
  function toggle(open){
    $('apBoard').hidden=!open;
    $('ptPlacement').hidden=open;
    $('ptSave').hidden=open;
    $('ptContext').hidden=open||!state;
    $('apToggle').setAttribute('aria-expanded',String(open));
    $('apAction').textContent=open?'Back to placement':'Inspect margins';
    if(open&&state){
      renderView(state.wide?'wide':'original');
      choose(state.selected);
    }
  }
  $('apToggle').onclick=()=>toggle($('apBoard').hidden);
  function renderView(view){
    const {record,width,height,inner}=state;
    const [a,,b]=inner;
    const gray=record.wider.gray;
    for(const el of views)el.setAttribute('aria-pressed',String(view===el.dataset.view));
    colorImage($('apSource'),width,height,i=>{
      const x=i%width;
      if(view==='wide'||(x>=a&&x<b)||(view==='left'&&x<a)||(view==='right'&&x>=b))return gray[i];
      return view==='original'?[210,220,230]:255;
    });
    const note=$('apOutcome'),scores=$('apScores');
    if(record.controls){
      const {text,support:s}=record.controls[view];
      const num=v=>v<.0001?'<0.0001':v.toFixed(4);
      note.textContent='PP-OCRv6 reads '+text;
      scores.textContent='For '+record.controls.original.text+' · Literal '+num(s.literal)+(s.window==null?'':' · Window '+num(s.window));
    }else{
      note.textContent=names[view]+' · Source pixels only';
      scores.textContent='No recognition runs on your image.';
    }
  }
  for(const el of views)el.onclick=()=>renderView(el.dataset.view);
  function choose(side){
    const {report,record,width,inner}=state;
    const e=report.edges[side];
    if(!e)return;
    const id=++serial;
    state.selected=side;
    state.proof=null;
    for(const k of sides){
      const b=$('ap'+labels[k]);
      b.disabled=!report.edges[k];b.setAttribute('aria-pressed',String(k===side));
    }
    const flagged=e.distance>report.allowance;
    $('apSubset').disabled=true;
    $('apExport').hidden=true;
    $('apStatus').textContent=flagged?'Inspect the '+side+' edge':'No warning on the '+side;
    $('apWhy').textContent='Closest explanation costs '+e.distance+' changes. Allowance '+report.allowance+'.';
    $('apCosts').replaceChildren();
    for(const [k,label] of Object.entries(costs)){
      const row=document.createElement('div');
      const t=document.createElement('span'),num=document.createElement('span');
      t.textContent=label;num.textContent=e.costs[k];
      row.append(t,num);
      row.classList.toggle('apLow',e.costs[k]===e.distance);
      $('apCosts').append(row);
    }
    const p=report.policy;
    $('apParams').textContent='Ink ≤ '+report.levels[0]+' · Paper ≥ '+report.levels[1]+
      ' · Minimum gap '+p.gap_width+' px · Rule width '+p.stripe_width+' px in at least '+p.stripe_rows+
      ' rows · Minimum occupied rows '+p.body_rows+' · Minimum shared rows '+p.shared_rows+'.';
    $('apLimit').textContent=flagged?
      'An adjacent number can also trigger this. Check which field owns the ink.':
      'At least one explanation fits. This does not confirm the reading.';
    showMask(false);
    if(!flagged)return;
    Aperture.receipt(record.wider.gray,width,inner,side).then(proof=>{
      if(id!==serial||!board.isConnected)return;
      state.proof=proof;
      $('apSubset').disabled=false;
      $('apExport').hidden=false;
      showMask(true);
    }).catch(e=>{if(id===serial&&board.isConnected)error('Could not prepare the disclosure. '+e.message);});
  }
  function showMask(subset){
    const {report,record,width,height,selected,proof}=state;
    const e=report.edges[selected],g=record.wider.gray;
    $('apSubset').setAttribute('aria-pressed',String(subset));
    $('apRival').setAttribute('aria-pressed',String(!subset));
    $('apMaskTitle').textContent=labels[selected]+' cut · x = '+(record.wider.box[0]+e.cut);
    const [x0,,x1]=e.band;
    const original=$('apMask');
    if(subset){
      const sites=new Set(proof.samples.map(([x,y])=>x+y*width));
      colorImage(original,width,height,i=>{
        if(!sites.has(i))return [176,187,200];
        return g[i]<=report.levels[0]?[10,62,144]:[255,255,255];
      });
      $('apKey').textContent='Blue is ink, white is paper and gray stays hidden.';
    }else{
      const changes=new Set(e.flips.map(([x,y])=>x+y*width));
      const limit=e.free_as_ink?report.levels[1]-1:report.levels[0];
      colorImage(original,width,height,i=>{
        const x=i%width;
        if(x<x0||x>=x1)return 155+.38*g[i];
        if(changes.has(i))return e.free_as_ink?[215,37,51]:[0,82,219];
        return g[i]<=limit?18:252;
      });
      $('apKey').textContent=costs[e.closest]+' · '+(e.free_as_ink?'Add ink in red.':'Remove ink in blue.')+
        ' Outside the tested strip the scan is dimmed.';
    }
    // A high-resolution display copy marks the boundary *between* samples.
    // Neither display canvas serves as input to a calculation or export.
    const tmp=document.createElement('canvas');
    tmp.width=width;tmp.height=height;
    tmp.getContext('2d').drawImage(original,0,0);
    const z=4;
    original.width=z*width;original.height=z*height;
    const ctx=original.getContext('2d');
    ctx.imageSmoothingEnabled=false;
    ctx.drawImage(tmp,0,0,original.width,original.height);
    ctx.beginPath();ctx.moveTo(e.cut*z,0);ctx.lineTo(e.cut*z,height*z);
    ctx.strokeStyle='#862f13';ctx.lineWidth=2;ctx.setLineDash([6,6]);ctx.stroke();
    $('apRule').textContent=proof?
      proof.samples.length+' of '+width*height+' samples suffice for this warning.'+
      (proof.minimum_proved?' No smaller set works with these settings.':''):
      'The four tests use the full context, including both margins.';
  }
  for(const k of sides)$('ap'+labels[k]).onclick=()=>choose(k);
  $('apRival').onclick=()=>showMask(false);
  $('apSubset').onclick=()=>showMask(true);
  $('apExport').onclick=()=>{
    if(state?.proof)download(JSON.stringify(state.proof,null,2),'application/json','inkproof-boundary-'+state.selected+'.json');
  };
  return (record,wide)=>{
    ++serial;
    state=null;
    toggle(false);
    $('apMount').hidden=true;
    if(!record.wider)return;
    const [x0,,x1]=record.wider.box,[x,y,r,b]=record.box;
    const width=x1-x0,height=b-y;
    const inner=[x-x0,0,r-x0,height];
    const report=Aperture.check(record.wider.gray,width,inner);
    const available=sides.filter(k=>report.edges[k]);
    if(!available.length)return;
    const selected=available.sort((a,b)=>report.edges[b].distance-report.edges[a].distance)[0];
    state={report,record,inner,width,height,wide,selected};
    $('apCredit').textContent=record.credit;
    $('apLine').textContent=report.status==='inspect'?
      'Inspect '+selected+' edge · '+report.distance+' changes exceed '+report.allowance+' allowed':
      report.status==='insufficient'?'One cut lacks context':'No edge warning';
    $('apToggle').classList.toggle('apWarn',report.status==='inspect');
    $('apMount').hidden=false;
  };
}
