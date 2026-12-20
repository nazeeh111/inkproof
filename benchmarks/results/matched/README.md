# Same digits, different points

**The registered rule missed its overall targets.** Given the three-digit count and a choice between a leading point and a point after the second digit, the independent shape test resolved 363 of 406 fields correctly. It made no wrong suggestions and withheld 43. A five-neighbor comparison to earlier pages resolved all 406, including the strict width controls. A larger margin over unconstrained OCR here is easy to obtain. The interesting comparison is to methods that get the same constraints.

[Plan](../../matched/PLAN.md) · [Original scans, sheets and position references](../../birr-pairs/) · [Registered results](metrics.json) · [Field ledger](fields.jsonl) · [Extra comparisons](extra.json) · [Recheck 434](../../../examples/434/)

## Where the labels came from

The four printed pages come from Birr Castle observations in 1873, the **same series as development**. Two shuffled machine readings, both from the same model family, used the registered source apertures. Of 2,016 source slots, 341 failed the extent test, 3 failed clearance and 7 failed the boundary check. Of the rest, 56 were flagged, 16 disagreed and 1,593 agreed without flags. The matched subset has 203 disjoint pairs spanning 160 digit strings. The audit checks both reader orders, pixels, identifiers and matching. A shared reference error remains possible. These are selected legible marks, with no random sample of integers.

Each method gets one crop. No pairing information reaches it. Each pair shares the *exact three digits*. One has a leading mark and the other an internal one. A deterministic digits-only function can get at most one member of a pair right. On 15 pairs even the measured ink width is identical. That restriction fixes one measurement, leaving other cues such as horizontal spacing, paper tone and printing location.

## Prespecified decisions

Each row gives fields and complete pairs. Unresolved means a withholding or an unsupported reading. The original denominators are 406 fields and 203 pairs throughout.

| Input and rule | Right | Wrong | Unresolved | Pairs both right |
|---|---:|---:|---:|---:|
| **Free faint pixels, K = 2, two slots** | **363** | **0** | **43** | **165** |
| Same test, allow all slots including no mark | 296 | 0 | 110 | 109 |
| Shared cutoff, zero drift | 364 | 0 | 42 | 167 |
| Shared cutoff with drift | 363 | 0 | 43 | 167 |
| Default contrast band | 349 | 0 | 57 | 154 |
| Collapse equal adjacent samples, K = 1 | 374 | 0 | 32 | 179 |
| Unique nearest cost, no fit requirement | 403 | 0 | 3 | 200 |
| Shared cutoff, nearest cost | 406 | 0 | 0 | 203 |
| Shortest run, Otsu | 278 | 0 | 128 | 104 |
| Shortest run, percentile midpoint | 358 | 0 | 48 | 161 |
| Low ink height in the first fifth | 405 | 1 | 0 | 202 |
| Five neighbors on earlier crops | 406 | 0 | 0 | 203 |
| Five neighbors using borders alone | 334 | 72 | 0 | 131 |
| Both literal candidates, guarded renderer | 0 | 8 | 398 | 0 |
| Both literal candidates, nominal renderer | 212 | 194 | 0 | 53 |

The primary rule recovered 171/203 leading marks and 192/203 internal marks. A correct answer was unavailable within budget on 25 fields. On 18 more both placements fit. Widening the permitted conflicts need not raise coverage. For budgets zero through four, correct counts were 303, 336, 363, 354 and 308. All five withheld the other fields. A nearest cost can decide when *neither* explanation fits.

With 89.41% field recovery and coverage, and 81.28% complete pairs, the test missed both 90% thresholds and the 85% pair target. The 99% selective and 80% per-side targets were met. Four thousand whole-digit-string resamples gave percentile ranges of 86.11–92.39% for field recovery and 75.74–86.43% for pair recovery. The gap to the best simple method in each resample was −13.89 to −7.61 percentage points. Resampling zero wrong decisions necessarily returns zero wrong decisions. It cannot put an upper bound on future error. Omitting printed pages 20, 21, 22 and 23 in turn, dropping touched pairs, left 256/282, 197/224, 222/244 and 189/212 correct fields.

The separately registered **equal-width** subset met its thresholds, with 29/30 fields and 14/15 complete pairs. The five-neighbor control got 30/30. Among the six pairs with both equal width and common page, the primary rule resolved 11/12 fields and 5/6 complete pairs. These small results do not change the overall verdict. Border-only success further cautions against attributing every correct reading to the point itself.

## Reader evidence

These are literal native crop reads. Only a period or raised point at a syntactically valid location counts as a mark under the registered rule. An unmarked three-digit read is explicitly wrong. Other outputs are unresolved. The recognizers do not receive a list of candidates. Counts of literal matches are stricter than position accuracy.

| Reader | Right position | Wrong | Unresolved | Literal matches | Matches after dot normalization |
|---|---:|---:|---:|---:|---:|
| PP-OCRv6 small | 11 | 180 | 215 | 1 | 11 |
| Tesseract best English | 0 | 91 | 315 | 0 | 0 |
| Apple Vision revision 3 | 0 | 92 | 314 | 0 | 0 |

