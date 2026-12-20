# Transfer of the trimmed midpoint rule

The earlier [three-family study](../results/scripts/) found an ordinary mid-height rule was right on 171/171 clean script locations. Two ink changes sufficed to overturn it on 135 of them. We then tried discarding the outermost two ink samples at each end. The resulting placement was correct on all 171 under all perturbations tested. This follow-up asks whether that apparent improvement transfers to real scientific print at lower resolution, particularly letter bases, signed groups and chemistry.

## Before disclosure

The preparer fixed a [sampling frame](SELECTION.md) by SHA-256 `0cd8679719cb8bd378437c1bca54665d32fd208c65c83b327f486ce4bbf1b60a`. The scorer has seen the broad design and publication identifiers, with no individual samples, labels, source files or outcomes from the study. No example from the earlier three publication families may enter. These are still born-digital typeset pages with supplied apertures. The renderer and publishers change. No claim about scans follows.

The preparer may make a matched arm with the same operand across all three script positions, and a harder arm with varied operands. Analyze them separately. Require full balance of labels and exactly the same pair of input boxes within each triple in the primary condition. Keep the alternative native boxes as an explicit shortcut check. Do not recenter or resize to improve scores. No text, position hint, contextual or metadata feature, or shared fit across fields. Use all selected records. Score both sets of apertures before the label join. Preserve predictions, errors and execution environment.

## Primary test

The method under test is `trimmed_position` with trim rule `budget`, K = 2 and shared inclusive cutoff interval 80–176. It trims two ink samples from each vertical tail regardless of the actual edit count. It can return a position only when the exact same label holds under every allowed cutoff and at most two flips of binary ink or paper membership anywhere in either aperture. It cannot identify the symbol or prove its mathematical meaning.

Require at least 12 complete matched triples and, separately, eight complete challenge triples. An arm below its minimum is unevaluable. Report a transfer success for an arm only with **all** these outcomes.

- At least 90% correct over all records, counting abstentions as misses.
- At least 98% selective accuracy and 80% exact recovery for each of the three locations.
- At least 75% of triples completely correct.
- At least 15 percentage points more correct-and-invariant records than the untrimmed midpoint with identical uncertainty.

No post hoc exclusions. A stable wrong answer is a failure. Do not average arms to meet a target. If either arm misses or is unevaluable, do not call the entire challenge successful.

## Comparisons

Run all the earlier comparators under the same geometry, including the original layout heuristic, ink-order fraction, center of mass, ink midpoint, ink bottom and box center. Include trim two with only threshold 128 and no flips as a descriptive ablation, 2% trimming with two flips, raw midpoint with the same flip budget, and the budget-trim rule and raw comparator with four flips. The four-flip rule trims four samples. A nonseparable nominal aperture causes the trimmed algorithms to withhold. Use fixed disjoint horizontal windows in the primary condition.

Report raw decisions, false supports and false flags for the three possible one-against-rest claims separately from positional accuracy. Report sensitivity by dropping each source article in turn, dropping entire triples touching that article. Give 4,000 paired triple resamples with replacement (seed 854) including differences in exact accuracy against the untrimmed bounded rule, nominal midpoint and best previous raw cue per resample. These are descriptive, particularly when symbols, fonts or source pages recur. Publish all missed targets and identify any misregistered or intrinsically ambiguous examples without changing the primary result.
