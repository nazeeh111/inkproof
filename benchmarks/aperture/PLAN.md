# Prospective test of review priority across changing crops

## Decision to make

Can a reviewer find more **natural literal discrepancies** in a fixed amount of review by giving a proposed reading several chances to explain the pixels, with a separate geometric warning for omissions? We will recommend this ranking for further trials only if the primary gate below passes. Further claims require separate evidence. The tool will never change a submitted value automatically.

This plan covers an evaluation on historical public-domain scans and reusable transcriptions. It involves no experiment on human participants. The code, data and checks are for open research under the InkProof project's control. The research and implementation used AI assistance. No external investigator or participant has signed off on the study.

### What prompted it

On the [600-field development set](../results/aperture/development/) a field was sometimes read correctly with more context. Exposing both margins also destroyed previously correct readings. In another experiment, even a [one-level difference after resizing](../reproduction/READER.md) could change a digit. A source-only [boundary rule](README.md) isolated the two literal omissions in the development set but made additional false alarms. The eventual ranking, thresholds, interventions, rivals and examples were selected with the development outcomes available. The development results have no confirmatory standing. [Technical context and precedents](../../docs/research/ctc-window.md) include prior CTC wildcard and partial-label work. This is a targeted comparison with accessible local software, without a claim of priority or market coverage.

### What stays unseen

Use the entire [paired census](CENSUS.md), 3,360 previously unused fields from 37 different scans of the same publication. The analysis unit is a field. The primary panel is **Line**, with publisher-provided horizontal TextLine bounds. Formula is a paired sensitivity analysis whose dimensions encode the number of digits. No count field is passed to either decoder. Neither arm is an independent extraction of coordinates. Both inherit selection by human-corrected field labels, including the fact that each value is numeric. Print, measurements and fonts can recur between pages. These are new scans within one title, not unseen publication families.

The source preparer has access to PAGE-XML but runs no predictions. The prediction checkout, before the first inference, contains only blind fields, hashes, commitments, attribution and protocol for the new scans. The specialist investigating an ambiguous development digit uses only old pages. Capture the predictions, review priorities, thresholds and decisions before consulting the new keys. The paired arm IDs, source membership and original labels stay in their separate sealed packages until then. A timestamped public commit pins this plan, the implementation and the inputs before the new runs. The two data packages are unencrypted. This is a separation of work with auditable content identities. It cannot prove nonexposure to public material, including in model training.

The [before-inference review](REVIEW.md) strengthened the gate with a direct fixed-budget comparison and a separate OCR-only contrast. The [program lock](freeze.json) pins all research code used for these runs. Reader configuration checks compare execution mode, recognizer, model revision, preprocessing, language, correction policy, and library versions that affect those settings. Host build details, Python and Node patch strings, loading times and subsequent model scores are recorded separately.

## Inputs and interventions

Every reader gets the same upright, original grayscale crop for its main transcription. Retain empty responses, unrecognized symbols and user-visible variations in punctuation. Compare to the external text after trimming leading and trailing whitespace from recognition. Never strip zeros or internal spaces. The external labels have two rounds of human correction of Tesseract output, with possible residual errors and possible bias toward Tesseract. No relabeling or screening can change the primary scores.

Use PP-OCRv6 small with the fixed integer resizer and the original greedy token collapse to define the submitted reading. On each input also evaluate the four expanded views from [the five-view protocol](../../docs/research/ctc-window.md). All use exactly the same central source pixels. The original alone determines the token sequence whose support is queried. Its untrimmed tokens are kept for scoring support. Punctuation spellings are distinct. Empty or overlong greedy outputs have no support value and receive maximum review priority. Preserve all localized disagreements, including situations where the field extends beyond the available pixels.

The geometric challenger uses the original and wider pixels alone. It measures the minimum number of pixel conflicts against four possible explanations for the original cut. Keep its published cutoffs, morphology and allowance fixed. A warning on a side requires more than floor(height / 10) disagreements. Unavailable sides cannot warn. A missing score sorts as zero for this source-only comparison. No warning is an abstention.

### Primary ranking

For a claim with support, let $s$ be the largest of five masses. On the original use the strict CTC probability of the entire greedy sequence. On each expanded image use the CTC probability of seeing that sequence as a contiguous substring, allowing arbitrary exterior emissions. This last event is a union over possible splits, counting a path exactly once. Rank by $1-s$ descending.

