'use strict';
function openSpotCheck({report,current,modal,readImage,esc,download,changed,jump,icon}){
  const $=id=>document.getElementById(id);
  const warning=`<p class="small">Use one uninterrupted history. The 5% risk limit requires truthful labels and fresh uniform draws without replacement. Never restart, discard a draw or change the tolerance after you begin.</p>`;
  const save=`<button class="outline" id="saveSpot">Save progress ${icon('download',16)}</button>`;
  let audit=report.spotcheck?InkCheck.resume(report):null;
  function display(html,focus){
    modal('Spot check · Original readings','<section id="spot">'+html+'</section>',true);
    $('modal').classList.add('spot');
    if($('saveSpot'))$('saveSpot').onclick=()=>download(JSON.stringify(report),'application/json','inkproof-spotcheck.json');
    if(focus&&$(focus))$(focus).focus({preventScroll:true});
  }
  function start(){
    const total=InkCheck.pool(report).length;
    const omitted=InkCheck.exclusion(report,'unreviewed',report.reviews.length);
    const screened=total-InkCheck.pool(report,omitted).length;
    display(`<h3>How many errors could remain unseen?</h3>
      <p>Decide how many original fields you can leave wrong among those you never inspect. This check covers submitted words only. It excludes layout, missing fields and later edits.</p>
      <div class="spotSetup">
        <div><label for="tolerance">Maximum unseen errors</label><input id="tolerance" type="number" min="0" step="1" max="${total-1}" value="0"></div>
        <div class="spotEstimate" aria-live="polite" id="estimate"></div>
      </div>
      <label class="screened" ${screened?'':'hidden'}><input type="checkbox" id="screened" ${screened===total?'disabled':''}> Exclude ${screened} already reviewed. They will fall outside this check.</label>
      <p>At most 5% of random orders can pass while more than your limit remain wrong and unseen. You may still need to review nearly everything.</p>
      ${warning}
      <p class="small">Changes live in this tab until you save a verification JSON or interactive HTML. Use the CLI journal to preserve each draw automatically.</p>
      <div class="spotFoot"><button class="dark" id="lockPlan">Lock plan and draw ${icon('right',16)}</button></div>`,'tolerance');
    function estimate(){
      const b=$('tolerance').valueAsNumber,n=total-($('screened').checked?screened:0);
      $('tolerance').max=n-1;
      const valid=Number.isSafeInteger(b)&&b>=0&&b<n;
      $('lockPlan').disabled=!valid;
      $('estimate').innerHTML=valid?`<strong>${InkCheck.schedule(n,b).at(0)} of ${n}</strong>checks if every random draw matches`:`Choose an integer between 0 and ${n-1}.`;
    }
    $('screened').onchange=estimate;
    $('tolerance').oninput=estimate;
    estimate();
    $('lockPlan').onclick=()=>{
      audit=InkCheck.start(report,$('tolerance').valueAsNumber,$('screened').checked?'unreviewed':'all');
      changed();
      reserve();
    };
  }

  function reserve(field){
    const row=audit.reserve(field);
    changed();
    examine(row);
  }

  function examine(row,resolve=false){
    const p=report.pages.find(p=>p.page===row.page), w=p.words.find(w=>w.id===row.id);
    const [x,y,r,b]=w.box;
    const mode=resolve?'Resolve unclear':row.action==='random'?'Uniform draw':'Targeted check';
    const s=audit.status();
    display(`<div class="line"><h3>${mode}</h3><span class="mono">${s.reviewed} of ${s.size} checked</span></div>
      <p>Read the highlighted field on the page before you reveal the submitted text.</p>
      <div id="spotFigure"><canvas id="spotContext" aria-label="Scanned row with the selected field outlined in blue"></canvas>
      <canvas id="spotPatch" aria-label="Enlarged original crop"></canvas></div>
      <div class="caseCaption"><span>Page ${p.page} · ${esc(w.label||w.id)}</span><span class="mono">${x}, ${y}, ${r}, ${b}</span></div>
      <div id="spotJudge"><button class="dark" id="revealSpot" disabled>Reveal submission ${icon('right',16)}</button></div>
      <p id="spotNote" class="small" role="status">${resolve?'Only choose a new label if the reading is clear.':'Reserved. Closing this dialog keeps the same field pending. Labels are final except for unclear cases.'}</p>
      <div class="spotFoot">${save}<button class="caseLink" id="spotPage">Show on page</button></div>`);
    const fig=$('spotFigure');
    $('spotPage').onclick=()=>jump(row);
    readImage(p).then(im=>{
      if(!fig.isConnected)return;
      const width=r-x,height=b-y;
      function paint(id,offset,outline){
        const rect=$(id),cw=Math.min(im.width,Math.max(width,height*3)*offset),ch=Math.min(im.height,Math.max(height*offset,cw*.254));
        const l=Math.max(0,Math.min(im.width-cw,(x+r-cw)/2)),t=Math.max(0,Math.min(im.height-ch,(y+b-ch)/2));
        const scale=Math.min(1200/cw,460/ch);
        rect.width=Math.max(1,Math.round(cw*scale));rect.height=Math.max(1,Math.round(ch*scale));
        const g=rect.getContext('2d');g.imageSmoothingEnabled=scale<2;
        g.scale(scale,scale);
        g.drawImage(im,l,t,cw,ch,0,0,cw,ch);
        if(outline){
          g.strokeStyle='#145baa';g.lineWidth=4/scale;
          g.strokeRect(x-l-3/scale,y-t-3/scale,width+6/scale,height+6/scale);
        }
      }
      paint('spotContext',4.6,true);
      const patch=$('spotPatch'),k=Math.min(460/width,350/height);
      patch.width=Math.max(1,Math.round(k*width));patch.height=Math.max(1,Math.round(k*height));
      const ctx=patch.getContext('2d');ctx.imageSmoothingEnabled=k<2;
      ctx.drawImage(im,x,y,width,height,0,0,patch.width,patch.height);
      $('revealSpot').disabled=false;
      $('revealSpot').focus({preventScroll:true});
    }).catch(()=>{if(fig.isConnected)$('spotNote').textContent='Could not display this field. Save the report and verify its source.';});
    $('revealSpot').onclick=()=>{
      $('spotJudge').innerHTML=`<div id="spotLiteral" tabindex="-1">${esc(w.text||'∅')}</div>
        <div class="spotChoices"><button class="outline" data-verdict="match">Match</button><button class="outline" data-verdict="error">Error</button>
        ${resolve?'':'<button class="outline" data-verdict="unclear">Unclear</button>'}</div>`;
      $('spotLiteral').focus({preventScroll:true});
      for(const bt of $('spotJudge').querySelectorAll('[data-verdict]'))bt.onclick=()=>{
        audit.judge(row,bt.dataset.verdict);
        changed();
        summary();
      };
    };
  }

  function summary(){
    const s=audit.status();
    if(s.pending){examine(s.pending);return;}
    const canTarget=current&&current.text!==undefined&&audit.available(current.page,current.ids[0]);
    const issues=[...audit.results.values()].filter(r=>r.label!=='match');
    const headline=s.passed?'Stopping condition met':'Spot check in progress';
    const bound=s.passed?.basis==='count'?
      `Only ${s.unseen} fields in the queue remain unseen, within your stated limit.`:
      s.passed?`The plan permits stopping with a tolerance of ${s.tolerance} unseen errors among the ${s.unseen} remaining fields. Under the sampling conditions the chance of ever passing with more is at most 5%.`:
      `${s.additional_if_random_matches} more random checks if all match. Your fixed tolerance is ${s.tolerance} unseen errors.`;
    display(`<h3 id="spotStatus" tabindex="-1">${headline}</h3>
      <p>${bound}</p>
      <div class="spotCounts">${[['Checked',s.reviewed],['Unseen',s.unseen],['Errors',s.errors],['Unclear',s.unclear]].map(([word,value])=>`<div><strong>${value}</strong>${word}</div>`).join('')}</div>
      <p class="small">${s.random} random · ${s.targeted} targeted · ${s.size} original fields in scope. Observed errors and unclear cases need separate follow-up. This check never edits a reading.</p>
      ${s.passed?'':`<div class="spotChoices"><button class="dark" id="drawNext">Draw at random ${icon('right',16)}</button>
        ${canTarget?'<button class="outline" id="spotSelect">Check selected field</button>':''}</div>`}
      ${issues.length?`<details open><summary>Follow-up · ${issues.length}</summary>
        <div id="spotList">${issues.map((v,i)=>`<div class="line"><span>${v.label==='error'?'Error':'Unclear'}</span>
          <button data-open-issue="${i}" class="caseLink">p${v.page} · ${esc(v.id)}</button>
          ${v.label==='unclear'?`<button class="outline" data-resolve="${i}">Resolve</button>`:'<span></span>'}</div>`).join('')}</div></details>`:''}
      ${warning}
      <div class="spotFoot">${save}<button id="spotDone">Return to document</button></div>`,'spotStatus');
    if($('drawNext'))$('drawNext').onclick=()=>reserve();
    if($('spotSelect'))$('spotSelect').onclick=()=>reserve({page:current.page,id:current.ids[0]});
    $('spotDone').onclick=()=>$('modal').close();
    for(const btn of $('spot').querySelectorAll('[data-open-issue]'))btn.onclick=()=>jump(issues[+btn.dataset.openIssue]);
    for(const btn of $('spot').querySelectorAll('[data-resolve]'))btn.onclick=()=>examine(issues[+btn.dataset.resolve],true);
  }
  if(audit)summary();else start();
}
