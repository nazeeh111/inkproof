# Did the exponent move?

The verifier has to distinguish a raised, lowered or baseline operand next to a base. This tests the position of named marks. No letter or digit classification is needed. A raised mark may represent an exponent, footnote, chemical charge or other notation. No claim of mathematical equivalence follows.

## What was known

A preparer selected two textbooks and journal articles with author-supplied markup and published PDFs. The preparer uses the markup to assign script position, then checks registration with the actual PDF. The preparer has no verifier scores for these cases. The verifier developer knows this design, the publications, the use of a 216 dpi renderer, the proposed schema and the sampling limits. No individual examples, answers, realized sample sizes or measured outcomes have been disclosed to the verifier developer for this panel.

| Record | SHA-256 |
|---|---|
| [Selection](SELECTION.md) | `cddcc59a568ccc66521c3f5b9197ad1601f3b34d6131ee47b948df0ceb994336` |
| Source manifest | `f5ed5a05ed29cafbea5a96b122427a0c42895a771ddfcffdec2736f39720c752` |

The primary panel contains matched triples. Within one publication family the same digit occurs in three positions. Each example in a triple gets the same image dimensions and the same two horizontal apertures, with a full common vertical band. A function of the boxes and operand alone cannot distinguish the three. Native character bounds are a separate, secondary input condition. A supplemental arm uses powers of ten, including multi-digit and signed operands if available. The base and operand are nominated. Any clipping or glyph from a neighbor can matter.

## Registered decisions

Call each method separately on an anonymous grayscale rectangle and its pair of boxes. No candidate text, document ID, font metrics, matching information or implied semantic role. Execute and hash the full common and native prediction files before releasing the reference to the scorer. Retain every registered sample.

1. **Primary**. The proportion of pairs of ink pixels for which the right operand is higher than the base, giving ties half weight. Equivalently this is a normalized Mann–Whitney statistic on vertical coordinates. No independence or significance test is implied. Find both sharp endpoints under a shared 8-bit threshold from 80 through 176 and arbitrary insertion or removal of at most two ink pixels total. A region that could become empty abstains. An interval entirely at or above 2/3 gives super, at or below 1/3 gives sub and within [3/8,5/8] gives baseline. Otherwise abstain. These cutoffs are engineering choices fixed here. They do not define the mathematical meaning of a script.
2. **Previous profile**. Evaluate the existing layout rules for every position. Accept a position only if the rule supports it. Include an abstention on unavailable geometry.
3. **Simple controls**. Compare the vertical centers of supplied boxes, then the centroid, ink box center and bottom of each glyph at threshold 128. For each cue, predict by signed shift normalized by base height. A shift of 18% upward or downward suffices, else baseline.
4. **Ablations**. Remove the edit allowance, threshold range, or both, holding classification fixed.

A nonseparable horizontal aperture causes the new rule to abstain. If a programming fault prevents the full pass, preserve the failing record and disclose the change before scoring.

## Test and limitations

Require 20 triples across at least two publication families. On the primary common-band input, aim for ≥90% exact positions with abstentions counted as misses, ≥98% selective accuracy, ≥75% complete triples and ≥80% exact recovery for each position. Require all four rates. For powers of ten require 15 supplemental examples and ≥90% exact recovery, counting abstentions as misses. A smaller test is unevaluable. Classifying everything as superscript is a perfect control on this latter arm. Report that explicitly.

Report wrong supports, undecided fields, accuracy and full-set recovery by method. Interpret a change from a non-baseline truth to baseline as flattening and its reverse as an invented script. Report each correct and incorrect local claim response. For paired sensitivity use 4,000 draws with replacement of whole triples (seed 854), retaining all methods together. Resample the differences in exact accuracy against both the earlier layout rule and the best simple control within each draw. Show results by family and when dropping any one family. Do not infer independence of triples or populations of books. A heuristic can outperform the bounded method even if the bound itself is exact. The sample is curated, clean and conditional on localization.
