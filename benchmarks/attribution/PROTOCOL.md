# Prospective internal test of punctuation location

## What is fixed

This is a follow-up to an earlier panel from the same publication. The scientific question concerns a geometric rule motivated by that work. The sampling unit is an independently localized position. The challenge is to find a single internal mark or establish its absence given grayscale pixels and the number of ASCII digits. A response of 0 means absence. A positive answer gives the number of digits to the left of the mark. Punctuation identity and numerical interpretation are outside this task.

The reference is the table-preserving variant of [Reichsanzeiger-GT 1.0.0](https://doi.org/10.5281/zenodo.10144428). The original study used Tesseract followed by two successive rounds of human correction. Use the previous release's exact eligible positions, external labels, rectangles, pilot exclusion and pre-1926 date limit. Reconstruct this frame from the deposited PAGE-XML. Check every qualifying position, box and reference against the earlier source ledger. Eligibility is conditioned on a standalone field with two to six ASCII digits, no sign or suffix, and at most one internal comma, period or raised point. Preserve each external label and every leading zero.

## Exclusions and coverage

Freeze the available local cache roster, the prior draw in full, and a fresh 256-bit random seed before selecting positions. Classify every eligible position in this order.

1. Exclude every earlier draw, including all earlier visual rejections.
2. Exclude any positive-area intersection with any earlier rectangle on the same source image. Touching a boundary alone has zero area. Coordinates refer to the same native image, with right and lower endpoints excluded. The pilot scan stays outside the population.
3. Mark other positions lacking a pinned source scan as unavailable. These positions have zero observation probability and remain in the coverage ledger. No source can be fetched or substituted during this study.
4. The remaining positions constitute the covered disjoint population. A source scan, typically an entire spread, is classified as previously seen if it contained any earlier draw. Report the actual coverage by stratum after prediction lock. Coverage does not establish independence between locations.

The rules make no exclusions for local contrast, OCR difficulty, punctuation, repeated values, or overlaps between new observations. New overlaps and exact duplicated pixels are diagnostic metadata. The sampling frame was assessed for source availability and geometric eligibility before this commitment. Earlier study data had already been seen. No system scores were consulted for this work.

## Probability design

Draw up to 600 individual positions without replacement. There is no pairing or class quota. Let S and U be the covered population sizes on previously seen and unseen scans. Let m be the smaller of the cap and S + U. If both strata exist, target twice the inclusion probability on unseen scans. Allocate round-half-up of 2mU / (S + 2U) draws to the unseen stratum, clamped between max(1, m − S) and min(U, m − 1). Allocate the rest to the seen stratum. When only one stratum exists the design reduces to a simple random sample from that stratum.

Order the source keys lexicographically, use a separate seeded partial Fisher–Yates permutation for each stratum and take its allocated sample. HMAC-SHA-256 produces the deterministic pseudorandom sequence. Rejection before integer reduction avoids modulo bias. Separate domain tags generate opaque IDs and the shuffled visual order. The committed sample.py defines the precise byte encoding and arithmetic. Do not reroll a draw.

For stratum h, each covered unit has design inclusion probability m_h / N_h. The inverse weight is N_h / m_h. Two distinct units in the same stratum have joint probability m_h(m_h − 1) / [N_h(N_h − 1)]. For units in different strata multiply the first-order probabilities. These are the sampling-design probabilities under uniform random permutations. Record their integer numerators and denominators. Units outside the covered disjoint population have probability zero. Weights support inference to the covered population only.

## Pixel and reference controls

Use the original, unchanged native-pixel apertures. For a scan with lower median positive table-line height s and a field of n digits, width is ceil((0.69n + 0.50)s) + 2 and height is ceil(1.10s) + 2. Center the aperture on the rounded-down midpoint of the publisher's text-line extrema. Subtract the rounded-down half dimensions for the upper-left coordinate. Use no margin adjustment, erasure, synthetic mark, resampling or image-quality filtering. Require source hashes and dimensions to match or halt without replacements.

Create all blind PNGs with no metadata. Publish only anonymous IDs, digit counts and relative image paths to the predictor. Keep all source locations, transcriptions, weights, reading notes, ordering keys and judgments separate. Commit all anonymous inputs before the visual screen. No model scoring is permitted during preparation.

A Codex GPT-6 visual reader will see only numbered, shuffled native crops enlarged by integer replication. The reader knows the pilot, earlier sample and protocol. An independent observation here means a reading without viewing the new answer key. There is no new independent human sign-off. Freeze all readings before comparison. Use r for an unmistakable boundary rule and e for isolated peripheral ink. Use f for a foreign glyph or potentially confusing intrusion, c for possible clipping, u for general uncertainty, p for a questionable mark or location, and d for a doubtful digit or count. Use ? for an unreadable field. Flags follow a slash. A secondary subset requires exact digit and gap agreement with the reference after folding the three mark symbols. Only r and e flags can accompany an agreement in this subset.

The intention-to-test catalog keeps every sampled position, including every flagged, disputed and unreadable field. Never change an external label to reconcile the screen. Report screen attrition separately, account for abstentions and keep cluster dependence visible. No screened subset can establish coverage of the whole archive. Hash commitments establish content identity. The sequence of actions is a process disclosure.
