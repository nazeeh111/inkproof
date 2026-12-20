# Frozen sampling procedure for the scripts panel

This is a curated verification challenge on publisher-supplied PDFs. Selection
uses author or publisher markup and registration to the actual PDF. No OCR,
layout verifier, answer-dependent filters or selected failure examples enter
the panel. A single curator (an AI assistant) registers and visually checks
locations. Independent labels come from the external source files, never from
this curator's guesses, PDF geometry or pixel measurements. This is neither
a human-label study nor an estimate of natural error prevalence.

## Sampling frame

Pin the existing files in these three GitHub revisions. Take the authored body
text and math from these sources only, omitting figures, photographs, third
party inserts, links, footnotes, citations as scripts, and generated content
such as page numbers. Prefer ordinary inline and displayed equations, ordinary
numbers and scientific quantities. The journal list is purposive, selected
through searches for scientific notation, numerical methods and units. The
first textbook's charge chapter and a JOSS markup exemplar were inspected for
format before this freeze. No candidate was generated or scored.

| Family | Repository | Revision | Frame |
| --- | --- | --- | --- |
| Physics | OSTP/PhysicsArtofModelling | 0f855aea4ab07beafe56413fe9f35c1f37c4c469 | tex/BuildingModelsToDescribeOurWorld.pdf and tex/{ChargesFields,Gravity,MagneticForce,Current,SpecialRelativity,Gauss,Induction,Circuits,Potential,FluidMechanics,DescribingMotionIn1D}.tex |
| Mathematics | pelegs/maths_book | ec8fafcda113946734e11b3eb2b621af70898a23 | bookmain.pdf and chapters/{intro/{exponentials_logarithms,complex_numbers,polynomials,combinatorics,relations_functions,math_symbols_sets,trigonomentry,exercises},calculus_1D/{sequences,derivatives,taylor_series},linear_algebra_intuitive/{vectors,matrices,linear_systems,eigenvectors}}.tex |
| Journal | openjournals/joss-papers | bb380e77c05cfffe2b612a2f1a9a2ea6060db173 | JOSS 04383, 04992, 06003, 06393, 06481, 06644, 06737, 07009, 07357, 08028, 08448, 08817, 09344, 09386, 10605, 10833, each PDF and JATS when both present |

Require an explicit reuse grant permitting redistributable adaptations,
original-article attribution and pinned file hashes. Use CC BY-SA 4.0 on
derived physics crops, CC0 1.0 for the math book, CC BY 4.0 for eligible
JOSS articles. Record missing, overlarge (25 MB per textbook, 3 MB per journal
PDF) or license-ineligible sources. No new sources after this selection freeze.

## Registration and labels

Use explicit source TeX ^ or _ with a single letter or numeric base and a
literal numeric operand (optionally signed), or corresponding sup/sub or
MathML, or an explicit exponent in a TeX SI/num scientific literal printed as
a power of 10. For the latter check the mantissa and exponent against the
publisher PDF. For controls, split consecutive digits inside a *single*
ordinary source numeral. Digits in script arguments, mixed levels, diagrams
and unknown macro expansions are ineligible as baseline controls. Exclude
any mark with a stacked second operand on the same base. Source markup sets
the position label before checking the visible result.

Require exact normalized target characters and registration of their context
to the same occurrence. Use source line and offset, supporting context, PDF
page, text-layer character indices and bounds. Normalize Unicode mathematical
letters, ligatures, whitespace, typography of signs and routine TeX markup.
An unambiguous anchor needs either a unique surrounding string shared by
markup and PDF text, or direct manual alignment with distinctive surrounding
text or math on a named page. Do not use the PDF vertical displacement or
font size to infer the label. Visually review each admitted pair of regions
and reject mismatched source versions, unseparable targets, clipping, spurious
fragments of other glyphs in the apertures or otherwise ambiguous registration.
Record exclusions at the review stage. Use no output from any verifier.
If needed, document registration implementation repairs before the final
input seal. Never substitute new examples after scoring.

## Construction and blinding

1. Primary matched sets consist of three *different* occurrences from the same
   family. Match **exactly** the operand (one identical digit) in a superscript,
   a subscript and a normal numeral. Prefer the same base where available and
   ordinary powers of ten among superscripts. Matched journal articles can
   differ. Use identical crop geometry and the same two half-open apertures
   across every member of the set. Vertically both apertures span the full
   common band. Horizontally use disjoint windows with the boundary between
   the two glyph groups. Use tight source bounds to center and register them,
   covering the complete target and excluding other marks. Choose trim and
   alignment using only PDF glyph bounds, page margins and pixel registration.
   No resizing, re-typesetting, masking, synthetic degradation, translation of
   individual marks or other pixel edits. The entire raster must be a single
   rectangular crop of the PDF page, rendered at 216 dpi grayscale with PDFium.
2. A separately identified supplemental challenge retains scientific exponents
   on 10, prioritizing complete signed or multi-digit exponents. Include both
   sign and digits in a signed operand. Use common vertical bands here as well.
   Report this arm separately. It intentionally tests exponents and does not
   carry the balance guarantee of the primary matched sets.
3. Aim for up to 24 complete triples and up to 20 supplemental exponents per
   family. Use multiple pages, distinct target instances, varied digits and
   base letters when available. Start from automatic contextual matches,
   optionally supplement by manual registration where the text layers differ.
   Prefer broad coverage of eligible pages, source sections and journal papers.
   Within equivalent choices prefer stable hash order. Keep shortfalls visible.
   No occurrence may be re-used in any arm. No word or target may cross a
   line. Source-identical duplicate primary crop pixels do not count twice.
4. Save PNGs losslessly with opaque identifiers assigned independently of
   label, order rows by ID, omit source and transcript from the blind manifest
   and hold native PDF character bounds, set membership, supplemental status,
   source identifiers, selection audit and answer file separately. Also retain
   derived native boxes for a secondary condition. Hash the anonymous inputs
   and reference files before transfer. Never send an individual case or a
   label to the scorer while they are fixing their analysis.
5. Re-read the files and independently check PDF text and coordinates against
   source and raster. Confirm full agreement of reconstructed crops, dimensions,
   blind inputs and source commitments, and every matched set's exact box and
   digit balance prior to release.

Sampling and visual registration are deliberately curated, not exhaustive.
The scope is the local position of nominated marks on clean, real typeset
pages. No generalization to discovery, OCR, scanned pages or interpretation
of mathematical meaning follows from this panel.
