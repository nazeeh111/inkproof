# When a decimal position agrees but a digit changes

[The first fresh Linux replay](https://github.com/nazeeh111/inkproof/actions/runs/50658953864) executed the installed wheel and the pinned PP-OCRv6 small recognition weights on all 1,104 original Gazette fields. All 504 first-panel and 600 disjoint-panel position decisions matched, with no SDK abstentions at the default floors. The [original run receipt](reader-linux-initial.json) records 33.90 CPU seconds after loading on x86-64 and lists the largest differences in conditional mass. The weights and grayscale inputs matched by SHA-256. The OS, architecture, Python, library builds and ONNX Runtime version differed.

That job **failed its additional unrestricted text check**. On the [same image](../gazette-confirm/blind/images/8a2d95948503faf7901f0e937a48ccd8.png) the Mac read the reference `1.7` and the Linux runner read `1.8`. This was the only transcription change. The final glyph score was 0.38843 on Mac and 0.39713 on Linux. In both runs more than 99% of the conditional mass supported a mark after the first digit. A mark can be located reliably even when the identity of a digit is uncertain. The Linux replay therefore has 569 literal matches in the disjoint panel instead of 570. Both records remain available. The new run does not replace any study predictions.

Run from the project root with the [reader extra](../../docs/reader.md) installed. Use fresh output paths.

```sh
python benchmarks/extractors/fetch_models.py runs/weights --engine ppocr
python -m benchmarks.attribution.replay_reader runs/weights runs/native
python -m benchmarks.attribution.reader_drift runs/weights runs/diagnostic.json
```

The strict replay writes all results before raising on a difference. After seeing the first exception, we added an explicit `--known-variant` mode for continuous integration. It accepts either the original greedy ledger or **only** this exact change on this field, still records it, and rejects any change of position or abstention. [Regression tests](../../tests/test_reader_replay.py) exercise that boundary. This allowance applies only to reproduction diagnostics.

## A controlled comparison

[The probe](../attribution/reader_drift.py) recomputes both panels' input hashes after linear interpolation. It also takes five cases chosen after that first run. They comprise the changed text, the largest conditional-mass change in each panel and each panel's largest greedy confidence change. For these cases the probe first repeats normal inference. It then supplies the [resized three-channel Mac bytes](resize-mac.json) to the same local CPU model with identical normalization and padding. It records the digest of each actual input tensor. The [Mac reference](drift-mac.json) reproduces the five original greedy records and conditional winners exactly. To generate a new set of comparison tensors, add `--save runs/resizes.json` to the last command. No clinical or archival reliability follows from five deliberately selected probes.

The [German source credits](../gazette-confirm/NOTICE.md) also apply to these derivative resizes.
