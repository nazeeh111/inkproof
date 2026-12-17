# Photographed receipts · external transcription test

These **924 numeric word boxes from 100 real Indonesian receipts** provide an external reference independent of InkProof's development readers. The images and annotations come from CORD v2, an existing OCR and parsing dataset. The [original paper, §§2.1–2.2](https://openreview.net/pdf?id=SJl3z659UH) describes crowd annotators and separate inspectors. The [publisher](https://github.com/clovaai/cord/blob/327310ce58c1623255821d062b3a759ff3789e3c/README.md) reports a further review of annotations for v2. This provenance does not establish two independent human readings of every field, rule out OCR assistance or guarantee a correct answer for a damaged print.

All examples are test inputs. Analyze this supplementary distribution separately from the original corpus. The receipts form **one domain**, with many fields per purchase. Resample receipts as clusters for within-domain intervals. Published OCR models may have seen this public dataset. No result here can establish that such models encountered unfamiliar images.

## What was selected

The [selection rule](SELECTION.md) was written before opening the photographs or counting fields. It retains all 100 receipts in the CORD v2 test split at the resolution distributed by [Nextia Learning](https://github.com/Nextia-Intelligence/nextia-learning-labs/blob/efb3a7c9e2c79c07b45e72cf06ccad16525e5308/C13/read-real-receipts/dataset.md). Their adaptation converts the original PNGs to JPEG. Seventeen receipts with 198 retained fields were also downsized. [Attribution and licenses](NOTICE.md) cover both adaptations.

Of 2,356 annotated words, 791 fall outside the selected classes and 641 more fail the literal numeric rule. No eligible word failed the geometry check. All 924 retained strings come directly from the published word transcriptions. This includes six words marked `is_key` in numeric categories. Literal transcription is the target, regardless of the semantic role or the total implied by the receipt.

| Observation | Count |
| --- | ---: |
| Single digit fields | 273 |
| Fields containing a comma | 416 |
| Fields containing a period | 203 |
| Multi-character values beginning with zero | 3 |
| Axis-aligned boxes overlapping another selected box | 181 |
| Absolute tilt above 5° on the top annotated edge | 32 |
| Crops spanning fewer than 32 grayscale levels | 8 |

These properties overlap. [Summary data](summary.json) include the category and length counts. Heights range from 12 to 113 pixels with a median of 34. The 116 intersecting pairs occur on 41 receipts. A clipped edge or a faint stroke can make a publisher's reading hard to recover from these pixels. Keep such cases, including abstentions, in the denominator.

## Using the data

The [catalog](pages.jsonl) contains one JSON object per photograph. Each field has a page-local ID, literal `text`, a pixel `box`, the original CORD `quad`, its `category` and `source_key`. For instance, ID `l003w00` denotes zero-based `valid_line[3].words[0]`. Use the receipt ID and field ID together as the sample key. The original CORD dimensions and projected JPEG dimensions appear in each record.

For fair comparisons, give recognizers only pixels, IDs and boxes. Give the verifier these same inputs plus the submitted readings. Withhold the semantic fields and reference values. Use exact boxes, disable edge search and leave whole-page coverage off. The distributed grayscale PNGs keep only the source rectangles, with all other pixels white for privacy. All selected pixels retain their original JPEG positions. This design cannot test detection, omitted words elsewhere on a receipt, or end-to-end layout extraction.

Each half-open box `[x0, y0, x1, y1]` has its origin at the upper left. Each coordinate of the CORD quadrilateral is scaled separately in x and y by the actual dimension ratio. Minima are rounded down and maxima up. No deskew, margin expansion or vocabulary correction is applied. Dot and comma substitutions remain literal errors even when their semantic interpretation is uncertain.

## Audit and reproduction

From this directory, with Python 3.10+ and Pillow installed, run `python prepare.py`. The offline audit checks the selected reference content, dimensions, projected boxes, encoded and decoded image digests, masks and field counts. The canonical catalog SHA-256 is `6abf91e2cf939b508115f851a661fde9bc993af2702acbbb5cb8b1997f08033a`.

For an independent source check, run these commands in a scratch copy. The public source archive contains the full anonymized photographs. Keep it outside distributed artifacts.

```sh
curl --fail --location --output sample.zip https://raw.githubusercontent.com/Nextia-Intelligence/nextia-learning-labs/efb3a7c9e2c79c07b45e72cf06ccad16525e5308/C13/read-real-receipts/data/cord-v2-test-sample.zip
python prepare.py --archive sample.zip
python prepare.py --archive sample.zip --out rebuilt
```

The source audit checks the archive's SHA-256 and its internal hashes, selects every field again, and compares the exact grayscale bytes inside every rectangle. The reference build used CPython 3.12.13, Pillow 13.0.0, libjpeg-turbo 3.2.0 and zlib 1.2.12. Rebuilding with a different JPEG decoder may change pixel rounding. PNG encoders can change file bytes without changing the underlying pixels. The evidence digest in `prepare.py` binds the text, geometry, provenance, and decoded pixel hashes independently of the PNG compression. Use the distributed images for comparisons.
