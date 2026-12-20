# A faint point, its shadow and a speck

[Registered plan](../../boundary/PLAN.md) · [Freeze](https://github.com/nazeeh111/inkproof/tree/fdd6255b77e26a16c1e0e9a630d824febfeab3ac) · [Original pages and annotation audit](../../pressure/) · [Intervention key](key.jsonl) · [Every decision](fields.jsonl) · [Metrics](metrics.json)

**Both localization targets were missed. All three safety targets were unevaluable.** The margin check found 85 of 494 deliberately faded points. A single extra pixel of paper found 84. The entire detector could be replaced on this specific task by a rule that knows the experimental gray level and checks where the component sits.

## What was printed and what we changed

Six Fort William tables supply 548 retained measurements out of 600 candidates. External volunteer-derived values constrain the numbers. Separate visual readings address literal notation. See the [screening records](../../pressure/README.md) for their limits. All retained values have a point. The controlled track changes only claims. The PP-OCRv6 and Tesseract tracks submit the actual reader strings. All three tracks use the original pixels.

The location experiment makes **different images**. For each eligible fractional tail, preserve its binarized digits and put the same mass of gray at three locations. *Point* retains an omitted leading mark at ink level 170 on white. *Halo* places that gray on digit edges. *Dust* moves the intact shape to the top of the field. Their pixel histograms, supplied geometry and digit claims match exactly within a triplet. Fifty-one candidates failed the overlap criterion and three failed the horizontal span criterion. An operational choice labels Dust as noise. A reviewer might reasonably question that choice in an unfamiliar document.

## Matched triplets

| Method | Points localized / 494 | Any Halo alerts | Any Dust alerts | Wrong support on Point |
|---|---:|---:|---:|---:|
| Visual | 0 | 0 | 0 | 375 |
| Table | 0 | 0 | 0 | 445 |
| Table with a one-pixel border | 84 | 0 | 0 | 371 |
| Guarded | 85 | 0 | 0 | 371 |
| Any isolated gray component | 494 | 0 | 494 | — |
| Also check vertical location | 494 | 0 | 0 | — |
| PP-OCRv6 disagreement | 0 | 1 | 1 | — |
| Tesseract disagreement | 0 | 23 | 22 | — |

An OCR difference on the wrong digit does not count as localization. Of the 494 Point images, the readers returned the same bare digits in 470 cases. The guarded method localized 81 of these. In 433 cases both word scores were at least .90 and it localized 78. The two registered endpoints required at least 70% recall and at most 1% alerts on each paired negative. Recall was **17.2% overall** and **18.0% on high agreements**. The respective whole-page resampling ranges were 8.6–25.9% and 8.8–27.4% (2.5th to 97.5th percentiles, 4,000 draws). The overall gain over a one-pixel border ranged from 0 to 0.64 percentage points. These six pages provide a limited sensitivity check.

**Post hoc diagnosis.** [A separate calculation](../../reproduction/transfer_errors.py) recovers the high-contrast component heights and median baseline in the expanded field. Every one of the 494 stamped points met the weak-mark width constraint. Exactly 85 met the vertical gate, and they were exactly the 85 alerts. The median center sat 0.615 digit heights above the estimated baseline. The raised-point rule accepts a center strictly within 0.16 of 0.43, with a separate low-mark test. Treating a particular typeface convention as universal lost the majority of locations. Replacing that convention with the test generator's definition would fit this experiment by construction.

## Original scans

| Claim track | Literal errors | Guarded true / false flags | Supported, correct / wrong | Suggested / correct |
|---|---:|---:|---:|---:|
| Controlled | 109 | 109 / 0 | 396 / 0 | 66 / 66 |
| PP-OCRv6 | 520 | 515 / 0 | 25 / 0 | 0 / 0 |
| Tesseract | 548 | 368 / 0 | 0 / 0 | 12 / 12 |

No track supplied the required ten **wrong** table supports to test their withdrawal. The 109 controlled errors comprised 58 digit changes, 30 missing points and 21 transpositions. All three visual methods found all 109. Neither the reader-agreement nor high-agreement subset contained a single nonempty literal match between readers.

**A misleading victory.** The controlled guarded AP was 1.000 and PP's registered signed disagreement score gave .214. Yet the only PP error on the original words was the transcription of 520 raised points as periods. A post hoc comparison equating just those two symbols makes PP correct on all 548 and raises its controlled AP to 1.000. No numeric error was found in that output. Tesseract returned the bare digits on 214 fields. [The diagnostic counts](../../reproduction/transfer-errors.json) include all symbol-normalized matches. Normalizing point height is a policy choice, inappropriate for a diplomatic edition that needs the original notation.

## Reproduce

[Run both transfer checks](../../reproduction/TRANSFER.md). The [timing ledger](times.jsonl) reports wall and CPU by pass. A fresh Linux process took 25.18 s of CPU for 3,126 guarded calls including the interventions, about 124 fields per CPU second. OCR, file creation and later analysis are additional. No paid service or GPU was used for the fit.