Native output can encode useful position cues in a wrong glyph. Allowing *any* contiguous nondigit symbol group in the same slot, an exploratory diagnostic, raises the correct counts to 215, 88 and 26 respectively. Apple Vision returned 167 empty native strings. Vision failed on the local host. Its [failed attempt](vision-local-failed.jsonl) is retained alongside the [successful macOS run](https://github.com/nazeeh111/inkproof/actions/runs/50632803047). The [capture directory](../captures/matched/) contains all 812 observations per reader, including the padding control.

All three readers agreed on 15 nonempty native strings. Each dropped the point and got the digits right. The primary rule placed 14 points. No triple met the .90 score floor on every reader. PP-OCR and Vision agreed above that floor 45 times. **All 45 were leading points**, with all three digits correct. The closed test got 42, the full placement test allowing unmarked alternatives got 32, and the five-neighbor control got 45. On the padded inputs the two-reader high-score count rose to 60 with 52 placements recovered by the closed rule. These subsets give no estimate of false alarms on plain integers. See the [mixed test](../separator/) for an alternative.

## With both strings supplied

These supplementary predictions were also locked before joining the key. The [CTC comparison](../../paired_ctc/) scores both possible literals over all alignments of PP's frames. [Jev](../jev/) scores two separate rendered claims. The full-field renderer in the main table had the same two options.

| Comparator | Right | Wrong | Unresolved | Pairs both right | Equal-width fields right |
|---|---:|---:|---:|---:|---:|
| PP CTC, raised point | 406 | 0 | 0 | 203 | 30 |
| PP CTC, period | 405 | 1 | 0 | 202 | 30 |
| PP CTC, pooled | 406 | 0 | 0 | 203 | 30 |
| Jev, larger score | 373 | 33 | 0 | 170 | 29 |
| Jev, exactly one at least .5 | 3 | 0 | 403 | 0 | 1 |

No Jev comparison reversed both fields of a pair. The .5 filter is descriptive. The [three jobs](https://github.com/nazeeh111/inkproof/actions/runs/50633229920) completed 812 learned scores in 7,381.982 summed scoring seconds, including shutdown. Peak child RSS ranged from 4,563 to 8,153 MiB. The closed CTC comparisons took [386.3 seconds](../paired_ctc/runtime.json) after model loading. The geometry profile took [2.04 elapsed seconds and .405 process seconds](runtime.json) across 406 calls. The five-neighbor feature comparisons took 6.51 elapsed and .586 process seconds, plus 3.09 elapsed and .171 process seconds to prepare the gallery. Captured reader intervals across both apertures totaled 715, 1,022 and 172 seconds for PP, Tesseract and Vision respectively. Hosts, CPU quotas, native runtimes and contention differ substantially. These are execution records, unsuitable for speed ratios.

## What a smaller disclosure can prove

This exploratory analysis followed unsealing. For a full placement fit we can sometimes also exhibit an ordered pattern forced by only a few disclosed pixels, even if all other pixels change. Compare [the count bound](../../../docs/research/runs.md), [ordered evidence](../../../docs/research/disclosure.md), [full results](sparse.json) and [all witnesses summarized](sparse.jsonl).

| Stored conflicts allowed | Force four runs | Unique marked fit, all positions | Also force the ordered pattern | Sites per successful pattern |
|---|---:|---:|---:|---:|
| 0 | 229 | 304 | 173 | 100 |
| 1 | 229 | 336 | 190 | 200 |
| 2 | 24 | 296 | 19 | 300 |

In this panel every successful ordered disclosure met the count-only lower bound. The earlier simple strip test found exactly as many. Exact optimization improves generality, with no additional successes here. At two conflicts **none** of the high-score agreements has the full sparse pattern. A newly designed [first-run test](../../matched/EDGE.md) needs much less structure. Under fixed vertical registration it excludes a full-height start in 151 of 203 leading and zero of 203 internal fields. All 151 proofs attained their size lower bound, median 129 of 1,792 sites. Collapsing exact copies, it found 149 leading and zero internal fields, median 46 sites. Both versions caught 32 high-score PP–Vision omissions. The [negative control](../separator/) exposes a failure of that interpretation on other material.

## Reproduce

Use the repository root and an installed development environment. The following commands leave the published records unmodified and require no private credentials.

```sh
(cd benchmarks/birr-pairs && python -B audit.py --post-freeze-summary)
python -m benchmarks.matched.predict benchmarks/birr-pairs runs/birr
python -m benchmarks.matched.evaluate benchmarks/birr-pairs runs/birr benchmarks/results/captures/matched benchmarks/results/matched --replay
python -m benchmarks.matched.extra runs/jev-birr
python -m benchmarks.matched.disclosures
python -m benchmarks.matched.edge
```

Use fresh output directories. The reader captures are fixed. The extra command reconstructs every Jev decision from the [bounded original annotations](../jev/matched/) and validates the digest of the original CTC predictions. New learned-model inference requires the [corresponding weights](../../jev/README.md). The checks compare all decisions, including wrong and unresolved outcomes.

The [initial lock](https://github.com/nazeeh111/inkproof/commit/a38ff5c) preceded [predictions](https://github.com/nazeeh111/inkproof/commit/eb0871c), the [reader lock](https://github.com/nazeeh111/inkproof/commit/9b1f310), [Jev lock](https://github.com/nazeeh111/inkproof/commit/1140d89) and [answer release](https://github.com/nazeeh111/inkproof/commit/81e2d70). See [the full evaluator](../../matched/evaluate.py) and [supplement](../../matched/extra.py). Matching digests alone cannot establish the absence of prior access.
