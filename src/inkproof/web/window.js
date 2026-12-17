'use strict';
// An on-demand, browser-side implementation. This file can run in Node tests
// without a DOM. It consumes only the fixed witness, gap checks and paper level.
const InkWindow = (() => {
  const names = ['nominal','shift(0.5,0)','shift(-0.5,0)','shift(0,0.5)','shift(0,-0.5)','blur(0.65)'];
  const area = r => r && (r[2]-r[0])*(r[3]-r[1]);
  const decode = s => Uint8Array.from(atob(s), c=>c.charCodeAt(0));
  const encode = a => btoa(String.fromCharCode(...a));
  async function digest(data){
    if(!globalThis.crypto?.subtle)throw new Error('This browser needs a secure or localhost context for SHA-256. Use the CLI to export the certificate.');
    const bytes=new Uint8Array(await crypto.subtle.digest('SHA-256',data));
    return [...bytes].map(x=>x.toString(16).padStart(2,'0')).join('');
  }

  function variants(raw,w,h,paper,rule){
    const result=[raw,...Array.from({length:5},()=>new Uint8Array(raw.length))];
    const half=s=>rule==='half_up' ? (s+1)>>1 : (s+(s>>1&1))>>1;
    const mirror=(a,n)=>n===1?0:a<0?1:a===n?n-2:a;
    const k=[49,158,49];
    for(let i=0;i<raw.length;i++){
      const x=i%w,y=Math.floor(i/w);
      result[1][i]=half(raw[i]+(x?raw[i-1]:paper));
      result[2][i]=half(raw[i]+(x+1<w?raw[i+1]:paper));
      result[3][i]=half(raw[i]+(y?raw[i-w]:paper));
      result[4][i]=half(raw[i]+(y+1<h?raw[i+w]:paper));
      let sum=0;
      for(let q=-1;q<=1;q++)for(let p=-1;p<=1;p++){
        sum+=k[p+1]*k[q+1]*raw[mirror(y+q,h)*w+mirror(x+p,w)];
      }
      result[5][i]=Math.floor((sum+32768)/65536);
    }
    return result;
  }

  function prepare(cmp){
    const wit=cmp.witness;
    if(!wit||wit.schema!=='inkproof.witness/1'||![-1,1].includes(cmp.preference))throw new Error('This comparison has no strict preference.');
    const paper=cmp.models.paper;
    const [x,y,r,b]=wit.box,w=r-x,h=b-y;
    if(![x,y,r,b,paper].every(Number.isSafeInteger)||x<0||y<0||w<=0||h<=0||Math.max(w,h)>512||w*h>16384||paper<0||paper>255)throw new Error('The crop is outside the supported range.');
    if(wit.planes.length!==3||wit.planes.some(s=>typeof s!=='string'||s.length!==4*Math.ceil(w*h/3)))throw new Error('Invalid image planes.');
    const [src,left,right]=wit.planes.map(decode);
    if([src,left,right].some(p=>p.length!==w*h))throw new Error('The registered image dimensions do not match.');
    for(const rule of ['half_even','half_up']){
      const a=variants(left,w,h,paper,rule), z=variants(right,w,h,paper,rule);
      if(names.every((name,j)=>src.reduce((n,v,i)=>n+(v-a[j][i])**2-(v-z[j][i])**2,0)===cmp.probes[name])){
        if(Math.sign(cmp.probes.nominal)!==cmp.preference)break;
        return {w,h,paper,x,y,src,a,z,rule,wit,sign:cmp.preference};
      }
    }
    throw new Error('The stored probe gaps could not be reproduced.');
  }

  function solve(cmp,tolerance){
    if(!Number.isInteger(tolerance)||tolerance<0||tolerance>255)throw new Error('Invalid tolerance.');
    const {w,h,paper,x,y,src,a,z,rule,wit,sign}=prepare(cmp);
    const stride=w+1, tests=[], vertices=[];
    for(let j=0;j<6;j++)for(let k=j;k<6;k++){
      const integral=new Float64Array((h+1)*stride);
      let base=0;
      for(let i=0;i<src.length;i++){
        const slope=sign*(z[j][i]+z[k][i]-a[j][i]-a[k][i]);
        const worst=Math.min(0,255*slope);
        const value=slope>0?Math.max(0,src[i]-tolerance):Math.min(255,src[i]+tolerance);
        base+=sign*(a[j][i]*a[k][i]-z[j][i]*z[k][i])+worst;
        const n=i+Math.floor(i/w)+stride+1;
        integral[n]=integral[n-1]+integral[n-stride]-integral[n-stride-1]+slope*value-worst;
      }
      const test={integral,base};
      tests.push(test);if(j===k)vertices.push(test);
    }
    function gap(test,l,t,r,b){
      const m=test.integral;
      return test.base+m[b*stride+r]-m[t*stride+r]-m[b*stride+l]+m[t*stride+l];
    }
    function minimum(rows){
      let winner=null;
      function locate(dx,dy){
        for(let t=0;t+dy<=h;t++)next:
        for(let l=0;l+dx<=w;l++){
          for(const test of rows)if(gap(test,l,t,l+dx,t+dy)<=0)continue next;
          return [l,t,l+dx,t+dy];
        }
        return null;
      }
      if(!locate(w,h))return null;
      let dx=w;
      for(let dy=1;dy<=h;dy++){
        if(winner&&dy>area(winner))break;
        let found=locate(dx,dy);
        if(!found)continue;
        while(dx>1){
          const better=locate(dx-1,dy);
          if(!better)break;
          found=better;dx--;
        }
        if(!winner||area(found)<area(winner)||(area(found)===area(winner)&&
          (found[1]<winner[1]||(found[1]===winner[1]&&found[0]<winner[0]))))winner=found;
      }
      return winner;
    }
    const first=minimum(vertices);
    const sufficient=first&&(tests.every(test=>gap(test,...first)>0)?first:minimum(tests));
    const absolute=([l,t,r,b])=>[l+x,t+y,r+x,b+y];
    function assess(rect){
      const [l,t,r,b]=rect;
      const inside=i=>i%w>=l&&i%w<r&&Math.floor(i/w)>=t&&Math.floor(i/w)<b;
      const bounds=tests.map(test=>gap(test,l,t,r,b));
      const direct=vertices.map(test=>gap(test,l,t,r,b));
      const vertex=Math.min(...direct),floor=Math.min(...bounds);
      const j=direct.indexOf(vertex);
      const patch=new Uint8Array(area(rect));
      let idx=0;
      const completion=src.map((v,i)=>{
        const low=sign*(z[j][i]-a[j][i])>=0;
        if(!inside(i))return low?0:255;
        patch[idx++]=v;
        return low?Math.max(0,v-tolerance):Math.min(255,v+tolerance);
      });
      async function certificate(){
        if(floor<=0)throw new Error('No certificate for this rectangle.');
        if(await digest(src)!==wit.source_sha256)throw new Error('The source digest does not match.');
        return {schema:'inkproof.window/1',box:wit.box,window:absolute(rect),labels:wit.labels,
          templates:wit.planes.slice(1),paper,rounding:rule,pixels:encode(patch),
          crop_sha256:await digest(patch),witness_source_sha256:wit.source_sha256,tolerance,
          preference:sign,lower_bounds:bounds};
      }
      return {inside,vertex,floor,completion,certificate,probe:names[j],absolute:absolute(rect)};
    }
    return {w,h,src,first,sufficient,assess,area,optimal:!!sufficient&&area(first)===area(sufficient)};
  }
  return Object.freeze({solve,prepare});
})();
if(typeof module!=='undefined'&&module.exports)module.exports=InkWindow;
