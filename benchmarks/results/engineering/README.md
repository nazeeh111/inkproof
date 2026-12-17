# A prospective test on two new publication series

[Decision rules](../../FOLLOWUP.md) · [Pre-test code](https://github.com/nazeeh111/inkproof/tree/7c6e9f51c787074f8efea7f4d3e3e07a494c9ebf) · [Sources and blind readings](../../engineering/) · [Raw OCR](../captures/engineering/) · [Field ledger](fields.jsonl) · [Metrics](metrics.json) · [Independent counts](check.json)

A leading point was missing from a well measurement. Both engines read **4** at [page 120 of Water-Supply Paper 887](../../engineering/images/wsp887-120.png), pixel box `[1529, 1031, 1559, 1055)`. Both reference readers transcribed **.4**. The PP-OCRv6 score for the single surviving character was 0.99934 and Tesseract's was 0.39. A weakest-character rule would have no PP score for a mark the decoder never emitted. Both visual profiles flagged the discrepancy. This was the only erroneous agreement that passed the study's number grammar.

The experiment also exposed a danger of trusting the visual check. At `[1740, 1619, 1805, 1645)` on [page 144](../../engineering/images/wsp887-144.png), **5.37** was deliberately changed to **5.87**. Both OCR engines and both reference readers had 5.37. Both visual profiles supported the planted error. The fitted 8 beat the 3 even under all six stability probes.

These two examples were selected after evaluation. They are useful for testing individual decisions. The denominator matters more.

## Locked population and scoring

The developer knew the count, grouping and catalog digest before freezing the verifier. The [lock](../../followup-lock.json) precedes both OCR runs and scoring. Nine scanned pages represent two publication series, three volumes and no prior InkProof test page. Of 795 candidate fields, 51 had a reading flagged for review and three had conflicting readings. The remaining 741 records all met the numeric grammar. No further exclusion was necessary.

The two readers were separate AI sessions of the same model family. Neither used these OCR captures or the verifier. The second read shuffled crops. The agreement filter selects easier examples and shared mistakes can remain. This sample does not establish human-verified ground truth.

### Which rankings carried over?

AP uses whole tie groups. All methods see the same locations. The visual profiles receive the image, IDs, boxes and claimed strings. The OCR controls score signed confidence on agreement or disagreement with that claim. The reader sum adds these two scores.

| Controlled trial | Fields | Planted | Original visual | Table | Without extra digit templates | Without point checks | PP-OCRv6 | Tesseract | Reader sum |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| USGS Water-Supply Papers | 524 | 105 | .937 | .932 | .929 | .922 | .970 | .515 | .955 |
| NACA Technical Notes | 217 | 43 | .854 | .923 | .913 | .839 | .842 | .574 | .917 |
| Combined | 741 | 148 | .907 | .927 | .923 | .898 | .942 | .515 | .936 |

The table profile beat the original on NACA and lost on USGS. Its pooled AP was lower than PP's. In 4,000 paired resamples of pages, the 95% percentile range for the AP difference from the original was −.007 to +.047. Against PP it was −.071 to +.063. The range for the difference from disabling the new point checks was +.009 to +.061. Pages in one volume are dependent, and there are only two series. These ranges describe sensitivity to page composition. They cannot establish a gain across new document families.

### Which targets survived?

| Prespecified criterion | Observed | Result |
| --- | --- | --- |
| Pooled AP ≥.90 and gain in each series | .927 with a loss on USGS | Missed |
| Precision ≥98%, recall ≥70%, wrong changes proposed ≤.5% of clean claims | 90/90, 90/148, 0/593 | Missed on recall |
| Decided accuracy ≥99% at ≥50% coverage | 284/285 at 285/741 | Missed on coverage |
| Removed point found ≥60%, false alerts ≤1% among intact mates | Any field alert on 428/505, 0/505 false | Met at field level |
| ≥30 shared errors, recall ≥50% and precision ≥95% | Eight shared errors, one detected, no false alert | Too few errors |

The original method raised 97 true and five false alerts. With the table profile, 456 fields were undecided, 195 supported, and one supported field was wrong. All 31 suggested replacements matched the catalog. Suggestions were never applied. Observing zero incorrect suggestions in this sample cannot establish future safety. At ranked 80% recall, expected inspection under uniform allocation inside boundary ties was 18.6% of fields with the table method, 18.3% with the original. This is a review budget proxy. No human was timed.

### Did the mechanism of interest work?

The paired target, as implemented in the pre-test [scoring code](../../followup.py), counts any alert on the field. This distinction matters.

| Method | Any alert after deleting a point | Point-specific alert | False alerts on intact mates |
| --- | ---: | ---: | ---: |
| Original | 487 | 0 | 6 |
| Table | 428 | 265 | 0 |
| Row registration control | 428 | 265 | Unmeasured |
| Gap control | 436 | 329 | Unmeasured |

All 265 specific table alerts proposed the original point at the tested location. That is **52.5%**, below 60% under a stricter mechanism-specific reading. None of those 265 alerts used the fully withheld cell. The simple gap method identified more marks. The trial provides no positive evidence of added value for row and column registration. None of the 505 points were raised. The omission priority left 125 comma trials with 90 table alerts, 111 unchanged controls and no sign trials. The paired deletion arm is all-positive at eligible sites. Its AP of one is algebraic and has no ranking interpretation.

### What happens on actual extraction errors?

| Submitted readings | Fields | Literal errors | Table AP | Original AP | Own uncertainty AP | Other reader's signed AP | Table true / false alerts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| PP-OCRv6 | 741 | 57 | .586 | .457 | .351 | .151 | 9 / 0 |
| Tesseract | 741 | 299 | .616 | .599 | .700 | .983 | 19 / 0 |

Seven of eight erroneous agreements among 437 nonempty agreements involved only spaces, including all four high-score discrepancies among 316 agreements. A number grammar spotted all seven. Of 430 agreements with valid syntax, just the **.4** case was wrong. Among 312 high-score agreements with valid syntax there were no observed errors, so recall is undefined. No pooled claim about confidently wrong readings follows from these counts.

## Reproduction

The [capture notes](../captures/engineering/) describe a local PP runtime failure after all pages were emitted, the identical repeat apart from timing, and commands for rerunning the study. All 10,374 field evaluations are present. The table scan took 61.05 s wall and 5.24 s process CPU time for the 741 controlled values, compared with 22.42 and 1.87 s for the original visual profile on this loaded Mac. These times sum the verifier calls only, without OCR, disk reads or detailed report export. The table pass includes a call to the original profile. No paid inference service was used.

A [separate implementation](../../reproduction/table.py) recreated 3,496 non-bootstrap values, including decision rules. The [Linux replay](https://github.com/nazeeh111/inkproof/actions/runs/50043095094) verified all 14 sheets at full pixel equality despite differences in each PNG's encoding. Its 3,496 checks passed and its five target decisions matched. That run used the original OCR captures. Its field ledger digest differed from the local one. A [second Linux run](https://github.com/nazeeh111/inkproof/actions/runs/50045210793/job/154277366494) compared [all 10,374 outcomes](linux.json) against the released Mac ledger. Every discrete decision, proposed text, warning and suggestion matched. Of the scores, 3,891 differed by at most 0.0000091 in absolute value. The controlled table AP agreed to 14 decimal places.

```sh
python -B -S -m benchmarks.reproduction.table
python -B -S -m benchmarks.reproduction.table --pr controlled table
python -B -S -m benchmarks.reproduction.compare_profiles runs/profiles
```

The last command expects the output tree produced by the [manual reproduction workflow](../../../.github/workflows/profiles.yml). The checker uses no SDK or OCR inference. Review and reproduction here are machine-assisted, with no independent human sign-off.
