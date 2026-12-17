# Can a linear correction replace a search over position?

A **development-only experiment** with isolated printed digits. Both readings are supplied and one is known to be right. No documents, test fonts, error discovery or calibration enter this check. See the [plan](translation-plan.md), [script](translation.py) and [all counts by font, blur and displacement](translation.csv).

A misaligned scan can make a correct numeral look less plausible than a different digit. For each paired reading, let $A$ and $B$ be the aligned renders, $M=(A+B)/2$ and $V=B-A$. The reduction in squared loss for a scan $X$ when switching to $B$ is $2\langle X-M,V\rangle$. Projecting $V$ off the horizontal and vertical derivatives of $M$ removes its first-order sensitivity to translation of the midpoint image. [Hastie and Simard](https://projecteuclid.org/journals/statistical-science/volume-13/issue-1/Metrics-and-models-for-handwritten-character-recognition/10.1214/ss/1028905973.pdf) describe the broader tangent-distance idea. Losing sensitivity to a moving edge can also mean losing sensitivity to a stroke.

The test compares five ways to rank the pair.

- **Fixed** uses the original centered renders.
- **Project x/y** removes the two translation directions by least squares.
- **Project all** additionally removes the midpoint and its difference from a blurred copy. These approximate contrast and smoothing changes.
- **Shared grid** chooses the translation that makes the midpoint image closest to the scan. It compares both candidates at that one position.
- **Separate grid** finds each candidate’s best position independently. Both grid methods use the same 25 positions, spaced by 0.75 px on each axis from −1.5 to 1.5 px.

## Strict forced-choice errors

Lower counts are better. A tie counts as an error. Each row uses the same observations across methods.

| Template source | Displacement | Trials | Fixed | Project x/y | Project all | Shared grid | Separate grid |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Source typeface | 0 | 220 | 0 | 0 | 0 | 0 | 0 |
| Source typeface | 0.75 | 1,760 | 13 | 1 | 0 | 0 | 0 |
| Source typeface | 1.5 | 1,760 | 246 | 191 | 103 | 0 | 0 |
| **Source typeface** | **All** | **3,740** | **259** | **192** | **103** | **0** | **0** |
| Other typeface | 0 | 220 | 9 | 6 | 9 | 6 | 8 |
| Other typeface | 0.75 | 1,760 | 96 | 75 | 84 | 54 | 52 |
| Other typeface | 1.5 | 1,760 | 334 | 261 | 243 | 63 | 64 |
| **Other typeface** | **All** | **3,740** | **439** | **342** | **336** | **123** | **124** |

Projection helped in aggregate. Both grid methods made substantially fewer errors on this test. The one-decision gap between the grids carries little information. Under font mismatch, the shared search made 90 of its 123 errors on Barlow Medium alone. The separate grid lost seven more comparisons there but recovered six on Lora. Full projection actually worsened Barlow Medium relative to fixed centering, from 115 to 131 failures out of 748. This argues for testing a bounded search and monitoring font mismatch before adding nuisance projection.

## What makes this test easy

Five development typefaces generate source images with 17-pixel ink height. The first control knows the exact source font. The second chooses one of seven packaged fonts using a clean, perfectly labeled exemplar of each of the eight digits outside the pair. The selection is fixed for both hypotheses. No donor is needed for the two disputed glyphs. All shapes have tight height normalization and known centers before displacement. These are strong privileges.

Each of 11 pairs is evaluated in both directions at two blur levels and 17 placements. All true shifts lie on the search grid and share its interpolation, favoring exhaustive registration. Gaussian noise with standard deviation 0.025 is added after 0.94 ink scaling on a unit interval. A crop reappears in several comparisons. The trial counts therefore measure decisions on repeated synthetic stimuli. They do not support independent-sample uncertainty intervals, a real error rate, an inference about the deployed verifier or a guarantee for off-grid transformations.

## Repeat

Run from the repository root after installing the project dependencies.

```sh
python docs/research/translation.py | diff -u docs/research/translation.csv -
```

The original and repeated local run produced identical CSV bytes with Python 3.12.13, NumPy 2.5.5, SciPy 1.18.1, Pillow 13.0.0 and FreeType 2.14.3. The generator fixes the NumPy seed and uses Pillow’s basic layout engine. Other rasterizers or dependency versions may change the counts. The code checks the affine loss identity and sign reversal under candidate swaps for every pair.

CSV SHA-256 is `645ec713ba91c35d5a7a640636bce07edf654c311e632a7385822e14a04a2760`.
