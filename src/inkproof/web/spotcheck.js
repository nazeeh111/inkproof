'use strict';
// Exact, integer-only replay of the reserved and judged observations.
// This module has no DOM or network dependency. Do not reuse discarded
// histories or infer that a recorded index was sampled uniformly.
const InkCheck=(()=>{
  const schema='inkproof.spotcheck/1';
  const key=(p,id)=>JSON.stringify([p,id]);
  const assert=(ok,msg='Invalid spot check history.')=>{if(!ok)throw Error(msg);};
  function choose(n,k){
    if(n<k||k<0)return 0n;
    k=Math.min(k,n-k);
    let r=1n;
    for(let j=1;j<=k;j++)r=r*BigInt(n-k+j)/BigInt(j);
    return r;
  }
  function schedule(n,b){
    assert(Number.isSafeInteger(n)&&Number.isSafeInteger(b)&&n>0&&n<=200000&&b>=0&&b<n,'Use a whole number from 0 to one less than the field count.');
    const cap=n-b,h=b+1,limit=Math.min(1024,Math.floor(6000000/n));
    const times=[],costs=[];
    let ways=[1n];
    const at=adverse=>{
      if(adverse>limit||adverse>=cap)return cap;
      while(times.length<=adverse){
        const j=times.length,prev=j?times[j-1]:0;
        if(prev===cap)return cap;
        if(j){
          let partial=0n;
          const next=[0n],end=ways.length-1;
          for(let t=0;t<prev;t++){partial+=ways[Math.min(end,t)];next.push(partial);}
          ways=next;
        }
        const paths=ways[ways.length-1];
        let available=choose(n,h+j)/20n;
        for(let i=0;i<j;i++){
          const hits=h+j-i;
          costs[i]=costs[i]*BigInt(Math.max(0,n-times[i]-hits+1))/BigInt(hits);
          available-=costs[i];
        }
        assert(available>=0n,'Negative risk budget.');
        let left=prev-1,right=cap;
        while(right-left>1){
          const t=(left+right)>>1;
          if(paths*choose(n-t,h)<=available)right=t;
          else left=t;
        }
        costs.push(paths*choose(n-right,h));times.push(right);
      }
      return times[adverse];
    };
    return {at,limit};
  }
  function pool(report,excluded=[]){
    const ids=new Set(excluded.map(([p,id])=>key(p,id)));
    return report.pages.flatMap(p=>p.words.filter(w=>w.mode!=='region'&&!ids.has(key(p.page,w.id))).map(w=>[p.page,w.id]));
  }
  function exclusion(report,scope,count){
    assert(['all','unreviewed'].includes(scope)&&Number.isSafeInteger(count)&&count>=0&&count<=report.reviews.length);
    if(scope==='all')return [];
    const done=[],back=[];
    for(const e of report.reviews.slice(0,count)){
      if(e.action==='undo'&&done.length)back.push(done.pop());
      else if(e.action==='redo'&&back.length)done.push(back.pop());
      else if(['edit','keep'].includes(e.action)){done.push(e);back.length=0;}
      else throw Error('Invalid review history.');
    }
    return Array.from(new Map(done.map(e=>[key(e.page,e.id),[e.page,e.id]])).values());
  }
  function header(report,scope,count,b){
    const excluded=exclusion(report,scope,count),remaining=pool(report,excluded);
    const spec={schema,scope,source:report.source.sha256,pages:report.pages.map(p=>[p.page,p.sha256,p.claims_sha256]),
      review_count:count,tolerance:b,size:remaining.length,excluded};
    return {remaining,spec};
  }
  function uniform(n){
    const scale=2**32,limit=scale-scale%n,q=new Uint32Array(1);
    do{crypto.getRandomValues(q);}while(q[0]>=limit);
    return q[0]%n;
  }
  function start(report,tolerance,scope){
    assert(!('spotcheck' in report),'This report has a spot check.');
    const {spec}=header(report,scope,report.reviews.length,tolerance);
    schedule(spec.size,tolerance);
    report.spotcheck={...spec,events:[]};
    return resume(report);
  }
  function resume(report){
    const plan=report.spotcheck;
    assert(plan&&plan.schema===schema,'Missing or invalid spot check.');
    const {spec,remaining}=header(report,plan.scope,plan.review_count,plan.tolerance);
    assert(Object.keys(plan).length===Object.keys(spec).length+1&&Object.keys(spec).every(k=>JSON.stringify(spec[k])===JSON.stringify(plan[k])),'Spot check does not match the original claims or scope.');
    const {size:n,tolerance:b,events}=plan;
    assert(Array.isArray(events)&&events.length<=3*n);
    const deadlines=schedule(n,b),results=new Map();
    const positions=new Map(remaining.map((q,i)=>[key(...q),i]));
    assert(positions.size===n);
    let clean=0,states=new Set([0]),pending=null,passed=null;
    function transition({mode,label}){
      if(mode==='random'&&label==='match')clean++;
      else if(mode==='random'||label==='error')states=new Set([...states].map(v=>v+1));
      else if(label==='unclear')states=new Set([...states,...[...states].map(v=>v+1)]);
      if([...states].some(v=>v>deadlines.limit))states=new Set([deadlines.limit+1]);
      else states=new Set([...states].filter(v=>v+clean<deadlines.at(v)));
    }
    function apply(e){
      assert(e&&typeof e==='object'&&Number.isSafeInteger(e.page)&&typeof e.id==='string'&&Object.keys(e).length===4);
      const {action,page,id,index,label}=e,q=key(page,id);
      if(action==='random'||action==='target'){
        assert(!pending&&!passed&&Number.isSafeInteger(index)&&index===positions.get(q),'Invalid reserved identity or draw order.');
        const last=remaining.pop();
        positions.delete(q);
        if(index<remaining.length){remaining[index]=last;positions.set(key(...last),index);}
        pending=e;
        return;
      }
      assert(['match','error','unclear'].includes(label));
      if(action==='label'){
        assert(pending&&pending.id===id&&pending.page===page,'Judge the reserved field first.');
        const entry={mode:pending.action,page,id,label};
        pending=null;results.set(q,entry);transition(entry);
      }else{
        assert(action==='resolve'&&!pending&&results.get(q)?.label==='unclear'&&label!=='unclear','Only unclear labels can be resolved.');
        results.get(q).label=label;
        if(!passed){
          states=new Set([0]);clean=0;
          for(const entry of results.values()){transition(entry);if(!states.size)break;}
        }
      }
      if(!passed&&(remaining.length<=b||!states.size)){
        passed={after:results.size,basis:remaining.length<=b?'count':'random_sample'};
      }
    }
    for(const e of events)apply(e);
    function commit(e){
      apply(e);
      events.push(e);
      return e;
    }
    function reserve(field){
      if(pending)return pending;
      assert(remaining.length>0&&!passed,'Spot check finished.');
      const index=field?positions.get(key(field.page,field.id)):uniform(remaining.length);
      assert(Number.isSafeInteger(index),'That field is outside the active queue.');
      const [page,id]=remaining[index];
      return commit({action:field?'target':'random',page,id,index});
    }
    function judge(row,label){
      return commit({action:pending?'label':'resolve',page:row.page,id:row.id,label});
    }
    function status(){
      const seen=[...results.values()],unknown=seen.filter(x=>x.label==='unclear').length;
      const errors=seen.filter(x=>x.label==='error').length,random=seen.filter(x=>x.mode==='random').length;
      const unseen=n-results.size;
      const more=()=>[...states].some(v=>v>deadlines.limit)?unseen-b:
        Math.min(unseen-b,Math.max(...[...states].map(v=>deadlines.at(v)-v-clean)));
      return {size:n,tolerance:b,reviewed:results.size,random,targeted:results.size-random,errors,unclear:unknown,unseen,pending,passed,
        additional_if_random_matches:pending?null:passed?0:more(),unseen_limit:passed?Math.min(b,unseen):unseen,risk_limit:'1/20'};
    }
    return {reserve,judge,status,results,available:(p,id)=>positions.has(key(p,id))};
  }
  return Object.freeze({pool,exclusion,schedule,start,resume});
})();
if(typeof module!=='undefined'&&module.exports)module.exports=InkCheck;
