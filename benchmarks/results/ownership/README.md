# Can shared ink make a false placement look right?

**The EU test was too small for a verdict.** The original verifier supported 14 wrong claims under padding. The [registered decision](../../structure/OWNERSHIP.md) required at least 30. The connected check withdrew all 14 and kept 468 of 477 correct supports (98.1%). Across all 720 true claims, it supported 468 (65.0%). It cannot recover a claim that the original verifier already declined.

The [code and plan](https://github.com/nazeeh111/inkproof/commit/5cb4ed915870d249609efe2ff62016d6195cf402) preceded the EU outcomes. The EU inputs had 240 eligible centers in 27 tables from 16 excerpts. We developed the rule on the earlier US results, which remain exploratory here. Those inputs had 1,198 centers in 37 tables from 19 excerpts. Both cohorts use real pages and externally annotated cell addresses. The wrong claims and added box padding were controlled interventions.

## How much support was withdrawn?

For each center, the original study tested three true claims and four conflicts. Each guard can only change support to abstention. It never flags a value or suggests a correction. All incorrect supports here were one-row slips. With the original source boxes, none of the guards withdrew any of the 710 correct EU supports or 3,592 correct US supports. Neither cohort had an incorrect support in that condition.

| Guard on padded boxes | EU wrong withdrawn / 14 | EU correct lost / 477 | US wrong withdrawn / 151 | US correct lost / 2,243 |
| --- | ---: | ---: | ---: | ---: |
| Any positive box overlap | 14 | 381 | 151 | 1,970 |
| At least six shared dark pixels and 2% of local foreground | 14 | 352 | 151 | 1,668 |
| Remeasure with every shared pixel excluded | 14 | 18 | 151 | 50 |
| Keep strokes reaching unshared foreground | 14 | 9 | 151 | 4 |

The 14 EU conflicts came from five excerpts. The nine EU correct supports lost by the connected check include five cell associations and four vertical-order claims. The analogous US losses were one association and three vertical-order claims.

Geometry alone was competitive on EU pages. Applying the same placement rules directly to the padded rectangles supported 474 correct and zero incorrect EU claims, versus 468 and zero for the connected check. The simpler interval-overlap and center-order control supported 720 correct and 124 incorrect claims. In the US development set the corresponding geometry counts were 2,180 correct and 129 incorrect for the same rules, and 3,594 correct and 761 incorrect for the simpler control.

## Where the check can fail

The connected method keeps each dark component that reaches a pixel outside all competing boxes. If a line joins marks in two rows, both boxes can retain parts of the same stroke. A [controlled test](../../../tests/test_ownership.py) demonstrates this failure. The connected check leaves a wrong row supported after a vertical rule touches the neighboring marks. Excluding all shared pixels changes that decision to abstention. That stricter option loses more correct supports on both cohorts.

A [post hoc diagnostic](../../structure/bridges.py) checked whether two boxes cited by retained claims kept the same foreground pixel before edge trimming. This happened in neither source-box condition. On padded pages, 168 of 468 supported EU claims and 255 of 2,239 supported US claims cited at least one such box.

We screened these shared components for potential table rulings using horizontal and vertical dark runs at grayscale values below 128. A run had to span at least 49 pixels and approximately four median submitted box heights. We also required six component pixels outside the detected runs. The screen implicated 18 EU and 21 US retained claims. The [EU](bridge-eu.json) and [US](bridge-us.json) records separate these candidates by table. The exclusive method retained 17 and 20 of these claims respectively. Visual inspection of all 24 candidate boxes showed table rules near the text. No candidate component within its crop had six or more off-line foreground pixels inside each of two original cell rectangles. This screen can miss faint or broken rules.

## Verification and records

A fresh EU download and replay reproduced all four registered output files byte for byte. A separate count from the emitted decisions checked each group, the withdrawals and the target assessment. The US base decisions and both geometry controls reproduced their original archived codes. The [runner and commands](../../structure/OWNERSHIP.md#reproduction) retain the original boxes, numeric selection, claims and deterministic padding.

| Cohort | Records |
| --- | --- |
| EU follow-up | [Summary](eu/summary.json) · [Excerpts](eu/excerpts.json) · [Tables](eu/tables.json) · [Decisions](eu/claims.jsonl) |
| US development | [Summary](us/summary.json) · [Excerpts](us/excerpts.json) · [Tables](us/tables.json) · [Decisions](us/claims.jsonl) |

To repeat the exploratory line check after the registered runs, use the same checkout and input directories.

```sh
PYTHONPATH=src python -m benchmarks.structure.bridges --data runs/eu-inputs --results runs/eu-ownership
PYTHONPATH=src python -m benchmarks.structure.bridges --data runs/structure-inputs --results runs/us-ownership
```
