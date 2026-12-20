# What changed before the paired test

A separate reviewer session received a fixed packet of the proposed implementation, study plan, source policies and development results. It had no earlier discussion, source keys or held-out predictions. We asked whether the measurement and code would support a recommendation for a fixed review queue. This is a technical and scientific check, without fresh human adjudication or peer review.

All changes below precede the first inference on either census arm. The [regression tests](../../tests/test_prelock.py) cover the counterexamples. The underlying [development readings](../results/aperture/development/captures/) and selected ranker remain fixed.

| Concern | Discriminating test | Decision |
|---|---|---|
| Better AP could hide fewer errors found at fixed effort | With 111 discrepancies, one queue can have AP .678 and catch 74 in the first 336, while another has AP .50 and catches 111. This works even when every scan favors the first queue by AP. | Require a **strict increase in hits** at 336 in addition to the four original conditions. |
| A single-arm audit could miss an incomplete companion capture | Retain the checksum files but remove a different panel's raw shard, change the job revision, alter a worker configuration, or omit the separate comparator. | [Common preflight](seal.py) checks the entire two-arm capture set and model status before loading either key. A reader failure must stay visible. |
| Two sets of field totals would miss crossovers | An incorrect pairing can preserve both marginal totals. | Require a bijection, 37 scans, matching sources and keys, declared rectangles and identical references. [Report transitions](pairs.py) within fields and scans, including changes in who gets reviewed. |
| The composite gain over white margins confounds two interventions | On development the gain is .1125 with the geometry override but only .0274 without it. | Separate the composite test from the test of actual OCR context. Use identical resamples for both. |
| A model can emit only spaces | A token with mass .999 is still empty after trimming. | Assign maximum review priority even when raw support is large. No development claim is empty. |

Evidence of content identity is distinct from the trust placed in the measurements. The recording job binds each shard to its reader settings, code, commit and workflow run. Model scores and execution times still depend on the runner. The score recovery checks do not prove hidden reference access was impossible. They cannot validate the source annotations themselves.
