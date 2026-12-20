// SPDX-License-Identifier: Apache-2.0
// Use each relay field's inferred geometry on both binary crops. This lets
// us separate changes in the pixels from changes in the fitted word box.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {join, resolve} from 'node:path';
import {compare, crop, fonts, load, sha, validate} from './adapter.mjs';

const [root, models, queries]=process.argv.slice(2).map(x=>resolve(x));
const query=JSON.parse(readFileSync(join(queries,'queries.jsonl')));
validate(query);
assert.equal(query.sha256,'6bc77da472d46d0d7c3eba250fcb27cdf2b9627046be1d8d1d28a7fe0736d1f5');
assert.deepEqual(query.words.map(w=>w.box),[[730,465,806,501],[730,593,806,629]]);
const image=readFileSync(join(queries,query.image));
assert.equal(sha(image),query.sha256);
const api=await load(root, models);
try {
  const bitmap=await api.ca.createImageBitmapFromData(image);
  const patches=query.words.map(w=>crop(api,bitmap,w.box,192));
  const matrix=[];
  for (const patch of patches) {
    const row=[];
    for (const from of patches) {
      const input={...patch,geometry:from.geometry};
      const first=await compare(api,input,['147','.147'],fonts[0]);
      const reversed=await compare(api,input,['.147','147'],fonts[0]);
      assert.deepEqual(first,reversed.reverse());
      row.push(first);
    }
    matrix.push(row);
  }
  const result={
    source:query.sha256, threshold:192, axis_order:['A3','B1'], pair:['147','.147'],
    masks:patches.map(p=>sha(p.pixels)), geometry:patches.map(p=>p.geometry),
    differing_binary_pixels:patches[0].pixels.reduce((n,v,i)=>n+(v!==patches[1].pixels[i]),0),
    nimbus_by_image_then_geometry:matrix,
  };
  console.log(JSON.stringify(result,null,2));
  for (const p of patches) api.ca.closeDrawable(p.canvas);
  api.ca.closeDrawable(bitmap);
} finally {
  await api.worker.terminate();
}
