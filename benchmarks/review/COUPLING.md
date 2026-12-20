# What can one uniform permutation certify?

Fix the queue, its binary labels, the absolute tolerance $B$ and the [nondecreasing checkpoints](README.md#exact-calculation) $m[j]$ before sampling. Keep confirmed labels correct. At each step either target an available identity or draw uniformly without replacement. Commit each removal and its mode before disclosing its label. A pending removal stays outside the pool and can be resolved truthfully later. The guarantee assumes one audit history without selective retries.

**Claim.** For every fixed population, the worst probability of ever passing with more than $B$ errors still unseen, over these interleavings and disclosure policies, equals the fully observed uniform plan’s unsafe-stop probability. Thus it is at most 5% for this plan. The bound covers unseen errors only. Keep pending reviews and known uncorrected errors separate.

## The rule

Pass deterministically if at most $B$ identities remain. Otherwise replay removals in their original order using the latest truthful resolutions. Let $c$ count confirmed uniform cleans. Let $H$ contain possible hit counts for paths that have yet to pass, initially $c=0$ and $H=\{0\}$. Write $H+1=\{h+1\mid h\in H\}$.

| Recorded removal | Update |
| --- | --- |
| Uniform clean | Increment $c$ |
| Uniform error, uniform unknown or targeted error | Replace $H$ by $H+1$ |
| Targeted clean | Leave both unchanged |
| Targeted unknown | Replace $H$ by $H\cup(H+1)$ |

After each update discard every $h$ with $c+h\ge m[h]$. Pass when $H$ is empty. Each surviving count suffices for future updates, even when several assignments yield that count. Replaying resolved labels in their original positions handles delayed disclosures without a second draw.

## Proof and scope

Represent the random draws by one independent uniform permutation. Every uniform draw takes its first available identity. Deleting a target chosen without reading the future permutation preserves uniformity of the remaining order.

First fix the true labels. Delete targeted cleans from the chronological record and retain all other removals. For a physical prefix, let $d$ be its retained length and $h$ its number of errors. The first $d$ permutation positions contain at most $h$ errors. If all those positions have been removed, inclusion proves this. Otherwise every uniform draw so far lies in those positions, since it could never skip a still-available identity. The other positions number exactly the targeted errors removed.

Consequently any retained prefix with $d\ge m[h]$ forces a crossing in the permutation by $d$. If more than $B$ errors remain physically unseen, there were also more than $B$ after that permutation prefix and at its first crossing. The implication holds simultaneously for all physical prefixes.

Declaring a uniform unknown erroneous can only increase the hit count at unchanged retained length. This makes crossing harder. A targeted unknown may contribute either nothing or one hit and one position. The recurrence tracks both cases, stopping only when **every completion has some crossing prefix**. The prefix may depend on the completion. The true labels are one such completion, so the same implication holds under selective truthful resolution. The ordinary uniform policy with immediate disclosure attains equality.

**Sharpness for this implication.** Suppose more than $B$ identities remain and a completion survives. Use its retained chronological record as the start of the hidden order. Follow it with exactly $B+1$ unseen errors, then all other unseen identities and the deleted targeted cleans. This order is compatible with every recorded uniform draw. At its turn each such identity precedes all identities still available. No crossing occurred in the retained record. The next draw leaves only $B$ errors, so no unsafe permutation crossing occurs. Thus the rule exhausts what can be forced from the recorded removals and labels alone by implication into this fixed crossing event. Other calibrated events or additional label information could support different decisions.

## Why order matters

Let $p$ count uniform draws plus confirmed targeted errors, $a$ count confirmed errors plus uniform unknowns, and $q$ count targeted unknowns. A sufficient endpoint check is $p\ge\max_{0\le x\le q}(m[a+x]-x)$. It considers every possible targeted unknown error count. Checking every prefix after placing all targeted errors first, separately for each $x$, can accept earlier. Moving errors left can only increase prefix hits, so any crossing there forces one in chronological order. A late target, however, had to follow all earlier uniform draws in the hidden permutation.

Use `C`, `X`, `?` for uniform clean, error and unknown. Use `L`, `T`, `U` for the same targeted outcomes. At $N=11,B=4$ the first checkpoints are $4,6,6,7$.

- In `UCCCCX`, a clean `U` gives a crossing at four cleans and an erroneous `U` gives a crossing at six retained items. The errors-first check passes. No physical prefix passes the endpoint check for both possibilities.
- In `UCCCCT`, the same two crossing lengths work in chronology. Moving the last `T` to the front erases the clean-`U` witness. Even checking that reordered rule at every physical prefix misses the pass.

## Failure cases and reproduction

- At $N=11,K=5,B=3$ the checkpoints begin $5,7,7,8$. Crediting a targeted unknown as a definite hit **and** progress can fail. Pass if the first five uniform draws are clean. Otherwise, if the first six contain one error, target the last clean using perfect side information and leave it unresolved. The incorrect rule passes with four unseen errors. The two disjoint events have probabilities $6/462$ and $25/462$, totaling $31/462$.
- At $N=6,B=2$, the checkpoints begin $3,4$. With four errors, marking random unknowns clean permits a false pass when exactly one of the first three is erroneous, probability $1/5$. With three errors, selectively redrawing the first identity once if adverse makes three recorded cleans occur with probability $(3/4)(2/5)(1/4)=3/40$.

Run `python -B benchmarks/review/coupling_check.py` from the repository root. The [independent finite check](coupling_check.py) tests every nontrivial six-symbol history through $N=7$ against compatible hidden permutations and label completions. This covers 80,614 histories and 290,244 single-label resolutions. It also checks the examples above. The [main benchmark](README.md#related-work) gives the calibration and related literature.
