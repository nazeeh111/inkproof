# Two numbers, one crop

This **exploratory forced-choice comparison** gives PP-OCRv6 small the same
two literal strings as the frozen InkProof comparison. It scores each
candidate against the complete CTC output distribution. A second variant
subtracts that candidate's score on a clean Tinos rendering. The
[preregistration](PREREGISTRATION.md) explains the hypothesis, design and
limitations, including the differences from LOCUS.

The original task asks whether a single claim is trustworthy. Here we hand
each system the correct answer and one generated rival in pseudorandom
order. These results apply only to that easier question. InkProof uses
unlabeled page context in its frozen fit. PP sees individual crops.

## Run locally

Start at the repository root with Python, Pillow, NumPy, OpenCV and ONNX
Runtime. The development check used Python 3.13.2, Pillow 12.3.0 with
FreeType 2.14.3, NumPy 2.5.2, OpenCV 5.1.0 and ONNX Runtime 1.29.0 on
Apple silicon. The bundled Tinos file and extractor code are checked
against [the study freeze](../freeze.json). Set `MODELS` to a directory
containing `PP-OCRv6_rec_small.onnx` from the
[extractor manifest](../extractors/fetch_models.py). No model download
occurs in these commands. A missing or changed model stops the run.

Run the small tests and first six development fields in fresh directories.

```sh
python -m unittest -v benchmarks.ctc.test_ctc
MODELS=runs/models
D=runs/ctc-development
python -m benchmarks.ctc.project benchmarks/corpus/dev.jsonl "$D/query" --smoke
python -m benchmarks.ctc.score "$D/query" "$D/score" --models "$MODELS"
python -m benchmarks.ctc.analyze benchmarks/corpus/dev.jsonl "$D/query" "$D/score" \
  benchmarks/results/development --smoke > "$D/summary.json"
```

For the full exploratory comparison, use a separate directory and the
original primary ledger. Keep the resulting JSON summary and runtime file
alongside the scores.

```sh
D=runs/ctc-primary
python -m benchmarks.ctc.project benchmarks/corpus/pages.jsonl "$D/query"
python -m benchmarks.ctc.score "$D/query" "$D/score" --models "$MODELS"
python -m benchmarks.ctc.analyze benchmarks/corpus/pages.jsonl "$D/query" "$D/score" \
  benchmarks/results/primary --primary > "$D/summary.json"
```

If interrupted, rerun only the scoring command with `--resume`, then
analyze. Each complete page has a checksum bound to the query, model,
renderer, environment and scoring code. The scorer verifies the page
before reusing it and restores its per-string render scores. A partial
page runs again. Use a new directory if the configuration changes.

## What to inspect

- `query/queries.jsonl` lists page and field IDs, relative PNG paths, image
  digests, fixed half-open boxes and two candidates per box. The projection
  copies source PNGs under digest filenames. The scorer rejects extra
  fields, including labels, submitted claims and prior predictions. Only
  the crop and two strings reach the comparison function. The published
  assignment rule is deterministic, so the interface is an audit boundary,
  not a cryptographic way to hide the answer.
- `score/scores.jsonl` gives the two crop log likelihoods, two clean log
  likelihoods, decisions and any unavailability reason, in query order.
  `"-inf"` encodes a zero probability. A null score pair indicates an
  unavailable input. The scorer taps the existing extractor's ONNX output,
  discards the greedy read and preserves all frame probabilities. Floating
  point checks allow an absolute rounding tolerance of 0.0002 on frame
  sums and on tiny positive log probabilities. No score is clipped.
- `score/runtime.json` binds the inputs, code, font, model and score ledger.
  Analysis checks those digests, rebuilds the projected queries and checks
  the original study's `fields.jsonl` against its `runtime.json`. It checks
  original and foil spellings, order, box and IDs before counting. The
  comparator is the stored `closed_strict` preference, including nominal
  preferences on abstentions. `other_misses` counts its non-tie misses.
- `summary.json` gives fractions. For `inkproof_minus_raw`, `left_only`
  counts fields correct only for InkProof, and `right_only` counts fields
  correct only for raw CTC. Their difference divided by all fields is the
  paired accuracy difference. Multiply by 100 for percentage points.
  Ties and unavailable comparisons contribute zero correct. The full
  analysis also reports paired bootstrap intervals, each series and the
  result after removing each series in turn.

## Verification and deviations

The development check covered six fixed crops and twelve clean renderings.
Repeating the scoring command with `--resume` verified the saved page and
reproduced identical score and runtime files. The independent toy oracle
enumerates every alignment through five frames for two labels plus blank.
Tests also cover underflow, unsupported inputs, annotation leakage, altered
checkpoints, pairing and cluster resampling. The six fields check wiring only.

No change to the scoring rule or sample followed the development check.
Record any subsequent departure, its timing and its effect with the full
result. The original study predates this supplement.
