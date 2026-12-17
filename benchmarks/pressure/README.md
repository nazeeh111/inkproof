# Fort William barometer scans

The test catalog contains **548 printed measurements with raised decimal points** from six historical table photographs. All come from one publication series, one observatory and a common printing convention. Treat the series as one cluster. Adjacent hourly pressures are dependent. The tables appeared publicly in a transcription benchmark before this collection was assembled. A pretrained system may have seen them.

The [sampling rule](SELECTION.md) was fixed after one excluded pilot image and before opening the six selected images or any reference CSV. This collection differs from the Meteorological Office's *Observatories’ Year Book* and *Quarterly Weather Report* series, though all three involve historical British weather tables. The [source notice](NOTICE.md) gives attribution and reuse terms.

| Observation month | Days | Hour columns | Candidates | Retained |
| --- | --- | --- | ---: | ---: |
| February 1898 | 1–10 | 1–10 | 100 | 91 |
| April 1899 | 11–20 | 1–10 | 100 | 94 |
| June 1900 | 21–30 | 1–10 | 100 | 86 |
| August 1901 | 1–10 | 15–24 | 100 | 92 |
| October 1902 | 11–20 | 15–24 | 100 | 94 |
| December 1903 | 21–30 | 15–24 | 100 | 91 |

## What a label means

The printer omitted the leading figure of the pressure in inches of mercury. Keep the visible string exactly, including the raised point (U+00B7), visible initial zeros and trailing zeros. Do not infer a full physical pressure. Mark height is a visual convention. The photograph cannot establish a character encoding.

[Hawkins et al., sections 2.1–2.3](https://pmc.ncbi.nlm.nih.gov/articles/PMC6919402/) describe at least three volunteers independently keying each column. Researchers checked disagreements, arithmetic consistency and apparent printing errors. [Brohan's conversion](https://github.com/philip-brohan/OCR-weatherrescue/blob/168a8d56cac059a52bdac83ae801d8aa99b3326f/scripts/create_data_files.py) reconstructed display strings from hPa by dividing by 33.8639, keeping the remainder modulo ten and formatting to three fractional places. These CSVs carry a baseline period. They can reflect quality control and rounding. They provide independent numerical evidence but cannot tell where a printed dot sits.

One Codex GPT-6 reader inspected the source layout, checked the crops and read all 600 enlarged fields on shuffled sheets. Reading files were hashed before the monthly CSVs were downloaded. No OCR, PDF text, verifier output or digit recognizer supplied the visual readings. The reader had page context and was blind to the external values. No person has signed off on the new boxes or punctuation labels.

The [audit trail](annotations.tsv) includes every position. A trailing `!` denotes a questionable reading, mark or edge. A `?` indicates an unreadable field. Compare the unflagged reading to the CSV by replacing only U+00B7 with U+002E, then requiring an exact string match. The catalog preserves the original visual punctuation. Of the 52 withheld positions, 10 had an obscured leading digit, 40 had a matching but flagged reading, one had a flagged discrepancy and one had an unflagged discrepancy. Neither source was changed to resolve a discrepancy. The screened results apply to the retained subset, which can be easier than the full blocks.

A [separate blind reading](secondary/) by a second Codex GPT-6 session used only the numbered crops. It had no access to the first readings, source identities or CSVs. The second reader flagged 36 positions, including 10 partial readings with an unknown character. Among the 548 retained values, 547 matched exactly without flags and one matched with a flag. Both sessions share a model family, so agreement can miss a shared error. This extra check did not change the membership or strings of the primary catalog.

## Pixels and coordinates

[pages.jsonl](pages.jsonl) has one line per archived image. A page record gives its ID, family, relative PNG path, file SHA-256 and words. The pair of page ID and word ID identifies a field. Each word has a day in `row`, a one-based hour in `column` (24 for midnight), a literal `text` and a `box` in native 2718 × 1710 image pixels. From the upper left, the rectangle includes its left and top coordinates and excludes the right and bottom. Unlisted material remains unscored. For pixel-only tests, withhold the readings, filenames, source identities, grid indices, reference files and audit metadata from the system under test. Use opaque IDs.

The [upstream preparation](https://github.com/philip-brohan/OCR-weatherrescue/blob/168a8d56cac059a52bdac83ae801d8aa99b3326f/scripts/select_images.py) removed the strip containing volunteer instructions and named the images by month. The archived January and February 1898 JPEGs share their top 80 rows exactly in decoded RGB, including the displayed page number, even though the printed months and table bodies differ. The first image served only as a pilot. Use month, day and hour to identify original positions. The visible page number is unreliable. The audit checks this shared band. All candidate boxes lie below it.

PNG preparation converts the archived JPEG to grayscale at its distributed resolution. There is no resampling or contrast adjustment to the test inputs. [regions.py](regions.py) interpolates hand-set grid landmarks, uses local ink projections to center rows, and places side cuts in the light gaps near rules. Four right edges and one boundary around a blot are set explicitly. [sheets.py](sheets.py) orders all candidates by a hash of their identities, then enlarges the crops with integer nearest-neighbor scaling. Only the reading sheets use enlargement.

## Replay

Use Python 3.12 in a fresh environment from this directory. The first audit needs only Pillow and the files here.

```sh
python -m pip install -r requirements.txt
python audit.py
```

For a source replay, use curl and fresh target directories. Omit `--fetch` when the source cache is complete.

```sh
python audit.py --sources work/originals --fetch --rebuild work/replica --sheets work/sheets
```

The 19 pinned files total 6,049,333 bytes. They include six selected JPEGs, six CSVs, the excluded pilot and six files documenting the licence, credits and conversion. The downloaded scripts are checked as data and never executed. Replay verifies every original, compares all six decoded images with the distributed pixels, recovers the 600 monthly strings and regenerates the coordinates, screening, TSV, catalog and reading sheets. A strict rebuild requires PNG byte equality. Sheet checks always require pixel equality and report identical PNG file counts separately. See [manifest.json](manifest.json) for the original library versions and checksums.

The manifest records commitments for selection, the original reading sheets and the completed visual reading. Two preparation scripts were formatted after the readings. Their original digests remain in the sheet commitment. The replay checks the current implementation against every saved box, slot and sheet pixel. The hashes establish file identity. The chronology is a process disclosure.

To collect a separate blind reading, give the reader only the generated sheets. Request ten rows of five space-separated entries in slot order per sheet, using the flag and dot conventions above. Keep new readings separate from the primary screen.
