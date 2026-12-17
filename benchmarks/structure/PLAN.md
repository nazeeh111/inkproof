# Does visible ink help verify a number’s place in a table?

A value can be transcribed accurately and assigned to the wrong column. This supplement tests the existing [layout verifier](../../src/inkproof/layout.py) on real PDF pages with external cell annotations. The association errors, local reversals, padding and deletions are controlled interventions. The primary question is whether a verifier can support the correct relation and flag its corrupted counterpart on **the same pixels**.

The source inventory, eligibility counts and visual registration checks were available before this plan was frozen. No method or comparator outcomes were used for selection. Freeze [code and inputs](lock.json) before scoring. Report failed targets, abstentions and all eligible cases. Document any necessary execution repairs separately. Changes informed by outcomes belong to a later exploratory study.

## Targets

Use pooled counts for each decision below. Also report the equal-weight mean of the 19 excerpt-level rates and paired differences from each applicable control.

| Question | Target for InkProof |
| --- | --- |
| One-column slip, one-row slip, horizontal reversal, vertical reversal on source boxes | At least 95% paired success **for each** of four tasks, at least 1,139 of 1,198 each |
| Same four tasks under asymmetric padding | Strictly more paired successes than **both** geometry controls on each task. A tie misses the target. |
| Locate a deleted cell | At least 80% new localizations, at least 30 of 37 |
| Alarms on the corresponding complete tables | At most 5% with any unclaimed-ink flag, at most 1 of 37 |

Each task stands separately. Multiple centers can share a row, region or source excerpt. Equal excerpt weighting measures sensitivity to large tables. Even the 19 excerpts may share publication templates. No population inference or prevalence estimate is planned.

## Source and rights

