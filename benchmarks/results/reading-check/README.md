# When the reference is also in doubt

This retrospective check investigates disagreements after the frozen run. All recorded metrics retain the original labels. Nothing was relabeled or removed.

Two fresh GPT-6 sessions each read the same 94 crops, in different pseudorandom orders. Each saw only numbered image sheets. Neither received page names, the reference text, other answers, OCR results or any model scores. Both were asked to copy what they could see, preserving punctuation, leading zeros, raised points and any clearly discernible spaces. They marked uncertain readings and used a question mark for illegible characters. This is a same-family visual review. It cannot substitute for independent human adjudication.

We selected every nonempty, two-system agreement that differed from the reference or triggered a false alert on the primary and CORD tracks. We paired each of those 47 cases with a distinct, matching non-alert control. Matching prefers the same series, similar string length, the same page and similar height. The selection is intentionally enriched and unsuitable for estimating population label quality.

| Cohort | Reason for inclusion | Crops | Both copied reference exactly | Both matched ignoring ASCII spaces |
| --- | --- | ---: | ---: | ---: |
| Printed tables | Shared discrepancy | 32 | 18 | 31 |
| Printed tables | False flag | 3 | 1 | 3 |
| Printed tables | Control | 35 | 12 | 33 |
| Receipts | Shared discrepancy | 7 | 3 | 3 |
| Receipts | False flag | 5 | 5 | 5 |
| Receipts | Control | 12 | 10 | 11 |

Counts above include tentative readings. A marked gap after punctuation may reflect typesetting, with no uniquely determined space character. On the published table track, removing ASCII spaces alone resolves 12 of the 32 original disagreements between the two agreeing OCR engines and the catalog.

- On the 1922 sheet, both additional readers gave **028·0** for `observatory-25-r13c06`. Both engines gave **028-0**. The original verifier abstained on this case.
- On `census-10-r06c03`, both readers gave **087** and one was uncertain. The scan catalog gives **687**. The missing or filled strokes matter. These pixels do not justify an automatic repair.
- On `cord-test-061/l006w00`, the two readers and two OCR systems all gave **3000** while the human-annotated CORD release says **8000**. The word is cropped tightly enough that a different contextual reading remains possible. For `cord-test-062/l008w01` the readers both saw **2.000** and the reference says **2,000**. Errors measured against an external label can include annotation problems.

## Inspect

[First record](a.tsv) · [Second record](b.tsv) · [Correspondence and boxes](mapping.json) · [Sheet generator](../../disagreements.py)

From the repository root, run `python benchmarks/disagreements.py runs/blind` to regenerate the two sets of sheets and the mapping. The procedure uses nearest-neighbor magnification. Match index numbers through the `a` and `b` properties. A new reader should receive only the sheets for their order. [Receipt credits](../../receipts/NOTICE.md) and [other source terms](../../corpus/README.md#reuse) apply.
