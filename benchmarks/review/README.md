# How many fields still need review?

This is an exploratory calculation on fixed sets of labels. Each inspection costs one field. No person was timed, and the calculation assumes that every confirmed label is correct.

**For one fixed queue and a tolerance chosen before the first draw, use the planned checkpoints.** At a 5% risk limit, even an entirely clean sheet of 50 fields needs 48 inspections to support zero unseen errors. Allowing two unseen errors brings that first checkpoint down to 31. An audit cannot detect fields missing from the registered set.

## What the workload numbers mean

Each study scenario pools one published set of PP-OCRv6 claims into a single queue. A discrepancy means literal inequality to the [primary](../results/primary/fields.jsonl) or [receipt](../results/receipts/fields.jsonl) reference, including spacing. The references have [known limitations](../results/reading-check/README.md). The experiment retains them unchanged. The two tolerances below are 1% of the original queue size, rounded down, solely for comparison.

| Queue | Screen first | Targeted | Errors left before sampling | Tolerance | Mean total reviews | Unsafe stop probability |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Primary, 1,402 | None | 0 | 385 | 14 | 1,366.5 | 4.42% |
| Primary | Original flags | 21 | 373 | 14 | 1,366.0 | 4.92% |
| Primary | Reader disagreements | 635 | 32 | 14 | 1,200.4 | 4.91% |
| Primary | Disagreements or flags | 641 | 29 | 14 | 1,184.1 | 4.97% |
| Receipts, 924 | None | 0 | 70 | 9 | 853.6 | 4.86% |
| Receipts | Reader disagreements | 562 | 7 | 9 | 746.1 | 0% |
| Receipts | Disagreements or flags | 567 | 7 | 9 | 748.5 | 0% |

These are exact expectations over the random order, rounded for display. Screening disagreements helped in both queues. Adding flags increased the receipt workload. No unsafe stop is possible when only seven reference discrepancies remain against a tolerance of nine. These results do not estimate accuracy on new documents.

[Exact results](data/control.csv) include the targeted count in `total_mean`. Other work columns count only draws after screening. The one-look control tests for zero observed errors at the first checkpoint, otherwise continuing until at most B fields remain. [Paired simulations](data/simulation.csv) compare alternative rules. Values below count draws on synthetic queues, with no screening.

| Fields | Errors | B | Planned, exact | One look, exact | Six bets | Gap mixture | Rare-error PPR |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 50 | 0 | 0 | 48 | 48 | 50 | 48 | 49 |
| 1,000 | 10 | 10 | 554.5 | 941.1 | 691.7 | 649.1 | 667.6 |
| 10,000 | 100 | 100 | 2,943.4 | 9,406.1 | 3,703.3 | 3,568.6 | 3,792.0 |

## The decision and its scope

1. Screen any targeted items first. Freeze the remaining N identities, their claims, the binary error definition and absolute tolerance B. Randomness comes solely from subsequent fresh draws.
2. Draw uniformly without replacement. Commit the identity and mode before seeing its label. A skipped item is an unknown review. With j adverse results so far, stop when the review count reaches checkpoint m[j], or when at most B fields remain. An unknown counts as adverse. Resolving it truthfully later is safe.
3. For any fixed population, the probability of ever passing this plan with more than B errors still **unseen** is at most 5%. This is one risk limit for the queue. It gives neither a conditional probability after a pass nor a percentage cap within the unseen fields. Keep unresolved reviews and uncorrected known errors separate. To cover them too, add their counts to B.
4. Do not retry with fresh seeds, change B after inspecting draws, or choose the most favorable audit from several runs. A new claim set or several simultaneous page-level guarantees need their own risk accounting. Once a checkpoint passes, the same absolute bound persists as more fields are removed.

### Exact calculation

Write h = B+1. A checkpoint at m[j] accepts if at most j errors have appeared. Keep earlier checkpoints fixed. Let a[j] count the prefixes with exactly j errors that reach this stage. The i-th error must arrive by m[i−1] for every i from 1 to j. Thus a[j] is independent of the current checkpoint once it is at least m[j−1]. The empty prefix has a[0] = 1.

For K = h+j total errors, the number of unsafe orders stopping through stage j is

~~~text
sum over i=0..j of a[i] × choose(N − m[i], K − i).
~~~

The terms are disjoint because they count first stops. Choose the earliest nondecreasing m[j] for which 20 times this sum is at most choose(N,K). Earlier stops still fit the budget because adding one more error can only decrease the probability of reaching an earlier acceptance condition. This follows by coupling nested sets of error positions in a uniform order. The fallback N−B makes the new term zero. Every K ≥ h has its own stage j = K−h. Stopping after that stage cannot leave more than B errors. This proves the risk bound for all K. The construction prioritizes early checkpoints and makes no claim of global workload optimality.

[control.py](control.py) counts prefixes by the possible positions of the last error. [check.py](check.py) compares this with inclusion-exclusion and with every binary order through N=11. Computing checkpoints only through the currently observed j gives the same prefix of the plan. The benchmark uses the known total K to truncate computation during replay only.

### Interleaved targeting

The following simpler bound is a baseline. The [chronological rule](COUPLING.md) used by the [workbench](../../docs/review.md) can retain evidence from different valid stopping prefixes even when a targeted case is unresolved. It agrees with the computation above for fully observed uniform draws. See the [independent calibration check](audit.py), [tiny-history verifier](coupling_check.py) and [implementation](../../src/inkproof/spotcheck.py).


