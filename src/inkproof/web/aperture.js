'use strict';
// Match inkproof.aperture on native grayscale pixels. Each side has its own
// conditional model. No text, digit count or page metadata enters the test.
const Aperture = (() => {
  const sum = values => values.reduce((a,b) => a+b, 0);
  const pairOrder = (a,b) => a[0]-b[0] || a[1]-b[1];

  function requireValid(test, message) {
    if (!test) throw new Error(message);
  }

  function levelsFromField(gray, width, [x0,,x1,h]) {
    const hist = new Uint32Array(256);
    for (let y=0; y<h; y++) {
      for (let x=x0; x<x1; x++) hist[gray[y*width+x]]++;
    }
    const percentile = p => {
      let rank = Math.floor((((x1-x0)*h-1)*p+50)/100);
      for (let v=0; v<256; v++) {
        if (rank<hist[v]) return v;
        rank-=hist[v];
      }
      throw new Error('Invalid raster');
    };
    const black=percentile(3), span=percentile(80)-black;
    if (span<32) return null;
    return [black+Math.floor(9*span/20), black+Math.floor(13*span/20)+1];
  }

  function policy(h) {
    return {
      radius: Math.floor(h/2),
      gap_width: Math.ceil(h/6),
      stripe_width: Math.ceil(h/20),
      stripe_rows: Math.ceil(9*h/10),
      body_rows: Math.ceil(h/2),
      shared_rows: Math.ceil(h/4)
    };
  }

  // 0 definite paper, 1 definite ink, 2 free.
  function strip(gray, width, cut, r, [low, high]) {
    const h=gray.length/width;
    return Array.from({length:h}, (_,y) => {
      const row=new Uint8Array(2*r);
      for (let x=0, i=y*width+cut-r; x<2*r; x++, i++) {
        row[x]=gray[i]<=low ? 1 : gray[i]>=high ? 0 : 2;
      }
      return row;
    });
  }

  function edge(rows, cut, p) {
    const h=rows.length, r=p.radius, g=p.gap_width, s=p.stripe_width;
    const origin=cut-r, prefix=new Uint32Array(2*r+1);
    const support=new Uint16Array(2*r-s+1), whole=[], shared=[];
    for (let y=0; y<h; y++) {
      const row=rows[y];
      let last=-1, left=0, right=0;
      for (let x=0; x<2*r; x++) {
        if (row[x]) last=x;
        if (row[x]===1) {
          prefix[x+1]++;
          if (x<r) left++; else right++;
        }
        const start=x-s+1;
        if (start>=0 && start<=last) support[start]++;
      }
      whole.push([left+right,y,0,2*r]);
      shared.push(left<=right ? [left,y,0,r] : [right,y,r,2*r]);
    }
    for (let i=1; i<prefix.length; i++) prefix[i]+=prefix[i-1];
    let gap=Infinity, start=0, stripe=0;
    for (let i=r-g; i<=r; i++) {
      const cost=prefix[i+g]-prefix[i];
      if (cost<gap) { gap=cost; start=i; }
    }
    for (let i=1; i<support.length; i++) if (support[i]>support[stripe]) stripe=i;
    const keep={
      sparse: whole.sort(pairOrder).slice(0,h-p.body_rows+1),
      unaligned: shared.sort(pairOrder).slice(0,h-p.shared_rows+1)
    };
    const costs={
      gap, rule:Math.max(0,p.stripe_rows-support[stripe]),
      sparse:sum(keep.sparse.map(t=>t[0])),
      unaligned:sum(keep.unaligned.map(t=>t[0]))
    };
    let closest='gap';
    for (const key of ['rule','sparse','unaligned']) if (costs[key]<costs[closest]) closest=key;
    const distance=costs[closest], flips=[];
    if (closest==='rule') {
      for (let y=0; y<h && flips.length<distance; y++) {
        if (!rows[y].subarray(stripe,stripe+s).some(Boolean)) flips.push([origin+stripe,y]);
      }
    } else {
      const erase=(y,lo,hi)=>{
        for (let x=lo; x<hi; x++) if (rows[y][x]===1) flips.push([origin+x,y]);
      };
      if (closest==='gap') {
        for (let y=0; y<h; y++) erase(y,start,start+g);
      } else {
        for (const [,y,lo,hi] of keep[closest]) erase(y,lo,hi);
      }
    }
    requireValid(flips.length===distance, 'Inconsistent witness');
    return {
      cut, band:[origin,0,cut+r,h],
      gap:[origin+start,origin+start+g], stripe:[origin+stripe,origin+stripe+s],
      costs, distance, closest, free_as_ink:closest==='rule', flips
    };
  }

  function validate(gray, width, inner) {
    const tag=Object.prototype.toString.call(gray);
    requireValid(ArrayBuffer.isView(gray) &&
      (tag==='[object Uint8Array]' || tag==='[object Uint8ClampedArray]'),
      'Use unsigned 8-bit grayscale samples');
    requireValid(Number.isSafeInteger(width) && width>=1 && gray.length%width===0,
      'Supply a positive width dividing the byte count');
    const h=gray.length/width;
    requireValid(h>=1 && h<=512 && width<=4096, 'Use a nonempty context up to 4096 by 512 pixels');
    requireValid(Array.isArray(inner) && inner.length===4 &&
      Array.from(inner).every(Number.isSafeInteger) && inner[0]>=0 &&
      inner[0]<inner[2] && inner[2]<=width && inner[1]===0 && inner[3]===h,
      'Use [left, 0, right, height] inside the context');
    return h;
  }

  function check(gray, width, inner, options={}) {
    const h=validate(gray,width,inner), p=policy(h);
    requireValid(options && typeof options==='object' && !Array.isArray(options) &&
      Object.keys(options).every(k=>k==='levels'||k==='allowance'), 'Unexpected aperture options');
    const allowance=options.allowance ?? Math.floor(h/10);
    requireValid(Number.isSafeInteger(allowance) && allowance>=0,
      'Use a nonnegative integer allowance');
    const limits=options.levels;
    if (limits!=null) requireValid(Array.isArray(limits) && limits.length===2 &&
      Array.from(limits).every(Number.isSafeInteger) && limits[0]>=0 &&
      limits[0]<limits[1] && limits[1]<=255, 'Use [ink_max, paper_min] in 0 through 255');
    const levels=limits==null ? levelsFromField(gray,width,inner) : Array.from(limits);
    const result={
      schema:'inkproof.aperture/1', size:[width,h], inner:Array.from(inner),
      levels, policy:p, allowance, edges:{left:null,right:null}, distance:null,
      status:'insufficient', reason:'missing_context'
    };
    if (h<8 || inner[2]-inner[0]<p.radius) {
      result.reason='small_field';
      return result;
    }
    if (!levels) {
      result.reason='low_contrast';
      return result;
    }
    const distances=[];
    for (const side of ['left','right']) {
      const cut=side==='left' ? inner[0] : inner[2];
      if (cut<p.radius || cut>width-p.radius) continue;
      const e=edge(strip(gray,width,cut,p.radius,levels),cut,p);
      result.edges[side]=e;
      distances.push(e.distance);
    }
    if (distances.length) {
      result.distance=Math.max(...distances);
      if (result.distance>allowance) {
        result.status='inspect';
        result.reason='boundary_conflict';
      } else if (distances.length===2) {
        result.status='no_signal';
        result.reason='alternative_possible';
      }
    }
    return result;
  }

  // For each stripe start, keep the active paper runs. Cover any deficit
  // with the longest remaining runs, using row order for equal endpoints.
  function revealPaper(rows, revealed, s, demand) {
    const h=rows.length, w=rows[0].length;
    const end=new Uint16Array(h), active=new Uint16Array(h);
    let blocks=0;
    for (let x=0; x<=w-s; x++) {
      let missing=demand;
      const available=[];
      for (let y=0; y<h; y++) {
        if (active[y]>x) {
          missing--;
          continue;
        }
        if (end[y]<=x) {
          let j=x;
          while (j<w && rows[y][j]===0) j++;
          end[y]=j;
        }
        if (end[y]>=x+s) available.push(y);
      }
      requireValid(missing<=available.length, 'Insufficient paper');
      if (!missing) continue;
      available.sort((a,b)=>end[b]-end[a] || a-b);
      for (let j=0; j<missing; j++) {
        const y=available[j];
        active[y]=end[y]-s+1;
        revealed[y].fill(0,x,end[y]);
        blocks++;
      }
    }
    return (w-s+1)*demand+(s-1)*blocks;
  }

  function caps(capacity, required, d) {
    const valid=[];
    for (let c=1; c<=d; c++) {
      let count=0;
      for (const z of capacity) count+=Math.min(z,c);
      if (count>=d+(required-1)*c) valid.push(c);
    }
    requireValid(valid.length, 'Insufficient row evidence');
    return valid;
  }

  // The extreme gaps require d samples in each half within g columns.
  // Order by distance and then by row. Try distinct rows first.
  function reserve(rows, r, g, d) {
    const h=rows.length;
    for (const distinct of [true,false]) {
      const counts=[new Uint16Array(h),new Uint16Array(h)];
      const chosen=[[],[]];
      for (let side=0; side<2; side++) {
        const ds=chosen[side], count=counts[side];
        for (let step=1; step<=g && ds.length<d; step++) {
          const x=side ? r+step-1 : r-step;
          for (let y=0; y<h && ds.length<d; y++) {
            if (rows[y][x]===1 && !(distinct && count[y])) {
              ds.push(step);
              count[y]++;
            }
          }
        }
      }
      const [a,b]=chosen;
      if (a.length===d && b.length===d && a.every((z,i)=>z+b[d-1-i]<=g+1)) return counts;
    }
    throw new Error('Insufficient separator evidence');
  }

  function trim(lines, counts, a, b, p, d) {
    const [left,right]=counts, r=p.radius, g=p.gap_width;
    const slack=new Int32Array(g+1).fill(-d);
    let body=-d-(p.body_rows-1)*a, shared=-d-(p.shared_rows-1)*b;
    for (let y=0; y<left.length; y++) {
      body+=Math.min(left[y]+right[y],a);
      shared+=Math.min(left[y],right[y],b);
      for (let side=0; side<2; side++) {
        for (let j=0; j<counts[side][y]; j++) {
          const x=lines[side][y][j];
          for (let i=Math.max(0,x-r+1); i<=Math.min(g,x-r+g); i++) slack[i]++;
        }
      }
    }
    for (let side=0; side<2; side++) {
      const own=counts[side], other=counts[1-side];
      for (let y=0; y<own.length; y++) {
        while (own[y]>0) {
          const x=lines[side][y][own[y]-1];
          const rowCost=Number(left[y]+right[y]<=a);
          const pairCost=Number(own[y]<=Math.min(other[y],b));
          if (body<rowCost || shared<pairCost) break;
          const lo=Math.max(0,x-r+1), hi=Math.min(g,x-r+g);
          let tight=false;
          for (let i=lo; i<=hi; i++) if (slack[i]===0) tight=true;
          if (tight) break;
          body-=rowCost;
          shared-=pairCost;
          own[y]--;
          for (let i=lo; i<=hi; i++) slack[i]--;
        }
      }
    }
  }

  function revealInk(rows, revealed, p, d) {
    const h=rows.length, r=p.radius, g=p.gap_width;
    const lines=[[],[]], whole=[], paired=[];
    let leftRows=0, rightRows=0, both=0;
    for (const row of rows) {
      const l=[], z=[];
      for (let x=r-1; x>=0; x--) if (row[x]===1) l.push(x);
      for (let x=r; x<2*r; x++) if (row[x]===1) z.push(x);
      lines[0].push(l);
      lines[1].push(z);
      whole.push(l.length+z.length);
      paired.push(Math.min(l.length,z.length));
      if (l.length && z.length) both++;
      if (l.length && l[0]>=r-g) leftRows++;
      if (z.length && z[0]<r+g) rightRows++;
    }
    const b=caps(paired,p.shared_rows,d)[0], target=d+(p.shared_rows-1)*b;
    const repeats=Math.max(0,d-Math.min(leftRows,rightRows));
    let lower=Infinity, a;
    for (const cap of caps(whole,p.body_rows,d)) {
      const total=d+(p.body_rows-1)*cap;
      const bound=Math.max(total,2*target,total+2*target-cap*both,
        Math.ceil(total/cap)+target+repeats);
      if (bound<lower) { lower=bound; a=cap; }
    }
    const counts=reserve(rows,r,g,d), [left,right]=counts;
    let need=target;
    for (let y=0; y<h; y++) need-=Math.min(left[y],right[y],b);
    // Grow paired rows one layer at a time, prioritizing cheaper additions.
    for (let j=1; j<=b && need>0; j++) {
      for (let price=1; price<=2 && need>0; price++) {
        for (let y=0; y<h && need>0; y++) {
          if (paired[y]<j || Number(left[y]<j)+Number(right[y]<j)!==price) continue;
          left[y]=Math.max(j,left[y]);
          right[y]=Math.max(j,right[y]);
          need--;
        }
      }
    }
    need=d+(p.body_rows-1)*a;
    for (let y=0; y<h; y++) need-=Math.min(left[y]+right[y],a);
    for (let y=0; y<h && need>0; y++) {
      for (let side=0; side<2 && need>0; side++) {
        const add=Math.min(Math.max(0,a-left[y]-right[y]),
          lines[side][y].length-counts[side][y],need);
        counts[side][y]+=add;
        need-=add;
      }
    }
    if (sum(left)+sum(right)>lower) trim(lines,counts,a,b,p,d);
    for (let side=0; side<2; side++) {
      for (let y=0; y<h; y++) {
        for (let j=0; j<counts[side][y]; j++) revealed[y][lines[side][y][j]]=1;
      }
    }
    return lower;
  }

  async function receipt(gray, width, inner, side, options={}) {
    requireValid(side==='left'||side==='right', 'Choose left or right');
    const h=validate(gray,width,inner);
    // Neither caller edits nor a nonzero buffer offset may change the digest.
    const pixels=new Uint8Array(gray);
    const report=check(pixels,width,inner,options), e=report.edges[side];
    requireValid(e && e.distance>report.allowance, 'This side has no warning to preserve');
    requireValid(globalThis.crypto?.subtle?.digest, 'Export needs Web Crypto SHA-256');
    const p=report.policy, r=p.radius, d=report.allowance+1;
    const rows=strip(pixels,width,e.cut,r,report.levels);
    const visible=rows.map(row=>new Uint8Array(row.length).fill(2));
    const paper=revealPaper(rows,visible,p.stripe_width,h-p.stripe_rows+d);
    const ink=revealInk(rows,visible,p,d);
    const residual=edge(visible,r,p);
    requireValid(residual.distance>=d, 'Disclosure failed its own challenge');
    const samples=[];
    let white=0;
    for (let x=0; x<2*r; x++) {
      const col=e.band[0]+x;
      for (let y=0; y<h; y++) {
        const v=visible[y][x];
        if (v===2) continue;
        requireValid(v===rows[y][x], 'Inconsistent disclosed sample');
        if (v===0) white++;
        samples.push([col,y,pixels[y*width+col]]);
      }
    }
    requireValid(white===paper && samples.length>=ink+paper, 'Inconsistent disclosure bound');
    const digest=await globalThis.crypto.subtle.digest('SHA-256',pixels);
    const sha256=Array.from(new Uint8Array(digest),v=>v.toString(16).padStart(2,'0')).join('');
    return {
      schema:'inkproof.aperture-proof/1', size:report.size, sha256, inner:report.inner,
      levels:report.levels, side, allowance:report.allowance, samples, costs:residual.costs,
      lower:{paper,ink}, minimum_proved:samples.length===paper+ink
    };
  }

  return Object.freeze({check,receipt});
})();
if (typeof module==='object' && module && module.exports) module.exports=Aperture;
