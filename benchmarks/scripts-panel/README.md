# Script placement on publisher pages

This panel tests the position of a nominated operand beside a base. A book or
journal's TeX and JATS markup supplies the intended placement independently
of the raster. The PDF text layer identifies the two groups of glyphs to
inspect. Each PNG is one lossless crop of a whole published page rendered in
grayscale at 216 dpi. No part of a glyph was typeset, moved or edited.

The [selection procedure](SELECTION.md) was committed by hash before candidate
extraction. The scorer received commitments while the inputs and labels were
held separately. The selection code has no OCR or verifier dependency.

## Blind inputs

Read only `sealed/blind.jsonl` and `sealed/images/<id>.png` for the matched
window condition. Each JSON line has an opaque `id` and two integer `boxes`,
in base then operand order. Boxes use the upper-left origin and cover
`gray[y0:y1, x0:x1]`. Both span the entire crop height. Each matched triple
has identical aperture coordinates and image dimensions by construction.
Supply arbitrary identical placeholder strings when transcripts are required.
The `native.jsonl` secondary condition uses tight PDF-derived boxes on the
same images. These boxes can directly reveal position.

Use the [source and registration audit](sealed/REGISTRATION.md) and
`sealed/reference.jsonl` after the analysis has been fixed. For redistribution,
keep the [attribution notice](sealed/ATTRIBUTION.md) with the crops. Its source
licenses apply separately from any software license.

## Replay

Run the following commands from this folder. The reference environment used
Python 3.12.13, NumPy 2.5.5, Pillow 13.0.0, pypdfium2 5.13.0 with PDFium
153.0.7999.0, and pdfminer.six 20251230. The second parser is optional except
for `--independent`. Fetching requires curl and access to raw.githubusercontent.com.
All other steps run offline. Check the compact distribution locally with
`shasum -a 256 -c SHA256SUMS`. The project [software license](LICENSE)
and [notice](NOTICE) accompany the source-specific terms above.

```sh
python fetch.py --fetch
python replay.py --independent
```

The [source inventory](sources.json) pins 67 original files totaling
37,633,175 bytes. The fetcher checks existing bytes, downloads missing files
and refuses mismatches. The replay checks every target's source markup and
context, original PDF text and coordinates, full-page render, crop margins,
split, coverage by the supplied boxes, balanced triples and every PNG hash.
The independent check re-extracts the PDF with pdfminer.six and compares
glyph identities and coordinates with the recorded second-parser evidence.

To regenerate the PNGs in a new directory without the bundled binaries, run
`python replay.py --output regenerated-images`. This checks the decoded pixels
against the pinned raster digests. Different PDF rendering builds can change
antialiasing. Use the supplied PNGs or the reference renderer to avoid mixing
conditions.

### Reproduce selection

The following optional sequence reconstructs candidate discovery and matching
from the original files in a fresh working copy. It writes scratch files under
`tmp/` and applies only the pre-scoring [registration exclusions](review.json).
It never overwrites an existing output panel.

```sh
python anchor.py
python geometry.py
python windows.py
python choose.py
python build_panel.py rebuilt
python replay.py --panel rebuilt
```

The last command compares each regenerated registration with its source.
Compare `rebuilt/{blind,native,reference,images}.jsonl` with the committed
manifests for byte identity. The independent parser receipt belongs to the
supplied panel. Run `python sheets.py` after selection for optional internal
review sheets in `tmp/pdfs/`. These juxtapose the context, the target crop,
a source fragment and the reference. Keep them away from blind scoring.
