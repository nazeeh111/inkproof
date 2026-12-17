# Standard atmosphere tables

The [selection](SELECTION.md) fixes 400 positions on five historical pages. Each of 100 rows places two whole-meter altitude columns beside acceleration due to gravity and pressure scale height. Each of these four fields uses five digits. The last two columns print a low decimal point after different digits. The full panel thus has 200 integer positions and 200 decimal positions. The altitude headings exchange places between neighboring pages.

Use this set to compare decisions within the same row and part of the page. Group by page ID and row, keeping only groups with four accepted positions for a complete-row test. Rows are dependent, and the entire panel belongs to one publication. Some positions repeat the same altitude, or reflect conversions of neighboring values in the same model. The columns differ in their widths and numeric distributions. This sample cannot isolate the effect of punctuation alone.

## Source and reuse

Credit the National Oceanic and Atmospheric Administration, National Aeronautics and Space Administration and United States Air Force for *U.S. Standard Atmosphere, 1976*, published by the U.S. Government Printing Office, Washington, D.C., October 1976. The report is NOAA-S/T 76-1562, NASA-TM-X-74335. The [NASA Technical Reports Server record](https://ntrs.nasa.gov/citations/19770009539) explicitly identifies it as a U.S. government work and permits public use. See also [17 U.S.C. §105](https://www.copyright.gov/title17/92chap1.html#105). No official endorsement or separate right to agency insignia is implied.

The [archived PDF](https://github.com/NWiktor/Celestial_navigation_system/blob/dcea13b1ee7e777a06ea81c7f417868dd71598ce/Docs/US_Standard_Atmosphere_1976.pdf) bears cover accession N77-16482. [manifest.json](manifest.json) gives its exact URL, git blob, byte count, SHA-256 and page mapping. The pages here are table II, printed pages 82–86, one-based PDF pages 97–101. The pilot on PDF page 96 was excluded.

The [scan decoder](scans.py) uses the only image object on each selected PDF page. Each is a bitonal 3296 × 2544 scan. Its grayscale representation is turned 90° clockwise as directed by the PDF page rotation. All 2544 × 3296 upright pixels correspond one-to-one to the archived scan. No interpolation, thresholding, filtering or artificial degradation is applied to the input images.

## Coordinates and reading

Each field has a one-based row and column within its page's first two groups of ten data rows. In [candidates.tsv](candidates.tsv), the first rectangle is in upright PNG coordinates and the second is in the original stored image. Both have a top-left origin. Include left and top, exclude right and bottom. [regions.py](regions.py) starts from manual column centers. It finds horizontal runs of ink in each column, merging a one-pixel gap so that a stray ink mark stays visible. Boxes retain the full spans with short margins. The audit checks the inverse coordinate transform for all 400 crops and rejects overlapping boxes.

A first Codex GPT-6 reader saw the source layout, then read eight shuffled sheets without reference values. [sheets.py](sheets.py) places each field in order of a hash of its page, row and column, using threefold nearest-neighbor enlargement for reading only. The second reader receives only the numbered sheets and the visual reading instructions. No recognizer, PDF text layer, atmospheric equations or external values supply the labels. Both readers use the same model family. Shared errors can remain even when two separate sessions agree. These readings have no human sign-off.

A second model reader received only shuffled, numbered crops. Of the 400 fields, **387** had unflagged literal agreement, including **190 with points and 197 integers**. Of the rest, one disagreed, eleven were flagged and one had both issues. Eighty-seven complete rows remain. The two readers share a model family. This internal holdout has no independent human sign-off. The [prospective experiment](../decimal/PLAN.md) uses individual fields, including those from incomplete rows.

The primary selection and first readings stay fixed. The second reading adds three separate files. `annotations.tsv` contains both readings for all 400 positions. A trailing `!` flags uncertainty about a character, mark or crop. A `?` denotes an unknown part or field. Only unflagged, literal numeric agreements enter `pages.jsonl`, preserving punctuation. `agreement.json` records the second reading commitment, screening counts, number of complete rows and the catalog hash. Without those three files, the panel has no final reference.

Each JSONL record contains the page ID, publication family, relative PNG path, PNG SHA-256 and words. A word has a page-local ID, row, column, upright box and exact text. A pixel-only evaluation must hide readings, source identities, filenames, table semantics, row and column indices. Use opaque IDs. Results condition on localization and screening. There is no assessment of unlisted regions.

## Reproduce

From this directory, use Python 3.12 and an isolated environment. The preparation check verifies the images, geometry, sheet pixels, shuffle, first readings and initial checksums. It works without the second reading.

```sh
python -m pip install -r requirements.txt
python audit.py --preparation --sheets work/sheets
```

For a fresh blind reading, give the reader only those eight PNGs. Require numbered files `01.txt`–`08.txt` in UTF-8, with five whitespace-separated readings per row for ten rows per file, in slot order. Preserve all visible digits, zeros, signs and marks. Use U+002E for a low point, U+00B7 for a raised point, and the uncertainty conventions above. No missing values may be inferred. Keep the eight files outside this directory. To assemble a first screen in a preparation copy, use `python audit.py --seal-second work/second`. A different reading cannot overwrite a completed screen.

For an existing screen, audit offline, then optionally check the 17,860,351-byte original and rebuild. The download uses curl. Use a fresh replica directory. An existing PDF cache does not require `--fetch`.

```sh
python audit.py
python audit.py --source work/original.pdf --fetch --rebuild work/replica
```

The source replay verifies the original bytes, page dimensions, rotation, native grayscale arrays, crop coordinates and full upright pixels. The rebuild also requires matching PNG bytes. Different PNG encoders may change byte hashes. The sheet check always requires matching pixels and reports encoded equality separately. [manifest.json](manifest.json) records the original versions. Keep the exact sampling rule and preparation modules intact when reproducing the original sheet commitment.
