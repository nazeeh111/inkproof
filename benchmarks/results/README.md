# InkProof · first frozen evaluation

[Protocol](../PROTOCOL.md) · [Operational choices](../STUDY.md) · [Frozen commit](https://github.com/nazeeh111/inkproof/tree/9dfbe4354949a7bd03cd80b0210fdd2bb0e195f1) · [Primary replay](../reproduction/README.md)

[Independent review and corrected artifact gap](../../docs/research/EXPERIMENT_AUDIT.md) · [Later confidence and grammar checks](alternatives.md)

## What happened

An independent visual review reached **0.854 average precision** on the primary controlled numerical task. PP-OCRv6 reached **0.851** given the identical positions. Across 4,000 paired publication-series resamples, the 95% percentile interval for the difference versus the strongest eligible comparator was **−0.052 to +0.081**. This experiment did not establish a superior ranking.

The clearest gain in point estimates came from adding the visual review to two OCR scores. The augmented ranking reached 0.916 on the primary sample. It uses OCR predictions and is excluded from the independent comparison. All methods receive localized regions. Controlled corruptions affect about one field in five.

| Field population | n | Corrupted | InkProof AP | Best comparator AP | Combined AP | Alerts correct / total | Incorrect suggestions on clean fields |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [Six publication series](primary/metrics.json) | 1,402 | 279 | .854 | .851 · PP | .916 | 191 / 229 | 16 / 1,123 |
| [CORD receipt photographs](receipts/metrics.json) | 924 | 182 | .763 | .930 · PP | .949 | 104 / 126 | 2 / 742 |
| [Generated sheets, eight fonts](sheets/metrics.json) | 2,160 | 432 | .849 | .994 · OCR stack | .997 | 294 / 338 | 28 / 1,728 |

The mixed results matter. In the generated test, turning **off** the document-specific typography fit improved AP from .849 to .890. On the primary task, turning it off reduced AP to .827. Different letterforms, repeated errors and segmentation failures make adaptation a potential source of harm. Estimates from the three populations answer different questions.

## Primary criteria

| Prespecified test | Observation | Disposition |
| --- | --- | --- |
| ≥500 adjudicated fields from ≥5 series | 1,402 fields and six series, with five clusters when weather is merged | Met within the declared annotation procedure |
| AP ≥.90 with a positive lower gain bound | .854 and −.052 | Missed |
| Precision ≥98%, recall ≥70%, wrong proposals ≤0.5% of clean fields | 83.4%, 68.5%, 1.42% | Missed |
| Decided accuracy ≥99% at ≥50% coverage | 95.6% at 61.6% | Missed |
| 80% recall by reviewing ≤25% of fields | 19.34% under expected allocation within ties | Met as a workload proxy |
| Expected calibration error ≤.05 | .0644, Brier .0759 | Missed |
| ≥10 fields per steady-state wall second | 12.64 wall, 285.42 per process CPU second | Met on this loaded machine |
| ≥30 wrong agreements with ≥50% recall and ≥95% precision | 32, 9.4% and 50% | Missed |
| Equivalent alternatives yield no decisive preference | [Five print fields and three equivalent-pair checks per field](restraint/README.md), all 15 undecided | Met on those cases |
| Exact pinned repeat | [4,206 / 4,206 identical rows](../reproduction/primary-equality.json) including all decisions | Met for a second engine run with fixed OCR captures |

The primary cohort combines [919 historical scan readings and 483 publisher text fields](../corpus/README.md). Historical screeners were two model sessions in the same family. Series independence is approximate, label uncertainty remains, and this is not a human replication. The [CORD supplementary set](../receipts/README.md) has its own human annotation process and [CC BY 4.0 credits](../receipts/NOTICE.md).

## Natural predictions

The shared-error endpoint uses **exact nonempty agreement** on a localized crop. A literal mismatch includes separator position and whitespace. The high-score subset requires each native score to reach 0.90.

| Source | Agreements | Wrong | True alerts | False alerts | High-score agreements | Wrong within high | Detected within high |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Published tables | 767 | 32 | 3 | 3 | 658 | 12 | 0 |
| CORD | 362 | 7 | 0 | 5 | 217 | 1 | 0 |
| Generated sheets | 1,734 | 4 | 0 | 44 | 1,360 | 1 | 0 |

The selected relay demonstration does not enter these denominators. In [a second blinded reading](reading-check/README.md) of 94 crops, some literal differences reflected the interpretation of spaces or conflicts with human labels. On the primary set, 12 shared discrepancies involved only spaces. The original results stand. The later experiments that respond to these failures are separate.

## Closed choice, localization and negative controls

[Pairwise sequence scoring](../ctc/README.md) is exploratory. With exactly two strings supplied, including the correct one, frozen InkProof preferred the correct string in 1,265 cases (90.2%), raw PP CTC in 1,323 (94.4%) and render-adjusted PP CTC in 1,324 (94.4%). [Counts and paired intervals](ctc/metrics.json) include all 1,402 fields. The render adjustment gained one correct decision.

The [published visual baseline](../vfv/README.md) yielded viewer AP .225 and export AP .218 using the common font bank. No runtime failures occurred. All 277 fields on the older quarterly scans became blank after its default processing. The [later contrast sensitivity run](vfv-contrast/README.md) removed all blank outcomes and improved viewer AP to .315.

The [sufficient rectangle analysis](../../docs/research/window.md) tested frozen comparisons, including those on which the verifier abstained. Of 1,326 pairs with the same strict preference under six probes, 1,321 admitted a certificate under all shared convex blends. The minimum area was proved in 1,135. Median area was 45.7% of the comparison region and 11.5% of the field on certified cases. The certificate-rate, optimality and area targets were met. Only 86 of 1,326 heatmap rectangles failed the six-vertex check (6.5%), below the predeclared 10% warning threshold. By comparison 1,279 of the smallest nominal-only rectangles failed a vertex. [Outcomes at zero and four levels of luminance tolerance](windows/summary.json)

**435 certified preferences were wrong**, including 370 where the engine abstained. In 92 certified cases neither reading was correct. A bound on two fitted templates is not an accuracy guarantee.

## Inspect the numbers

Each cohort directory contains a field ledger with one row per track and field, raw measurement metadata, precision–recall points and aggregate metrics. [Original captures](captures/) preserve reported OCR strings and native scores. The [VFV output](primary/vfv.jsonl) retains similarity components, search parameters and blank-image flags. No paid endpoint was used. The throughput target times only the primary independent verification loop, after the first page. It excludes setup, OCR, other comparators, image I/O, detailed evidence and reports. The large wall versus process time gap reflects a shared, heavily loaded Apple silicon host. Do not apply the rate to an unmeasured end-to-end workflow.
