# The most favorable view of a reading

[Methods](../../../aperture/PLAN.md) · [All fields](fields.jsonl) · [Every priority](priorities.jsonl) · [Metrics](metrics.json) · [Fresh inference](https://github.com/nazeeh111/inkproof/actions/runs/50665108423)

**Development only.** The 600 labels had already been opened. We used them to investigate omissions, devise the geometric override, choose a scoring rule and fit calibration curves. The calculations below evaluate agreement with external transcriptions. A wrong label or an inadequate crop can cause a discrepancy even if the recognizer rendered the visible characters faithfully.

## Start with the two failures

[Try the controls](https://nazeeh111.github.io/inkproof/#aperture). In a [1918 entry](../../../../examples/aperture/) PP-OCRv6 and Apple Vision both read `7,1`. Their native scores were .99267 and 1 in this rerun. The first sign of trouble is in the shape of the field at its right edge. The right margin alone restores `7,18`, as do both margins together. For `4,28` all three engines lost the last digit. Exactly the same warning applies.

This does not mean a repeatable extension is correct. Of **eight** repeatable extensions, two fixed a discrepancy, five would damage a correct reading and one would replace an incorrect reading with a different error. Adding an independent geometric condition kept just the two desired extensions. We knew both examples before designing this rule.

On a counterexample with external label [`4,06`](../../../gazette-confirm/blind/images/b6c15c84005813972d7d2287eb1b862b.png), all five views and all three readers gave `4,08`. The original PP, Vision and Tesseract scores were .99691, 1 and .96 respectively. The separate machine visual screen also gave `4,08`. The geometry did not intervene. This is an unresolved source disagreement. We retain the publisher's reference in all calculations.

## Why compare the most favorable explanations?

A crop may contain neighboring text. Penalizing any context change can flag a correct reading that became part of a longer string. Instead, allow the central string to appear anywhere in the four expanded controls, using [exact CTC path accounting](../../../../docs/research/ctc-window.md). Count a path once even if the string occurs several times. The ranker asks whether **any** of these interpretations or the original literal strongly supports the submitted string. The highest support wins. This objective is deliberately permissive. A completely unrelated occurrence in a neighbor could satisfy it. A clipped prefix can pass all five tests. Hence the separate geometric intervention.

The same recognizer produces the submission and the support scores. This measures its sensitivity. Only the boundary test in this ranking is independent of the recognizer. A low score is reason for review. High support does not certify accuracy.

We examined over 40 scores and combinations, including grammar checks, continuous image cues, agreement, raw literal confidence, alternative CTC events, best and worst views, averages, medians and hand-weighted combinations. The leading development results influenced the [next protocol](../../../aperture/PLAN.md). The released ablation table includes simple alternatives even when their results are unfavorable. The ad hoc search was exploratory and is not a fitted ensemble.

## Fixed queue budgets

PP-OCRv6 produced 570/600 exact readings. Apple Vision matched 459 and Tesseract 309. The queue ranks the same **30 PP discrepancies**. Each capture uses portable integer resizing for PP. The earlier [native-resize diagnostic](../../attribution/wider/) is a different run. The portable wide setting yields 521 matches compared with 522 natively.

| Priority | AP | Found in first 30 | Found in first 60 | Review to 80% recall |
|---|---:|---:|---:|---:|
| PP mean glyph score | .413 | 12 | 21 | 69 |
| Exact literal on the original | .466 | 16 | 21 | 75 |
| Original plus paper, no extra source ink | .588 | 18 | 24 | 56 |
| Best full literal | .587 | 17 | 24 | 58 |
| Best bounded occurrence | .544 | 17 | 22 | 67 |
| Best unrestricted occurrence | .615 | 17 | 23 | 66 |
| Best occurrence with geometric extension warning | .700 | 19 | 25 | 46 |

Queue counts use a deterministic ordering of ties. AP and the last column use complete tied groups. [The full table](metrics.json) includes tie ranges and non-selected methods. On the main ranking the 4,000 paired whole-scan resamples gave a central range of **−.007 to +.333** for AP gain over the strongest of the three original PP scores per draw. Removing single scans yielded gains from .065 to .271. The small number of scans, selection of methods on these outcomes and the leverage of two omissions are important sources of optimism.

478 of 600 had priority at most .01. None differed from the external label. Neither this fact nor the lower raw Brier score (.031 compared with .043 for PP mean confidence) establishes calibrated risk. [The mappings](../../../aperture/curves.json) were fitted on this panel and require new observations to evaluate.

## Why the larger crop is a poor default

Exposing both margins changed 73 strings. Eight matched the label, 57 would harm a correct reading and eight would turn one wrong answer into another. Of the 57 losses, 29 required both sides to reproduce the final wrong string in these controls. Four of eight repairs were also possible with entirely white margins. Boundary warnings alone flagged 12 fields, six of them discrepancies. This would select five changed strings of which three are repairs and two are still wrong.

Among 401 nonempty, high-score PP and Vision agreements there were four discrepancies. Among 202 high-score three-way agreements there was one. Exact agreement is useful evidence, with the important qualification that all readers may see an incomplete image or the same ambiguous shape.

## Replay

Use the development dependencies in a checkout.

```sh
python -m benchmarks.aperture.captures development
python -m benchmarks.aperture.evaluate development
```

The [reader workflow](../../../../.github/workflows/aperture.yml) executes a new inference on the development choice. The [input binding](CAPTURES.sha256) identifies four raw ledgers and settings. The two parallel PP shards took 27.81 and 26.54 process seconds, about .091 CPU seconds per field for all five passes and geometry, excluding setup. The Vision and Tesseract jobs took 97.39 and 10.17 elapsed seconds respectively in their scoring loops. Their Python timings exclude the child process CPU and are not comparable model costs. [Source credit and adaptation notice](../../../gazette-confirm/NOTICE.md).
