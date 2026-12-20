# When can I stop looking?

A reviewer checks suspicious words first. That can be a good way to find mistakes. It tells us little about **how many mistakes are still unseen**. InkProof can put an explicit limit on that risk for the current set of fields, without treating the image score as a probability.

The result applies to literal word claims with supplied locations. It does not cover missing fields, layout anchors, mathematical equivalence, facts, corrected output, or the truth of a reviewer’s answers. One claim counts once however consequential its contents. Use mandatory inspection for any field where even one error is unacceptable.

## Review in the workbench

1. Review priority items in the document. Keep original readings or make edits as usual. These actions are separate from the audit.
2. Choose **Spot check** below the transcription list. Choose whether to exclude already reviewed items. Set a single absolute tolerance **B**, the maximum number of wrong original readings you are willing to leave unseen. Fix that decision before the first random selection.
3. Select **Lock plan and draw**. Read the scan, then reveal the submitted text. Choose **Match** only if it agrees with the original. Use **Error** for a discrepancy and **Unclear** if you cannot tell. You may resolve unclear fields later. The audit never changes the transcription.
4. Continue with random draws. To check a particular field, select it on the page first and use **Check selected field** between draws. Its selection mode cannot change after inspection. An unresolved random draw counts against early stopping. The same identity stays pending if you close the dialog.
5. Use **Save progress** or export the complete report. Reopen that JSON to resume. The browser uses memory until export. If you need a record that survives a crash, use the CLI journal. Never discard a draw or restart on the same batch to get a more favorable result.

**Interpretation.** For a fixed queue with correct confirmed labels and fresh uniform draws without replacement, the probability of ever meeting the stopping condition with more than B errors left unseen is at most 5%. This probability is over the randomness of sampling. It is not a claim of 95% accuracy or a conditional probability after seeing a green light. Unclear fields and observed errors need their own resolution. Previously screened items are outside the bound.

For example, with 1,000 fields and tolerance ten, the first checkpoint requires 238 random matches. With 50 fields and zero tolerance it requires 48. A count of B unseen errors can be a large fraction of a small remaining set. A strict risk limit sometimes means reading nearly every field. When only B fields remain, the condition is true by counting alone.

## Preserve each draw on disk

These commands only operate on local files. First create a verification report. Use a fresh journal name, and retain it with the original report.

~~~sh
inkproof demo -o source.json
inkproof spotcheck source.json --journal checks.jsonl --start 1
inkproof spotcheck source.json --journal checks.jsonl --draw
~~~

The last command prints the page, field ID, submitted reading and pixel rectangle. Inspect those pixels. Repeating it returns the pending field. The example below illustrates the command shape for a draw of `r3c2`. Substitute the actual identity and judgment. The CLI rejects an answer for the wrong field.

~~~sh
inkproof spotcheck source.json --journal checks.jsonl --judge unclear --page 1 --id r3c2
inkproof spotcheck source.json --journal checks.jsonl --resolve error --page 1 --id r3c2
inkproof spotcheck source.json --journal checks.jsonl --issues -o progress.json
inkproof spotcheck progress.json
inkproof render progress.json -o progress.html
~~~

Use `--target --page 1 --id FIELD` in place of `--draw` for a targeted check. Use `--exclude-reviewed` only at initialization. To move a browser check into a new journal once, use `inkproof spotcheck progress.json --resume --journal continued.jsonl`. Continue from only that history. A forked record invalidates the interpretation. A separate `--source` option rebinds the original file.

Each action uses an exclusive local file lock. The journal is append-only. The CLI flushes and rereads a reservation before revealing the identity. It rejects a torn final line or a journal that disagrees with the supplied report. There is no remote observer or trusted log. Replay verifies the scope, site, index, mode and actions. It cannot prove that no history was discarded, that a random index truly came from the sampler or that a user inspected the source correctly. If any of these assumptions fails, use a complete review.

## Python

~~~python
from inkproof import Report
from inkproof.spotcheck import SpotCheck, check_review

report = Report.read("source.json")
report.replay()
audit = SpotCheck.start(report, tolerance=1)
selection = audit.draw()
report.save("reserved.json")
print(selection)

report = Report.read("reserved.json")
audit = SpotCheck(report)
assert audit.draw() == selection
audit.judge(selection["page"], selection["id"], "unclear")
print(check_review(report))
report.save("next.json")
~~~

Save the complete report after each action. Use the CLI for an automatically persisted journal. A regular edit or undo never changes the original audit claim. Findings and visual proofs also keep referring to the original reading.

## Inspect the decision rule

The [calibration and workload study](../benchmarks/review/) compares exact integer checkpoint counts, betting strategies and fixed-time controls. The [interleaving proof](../benchmarks/review/COUPLING.md) accounts for delayed disclosure. The rule keeps every possible targeted-unknown error count whose history has avoided all previous checkpoints. It may stop when there are no surviving histories. A different prefix can justify stopping for each possible label assignment.

For unusually large histories, the implementation limits the computed adverse stages to the smaller of 1,024 and the integer part of 6,000,000 divided by the initial queue size. Any surviving path beyond that limit requires deterministic completion to B remaining or resolution of uncertainty. This avoids excessive memory use in the browser and can only increase required review. Neither the underlying sequential-audit idea nor global optimality is claimed. See [Hu et al.](https://doi.org/10.3390/math14183427), [Kato and Nakagawa](https://arxiv.org/abs/2604.06116) and the related evaluations in the benchmark.

[Journal schema](api/spotcheck.schema.json) · [Python implementation](../src/inkproof/spotcheck.py) · [Independent compatible-order enumeration](../benchmarks/review/coupling_check.py) · [Live client arithmetic](../src/inkproof/web/spotcheck.js)
