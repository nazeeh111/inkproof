# Registration audit

## What was sampled

| Family | Documents | Distinct PDF pages | Matched triples | Extra powers of ten |
| --- | ---: | ---: | ---: | ---: |
| Journal of Open Source Software | 13 | 23 | 9 | 20 |
| Mathematics for Science Students | 1 | 54 | 24 | 6 |
| Introductory Physics | 1 | 72 | 24 | 20 |
| Total | 15 | 149 | 57 | 46 |

The matched arm has 171 crops. Every triple contains the same operand digit
in a superscript, a subscript and an ordinary numeral. The two boxes and
image dimensions agree exactly within each triple. The base is also identical
between the raised and lowered examples in 25 triples and between the raised
and baseline examples in six. Four of the latter use the identical base
`10`. All 57 controls split consecutive digits of real source numerals.
The same digit need not have the same font, point size, weight or shape in
all three examples.

A separate arm adds 46 complete powers of ten, including the sign when
negative. All are superscripts. This arm cannot measure false alarms on flat
or lowered operands. Across both arms, 60 targets are powers of ten and 35
have negative exponents. A power of ten may stand alone or follow a mantissa.

The two book families met the 24-triple cap. In the journal material there
were fewer isolated numeric scripts with shared digits and compatible crop
margins. The math book had fewer distinct supplemental exponents. Document
and page counts include only retained targets, whereas the source inventory
also includes unselected files.

## Ground truth

The labels were assigned from the authors' TeX, journal JATS tags or TeX
inside JATS. For 29 of the 217 locations, the source instead uses an explicit
scientific literal inside an SI or num command. The printed mantissa, base 10
and exponent were checked in sequence against that literal. The other sources
are 123 explicit TeX scripts, eight JATS script tags and 57 plain runs of
digits. Markup specifies typesetting intent. It does not establish whether a
printed calculation, unit or reported value is correct.

A single AI curator visually inspected every retained raster against the
surrounding PDF image and original markup fragment. The curator had no
verifier results. There were no human readers. PDFium and pdfminer.six
provide separate registration checks on the same underlying PDF text layer.
The latter extractor found exactly one matching normalized character whose
rectangle enclosed the PDFium glyph midpoint for each of the 563 glyphs.
The second parser does not provide the placement label.

## From source files to targets

The pre-extraction [selection record](../SELECTION.md) specifies the frame,
roles, constraints and caps. Implementation details below describe the actual
curated sample. They were resolved during registration before any scoring.

1. The parser retains a narrow grammar of literal TeX and JATS scripts and
   contiguous numeral fragments. Source and PDF text are projected to a
   common character stream with NFKC normalization and harmonized minus
   signs. Text surrounding each marked string must contribute at least ten
   additional normalized characters overall. The longest matching context
   must uniquely locate that occurrence within the PDF. Context can come
   predominantly from one side. No font, baseline or ink measure assigns a
   reference position.
2. The text matches produced 5,479 candidate registrations, including
   overlapping fragments of numerals. Reject 348 with intersecting horizontal
   bounds, leaving 5,131. Of these, 4,757 admit at least one aperture layout
   with a constant background guard around the crop and a clear split. The
   candidate count measures outputs of this parser and is not a census of
   printed scripts.
3. Candidate groups use exact digit and family matches. The picker cycles
   through digits, starting with smaller cohorts, and finds the intersection
   of feasible aperture dimensions. It prefers available base matches,
   powers of ten and previously unused pages, sections and terms. Hash order
   settles ties. No registered character index is reused. Supplemental
   exponents use the remaining locations. Selection within each arm is
   deterministic given the [review log](../review.json).
4. Review removed 17 duplicate crops, four incomplete decimal bases, four
   incomplete accented bases and one partial unit. Reapply matching with
   these locations excluded. Retained pixels were checked again. No two
   complete crop rasters have the same SHA-256 digest. Trimming each image
   to the smallest rectangle containing pixels different from its modal
   gray value leaves 194 distinct patterns, with at most three repetitions.
   Repeated type, fonts, source templates and pages make observations
   dependent.
5. During registration the builder was corrected to count UTF-16 surrogate
   pairs as a single visible character while retaining PDFium's original
   index, and to include the source end offset when identifying overlapping
   numeral fragments. Journal markup in the publisher's `paper.jats/`
   subfolder was located at the originally pinned revision. These repairs
   did not alter the document frame. Bibliographic years are omitted because
   publication metadata is inconsistent across JATS files.

## Reading a reference row

- `id` is the first 24 hex characters of SHA-256 over the UTF-8 string
  `source#start-end/pdf/page/firstIndex`. The registration key includes
  neither the position nor a method's response. `set` identifies a matched
  triple or is null for `arm=power10`.
- `source` and `pdf` are paths relative to the downloaded source root.
  [The manifest](../sources.json) supplies the exact remote URLs, byte lengths
  and hashes. `line` and `column` are one-based. `start` and `end` are
  zero-based half-open Unicode text offsets after universal newline decoding.
  For SI commands they delimit the exponent part beginning with e or E.
- `anchor` records left and right context lengths and the digest of the
  normalized context including both groups. `indices` are zero-based PDFium
  character indices on the given one-based PDF page, in reading order.
  A supplementary Unicode character uses its first code unit.
- `char_bounds` records each glyph's PDFium rectangle in points, in left,
  bottom, right, top order from the lower left. `crosscheck.json` contains
  corresponding pdfminer.six rectangles keyed by the same ID under `uid`.
- `crop` and `native` are half-open rectangles in upper-left-origin pixels
  on the unmodified page rendered by PDFium at scale 3. Coordinates use the
  actual rounded-up raster size with outward rounding. `split` is the x
  boundary in crop-local pixels. The base occupies the left aperture and
  the operand the right.
- `images.jsonl` pins each lossless PNG and the raw row-major bytes of the
  decoded grayscale plane. The image file for a given ID is `images/<id>.png`.

## Interpretation

These are clean, born-digital documents with nominated regions. The common
windows remove direct vertical-coordinate cues, but shapes, type choices,
digit widths and base characters can correlate with position. Exact
matching of every glyph pair across all positions was not required.
Histories of this same panel should not be reused as fresh blind validation
after a method is changed. Scanned pages, locating scripts without boxes,
OCR error frequencies, formula parsing and document-level prevalence remain
outside the design.
