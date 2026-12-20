# OpenBMB Jev on small printed numbers

[Comparison protocol](PROTOCOL.md) · [OpenBMB's deployment guide](https://github.com/OpenBMB/MiniCPM-OCR/blob/f8f866102ccfc8b8f8bd5e38549a92624e0cd0dd/docs/llamacpp_deploy_jev_en.md) · [Original InkProof study](../STUDY.md)

This optional experiment runs a learned classifier on one source crop, one literal claim and its Tinos rendering. It makes no changes to InkProof. The classifier runs locally on the worker. There is no hosted inference API and no model download during ordinary InkProof runs or tests.

## Inputs and dependencies

| Input | Pin and scope |
| --- | --- |
| [OpenBMB MiniCPM-OCR-Jev GGUF](https://huggingface.co/openbmb/MiniCPM-OCR-Jev-gguf/tree/6bd2b4b932bbab92de97cea4cc6a754db96fc848) | Apache-2.0. The F16 classifier is 3,775,717,760 bytes and the required F16 vision projector is 671,372,416 bytes. This is the unquantized GGUF build. The original checkpoint is BF16. |
| [llama.cpp b13368](https://github.com/ggml-org/llama.cpp/releases/tag/b13368) | [MIT](https://github.com/ggml-org/llama.cpp/blob/7b923e60af99239b876f33c192b736623ab573cf/LICENSE). The official x64 Ubuntu CPU archive is 24,501,903 bytes. It contains the [decision-model implementation](https://github.com/ggml-org/llama.cpp/blob/7b923e60af99239b876f33c192b736623ab573cf/tools/server/server-decision.cpp). |
| [Three OpenBMB verification examples](https://github.com/OpenBMB/MiniCPM-OCR/tree/f8f866102ccfc8b8f8bd5e38549a92624e0cd0dd/scripts/minicpm-ocr-jev/examples) | Original PNGs, metadata and reference renders from the pinned source tree. Fetched only for the checks. The source images have their own provenance. |
| [Pillow 13.0.0](https://pypi.org/project/pillow/13.0.0/) | Linux x86-64 CPython 3.12 wheel in the worker lock. Local analysis also uses the [study's](../study/metrics.py) NumPy and SciPy. |
| Public fields | Original coordinates, source PNGs, controlled trial code and the PP-OCRv6 and Tesseract captures. Neither reader runs again here. The smoke sample comprises three FBI development fields plus two Birr pilot fields. |

Model files, server binaries and example images are not included in the repository. [The download manifest](assets.py) fixes the URLs, byte caps and SHA-256 digests. Each fresh worker fetches under 4.472 GB for these assets, separate from checkout and the Python wheel. Allow at least 5.5 GB of free disk after Python setup and use a 16 GB x86-64 Linux system. The model process binds to 127.0.0.1 on port 18499, runs four CPU threads, uses a single slot and has no external model service. CPU-only Linux is an experimental configuration beyond OpenBMB's documented GPU and Metal examples.

## Smoke check

Use a fresh directory from the repository root. The installer line below is specific to the Linux CPython 3.12 worker. The tests and projection commands run without a model.

```sh
J=benchmarks/jev
D=runs/jev
python -m pip install --only-binary=:all: --no-deps --require-hashes -r "$J/requirements-linux.txt"
python "$J/test_jev.py" -v
python "$J/project.py" smoke "$D/smoke.jsonl"
```

Only the first command below requests downloads. It verifies any files already present. A failed partial download is left as a .part file. Use a fresh destination after inspecting it. The scoring command verifies every asset again, unpacks the verified release in a private temporary directory, runs the three reference checks and emits ten scores. It stops the server on exit.

```sh
python "$J/assets.py" --download "$D/assets"
python "$J/score.py" smoke "$D/smoke.jsonl" "$D/assets" "$D/smoke"
python "$J/recover.py" smoke "$D/smoke.jsonl" "$D/smoke/notices.txt"
```

A healthy run has three class-1 scores within 0.02 of 0.00702, 0.96552 and 0.00116 respectively. These are the reference scores on the authors' three examples. Never substitute them for the measured values. A healthy smoke run is evidence of a working interface. It says little about accuracy on the study.

The [first public smoke run](https://github.com/nazeeh111/inkproof/actions/runs/50604212060) returned 0.00221, 0.96650 and 0.00097. The ten development scores took 56.585 seconds including shutdown, with a peak child-process RSS of 8,148.4 MiB on one Intel Xeon 6975P-C runner. The recorded 98.957 seconds for the scoring command include loading and probes but exclude downloads and setup. To check the [saved evidence](../results/jev/smoke/notices.txt) without a model, project the smoke sample and run the following commands.

```sh
python "$J/recover.py" smoke "$D/smoke.jsonl" benchmarks/results/jev/smoke/notices.txt --out "$D/recovered.jsonl"
cmp "$D/recovered.jsonl" benchmarks/results/jev/smoke/results.jsonl
```

## Larger runs and recovery

The [smoke workflow](../../.github/workflows/jev-smoke.yml) and [panel workflow](../../.github/workflows/jev.yml) are manual and limited to standard public-repository Ubuntu runners. GitHub [documents their capacity](https://docs.github.com/en/actions/reference/runners/github-hosted-runners) and [billing policy](https://docs.github.com/en/billing/concepts/product-billing/github-actions). The primary panel fits into six adjacent slices with start 0, count 234 and jobs 6. At most three run simultaneously. Each job independently downloads and verifies the same public assets. No scores are sent to an outside model provider. The workflows publish compact scores and runtime metadata in job annotations. Do not use them for private data.

For a local run, prepare the public projection once and use the same verified assets as the smoke test. Example for the first 234 fields follows. The final slice is clipped to the end of the catalog.

```sh
python "$J/project.py" primary "$D/primary.jsonl"
python "$J/score.py" primary "$D/primary.jsonl" "$D/assets" "$D/b0" \
  --start 0 --count 234 --seconds 6900
python "$J/recover.py" primary "$D/primary.jsonl" "$D/b0/notices.txt" --partial
```

For runs on several workers, keep the JEV1 messages from the score job annotations, once per block. Recovery accepts plain message lines or check-annotation JSON containing the messages. Keep the workflow run ID and commit alongside the messages. A message contains the zero-based start offset, exact score arrays, elapsed scoring time, probe measurements, worker metadata and digests of the code and projection. Canonical JSON is compressed with zlib, encoded with URL-safe Base64 and checked with SHA-256. These checks detect corruption and incompatible inputs. They cannot authenticate a submitted result. No access tokens are needed by the scoring process.

Use `--partial` to list uncovered half-open ranges before retrying an interrupted job. For a missing range [a, b), resume with start a, count b−a and one job, splitting ranges above 240 fields. Keep earlier blocks. Duplicate coordinates, changed code, failed checks and invalid probabilities stop recovery. Progress is emitted every 48 fields and on orderly early exit. A killed process may lose the unfinished block.

To export a complete panel or recalculate the comparison, use every notice file together. The example assumes one saved notice file per slice. Install the two analysis dependencies in the local analysis environment only.

```sh
python "$J/recover.py" primary "$D/primary.jsonl" "$D"/b*/notices.txt --out "$D/scores.jsonl"
python -m pip install numpy==2.5.5 scipy==1.18.1
python "$J/test_panel.py" -v
python "$J/analyze.py" "$D/primary.jsonl" "$D"/b*/notices.txt > "$D/summary.json"
```

The analysis joins labels only after checking completeness. A larger class-1 score favors a submitted reading, so it ranks candidate errors by decreasing negative score. Scores use the literal string, including any spaces. Closed choices and the natural disagreement analysis use strict preference, with ties counted as unresolved. The review comparison uses the original study's tie-aware average precision and publication-series sensitivity checks. The nominal 0.5 consistency cutoff is a separate descriptive operating point. There is no threshold selection on the test data.
