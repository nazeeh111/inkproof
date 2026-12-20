// SPDX-License-Identifier: Apache-2.0
// Run with Node only, or add UPSTREAM MODELS DEV_QUERY_DIR for a real adapter check.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {resolve, join} from 'node:path';
import {compare, crop, fonts, geometry, load, makeBinary, scorePatch, sha, validate} from './adapter.mjs';

const pixels = Uint8Array.from([
  255,255,255,0,255,
  255,255,255,255,0,
  255,255,255,255,0,
    0,255,255,255,0,
  255,255,255,255,0,
]);
assert.deepEqual(geometry(pixels,5,5),{ink:[0,0,5,5],asc:5,baseline:5});
assert.equal(geometry(Uint8Array.of(255),1,1),null);
const hash = '1'.repeat(64);
const word = {id:'w', box:[0,0,9,7], pair:['11','1.1']};
const page = {id:'p', sha256:hash, image:'images/'+hash+'.png', words:[word]};
validate(page);
for (const patch of [{truth:'11'}, {box:[0,5,0,6]}, {claim:'1.1'}, {pair:['11','11']}]) {
  assert.throws(()=>validate({...page,words:[{...word,...patch}]}));
}
assert.throws(()=>validate({...page,labels:[]}));
assert.throws(()=>validate({...page,words:[word,word]}));
assert.throws(()=>validate({...page,image:'../other.png'}));
assert(process.argv.length===2 || process.argv.length===5);

if (process.argv.length===5) {
  const [root, models, dev] = process.argv.slice(2).map(x=>resolve(x));
  const q = JSON.parse(readFileSync(join(dev,'queries.jsonl')));
  validate(q);
  assert.equal(q.words.length,6);
  const input = readFileSync(join(dev,q.image));
  assert.equal(sha(input),q.sha256);
  const api = await load(root,models);
  try {
    const {bytes} = await makeBinary(api,input);
    const image = await api.ca.createImageBitmapFromData(bytes);
    const src = api.ca.makeCanvas(68,56);
    const ctx = src.getContext('2d');
    ctx.fillStyle='white';
    ctx.fillRect(0,0,68,56);
    ctx.fillStyle='black';
    ctx.fillRect(0,0,3,56);
    ctx.fillRect(6,5,1,5);
    ctx.fillRect(10,8,2,2);
    const tiny = crop(api,src,[6,5,11,10]);
    assert.deepEqual(tiny.geometry,{ink:[0,0,5,5],asc:5,baseline:5});
    assert.equal(tiny.pixels.filter(v=>v===0).length,7);
    // Every source pixel outside the original half-open box, including the
    // black bar, must be absent from the padded image seen by the scorer.
    const padded = tiny.canvas.getContext('2d').getImageData(
      0,0,tiny.canvas.width,tiny.canvas.height).data;
    assert.equal(padded.filter(v=>v===0).length,3*7);
    api.ca.closeDrawable(tiny.canvas);
    api.ca.closeDrawable(src);
    for (const field of q.words) {
      const patch = crop(api,image,field.box);
      const pair = field.pair;
      const direct = await scorePatch(api,patch,pair);
      const reverse = await scorePatch(api,patch,[...pair].reverse());
      assert.deepEqual(direct.width,[...reverse.width].reverse());
      assert.deepEqual(direct.best,[...reverse.best].reverse());
      for (const [i,font] of fonts.entries()) {
        assert.deepEqual(direct.nominal[i],[...reverse.nominal[i]].reverse());
        const tied = await compare(api,patch,[pair[0],pair[0]],font);
        assert.equal(tied[0],tied[1]);
      }
      api.ca.closeDrawable(patch.canvas);
    }
    api.ca.closeDrawable(image);
    console.log('Six real crops passed candidate reversal, equality and crop isolation checks.');
  } finally {
    await api.worker.terminate();
  }
}
console.log('Query validation and component geometry passed.');
