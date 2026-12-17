"use strict";

// A deliberately small bridge to Tesseract's public API. The worker sees only
// PNG pixel buffers. There are no identifiers, labels or vocabulary hints.
const {readFileSync} = require("node:fs");
const {resolve, join} = require("node:path");
const {createInterface} = require("node:readline");

async function main() {
  const directory = resolve(process.argv[2]);
  const makeModule = require(join(directory, "tesseract-core-simd-lstm.js"));
  const tess = await makeModule({
    wasmBinary: readFileSync(join(directory, "tesseract-core-simd-lstm.wasm")),
    print: line => console.error(line),
  });
  tess.FS.writeFile("/eng.traineddata", readFileSync(join(directory, "eng.traineddata")));
  const api = new tess.TessBaseAPI();
  if (api.Init("/", "eng", 1) !== 0) throw Error("Tesseract failed to load eng.traineddata");
  const send = value => process.stdout.write(JSON.stringify(value) + "\n");
  send({version: api.Version(), node: process.version});
  try {
    const input = createInterface({input: process.stdin, crlfDelay: Infinity, terminal: false});
    for await (const line of input) {
      const {png, page} = JSON.parse(line);
      tess.FS.writeFile("/input", Buffer.from(png, "base64"));
      api.SetPageSegMode(page ? 3 : 7);
      if (api.SetImageFile(1, 0) !== 0) throw Error("Leptonica could not read PNG");
      api.SetSourceResolution(300);
      if (api.Recognize(null) !== 0) throw Error("Tesseract recognition failed");
      const raw = api.GetUTF8Text();
      const record = {text: raw.trim(), confidence: api.MeanTextConf() / 100};
      if (page) record.tsv = api.GetTSVText(0);
      send(record);
      api.Clear();
    }
  } finally {
    api.End();
    tess.destroy(api);
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
