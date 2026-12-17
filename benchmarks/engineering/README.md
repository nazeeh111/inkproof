# Historical engineering tables

This blind holdout has **741 numeric fields from nine scanned pages**. The pages represent two publication series, the U.S. Geological Survey’s *Water-Supply Papers* and the National Advisory Committee for Aeronautics’ *Technical Notes*. None of the three source PDF hashes, nine PNG hashes or nine raw grayscale pixel hashes appears in the original InkProof numeric corpus manifest. Selection and reading used no InkProof output and no OCR. These are newly localized and transcribed data from previously published documents.

Only the fields listed in [pages.jsonl](pages.jsonl) are in scope. Each line has a page ID, family, relative PNG path, image SHA-256 and a list of words. Each word has an ID, row, column, box and exact printed text. Boxes are half open, in source pixels from the upper left, with the final two coordinates excluded. The original pages contain unannotated text and numbers. No conclusion about those regions follows from these labels.

## Sampling

| Publication | Printed page | Selected block | Read | Retained |
| --- | ---: | --- | ---: | ---: |
| USGS 679-A | 44 | Table 8, six coefficient columns for all displayed distances | 108 | 107 |
| USGS 679-A | 47 | Table 11, first 20 rows, all six columns | 120 | 118 |
| USGS 679-A | 48 | Table 12, all nine data rows, five columns after distance | 45 | 40 |
| USGS 679-A | 55 | Tables 16 and 17, five pumping intervals, excluding the average | 89 | 78 |
| USGS 887 | 120 | First 20 wells, five columns from diameter through distance | 100 | 82 |
| USGS 887 | 144 | Lower table, left block then right block, six well readings per day | 108 | 99 |
| NACA 2474 | 32 | Table I, run 9, first five columns | 70 | 66 |
| NACA 2474 | 33 | Table II, run 48, first five columns | 70 | 69 |
| NACA 2474 | 36 | Table V, runs 15, 16, 39 and 41, all three columns | 85 | 82 |
| **Total** | | | **795** | **741** |

Sampling deliberately covers different table structures, old print and both marked and unmarked fields. The sample cannot estimate mark frequencies in a general archive. The USGS volumes have a common author, publication series and partly shared research material. The three NACA pages are from one report. Treat these as **two series**, with dependence across pages within each family. The scans contain U.S. printing conventions. A raised-point test needs a separate source.

Rows and columns are one-based within the selection. Row numbers continue across blocks on a page. Three ruled or dashed placeholders contain no numeric field. They are absent at row 18 column 1 of page 55 and rows 8 column 3 and 23 column 1 of page 36. Gaps also reflect screened readings.

## Reading and quality control

One Codex GPT-6 reader inspected visual page context and transcribed enlarged crops in table order. A separate Codex GPT-6 reader received shuffled, numbered crops and no source identities or first readings. No human reviewer signed off on these labels. Shared model errors can survive agreement. No PDF text layer, digit recognizer or benchmark prediction supplied a transcription.

The two readers preserved printed signs, leading and trailing zeros, punctuation and the absence of any leading zero. Numeric spacing was omitted. The plus and minus conventions are ASCII U+002B and U+002D. Literal readings take priority over a smooth sequence of measurements or apparent arithmetic consistency.

[annotations.tsv](annotations.tsv) contains every candidate and its two readings. A trailing exclamation point flags uncertainty or a questionable mark, and a question mark denotes an unreadable field. Three pairs disagreed after removing flags. Another 51 matching pairs had at least one flag. All 54 are withheld. The catalog includes only unflagged literal agreements. Keep the TSV, catalog strings, filenames, originals, reading sheets and source metadata away from the checker during prediction.

