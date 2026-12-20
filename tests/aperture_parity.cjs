'use strict';
// Exercise the shipped script as a classic in-page script in a fresh realm.
// No document, network or application globals are installed in this realm.
const assert=require('node:assert/strict');
const {webcrypto}=require('node:crypto');
const fs=require('node:fs');
const vm=require('node:vm');
const source=fs.readFileSync(process.argv[2],'utf8');
const script=new vm.Script(source+'\nAperture;');
const api=script.runInNewContext({crypto:webcrypto});

async function contracts() {
  const pixels=Uint8Array.from({length:1200},(_,i)=>
    i%60>=6 && i%60<14 && i>=180 && i<1020 ? 0 : 255);
  const inner=[10,0,50,20];
  const expected=api.check(pixels,60,inner);
  assert.equal(expected.status,'inspect');
  assert.equal(expected.distance,4);
  assert.equal(typeof expected.then,'undefined');
  assert.equal('sha256' in expected,false);
  const common=require(process.argv[2]);
  assert.equal(JSON.stringify(common.check(pixels,60,inner)),JSON.stringify(expected));
  const noCrypto=script.runInNewContext({});
  assert.equal(JSON.stringify(noCrypto.check(pixels,60,inner)),JSON.stringify(expected));
  await assert.rejects(noCrypto.receipt(pixels,60,inner,'left'),/SHA-256/);
  await assert.rejects(api.receipt(pixels,60,inner,'right'),/no warning/);
  await assert.rejects(api.receipt(pixels,60,inner,'top'),/left or right/);
  await assert.rejects(api.receipt(pixels,60,inner,'left',{allowance:4}),/no warning/);
  await assert.rejects(api.receipt(pixels,60,[0,0,50,20],'left'),/no warning/);
  for (const bad of [
    [new Int8Array(1200),60,inner], [new Uint16Array(1200),60,inner],
    [pixels.buffer,60,inner], [pixels,59,inner], [pixels,true,inner],
    [pixels,0,inner], [pixels,60,[10,0,61,20]], [pixels,60,[10,1,50,20]],
    [pixels,60,[10,0,50,19]], [pixels,60,[50,0,50,20]], [pixels,60,[10,,50,20]],
    [pixels,60,[0.5,0,50,20]], [pixels,60,[true,0,50,20]],
    [pixels,60,inner,{allowance:true}], [pixels,60,inner,{allowance:-1}],
    [pixels,60,inner,{levels:[128,128]}], [pixels,60,inner,{levels:[0,256]}],
    [pixels,60,inner,{levels:[-1,1]}], [pixels,60,inner,{levels:[1.5,2]}],
    [new Uint8Array(513),1,[0,0,1,513]], [new Uint8Array(4097),4097,[0,0,4097,1]]
  ]) assert.throws(()=>api.check(...bad));
  const raster=new Uint8ClampedArray(pixels);
  assert.equal(JSON.stringify(api.check(raster,60,inner)),JSON.stringify(expected));
  // Neither a reused raster nor a changed caller box can affect a pending proof.
  const box=inner.slice();
  const request=api.receipt(raster,60,box,'left');
  raster.fill(0);
  box.fill(0);
  const original=await api.receipt(pixels,60,inner,'left');
  assert.equal(JSON.stringify(await request),JSON.stringify(original));
}

async function run() {
  await contracts();
  const out=[];
  for (const entry of JSON.parse(fs.readFileSync(0,'utf8'))) {
    const raw=Buffer.from(entry.gray,'base64');
    const bytes=new Uint8Array(raw.length+3).fill(234);
    bytes.set(raw,1);
    const gray=bytes.subarray(1,1+raw.length);
    const {width,inner,options}=entry;
    const report=api.check(gray,width,inner,options);
    const proofs={};
    for (const side of ['left','right']) {
      if (report.edges[side]?.distance>report.allowance) {
        proofs[side]=await api.receipt(gray,width,inner,side,options);
      }
    }
    assert(raw.equals(gray));
    out.push({report,proofs});
  }
  process.stdout.write(JSON.stringify(out));
}

run().catch(error=>{console.error(error);process.exitCode=1;});
