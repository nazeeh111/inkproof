# Sampling and screening record

Open this record only after freezing predictions. See [the protocol](../PROTOCOL.md) for the prospectively fixed rules.

## Coverage

The local source cache contained **only scans represented in the earlier draw**. The new sample tests previously unused positions on the same scans. It cannot establish performance on a new scan or publication. The earlier experiment motivated the follow-up. Whole pages were publicly available to earlier work, and page-level typography and repeated observations can carry across the two panels.

| Disposition | Positions |
| --- | ---: |
| Originally eligible | 6,554 |
| Drawn in the earlier panel, including all earlier visual rejections | 600 |
| Other positions intersecting an earlier rectangle | 321 |
| Disjoint from the earlier draw | 5,633 |
| Disjoint positions without a pinned local scan | 3,360 |
| Covered disjoint population | 2,273 |
| Drawn here | 600 |
| Eligible and available but unselected | 1,673 |

The covered population represents 40.35% of the disjoint frame. The 3,360 unavailable positions have zero inclusion probability. They remain in the [coverage ledger](frame.tsv.gz). No inverse weighting can restore their missing outcomes. The local files were fixed in advance. The study acquired no further images. The pilot was outside the eligible frame throughout.

The fresh sample is a simple random draw without replacement from the 2,273 covered positions. Every covered position has inclusion probability 600/2,273, about 26.40%, and inverse weight 2,273/600. The joint probability for two different covered positions is 359,400/5,164,256. The weights are constant, so a simple field mean has the same point estimate as the design-weighted mean here. Treat the scan distribution as fixed for inference about these covered positions. A claim about generalization to other scans would require additional evidence.

## Intention to test

All 600 observations remain in the [primary catalog](labels.jsonl) and [anonymous roster](../blind/inputs.jsonl). The positions come from 13 scan images. None intersects a prior crop or repeats a prior crop's grayscale hash. The new draw has 600 distinct pixel hashes. Sixty-eight pairs of new rectangles intersect, affecting 127 fields. Intersections can include blank paper and ruled boundaries. Repeated printed values remain possible.

| External mark position | Primary | Screened subset |
| --- | ---: | ---: |
| No internal mark | 267 | 251 |
| After digit 1 | 229 | 169 |
| After digit 2 | 45 | 39 |
| After digit 3 | 59 | 51 |
| Total | 600 | 510 |

The visual reader inspected shuffled crops on 20 numbered sheets before unsealing the new reference comparison. The reader had previously viewed the earlier panel. No evaluated system was consulted. The [observation commitment](../OBSERVED.sha256) covers the exact visual readings.

The reader flagged 87 fields. Of these, 76 otherwise agreed and 11 disagreed or could not be read. Another three unflagged readings disagreed. All 90 remain in the primary denominator. The secondary screen withholds 74 of 333 marked fields and 16 of 267 plain fields, or 22.2% and 6.0%. That difference can materially change the mix of examples. Report the full sample first.

| Visual note | Fields |
| --- | ---: |
| Clear boundary rule | 193 |
| Separate peripheral ink | 246 |
| Potentially confusing foreign ink | 6 |
| Possible clipping | 49 |
| General uncertainty | 1 |
| Uncertain mark | 2 |
| Uncertain digit or count | 31 |

These notes overlap. The first two are descriptive. The [summary](summary.json) preserves the exact distributions of combinations, source clusters, symbols and dispositions. A flag is a judgment from one model-family reading. Neither agreement nor an upstream human correction guarantees an exact transcription.

## Provenance and replay

The earlier corpus inventory SHA-256 is `d43a1d25acfd5d5e459e9eb1f764a6c1aea915cb4110f3054445a15fafaf73ff`. It was checked in full before this sample. The [pinned earlier inputs](prior_digests.json) let a project-local replay verify the earlier ledger and image receipts. The compact package carries the [minimal earlier roster](previous.tsv), so external replay needs only the [public source files](originals.json). Original scans are not duplicated.

Hashes establish file identity. The fresh seed, sample and screen definitions, prior exclusions and source roster were committed before the draw. The image roster was committed before reading. The visual observations were committed before comparing references. Use the [offline checks](../README.md) to verify those files.
