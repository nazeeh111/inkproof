# Same three digits, two places for the point

## Before unsealing

A location task can look easy if an integer column has a different width or if only one field type ever occurs for a given string of digits. The [atmosphere controls](../reproduction/DECIMAL.md) illustrate these problems. This is a prospective internal test of a harder **conditional** question. Given one isolated image of three digits and one raised mark, can a verifier recover the printed position when it is known only that the point comes first or follows the second digit?

A separate study preparer has completed selection, two shuffled readings and matching. Neither individual panel values, target crops, order, counts, attrition nor any model outputs have been disclosed to the predictor developer in this study. The 1873 archive was used in earlier work and one of the two target spreads had previously been downloaded and previewed. **This is the same series as development.** No unseen-family claim. See [the preparer's protocol](SAMPLING.md). Both readers are model sessions from the same family. They can be wrong together. The selection is conditional on their clear literal agreement, exact geometry criteria and availability of a disjoint match. Neither author-independent labels nor natural prevalence follow.

The preparer committed to 2,016 source slots. SHA-256 commitments to the manifests follow, each over the complete named file, including its final newline.

| Record | Digest |
|---|---|
| SELECTION.sha256 | `8087917e4a048de2e287613abba9b297d7e3d2022a7e307bb4929f434b1ed5c4` |
| READING.sha256 | `9ead22315aaa6965a4eef94aa55e2c7802456bf76f17dd422db9eb8c9da99144` |
| SECOND.sha256 | `20aa6817d27da9b7edb74f7220c58fe8eea3c0e473db3f70f1f4c69d1f29a1e9` |
| REFERENCE.sha256 | `0efcab0795408c59a146874333f68879ccb94e7868027c21988cb8865f08e6a2` |
| VIEWS.sha256 | `dce205c87785f2606136917f3299ddcb26cece4e2fae6c21921c43eb1b0016dc` |

Freeze predictions and all reader captures by digest before connecting any record to the key. Every method gets one image at a time in the same random order. No access to pair identities, column, month, coordinates, page, key or numeric context. Decoder workers may remain resident. Keep every prediction, failure and abstention. Use only opaque IDs for joining, never as features. Check the original image digests and all joins. Log corrections to the experiment separately.

## Primary rule

Discard only the synthetic white surround. On each 56 × 32 native window, extract the 2nd and 90th nearest-rank percentiles of byte luminance. Use the 40% and 66% points of this span (floor) as the last certain ink and first certain paper. Under insufficient contrast use the standard fallback in `position_set`. Compute exact minimum disagreements over arbitrary free choices between those levels. Freeze the vertical frame from certain ink. Search over the complete separated-column grammar in `positions.py` with three digits and raised-point style. No digit labels, font bank, templates or color hints.

Within **only** the two specified positions, decide if exactly one can be realized with at most two contradicted certain stored pixels. Otherwise abstain. This counts stored locations, including any replicated pixels, and is not a guarantee against two changes on the underlying scanner grid. Record separately what happens if we drop the two-slot restriction. It is quite possible that an unmarked reading or a third slot also fits.

Development used earlier Birr pages 18 and 19. Centered 56 × 32 windows on the original boxes supplied 276 three-digit examples with U+00B7 in these positions. We compared arbitrary byte cutoffs and relative bands. The exploratory 40–66% band (with interpolated quantiles) at budget two decided 262 correctly with no errors. The registered nearest-rank implementation and the preparer's centering can differ. We know that unmodeled white padding can destroy percentile-based contrast measurements. We saw all earlier studies before designing this one.

## Success criteria and falsifiers

Require at least **30 disjoint pairs**. Give a positive primary verdict only if all of the following hold on all pairs.

- Correct decisions on ≥90% of fields with abstentions counted as misses.
- ≥99% selective accuracy over explicit decisions and ≥90% coverage.
- Both positions correctly located within ≥85% of pairs, counting unresolved pairs as misses.
- At least 80% correct field decisions for **each** position.

Repeat the same four criteria independently on the exact measured-width subset, requiring at least ten pairs there. Label smaller panels unevaluable even if perfect. Report exact-width plus same-page separately regardless of size. Every deterministic function of the common digits alone has at most one correct field per pair. The same holds when also supplying the measured width in the strict subset. Covert index-dependent guessing is excluded from that observation.

Compare exact recovery (abstention counts as failure) with **every** prespecified simple visual comparator, not just the weakest one. Only describe a practically meaningful advantage over this group if the primary method passes, the absolute gain over the strongest of these is ≥5 percentage points and the 2.5th percentile of its paired gain over the best in each resample exceeds zero. This is a descriptive decision rule. It cannot establish population superiority. Report losses and successful simple controls prominently.

## Comparisons

- **Simple visual group.** Find the uniquely shortest vertical occupancy among exactly four horizontal runs under Otsu or the midpoint of the percentile span. Count a returned slot outside {0,2} as a wrong decision. In a third control, the first fifth of the ink span identifies a leading point if at most half the occupied rows occur there. Use five-neighbor majority on normalized, mean-subtracted intensities against the earlier Birr crops. Repeat on just the outer four rows and columns to diagnose residual spatial cues. These methods can exploit the layout. No training on the new data.
- Run PP-OCRv6 small and Tesseract LSTM with the previously published adapters. Also attempt Apple Vision revision 3 on macOS, reporting any platform failure. Score the native aperture and the white surround separately. The native aperture is primary for OCR. For position, accept exactly three ASCII digits interrupted or preceded by one period or raised point. A bare three-digit reading is an explicit incorrect absence. Anything else abstains. Also report exact literal words, dot-normalized matches, and unmodified nonempty exact agreements of two and three readers with and without a .90 floor on every native word score. Report how often the primary method finds the correct point among agreements with an incorrect point location, separating other transcription mistakes. No quota of natural OCR failures is assumed.
- Only after the shape model closes, give the unadapted whole-field renderer the **true three digits** and both readings. Run the pre-existing safeguards and the strict nominal comparison. Use a single isolated crop, no other fields. This is a test of reconstruction with privileged information.
- Ablate the tonal band, the integer and other position exclusions, the budget and replication handling. For the replication control, collapse exact adjacent duplicates with either phase independently along each axis, keeping edge fragments, and allow one collapsed location. Also test a shared unknown cutoff with zero drift and with integer drift one eighth of the chosen band (floor). Keep the original registration fixed. Report unthresholded unique minima separately from the feasible-set decision. A best fit can be far outside the model.

## Reporting

Give raw field, pair and unique digit counts. Include decisions, false proposals, abstentions, wrong resolution of both fields, review counts and runtime by method. These are suggestions for inspection, with no automatic corrections. Give 4,000 percentile resamples of complete groups by digit string using seed 8713, preserving all occurrences on both sides. Recompute the strongest simple comparator within each resample. Also remove each printed page in turn, dropping whole pairs touched. These sensitivity checks address different dependence structures. The four pages are related and the matches are conditioned on the realized collection. No independent field model or externally calibrated confidence is asserted.

The selection and model locks precede scoring. Evaluation code may be written after the prediction lock under these rules. All additional analyses must be identified as exploratory.
