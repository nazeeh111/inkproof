# Script transfer panel selection protocol

This sampling protocol is fixed before retrieving or opening article XML or
PDF files. Public search result titles, incidental snippets and archive JSON
metadata were used only for subject, version and license discovery. No trial
crops, OCR, verifier outputs, implementation or evaluation results were used.
The curator sees the source and registrations. The analyst receives only the
protocol commitment, broad design and interface before the input seal.

## Sampling frame

The frame consists of the following PubMed Central open-access article versions.
All are version 1. The units are original research articles, chosen purposively
for chemistry, materials, batteries, atmospheric pollution, quantitative
physics and turbulent flows, including likely difficult typography. It is
deliberately unrelated to the three repositories in the previous panel.

| DOI prefix | Numeric part of PMC accession |
| --- | --- |
| 10.1038 | 5428810, 9374659, 4606739, 10154400, 6403305, 11130217, 6488605, 5013525, 8245635, 9130276 |
| 10.3390 | 7215743, 5344588, 7352254, 10819118, 7504809, 6651157, 8774806, 5848873, 6747562 |
| 10.1371 | 8099096, 4546277, 4546615 |
| 10.1007 | 7518995, 7785555 |
| 10.1080 | 5259964 |
| 10.3389 | 10731378 |

Use the NLM archive's HTTPS objects. Require both JATS and the corresponding
published PDF, matched DOI, original research, no retraction, an explicit CC BY
grant and redistributable article text. Record unavailable, mismatched or
ineligible sources. Skip PDFs over 12,000,000 bytes and XML over 3,000,000 bytes.
Do not expand the sampling frame. Preserve authors, copyright statements,
publication references, licenses, source URLs and hashes. Exclude figures,
captions, tables, quotations, third-party material, links, footnotes, citations,
affiliations, running heads, back matter and incidental labels. Restrict to
paragraphs of original article body text including inline math.

## Label first, register second

1. Label adjacent text from unambiguous author or publisher markup alone.
   Use explicit JATS sup and sub, or simple MathML msup and msub. Retain
   whole single-level operands, including mixed sign and digit, short
   letter strings, decimal numbers and linear fractions when available.
   Use the preceding contiguous letter, chemical element, numeric base
   or short group of letters as base. Do not isolate a fragment of a signed
   operand. Omit stacked, nested, mixed-level, generated or ambiguous runs.
   For baseline controls split consecutive non-script characters inside
   one ordinary text token. Prefer letters adjacent to numbers in model
   names, sample IDs and technical notation, also allowing plain numerals
   and adjacent ordinary letters. Do not use semantic inference about what
   a formula ought to mean. No label may be inferred from raster geometry,
   PDF font size, PDF character positions or model output.
2. Require a unique, normalized contextual alignment in each paired article.
   Save source file, paragraph and text offset or XPath, exact base and
   operand, supporting context digest, page and PDF character indices
   and bounds. Match the actual adjacent PDF characters to the chosen
   source location, allowing typography, ligatures and spacing differences.
   Confirm at least ten surrounding normalized characters, uniqueness in
   the article and the page text, and full correspondence of all nominated
   glyphs with a second parser. No matching across a line or page break.
3. Render whole, unaltered published pages with Poppler pdftoppm in grayscale
   at 150 dpi. Save only a lossless, contiguous rectangular cut per instance.
   No scaling, repagination, digital degradation, background changes,
   moving marks, re-typesetting, compositing, masks or other pixel edits.
   The crop must cover both complete groups. Give the two groups disjoint
   adjacent horizontal windows spanning the entire height of the crop.
   Require a clear split, an unbroken plain guard just beyond each edge
   and room above and below the pair. Prefer several pixels of vertical
   margin on both sides, centering on the base where feasible. Keep native
   PDF-derived windows only for an explicitly separate secondary condition.
4. A single AI curator visually reviews every proposed crop against its
   surrounding page and the source expression before locking the input.
   Reject wrong version, ambiguous placement or alignment, overlap,
   unrelated fragments, clipping, repeated or unreadable marks. Log any
   manual exclusions by stable ID and reason. Document implementation
   repairs before sealing. Rerun the same selection after exclusions.
   No inspection of OCR, verifier results, model traces, predictions
   or downstream decisions is permitted during curation.

## Two strata

* Matched. Aim for up to 30 triples, each containing one baseline,
  one subscript and one superscript from different occurrences, with
  **the same operand and exactly the same blind boxes**, including image
  dimensions. Prefer the same base, or matching letter class, where
  feasible. Prefer letter bases over a uniformly numeric control pool.
  Seek varied operands and typographic contexts. Exact matching is
  required only for the operand and the two windows.
* Challenge. Aim for up to 24 additional triples with each placement once
  and exactly the same blind boxes. Here the operand and base may differ.
  Seek signed charges and powers, multi-digit or fractional operands,
  descenders, mixed cases, italic variables and element symbols. Include
  naturally occurring plain text controls. Prefer close agreement in
  group length while keeping complete scripts intact. Report separately.

Match within and across articles. Seek different sources, pages and
expressions. Use stable hash order within ties. Use no occurrence in
more than one crop, including between strata, and no repeated pixel
arrays. Do not backfill with near-identical examples just to hit a quota.
Report actual coverage and shortfalls. The primary unit of analysis is
the balanced triple. Text identity, glyph shape and typography can still
carry information. These observations are clustered and do not estimate
accuracy on arbitrary documents, scans, detection or mathematical meaning.

## Seal

Blind input rows have an opaque ID and two full-height integer boxes only,
in base then operand order. Sort by opaque ID. Hold images, secondary
native boxes, references, article lists, membership, attribution and
audit separately until the analysis is fixed. Hash the protocol before
the first article-content access, and the complete manifests and PNGs
before any handoff. Verify replay from actual registered sources, two
PDF text parsers, matching constraints, full-page rendering and unchanged
cropped pixels. Never replace any instance after outcome access.
