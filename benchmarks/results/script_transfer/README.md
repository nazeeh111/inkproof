# A stable script position can still be wrong

**The trimmed midpoint rule did not meet the [registered transfer criteria](../../script_transfer/PLAN.md).**
On the challenge set it recovered 48 of 72 positions, withheld 23 and
made one stable error. Its 48 correct answers in 49 decisions give
**97.959% selective accuracy**, just below 98%. Only 8 of 24 triples
were entirely correct. The matched arm had 11 complete triples, one
short of the required 12. Its numbers are descriptive.

The [publisher panel](../../placement-panel/) covers 23 articles and
86 pages rendered at 150 dpi. Each field nominates a base and an operand.
Within a triple, the primary windows and image dimensions are identical.
One operand is raised, one lowered and one on the baseline. Only the
matched arm also fixes operand text.

## Registered test

| Measure | Required | Matched | Challenge |
| --- | ---: | ---: | ---: |
| Eligible triples | 12 matched, 8 challenge | 11 | 24 |
| Exact recovery, including abstentions as misses | ≥90% | 25/33 | 48/72 |
| Accuracy among decisions | ≥98% | 25/26 | 48/49 |
| Raised recovered | ≥80% | 9/11 | 15/24 |
| Lowered recovered | ≥80% | 7/11 | 15/24 |
| Baseline recovered | ≥80% | 9/11 | 18/24 |
| All three correct | ≥75% | 7/11 | 8/24 |
| Gain over untrimmed under the same uncertainty | ≥15 points | +75.8 | +66.7 |
| Verdict | All criteria | Unevaluable | Missed |

The challenge passed the size and gain requirements. It missed every
other requirement. The untrimmed bounded rule withheld every primary
decision, so the large gain measures recovery from complete abstention.
At the single cutoff of 128, the ordinary ink midpoint classified
67 of 72 challenge positions correctly. Imposing uncertainty after
trimming reduced the number of errors from four to one compared with
nominal trimming, while increasing abstentions from two to 23.

Following the earlier study, selective accuracy pools decisions within
an arm. The [metrics](metrics.json) also give it by true position.
Applying the 98% threshold separately would still fail. Among decided
baseline targets in the challenge, 18 of 19 were correct.

## Two counterexamples

