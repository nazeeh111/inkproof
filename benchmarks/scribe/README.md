# Choosing between two supplied numbers with Scribe.js

**Exploratory, 20 December 2026.** We ran
[Scribe.js’s visual pair scorer](https://github.com/scribeocr/scribe.js/blob/f231536f1b83502b7665f6cd91c353de9ba2f359/js/worker/compareOCRModule.js#L204-L374)
on all 1,402 fields from the [first study](../STUDY.md), after seeing
InkProof’s results. All methods received the correct literal and one
generated alternative in the same pseudorandom order. The boxes, images
and strings match the [CTC experiment](../ctc/) exactly, including
fields where the original submitted claim was clean.

[Replay the comparison](REPRODUCE.md) · [Inspect every score](records/primary/scores.jsonl) · [Check paired results](records/primary/metrics.json)

## How often did the correct literal win?

| Comparison | Correct / 1,402 | Strict accuracy |
| --- | ---: | ---: |
| Scribe.js, Nimbus Roman with measured ink bounds | 1,217 | 86.80% |
| Scribe.js, one face selected per page | 1,236 | 88.16% |
| Scribe.js, face fitted per candidate | 1,228 | 87.59% |
| Scribe.js, face and vertical metrics fitted per candidate | 1,244 | 88.73% |
| Scribe.js, Nimbus Roman with full supplied width | 1,154 | 82.31% |
| Frozen InkProof | 1,265 | 90.23% |
| PP-OCRv6 small, raw CTC | 1,323 | 94.37% |
| PP-OCRv6 small, render-adjusted CTC | 1,324 | 94.44% |

InkProof’s lead over the fitted variant was **21 fields**. It won
136 comparisons that the fitted variant missed and lost 115 in the
other direction. The paired 95% interval for the 1.50 percentage point
difference ran from −11.35 to +10.46 points. In the quarterly weather
tables the fitted variant got 230/277, ahead of raw CTC at 200 and
InkProof at 171. On the observatory pages, fitted Scribe.js got 341/415,
raw CTC got 413 and InkProof got 391.

There were no ties or unavailable scores. Either would count as a miss.
InkProof uses its stored `closed_strict` preference, including nominal
preferences on abstentions. It sees unlabeled page context. PP-OCRv6
scores individual crops. Scribe.js binarizes the whole page before we
isolate each crop. The page-font variant also sees the other offered
pairs on that page.

The [results](records/primary/metrics.json) include both directions of
disagreement, each publication series, each generated edit, leaving
one series out and merging the two weather series. The intervals use
4,000 paired bootstrap draws of publication series, field weighting
within draws, seed 19387 and percentile endpoints. With only six
clusters and a retrospective design, treat these as sensitivity checks.
This test cannot measure claim verification, candidate discovery, alert
precision, correction safety or end-to-end OCR accuracy.

### A rule suggested by the results

The methods failed on different edits. On pairs where removing one
punctuation mark from one offered string gives the other, the default
visual score got **357/373**.
Raw CTC got 294 and InkProof got 281. Always choosing the longer string
also got 294, since the trial generator removed 294 marks and inserted
79. On the remaining 1,029 pairs, all digit substitutions or
transpositions, raw CTC got every one right.

**After seeing that split**, we tried taking the default Scribe.js
choice for single-mark pairs and raw CTC elsewhere. The rule uses
only the two strings to select a scorer. It got 1,386/1,402 (98.86%),
gaining 74 and losing 11 relative to raw CTC. **72 gains came from the
two halves of the same quarterly spread.** Remove that series and
the rule falls to 1,114/1,125 against 1,123/1,125 for raw CTC.
This is a fitted observation on these data. It needs a new test.
The `posthoc` section of the [results](records/primary/metrics.json)
also reports the same rule with every other visual variant.

## Which parts came from Scribe.js?

* The [pinned snapshot](https://github.com/scribeocr/scribe.js/tree/f231536f1b83502b7665f6cd91c353de9ba2f359)
  supplied the fonts, character spacing, font sizing, rendered word
  comparisons and binary image worker. We used the native canvas
  version it specifies. We used its
  [binary-only image path](https://github.com/scribeocr/scribe.js/blob/f231536f1b83502b7665f6cd91c353de9ba2f359/js/containers/imageContainer.js#L1135-L1149)
  at the original scale and zero rotation. Neither OCR transcript
  enters this controlled comparison.
* [Our adapter](adapter.mjs) projects each half-open source rectangle
  onto a white surround. The original task supplies no OCR line metrics.
  We estimate the tight ink box from all foreground pixels. Among
  8-connected components at least two-thirds as tall as the tallest,
  we round the median bottom edge and median height to obtain a baseline
  and ascender height. Both candidates share the box and metrics.
  Scribe.js’s [spacing calculation](https://github.com/scribeocr/scribe.js/blob/f231536f1b83502b7665f6cd91c353de9ba2f359/js/utils/fontUtils.js#L246-L306)
  fits each string to that width.
* The default comparison keeps Nimbus Roman and takes the smaller
  `evalWords` error. The full-width control keeps the horizontal edges
  of the supplied rectangle. The page-font variant selects the regular
  face minimizing the sum of each pair’s lower error over the page.
  The font-only variant takes each literal’s minimum over all eight
  regular faces. The fitted variant also searches baseline and
  ascender-height offsets of −1, 0 and +1 pixels independently.
  These searches are our sensitivity checks. The full Scribe.js pipeline
  can [select and optimize fonts](https://github.com/scribeocr/scribe.js/blob/f231536f1b83502b7665f6cd91c353de9ba2f359/js/fontEval.js#L271-L344)
  using actual OCR metadata.
* The [second entry point](audit.mjs) uses Scribe.js’s general worker
  with its own English test data and the upstream
  [one-to-one conflict branch](https://github.com/scribeocr/scribe.js/blob/f231536f1b83502b7665f6cd91c353de9ba2f359/js/worker/compareOCRModule.js#L694-L831).
  The [audit](records/audit.json) reproduced the same binary page
  bytes and raw Nimbus Roman scores on all 1,402 primary fields and
  42 additional comparisons. The checks reuse the adapter’s geometry.
  Equal-input controls skipped the visual comparison and set
  the internal confidence to 100. This number has no empirical accuracy
  interpretation. Offering an alternative even on agreement changes
  what the system can do. This experiment isolates one component of Scribe.js.

## What if two recognizers agreed on the disputed reading?

We separately supplied the catalog literal against the shared OCR
reading for **all 32 discrepancies** from the original PP-OCRv6 and
Tesseract captures. The default score preferred the reference in
14/32 cases, including 2/12 above the study’s high-score threshold.
The fitted variant preferred it in 12/32. Every variant preferred the
spaced form on all 12 spacing-only differences. The nominal result
on the remaining 20 was 14/20. A gap on paper can be ambiguous about a
literal space character. On the disputed `687` or `087` field, the default
favored the catalog and the fitted variant favored both later readers.
See the [additional readings](../results/reading-check/) and
[all judgments](records/cases/metrics.json).

These examples illustrate why finding the alternative matters. The
first two rows come from those 32 cases. We added the two well
measurements separately. Lower default error wins.

| Field | Reference and error | Rival and error | Preferred |
| --- | --- | --- | --- |
| [Aberdeen](../../examples/aberdeen/) | `028·0` .6673 | `028-0` .6920 | `028·0` |
| [Birr](../../examples/birr/) | `·197` .6177 | `197` .7506 | `·197` |
| [Wells, page 120](../../examples/wells/) | `.4` .3787 | `4` .9906 | `.4` |
| [Wells, page 144](../../examples/wells/) | `5.37` .5462 | `5.87` .5253 | `5.87` |

Both the default and fitted variants made the same four choices. The
last row repeats InkProof’s mistake. The fitted errors were .414810
for `5.37` and .414535 for `5.87`. A small loss difference need not
reflect reliable evidence. These selected cases cannot establish how
often either system would raise an alert.

## Why the relay example changes with preprocessing

The [relay](../extractors/relay/) fields A3 and B1 differ at 46
luminances. Scribe.js’s binary worker produced **identical masks**.
Nimbus Roman preferred `147` for both. Using the full supplied width
preferred `.147` for both. No deterministic comparison given the same
mask, geometry and candidate order can distinguish the pair.

We inspected this example first and then tested five grayscale
thresholds. The darkest changed pixel is 181 on a 0–255 scale. At
128 and 160 the masks stayed identical. At 192, 224 and
240, counting pixels darker than the threshold as ink let the nominal
and fitted variants choose `.147` for A3 and `147` for B1.
[Inspect all threshold scores](records/relay/scores.jsonl).

At 192 the masks differ by **nine pixels**. The detached point moves
the left ink boundary nine pixels left. To separate pixel matching
from box fitting, we crossed each binary crop with both geometries.

| Pixels at threshold 192 | A3 geometry | B1 geometry |
| --- | --- | --- |
| A3 with the point | `.147` | `147` |
| B1 without the point | `.147` | `147` |

The [preference followed the geometry](records/relay/crossed.json)
even with blank paper where the point should be. This control shows why
retaining a mark and choosing a box can change the decision together.
It does not identify a generally useful threshold.

## Sources and terms

The adapter and tests are original [Apache-2.0](../../LICENSE) code.
Scribe.js is an optional [AGPL-3.0 dependency](https://github.com/scribeocr/scribe.js/blob/f231536f1b83502b7665f6cd91c353de9ba2f359/LICENSE).
No upstream code, native binaries, fonts or model weights are packaged here.
The [corpus](../corpus/README.md#reuse) and [well scans](../engineering/)
retain their original credits and terms.
