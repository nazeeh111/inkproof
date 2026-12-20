// SPDX-License-Identifier: Apache-2.0
// Translate boxed, unordered alternatives to inputs for upstream Scribe.js.
// The comparison function, font metrics and rasterizer are external.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync, readdirSync} from 'node:fs';
import {createRequire} from 'node:module';
import {join, resolve} from 'node:path';
import {pathToFileURL} from 'node:url';

export const sha = data => createHash('sha256').update(data).digest('hex');
export const pins = JSON.parse(readFileSync(new URL('./pins.json', import.meta.url)));
export const fonts = ['NimbusRoman', 'NimbusSans', 'Century', 'Garamond',
  'Palatino', 'Carlito', 'Gothic', 'NimbusMono'];

function aggregate(root, names) {
  return sha(names.sort().map(name => name + ' ' + sha(readFileSync(join(root, name))) + '\n').join(''));
}

export async function load(root, models) {
  // Only use the published local assets. Catch a missing native binary before
  // the loader could fall back to another installation.
  const assets = ['package.json'];
  for (const folder of ['js', 'tess', 'fonts', 'lib']) {
    for (const item of readdirSync(join(root, folder), {recursive: true, withFileTypes: true})) {
      assert(!item.isSymbolicLink());
      if (item.isFile()) {
        assets.push(join(item.parentPath, item.name).slice(resolve(root).length + 1).replaceAll('\\','/'));
      }
    }
  }
  assert.equal(aggregate(root, assets), pins.scribe_tree);
  const folder = join(root, 'node_modules/@scribe.js/canvas');
  assert.equal(aggregate(folder, pins.canvas_files), pins.canvas_tree);
  const binaries = readdirSync(folder).filter(name => name.endsWith('.node'));
  assert.equal(binaries.length, 1);
  const binary = binaries[0];
  assert.equal(sha(readFileSync(join(folder, binary))), pins.assets[binary]);
  assert.equal(sha(readFileSync(join(models,'eng.traineddata'))), pins.english);
  const moduleAt = path => import(pathToFileURL(join(root, path)));
  process.env.DISABLE_SYSTEM_FONTS_LOAD = '1';
  const {ca} = await moduleAt('js/canvasAdapter.js');
  const {FontCont, loadFontsFromSource} = await moduleAt('js/containers/fontContainer.js');
  const {OcrPage, OcrLine, OcrWord, default: ocr} = await moduleAt('js/objects/ocrObjects.js');
  const {evalWords} = await moduleAt('js/worker/compareOCRModule.js');
  const {TessWorker} = await moduleAt('tess/TessWorker.js');
  const native = await ca.getCanvasNode();
  const modules = createRequire(import.meta.url).cache;
  assert(Object.hasOwn(modules, resolve(folder, binary)), 'Expected local native canvas');
  const src = {};
  for (const family of fonts) {
    const name = family === 'Gothic' ? 'URWGothicBook' : family;
    const data = readFileSync(join(root, 'fonts/all', name + '-Regular.woff'));
    src[family] = {normal: Uint8Array.from(data).buffer};
  }
  FontCont.raw = await loadFontsFromSource(src);
  for (const family of fonts) {
    assert.equal(FontCont.raw[family].normal.family, family);
    assert(native.GlobalFonts.families.some(f => f.family === family), 'Font unavailable');
  }
  const worker = await TessWorker.create('eng', TessWorker.OEM.LSTM_ONLY, {
    langPath: resolve(models), cacheMethod: 'none', gzip: false,
  });
  return {ca, worker, FontCont, OcrPage, OcrLine, OcrWord, ocr, evalWords, binary};
}

function exact(obj, keys) {
  assert.deepEqual(Object.keys(obj).sort(), keys.sort(), 'Expected a query-only record');
}

