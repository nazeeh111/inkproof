# An extra mark on a new family of microfilm scans

Can count-constrained geometry tell whether a table entry has a separator, and if so where? The two answer types occur in this study with the same scan and crop dimensions. We care both about omitted marks and about **invented** ones. A disagreement is a reason for review. Correct punctuation cannot establish which digits were printed.

## Before looking at the images

The [preparer](SELECTION.md) selected human-corrected German Imperial Gazette labels, a screen and a sampling rule separately from scoring. Both releases and scripts are reproducible. The underlying PAGE transcription started with an automatic read, then went through two human correction passes. A separate visual machine reading checks agreement against the visible crop and can favor easier cases. Neither the correcting humans nor the screening process guarantee a flawless reference.

The scorer has received the source family, candidate and retained counts, instructions, format and hashes. The scorer has seen no pilot or test pages, crops, labels, scores or answers in this study. We know the panel starts with 600 positions from 13 spreads and retains 504 fields, including 213 intact pairs and 87 pairs with the same sequence of digits. Many crops touch another aperture or contain peripheral ink. The number of digits and the scan determine aperture shape. This is an internal holdout on another family, conditioned on localized, screened positions.

| Record | SHA-256 |
|---|---|
| Sampling commitment | `6ffe35cea6eb842d3cac0268987af8e90f9831da21a87f9e7024adebdb74c158` |
| Initial draw | `4a8d6db676b2b891a05d3cd37655b461249afe1fb538e4e59cfbcf08c3dfc02e` |
| Anonymous inputs | `cdfdec3c27e040812706a74a3ae2ff80627448f1b45703c5ce97581218d51d58` |
| Retained reference | `89b84b6451f4b7af68007fe2551ab63708d1abaa7fee1e88c6ddf9ea2fafb4c0` |

One unmodified source crop and the count of printed ASCII digits are the only predictive inputs. Do not read neighboring fields, supplied text, the digit skeleton, file name as a feature, pair membership or metadata. The study assumes two to six digits, either unmarked (0) or with a single internal period, comma or raised point after j digits (j from 1 to n−1). Leading and trailing marks are out of scope. Include every retained field. Unsupported inputs and runtime failures count as misses. Correct implementation or file-binding bugs transparently, never replacing a test field.

## Registered decision

Use the second border rule in [the geometry estimator](../../src/inkproof/punctuation.py). It recognizes lines at an outer edge if they have at least 92% coverage and reach the outer two pixels at both ends, then filters small components and thin boundary fragments. Call the sole lowest-cost placement on the Otsu image only if the second cost is at least **two** penalty units higher. Otherwise abstain. This rule is called `margin` in the output. Costs count missing stroke support, unexplained ink, span and mass penalties. They need not equal the number of realizable ink edits. The comparison is relative and has no absolute goodness-of-fit test.

Require **all** the following for success on this diagnostic.

- At least 90% correct positions on all 504 crops. Every abstention counts as a miss.
- At least 98% correct among explicit decisions.
- At least 80% exact field recovery in each of the two presence classes.
- Both positions correct in at least 75% of the intact pairs and separately in at least 75% of the 87 exact-digit pairs.

No comparison win is implied by meeting these targets. Only report an advantage in exact recovery over the conditional OCR decoder if the observed improvement is at least five percentage points and the lower endpoint of the two-sided spread-resampling interval for that difference exceeds zero. Report the same difference against the strongest of the three single-threshold simple geometry baselines, chosen **again** on each resample. No extrapolation to all printed documents even on a win.

## Controls on the same pixels

1. Raw projection counts occupied runs. If there are n, return unmarked. If there are n+1, use a unique shortest run only for an interior position. Compare the same rule on cleaned ink. A third control ranks connected components by height and checks small components between candidate digits.
2. Compare strict minima without a margin threshold, plurality across distinct masks, stability and multi-cue agreement as computed by the locked code. Include the old exact pixel model at default contrast, baseline style and K = 2 among the eligible positions, and separately its unique nearest class without the two-pixel requirement.
3. As a secondary evidence test, try to force n+1 separated runs from a minimum disclosure for K in {0,1,2}. Report how often this occurs on **both** classes. Stray ink and split digits can defeat the real-world interpretation even when the mathematical implication holds. For a marked answer also report the subset passing a minimum ordered pattern plus the full K = 2 model at the same location. No implication that an insufficient proof supports absence.
4. Read each input with Tesseract best English in single-line mode and PP-OCRv6 small with its usual greedy CTC decoder. For both strip exterior whitespace only, require exactly n ASCII digits with optionally one internal period, comma or U+00B7. A digit substitution does not count as a position error. Return no answer for any other output. Also report exact sequence recovery separately.
5. For the stronger PP comparison sum the path probabilities of **all** admissible digit strings and the three punctuation characters using the same frames. Weight paths according to the recognizer, without per-class renormalization or a corpus prior. Condition once on grammar membership. A strictly most probable position wins. Abstain on ties and zero total mass. Report multiclass Brier score, top-label reliability by tenths, ten-bin expected calibration error, errors with top mass at least 0.95 and rejected records. A model mass after this selection need not equal a probability of a correct reading.

## Denominators and dependence

Report right, wrong and unresolved among all, by presence, position, n, source spread and on the paired subsets. Count invented, missed and misplaced marks separately, along with pairs assigned two wrong placements. Report the exact same-digit, same-spread subset and distinct digit sequences. A deterministic rule using only shape and n cannot get both members of an opposite-presence pair with identical features right. Report its in-sample majority ceiling and the corresponding pair obstruction. Check boundary flags without excluding examples.

For descriptive uncertainty, resample whole retained source images 4,000 times with replacement (NumPy default_rng seed 8893), keeping together the two halves of each spread. Use the 2.5 and 97.5 percentiles of pooled field metrics. Also give the range leaving out each source in turn and dropping any whole pair touching it for pair metrics. No independent binomial trials or multiplicity-free significance claims. Publish wall and CPU time with environment, acknowledging shared hardware. Original predictions and OCR captures must be written and frozen by digest before the key is used to score anything. Run the analyses after that freeze.

## Development disclosure

We used 3,328 eligible, previously opened numeric boxes from five earlier panels. They include 588 unmarked examples, 1,014 periods, 900 raised points and 826 commas. The first line rule removed some printed ones as borders. In development the stricter border rule changed the two-unit margin result from 3,116 correct / 71 wrong / 141 unresolved to 3,190 / 61 / 77. CORD receipts contributed 58 of the 61 remaining errors. We knew these results before fixing this plan. See [the development harness](development.py), run with and without `--legacy`.
