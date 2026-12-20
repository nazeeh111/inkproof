# Registration audit

This is a deliberately curated test of local script position. The unit of
matching is a triple. Each triple has one ordinary baseline operand, one
subscript and one superscript. The image width, image height and two
full-height windows are identical within every triple.

## Scope

| Stratum | Target triples | Retained triples | Crops | Article versions |
| --- | ---: | ---: | ---: | ---: |
| Matched operand | 30 | 11 | 33 | 18 |
| Challenge | 24 | 24 | 72 | 23 |

The 105 crops come from 95 paragraphs on 86 PDF pages in
23 articles. They use 35 distinct aperture geometries and
31 PDF font names. A font name can identify a subset of a typeface.
There are 100 distinct triples of base text, operand text
and placement. A repeated expression has at most three occurrences and no
repeated font tuple. All tightly trimmed grayscale ink arrays are distinct.

The matched stratum uses 3 distinct normalized operands.
The base text varies within 11 of the 11 matched groups.
The design does not balance base text. The challenge stratum matches apertures
and placement counts while allowing different operand strings. Shortfalls
from the targets reflect the strict joint requirements, the order of
matching and the limited range of source notation. This is a greedy
selection. More combinations might be possible with reassignment.

## Source commitments and attrition

The [frozen protocol](../SELECTION.md) covers 26 article versions.
The [source catalog](../sources.json) pins 75 retrieved files totaling
80,174,183 bytes. Of these versions, 24 supply an eligible
JATS and published PDF pair. The remaining frame entries are listed below.

- PMC10819118.1. The PDF exceeded the size limit (36102095 bytes).
- PMC6747562.1. The archive identifies this article as a review.

The NLM archive metadata classified the eligible pairs as open access
under CC BY, without manuscript, retraction or historical OCR flags.
Each article registered here also has a CC BY 4.0 grant in its JATS
permissions. The XML and PDF file digests matched the corresponding
archive metadata. The same DOI was present in all three files.
See the [attribution notice](ATTRIBUTION.md).

| Registration stage | Count |
| --- | ---: |
| Uniquely aligned candidate positions | 9571 |
| Valid text-layer geometry | 8155 |
| At least one intact common-band crop | 3307 |
| Reviewed exclusions before scoring | 42 |
| Sealed positions | 105 |

Each stage counts candidate splits. Some candidates overlap the same
source token, so these figures do not measure the incidence of mathematical
notation. Only the final positions have disjoint occurrences. The final
matching and deduplication steps also omit many valid alternatives.

## Registration procedure

The curator fixed the sampling frame and conditions before retrieving
article XML and PDF data. The program selects direct body paragraphs
under the article body or a section. It reads plain text and explicit
single-level JATS or inline MathML scripts. It omits citations, complex
or paired scripts and other nested material. The label is fixed in the
XML pass. Deterministic hash order limits common ordinary controls per
article to three per base and operand, with upper bounds of 240 numeric,
150 letter and 150 alphanumeric candidates. Explicit scripts have no such
thinning. Context matching normalizes Unicode and typography, retains
letters, numbers and common mathematical delimiters and requires an
unambiguous match in both the whole XML text and whole PDF text. At least
ten surrounding characters and the entire nominated sequence must agree.

The PDF text layer provides registration. PDFium records each character
index, font name and rectangle. Poppler renders complete original pages
at 150 dpi in grayscale. The reference carries the SHA-256 digest of
each decoded page as well as integer crop coordinates. Both full-height
windows contain their respective native PDF boxes. Each crop has at
least two blank rows above and below its visible content, plus a plain
one-pixel guard just outside all four edges. The boundary never passes
through an eight-connected component of nonwhite pixels.

| Separation at the internal boundary | Count |
| --- | ---: |
| blank column | 50 |
| disconnected ink | 55 |

Registration implementation details were resolved before the seal. Some
publishers place the license link inside the license paragraph or use the
NISO license reference next to an explicit CC BY grant. All confirmed
versions of these formats are accepted. Contiguous pages may render in
short batches. Partial geometry work was resumed by checking source
fields and consumed IDs. Natural low-resolution script gaps do not always
contain a fully blank column. The final separation rule checks every
horizontal and diagonal neighbor across the boundary on all candidates.
Both the original and the expanded checks preserve the source rectangles
and raw pixels. A common horizontal margin of up to seven extra pixels
per side is allowed where the source leaves space. These choices concerned
source registration only. There was no OCR or verifier feedback.

## Independent checks

Two XML readers, ElementTree and lxml, confirm the source roles and exact
strings for all 9,571 contextual matches before final selection.
The lxml record for each retained pair contains an XPath, raw base and
operand, and paragraph text digest. Two PDF readers, PDFium and pdfminer.six,
confirm 318 nominated characters. Their text origins agree within
0.10 PDF point on each axis. The largest recorded coordinate difference
is 0.02701 point. This uses the actual text matrix including rise,
since different fonts' line boxes can fail to enclose a painted math
symbol. The cross-check requires a unique character of the expected
identity at the registered position.

A single AI curator inspected the selected placements and neighboring
page pixels before sealing. This review also screened ordinary text in
the candidate pool for untagged citations and supplementary references.
The [review log](../review.json) records excluded candidates, including
a composite font glyph that prevented character-by-character agreement.
No human annotation or inter-rater study took place. The marks remain
in their original relative positions.

| External source of the sealed labels | Count |
| --- | ---: |
| alphanumeric | 12 |
| digits | 15 |
| jats | 57 |
| letters | 8 |
| mathml | 13 |

## Coverage and limitations

| Source feature, overlapping counts | Count |
| --- | ---: |
| sign and digit | 12 |
| fraction | 2 |
| decimal | 4 |
| multi-digit operand | 13 |
| isolated sign | 8 |
| explicit italic | 15 |
| mathml | 13 |
| mixed case | 22 |
| descender | 12 |
| letter operand | 17 |
| letters and digits | 12 |

Feature names describe source text. Explicit italic counts only marked
italics in a base. Ordinary mathematical italic defaults may occur in
addition. The mixed-case and descender categories are spelling-based.
The two script labels come from markup, while baseline controls come
from ordinary runs of the same article text. Characters, visual size,
font, subject and paper can still correlate with role. A balanced design
cannot remove those differences. Cases share documents, pages and
typography. This panel evaluates nominated positions on existing printed
pages. It provides no evidence about line finding, transcription, natural
prevalence or degradation on historical scans.
