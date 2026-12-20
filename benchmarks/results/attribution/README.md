# How much should a verifier trust the crop?

**Both registered methods fell short.** Treating ink that touches an edge as potentially foreign removed 37 of 39 wrong suggestions while retaining 84 of 108 correct ones. It still made two errors and reached only 14.33% coverage. A separate cleanup rule recovered 104 more positions than its unfiltered comparator. Its accuracy among decisions missed the target. Conditioning an established OCR decoder on the same digit count remained much more effective for recovering positions.

[Design](../../attribution/PLAN.md) · [Source sample](../../gazette-confirm/) · [Per-field decisions](fields.jsonl) · [Metrics and uncertainty](metrics.json) · [Independent rescoring](../../attribution/recheck/)

## What was actually new

The [earlier Gazette study](../separator/) supplied the development failures. In one example, part of a table line could play a digit. We relaxed the pixel constraints for every component of possible ink connected to the outermost pixels. An assignment may release any subset of those pixels to a neighbor. A placement must be unique across the union of all admissible assignments, and both the original and completely released crops must admit a fit. This can withdraw a raw decision. It can never replace one with a different placement. [Exact model](../../../docs/research/positions.md)

The [sampling and screening record](../../gazette-confirm/sealed/REPORT.md) starts with 6,554 eligible fields. Excluding the 600 earlier draws and 321 intersecting apertures left 5,633. The verified cache covered 2,273 on 13 already-used scans. The other 3,360 had no inclusion probability. We sampled 600 positions uniformly without replacement from the covered frame, before the screen. None overlaps an earlier crop or repeats its grayscale bytes. Within the new sample 68 pairs of rectangles intersect, involving 127 fields. No new publication or scan is being tested.

