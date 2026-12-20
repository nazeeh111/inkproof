# A closed choice for PP-OCRv6 small

This exploratory supplement was designed after the [matched study](../matched/PLAN.md)
prediction lock, before unsealing the matched references or running these comparisons.
It leaves the original methods, success criteria and simple visual group unchanged.
The model receives the three correct digits. This tests how well it can locate a
known point under a two-position restriction. It does not measure open recognition,
candidate discovery or detection of a missing point.

## Fixed inputs

Use all 406 images in `order.txt` order. Accept only the matching opaque ID and
three ASCII digits from each line of `digits.jsonl`. Decode `views/<id>.png` over
white with the original reader. Verify the 80 × 44 extent and white surround.
Take exactly the half-open rectangle (12, 6, 68, 38). Use the pinned PP-OCRv6
small recognizer on that 56 × 32 crop with normal preprocessing, CPU batch one,
one thread. One model call per image. No pair linkage, ID features, adaptation,
page information, use of any other observation, labels or prior predictions.

## Three comparisons

For digits `abc`, preserve leading zeros and repeated digits. Run the
[existing CTC forward calculation](../ctc/likelihood.py) on the full output
of the [frozen reader](../extractors/recognize.py). Include blank index zero
and all padded frames. Sum all alignments in float64 log space. Discard the
greedy reading. No clean rendering, fitted weights, pruning, thresholds or
alphabet renormalization.

| Name | Position 0 | Position 2 |
|---|---|---|
| raised | `·abc` | `ab·c` |
| period | `.abc` | `ab.c` |
| pooled | `P(·abc) + P(.abc)` | `P(ab·c) + P(ab.c)` |

Use literal U+00B7 and U+002E. For each row compare the two log probabilities.
For pooled use log-add-exp at each position, since the two strings are disjoint
CTC outputs. The larger score wins. Exact ties, including two zero probabilities,
abstain. If a token is missing or ambiguous the affected style and pooled abstain.
The ledger stores raw scores in position order, encoding log zero as `"-inf"`.
Null scores indicate unsupported tokens. A null choice means unresolved.
Reject invalid inputs, model mismatches, malformed distributions and runtime
failures. Preserve failures and record any protocol deviations separately.

Seal the complete ordered predictions with SHA-256 before joining any labels.
Report all three variants on the matched study denominators. Count unresolved
fields as misses for exact recovery and require both fields correct for pair
recovery. Keep these comparisons separate from the registered simple group.