Give a field priority 1 if **all** the following hold, regardless of that score.

1. The original reading contains ASCII digits with at most one internal `,`, `.` or `·`. The white-margin control repeats it.
2. Revealing just one margin prepends or appends one or more digits on the corresponding side while retaining all other characters exactly. Both revealed margins yield exactly that same new reading.
3. The opposite margin alone retains the original. The geometric test warns on the side of the extension.

This is the fixed [priority function](../../src/inkproof/context.py). A recurring extension is a reason to inspect a possibly clipped field. It is not an instruction to append the digits. Both strings and the evidence remain available. A blank or unsupported recognition is reviewed at priority 1 even if the recorded empty string is repeated.

### Rival explanations and tests

- A recognizer may be internally uncertain already. Compare one minus its original mean and minimum rounded glyph scores and one minus the full original CTC mass. Compare with the strongest of the three, recalculating that maximum in every scan resample.
- A displacement on the input grid alone may help. Use only the original literal mass and the white-margin substring mass (`substring_paper`). The latter sees **no additional source content**. If its score matches the five views, a contribution from real additional context remains unestablished.
- A neighbor may introduce extra text. Compare full-string, bounded-window and unrestricted substring events holding all five views fixed. Compare their most favorable, least favorable and mean supports. Also test only the original plus the wide view and omission of the joint view.
- A suffix match can conceal a real omission. Remove the geometry override (`substring_best`). Compare all repeatable extensions with those that pass the side warning. Evaluate the warning, continuous boundary score, contact, overlap, bare margin and horizontal offset as separate image-only tests. Compare to a Boolean change with white padding or both margins, and the number of changed reads. Record the minimal sufficient exposure of the wide text relative to paper, including joint dependence.
- Separate readers can share errors. Compare to disagreement with Apple Vision or Tesseract and disagreement with either. Compare reader conflicts weighted by that reader's native score, using zero for missing confidence. Compare a numeric grammar and the earlier geometry-plus-PP heuristic. Also report literal accuracy and empty reads of all readers. As an additional costly comparator, request OpenBMB Jev on each original Line crop and the original PP reading with the same rendered comparison, pinned weights, probe gate and options as the [previous study](../jev/PROTOCOL.md). Use one minus class-1 score for ranking. Report an additional common-support calculation excluding empty claims and font placeholder warnings. The [projection](JEV.md) retains all pixels and uses the unaltered Tinos rendering even if it produces a placeholder. Jev sees only the central crop. Control for extra pixels with the paper-only version. Report its separate throughput. Do not attribute differences solely to visual architecture.
- Line quality may dominate. Report the identical procedure on Formula, within-field transitions and the scan distribution. Splitting the same fields into two rectangles does not double the sample size.

## Scoring and success gates

Keep all positions. A discrepancy is a trimmed original PP reading unequal to the literal reference. It is a disagreement with a specified source, independent of the truth of a number in the world. The methods rank those same discrepancies. Report noninterpolated average precision (AP), summing precision times recall increments at **distinct** thresholds. Report costs at 1%, 2%, 5%, 10% and 20% of fields, rounding review counts upward. Resolve queue ties by opaque ID in ascending order. Show expected hits under random ties and the range of possible hits. Also count full tied groups required for 50%, 80% and 90% recall. These are numbers of fields opened, without a measured human time or fatigue model.

### One primary decision on Line

All five conditions are required.

1. AP at least 0.60 with at least 30 literal discrepancies.
2. AP at least 0.05 higher than the best of the three original PP scores.
3. The lower endpoint of the paired whole-scan sensitivity range for that difference is strictly positive, with a defined difference for at least 3,800 of 4,000 draws.
4. At least 60% recall in the first 10% of reviews.
5. Strictly more discrepancies found in the first 336 reviews than the strongest of the three original PP queues at that exact budget. Compare actual counts under the frozen ID tie rule, separately from AP.

The magnitude target is practical. One tenth of the workload should recover at least six times the yield of uniform sampling on these records. A difference of five AP points is large enough to discourage a more costly workflow based on a rounding change or small favorable fluctuation. Thirty positives is a floor for this internal decision, not a sample size calculation for other populations. Missing positive denominators count as insufficient evidence.

### Secondary questions with separate conditions

