# Exploratory supplement · forced choice with CTC

**Plan dated 2026-12-17 UTC.** Written after the original InkProof study and
before computing these supplemental crop scores, including the development
smoke test. This is a local preregistration for a secondary analysis of an
existing evaluation set. It cannot restore an untouched test set or change
the [original study](../STUDY.md), its primary endpoint, or its decision criteria.

## Question and comparison

Can a recognizer choose the right number when handed exactly the same two
strings as InkProof? A greedy read and its confidence discard most of the
recognizer's evidence. The first comparator sums the probability of every CTC
alignment of each candidate on the same crop. The second asks whether
subtracting its score on a clean typeset version helps. Report both even if
either loses. Do not use the outcomes to tune the scorer.

The rendering idea comes from [Dubey and Saxena's LOCUS paper](https://irojournals.com/iroiip/article/view/2484).
Their [zero-shot score](https://github.com/Shikhar2004-prog/LOCUS-OCR-Verification/blob/c0965b84048204a10807c712221c25f4fe1a1989/code/locus.py#L331-L335)
combines two verifiers and compares a claim with its strongest rival. Here
one PP-OCRv6 small model scores an externally supplied pair. We omit graph
construction, learned verification, adaptation and candidate discovery.
This heuristic does not reproduce LOCUS. Subtraction may favor a string
that is difficult for the recognizer even on clean paper. No assumption of
prior cancellation or calibrated correctness is required.

## Fixed inputs and scoring

1. Use all 1,402 retained numeric fields in the frozen real catalog, six
   publication series. No additional exclusions. Use `controlled(page)`
   from [trials.py](../trials.py), including fields with a clean submitted
   claim. Supply the literal original and foil, reversed if the first byte of
   SHA-256 of UTF-8 `page/id` is odd, as in [study/run.py](../study/run.py).
   Preserve punctuation, signs, case and leading zeros. Only image paths,
   image hashes, IDs, exact half-open boxes and pairs go into the scoring
   job. It receives neither the answer index nor prior engine outputs.
2. Use the pinned [PPRecognizer](../extractors/recognize.py), RGB over
   white, original crop, CPU batch one, single thread, unchanged resize,
   normalization and padding. Use the complete frame distributions including
   blank index zero and all padded timesteps. Use float64 log-space CTC
   forward recursion, allowing a two-state skip only onto a different
   nonblank label. No pruning, vocabulary renormalization, length penalty,
   clipping, fitted weights, thresholds, or greedy confidence.
3. Raw score for string `s` on crop `x` is `log P_CTC(s | x)`. Adjusted
   score subtracts `log P_CTC(s | render(s))`. Render each distinct literal
   once in bundled regular Tinos, 48 px, Pillow BASIC layout, black on white,
   integer text bounding box with 4 px on each side. Use the same PP
   preprocessing. Render scores are independent of pages and labels.
4. The greater score wins. Exact equalities are ties. Zero numerator is
   negative infinity, including impossible CTC alignments. Two such scores
   tie. A missing or ambiguous character or an unsupported source aspect
   ratio makes both comparisons unavailable for the field. An unsupported
   render aspect ratio or zero denominator makes only the adjusted comparison
   unavailable. Reject corrupted inputs, malformed distributions, missing
   fields and runtime failures. Never silently remove observations.

## Reporting

Join by page and field only after scoring. Check the cohort, boxes, hashes,
offered order and literals against the catalog and original study ledger.
Use its frozen `closed_strict` preference including any nominal preference
on an abstention. Count ties and unavailable comparisons as misses. Report
correct, wrong, ties, unavailable and strict accuracy over the full
denominator for each CTC comparator. Report InkProof strict accuracy and
its recorded tie count. Show paired counts and accuracy differences for
InkProof minus raw, InkProof minus adjusted, and adjusted minus raw.

Use 4,000 paired percentile bootstrap draws of publication series with
replacement, seed 19387 and field-weighted accuracy within a draw. Give
95% intervals, per-series and leave-one-series-out results, plus the
original study's sensitivity check combining the two weather series.
Six clusters and possible dependence limit inference. No significance
tests or selection of a winning comparator. This supplied-pair exercise
cannot estimate error detection, candidate discovery, natural OCR error
rates, user workload or autonomous correction.

Before a full run, test tiny enumerated paths and the first six eligible
development fields for wiring only. Record any deviations and their timing
separately alongside results. Keep the original protocol, ledger and this
plan unchanged.