export function validate(page) {
  exact(page, ['id', 'image', 'sha256', 'words']);
  assert(typeof page.id === 'string' && page.id);
  assert.match(page.sha256, /^[a-f0-9]{64}$/);
  assert.equal(page.image, 'images/' + page.sha256 + '.png');
  assert(Array.isArray(page.words) && page.words.length);
  const ids = new Set();
  for (const word of page.words) {
    exact(word, ['id','box','pair']);
    assert(typeof word.id === 'string' && word.id && !ids.has(word.id));
    ids.add(word.id);
    const b = word.box;
    assert(Array.isArray(b) && b.length === 4 && b.every(Number.isSafeInteger));
    assert(b[0] >= 0 && b[1] >= 0 && b[2] > b[0] && b[3] > b[1]);
    assert(Array.isArray(word.pair) && word.pair.length === 2 && word.pair[0] !== word.pair[1]);
    for (const s of word.pair) {
      // The extra characters occur only in separately supplied OCR discrepancies.
      assert.match(s, /^[0-9.,·°" +−-]+$/u);
      assert.match(s, /[0-9]/);
    }
  }
}

function median(values) {
  values.sort((a,b) => a-b);
  const m = values.length >> 1;
  return Math.round((values[m] + values[(values.length-1) >> 1]) / 2);
}

// Upstream expects OCR ink bounds, an ascender height and a baseline.
// Keep all ink horizontally, including detached punctuation. Infer vertical
// metrics only from tall connected components, without seeing either string.
export function geometry(pixels, w, h) {
  assert.equal(pixels.length, w*h);
  const todo = Uint8Array.from(pixels, x => x === 0 ? 1 : 0);
  const heights = [];
  let left=w, top=h, right=0, bottom=0;
  for (let i=0; i<todo.length; ++i) {
    if (!todo[i]) continue;
    const stack = [i];
    todo[i]=0;
    let lo=h, hi=0;
    while (stack.length) {
      const idx=stack.pop(), x=idx%w, y=Math.floor(idx/w);
      left=Math.min(left,x);
      right=Math.max(right,x+1);
      lo=Math.min(lo,y);
      hi=Math.max(hi,y+1);
      for (let ny=Math.max(y-1,0); ny<=Math.min(y+1,h-1); ++ny) {
        for (let nx=Math.max(x-1,0); nx<=Math.min(x+1,w-1); ++nx) {
          const next=ny*w+nx;
          if (todo[next]) {
            todo[next]=0;
            stack.push(next);
          }
        }
      }
    }
    top=Math.min(top,lo);
    bottom=Math.max(bottom,hi);
    heights.push([hi-lo,hi]);
  }
  if (!heights.length) return null;
  const tallest = Math.max(...heights.map(c => c[0]));
  const tall = heights.filter(c => c[0]*3 >= tallest*2);
  const asc = median(tall.map(c => c[0]));
  const baseline = median(tall.map(c => c[1]));
  return {ink:[left,top,right,bottom], asc, baseline};
}

export async function makeBinary(api, bytes) {
  const {data} = await api.worker.recognize(bytes, {rotateRadians:0, upscale:false},
    {imageBinary:true, debug:true, text:false, hocr:false, tsv:false, blocks:false});
  assert.equal(data.confidence, null);
  assert.equal(data.text, null);
  assert.equal(data.blocks, null);
  return {bytes: data.imageBinary, version:data.version};
}

// No nonwhite sample outside the supplied half-open box may ever be seen by evalWords.
export function crop(api, bitmap, box, threshold=null) {
  const [x,y,r,b]=box, w=r-x, h=b-y;
  assert(r<=bitmap.width && b<=bitmap.height);
  const pad=3*h+4;
  const canvas=api.ca.makeCanvas(w+2*pad, h+2*pad);
  const ctx=canvas.getContext('2d');
  ctx.fillStyle='white';
  ctx.fillRect(0,0,canvas.width,canvas.height);
  ctx.drawImage(bitmap,x,y,w,h,pad,pad,w,h);
  const patch=ctx.getImageData(pad,pad,w,h);
  const pixels=new Uint8Array(w*h);
  for (let i=0; i<pixels.length; ++i) {
    const offset=4*i, g=patch.data[offset];
    assert(g===patch.data[offset+1] && g===patch.data[offset+2] && patch.data[offset+3]===255);
    const v=threshold===null ? g : g < threshold ? 0 : 255;
    assert(v===0 || v===255);
    pixels[i]=v;
    if (threshold!==null) patch.data.fill(v,offset,offset+3);
  }
  if (threshold!==null) ctx.putImageData(patch,pad,pad);
  return {canvas, pad, pixels, geometry:geometry(pixels,w,h)};
}

export async function compare(api, patch, pair, font, dy=0, dh=0, fullWidth=false) {
  const {OcrPage,OcrLine,OcrWord,FontCont,ocr,evalWords}=api;
  const {geometry:g,canvas,pad}=patch;
  const page=new OcrPage(0,{width:canvas.width, height:canvas.height});
  const bbox={
    left:fullWidth ? pad : pad+g.ink[0], right:fullWidth ? canvas.width-pad : pad+g.ink[2],
    top:pad+g.ink[1], bottom:pad+g.ink[3],
  };
  const line=new OcrLine(page,bbox,[0,pad+g.baseline+dy-bbox.bottom],g.asc+dh);
  page.lines.push(line);
  const a=new OcrWord(line,'a',pair[0],bbox);
  if (font!==fonts[0]) a.style.font=font;
  line.words.push(a);
  assert.equal(FontCont.getWordFont(a).family,font);
  const b=ocr.cloneWord(a);
  b.text=pair[1];
  const {metricA,metricB}=await evalWords({wordsA:[a],wordsB:[b],binaryImage:canvas,angle:0});
  const values=[metricA,metricB];
  assert(values.every(v => Number.isFinite(v) && v>=0 && v<=1));
  return values;
}

export async function scorePatch(api, patch, pair) {
  const metadata={binary:sha(patch.pixels), geometry:patch.geometry};
  const g=patch.geometry;
  if (!g || g.asc<2) return {...metadata, reason:'no measurable ink'};
  const nominal=[], best=[null,null], grid=[];
  const width=await compare(api,patch,pair,fonts[0],0,0,true);
  for (const [i,font] of fonts.entries()) {
    const face=api.FontCont.raw[font].normal.opentype;
    for (const c of pair.join('')) assert(face.charToGlyphIndex(c), 'Unsupported glyph '+c);
    for (const dy of [0,-1,1]) {
      for (const dh of [0,-1,1]) {
        const scores=await compare(api,patch,pair,font,dy,dh);
        if (!dy && !dh) nominal.push(scores);
        grid.push(scores);
        for (let k=0; k<2; ++k) {
          if (best[k]===null || scores[k]<best[k][0]) best[k]=[scores[k],i,dy,dh];
        }
      }
    }
  }
  return {...metadata, width, nominal, best, grid_sha256:sha(JSON.stringify(grid))};
}