- **Does the full intervention improve over white margins?** Require a gain of at least .03 AP over `substring_paper` and a positive lower scan-sensitivity endpoint. A pass on the primary decision alone cannot establish this.
- **Does real context help the OCR test alone?** Separately require the same .03 gain and positive lower endpoint for `substring_best` minus `substring_paper`. This comparison excludes the geometric override on both sides.
- **Is the geometry override useful?** Require at least ten repeatable, corroborated extensions on Line, at least 90% correct alternative strings among them, no more than one originally correct reading harmed and a positive AP difference against `substring_best`. Report every triggered case. Smaller totals remain anecdotal.
- **Selective use.** At raw priority ≤.01, ask for at least 70% coverage and at least 99.5% literal accuracy among those retained. The cut was motivated by the development set. It is not a risk guarantee.
- **Strong agreements.** Among nonempty PP and Vision exact agreements with both scores ≥.90, require at least 20 literal discrepancies to judge this question. Evaluate their recall in the **global** first 10% queue. Require at least half of these errors caught while opening at most 10% of the agreement group. Also report the three-way intersection, with and without all three scores ≥.90. Native confidences are incomparable across readers. Empty or multi-fragment observations without a single score cannot qualify.
- **Calibration.** Show raw score diagnostics for the seven named scores in [metrics.py](metrics.py) and independently for their [development-fitted mappings](curves.json). Use Brier score, log loss floored at $10^{-12}$, ten equal-width bins for absolute calibration error (ECE) and thresholded coverage at .005, .01, .02 and .05. For the mapped priority require ECE ≤.02 and lower Brier score than mapped mean confidence to describe an improvement. The mappings use approximate equal-count bins, half a pseudocount per class per bin and adjacent pooling to enforce monotone risk. They stay frozen regardless of the new prevalence.

Treat these as diagnostic decision rules. No combination substitutes for the primary decision. No familywise statistical inference, optimality, superiority to all readers or automatic correction is claimed.

### Other outcomes

Report exact short reads (nonempty proper prefixes or suffixes), altered numeric values when both strings parse, discrepancies that change the value or produce an unparsable reading, zero/nonzero changes, and a factor of ten or more between positive parses. Interpret any one internal comma, point or middle dot as decimal **only for that sensitivity analysis**. Do not infer units, order of magnitude or consequentiality when the notation could be a thousands separator. Show the counts requiring only a change of mark and those unsupported by the text grammar. Report absolute counts of simulated fixes, original readings damaged, still-wrong replacements and net change for the published substitution policies. Skip a replacement if its string is empty or unchanged. No simulated change edits a source file or study reference.

### Uncertainty, capture and deviations

The panels are a census of the fixed uncovered frame, so the descriptive metrics need no sampling adjustment for that frame. Results can be dominated by a few scans. For each arm resample the 37 complete scan IDs with replacement 4,000 times using NumPy PCG64 seed 81927 in sorted scan order. Keep methods paired within each draw. Use order statistics at ranks 100 and 3901 for 4,000 valid draws (round the lower 2.5% rank up and reflect it for other totals). Exclude only undefined ratios and count all exclusions. Give leave-one-scan-out ranges. These are sensitivities to composition. Shared typography, overlapping crops and nonrandom scan selection preclude treating them as independent replications.

The stopping rule is the complete roster on both arms. Check identities, pixels, versions and settings before comparing to labels. Split PP recognition into alternating halves for computation only. Preserve timings including setup and parent-process CPU separately. The latter omits child processes used by Tesseract and Apple Vision. A failed request is not an empty string. Retry incomplete jobs on the same inputs without consulting any key. Do not score partial captures as complete. Keep raw prediction artifacts, including duplicates if retries disagree, and record deviations. Score Jev after the PP claims are sealed and before consulting either key. Send no answer or contextual margin to that reader. Empty claims have no meaningful comparison and receive maximal review priority in its full-roster diagnostic. If an unsupported claim cannot be rendered, retain it separately, report coverage and compare on common support as well. A failed model replay remains missing evidence. Hash receipts show data identity, not external validation.

After sealing predictions, report every gate, including failures. Any subsequent correction to a rule, new filtering, disputed interpretation or model revision is exploratory and must remain separate. The decisions govern research reporting only. Independent adjudication, real review times and different document families are needed for adoption claims.
