# Two independent transfer replays

[Fort William outcome](../results/boundary/) · [Atmosphere outcome](../results/decimal/) · [Linux comparison](transfer-comparison.json) · [Manual workflow](../../.github/workflows/transfer.yml)

## Check the recorded work without installing the engine

From the repository root, with Python 3.12 and its standard library, run

```sh
python -BS -m unittest benchmarks.reproduction.test_boundary benchmarks.reproduction.test_decimal
python -BS -m benchmarks.reproduction.boundary
python -BS -m benchmarks.reproduction.decimal
```

These separate implementations check membership, bindings and reported statistics. [Atmosphere checks](DECIMAL.md) include order, uncertainty and shortcut controls. The checkers cannot validate the underlying readings or reconstruct the original model inference from the ledgers alone. Use the following refit for that part, with the **recorded** reader outputs. [Capture instructions](../extractors/) cover running the OCR systems separately.

## Refit in a fresh directory

```sh
python -m pip install -e . -r benchmarks/engineering/requirements.txt scipy==1.18.1 opencv-python-headless==5.1.0.95
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
python -B -m benchmarks.reproduction.transfer boundary runs/transfer
python -B -m benchmarks.reproduction.transfer decimal runs/transfer
python -BS -m benchmarks.reproduction.boundary --images runs/transfer/sheets/images
python -BS -m benchmarks.reproduction.decimal --results runs/transfer/decimal
python -B -m benchmarks.reproduction.transfer_errors runs/transfer/sheets/images
```

The boundary checker in this sequence checks regenerated pixels against the committed results. The workflow additionally substitutes the regenerated ledger in a separate copy and checks that version too. The last command performs [diagnostics](transfer-errors.json) designed after opening, outside the research locks.

## What changed between machines

The primary replay first failed when Pillow encoded identical grayscale rasters as different PNG bytes. The [portable wrapper](bound_images.py) checks every decoded sample, geometry and label. Only then can it use the original encoding for a file hash bound to an OCR capture. It never substitutes a pixel or a prediction. [First successful fresh refit](transfer-linux.json) · [Direct comparison after both Mac runs finished](https://github.com/nazeeh111/inkproof/actions/runs/50602859045)

Both reruns used x86-64 Linux, Python 3.12 and one numerical thread. The reference machine was Apple silicon. The [second record](transfer-comparison.json) carries field hashes, inputs, CPU totals, counts of changed leaves and maximum differences. Among 10,860 Fort William review scores, 2,250 differed by at most 0.0000091. All remaining ledger content matched after parsing. Among 4,644 atmosphere scores, 368 differed by at most 0.0000031. Both populations reproduced every final call, suggestion, nominal winner and rejection reason. Absolute AP differences were under 2 × 10⁻¹⁶.

The atmosphere reconstruction was **not bitwise portable**. The maximum absolute difference in unadapted squared loss was 1,051 units. One unadapted lower and upper minimum-change count shifted by one. This matters to anyone citing a pixel budget. These counts apply to the actual frozen raster pair. Save the receipt with the original planes to check a field exactly. Re-rendering on another platform can yield a different certificate even if the reading is unchanged. The comparison script reports all such drift and fails on changed inputs or final decisions. It does not require exact equality of fitted losses or score floats.

All measurements exclude hosted services for recognition. The two independently written evaluators are additional checks within this project, without replication by another laboratory.
