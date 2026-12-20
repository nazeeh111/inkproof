# Reproduce the visual pair comparison

Run commands from the InkProof repository root. The analysis needs the
checked-out benchmark images and ledgers, Python, NumPy and Pillow.
It reuses the [CTC projection](../ctc/project.py) and
[study ledger join](../ctc/analyze.py). It reads the published raw CTC
scores, so redoing the analysis requires no recognition model.

~~~sh
python -m unittest -v benchmarks.scribe.test_scribe
python -m benchmarks.scribe.analyze primary benchmarks/scribe/records/primary
python -m benchmarks.scribe.analyze cases benchmarks/scribe/records/cases
python -m benchmarks.scribe.analyze relay benchmarks/scribe/records/relay
~~~

The checks recompute the query order, validate the frozen study and CTC
ledgers, replay the decisions and compare the results to the archived
tables. They check the independent entry point's per-page digests
against every recorded default score pair. Regenerating the rasters and
scores requires the external files below.

## Optional local rerun

Recorded on Apple silicon, macOS, Node 24.14.0, Python 3.12.13, NumPy
2.5.5 and Pillow 13.0.0. The following downloads use public GitHub files.
Use a fresh work directory. Keep the extracted upstream files, images,
weights, worker cache and native library out of the release.

~~~sh
D=runs/scribe
S=benchmarks/scribe
mkdir -p "$D/models" "$D/lang"
REV=f231536f1b83502b7665f6cd91c353de9ba2f359
TAG=v0.1.97-scribe.9
NATIVE=skia.darwin-arm64.node
curl -fLsS "https://codeload.github.com/scribeocr/scribe.js/tar.gz/$REV" -o "$D/scribe.tar.gz"
curl -fLsS "https://codeload.github.com/scribe-js/canvas/tar.gz/refs/tags/$TAG" -o "$D/canvas.tar.gz"
curl -fLsS "https://github.com/scribe-js/canvas/releases/download/$TAG/$NATIVE" -o "$D/$NATIVE"
curl -fLsS https://raw.githubusercontent.com/tesseract-ocr/tessdata_best/e12c65a915945e4c28e237a9b52bc4a8f39a0cec/eng.traineddata -o "$D/models/eng.traineddata"
curl -fLsS https://raw.githubusercontent.com/scribe-js/test-lang-data/6a89daecfc3ea83e3749cbeaba11e89b7624fdd1/eng.traineddata.gz -o "$D/lang/eng.traineddata.gz"
python -m benchmarks.scribe.prepare "$D/scribe.tar.gz" "$D/canvas.tar.gz" "$D/$NATIVE" "$D/upstream"
~~~

The [pin file](pins.json) records the archive hashes, aggregate source and
font hashes, primary English model and individual native asset hashes.
Choose the matching native filename there on other platforms. Only
Darwin arm64 was run for these results. Native text rasterization may
vary by build. If the archive or an asset changes, the check stops.
The preparer extracts the required unmodified files into a new directory
without running a package install script.

The [Scribe.js snapshot](https://github.com/scribeocr/scribe.js/tree/f231536f1b83502b7665f6cd91c353de9ba2f359)
declares version 0.19.5 and
[depends on the Scribe canvas fork](https://github.com/scribeocr/scribe.js/blob/f231536f1b83502b7665f6cd91c353de9ba2f359/package.json#L59-L62).
The canvas loader comes from the
[Git tag](https://github.com/scribe-js/canvas/tree/0372a4af68c6fe4f0e872a0dd7874b7c436bc562)
and the binary from the
[matching release](https://github.com/scribe-js/canvas/releases/tag/v0.1.97-scribe.9).
That tag's package metadata still says `@napi-rs/canvas` 0.1.99.
The preparer places the loader and native asset together under
`@scribe.js/canvas`. The adapter checks the exact loaded binary.
No equivalence to an npm tarball is assumed.

## Queries and local scoring

These commands run offline. The two English files initialize the
worker paths. Neither worker performs text recognition in this test.
The adapter test exercises six development fields in both candidate
orders before the full comparison.

~~~sh
python -m benchmarks.ctc.project benchmarks/corpus/dev.jsonl "$D/dev-query" --smoke
node "$S/test_adapter.mjs" "$D/upstream" "$D/models" "$D/dev-query"
python -m benchmarks.ctc.project benchmarks/corpus/pages.jsonl "$D/primary-query"
python -m benchmarks.scribe.cases "$D/cases-query"
python -m benchmarks.scribe.cases "$D/relay-query" --relay

for k in dev cases primary
do
  node "$S/score.mjs" "$D/upstream" "$D/models" "$D/$k-query" "$D/$k"
done
node "$S/score.mjs" "$D/upstream" "$D/models" "$D/relay-query" "$D/relay" --thresholds
node "$S/cross.mjs" "$D/upstream" "$D/models" "$D/relay-query" > "$D/relay/crossed.json"

node "$S/audit.mjs" "$D/upstream" "$D/models" "$D/lang" "$D/cache" \
  "$D/dev-query" "$D/relay-query" "$D/cases-query" "$D/primary-query" > "$D/audit.json"

for k in primary cases relay
do
  python -m benchmarks.scribe.analyze "$k" "$D/$k" > "$D/$k/metrics.json"
  cmp "$S/records/$k/metrics.json" "$D/$k/metrics.json"
done
cmp "$S/records/relay/crossed.json" "$D/relay/crossed.json"
cmp "$S/records/audit.json" "$D/audit.json"
for k in dev primary cases relay
do
  cmp "$S/records/$k/scores.jsonl" "$D/$k/scores.jsonl"
done
~~~

The scorer requires a new output directory. A completed run has
`scores.jsonl` and `runtime.json`. If interrupted, check the files before
repeating an incomplete run in a fresh directory. The official worker
in the independent check writes its language cache to the new
`$D/cache` directory. Do not reuse an old cache.

## Output format

* Each line of `scores.jsonl` binds one page to its canonical query
  and full binary PNG. Each field stores a digest of row-major binary
  luminances from the original rectangle. The relative `geometry`
  is the measured ink box, baseline and ascender height in pixels.
* `nominal` holds the raw error pairs at that geometry for all eight
  regular faces in the order listed in `runtime.json`. Lower wins.
  `width` uses the untrimmed horizontal span with Nimbus Roman.
  `best` gives each candidate's minimum error, zero-based font index,
  baseline offset and ascender-height offset. The complete registration
  sweep is bound by `grid_sha256`, the SHA-256 of the UTF-8 JavaScript
  JSON serialization of the error pairs in font, baseline, height order.
  Both offsets run through 0, −1, +1. Only the nominal pairs and the
  winning settings and errors are stored. Rerun to check the whole grid.
* `audit.json` binds the full binary images and the default conflict
  scores obtained from the general worker and the one-to-one combination
  branch. It also counts the fields checked on identical readings.
  `crossed.json` holds the relay experiment with fixed geometry.
* The runtime file records query, scorer, dependency-pin and result
  digests. Checksums identify bytes and aid replay. They cannot establish
  that a reference label is correct.