The coordinates come from hand-selected table regions in [regions.py](regions.py). Within each column, horizontal ink projections locate rows. A cut between the third and fourth values in the second column of table 16 separates rows bridged by scan debris. The first column has a single shared pixel row between two flagged crops in those same rows. Their original reading boxes remain in the audit trail. No scored boxes overlap any other crop. All page PNGs are direct grayscale conversions of full-page PDF image objects at native dimensions. Enlarged reading sheets are for transcription only.

## Source records and reuse

- Credit the U.S. Geological Survey and Leland K. Wenzel for [Water-Supply Paper 679-A](https://pubs.usgs.gov/publication/wsp679A), published in 1936. It describes investigations in the Platte River Valley, Nebraska, conducted in cooperation with the University of Nebraska. Credit the U.S. Geological Survey, Leland K. Wenzel and Vinton C. Fishel for [Water-Supply Paper 887](https://pubs.usgs.gov/publication/wsp887), published in 1942. These pages contain USGS tables. The [USGS reuse guidance](https://www.usgs.gov/faqs/are-usgs-reportspublications-copyrighted) identifies USGS-authored or produced material as public domain in the United States. The [archived PDFs](https://github.com/klkuhlm/unconfined/tree/1e5904d7ed57b0bc6d4801f62de516c1cb4c5e62/grand-island) preserve both scans.
- Credit Walter Castles Jr. and Robin B. Gray, Georgia Institute of Technology, for [NACA Technical Note 2474](https://ntrs.nasa.gov/citations/19920074916), published in October 1951. NASA’s record identifies the report as a U.S. government work and explicitly permits public use. The selected [archived file](https://github.com/PuddingTower/rotor-propeller-benchmarks/tree/014d823244b31fd717983c0cadfae35dca366ac9) is the alternate scan. Its cover stamp N92-70040 corresponds to NASA accession 92N70040. No material from the mirror’s processed datasets was used.
- The U.S. legal basis for federal works is [17 U.S.C. §105](https://www.copyright.gov/title17/92chap1.html#105). Source reuse statements apply to these historical publications. No rights to use government insignia for endorsement are implied. Preserve credits and the grayscale-conversion notice when redistributing.

[manifest.json](manifest.json) pins the exact file URLs, git blobs, original byte counts and SHA-256 digests. It records the PDF and printed page numbers, page sizes, grayscale pixel digests, PNG hashes, reading sheet hashes and catalog checksums. PDF page indices are one-based.

## Reproduction

Run these commands from this directory with Python 3.12 in an isolated environment. The offline audit recomputes all coordinates, the reading-sheet shuffle, screening decisions and catalog. It checks all 14 [original blind sheets](blind/) by SHA-256 and matches the shuffled identities, slot numbers and every regenerated thumbnail pixel. Use the dependency versions in [requirements.txt](requirements.txt) for byte comparisons.

```sh
python -m pip install -r requirements.txt
python audit.py
python audit.py --sources work/originals --fetch --rebuild work/replica --sheets work/sheets
```

The last command downloads approximately 22 MB of commit-pinned PDFs. Omit the fetch flag for a populated cache. Use fresh directories for replica and sheets. The source audit decodes the sole full-page image object from each PDF page and checks both pixels and encoded bytes before reproducing the catalog. Platform differences in PNG encoding or font rasterization can cause the strict checks to fail.

The [first Linux replay](https://github.com/nazeeh111/inkproof/actions/runs/50042628563) stopped before inference because regenerated sheet PNGs differed from the Mac files. The originals are now distributed under their original manifest hashes. The portable check reports byte and full-pixel matches separately. It allows changes only to output compression and the slot-label gutter, 42 pixels to the left of each thumbnail. Run `python audit.py --strict-sheets` for the original byte-equality test. Neither check relaxes comparisons for the study inputs, annotations, order or catalog.

To collect a fresh blind reading, provide only the generated sheet PNGs to the reader. Ask for one whitespace-separated entry per numbered slot in order, five entries per row. Keep the flag and punctuation conventions above. The sheet and slot columns in the TSV link answers back to the original fields.
