# Six paper paths contradict the fitted 8

In [Water-Supply Paper 887](../engineering/README.md), both OCR systems and two model readers read **5.37** at `wsp887-144-r14c04`. The table profile supported the planted **5.87**. All six squared-error probes favored the fitted 8. Inspecting the paper between its strokes reveals a conflict.

The [registered digit](../../src/inkproof/demo/opening.json) occupies 16 × 25 pixels. Across the fitted pair and seven packaged faces, 39 sites must be enclosed paper in the 8 and exterior paper in the 3. Six disjoint white paths leave those sites through the scan’s left edge. Three paths can be chosen entirely within paper shared by all the tested 3s.

| Fixed question | Exact answer |
| --- | ---: |
| How many paper pixels must darken to seal all protected sites? | 6 |
| How small can one rectangle containing those repairs be? | 1 × 8 |
| How many source samples force six repairs despite arbitrary hidden pixels? | 45 |
| How many nonseed samples are needed if all six routes must start at different sites? | 46 |

These are conditional statements about registered images. An actual damaged 8 can also require six repairs. Read the [proof, assumptions and failure conditions](proof.md).

## Verify from the repository root

The first four commands use only Python 3.10 or later and the supplied evidence. The sparse check alone proves sufficiency for the stated seed set. Adding the full opening checks the sample values and proves optimality against the original source crop.

~~~sh
python -I -S tools/check_opening.py src/inkproof/demo/opening.json --comparison examples/wells/comparison.json
python -I -S benchmarks/openings/check_disclosure.py benchmarks/openings/disclosure.json
python -I -S benchmarks/openings/check_disclosure.py benchmarks/openings/disclosure.json --opening src/inkproof/demo/opening.json
python -S -m benchmarks.openings.evidence
~~~

Add `--inspect 1778 1627` to the first command to audit one absolute source coordinate across every view. The last command rebuilds the minimum-cost paths and the alternative strip repair. Add `--strip repaired.json` to save that proof to a new file.

With the project [installed](../../README.md), these commands test actual scans, exhaustive small grids and the released cohorts.

~~~sh
python -m unittest benchmarks.openings.test_openings -v
python -m benchmarks.openings.study
~~~

For a shorter run, append `engineering` to the study command. The [replay](study.py) verifies image hashes and checks the catalog hashes, input ledger hashes and counts in [results.json](results.json). Use `--output new-results.json` to write a separate run. No OCR installation or remote service is needed.

## What transferred?

**Exploratory analysis after scoring.** We saw the failing case before choosing the geometric checks. We added the shared-route requirement after inspecting a damaged 8. The registration controls followed receipt failures. The thresholds and controls have no prospective validation.

For a queried digit A and its best other fitted digit B, let k be the least number of darkenings outside the protected seeds needed to close all source exits. The main diagnostic requires k ≥ 2, 8k ≥ mark height and at least one source exit entirely white in every B view. Any qualifying digit challenges its field.

| Cohort and prior profile | Clean fields with a tested digit | Clean fields challenged | Planted errors challenged | Already flagged among those |
| --- | ---: | ---: | ---: | ---: |
| [Engineering](../results/engineering/README.md), table | 688 / 741 | 0 | 7 / 148 | 3 |
| [Primary](../corpus/README.md), table | 1,316 / 1,402 | 0 | 11 / 279 | 11 |
| Primary, original | 1,316 / 1,402 | 0 | 11 / 279 | 10 |
| [Generated sheets](../sheets/README.md), original | 1,887 / 2,160 | 0 | 16 / 432 | 14 |
| [CORD receipts](../receipts/NOTICE.md), original | 593 / 924 | 11 | 2 / 182 | 2 |

The one wrong support challenged was the planted 5.87. No correct support in the scored tracks was challenged. The diagnostic missed every other wrong support, including both original primary digit errors from Tesseract and all three wrong supports on generated sheets. It challenged no natural OCR errors on engineering. Primary appears twice on the same images. Do not pool those rows or the dependent OCR tracks.

A **challenge** here is a slot-level diagnostic, irrespective of the prior status. The [guarded profile](../../src/inkproof/guard.py) considers a supported field’s actual comparison and additionally checks for a universally dark crossing. These counts cannot estimate that profile’s accuracy. This experiment changes no ledger, field decision or suggestion.

## Two ways the assumption breaks

**Typeface and damage.** The 8 in the clean reading 184.9 at `wsp887-120-r15c05` has a broken bottom stroke. It requires six darkenings, but none of its exits agrees with all the rival 9s. At `tn2474-36-r21c02`, an open-top 4 has four source exits and three shared exits from a single protected site. Removing that site destroys every exit. A height cutoff of one ninth instead of one eighth would mistakenly change five such 4s. Requiring two entirely disjoint routes, including their starts, tests survival of any single paper-pixel loss without a height cutoff.

**Misregistration.** On receipts the main rule challenged 11 clean fields, containing 15 challenged digits. Fourteen of those digit boxes had an entire blank row at the existing segmentation threshold 0.47. At `cord-test-085/l032w00`, fragments from the preceding line extend the boxes above the actual zero counters. Omitting marks with a blank row reduced the clean challenges to one, with 585 of 924 fields still testable. On the controlled copy it reduced challenges of correct claims from ten to one and retained both already flagged errors. Requiring an eight-connected ink component touching all four sides gave the same receipt challenge count but lost two engineering digit gains. The remaining receipt at `cord-test-035/l014w01` shows only part of a labeled zero.

## Simulated digit switches

Separately, replace the independent winner by its runner-up when the condition holds. Entries count corrected / spoiled digits. Switches between two wrong digits are recorded separately in the JSON. A correct submitted string can already differ from the independent winner, which explains why receipt challenges and reranking harms differ.

| Cohort and profile | Tested digits | Paired hole count | Main diagnostic | Two disjoint exits plus a shared route |
| --- | ---: | ---: | ---: | ---: |
| Engineering, table | 1,969 | 69 / 12 | 53 / 0 | 55 / 0 |
| Primary, table | 4,419 | 5 / 29 | 0 / 0 | 0 / 0 |
| Primary, original | 4,419 | 45 / 30 | 0 / 0 | 0 / 0 |
| Generated sheets, original | 7,844 | 58 / 64 | 0 / 0 | 0 / 0 |
| Receipts, original | 1,939 | 9 / 105 | 1 / 0 | 4 / 0 |

The hole-count control requires fewer enclosed source components than the nominal fitted A and the same number as B at threshold 128. The main diagnostic’s gains concentrate in engineering. These results support inspection of a specific rendering failure. They do not establish a safe general correction rule.

## Inputs and counting

The [released trials](../trials.py) supply page-local boxes. Fit the atlas from grayscale marks before querying any string. The table runs add replicated prototypes. Align only equal-length digit and nondigit patterns after stripping spaces. Exclude fragile marks, dimensions under three pixels, area over 10,000 pixels and substantive strip warnings. A field is tested when at least one digit qualifies. Untested fields remain in the whole-field denominators.

In the JSON, `tracks` counts original supports and main challenges. Only the table ledgers supply statuses for a complete clean copy. `rules` counts challenged clean fields, controlled fields by correctness and raw switches. Missing counters are zero where measured. `cut` omits the rival-route requirement from `shared`. `ninth` relaxes its height cutoff. `two_exits` and `two_shared` replace the cutoff by two disjoint unrestricted or shared paths. `no_blank_row` and `spanning` apply the two registration controls to `shared`. Source credits, reuse terms and screening limits remain those of the linked cohorts. The [CORD attribution notice](../receipts/NOTICE.md) applies to its adapted annotations and pixels.
