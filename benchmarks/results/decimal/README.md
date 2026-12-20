# The right ranking and the wrong repair

[Registered plan](../../decimal/PLAN.md) · [Freeze](https://github.com/nazeeh111/inkproof/tree/613de3c34596cd6c0d85e78f75191c79ea43ea67) · [Original scans and independent readings](../../atmosphere/) · [Full ledger](fields.jsonl) · [Metrics](metrics.json)

**The prespecified test failed.** With the five true digits and six possible point placements including absence, nominal reconstruction ranked all 387 printed answers first. PP-OCRv6 also read every word correctly without being given the digits. InkProof's conservative rule withheld 46 correct rankings. On a separate open verification task, the general table profile would have damaged **103 correct readings** if every suggestion were accepted.

## Closed comparison

Five pages of the U.S. Standard Atmosphere supplied 400 positions. Two machine readers in separate sessions agreed without reservations on 387 crops. They share a model family. Every selected crop contains five digits. The candidate set contains the unmarked integer and a period before any digit. It always includes the true answer. It does not include operators.

| Method | Correct / decided | Located / 190 marked | Correct absence / 197 |
|---|---:|---:|---:|
| Adapted ranking with safeguards | 341 / 341 | 148 | 193 |
| Unadapted with safeguards | 345 / 345 | 148 | 197 |
| Either renderer before safeguards | 387 / 387 | 190 | 197 |
| Registered component detector | 197 / 386 | 0 | 197 |
| Always unmarked | 197 / 387 | 0 | 197 |
| PP-OCRv6, position only | 387 / 387 | 190 | 197 |
| Tesseract, position only | 315 / 318 | 121 | 194 |
| Both parsed positions agree | 315 / 315 | 121 | 194 |

The adapted method reached **77.9%** localization (required 90%) and **88.1%** coverage (required 90%). The 4,000 whole-page resampling ranges are 73.1–81.7% and 85.5–90.6%. All decisions were correct. No integer received a point. The correct-absence, selective accuracy and strict ranking criteria passed. The vetoes counted 41 alignment, four instability, one touching and one digit-count block, with overlap. No incorrect nominal choice was available to withdraw. One source series and five related pages do not support broad inference.

**Shortcut checks.** Width ranked decimal presence perfectly. Either horizontal position or the leading digit alone predicted the full location on every field in a post hoc leave-page-out analysis. A shortest-run detector found 386/387 locations. See the [independent evaluator](../../reproduction/DECIMAL.md). These results motivated a [same-digits comparison](../../matched/PLAN.md).

## Open verification

| Claims sent to the table verifier | Wrong inputs | True / false flags | Correct / suggested edits | Wrong support |
|---|---:|---:|---:|---:|
| Bare digits | 190 | 149 / 0 | 7 / 119 | 0 |
| Add a point to unmarked values | 197 | 197 / 132 | 0 / 103 | 0 |
| PP-OCRv6 original | 0 | 0 / 132 | 0 / 103 | 0 |
| Tesseract original | 74 | 27 / 72 | 2 / 82 | 2 |
| Exact nonempty agreement, 313 | 0 | 0 / 72 | 0 / 61 | 0 |
| Both scores ≥.90 and agree, 205 | 0 | 0 / 18 | 0 / 15 | 0 |

These subsets overlap. The guarded variant gave the same error and suggestion counts on these tracks. The original visual method would make 104 wrong edits on clean PP results. A high area under the precision–recall curve can mislead here. Bare-digit table AP was 1.000, yet just seven of the 119 explicit suggestions recovered the missing point. A flag can be correct for the wrong reason.

**Post hoc diagnosis.** All 132 table false flags on the PP track were correct periods read as plus signs. For example, in [ussa-097](../../atmosphere/images/ussa-097.png), rectangle `[741,448,849,473)`, the suggestion was `9+7727` for `9.7727`. A small cross-shaped mark low on the line satisfied the plus-shape test. Of 190 marks, the segmenter assigned 133 to plus, 41 to unknown, nine to comma and seven to period. [Reproduce this classification](../../reproduction/transfer_errors.py) · [Diagnostic record](../../reproduction/transfer-errors.json)

Do not apply general-profile suggestions unattended. Even unambiguous preference among six supplied readings can coexist with a dangerous open-alphabet proposal on the same pixels. A separate check of point location can ask a narrower question when a reliable schema supplies the number of digits.

## Cost and replication

[Local timing](runtime.jsonl) records each page and pass. The [Linux replay](../../reproduction/TRANSFER.md) took 52.29 CPU seconds for 387 adapted six-way comparisons (7.4 fields per CPU second) and 11.95 CPU seconds for the 1,548 table-profile calls. These exclude capture of the two OCR outputs and independent analysis.