- **[Mg₃](../../placement-panel/sealed/images/1a0c885a64e3caf0728e98bf.png).**
  The [article](https://doi.org/10.3390/ma13081942) marks the 3 as a
  subscript on PDF page 17. The g descends below the line. At cutoff 128
  the trimmed centers are only 2.5 pixels apart, below the 3.6-pixel
  displacement required by the rule. It consistently called baseline.
- **[pH](../../placement-panel/sealed/images/540c9e175e6dafd0ac36d7a8.png).**
  Both letters occur in ordinary text on PDF page 7 of the
  [article](https://doi.org/10.1371/journal.pone.0251273).
  The capital H sits five pixels higher by trimmed center than the
  descending p. The rule consistently called superscript.

Both errors persist at every shared integer cutoff from 80 through 176
with up to two ink or paper flips across both windows. Trimming discards
two ink samples from each vertical tail even when no edits are made.
Stability describes the geometric decision. Character shape can mimic a
change in script position.

The challenge had 12 abstentions from insufficient ink and 11 from
changing position. All eight isolated sign operands had insufficient ink
under some allowed setting. The [minus sign](../../placement-panel/sealed/images/2562a6d994af19fa8bd58fa4.png)
in one charge has a darkest grayscale value of 184, leaving no ink at
any registered cutoff. The matched arm had two insufficient-ink and five
changing-position abstentions. The [registration audit](../../placement-panel/sealed/REGISTRATION.md)
and visual review found no unresolved placement label or misplaced crop.
All selected records remain in the denominators.

## Comparisons

Each cell gives **correct / wrong / withheld / fully correct triples**.
Only the first two data columns determine the primary result. Native
rectangles follow the printed marks and can reveal their positions.
Budget trim discards four samples per tail in the four-flip condition.
The percentage rule discards 2% of the edited ink count per tail,
rounded down.

| Method | Matched | Challenge | Native matched | Native challenge |
| --- | ---: | ---: | ---: | ---: |
| Budget trim, two flips | 25 / 1 / 7 / 7 | 48 / 1 / 23 / 8 | 25 / 1 / 7 / 7 | 48 / 1 / 23 / 8 |
| Untrimmed, two flips | 0 / 0 / 33 / 0 | 0 / 0 / 72 / 0 | 29 / 0 / 4 / 7 | 58 / 1 / 13 / 13 |
| Trim two at 128, no flips | 31 / 2 / 0 / 9 | 66 / 4 / 2 / 18 | 31 / 2 / 0 / 9 | 66 / 4 / 2 / 18 |
| 2% trim, two flips | 0 / 0 / 33 / 0 | 1 / 0 / 71 / 0 | 29 / 0 / 4 / 7 | 58 / 1 / 13 / 13 |
| Budget trim, four flips | 12 / 0 / 21 / 2 | 35 / 0 / 37 / 6 | 12 / 0 / 21 / 2 | 35 / 0 / 37 / 6 |
| Untrimmed, four flips | 0 / 0 / 33 / 0 | 0 / 0 / 72 / 0 | 28 / 0 / 5 / 7 | 51 / 1 / 20 / 8 |
| Original layout | 27 / 1 / 5 / 6 | 57 / 1 / 14 / 12 | 27 / 1 / 5 / 6 | 57 / 1 / 14 / 12 |
| Ink order, two flips | 21 / 0 / 12 / 2 | 49 / 0 / 23 / 8 | 24 / 0 / 9 / 3 | 51 / 0 / 21 / 9 |
| Ink order at 128, no flips | 32 / 1 / 0 / 10 | 66 / 1 / 5 / 18 | 32 / 1 / 0 / 10 | 66 / 1 / 5 / 18 |
| Ink order, no flips | 30 / 1 / 2 / 8 | 58 / 0 / 14 / 12 | 30 / 1 / 2 / 8 | 60 / 0 / 12 / 14 |
| Ink order at 128, two flips | 30 / 0 / 3 / 8 | 61 / 1 / 10 / 14 | 30 / 0 / 3 / 8 | 63 / 1 / 8 / 15 |
| Box center | 11 / 22 / 0 / 0 | 24 / 48 / 0 / 0 | 31 / 2 / 0 / 9 | 68 / 4 / 0 / 20 |
| Ink centroid at 128 | 31 / 2 / 0 / 9 | 67 / 4 / 1 / 19 | 31 / 2 / 0 / 9 | 67 / 4 / 1 / 19 |
| Ink bottom at 128 | 30 / 3 / 0 / 8 | 61 / 10 / 1 / 13 | 30 / 3 / 0 / 8 | 61 / 10 / 1 / 13 |
| Ink midpoint at 128 | 31 / 2 / 0 / 9 | 67 / 4 / 1 / 19 | 31 / 2 / 0 / 9 | 67 / 4 / 1 / 19 |

Changing to native rectangles changed **zero** primary trim decisions.
Box center alone went from 24 to 68 correct on the challenge. The
untrimmed bounded midpoint went from zero to 58. Tight boxes constrain
where edits can occur and supply a cue to vertical position.

## Individual claims

A decision supports one claim and flags the other two. An abstention
withholds all three. Each wrong decision creates one false support
and one false flag on different claims. Counts below are for budget
trim with two flips, identical on both tracks.

| Arm and claim | True support | False support | True flags | False flags | Withheld |
| --- | ---: | ---: | ---: | ---: | ---: |
| Matched, raised | 9 | 0 | 17 | 0 | 7 |
| Matched, lowered | 7 | 0 | 18 | 1 | 7 |
| Matched, baseline | 9 | 1 | 16 | 0 | 7 |
| Challenge, raised | 15 | 1 | 33 | 0 | 23 |
| Challenge, lowered | 15 | 0 | 34 | 0 | 23 |
| Challenge, baseline | 18 | 0 | 30 | 1 | 23 |

## Sensitivity

Removing each represented article and every triple touching it left the
challenge below the threshold in all 23 checks. Exact recovery ranged
from 58.8% to 73.3%. The matched arm remained too small in all 18 checks,
with recovery from 61.9% to 87.5%.

The table shows the 2.5th and 97.5th percentiles of 4,000 paired
resamples of whole triples with replacement. Differences are trimmed
minus comparator, in percentage points. Each draw selects the best
simple cue anew from box center, ink centroid, ink bottom and ink
midpoint. The draws use seed 854 and triples ordered by set ID.

| Primary windows | Matched | Challenge |
| --- | ---: | ---: |
| Exact recovery | 54.5–93.9% | 55.6–77.8% |
| Difference from bounded untrimmed | +54.5 to +93.9 | +55.6 to +77.8 |
| Difference from nominal midpoint | −39.4 to 0 | −38.9 to −15.3 |
| Difference from best simple cue | −39.4 to 0 | −38.9 to −15.3 |

These are descriptive ranges. Articles, pages, fonts and symbols recur.
The study concerns nominated positions in born-digital print. It cannot
establish performance on scans, localization or character recognition.

## Reproduction

The [blind](blind.jsonl) and [native](native.jsonl) decisions and
[runtime](runtime.json) were frozen at commit
`f42b9253a9aad205d71147f22849d496163a37ff` before the label join.
[Every missed target](misses.jsonl) lists the source answer and the
actual call of each method that missed it. A null call means abstention.
[Full results](metrics.json) give all confusion matrices, claim counts,
article omissions and paired resampling distributions.

The [independent test](../../../tests/test_script_transfer.py) sorts literal
ink and paper positions and checks all five bounded midpoint variants
across 7,846 distinct cutoff states summed over the two tracks.
From the repository root, use an environment with the project installed
to check the frozen files and reproduce the report.

```sh
python -m benchmarks.script_transfer.analyze benchmarks/placement-panel/sealed benchmarks/results/script_transfer
```

For a fresh prediction run, use a new destination. The replica check
allows different timing and environment metadata and requires both
prediction files to match the frozen bytes.

```sh
python -m benchmarks.script_transfer.predict benchmarks/placement-panel/sealed transfer-replica
python -m benchmarks.script_transfer.analyze benchmarks/placement-panel/sealed transfer-replica --replica
```
