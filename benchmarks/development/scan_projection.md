# What small digit strokes survive a scanner?

This development probe tests a proposed auxiliary digit classifier. The baseline compares a source patch with shapes from an atlas. A one-pixel closing stroke may carry less meaning at 11 pixels than at 26. Gaussian blur, sampling phase and ink spread can be responsible for that stroke.

## Experiment

Use the existing segmenter and atlas once per development page. Keep every detected mark and its location fixed across the comparison. The model sees only the pixels, aspect ratio, height and ten existing visual costs. Leave signs, punctuation, missing marks and segmentation errors unchanged.

The competing classifier learns a common covariance matrix of **within-digit** variation. Each of the seven engine font files contributes 40 renders of each digit, for 2,800 training images. The renders vary subpixel phase, shear, stroke thickness, width, optical blur, exposure, pixel noise and projected height from 9 to 32 pixels. Half of the renders for digit 1 remove the horizontal foot. The character inventory supplies these training labels. No OCR output, supplied claim or development image is used as a training label. Model choices and thresholds were explicitly explored on the development set.

Pool each 28 × 18 mark into 14 × 9 cells. Standardize the darkness values and concatenate signed horizontal and vertical derivatives, both absolute derivatives and twice the log aspect ratio. These 631 features feed a linear discriminant with equal class priors. Write $S$ for pooled within-digit scatter, $p$ for feature count, and $m_d$ for a class mean.

$$
C=0.82 S+0.18 I\,\mathrm{tr}(S)/p,
\qquad L_d=\tfrac12 m_d^T C^{-1}m_d - x^T C^{-1}m_d.
$$

Smaller scores are better. This discounts directions of variation frequently observed within a digit. It assumes a common covariance despite character-specific print defects. The values are ranking costs without a probability interpretation.

**Bounded integration.** Only consider marks 8–17 pixels high whose two closest atlas costs differ by less than 0.04. Add $\min(0.04, 0.0005(L_d-\min_j L_j))$ to each original cost. If the original winner stays on top, restore every original cost. The adjustment can never lower an absolute cost. It cannot improve the physical fit of the winning template. Preserve a disagreement indicator and require a separate pixel comparison before taking any action. Reordered positions should require manual review.

## Development results

The full-field metric compares every original and alternative source proposal to its literal reference. The diagnostic digit metric requires equal length and matching digit versus punctuation positions. It excludes ambiguous alignment and is consequently easier. The raw variant replaces the atlas for every detected digit regardless of size. The bounded variant applies the rule above. This is a comparison of proposals before alert thresholds, abstention or suggestion decisions.

| Development condition | Fields | Atlas errors | Raw discriminant errors | Bounded errors |
| --- | ---: | ---: | ---: | ---: |
| 26 px print | 450 | 6 | 42 | 6 |
| 16 px fax | 450 | 19 | 17 | 18 |
| 11 px microprint | 450 | 137 | 96 | 99 |
| Published PDF | 125 | 0 | 0 | 0 |
| All | 1,475 | 162 | 155 | 123 |

The bounded rule changed 92 marks in 75 fields. It recovered 39 exact fields and left the other 36 changed fields incorrect. It broke no previously correct full field in this run. Just one page, the smallest Barlow Medium text, accounts for 32 of 39 recoveries. Excluding all three Barlow Medium sheets leaves a gain of six fields.

Of 1,475 fields, 1,394 had a length- and category-aligned proposal, with 6,014 digit positions. The atlas, raw variant and bounded variant missed 86, 57 and 21 positions respectively. The bounded variant changed 66 aligned digits. Of these, 65 were corrected and one changed from one error to another. The original atlas and the raw classifier agreed on the same wrong digit nine times.

These are selected development results. The natural image control is one rasterized US government PDF page. The remaining examples are generated fields on 15 synthetic sheets. Different rendering conditions for one font do not constitute independent families. This experiment establishes no error rate on new publications or untested scanners.

## Failure analysis

A naive replacement with the discriminant affects correctly read clear type. A systematic confusion between 3 and 5 dominates that failure mode. The auxiliary classifier and baseline share the segmentation and font files. Even agreement between them can preserve a common error. The method cannot restore a mark already merged or omitted by segmentation. Inspect per-page results, including pages where the method contributes nothing.

## Reproduction

The model checkpoint is two float64 arrays with shapes (631, 10) and (10,). Regenerate using the packaged engine fonts, seed 3994, the source tree and matching versions of Pillow, NumPy and OpenCV. Small numerical differences are possible with other linear algebra backends. Keep the baseline atlas unmodified while running the comparison. The replay accepts development manifests only.

## What changes when the simulated training images change?

The rendering seed matters. Holding the development patches, original atlas, score cap and all other settings fixed, I regenerated the classifier with two alternative random seeds. The numbers below use the original sign detector. The alternatives had also been explored with a different score cap, so they do not constitute independent validation.

| Render seed | Wrong fields | Previously correct fields made wrong | Wrong aligned digits |
| --- | ---: | ---: | ---: |
| 3994 | 123 | 0 | 21 |
| 73 | 126 | 1 | 24 |
| 932 | 125 | 0 | 23 |

One seed introduced a new error on a field the atlas had read correctly. This is another reason to preserve the supplied claim and treat the rival as a review aid. See `sensitivity.json`. The calculation reused the normalized development patches. To repeat it from the source manifests, make a temporary copy of the study for each seed and regenerate the copied `assets/scan_projection.npz` before running `replay.py` in a fresh interpreter. Use the unchanged InkProof baseline so that the study imports its own copy of the classifier.

```python
from pathlib import Path

import numpy as np
from scan_projection import train

weights, offset = train(seed=73)
np.savez(Path("assets") / "scan_projection.npz", weights=weights, offset=offset)
```
