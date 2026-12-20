# Point position from a supplied pair

This [exploratory comparison](PLAN.md) gives PP-OCRv6 small the correct
three digits and two possible point positions. It scores the four literal
strings in one forward pass per image. The public [CTC implementation](../ctc/)
supplies the model adapter and probability calculation. No model is downloaded.

## Reproduce

Start in the repository root with Python, NumPy, Pillow, OpenCV and ONNX
Runtime available. Set `MODELS` to a directory containing the pinned
`PP-OCRv6_rec_small.onnx` from the [model manifest](../extractors/fetch_models.py).
Set `STUDY` to the directory containing the matched `order.txt`,
`digits.jsonl` and `views/<id>.png`. Use only the projection with those
three inputs. The scoring code does not read the key or other predictions.

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1
python -m unittest -v benchmarks.ctc.test_ctc.CTCTests benchmarks.paired_ctc.test_score
D=runs/paired-ctc
mkdir -p "$D"
python -m benchmarks.paired_ctc.score "$STUDY" "$D/lock.json" --models "$MODELS"
```

The printed SHA-256 must match the pre-scoring commitment below. The lock
binds the scorer, plan, dependencies, verified model, ordered IDs, digit
skeletons and every ordered image digest. Its ordered query digest covers
the concatenation of canonical UTF-8 JSON lines with keys `digits`, `id`
and `sha256`, each with a final newline.

```sh
LOCK=5feebb899f9b2c28589505b31c127897cccd537e79eb81d19dd4dd61908ca4a4
python -m benchmarks.paired_ctc.score "$STUDY" "$D/lock.json" --models "$MODELS" \
  --expect "$LOCK" --run "$D/run"
python -m benchmarks.paired_ctc.score "$STUDY" "$D/lock.json" --models "$MODELS" \
  --expect "$LOCK" --verify "$D/run"
```

The scorer requires a fresh output directory. On interruption use
`--verify` first. Preserve any incomplete run and use a fresh directory if
a rerun is needed. Verification checks the complete ordered projection,
ledger checksum and decisions recomputed from stored log probabilities.
Independent inference requires a fresh `--run`. Floating-point output can
differ across environments.

## Read the output

Each line of `predictions.jsonl` records the query, two `log_ctc` pairs
and three `choice` values. Each pair is in position order 0 then 2. The
pooled choice sums probability mass across point styles at each position.
Only the locked ledger should be joined to the matched references.

`runtime.json` records the lock and ledger digests, environment and timing.
`compare_seconds` covers the shared model call and all three decisions on
all crops. `total_after_load_seconds` also includes image reads, aperture
checks and row serialization. Both exclude model loading, preflight,
file writes and post-run verification.
