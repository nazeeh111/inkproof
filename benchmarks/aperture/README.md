# Can the crop itself be challenged?

**Exploratory development on 600 already-opened Gazette fields.** A boundary warning flagged 12 fields. Six disagreed with the external transcription, including both strict trailing omissions. A review strategy based on PP-OCRv6 confidence alone ranked literal errors much better across the whole sample. The useful question is whether looking outside the crop helps identify a different kind of failure.

[Method, assumptions and proof](../../docs/research/aperture.md) · [Development metrics](metrics.json) · [Original comparison](../results/attribution/) · [Wider readings](../results/attribution/wider/) · [Attribution and source rights](../gazette-confirm/NOTICE.md)

## What can be seen

| Original | Context | Unrestricted PP-OCRv6 | Evidence |
|---|---|---|---|
| ![First crop](../gazette-confirm/blind/images/8e31c404c44e2b9b4752d887805aa9ff.png) | ![First extension](../results/attribution/context/images/8e31c404c44e2b9b4752d887805aa9ff.png) | `4,2` → `4,28` | Right edge requires 17 changes. |
| ![Second crop](../gazette-confirm/blind/images/f069ac074d9b533d7b520eaa1b251640.png) | ![Second extension](../results/attribution/context/images/f069ac074d9b533d7b520eaa1b251640.png) | `7,1` → `7,18` | Right edge requires 10 changes. The cut itself misses the ink. |

The original model score for `7,1` was 0.99231. Its final glyph score was 0.99973. The visual screen also read `7,1` and did not mark possible clipping. The new test uses neither of those readings. It sees all the expanded pixels and the original crop boundaries. A ten-pixel change can explain the edge by a wider blank gap or a stripe that may be a ruling. With five changes allowed, neither explanation can hold.

The same test can flag a partial digit already recognized correctly. In the two fields reading `330,985` and `127,603`, both edges are challenged. Their external references are `330,98` and `127,60`. Expanding the images admits even more neighboring digits. The test does not identify which ink belongs to the target cell.

## Population and choices

The fixed [600-field sample](../gazette-confirm/) includes all screen disagreements. The original positions and expanded windows use native unscaled pixels. Expansion adds half a field height on each side. Image construction already conditions on the reference digit count through the original aperture size. No transcription, count, metadata, absolute page location or model score enters the boundary algorithm. The method uses an expanded source rectangle. Confidence baselines see the original rectangle only.

This sample was **used for development**, including inspection of the two final-digit losses. We tried separate row coverage on either side, coverage by their intersection, gap widths from one twelfth through one quarter of the field height, varying stripe coverage, evidence budgets, offsets and combinations with recognition confidence. The reported default tests a shared quarter-height row quorum and a half-height total quorum. These scale choices and thresholds are exploratory. A favorable retrospective change in recognition is a reason to test a fixed policy elsewhere.

An error is an exact string disagreement with the external reference after stripping the model output. Punctuation identity counts. A short reading is a **nonempty proper prefix or suffix** of its reference. This can indicate truncation, but the string relation alone cannot diagnose clipping. The earlier machine screen marked 49 fields with `c` for possible clipping in any direction. Seven of those readings were incorrect. These include vertically clipped symbols. The test considers only horizontal context. Both strict string losses and all seven errors with a clipping flag came from the same scan, `1918_72_0794`.

## What was detected

The original prediction is incorrect on 30 fields. AP is average precision for detecting those errors by sorting from highest to lowest risk and scoring each full tied group together. Review totals use each stated fixed threshold. The last columns describe a **hypothetical** switch to the whole wider reading wherever a warning fired. A repair changes an incorrect transcript into a correct one. Harm changes a correct transcript into an incorrect one.

| Test | Review | Errors | False alerts | Short / 2 | Clip errors / 7 | AP | Repair | Harm |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Ink touches a first or last column | 82 | 15 | 67 | 1 | 4 | .103 | 7 | 18 |
| Ink crosses a cut in the same row | 73 | 14 | 59 | 1 | 4 | .107 | 6 | 18 |
| Blank margin below 5% of height | 100 | 16 | 84 | 1 | 4 | .139 | 7 | 20 |
| Occupied-column mean off center by over 15% of width | 26 | 6 | 20 | 2 | 4 | .163 | 4 | 1 |
| Boundary distance over 10% of height | 12 | 6 | 6 | 2 | 3 | .154 | 3 | 0 |
| PP mean score below .95 | 46 | 18 | 28 | 1 | 5 | .416 | 7 | 4 |
| PP weakest score below .90 | 60 | 23 | 37 | 1 | 6 | .399 | 7 | 6 |
| Boundary or low PP mean score | 54 | 22 | 32 | 2 | 6 | .444 | 8 | 4 |
| Expand every crop | 600 | 30 | 570 | 2 | 7 | .050 | 8 | 56 |

