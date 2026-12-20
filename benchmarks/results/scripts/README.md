# When a printed 2 changes role

[Sampling and external markup](../../scripts-panel/) · [Predeclared criteria](../../scripts/PLAN.md) · [Protocol freeze](https://github.com/nazeeh111/inkproof/tree/86fac7c07bcff777a9b1a3fee0c78789f2fe7353) · [Sealed predictions](https://github.com/nazeeh111/inkproof/tree/be02695c3b05aca4e62f8305cbb9706b7ea5174e/benchmarks/scripts) · [Per-field evidence](blind.jsonl) · [Results](metrics.json)

**The registered placement check met all four targets. A simple midpoint rule did better on clean input.** We published both results and asked what happens if two dark samples appear in the wrong place.

## What an example supplies

Each grayscale rectangle comes from a publisher PDF. Two adjacent horizontal windows identify the base and operand. Both extend from top to bottom. A triple contains the same digit once each in a raised, lowered and ordinary position. The rectangles and window sizes match within each triple. A secondary run uses tight glyph bounds from the PDF.

The 57 triples and 46 additional powers of ten come from 149 pages of two textbooks and 13 journal articles. Author TeX or JATS supplied labels independent of the visible coordinates. One AI curator registered selected examples. A separate PDF parser confirmed the glyph positions. Only 25 triples share the same raised and lowered base, and ordinary-placement controls split digits of a single printed numeral. The base, ink style and spacing can still carry information. [Selection audit](../../scripts-panel/sealed/REGISTRATION.md) · [Attribution and reuse](../../scripts-panel/sealed/ATTRIBUTION.md)

## Results for the 171 matched placements

| Method | Correct | Wrong | Abstained | All three correct / 57 |
|---|---:|---:|---:|---:|
| Ordered ink pairs, full uncertainty | 163 | 0 | 8 | 50 |
| One threshold and no edits | 167 | 1 | 3 | 53 |
| Thresholds 80–176 and no edits | 165 | 0 | 6 | 51 |
| One threshold and two edits | 166 | 0 | 5 | 52 |
| Original layout rule | 139 | 0 | 32 | 37 |
| Supplied boxes alone | 57 | 114 | 0 | 0 |
| Bottom of ink box | 159 | 12 | 0 | 45 |
| Center of ink mass | 170 | 1 | 0 | 56 |
| Midpoint of ink bounds | 171 | 0 | 0 | 57 |

The primary rule located 55 raised, 57 lowered and 51 baseline operands out of 57 in each class. This gives **95.3% exact recovery**, **100% accuracy among decisions** and **87.7% complete triples**. Of the three possible relation claims per item it supported 163 correct claims and flagged 326 wrong ones. At the eight unresolved sites it withheld all three judgments. The method handled 27/27 journal placements, 68/72 mathematics and 68/72 physics. The earlier rule achieved 27, 43 and 69 respectively.

Across 4,000 paired resamples of triples, the central 95% range of accuracy was 91.2–98.2%. The difference against the earlier rule ran from +5.8 to +22.2 percentage points. Against the best simple rule it was **−8.8 to −1.8 points**. These ranges describe a small related collection. Variations in PDF renderer, base class and typeface have not been averaged out.

On [native boxes](native.jsonl), coordinates alone solve 171/171. That result reflects a shortcut. The primary common-band task removes it. The supplemental arm contains only superscripts. The primary method was correct on all 46, as was a constant guess of “raised.” It provides no measurement of false positives. All methods together consumed 1.24 CPU seconds on the 217 common-band crops and 1.09 s on the native ones, excluding preparation. [Timing](runtime.json)

## Two-pixel stress test, added after opening

The midpoint baseline is sensitive to outliers. At threshold 128 we could reverse its decision on **135 of 171** matched records with at most two ink or paper changes across both boxes. [Every changed pixel](extremes.jsonl) is recorded. The construction attacks the midpoint only. It does not establish worst-case accuracy of another method.

We therefore tried a [trimmed midpoint](../../../docs/research/trimmed.md). Sort ink coordinates vertically within each glyph. Discard the first K and last K ink samples. Apply the same midpoint rule. Test every threshold from 80 to 176 and every allocation of at most K binary changes over the two glyphs. Report a position only if it is invariant. Results include abstentions as misses.

| Correct and stable / 171 | K = 0 | K = 1 | K = 2 | K = 4 |
|---|---:|---:|---:|---:|
| Raw midpoint | 171 | 63 | 31 | 19 |
| Trim 2% of each tail | 171 | 80 | 58 | 23 |
| Trim K samples from each tail | 171 | 171 | 171 | 171 |
| Order of ink pairs | 165 | 165 | 163 | 154 |

All remaining cases abstained. The raw count of 31 stable cases at K = 2 includes threshold uncertainty. The separate 135 reversals hold the threshold at 128. The new rule trades sensitivity to isolated specks for assumptions about the true ends of glyph strokes. Clean, comparatively high-resolution printed digits suit it. [Post hoc counts](post-hoc.json) · [Implementation](../../../src/inkproof/trimmed.py) · [Independent receipt checker](../../../tools/verify_trimmed.py)

## Replay

From the repository root after installation, with the reference images supplied here, run

```sh
python -m benchmarks.scripts.predict benchmarks/scripts-panel/sealed runs/scripts
python -m benchmarks.scripts.analyze benchmarks/scripts-panel/sealed runs/scripts --replica
python -m benchmarks.scripts.perturb
python -m pytest -q tests/test_relative.py tests/test_trimmed.py
```

Use a new folder for the first command. The analysis checks both exact prediction digests against the registered run. The post hoc comparison uses the published predictions and refuses to overwrite a differing result. [Source replay](../../scripts-panel/README.md) additionally checks against the publisher files.
