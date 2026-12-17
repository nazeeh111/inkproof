# InkProof evaluation protocol · v1

This protocol precedes scoring any test family. File history preserves the first version. Record deviations, changes and their timing in the experiment log. A later test-informed change can be exploratory only, unless evaluated on a new, untouched split.

## Question

When given a source image and localized transcription claims, can an independent reviewer find consequential copy errors, including cases where extractors agree? The verification target is visible text. A document can print a wrong number faithfully. A corroborated rendering cannot establish the author's intent, the original Unicode encoding or the underlying fact.

The primary task is **field-level detection in printed numbers**. For a human or extraction system, an incorrect digit, sign or decimal can change a value. An error means a literal difference in the declared character set and scope. Report formatting-only changes separately when present. The auxiliary tasks test correction suggestions, uncertainty, provenance and structural relations. No headline whole-document accuracy.

## Independence and units

- Lock code, thresholds, data identities, split and exclusions before the first test run. A development family shares no pages, publication series or typeface used for synthetic tests with a test family. Report any family overlap with the renderer's font bank. Identify copies by hash.
- For the real track, select coherent blocks of historical or contemporary public records from multiple sources before running recognizers. Use externally provided, independently authored labels or blind second transcription from source pixels. Describe the actual reviewer type and disagreements. Quarantine unclear or disputed labels and publish counts. Never infer truth from the recognizer being tested. Report any single-read data separately.
- Generate a separate synthetic track with known text, unseen fonts and page layouts, physically varied blur, noise, subpixel placement, exposure and scale. Challenge with targeted loss of strokes and indistinguishable pairs. Keep clean text for scoring outside the verifier. Use fixed seeds and record generator versions.
- Use the same boxes for all methods in each localization-assisted comparison. Localization is supplied information. Prefer the same crop context for the recognizers. Separately test box perturbations and page-based input. Never turn a failed OCR read or abstention into a dropped observation.
- Process each test family without carrying calibration data or learned glyphs from other test families. Learning from unlabeled source pixels within a document is allowed. Exclude the target word and overlapping source patches from donor fitting. Never feed other systems' confidence or vote counts to the independent score.

## Trials

1. **Primary, controlled on real images.** In a deterministic, approximately 20% sample of eligible fields, replace one digit by a visually similar digit, omit or insert a decimal/sign, or transpose two unequal adjacent digits. Use a published seed and fixed mixing rule. Retain legitimate clean values. The independent engine receives the claimed text with no ground-truth alternatives. Also measure a forced-choice track with the original and altered reading presented symmetrically. No inference about natural error frequency.
2. **Natural.** Run at least two independent accessible OCR recognizers on the same held-out inputs. Score each recognizer's own claims. Compare against its own low confidence, another recognizer's disagreement and, where possible, a combination. Measure the subset with exact nonempty agreement on the same wrong literal. Tabulate confidence on its native scale and document any normalization. Define high reported confidence as at least 0.90 on both native unit scales. Give counts even if zero and do not extrapolate from a small subset.
3. **Synthetic and adversarial.** Repeat controlled trials across at least five previously unused typefaces. Evaluate blank paper, degraded glyphs, identical renderings, unrelated ink, systematic substitutions in the claims, and the effect of less precise boxes. Keep scripted cases and selected demonstrations outside aggregate natural performance.
4. **Structural checks.** Use separate, known paired examples for coverage, reading order, exponents, table position, diagram connections and extracted field binding. Distinguish a geometric consistency check from evidence of visual identity. Document negative and ambiguous cases. These are engineering checks unless independently evaluated on an annotated corpus.

## Comparisons and measurement

Report uninformative prevalence, global render disagreement, binary overlap, local visual alternatives, the full verifier and each accessible independent OCR baseline. Name approximations. Report execution failures, selection of baselines, and all ablation variants, including negative results. Compare a simple font fit to document adaptation, and unguarded score to conservative abstention. Reserve the winning method designation for genuine paired evidence.

- The primary ranking statistic is average precision (AP), using a single threshold per tied score, no arbitrary favorable tie breaks. Give precision–recall points, count of errors in the top 10% review budget with boundary ties prorated, and fraction of fields inspected to recover 80% of errors. These are workload proxies. Do not claim human time saved without a human study.
- Report flag precision and recall, support errors, decision coverage, selective accuracy, incorrect suggestions on clean fields divided by **all clean fields**, and exact correctness among suggested replacements. Denominators include abstentions for recall. Do not count an abstention as correct. No automatic corrections.
- Where an error probability is fit, use development-only calibration, report Brier loss, reliability counts and ECE with 10 equal-width bins on held-out data. No probability interpretation for raw margins, votes or robustness radii. Report distribution shift.
- Report paired 95% percentile bootstrap intervals using at least 2,000 draws resampling independent families as clusters. Publish per-family and leave-one-family-out sensitivity or equivalent. Small numbers of independent families limit external validity. No pooled per-token significance tests.
- Time cold setup and steady-state verification separately where feasible. Record tested machine, wall times, fields/s, peak memory when measurable, thread settings, and paid API cost. State exclusions.
- Reproduce from a clean checkout with a second reader, recording which artifacts were rerun, discrepancies and tolerances. Same-model review is provisional. State if independent human reproduction is missing.

## Decision criteria set in advance

| Criterion | Ambitious target |
| --- | --- |
| Real controlled scope | ≥5 independent families and ≥500 adjudicated numeric fields |
| Primary ranking | AP ≥0.90 and paired lower 95% bound on AP gain over the strongest available independent OCR or single-render comparator >0 |
| Safe alerting | ≥98% flag precision at ≥70% recall and ≤0.5% wrong changes proposed per clean field |
| Selective reliability | ≥99% decided accuracy at ≥50% coverage |
| Review effort | At least 80% of controlled errors found within 25% of fields inspected |
| Calibration | ECE ≤0.05 on the controlled real track under the frozen calibration |
| Throughput | ≥10 localized fields/s on one consumer CPU after initialization |
| Natural consensus | ≥30 distinct erroneous agreements, ≥50% detected at ≥95% precision on the agreement subset |
| Adversarial restraint | No decisive character preference on intentionally identical images with equivalent visible alternatives |
| Reproducibility | A second run agrees on every discrete decision with the pinned inputs and environment |

Report each as met, missed or unevaluable. Stronger claims require separate evidence. A technically valuable negative result is preferable to relabeling the trial.
