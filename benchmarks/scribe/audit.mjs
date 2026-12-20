// SPDX-License-Identifier: Apache-2.0
// Independent entry point through Scribe's general worker and conflict combiner.
// The worker uses a fresh directory for its own English traineddata cache.
import assert from 'node:assert/strict';
import {mkdirSync, readFileSync} from 'node:fs';
import {join, resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {crop, load, sha, validate} from './adapter.mjs';

const [root, models, langPath, cache, ...jobs] = process.argv.slice(2).map(x=>resolve(x));
assert(jobs.length, 'Usage: node audit.mjs UPSTREAM MODELS LANG_DIR FRESH_CACHE QUERY_DIR ...');
const english = sha(readFileSync(join(langPath,'eng.traineddata.gz')));
assert.equal(english,'ed350f3752f81ee8f38769edc14d92d997dababe23b565c59879372cc46a2468');
const api = await load(root,models);
await api.worker.terminate();
const {OcrLine,OcrPage,OcrWord,ca} = api;
const {initGeneralWorker} = await import(pathToFileURL(join(root,'js/generalWorkerMain.js')));
const {compareOCRPageImp} = await import(pathToFileURL(join(root,'js/worker/compareOCRModule.js')));
mkdirSync(cache);
process.chdir(cache);
const general = await initGeneralWorker();

function oneWord(patch, text, id) {
  const {canvas,pad,geometry:g} = patch;
  const [x,y,r,b] = g.ink;
  const box = {left:pad+x,top:pad+y,right:pad+r,bottom:pad+b};
  const page = new OcrPage(0,{width:canvas.width,height:canvas.height});
  const line = new OcrLine(page,box,[0,g.baseline-b],g.asc);
  const word = new OcrWord(line,id,text,box);
  line.words.push(word);
  page.lines.push(line);
  return page;
}

async function check(patch, pair) {
  const args = {
    pageA:oneWord(patch,pair[0],'A'), pageB:oneWord(patch,pair[1],'B'),
    binaryImage:{imageBitmap:patch.canvas,scale:1,angle:0},
    pageMetricsObj:{angle:0}, options:{mode:'comb',debugLabel:'check'},
  };
  const {page,debugImg} = await compareOCRPageImp(args);
  const survivor = page.lines[0].words[0];
  if (pair[0]===pair[1]) {
    assert.equal(debugImg.length,0);
    assert.equal(survivor.text,pair[0]);
    assert.equal(survivor.conf,100);
    return;
  }
  assert.equal(debugImg.length,1);
  const {errorRawA:a,errorRawB:b,errorAdjA:x,errorAdjB:y} = debugImg[0];
  assert.deepEqual([a,b],[x,y]);
  assert.equal(survivor.text,pair[b<a ? 1 : 0]);
  return [a,b];
}

const audits = [];
try {
  // These defaults include the combined Legacy and LSTM engine mode.
  await general.reinitialize({langs:['eng'],langPath,config:{}});
  for (const dir of jobs) {
    const inputs = readFileSync(join(dir,'queries.jsonl'));
    const pages = [];
    for (const job of inputs.toString('utf8').trimEnd().split('\n').map(s=>JSON.parse(s))) {
      validate(job);
      const image = readFileSync(join(dir,job.image));
      assert.equal(sha(image),job.sha256);
      const data = await general.recognize({
        image, options:{rotateRadians:0,upscale:false},
        output:{imageBinary:true,debug:true,text:false,hocr:false,tsv:false,blocks:false},
      });
      assert.equal(data.confidence,null);
      const bitmap = await ca.createImageBitmapFromData(data.imageBinary);
      const scores=[];
      for (const {box,pair} of job.words) {
        const patch = crop(api,bitmap,box);
        if (patch.geometry && patch.geometry.asc>=2) {
          scores.push(await check(patch,pair));
          await check(patch,[pair[0],pair[0]]);
        } else {
          scores.push(null);
        }
        ca.closeDrawable(patch.canvas);
      }
      ca.closeDrawable(bitmap);
      pages.push({
        id:job.id, binary_sha256:sha(data.imageBinary), pairs:scores.length,
        checked:scores.filter(Boolean).length, scores_sha256:sha(JSON.stringify(scores)),
      });
      console.error(job.id, scores.length);
    }
    audits.push({queries_sha256:sha(inputs),pages});
  }
  console.log(JSON.stringify({english,audits},null,2));
} finally {
  await general.terminate();
}
