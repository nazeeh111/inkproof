# External visual comparison with VFV

What happens when a verifier runs on the same two crops? We use Martin Engqvist’s [OCR Visual Fidelity Verification](https://github.com/mengqvist/ocr_visual_fidelity_verification/tree/df7f404630f8dc68855c4e5285a873ddca7cb4d5), pinned at `df7f404`. The unit is an existing word box plus one claimed string. The output is a continuous discrepancy score. A higher value puts the field earlier in the review queue.

## A case the comparison cannot distinguish

The [relay worksheet](../extractors/README.md) is a deliberately selected synthetic example. A3 has a faint decimal and B1 is an integer. The two extractors each read both entries as `147`.

| Region | Supplied text | Viewer anomaly | Export anomaly |
| --- | ---: | ---: | ---: |
| A3 | 147 | 0.191347 | 0.098075 |
| B1 | 147 | 0.191347 | 0.098075 |
| A3 with a separately supplied rival | .147 | 0.333939 | 0.147328 |

The first two claims tie for positions 20–21 of 24 ranked by viewer anomaly. The 46 changed grayscale pixels in A3 all have luminance at least 181. VFV’s [threshold of 127](https://github.com/mengqvist/ocr_visual_fidelity_verification/blob/df7f404630f8dc68855c4e5285a873ddca7cb4d5/vfv/algorithms.py#L54-L70) erases every distinction before any quality score is computed. Turning off speck removal alone cannot restore them. The rival row measures a second fit on the same A3 pixels. It receives a worse score. This is a mechanism check on the chosen example, with no inference about general accuracy.

Inspect [all 24 captures](relay.jsonl) or [the cross-check probes](probes.json). With Pillow installed, this offline check reproduces the threshold comparison and checks both aggregation formulas against the recorded components. Commands here run from the repository root.

```sh
python benchmarks/vfv/audit.py benchmarks/extractors/relay
```

Could a different threshold rescue the signal? A second check varies just the binary threshold, keeping the publisher’s [speck filter](https://github.com/mengqvist/ocr_visual_fidelity_verification/blob/df7f404630f8dc68855c4e5285a873ddca7cb4d5/vfv/algorithms.py#L183-L215). Of 256 integer thresholds, only 247, 248 and 249 produced unequal cleaned crops. They preserved 37, 6 and 1 differing pixels respectively. A difference by itself does not establish that the reader can recover the decimal. This sensitivity check never enters the ranking.

## What ran

- We bypass the [PDF and Azure JSON adapters](https://github.com/mengqvist/ocr_visual_fidelity_verification/blob/df7f404630f8dc68855c4e5285a873ddca7cb4d5/vfv/parsers.py#L636-L687). Every method receives the same grayscale PNG pixels and half-open box. We replicate each grayscale channel three times to provide the RGB crop expected by VFV. No enlargement, padding, OCR confidence, reference or candidate list enters the scorer.
- We replace the [nine typewriter font paths](https://github.com/mengqvist/ocr_visual_fidelity_verification/blob/df7f404630f8dc68855c4e5285a873ddca7cb4d5/config/typefaces.json) with the seven [open-licensed reconstruction fonts](../../docs/fonts.md) available to InkProof. The upstream fonts are neither downloaded nor redistributed. Their individual reuse terms have not been established. This controls the available font bank while changing the upstream configuration.
- In `reference` mode the [WordPairProcessor](https://github.com/mengqvist/ocr_visual_fidelity_verification/blob/df7f404630f8dc68855c4e5285a873ddca7cb4d5/vfv/words.py#L310-L442) and [similarities](https://github.com/mengqvist/ocr_visual_fidelity_verification/blob/df7f404630f8dc68855c4e5285a873ddca7cb4d5/vfv/algorithms.py#L544-L569) run from the publisher’s source. Four SHA-256 pins cover both scoring files, the viewer and its [MIT license](https://github.com/mengqvist/ocr_visual_fidelity_verification/blob/df7f404630f8dc68855c4e5285a873ddca7cb4d5/LICENSE). The loader executes only the hash-checked algorithms module and the four class definitions used for the word path, avoiding unrelated setup, configuration files, PDF bindings and plotting dependencies. The upstream code is copyright Martin Engqvist, 2025. Its [MIT notice](LICENSE-VFV) accompanies this adapter. VFV needs no learned weights.
- We use [the document processor’s defaults](https://github.com/mengqvist/ocr_visual_fidelity_verification/blob/df7f404630f8dc68855c4e5285a873ddca7cb4d5/vfv/words.py#L654-L669), including Sobel, denoising and an independent grid search for each supplied string. Speck removal drops components below 30 pixels. The font-size grid and that fixed area threshold depend on crop resolution. An original PDF can be rendered at a different scale by the publisher’s pipeline. This comparison evaluates the published word method on common raster inputs. It cannot measure end-to-end VFV performance on native PDFs.
- Grid selection uses the five-way mean. `anomaly` is one minus the [viewer’s mean of Chamfer and Jaccard similarities](https://github.com/mengqvist/ocr_visual_fidelity_verification/blob/df7f404630f8dc68855c4e5285a873ddca7cb4d5/vfv/viewer.py#L251-L253). `export_anomaly` is one minus the [JSON export’s mean](https://github.com/mengqvist/ocr_visual_fidelity_verification/blob/df7f404630f8dc68855c4e5285a873ddca7cb4d5/vfv/words.py#L696-L714) of all five similarities. We preserve the raw components, winning parameters and whether preprocessing erased all black pixels. Neither score is an error probability. An exception during fitting yields null anomalies and an error type. Retain and disclose these records.

## Rerun

Use the main Python installation with NumPy, SciPy, Pillow and OpenCV. The one explicit download needs public access to GitHub. The scripts then run offline.

```sh
python benchmarks/vfv/download.py runs/vfv
python benchmarks/vfv/download.py runs/vfv --offline
python benchmarks/vfv/relay_input.py benchmarks/extractors/relay > runs/relay-claims.jsonl
python benchmarks/vfv/run.py runs/vfv runs/relay-claims.jsonl \
  --images benchmarks/extractors/relay > runs/relay-vfv.jsonl
python benchmarks/vfv/audit.py benchmarks/extractors/relay --capture runs/relay-vfv.jsonl
python benchmarks/vfv/diagnostics/thresholds.py benchmarks/extractors/relay --sweep runs/vfv
python -m unittest discover -s benchmarks/vfv -p test_adapter.py
```

`run.py` requires one JSON object per line with exactly `id`, `image`, `sha256` and `words`. Each word requires only `id`, `box` and `text`. The image path is relative to the manifest folder or the explicit `--images` directory. The digest binds original PNG bytes. Extra fields are rejected, including answer keys and confidence values. Wall and process CPU seconds measure the per-page loop after image loading and validation. Initialization is reported separately. The captured relay run used Pillow 13.0.0, FreeType 2.14.3 without RAQM, OpenCV 5.1.0, NumPy 2.5.5 and SciPy 1.18.1. Different shaping libraries, fonts, versions or architecture may change results.

## Search parity

The default `pruned` mode keeps the grid and uses a cached font loader. At this revision both negative fade thresholds yield a white image, because [the smudge threshold is negative](https://github.com/mengqvist/ocr_visual_fidelity_verification/blob/df7f404630f8dc68855c4e5285a873ddca7cb4d5/vfv/algorithms.py#L136-L181) and distances are nonnegative. We evaluate white once and preserve its priority in ties. The search skips identical rendered masks and masks whose border has already turned black. Stronger positive smudging cannot make that border white again.

Substituting 1 for the unknown Chamfer similarity gives an upper bound on the five-term objective. To screen candidates efficiently we compute the discrete projection distance from cumulative counts on the unit grid, batch the normalized Hu inner products, and use exact overlap and mass counts. The bound has a numerical slack of `1e-6`. Each surviving candidate is scored by the original methods. The winning rendering and reported similarities are recomputed by upstream code. This is a numerical optimization with a reference implementation for comparison. Timings describe the selected adapter mode.

Select `--mode reference` for the publisher’s full grid or `--mode check` to compare both searches at every field and stop on any difference. Use `--no-denoise` only as a separately labeled sensitivity check. The 13 reference probes cover five synthetic reading choices and eight claims from four development fields, including deliberate extra leading zeroes. In this environment both paths returned equal font parameters, similarities and aggregate scores on all 13. These checks cover only the listed probes.

```sh
python benchmarks/vfv/check.py runs/vfv benchmarks/extractors/relay benchmarks/corpus/dev.jsonl
```

The command compares both paths and writes the probe records to standard output. With `--saved` it instead runs only the accelerated path and compares against the bundled probe values. The direct grid can be slow on a busy CPU.

As an additional check we took the first numeric field of each of 15 synthetic development sheets. The two searches also agreed on [all 15 fields](scales.jsonl) across five typefaces and three print conditions. Four of the five smallest-scale fields had no black pixels after preprocessing, and each received the maximum viewer anomaly despite the correct text. The `empty` flag makes these cases visible. This small sample checks implementation parity and a failure mode. It cannot estimate an error rate.

```sh
python benchmarks/vfv/diagnostics/scales.py benchmarks/sheets/dev/pages.jsonl > runs/scale-claims.jsonl
python benchmarks/vfv/run.py runs/vfv runs/scale-claims.jsonl \
  --images benchmarks/sheets/dev --mode check > runs/scales.jsonl
```
