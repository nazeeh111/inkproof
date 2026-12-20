# Script placement on research article pages

This is a transfer test of the position of a nominated operand beside
a base. The marks are original published text from chemistry, materials
science and quantitative research. The [NLM open-access archive](https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/)
supplies the article PDFs and their structured JATS XML. Each operand's
intended placement comes from ordinary text, explicit subscript or
superscript markup, or simple MathML. The PDF text layer locates those
characters. Poppler renders each full page at 150 dpi in grayscale. Each
stimulus is a single lossless rectangle from that page.

The [sampling protocol](SELECTION.md) was committed by SHA-256 before the
article files were opened. The curator used neither OCR nor a position
verifier. Individual examples, associations and answers were withheld
while the analysis was being fixed. See the [registration audit](sealed/REGISTRATION.md)
for selection counts, implementation details and limitations.

## Blind interface

Use only `sealed/blind.jsonl` and `sealed/images/<id>.png` for the
primary condition. Each row has the keys `id` and `boxes`. The first
box nominates the base, the second the operand. Coordinates are
upper-left-origin integers in the order `[x0, y0, x1, y1]`, with an
exclusive upper bound as in `gray[y0:y1, x0:x1]`. Both boxes cover
the full image height. If a program requires strings, use the same
placeholders throughout. No recognized text is supplied.

Each triple uses exactly the same two blind boxes and one of each
placement. The matched stratum also fixes the operand text. The
challenge stratum allows different operands in order to retain less
common notation. Analyze the strata separately. The optional
`sealed/native.jsonl` uses the same PNGs and tighter PDF-derived
boxes. Those boxes can reveal placement directly.

## Source audit and reuse

After fixing the analysis, use `sealed/reference.jsonl` for the
association between an image and its source. The fields `set`, `arm`
and `position` identify the triple, stratum and source label. The
`paragraph` is one-based among all paragraph descendants of JATS
`body` in document order. The offsets `start`, `split_at` and `end`
refer to the unnormalized Unicode string obtained by concatenating
that paragraph's text nodes, starting at zero. The `node` path holds
zero-based child indexes from the paragraph to the script element.
A plain-text control has an empty path. The separate
`sealed/crosscheck.json` records the XPath, original strings and
two text readers' character origins in PDF points.

PDF pages are one-based and PDFium character indices are zero-based.
The field `char_bounds` uses PDF points with a lower-left origin.
The crop and native rectangles in the reference use full-page
raster coordinates. The supplied native manifest converts them to
crop-local coordinates. `sealed/images.jsonl` pins both the PNG
file and the decoded grayscale bytes for every crop.

Retain the [article credits and license notice](sealed/ATTRIBUTION.md)
when sharing the images. Published text and its image excerpts carry
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) separately
from the project software. The full papers and the private working
files are excluded from the distribution.

## Reproduction

Run commands from this directory. The reference environment used
Python 3.12.16, NumPy 2.3.5, Pillow 13.0.0, pypdfium2 5.13.0 with PDFium
153.0.7999.0, lxml 6.1.1, pdfminer.six 20251230 and Poppler
`pdftoppm` 26.11.0. The independent extraction uses lxml and
pdfminer.six. The compact integrity check needs no original papers.

```sh
shasum -a 256 -c SHA256SUMS
python replay.py --compact
```

To verify the registered locations against the original articles,
use the commands below. Only the fetch step requires HTTPS and curl.
It downloads the missing archive files in the [pinned catalog](sources.json)
to `sources/` and refuses any byte mismatch. NLM may revise data under an existing
version identifier. Preserve the original files if long-term replay
is required.

```sh
python fetch.py --fetch
python replay.py --independent
```

The full replay checks the XML, contextual uniqueness, PDF characters,
positions, page hashes, image boundaries, unmodified crop pixels and
two independent extractions. For a fresh PNG directory, append
`--output regenerated-images`. This compares decoded pixels, allowing
for differences in PNG compression. Antialiasing or full-page image
decoding can vary across Poppler builds. Use the supplied PNGs for
direct comparisons.

## Reproduce candidate selection

Use a fresh copy with the downloaded sources. The commands below
rebuild the source alignments and the selected rectangles. The final
build requires a new destination. Keep the local source cache under
`sources/` and the intermediate files and private review sheets under
`tmp/` out of the distributed package. The [registration exclusion log](review.json)
is frozen. Candidate generation contains no call to a model or scorer.

```sh
python anchor.py
python crosscheck.py --all-xml
python geometry.py
python windows.py
python choose.py
python crosscheck.py
python build_panel.py rebuilt
python audit.py --panel rebuilt
python replay.py --panel rebuilt --independent
```

Compare the regenerated files under `rebuilt/` to `sealed/`.
The optional `python sheets.py` creates enlarged inspection sheets in
`tmp/pdfs/` showing source text, surrounding page pixels and the base
and operand regions. Keep these sheets away from a blind scoring run.
