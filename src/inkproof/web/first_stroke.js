'use strict';
// Independent exhaustive enumeration for interactive, small fields.
// The initial stroke test is independent of any digit count or point zone.
const FirstStroke=(()=>{
  function columns(gray,w,h,body,levels,keep){
    const [top,bottom]=body, [lo,hi]=levels;
    const ink=new Uint16Array(w), wall=new Uint8Array(w).fill(1);
    const paper=Array.from({length:w},()=>new Uint8Array(bottom-top));
    for(let x=0;x<w;x++)for(let y=0;y<h;y++){
      const p=x+w*y, seen=!keep||keep[p];
      if(seen&&gray[p]<=lo)ink[x]++;
      if(!seen||gray[p]<hi)wall[x]=0;
      else if(y>=top&&y<bottom)paper[x][y-top]=1;
    }
    return {ink,wall,paper};
  }
  function nearest({ink,wall,paper}){
    const w=ink.length,h=paper[0].length;
    let best=ink.reduce((a,b)=>a+b,0), span=null, before=0;
    for(let l=0;l<w&&before<best;l++){
      let gaps=0,rows=new Uint8Array(h).fill(1);
      for(let r=l;r<w;r++){
        gaps+=wall[r];
        if(before+gaps>=best)break;
        let missing=0;
        for(let i=0;i<h;i++){
          rows[i]&=paper[r][i];missing+=rows[i];
        }
        const cost=before+Math.max(gaps,missing);
        if(cost<best){best=cost;span=[l,r+1];}
      }
      before+=ink[l];
    }
    return [best,span];
  }
  function rival(gray,w,h,body,levels,span){
    const [lo,hi]=levels, [top,bottom]=body;
    const mask=new Uint8Array(w*h);
    if(span){
      const [l,r]=span;
      const rows=[],cols=[];
      for(let x=l;x<w;x++){
        let occupied=0;
        for(let y=0;y<h;y++){
          const p=x+y*w;
          mask[p]=+(x<r?gray[p]<hi:gray[p]<=lo);
          occupied+=mask[p];
        }
        if(x<r&&!occupied)cols.push(x);
      }
      for(let y=top;y<bottom;y++){
        if(!mask.subarray(y*w+l,y*w+r).some(Boolean))rows.push(y);
      }
      for(let j=0;j<Math.max(rows.length,cols.length);j++){
        mask[(rows[j]??top)*w+(cols[j]??l)]=1;
      }
    }
    const edits=[];
    for(let i=0;i<gray.length;i++){
      if(mask[i]?gray[i]>=hi:gray[i]<=lo)edits.push([i%w,Math.floor(i/w),mask[i]]);
    }
    return {edits,mask};
  }
  // Only emit a minimum when the explicit disclosure meets a universal
  // lower bound AND survives a fresh search with all other sites unknown.
  function minimum(gray,w,h,body,levels,d,source){
    const {ink,wall,paper}=source;
    const [top,bottom]=body;
    const start=ink.findIndex(x=>x>0),guards=[];
    for(let i=start;i<w&&guards.length<d;i++)if(wall[i])guards.push(i);
    const common=(left,right)=>{
      const rows=[];
      for(let j=0;j<bottom-top;j++){
        let ok=true;
        for(let x=left;x<right;x++)if(!paper[x][j]){ok=false;break;}
        if(ok)rows.push(top+j);
      }
      return rows;
    };
    const choices=[];
    if(guards.length===d){
      const end=guards[d-1];
      choices.push({size:d*(h+end-d+2),end,walls:guards});
    }
    if(common(start,w).length>=d)choices.push({size:d*(w+1),end:w,walls:[]});
    choices.sort((a,b)=>a.size-b.size);
    for(const opt of choices){
      if(opt.size!==choices[0].size)break;
      const rows=common(0,opt.end);
      if(rows.length<d)continue;
      const keep=new Uint8Array(gray.length);
      let remain=d;
      for(let x=0;x<w&&remain;x++)for(let y=0;y<h&&remain;y++){
        if(gray[x+y*w]<=levels[0]){keep[x+y*w]=1;remain--;}
      }
      for(const x of opt.walls)for(let y=0;y<h;y++)keep[x+y*w]=1;
      for(const y of rows.slice(0,d))for(let x=0;x<opt.end;x++)keep[x+y*w]=1;
      if(nearest(columns(gray,w,h,body,levels,keep))[0]<d)continue;
      const samples=[];
      for(let x=0;x<w;x++)for(let y=0;y<h;y++){
        if(keep[x+y*w])samples.push([x,y,gray[x+y*w]]);
      }
      if(samples.length!==opt.size)throw Error('Observation count mismatch');
      return {observations:opt.size,lower_bound:opt.size,minimum_proved:true,samples};
    }
    return null;
  }
  function compute(gray,w,h,budget=2,levels=null,body=null){
    if(!(gray instanceof Uint8Array)||!Number.isInteger(w)||!Number.isInteger(h)
        ||w<1||w>256||h<1||h>128||gray.length!==w*h||!Number.isInteger(budget)
        ||budget<0||budget>32768)throw Error('Invalid crop or pixel allowance');
    levels=levels||PositionEngine.contrast(gray);
    if(!levels)return null;
    body=body||PositionEngine.register(gray,w,h,levels[0],'baseline')?.body;
    if(!body)return null;
    if(![levels,body].every(p=>Array.isArray(p)&&p.length===2&&p.every(Number.isInteger)
        &&p[0]>=0&&p[1]>p[0])||levels[1]>255||body[1]>h)throw Error('Check the band or contrast');
    const source=columns(gray,w,h,body,levels);
    const [distance,interval]=nearest(source);
    const {mask,edits}=rival(gray,w,h,body,levels,interval);
    if(edits.length!==distance)throw Error('Unattained first-run distance');
    const forced=distance>budget;
    const optimal=forced?minimum(gray,w,h,body,levels,budget+1,source):null;
    const receipt=(!forced||optimal)?{schema:'inkproof.leading/1',size:[w,h],budget,
      body:[...body],levels:[...levels],distance,interval,edits,status:forced?'forced':'insufficient',
      ...optimal}:null;
    const original=gray.slice();
    return {distance,interval,body,levels,mask,edits,forced,optimal,receipt,async export(){
      if(!receipt)return null;
      const bytes=new Uint8Array(await crypto.subtle.digest('SHA-256',original));
      return {...receipt,sha256:Array.from(bytes,b=>b.toString(16).padStart(2,'0')).join('')};
    }};
  }
  return Object.freeze({compute});
})();
