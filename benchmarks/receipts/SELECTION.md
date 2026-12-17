# CORD v2 supplemental test selection

Recorded before counting or inspecting fields, opening source photographs, or running any recognizer or verifier on this material. This is a supplemental out-of-domain test. Keep it separate from InkProof's main study and avoid using its outcomes to choose any model, threshold, or result to publish.

## Sampling

Use the complete 100-record Indonesian receipt test split as distributed by [Nextia Learning](https://github.com/Nextia-Intelligence/nextia-learning-labs/blob/efb3a7c9e2c79c07b45e72cf06ccad16525e5308/C13/read-real-receipts/dataset.md). Accept only the published archive with SHA-256 `2dd48e2cc1412d4cdcb41314f1ccad70901fc0c3f8126f7cf1554ed3fab3a900`. Ignore Nextia’s secondary training/evaluation assignment, as no portion will be used for development.

Within each photograph, examine each word in the published `ground_truth.valid_line` entries in source order. Include categories ending in `price`, `itemsubtotal` or `cnt` for menu items, subtotal and total amounts, item counts and quantities. Use the literal single-word transcription with an optional leading plus or minus sign, one or more ASCII digits, and zero or more groups of a comma or a low period followed by digits. Require full-string match. Keep leading zeros, signs, and punctuation exactly as transcribed. Ignore other classes, currency-prefixed tokens, date and shop information. Do not use the semantic parse to synthesize values or change a word label. Exclude unreadable placeholder strings, missing or nonpositive geometry, and rectangles wholly outside the image. Do not exclude candidates for poor appearance, overlap, low contrast, angle, or disagreement with a model.

## Geometry and privacy

Retain the publisher’s original quadrilateral. Compute a tight axis-aligned envelope using the ratio of actual JPEG dimensions to original dimensions in each direction, rounding the minimum outwards with floor and maximum with ceiling. Clip to the image extent. Store the resulting half-open box in JPEG coordinates with upper left origin. Preserve all enclosed pixels after standard grayscale conversion. Suppress pixels outside the selected evidence rectangles for public redistribution. Use these exact rectangles for every compared method. Do not search adjacent pixels on masked canvases. Record empty receipts and field exclusion counts.

## Interpretation

This is a distinct receipt domain, including photography, JPEG and some downsizing. Give field and receipt counts, distinguishing resized images. Treat documents as clusters. Do not interpret 100 receipts as 100 distinct publication families. Screen software correctness with source digests, geometry, and pixel comparisons, without consulting model outputs. Report the limitations of human annotation and possible OCR prefill. Annotation differences must stay visible.