Use the US excerpts from the [ICDAR 2013 Table Competition](https://tamirhassan.com/html/competition.html) organized by Göbel, Hassan, Oro and Orsi, as preserved in [Tabula’s test resources at a fixed revision](https://github.com/tabulapdf/tabula-java/tree/2cdf3b4fd3f7e921dca8cc6814cdd9316be40f0f/src/test/resources/technology/tabula/icdar2013-dataset/competition-dataset-us). Match each PDF with its same-stem `-str.xml`. Thus the three PDFs ending in `a` use the `a` annotations. No additional `b` file is a separate PDF. The [source manifest](sources.json) gives exact URLs by concatenation and pins all 80 files by SHA-256. The organizer lists 75 US tables. Our unit counts come from the actual XML elements in this mirror, which contains 80 table elements and 82 regions across 40 excerpts.

The [competition format](https://tamirhassan.com/html/competition/dataset-format.html) supplies cell text, row and column addresses, spans and PDF rectangles. Labels here come from those addresses. Each region is processed separately. The scorer never assigns row or column labels by sorting the same ink that it tests. These are original annotations. [Smock, Pesala and Abraham](https://arxiv.org/abs/2303.00716) document errors in the original benchmark, including wrong addresses and boxes. Text agreement can catch some registration errors but cannot validate every index.

The [organizer describes the source documents](https://tamirhassan.com/html/dataset.html) as expected to be public domain. The [corrected edition’s data card](https://huggingface.co/datasets/bsmock/ICDAR-2013-Table-Competition-Corrected) reports no known original dataset license. This repository includes no source PDF, XML, excerpt image or transcription from this set. The repository software license makes no grant for the external data. The optional fetch step retrieves the benchmark separately for local evaluation.

## Eligibility before scoring

Use one-based table, region and cell ordinals in XML file order. One-based page references map to unrotated PDF pages with origin zero. Validate cell spans, nonoverlapping addresses, integer rectangles and page bounds. Relative offsets within a region are invariant to its row and column increments. Keep a complete exclusion account in [eligibility.json](eligibility.json).

Apply these exclusions in sequence to the 10,371 XML cells.

| Exclusion | Cells |
| --- | ---: |
| Entire invalid regions. In `us-018/7/1`, cell 5 has x1 `26ß` (167 cells). In `us-035a/2/1`, cell 15 has reversed y bounds 589 and 498 (82 cells). | 249 |
| Cells spanning multiple rows or columns | 178 |
| Text outside the [numeric grammar](cases.py) | 2,696 |
| Fewer than three digits in the candidate center | 1,666 |
| Missing a numeric cell exactly one address left, up, right or down | 2,867 |
| Center text repeats the right or lower neighbor’s normalized text | 67 |
| PDF text inside at least one of the five rectangles disagrees with the XML | 1,450 |
| **Retained centers in 37 regions of 37 tables from 19 excerpts** | **1,198** |

After trimming, the numeric grammar accepts ASCII integers with optional three-digit comma groups, decimal fraction, dollar prefix and percent suffix, and optional sign or parentheses. The digit threshold applies only to centers. A long numeric token is a proxy for a substantial entry. We cannot infer financial or other consequences from its length.

Compare XML content and PDFium’s `get_text_bounded` in native PDF coordinates after Unicode NFKC normalization, whitespace removal and mapping a Unicode minus to ASCII hyphen. Of 7,248 eligible single-slot numeric cells before the center restrictions, 6,010 pass this text check individually. Requiring agreement throughout the neighborhood retains 1,198 of 2,648 candidate centers. This favors reliably registered, densely occupied numeric interiors. Results are conditional on that restriction and on supplied boxes.

## Claims and controls

Render unmodified PDFium grayscale pages at 216 dpi. Map PDF rectangles to half-open pixel boxes by scaling by three and flipping y using page height, rounding outwards. Replace every covered transcript with the same nonempty placeholder. Each ID is the SHA-256 hex digest of the UTF-8 string `stem/table/region/cell` using unpadded decimal ordinals. Supply words in ID order. Only the builder and scorer use the annotations, addresses and actual strings.

For each center C, let L, U, R and D be its left, upper, right and lower neighbors. Each neighboring anchor is another numeric cell. This experiment checks local positional associations and cannot establish the meaning of a multilevel header or the order of an entire page.

| Task | True relation | Injected conflict |
| --- | --- | --- |
| Column slip | cell(C,L,U) | cell(R,L,U) |
| Row slip | cell(C,L,U) | cell(D,L,U) |
| Horizontal order | x(C,R) | x(R,C) |
| Vertical order | y(C,D) | y(D,C) |

Paired success requires `supported` on the true relation **and** `flag` on the conflict. An abstention on either side fails the pair. The shared true cell claim is evaluated once. This gives seven observations per center, 8,386 per box condition per method.

- **Ink** calls the unchanged `inspect_layout`.
- **Boxes** uses exactly its cell and order decision functions on the supplied rectangles, bypassing measurement of the ink.
- **Simple** supports a cell when its y interval overlaps the row anchor and its x interval overlaps the column anchor, each by positive length. It supports order when centers strictly increase along the requested axis. Otherwise it flags.

The primary condition uses source boxes. The stress condition adds half the original box height rounded up to one horizontal side and one vertical side, clipped to the page. Bits 0 and 1 of the first SHA-256 byte of `pad/ID` choose right and bottom when set, left and top otherwise. All methods receive the same perturbed boxes. These can overlap nearby marks. No pixel changes or tuning follow.

## Missing boxes

Choose the lexicographically smallest eligible center ID in each table. Fix a tight crop enclosing all annotated boxes before deletion. Supply all region boxes, including headings and spans, then delete the entire chosen box and repeat. Only source boxes enter this arm. The image and frame stay fixed. Never give a method the absent box’s coordinates. Score only `unclaimed` flags from `coverage=True`. A new localization requires intersection over union at least 0.50 with the withheld rectangle after deletion and no such flag on the complete control. Record unmatched alarms after deletion and all complete-control alerts. A complete-control alarm counts against the target even if it exposes an annotation gap or a decoration.

The geometry comparator uses remaining boxes alone. Let H be median supplied height. Ignore boxes taller than 2H for row formation. Group sorted y centers within H/2 of the first center of each group. For every three successive groups, pair each upper box with the lower box closest in left edge, center or right edge within H/2, breaking ties by center distance then coordinates. Predict the mean left and right edges and a height H around the middle group’s median y center. Require a middle box wholly on each side of the proposed center and no supplied box containing that point. Round outwards, clip to the crop and discard duplicate rectangles. Apply the same localization and alarm metrics.

## Reproduction

Use a development checkout with Python 3.12, pypdfium2 5.13.0 (PDFium 153.0.7999.0), NumPy 2.5.5 and opencv-python-headless 5.1.0.95 for the reference configuration. Run from the repository root. Omit `--fetch` if the pinned files are already present. The first invocation checks every input and reconstructs eligibility without scoring. The second requires a new results directory.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
PYTHONPATH=src python -m benchmarks.structure.run --data runs/structure-inputs --fetch --check
PYTHONPATH=src python -m benchmarks.structure.run --data runs/structure-inputs --output runs/structure-replay
```

`claims.jsonl` records seven status codes per method and condition in order of true cell, column slip, row slip, true x, reversed x, true y and reversed y. Codes `s`, `f`, `a` mean supported, flag and abstain. `omissions.jsonl` records counts for complete and deleted inputs. `summary.json` reports denominators, paired outcomes, statuses, excerpt-level sensitivity and target decisions. `runtime.json` identifies the software and lock used.
