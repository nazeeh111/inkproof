# Where would InkProof earn review time?

Start with a collection that already keeps page images, literal readings and word boxes. Ask whether a reviewer can catch more consequential errors in the **same number of minutes**, especially among fields the current workflow accepts. The pilots below are proposals. Neither demand nor time savings have been measured.

## First pilot · Printed observation tables

A digitization lead could choose one series of printed weather bulletins and hold out later issues. Missing signs and decimal separators are documented transcription problems in historical observation records. Independent double entry and sampled supervisor checks are established alternatives. [Montevergine data rescue, §3.1](https://essd.copernicus.org/articles/12/1467/2020/) · [Copernicus data entry guidance, §3.4](https://datarescue.climate.copernicus.eu/sites/default/files/docsc3s/C3S_DC3S311a_Lot1.3.4.2_2021_BestPracticeGuidelines_Part3.pdf#page=9)

1. Keep the existing checks. Add InkProof to a copy of the workflow before unit conversion. Retain the printed string, interpreted quantity and reviewer decision separately.
2. Compare review ordered by existing rules, OCR confidence and reader disagreement with review that also considers pixel evidence. Check [row and column anchors](layout.md) separately from the digits.
3. Count additional confirmed sign, decimal and column errors. If handwriting, warped pages or mixed table rules consume the review budget, retain double entry or prioritize rescanning.

### Return findings to a collection viewer

The Library of Congress newspaper profile illustrates a suitable interface. Its [ALTO word boxes](https://loc.gov/ndnp/guidelines/NDNP_202527TechNotes.pdf#page=10) must remain aligned with the page image, and its [measurement unit](https://loc.gov/ndnp/guidelines/NDNP_202527TechNotes.pdf#page=43) is 1/1,200 inch. On a 300 dpi scan, treating those coordinates as pixels would place a mark four times too far from the origin.

For an upright image and matching ALTO file, use the page dimensions in the XML. The [local example](../examples/iiif_review.py) replays the saved report against the supplied file and emits a separate IIIF AnnotationPage of review comments. It rounds box boundaries outward and converts them to origin, width and height. [IIIF Presentation 3, §§5.3–5.6](https://iiif.io/api/presentation/3.0/) · [W3C spatial fragments](https://www.w3.org/TR/media-frags/)

```sh
inkproof verify page.png page.xml -o review.json
python examples/iiif_review.py review.json page.png --page 1 \
  --canvas https://example.org/canvas/014 --size 220 92 \
  --annotations https://example.org/review/014/revision-1 > comments.json
```

Supply the actual Canvas identifier and dimensions and a unique annotation page URI for this revision. Confirm the full page, orientation and crop by eye. Equal proportions cannot establish identity. The [mapping tests](../tests/test_iiif_review.py) exercise coordinate conversion locally. No viewer is contacted. The comments point to original flags, including ones later reviewed. Keep the source, report and URI mapping together under the collection’s access controls. A viewer deployment would reference the page from the Canvas’s `annotations` list.

## Second pilot · Invoice capture

A capture operations lead could audit single-token quantities and prices from previously processed invoices. Amazon Textract distinguishes `TOTAL` from `AMOUNT_DUE`. An extractor can copy the amount exactly and select the wrong field. [Textract expense fields](https://docs.aws.amazon.com/textract/latest/dg/invoices-receipts.html)

A proposed adapter would assign a stable local key to each document, expense, page and field occurrence. Read `ValueDetection.Text` and scale `ValueDetection.Geometry.BoundingBox` ratios by the original page width and height. Start with upright numbers printed separately from currency symbols. Exclude composite fields. Score value copying separately from label assignment. [ExpenseField](https://docs.aws.amazon.com/textract/latest/APIReference/API_ExpenseField.html) · [ExpenseDetection](https://docs.aws.amazon.com/textract/latest/APIReference/API_ExpenseDetection.html) · [BoundingBox](https://docs.aws.amazon.com/textract/latest/APIReference/API_BoundingBox.html)

Compare against confidence routing and line-total reconciliation. Existing tools such as [UiPath Validation Station](https://docs.uipath.com/activities/other/latest/document-understanding/compact-validation-station) already expose confidence, source crops and corrections. Keep those tools if they catch the same errors faster. This pilot would require building and testing the invoice connector.

## Measure the decision

Set the review budget and error classes before seeing outcomes. Use independent reviewers on the same unseen batches, randomize assignment and conceal system labels from adjudicators. Check disagreements and sample agreements, abstentions and unflagged fields. Record selection probabilities and weight sampled outcomes accordingly. Keep unresolved readings visible.

For *additional* reviews, deduplicate cases already routed. Let **T**, **F** and **U** count confirmed errors, false alarms and unresolved cases in the added queue. Measure mean seconds per group.

```text
extra hours = (T × tT + F × tF + U × tU) / 3600
extra cost = extra hours × hourly cost + compute + allocated integration and maintenance
```

At a hypothetical 20 seconds each, one hour buys 180 reviews. Include time spent rejecting bad suggestions. Under a fixed budget, subtract errors lost by displacing other reviews from newly caught errors. Count new mistakes introduced by reviewers separately.

**Proposed stop rule.** Keep the incumbent unless the lower bound of a paired 95% interval for additional confirmed errors caught per review hour exceeds zero, with no increase in harmful edits. Resample whole issues or suppliers. If too few independent batches are available, leave the decision open.

## What might justify a contract?

Test a paid integration and validation service against a buyer’s own acceptance set. Repeatable coordinate checks, difficult examples with documented reuse rights and regression reports after extractor upgrades could justify ongoing support. The basic overlay has [documented precedents](research/prior-art.md). The [Apache license, §3](https://www.apache.org/licenses/LICENSE-2.0) addresses contributor patent grants. This assessment makes no freedom-to-operate claim.
