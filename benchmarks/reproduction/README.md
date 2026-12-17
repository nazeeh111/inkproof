# Reproduce the numeric study

[Review findings](FINDINGS.md) · [Protocol](../PROTOCOL.md) · [Frozen study design](../STUDY.md) · [Input hashes](digests.json)

Use a checkout with the published results. Run these commands at the repository root with Python assertions enabled. The audit is offline after installation.

## Check the reported numbers

```sh
python -m pip install -e .
python -B -m benchmarks.reproduction.audit
python -B -m unittest benchmarks.reproduction.test_audit
```

[The independent evaluator](audit.py) uses the Python standard library and NumPy. It imports neither InkProof nor the study’s scoring code. It checks the frozen files, excluded annotations, page and field identities, captures, controlled claims, closed-pair order, native confidence values and calibration inputs. It recalculates both VFV scores from the stored similarities, retaining failed fits at the prescribed 0.5.

The audit compares every leaf in each `metrics.json` and every stored precision–recall point. It computes AP on complete tie groups. Fractional allocation applies to review workloads. For intervals it builds one histogram per cluster and scores the distinct cluster multiplicities among 4,000 paired draws, restoring their frequencies before taking percentiles. The strongest independent comparator is reselected within each draw. The augmented stack contains InkProof and is excluded from that comparison.

To inspect a single cohort, use its folder name. The JSON includes the expected number of errors found in the first tenth of the review queue.

```sh
python -B -m benchmarks.reproduction.audit primary --json
```

The [tests](test_audit.py) exercise in-memory record corruption, missing VFV scores, tied ranks, empty denominators, a changing best comparator, calibration bins and decision thresholds. A separate engineering check uses the local SDK to compare visually equivalent readings on five development fonts.

## Rerun inference

[The replay tool](replay.py) calls the original collection code with the released OCR captures and local SDK. It separately reconstructs and checks each verifier submission and closed pair. Each destination must be new. The commands run the held-out cohorts sequentially.

```sh
python -B -m benchmarks.reproduction.replay primary runs/replay-primary
python -B -m benchmarks.reproduction.replay receipts runs/replay-receipts
python -B -m benchmarks.reproduction.replay sheets runs/replay-sheets
```

For a smaller trial, use `development` with a fresh directory. To compare a previously completed run, append `--compare-only` to the matching command. A mismatch exits with an error. Check `decision_changes` separately from `changed_by_column`. Exact byte equality also covers score serialization. Timings and memory use can vary and are excluded from ledger equality. Instrumentation adds work, so use the original run for the throughput criterion.

The review used macOS arm64, CPython 3.12.13, NumPy 2.5.5, Pillow 13.0.0, SciPy 1.18.1, opencv-python-headless 5.1.0.95 and pypdfium2 5.13.0. For a closer match in a fresh Python 3.12 environment, use the following setup before replay.

```sh
python -m pip install -e . numpy==2.5.5 Pillow==13.0.0 scipy==1.18.1 opencv-python-headless==5.1.0.95 pypdfium2==5.13.0
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
```

The environment export uses POSIX shell syntax. Different native rendering libraries can affect strict equality. See [OCR adapters](../extractors/README.md) and [VFV](../vfv/README.md) for the separate external pipelines.


## Fort William replay

With a completed Fort William run under `benchmarks/results/boundary`, run from the InkProof checkout with Python 3.10 or later.

```sh
python -B -m unittest benchmarks.reproduction.test_boundary
python -B -m benchmarks.reproduction.boundary
```

The auditor uses the standard library. It reads the archived pressure photographs, screening records, original recognition logs, study lock and completed benchmark results. To compare with an existing recognition image directory too, append `--images path/to/images`. Add `--json` for every independently computed metric. Any discrepancy raises an error. Timings are checked for complete pass identities, field counts and finite nonnegative values.

The default replay decodes the source PNGs, recalculates Otsu masks, replays exclusions and seeded sampling, reconstructs all matched sheets and checks a fixed digest binding the original PNG hashes to the decoded sheet pixels. This avoids depending on a particular PNG compressor. The optional image comparison checks the actual 24 archived job files directly. Recognition log pins refer to the published files, which include run timings.

The replay checks saved statuses and guard transitions, then independently computes all reported count, ranking, target and paired resampling results. It cannot establish whether OCR or InkProof produced a particular saved output without rerunning inference. The first visual screening and external strings are read from the published TSV. The independent upstream source audit is in `benchmarks/pressure/`.
