# Locating punctuation in printed German newspaper tables

The sample contains **504 externally annotated numeric fields from 13 historical scans** dated 1875–1924. The images come from the *German Imperial Gazette and Prussian Official Gazette* collection at Mannheim University Library. All positions belong to one publication family. Each target is either unmarked or has one internal punctuation mark. The source label is an external human-corrected reading, checked against the selected crop by one model reader.

## Selection and attrition

The [archive listing](source_audit/scans.jsonl) contains one excluded pilot, 13 later files and 87 eligible files. Of 40,819 table cells in scope, 2,700 had no line, 2,549 had multiple lines, 23,934 failed the standalone numeric rule and 5,082 had the wrong digit count. This left 6,554 eligible fields. The [full position ledger](source_audit/cells.jsonl) records the reason for every decision, including 5,954 eligible fields skipped by the cap. The [draw](source_audit/draw.jsonl) includes all 600 prospective positions.

| Stage | Marked | Unmarked | Total |
| --- | ---: | ---: | ---: |
| Eligible | 2,399 | 4,155 | 6,554 |
| Drawn | 300 | 300 | 600 |
| Withheld by screen | 68 | 28 | 96 |
| Retained | 232 | 272 | 504 |

The [screening ledger](sealed/annotations.jsonl) includes 94 flagged observations and two unflagged disagreements. Of the 94 flagged positions, 78 otherwise agreed and 16 disagreed or could not be read. Visual concerns included 58 possible clips, 29 uncertain digits, four cases of foreign or potentially confusing ink, four uncertain marks and one general uncertainty. A field can carry several flags. Withheld cases were never replaced. The [retained summary](sealed/summary.json) records three agreements on mark position with different readings of mark type. The released reference always retains the upstream mark.

An unambiguous boundary rule or a clearly separate neighboring fragment could remain visible. There are 120 retained fields with the rule note alone, 122 with the fragment note alone, 102 with both and 160 with neither. Such notes involve reader judgment and can miss a trace of ink. The blind crops preserve the original pixels throughout each aperture.

## Matched comparisons

The original 300 pairs matched spread, digit count and rectangle dimensions. Of these, 124 also had exactly equal digit sequences after removing punctuation. The retained set includes **213 complete pairs**, 78 individual fields whose partner was withheld, and **87 complete pairs with equal digits**. The latter span 36 distinct digit sequences and five spreads. Of the 87, 73 have two digits and 14 have three. Only 18 pairs share a table, and one shares its column. No pair intersects its own partner. In the full retained sample 149 fields intersect another selected aperture and 92 intersect another selected line's bounding rectangle. Actual strokes need not overlap. Treat neighboring crops as dependent.

The [geometry summary](sealed/diagnostics.json) tabulates digit counts, mark sites and shape-only bounds. The [additional context checks](reports/context.json) count shared tables, borders and overlaps after screening. These checks do not alter inclusion or pairing.

## Scorer boundary

Only [blind/inputs.jsonl](blind/inputs.jsonl) and the PNGs it names enter the scorer. Paths are relative to the blind directory. Each line supplies an opaque string ID, n_digits as an integer, and image as a relative path. Use one fixed answer per input. Return 0 for no internal mark and the number of digits on the left for a single internal mark. A valid site lies strictly between 0 and n_digits. Commas, periods and raised points have identical status for this task.

Keep all other files out of method development and prediction. This includes the [labels](sealed/labels.jsonl), sampling ledger, source archive, visual sheets, responses, pairing metadata and shuffle key. The separation is procedural. The hashes establish identity without encrypting the files. The blind order is a seeded permutation. The scorer receives neither a reference digit sequence nor an alternative reading. Freeze methods and predictions before opening the label file.

The label key contains the exact source string in label, the ASCII digit sequence in digits, the answer index in mark, the original punctuation in symbol, and the page image ID in scan. Use id for one-to-one merging with the blind manifest. The four box coordinates are zero-based and half-open [left, top, right, bottom) on the native source JPEG, measured from the upper left. The table and cell indices are zero-based in document order. The row and column attributes come from the upstream PAGE cell. Pair identifiers refer to the original draw. For a pair-only diagnostic require both retained entries with the same pair_id. For exactly matched digits require their digits fields to be equal as well.

