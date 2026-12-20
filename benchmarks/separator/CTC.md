# Conditional separator CTC

Run the adapter in a writable working directory with the pinned PP-OCRv6
small model from `benchmarks/extractors/fetch_models.py`. It verifies the
model digest locally. Python needs NumPy, Pillow, OpenCV and ONNX Runtime.

```sh
export VECLIB_MAXIMUM_THREADS=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python -B ctc.py --models "$MODELS" --inputs "$CATALOG" --out "$OUT"
```

The catalog accepts exactly one nonempty string `id`, one relative crop
path `image`, and an integer `n_digits` from 2 through 6 per JSON line.
Use unique IDs. Every crop must resolve inside the catalog directory.
The destination directory must exist and allow hard links. The adapter
publishes one complete JSONL file in input order and refuses to overwrite
an existing result. Native runtime libraries can create auxiliary files
in the current directory or home directory. Use isolated paths for them
when preserving a sealed source tree.

## What the results mean

Each `log_mass` array holds natural log probabilities of complete CTC
paths grouped by separator position. Index 0 means no separator. Index
k means exactly one comma, period or U+00B7 after the kth digit. A null
entry represents zero mass. All accepted strings have exactly the supplied
number of ASCII digits, including any leading zeroes.

The strict winner is `slot`. It is null if tied or if all paths fail.
`top_mass` and `entropy` in nats describe the distribution conditional
on the allowed grammar. Both are null when no allowed path has positive
mass. This conditional top mass alone cannot establish correctness.
The unconstrained `greedy` reading and its scores are diagnostics from
the same inference and never affect the slot decision.

The forward algorithm shares digit prefixes and branches once at each
legal separator position. It tracks the previous frame token at each
grammar node. Repeating a nonblank token stays at its node. A blank
permits a later identical token to advance. This covers all frames,
including right padding, with at most 27 nodes and 14 token columns.
The float64 pass computes sums in log space. If the two highest logs are
close, a second pass scales each frame to integers using the exact binary
values of its probabilities. Only equal reported maxima cause a tie.

## Development verification

From this folder, set `REPO` to the InkProof repository, `MODELS` to
the pinned model directory, and `D` to a fresh directory name.

```sh
python -B -m unittest -v test_ctc
python -B smoke_dev.py prepare --repo "$REPO" --work "$D"
python -B ctc.py --models "$MODELS" --inputs "$D/catalog.jsonl" --out "$D/output.jsonl"
python -B smoke_dev.py check --repo "$REPO" --models "$MODELS" --work "$D"
```

The oracle explicitly collapses 399,400 toy alignments and independently
checks both arithmetic methods. The smoke check uses five pinned public
NICS development crops. It checks the native greedy output against saved
extractor captures and the two-digit result against all 400 permitted
literal strings using the original CTC scorer. See `dev-final/smoke.json`
for the verification receipt. These are implementation checks only.
