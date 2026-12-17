'use strict';
// The primary finding and the narrower conflicting measurement remain separate.
function presentChallenge({item,modal,esc,fact,icon,download}){
  const data=item.evidence.challenge,test=data.test;
  const mark=data.kind==='margin';
  const [x,y,r,b]=test.box,w=r-x,h=b-y;
  if(!test.source||![x,y,r,b].every(Number.isSafeInteger)||w<1||h<1||w>256||h>256||w*h>16384||
      test.source.length>4*Math.ceil(w*h/3))throw Error('Incomplete visual record');
  const observed=Uint8Array.from(atob(test.source),c=>c.charCodeAt(0));
  if(observed.length!==w*h)throw Error('Invalid aperture');
  const n=Number(mark?test.minimum_erased:test.k);
  const label=mark?'A mark at the edge':'An open stroke';
  const heading=mark?(n?'Ink fits better than paper':'The reading depends on the crop'):'The fitted loop is open on the page';
  const detail=mark?
    `The crop gained ${Number(data.white_pixels)} pixels of white paper. A faint component within the original field became visible to the segmentation step.`:
    `The best rendering encloses a region of paper. There are ${n} paths from that region to the boundary of the source digit. The paths share no editable pixel.`;
  const detail2=mark?(n?
    `At least ${n} source pixels must change to tie or reverse one comparison against blank paper. This holds over mixtures of ${Number(test.vertices)} registered impressions and the recorded ink strengths. Dirt could give the same result.`:
    'A permitted rendering already loses or ties. The number remains undecided.'):
    `Blocking every path takes at least ${n} changes if the protected paper stays white. Missing ink in a damaged character can also create an opening.`;
  const after=mark?'Adverse erasure':'Barrier of minimum size';
  modal(label,`<section class="otherTest">
    <h3>${heading}</h3><p>${detail}</p>
    <div class="duo"><div>Source<canvas id="testRaw" aria-label="Original pixels"></canvas></div>
    <div><span id="testLabel"></span><canvas id="testEdit" aria-label="Highlighted test region"></canvas></div></div>
    <p>${detail2}</p>
    ${fact('Submitted field',item.text)}${fact('Reading to inspect',data.alternative)}
    ${fact('Page · box',item.page+' · '+test.box.join(', '))}
    <p class="small">${mark?'The comparison covers the small mark only. The other digits, the identity of the mark and its origin remain open.':'The comparison uses the recorded typefaces, shifts and thresholds. A different typeface or crop could change it.'}</p>
    <div class="line"><button class="outline" id="changeTest">${mark?'Apply erasure':'Block paths'}</button>
    <button class="dark" id="saveGuard">Save evidence ${icon('download',16)}</button></div>
  </section>`);
  const $=id=>document.getElementById(id);
  const coordinate=([px,py])=>(py-y)*w+px-x;
  let applied=false;
  const scale=Math.min(32,Math.max(4,Math.round(400/Math.max(w,h))));
  function draw(id,overlay){
    const c=$(id);
    c.width=w*scale;c.height=h*scale;
    const g=c.getContext('2d');
    for(const [i,lum] of observed.entries()){
      g.fillStyle=`rgb(${lum},${lum},${lum})`;
      g.fillRect(i%w*scale,Math.floor(i/w)*scale,scale,scale);
    }
    if(!overlay)return;
    const marks=mark?test.reversal.erase:test.cut;
    if(!mark&&!applied){
      g.lineWidth=Math.max(2,scale*.25);g.strokeStyle='#1264c8';
      for(const path of test.paths){
        g.beginPath();
        for(const [a,b] of path)g.lineTo((a-x+.5)*scale,(b-y+.5)*scale);
        g.stroke();
      }
    }
    if(mark||applied){
      for(const cell of marks){
        const i=coordinate(cell);
        g.fillStyle=mark&&applied?'#fff':'#bc293a';
        g.fillRect(i%w*scale,Math.floor(i/w)*scale,scale,scale);
      }
    }
  }
  function update(){
    draw('testRaw',false);draw('testEdit',true);
    $('testLabel').textContent=applied?after:mark?(n?'Pixels to erase':'Unchanged crop'):'Open paper paths';
    $('changeTest').textContent=applied?'Reset preview':mark?'Apply erasure':'Block paths';
    $('changeTest').disabled=!n;
  }
  $('changeTest').onclick=()=>{applied=!applied;update();};
  $('saveGuard').onclick=()=>download(JSON.stringify(test),'application/json','inkproof-'+(mark?'mark':'opening')+'.json');
  update();
}