Ink contact ranks by the greater number of dark edge samples on either side, divided by height. Crossing uses dark samples on both sides of the cut in the same row. The geometric baselines use the same ink threshold as the boundary test. The combined risk is the larger of the boundary distance divided by 10% of the crop height and the PP mean score deficit from one divided by .05. This combines review signals on chosen scales. PP scores have no status here as calibrated probabilities or independent evidence.

The 12 costliest boundary warnings contain six errors, matching the 12 lowest PP mean scores in error count. The first 30 by PP mean contain 12 errors, compared with 13 for the combination and 13 for the weakest score. Additional slots after positive boundary signals encounter many ties. [The metrics](metrics.json) give best and worst counts under arbitrary choices within tied groups.

At the selected budget, the boundary rule would request review on 2% of positions and 6/570 correct readings. It found 3/7 errors carrying a clipping flag and 8/49 fields with any clipping flag, including correctly read ones. Against the two missing final digits the centered-offset baseline performs equally in AP. The boundary check gives a different kind of evidence. Four of the 12 alerts concern errors with PP mean score at least .95.

Three of five changed readings among the alerts would become correct. **Two would still be wrong, in a different way.** No original correct reading here was damaged by that particular switch, yet the screen was selected on these examples. Without the 1918 scan there are three alerts and **zero** repairs. Keep both readings and examine the page.

## What controls the result?

| Alternatives allowed by the geometric model | Review | Errors | False alerts | Hypothetical repair / harm |
|---|---:|---:|---:|---:|
| All four | 12 | 6 | 6 | 3 / 0 |
| Omit the ruling explanation | 62 | 12 | 50 | 5 / 24 |
| Omit the blank gap | 18 | 6 | 12 | 3 / 2 |
| Omit sparse rows | 12 | 6 | 6 | 3 / 0 |
| Omit shared-row support | 22 | 8 | 14 | 5 / 3 |

The sparse-row alternative guards against broad horizontal strokes. It made no difference at this setting on this sample. With a zero-change allowance the full rule sends 19 readings to review and hypothetical expansion damages six correct transcripts. Raising the allowance to 20% of height misses one of the two final-digit losses.

Across 2,000 paired resamples of the 13 whole scans, the central 95% range for combined AP minus PP mean AP is −.042 to +.135. Boundary AP spans .037 to .322. All 2,000 estimates are defined. There are 715 draws without a single boundary-triggered repair. The implementation samples 13 scans with replacement, keeps multiplicity and uses the nearest index to each quantile times 1,999. The [leave-one-scan-out results](metrics.json) show boundary AP from .128 through .195. These are sensitivities to scan composition in development. They provide no estimate of performance on independent publications.

## Reproduce from the repository root

Install InkProof with its development extras. Use a fresh output folder.

```sh
python -m pytest -q tests/test_aperture.py tests/test_aperture_proof.py
python -m benchmarks.aperture.development --out runs/aperture
diff benchmarks/aperture/metrics.json runs/aperture/metrics.json
id=f069ac074d9b533d7b520eaa1b251640
python -I -S tools/check_aperture.py "runs/aperture/$id-right.json" --source "runs/aperture/$id.gray"
```

The [scorer](development.py) checks input digests, every expanded PNG and every original center against the public ledger. It tests the geometry before joining archived OCR outputs and labels. It uses identical source bytes to regenerate all disclosures, then verifies them by a separate standard-library implementation. Of 14 sides flagged across 12 fields, all 14 matched the sample-count lower bound. The two missing-digit witnesses each require 646 grayscale samples. These counts preserve only the warning under the stipulated model. They do not identify the digit or certify ownership of adjacent ink.

The [five-view controls](../../docs/research/ctc-window.md) are a later comparison. The [two-panel census](CENSUS.md) uses previously unused scans from the same family.