The workload tables switch once from targeted screening to random audit. A conservative extension also supports interleaving. After the initial freeze let **d** count random removals plus confirmed targeted errors. Let **s** count all confirmed errors and all unknowns. Accept when d reaches m[s] or the physical remainder is at most B. Targeted clean reviews add no statistical progress.

To verify this rule, imagine an independent hidden uniform permutation. Each random draw takes its first still-available field. The first d positions contain no more true errors than all physical reviews. If those positions are all reviewed, this follows by inclusion. Otherwise all random draws lie in that prefix and the extra positions number exactly the confirmed targeted errors. In either case the prefix contains at most s errors. Thus an unsafe physical pass implies an unsafe pass in the uniform permutation. This argument permits adaptive targeting and selective truthful resolution of unknowns.

## Comparators and failure tests

The simulation checks a running intersection of confidence sets. For candidate u remaining errors, reconstruct the pre-draw count E by adding all confirmed errors from that draw through the current time. Include targeted errors in this suffix. Only uniform draws score. With R fields available and a chosen gap g between zero and E, multiply by (E−g)/E on an error and by 1+g/(R−E) on clean. Use the possible outcome at the endpoints. The six bets set g = (1−c)E for c in {0, 1/4, 1/2, 3/4, 7/8, 15/16}. The gap mixture uses min(E, ceil((1−c)h)). The single gap uses min(E,h).

At the true count, pre-draw probabilities are E/R and 1−E/R, conditional on the fixed labels and the past. The conditional mean multiplier is at most one. The average wealth, initially one, has at most 5% chance of ever reaching 20 by Ville's inequality. Both multipliers are nondecreasing in E. An unknown uses the adverse multiplier with one additional possible error. This and omitting unconfirmed suffix errors can only lower wealth compared with the latent true-label path. So can downward fixed-point rounding and capping. The benchmark tests u = h. General inversion rejects candidates whose average wealth has reached 20 at any prefix, keeping the largest surviving count or zero. Choose the betting rule before drawing.

The two prior–posterior ratio (PPR) controls use Beta(½,½) and Beta(½,49½) predictive probabilities over the observed binary sequence, divided by its exact without-replacement likelihood under a candidate total. They exclude only the upper side of that likelihood. These simulated comparators use fully observed uniform draws after screening.

[Exact counterexamples](data/checks.txt) show why the protocol matters.

- Choosing the smallest passing B after seeing the draws turns individually valid plans into an invalid confidence sequence. At N=50 and K=31, the probability that an unsafe bound ever appears is 21.08%.
- Repeating a nominal 95% fixed-time hypergeometric upper limit at every draw excludes truth with probability 21.8% when N=50 and K=24.
- Retroactively changing random errors to targeted reviews breaks the six-bet rule. At N=9 and K=5, exactly 7 of 126 orders fail. At N=16 and K=10 the risk reaches 67.5%.
- Dropping all interleaved targets from the planned rule lets an adaptive reviewer exceed the limit at N=40, K=14 and B=6. The exact worst case is 5.000747%. The coupled rule above stays at 4.997052%.
- Using the final remaining fraction for every earlier likelihood factor can fail even at one look. Four clean draws from five clean and two erroneous fields occur with probability 1/7. The Beta(½,½) predictive likelihood divided by (1/3)⁴ gives 2,835/128, above 20. This tests the literal aggregate plug-in in [Ryu and Wornell, §3.2](https://arxiv.org/pdf/2402.03683#page=7). The PPR controls use the correct sequence of pre-draw probabilities.

## Reproduce

From the repository root, Python 3.10+ suffices for the exact calculations. The optional simulation also needs a C++17 compiler named `c++`. No images, OCR engines, external packages or network access are needed.

~~~sh
python -B benchmarks/review/check.py
python -B benchmarks/review/audit.py
python -B benchmarks/review/coupling_check.py
python -B benchmarks/review/run.py --out runs/review --simulate
diff -u benchmarks/review/data/control.csv runs/review/control.csv
diff -u benchmarks/review/data/simulation.csv runs/review/simulation.csv
~~~

Omit `--simulate` for the exact table alone. [run.py](run.py) checks both input file hashes and unique page-field identities. [simulate.cpp](simulate.cpp) uses the same seeded Fisher–Yates permutations across methods for each N and K. Each row uses 256 permutations up to 2,000 fields and 128 above that, with one deterministic run when K=0. Quantiles use zero-based indices floor(p × repetitions). `false_stops` counts simulated unsafe stops. Small simulations can exceed 5% by chance. Simulated comparisons use floating point with a tie tolerance and can vary at a boundary across math libraries. The risk proof and checkpoint decisions use integer counts.

## Related work

Hypergeometric tests for screening were developed by [Callaghan and Müller-Hansen](https://doi.org/10.1186/s13643-020-01521-4). Exact sequential audit calibration appears in [Kato and Nakagawa](https://arxiv.org/abs/2604.06116) and [Hu et al.](https://doi.org/10.3390/math14183427). Hu et al. study the share of all defects left in a released subset. This benchmark uses an absolute unseen count.

The betting comparison builds on [Waudby-Smith and Ramdas on finite populations](https://proceedings.neurips.cc/paper/2020/hash/e96c7de8f6390b1e6c71556e4e0a4959-Abstract.html), [their betting construction, §5](https://academic.oup.com/jrsssb/article/86/1/1/7043257) and [Stark's ALPHA](https://arxiv.org/abs/2201.02707). Related work studies [weighted audit sampling](https://proceedings.mlr.press/v216/shekhar23a.html) and [adaptive verification of categorical labels](https://arxiv.org/abs/2610.33262). These precedents rule out broad novelty claims about sequential audits or adaptive label review.