## What the visual screen adds

The source [paper](https://www.sciencedirect.com/science/article/pii/S2352340924002439) documents manual table segmentation, manually corrected line boundaries, Tesseract-seeded readings, and two rounds of correction by different transcribers. The second person saw the first correction. The pilot showed that a numeric label could omit a printed suffix. A Codex GPT-6 visual reader inspected all 600 shuffled crops before opening the comparison. The reader knew the study and pilot. No source identifiers, reference strings or system predictions were displayed alongside the sheets. There is no new human sign-off on the cropped regions. The model's earlier exposure to the publication cannot be excluded.

The [sampling plan](SELECTION.md) fixes the rule. The first [commitment](custody/BEFORE_TEST.sha256) covers the rules, pilot, file metadata and seed. The [draw](custody/INITIAL_DRAW.sha256) predates test image retrieval. Separate digests cover the [crop sheets](custody/REVIEW.sha256) and [visual observations](custody/OBSERVED.sha256). These identify file content. The ordering of those actions is a process disclosure.

The deposited ZIP folder name ends in 44f2cd8. The archive comment and independently retrieved Git file identities point to the pinned release commit a5498863e83e9e020e61d347b45207e0a9bfe62a. The folder name has no role in the version check. Check the deposited ZIP by digest, the release's commit in its archive comment, every Git blob in the supplied file listing, and the exact pilot and image-list bytes. The published table-preserving variant has 101 XML/image pairs. The image files can be double-page spreads. Number of files and number of printed pages differ.

## Reproduction

Use CPython 3.12 with Pillow 13.0.0. The original environment used CPython 3.12.13, Pillow 13.0.0, libjpeg-turbo 3.2.0 and zlib 1.3.1.zlib-ng. Other decoders or PNG encoders may differ. Use the blind PNGs as canonical inputs. Run from this sample's root after installing [the pinned dependency](requirements.txt).

```sh
shasum -a 256 -c custody/CATALOG.sha256
python methods/audit.py
python methods/audit.py --cache cache
python methods/controls.py
```

The checksum command checks the release inventory. The auditor verifies commitments, the blind roster, image metadata, pixels, screening decisions and pair invariants. With --cache it checks native images and every drawn XML field directly without calling the selector. The controls exercise five failure cases using in-memory copies. See the [validation record](VALIDATION.md). The primary source archive and all selected images are in cache. Keep the committed pilot, release tree, URL listing, observations, key and method modules together for replay. To re-fetch them, choose empty paths with the same arguments and add --fetch to the preparation step. An existing mismatched file stops the replay.

```sh
python methods/prepare.py --cache cache --out replica
python methods/finalize.py --out replica
python methods/audit.py --out replica --cache cache
python methods/context.py --out replica
```

These commands reproduce the original membership, crop bytes, frozen visual screen and blind release using the immutable commitments and observations here. To repeat the visual review independently, give a fresh reader only the numbered files in review/sheets and the criteria in SELECTION.md. Each sheet contains 10 rows of three slots. Save new readings separately.

## Limits

Selection conditions on published numeric labels, available localization and unambiguous visual agreement. The screen can favor cleaner fields. The paired design deliberately alters prevalence. Report complete pairs separately from all retained fields, preserve abstentions and account for repeated fields within scans. The mark index carries no semantic guarantee about a decimal, a thousands separator, a date or a unit. The digit-count condition gives a method more information than an end-to-end transcription pipeline would necessarily have.

Aperture dimensions are fixed within scan and digit count. For a matched pair, a rule that only observes width, height and digit count must choose the same site on both members and can be right on at most one. Ink width, glyph distribution, printing style, surrounding lines and border remnants can still carry additional information. Same-digit matching controls the text content more closely while preserving all differences in the native scene. The diagnostic cannot alone demonstrate a causal effect of a mark, characterize a deployment population or establish performance on other publications.

See [source rights and attribution](NOTICE.md). No evaluated recognition or verification system was used to produce this sample.