The [source paper](https://www.sciencedirect.com/science/article/pii/S2352340924002439) describes two human correction passes on a Tesseract-seeded reference. A separate visual machine screen flags possible disagreement or poor visibility. The **primary denominator keeps all 600**, including 90 that did not pass the screen. We score against the unchanged external labels. These labels refer to whole fields, which may extend outside a tested window.

The [design and code](https://github.com/nazeeh111/inkproof/commit/75262a7) preceded the [complete prediction lock](https://github.com/nazeeh111/inkproof/commit/60649ee). The four checksums in the scorer bind the input list, full release inventory, reference and prediction seals. They provide content identity. The sequence of access is a process statement.

## Results

The primary experiment permits an initial mark even though none is in the eligibility grammar. For those two methods a leading mark is always a wrong decision. The other methods consider only absence or an internal mark. Each method gets the correct number of digits. All methods allow arbitrary digit identities. Correct placement says nothing about a digit substitution.

| Decision method | Correct | Wrong | Withheld | Correct / all | Correct / decided |
|---|---:|---:|---:|---:|---:|
| Unrestricted point position, K = 2 | 108 | 39 | 453 | 18.00% | 73.47% |
| **Require stable ownership** | **84** | **2** | **514** | **14.00%** | **97.67%** |
| Projection | 251 | 37 | 312 | 41.83% | 87.15% |
| Connected components | 240 | 26 | 334 | 40.00% | 90.23% |
| Original penalty margin | 446 | 108 | 46 | 74.33% | 80.51% |
| Drop edge-connected components | 534 | 43 | 23 | 89.00% | 92.55% |
| Drop peripheral components | 552 | 15 | 33 | 92.00% | 97.35% |
| **Selected thin-fragment filter** | **550** | **26** | **24** | **91.67%** | **95.49%** |
| PP-OCRv6 greedy | 587 | 0 | 13 | 97.83% | 100.00% |
| PP-OCRv6 conditional | 598 | 2 | 0 | 99.67% | 99.67% |

**Ownership.** The rule retained 77.78% of the correct proposals and removed 94.87% of wrong ones, exceeding the 70% and 80% targets. It correctly located 34 marked fields and 50 plain integers, more than ten of each. Its 84 correct decisions among 86 fall short of 99%. Its 86 decisions fall short of 90, the 15% coverage threshold. The price of preventing 37 false proposals was withdrawing 24 valid ones. No changes are applied automatically.

**Filtering.** The selected filter gained 17.33 percentage points over the original margin rule. Exact recovery exceeded 90% overall and 80% in each class, with 262/267 integers and 288/333 marked fields. It fell short of 98% selective accuracy. The simpler peripheral filter did better, but it was not the registered choice. The conditional decoder exceeded the selected method by 8.00 points. Neither geometric method corrected either of its wrong placements.

**Screening changes the conclusion.** The thin rule makes 24 of its 26 mistakes on the 90 screen exclusions. Restricting the denominator to the other 510 gives 493 right, 2 wrong and 15 unresolved, enough to pass all heuristic gates. The ownership rule gives 76 right, 1 wrong and 433 withheld on this subset. All 510 conditional PP placements then agree with the external label. Reporting the subset alone would obscure the cost of difficult localization.

## Four useful failures

All four are on 1918_72_0794. The wider views are an exploratory check after unsealing. They add half the crop height on the left and right without changing any center pixels. Scores above use the original aperture only.

| Reference | Original aperture | Wider source | What happened |
|---|---|---|---|
| `5,27` | ![Tight 5,27](../../gazette-confirm/blind/images/206812a468d55d16758b30440f8860cb.png) | ![Wider 5,27](context/images/206812a468d55d16758b30440f8860cb.png) | A detached spot near the left is inside the crop. It takes the leading role at cost two. Allowing the border to belong elsewhere leaves the actual slot at cost five. |
| `8,35` | ![Tight 8,35](../../gazette-confirm/blind/images/d2f4d8c14c4cfc5ff91f89713706ace7.png) | ![Wider 8,35](context/images/d2f4d8c14c4cfc5ff91f89713706ace7.png) | The comma and 3 merge into one permissible shape. All three ownership tests give costs 0, 3, 3, 3 in the order absence, leading, after one, after two. The screen recorded no concern. |
| `4,28` | ![Tight 4,2](../../gazette-confirm/blind/images/8e31c404c44e2b9b4752d887805aa9ff.png) | ![Wider 4,28](context/images/8e31c404c44e2b9b4752d887805aa9ff.png) | Greedy OCR and the independent machine screen read `4,2`. With the true count forced on the narrow field, conditional PP placed the separator after two with .473 top mass. |
| `7,18` | ![Tight 7,1](../../gazette-confirm/blind/images/f069ac074d9b533d7b520eaa1b251640.png) | ![Wider 7,18](context/images/f069ac074d9b533d7b520eaa1b251640.png) | The last digit sits outside the tested crop. Both unconstrained readings returned `7,1`. Conditional PP chose after two with .652 top mass. |

The first two are geometric false suggestions with correct OCR. The last two are readings of an incomplete view. Both geometry checks abstained on them. See the [independent interval reconstruction](../../attribution/recheck/cases.log) and [complete field ledger](fields.jsonl). The location labels never identify the missing digits.

The [wider-crop experiment](wider/) reruns all 600 fields. It recovers both missing digits and introduces three new location errors with conditional PP. Literal matches fall from 570 to 522 under unconstrained recognition. The extra context is useful for review, yet a blanket expansion has a substantial cost.

## Two different uncertainties

Every covered position has inclusion probability 600/2,273. Equal weights make weighted rates the same as the unweighted ones. For a fixed population of N fields with M errors, the number x of errors in a simple random draw of n has mass

$$
\frac{\binom{M}{x}\binom{N-M}{n-x}}{\binom{N}{n}} .
$$

The [evaluator](../../attribution/evaluate.py) retains integer values of M whose upper and lower inclusive tail probabilities each reach 1/40. The equal-tailed intervals have at least 95% marginal design coverage under that sampling plan. For example, the 39 raw wrong proposals are consistent with 112–192 wrong proposals in the **2,273 covered positions**. The two retained errors give 2–24. These counts use all fields in the frame, including abstentions, and condition on the external references. No simultaneous guarantee across the 30 intervals is claimed. [Small-population enumeration](../../attribution/test_evaluate.py) and an [independent SciPy calculation](../../attribution/recheck/cross.py) check the inversion.

For sensitivity to scan composition, 4,000 paired resamples of whole scans gave central 95% ranges of 63.64–94.81% for retaining correct proposals and 90.48–100% for suppressing wrong ones. The latter has 3,999 defined draws. The remaining draw had zero raw errors. Ownership coverage ranged from 8.48% to 30.04% and selective accuracy from 91.49% to 100%. Thin-filter improvement over the original margin ranged from 3.90 to 33.26 percentage points. Its difference from conditional PP ranged from −17.67 to −1.30 points. Omitting one scan at a time gave 11.36–16.74% coverage for ownership and 9.47–24.69 points of improvement for the thin filter. Three scans contribute only one field each. These sensitivities do not provide independent replications.

### Reproduction correction

The [first Linux run](https://github.com/nazeeh111/inkproof/actions/runs/50657380962) regenerated the exact geometry digest and every field decision, then stopped on a byte difference in the derived statistics. The original reducer multiplied each scan by the same fractional sampling weight before floating-point matrix products. Canceling the common factor makes that product integral and the normalized bootstrap and omission ratios identical in both records. The [previous file](https://github.com/nazeeh111/inkproof/blob/dd960eec273221731f2a5f79d5943bb1410ec33e/benchmarks/results/attribution/metrics.json) differs in 487 weighted sensitivity values, at most 3.34 × 10⁻¹⁶ on the original Mac. No other value, threshold, record, numerator or denominator changed. The original prediction digests and strict file comparison remain in force.

## Reproduce

From the repository root, install InkProof with its development extras. Use fresh directories for new inference.

```sh
(cd benchmarks/gazette-confirm && shasum -a 256 -c --quiet INVENTORY.sha256 && python -B methods/audit.py)
python -m benchmarks.attribution.predict benchmarks/gazette-confirm/blind/inputs.jsonl runs/confirm 03eafd365459d8e8646507ca8a0161062895934096a023d249ff8bc24c8ec614
python -m benchmarks.attribution.evaluate --geometry runs/confirm/geometry.jsonl
python -m unittest benchmarks.attribution.test_evaluate
python -B -S benchmarks/attribution/recheck/score.py .
python -B benchmarks/attribution/recheck/cross.py .
python -m benchmarks.attribution.widen
```

The replay checks all 600 raw geometry records against the lock and uses the original PP ledger. For new inference supply [the pinned model](../../separator/CTC.md) and run the exact decoder below.

```sh
python benchmarks/separator/ctc.py --models "$MODELS" --inputs benchmarks/gazette-confirm/blind/inputs.jsonl --out runs/confirm/ctc.jsonl
```

The [original geometry run](runtime.json) used 11.34 process seconds for the combined methods, 209.58 seconds elapsed. PP and its two decoders used 22.25 CPU seconds and 433.88 seconds elapsed including startup. Both ran on the same heavily shared arm64 Mac. These timings are not directly portable.

The [source notice](../../gazette-confirm/NOTICE.md) applies to the original and enlarged windows. Credit Mannheim University Library and the [Reichsanzeiger-GT contributors](https://doi.org/10.5281/zenodo.10144428). All score comparisons are for transcription localization, independent of the semantic interpretation of the numbers.
