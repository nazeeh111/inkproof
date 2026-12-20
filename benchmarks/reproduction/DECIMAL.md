# Independent replay of the atmosphere trial

Run from the InkProof checkout with Python 3.10 or later. The replay uses the standard library. It imports neither InkProof nor the registered evaluator.

```sh
python -B -m unittest benchmarks.reproduction.test_decimal
python -B -m benchmarks.reproduction.decimal --inputs-only
python -B -m benchmarks.reproduction.decimal
python -B -m benchmarks.reproduction.decimal --json
```

The first two commands work before visual scoring finishes. The full replay requires `inputs.json`, `fields.jsonl`, `runtime.jsonl` and `metrics.json` in `benchmarks/results/decimal`. Use `--results PATH` for a separate completed run. An inconsistency raises an error. The printed verdict concerns the [registered targets](../decimal/PLAN.md). A successful audit can confirm a missed target.

## What the inputs establish

The two readings agree without flags on 387 of 400 positions. Eleven others were flagged, one disagreed and one had both issues. All 387 qualify, including positions from incomplete rows. There are 87 complete rows. The 197 integers and 190 decimals cover three of six possible answers. Exactly 95 points follow digit one and 95 follow digit four. The hash adds 57, 46, 49 and 45 points at the four interior positions on integer controls.

| Reading or rule | Exact / 387 | Decisions | Exact on 190 decimals |
| --- | ---: | ---: | ---: |
| PP-OCRv6 position | 387 | 387 | 190 |
| Tesseract position | 315 | 318 | 121 |
| Consensus position | 315 | 315 | 121 |
| Registered component rule | 197 | 386 | 0 |
| Always integer | 197 | 387 | 0 |
| Post hoc half-height projection | 255 | 256 | 58 |
| Post hoc shortest-run projection | 386 | 387 | 189 |
| Post hoc first digit | 387 | 387 | 190 |
| Post hoc left coordinate | 387 | 387 | 190 |
| Post hoc box width | 306 | 380 | 109 |

Each rule assigns zero spurious points to integers. The position task supplies the five correct digits. **Literal word accuracy** is 387/387 for PP-OCRv6 and 313/387 for Tesseract. Of the 74 Tesseract mistakes, 43 differ solely by a comma in place of the period. The 313 literal agreements include 205 with both confidence scores at least 0.9. Neither agreement subset contains an error. Error AP and recall there are undefined.

## Interpretation

**High impact on generalization.** The first digit alone separates the outcomes. Digits 1 and 2 identify integers, 9 identifies a point after digit one and 6 identifies a point after digit four. Width alone achieves presence AP 1.0. Integer widths span 85–91 pixels and decimal widths 104–109. The three exploratory lookup rules train on the other four pages, take a majority slot and abstain on ties. Unseen coordinates and widths use the nearest observed values, pooling equidistant votes. An unseen leading digit abstains. These supervised checks demonstrate how much the shared layout and numeric ranges reveal. They do not show that a verifier used those features. A new source with overlapping widths, first digits and positions would distinguish these explanations.

**High impact on comparator claims.** The registered component rule permits dots only up to 38% of digit height. At `ussa-097/r01c3` the dot is 10 × 10 pixels against a 19-pixel digit scale. An exploratory rule counts contiguous runs of columns containing ink. Five runs mean integer. With six, choose the uniquely shortest by vertical extent, abstaining on a trailing point. The stricter variant also requires at most half the median height. The shortest-run rule misses only `ussa-099/r13c4`, where the 3 and first 8 of `6388.0` touch, leaving five runs. These checks were developed after opening. Preserve the registered comparator and test the simpler rule unchanged on fresh material.

## What full replay checks

The replay verifies file commitments, reading order, literal screening, image pixels and OCR bindings. It reconstructs both controlled submissions and the image baselines. For each ranked field it checks all six strings, five rival gaps, minimum bounds, ties, stability and alignment veto accounting. Empty rankings remain misses and are counted separately. It checks the 75 timed passes and recomputes all stored metrics, including false supports, exact flagged proposals, corrections, signed confidence, grouped AP, decisions withdrawn and the six target tests. The paired 4,000-draw page bootstrap uses the seed-2341 PCG64 stream, checked against the complete reference draw digest.

The compact ledger supplies the losses, alignment warnings, stability bounds and verifier findings. Rechecking their consequences cannot independently certify the missing rendering planes or rerun inference. Both label readers share one model family. Five pages of one volume provide a within-source sensitivity check only.
