# LOCUS on the same submitted receipt strings

Local analysis plan recorded 17 December 2026 before opening the saved score arrays, inspecting individual test claims, or scoring the matched subset. Published whole-CORD scores, the LOCUS procedures, example figures and InkProof's previous receipt studies were already public or available. The receipt overlap was checked from annotations first. This is a supplemental diagnostic on previously studied data.

## Question and boundary

How well do the saved LOCUS scores, their graded PARSeq comparator, Tesseract confidence, and the original InkProof visual score rank literal errors in the **same Tesseract claims for the same 924 CORD words**? This comparison changes the pixels, context, training and computation along with the method. It cannot isolate an algorithm effect, estimate a deployment threshold or serve as a leaderboard. Report all results.

## Linkage

Use the existing [receipt selection](../receipts/SELECTION.md) unchanged. Take the [CORD v2 annotations](https://github.com/ZhangjinXu24/Uncertainty-Aware-Document-AI/tree/2a14813caddeaf972b5c5d1d99c54b2b5787fef1/data/CORD) in image ID, valid line and within-line order. Every annotation passes the [LOCUS eligibility filter](https://github.com/Shikhar2004-prog/LOCUS-OCR-Verification/blob/c0965b84048204a10807c712221c25f4fe1a1989/code/extract_crops.py#L15-L41). Use CPython Random(0) to shuffle 19,367 + 2,186 positions first, then all 2,356 test positions. The first shuffle uses the uncapped count. For each test position, assign the published zero-based crop ID. Link by receipt, line index and word index and check all original corners against the pinned receipt catalog. Neither claim text, reference spelling, correctness nor prediction may select or repair a match.

Require this SHA-256 for the 924 triples of receipt ID, field ID and LOCUS ID, in LOCUS order as compact JSON.

`12b8c606d3f3daab4edc4e4bc07c195f2628f44f18f29b57a96cf841ab3a03c5`

After the join, require unique and complete test IDs, all 2,356 correctness bits equal to the LOCUS whitespace-normalized string comparisons, and all 924 literal comparisons consistent with those bits. Stop on any mismatch. Never search for a shuffle that improves agreement.

## Inference and comparisons

Use [LOCUS revision c0965b84](https://github.com/Shikhar2004-prog/LOCUS-OCR-Verification/tree/c0965b84048204a10807c712221c25f4fe1a1989) with the published Tesseract claims. Rank by negative mean probability of correctness for the five fine-tuned networks at 25 support words per class. Reconstruct the graded PARSeq error score as negative confidence on agreement and positive confidence on disagreement, and use negative Tesseract mean confidence. As a reference, flag strings outside the [receipt numeric grammar](../receipts/prepare.py) using their spelling alone.

For InkProof use the original [frozen](../freeze.json) verify() function and raw review_score, defaulting to zero where absent. Process one masked grayscale receipt at a time with the issued boxes, IDs and unchanged submitted strings. Leave page adaptation on, with coverage, edge checks, detail and embedding off. Never pass references, alternative readings, confidence, role or other methods’ predictions. LOCUS uses individual crops with two extra pixels of padding at the original resolution. InkProof uses the JPEG-derived receipt evidence including the 17 resized pages. Score every selected word including blank claims and abstentions. Do not fit or tune anything on the results.

## Measures

Count all literal errors and blank claims. The primary statistic is threshold-grouped average precision for errors. Also report AUROC with half credit for ties, recall at 10% review and review fraction for 80% recall with fractional boundary ties. Show prevalence and retain exact scores within ties. Report a paired 95% percentile interval for the InkProof minus LOCUS AP difference, resampling 100 receipts with replacement 4,000 times using NumPy default_rng(19387). The interval concerns this receipt sample only. Show descriptive rankings for claims matching the numeric grammar and for original-size and resized receipts separately. Keep the full-cohort predictions fixed for these subsets. No subgroup selection by outcome.
