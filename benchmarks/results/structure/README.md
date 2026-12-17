# Verifying a number’s place in a real table

**The boxes already answered most of the placement questions.** Both geometry controls solved all four tasks on the source boxes. InkProof met the four source targets, missed all four padding targets, and met both omission targets. In the omission test, ink localized fewer missing cells than the geometry rule and raised far fewer alarms on complete tables.

The [plan and runner](../../structure/PLAN.md) were [published before scoring](https://github.com/nazeeh111/inkproof/commit/aecd13919e450cccb240bc01a5a567efe0d72426). We used original ICDAR 2013 US PDF pages and the competition’s external XML cell addresses. We injected incorrect associations and deletions. We supplied table regions and boxes, so this test cannot estimate the accuracy of a table extractor or the prevalence of real reading-order errors.

The [eligibility audit](../../structure/eligibility.json) retained 1,198 interior numeric cells from 37 tables in 19 of the 40 US excerpts. All five cells in each neighborhood had to match the PDF text layer. That last screen alone excluded 1,450 of 2,648 candidates. Neighboring trials overlap and the largest excerpt contributes 316 centers. The excerpt mean gives each of the 19 excerpts equal weight.

## Placement and local order

A paired success requires support for the true claim **and** a flag on its corrupted counterpart. Abstention on either side fails the pair. Each count has denominator 1,198. The same-rule control applies the verifier’s decision thresholds directly to the supplied boxes. The simple control checks interval overlap for cells and increasing centers for order.

| Boxes | Injected error | InkProof | Excerpt mean | Same rules on boxes | Simple geometry |
| --- | --- | ---: | ---: | ---: | ---: |
| Source | One column | 1,196 (99.8%) | 94.7% | 1,198 | 1,198 |
| Source | One row | 1,198 (100%) | 100% | 1,198 | 1,198 |
| Source | Horizontal reversal | 1,196 (99.8%) | 94.7% | 1,198 | 1,198 |
| Source | Vertical reversal | 1,198 (100%) | 100% | 1,198 | 1,198 |
| Padded | One column | 591 (49.3%) | 53.7% | 474 | 1,195 |
| Padded | One row | 303 (25.3%) | 36.7% | 223 | 440 |
| Padded | Horizontal reversal | 921 (76.9%) | 81.3% | 1,197 | 1,198 |
| Padded | Vertical reversal | 727 (60.7%) | 67.0% | 488 | 1,198 |

The registered source target was at least 95% pooled per task. The two source exceptions came from the only two eligible centers in `us-010`. Their right-hand neighbors were on shaded backgrounds and the verifier abstained. This accounts for the lower excerpt mean on column slips and horizontal reversals.

The padding target required beating both controls per task. Padding added half a box height on one horizontal and one vertical side, with directions fixed by ID. InkProof beat the same-rule control on three padded tasks. Simple geometry won all four.

**Wrong rows can receive support.** With padded boxes InkProof flagged 532 wrong rows, abstained on 515 and supported 151. It also abstained on 603 true cell claims. The simple overlap control supported 758 wrong rows and the same-rule control supported 129. A higher paired score alone does not imply a lower false-support rate.

## Entirely missing boxes

Each of the 37 tables contributed one deletion and its complete control. The raster stayed fixed. A hit required a new proposal overlapping the deleted box by at least 0.50 intersection over union. A complete-control alarm counted against the target even if the source annotations had gaps.

| Measure | InkProof | Geometry gaps |
| --- | ---: | ---: |
| New localizations | 33/37 (89.2%) | 36/37 (97.3%) |
| Excerpt mean | 88.2% | 94.7% |
| Complete tables with an alarm | 1/37 (2.7%) | 14/37 (37.8%) |
| Total complete-control alarms | 1 | 51 |
| Unmatched alarms after deletion | 5 | 52 |

The targets were at least 30 localizations and at most one complete table with an alarm. Both methods localized 32 deletions. InkProof alone found one, and the geometry rule alone found four. More localized deletions came with a higher review burden in this setting. Processing time for a human reviewer was outside the experiment.

## What went wrong

These [diagnostics](posthoc.json) followed the registered run and leave the target decisions unchanged.

The row check divides the vertical distance between the value and its row anchor by their larger ink height. Padding can admit neighboring ink into both boxes, pulling their measured centers together and increasing that height. Of 1,198 padded wrong-row trials, 690 had both measured ink rectangles extend vertically beyond their source boxes and intersect another annotated box. These included all 151 false supports. Within those 151, the median height multiplier was 2.26. The median normalized row distance fell from 1.74 to 0.29.

Holding the wrong association and page fixed, restoring only the original column anchor left all 151 supported. Restoring only the value box or only the row anchor changed all 151 to abstentions. **Restoring both the value and row boxes made the verifier flag all 151**, even with the column box still padded.

The four missed deletions had best overlaps of 0.489, 0.404 and 0.181, with no proposal for the fourth. One number split into two short clusters. The single alarm on a complete control fell on a visible heading in `us-001/2/1`. Its [XML text entry](https://github.com/tabulapdf/tabula-java/blob/2cdf3b4fd3f7e921dca8cc6814cdd9316be40f0f/src/test/resources/technology/tabula/icdar2013-dataset/competition-dataset-us/us-001-str.xml#L1756-L1758) has a misplaced rectangle. The alarm did not overlap any supplied box. It remains in the complete-control tally.

## Recheck

A fresh download and second run produced byte-identical [claim rows](claims.jsonl), [omission rows](omissions.jsonl), [summary](summary.json) and [runtime record](runtime.json). A separate check reconstructed the 1,198 center identities and their neighbors from XML, the 37 deletion identities, all 16,772 simple-geometry decisions, and the pooled and excerpt-level comparisons. Both runs used the same [locked implementation](../../structure/lock.json).

After following the [reproduction steps](../../structure/PLAN.md#reproduction), run the [exploratory check](../../structure/posthoc.py) separately.

```sh
PYTHONPATH=src python -m benchmarks.structure.posthoc --data runs/structure-inputs --results runs/structure-replay
```
