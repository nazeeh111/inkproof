// SPDX-License-Identifier: Apache-2.0
// Offline job. The catalog and other methods' predictions never enter this program.
import assert from 'node:assert/strict';
import {mkdirSync, readFileSync, writeFileSync} from 'node:fs';
import {resolve, join} from 'node:path';
import {sha, load, makeBinary, validate, crop, scorePatch, fonts} from './adapter.mjs';

const args=process.argv.slice(2);
const controls=args[4]==='--thresholds';
assert(args.length===(controls?5:4),
  'Usage: node score.mjs UPSTREAM MODELS QUERY_DIR SCORE_DIR [--thresholds]');
const [root,models,input,out]=args.slice(0,4).map(arg=>resolve(arg));
const queries=readFileSync(join(input,'queries.jsonl'));
const lines=queries.toString('utf8').trimEnd().split('\n');
const jobs=lines.map(s=>JSON.parse(s));
jobs.forEach(validate);
assert.equal(new Set(jobs.map(p=>p.id)).size,jobs.length);
const api=await load(root,models);
const runtime={
  node:process.version, platform:process.platform, arch:process.arch, canvas_asset:api.binary,
  fonts, thresholds:controls ? [128,160,192,224,240] : [],
  source_sha256:Object.fromEntries(['adapter.mjs','score.mjs','pins.json'].map(name=>
    [name,sha(readFileSync(new URL('./'+name,import.meta.url)))])),
  queries_sha256:sha(queries),
};
const rows=[];
try {
  mkdirSync(out);
  for (const [index,query] of jobs.entries()) {
    const original=readFileSync(join(input,query.image));
    assert.equal(sha(original),query.sha256);
    const {bytes,version}=await makeBinary(api,original);
    runtime.tesseract ??= version;
    assert.equal(runtime.tesseract,version);
    assert.deepEqual(Buffer.from(bytes).subarray(16,24),original.subarray(16,24));
    const bitmap=await api.ca.createImageBitmapFromData(bytes);
    const source=controls ? await api.ca.createImageBitmapFromData(original) : null;
    const words=[];
    for (const {id,box,pair} of query.words) {
      const run=async (image,threshold) => {
        const patch=crop(api,image,box,threshold);
        try { return await scorePatch(api,patch,pair); }
        finally { api.ca.closeDrawable(patch.canvas); }
      };
      const row={id,...await run(bitmap,null)};
      if (controls) {
        row.thresholds=[];
        for (const t of runtime.thresholds) row.thresholds.push(await run(source,t));
      }
      words.push(row);
    }
    api.ca.closeDrawable(bitmap);
    api.ca.closeDrawable(source);
    const page={id:query.id,query_sha256:sha(lines[index]+'\n'),binary_sha256:sha(bytes),words};
    rows.push(JSON.stringify(page)+'\n');
    console.log(query.id, words.length, 'pairs');
  }
  const ledger=rows.join('');
  runtime.fields=jobs.reduce((n,p)=>n+p.words.length,0);
  runtime.scores_sha256=sha(ledger);
  writeFileSync(join(out,'scores.jsonl'),ledger,{flag:'wx'});
  writeFileSync(join(out,'runtime.json'),JSON.stringify(runtime,null,2)+'\n',{flag:'wx'});
  console.log(runtime.fields, 'fields', runtime.scores_sha256);
} finally {
  await api.worker.terminate();
}
