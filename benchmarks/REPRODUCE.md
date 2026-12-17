# Reproduce the frozen study

Use the repository root and a fresh output directory for each command. No submitted document, model weight or API credential is needed to recheck the published results. Once the Python dependencies are installed, the standard experiment runs offline. All commands below use the original verifier profile and the supplied, screened field positions.

## Fast path

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
python -m pytest
python -m benchmarks.reproduce runs/tables --metrics-only
python -m benchmarks.reproduce runs/replay
```

The first experiment recomputes the calibration diagnostics, clustered intervals, family summaries and saved precision–recall curves from scored rows, checking the stored figures to a numerical tolerance of 1e-10. The second reruns the verifier, both OCR submission tracks, single-render comparisons, ablations, closed-choice comparisons and statistics from the images, coordinates and saved recognizer and VFV outputs. It writes a new `replay.json` reporting any changed columns and the IDs of changed decisions. Select just the primary cohort with `--cohort primary`. Use `--strict` to make any change in a discrete decision exit with status 2.

The runner first checks [219 frozen inputs](freeze.json) and the [output digests](results/SHA256SUMS). The original execution used CPython 3.12.13 on macOS arm64, NumPy 2.5.5, SciPy 1.18.1, OpenCV headless 5.1.0.95, Pillow 13.0.0 and FreeType 2.14.3 without RAQM. It requested one thread for OpenCV and each common BLAS backend. Exact bits can differ on a different image backend or machine. Report any changes. Do not replace the original ledger with your own run. See the [separate reproduction](reproduction/README.md).

The collected field data describe the image verifier as frozen at [9dfbe43](https://github.com/nazeeh111/inkproof/tree/9dfbe4354949a7bd03cd80b0210fdd2bb0e195f1). The scoring code imports the public `verify` entry point. Supplemental diagnostics use other commands. To refit the development-only calibration, use this command and compare to [calibration.json](calibration.json).

```sh
python -m benchmarks.study.analyze --train benchmarks/results/development benchmarks/results/generated-dev --calibration runs/fitted.json
```

## From original recognizers

The [extractor documentation](extractors/README.md) and [VFV adapter](vfv/README.md) explain external releases, pinned files, deviations and licenses. The commands below require network access for initial downloads, Node.js with WebAssembly SIMD and ONNX Runtime. After setup they operate on local files.

```sh
python -m pip install onnxruntime
python benchmarks/extractors/fetch_models.py runs/models
python benchmarks/vfv/download.py runs/vfv
python -m benchmarks.study.prepare benchmarks/corpus/pages.jsonl runs/primary-input
D=runs/primary-input
R=runs/new-scores
mkdir -p "$R"
python benchmarks/extractors/recognize.py ppocr runs/models "$D/coordinates.jsonl" > "$R/ppocr.jsonl"
python benchmarks/extractors/recognize.py tesseract runs/models "$D/coordinates.jsonl" > "$R/tesseract.jsonl"
python benchmarks/vfv/run.py runs/vfv "$D/claims.jsonl" > "$R/vfv.jsonl"
python -m benchmarks.study.run benchmarks/corpus/pages.jsonl "$R/ppocr.jsonl" "$R/tesseract.jsonl" "$R"
python -m benchmarks.study.analyze --calibration benchmarks/calibration.json --primary "$R"
```

The two OCR programs receive no transcription labels. VFV gets the submitted string but no reference. The projected image paths are relative to the input directory. Compare words, coordinates, scores and digests rather than raw capture-file bytes, since captures also record timing.

Use `benchmarks/receipts/pages.jsonl` and `benchmarks/sheets/test/pages.jsonl` as catalogs for the supplementary cohorts, each with fresh directories. Skip VFV on those tracks and pass the results through `--additional` instead of `--primary`. The default recognizer environment for the original data is detailed in [the adapter notes](extractors/README.md). PP and Tesseract used different Python runtimes. Cross-platform regeneration can change OCR.

## Supplemental experiments

```sh
python -m benchmarks.study.prepare benchmarks/corpus/pages.jsonl runs/regions-input
python -m benchmarks.windows run runs/regions-input runs/regions.jsonl
python -m benchmarks.windows analyze runs/regions.jsonl runs/regions-summary.json
python benchmarks/disagreements.py runs/shuffled
```

The [window runner](windows.py) compares detailed records with the original ledger before summarizing outcomes. A changed numerical platform can fail that check, in which case use `--reference runs/replay/primary` to pair it with your fresh records and document the deviation. [The second visual check](results/reading-check/README.md) gives the reading procedure. The [separate CTC comparison](ctc/README.md) has its own projections and scoring script.

The [document-selection notes](corpus/README.md), [receipt release](receipts/README.md) and [generated sheets](sheets/README.md) describe source provenance and regeneration. Use the distributed PNGs for exact pixels. Honor the attribution and redistribution terms of each source.
