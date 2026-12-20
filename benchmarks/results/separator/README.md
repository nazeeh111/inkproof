# A count is powerful supervision

**The independent geometry method failed all five registered gates.** On a new historical newspaper family, PP-OCRv6 small scored 503 of 504 separator locations correctly when its decoder got the same digit count. The geometry method scored 401. A reader can still benefit from a visual alternative in an individual case, but automatically deferring to it would have made the results worse.

[Registered before scoring](../../separator/PLAN.md) · [Images, human-corrected readings and audit](../../gazette/) · [All 504 decisions](fields.jsonl) · [Full metrics and intervals](metrics.json) · [Conditional CTC derivation and tests](../../separator/CTC.md)

## Question

Given one crop and a count of two to six digits, is there one separator inside the numeral? If so, after how many digits? Commas, periods and raised points count alike. A digit error does not itself count as a placement error. The input contains no candidate string, digit identities, partner, page number or source context.

The [Reichsanzeiger-GT data paper](https://www.sciencedirect.com/science/article/pii/S2352340924002439) describes Tesseract-seeded transcriptions corrected twice by different transcribers. A separate model reading of the shuffled crops screened 600 drawn positions, withholding 96 for uncertainty or disagreement. We kept the upstream labels, including punctuation. The screen favors legibility. This is one intentionally enriched publication family from 1875–1924. These results do not estimate the natural prevalence of extraction errors.

We kept 232 marked and 272 unmarked fields on 13 scans. They include 213 intact opposite-class pairs with equal aperture dimensions, digit count and scan. Of those, 87 also have identical digits, representing 36 distinct strings on five scans. There are 78 additional retained individual fields. In this catalog a classifier using only size and count has an in-sample exact ceiling of 272/504, and cannot recover both members of any complete pair.

## Results

All 504 crops and all eligible pairs count, including every abstention. In the last two columns both members must be right.

| Method | Right | Wrong | Withheld | Of 213 pairs | Of 87 identical-digit pairs |
|---|---:|---:|---:|---:|---:|
| **Registered geometry, two-unit margin** | **401** | **69** | **34** | **122** | **54** |
| Same costs, strict winner | 411 | 80 | 13 | 132 | 60 |
| Strict winner stable across masks | 372 | 56 | 76 | 99 | 49 |
| Projection | 214 | 42 | 248 | 32 | 15 |
| Projection after cleanup | 221 | 29 | 254 | 33 | 16 |
| Connected components | 267 | 30 | 207 | 79 | 48 |
| Combined vote | 421 | 54 | 29 | 144 | 67 |
| Combined, component and rank votes agree | 286 | 7 | 211 | 86 | 51 |
| Unique position within two pixel conflicts | 114 | 25 | 365 | 4 | 2 |
| Nearest position by pixel conflicts | 341 | 103 | 60 | 72 | 42 |
| Unique marked position with ordered proof | 13 | 1 | 490 | 0 | 0 |
| Tesseract best English | 226 | 37 | 241 | 45 | 15 |
| PP-OCRv6 greedy | 492 | 0 | 12 | 204 | 85 |
| **PP-OCRv6 conditioned on count** | **503** | **1** | **0** | **212** | **86** |

The registered method reached 79.6% overall, 85.3% among decisions, 96.3% on integers and 59.9% on marked fields. It missed the 90%, 98% and both-classes-at-80% gates. Pair recovery of 57.3% and 62.1% missed each 75% gate. No pair had two wrong margin decisions. Of its 69 mistakes, 61 omitted a mark and 8 moved it. It never explicitly inserted a mark in an unmarked field. The 34 withheld decisions include 10 integers. The program accepted all image sizes.

The reader counts depend on the question. Greedy PP and Tesseract matched the entire literal in 486 and 212 cases. Folding separators raised those numbers to 491 and 218. Their invalid-format reads withhold on placement. The constrained PP decoder assumes the supplied grammar is valid, and reports a position even if the unconstrained model assigns little mass to *any* eligible string. An earlier stage giving it the wrong number of digits could therefore cause a confident error. Its scores cannot provide an independent second vote for the same PP extraction.

### Sensitivity to the source

We resampled the 13 complete scans 4,000 times. The central 95% range was 67.26–91.24% for the margin method, 99.50–100% for conditional PP, and **−32.74 to −8.39 percentage points** for the paired difference in field recovery. Against the best single-mask simple cue selected anew on each draw the range was +15.67 to +34.75 points. Removing each scan in turn left the margin method between 73.85% and 84.69% on individual fields, 44.08–66.47% on complete pairs and 37.21–78.46% on exact-digit pairs. All intervals are descriptive. The scans are related, with some overlapping apertures.

### Conditional probabilities

The Brier score, summing squared error across slots, was .00313. The ten-bin top-label calibration error was .00281. Only two bins were occupied. One case in [.8, .9) was wrong. All 503 in [.9, 1] were right with mean top mass .99893, including all 502 at or above .95. With only one error and an enriched sample this is weak evidence for transferring *any* calibration or threshold. The geometric penalty has no probability interpretation.

## Two ways to be wrong

| 1900, field 410 (zero-based) | 1906, field 430 |
|---|---|
| ![Scan of 1.4](../../gazette/blind/images/da6cb9d72642f66f53127b4c0a62881b.png) | ![Scan of 750,7 with a rule on the right](../../gazette/blind/images/e1d9d1177db55f2e337e36f6f6863fb4.png) |
| **1.4** at [1447, 5639, 1525, 5685) on scan 1900_160_0099 | **750,7** at [8379, 1195, 8528, 1247) on scan 1906_260_0025 |

**A forced OCR choice.** On 1.4 the unconstrained readers returned `差` and `i4`. Conditional PP favored an unmarked string with probability .8823, computed only among eligible strings. All allowed strings together carried less than 1% of the path mass. The margin method and ordinary projection found the correct position. Under free pixel ambiguity, an unmarked field costs one conflict and the internal mark costs zero. The two-conflict test appropriately withholds.

**A correct geometric proof of an unsafe interpretation.** PP read 750,7 correctly. Even the ordered pattern supported placing a separator after the *second* digit. The model could merge ink on the left, treat the real comma as the third run and count the right table rule as a digit. A proof about four digits and a point loses its meaning if the aperture also includes a line. This was one of just 14 decided cases with the ordered proof. The simpler run bound alone forced at least one extra run on **82 unmarked fields** and 95 marked ones at K = 2. At zero conflicts the corresponding counts were 111 and 184. More runs need not mean punctuation.

### Independent edge annotations

| Preexisting screen note | Fields | Margin right | Wrong | Withheld | Short initial run at K = 2 |
|---|---:|---:|---:|---:|---:|
| Neither | 160 | 157 | 2 | 1 | 0 |
| Rule only | 120 | 108 | 2 | 10 | 10 |
| Fragment only | 122 | 74 | 36 | 12 | 17 |
| Both | 102 | 62 | 29 | 11 | 33 |

The [separate negative control](../../matched/EDGE.md) failed its five-alert limit with 60 short starts. Every field in this panel lacks a leading separator by selection. Even though all 60 had a preexisting boundary note, the note is subjective and unavailable to the verifier. No results above drop any such cases. No threshold was refit to them.

## Reproduce

The [plan and code lock](https://github.com/nazeeh111/inkproof/commit/1140d89) preceded the [prediction lock](https://github.com/nazeeh111/inkproof/commit/81e2d70) and the [answer release](https://github.com/nazeeh111/inkproof/commit/2c81693). A [clean Linux run](https://github.com/nazeeh111/inkproof/actions/runs/50647374167) reran geometry, the edge check and scoring with the original PP and Tesseract captures. It did not download or re-infer these models.

Run from a checkout with an installed package, using a new output directory.

```sh
(cd benchmarks/gazette && shasum -a 256 -c custody/CATALOG.sha256 --quiet && python -B methods/audit.py)
python -m unittest benchmarks.separator.test_ctc
python -m benchmarks.separator.predict benchmarks/gazette/blind/inputs.jsonl runs/gazette
python -m benchmarks.matched.edge --negative benchmarks/gazette/blind/inputs.jsonl --save benchmarks/results/separator/edge.jsonl
python -m benchmarks.separator.evaluate --geometry runs/gazette/geometry.jsonl
```

For fresh reader calls use [the offline model instructions](../../extractors/README.md) and [conditional adapter](../../separator/CTC.md). Supply an isolated directory for the two OCR runtimes. The deposited scan archive and original JPEG cache are omitted. The selection code can re-fetch the public inputs as described in [the source audit](../../gazette/#reproduction).

```sh
cp -R benchmarks/gazette/blind/images runs/gazette/images
python benchmarks/separator/ctc.py --models "$MODELS" --inputs benchmarks/gazette/blind/inputs.jsonl --out runs/gazette/ctc.jsonl
python benchmarks/extractors/recognize.py tesseract "$MODELS" runs/gazette/coordinates.jsonl > runs/gazette/tesseract.jsonl
```

On the heavily shared arm64 macOS host, the complete geometry job used 11.68 CPU seconds and 388.72 elapsed seconds. PP inference and conditional decoding used 22.06 CPU seconds and 698.26 elapsed seconds. Tesseract used 16.27 CPU seconds and 460.12 elapsed seconds. Totals include startup, file work and subprocesses. Inside the geometry job all competing vote rules together used 8.06 process seconds and the exact comparison plus proof controls used 1.83. Contention makes wall times weak throughput estimates. No paid inference service was used.

[Source credits and license](../../gazette/NOTICE.md) · [Full comparison program](../../separator/evaluate.py) · [Reader and geometry digests](PREDICTIONS.sha256)
