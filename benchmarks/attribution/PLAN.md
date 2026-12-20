# Testing attribution on disjoint Gazette fields

This is a second internal sample from a publication used in development. The [sampling protocol](PROTOCOL.md) and the metrics below precede scoring. All predictions must be sealed before inspecting new readings, labels, weights or individual images. The selection code and an anonymous projection come from the preparer. No unseen-family claim is possible.

**Question.** If an edge-connected stroke might belong to the neighboring cell, can the verifier withhold unsafe suggestions without discarding most correct ones? Unlike the first panel, keep the entire draw including unreadable and disputed examples. Report the independently screened subset separately.

## Development disclosure

On the opened 504 fields we saw that every false alert from a separate short-start test had at least one peripheral note. In one aperture a line beside 750,7 counted as a digit. We then tested *all* placements under the exact pixel model at K = 2, including a leading mark even though the eligible truth has none. There were 110 correct, 32 wrong and 362 unresolved. Allowing alternative ownership for all possible ink connected to the outermost pixels, and requiring compatibility at both endpoints, retained 89 correct and no errors. Checking the outer two and four pixels gave 89 and 72 correct respectively. These were post hoc. We chose the least invasive rim of one.

As a separate engineering challenger, we explored seven Otsu cleanup variants followed by the previous penalties, component and projection cues. The previous two-unit margin had 401 correct and 69 wrong. Removing components touching the outer edge reached 479 correct and 11 wrong. A filter targeting only thin peripheral fragments gave 478 correct and 9 wrong. We selected that filter for the heuristic comparison. The earlier conditional PP decoder had 503 correct, 1 wrong and no abstentions. We saw all these outcomes before this commitment. No later change to a threshold or role definition may count as a registered result.

## Primary decision

Use a fixed estimated body, baseline point zone and the standard cutoffs, and permit two contradicted stored pixels. Ask about **absence and every slot before a digit**. A leading mark can only count as wrong on this selection. The raw method returns a placement only on unique compatibility. Compare it with the attribution envelope in [contamination.py](../../src/inkproof/contamination.py).

Admit possible ink connected through eight-neighbor steps to any edge. Keep a suggestion only if the full crop and the fully released region each admit a fit, and the union of compatible placements over every partial attribution contains exactly one position. Never promote an original abstention. This method should be compared on coverage and false proposals, separately from forced guesses.

Require all of these gates on the full draw. If fewer than 300 fields can be enrolled or the raw method makes fewer than 10 wrong proposals, report the relative test as unevaluable.

- Retain at least 70% of the originally correct proposals.
- Remove at least 80% of the originally wrong proposals.
- At least 99% correct among decisions with at least 15% coverage.
- Retain at least ten correct marked placements and at least ten correct unmarked placements.

Show every count on the draw and the corresponding inverse-probability weighted rates for its covered population. Require the rate gates on both. Use no substitution, prevalence rebalancing, exclusion of disagreements or independent-field significance claims. Stratify by mark, digit count, boundary note, scan and visual-screen outcome. For uncertainty give leave-one-scan-out ranges on the complete sample, and 4,000 whole-scan bootstrap sensitivity draws with seed 5781. Report the number of valid draws for ratios with empty denominators. These are sensitivity checks alongside the design weighting. The scans are neither random draws of families nor independent sources of digit styles.

## Comparisons

On the same samples also score the original one-threshold margin, the three filtered versions (drop edge components, drop solely peripheral components, and the selected thin-fragment filter), the simple projection and connected component cues, PP-OCRv6 greedy and PP-OCRv6 conditional on the supplied count. Treat all of these as separate comparison methods. They use the supplied n with unmarked or internal positions only. Every unrecognized output, tie, low-contrast or size refusal counts against exact recovery. Preserve any execution failure and do not score a partial ledger as complete.

For a useful heuristic gain require a five-point improvement in exact recovery of the selected thin-fragment filter over the original two-unit margin, at least 90% exact, 98% selective and at least 80% exact within each presence class, again requiring raw and weighted rates. Do not infer a gain over conditional PP from a gain over the earlier geometry. Give raw counts and absolute differences to that stronger comparator separately. The primary attribution rule is designed for abstaining verification. Its success cannot substitute for this test.

The position target ignores the digit identities. No promotion to automatic correction, even if a gate passes. Publish commitments, raw results and the original sampling probabilities. Precommitted plans establish what was intended. A digest alone does not prove that an answer was hidden.
