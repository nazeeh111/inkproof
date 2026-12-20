# The fewest pixels that force a run count

An occupied column contains at least one ink pixel. A run is a maximal interval of occupied columns. Given a thresholded crop with $H$ rows and $W$ columns, how many certain pixels must we disclose to force at least $r$ runs in **every** binary image with at most $K$ disagreements on the disclosed pixels?

For example, take one certain ink site in each of columns 0, 2 and 4, with every site in columns 1 and 3 certain paper. The other sites may be unknown. To force two runs against one error, the minimum is $3+2H$ pixels at height $H$. Erasing one ink site leaves two separated sites. Spoiling one paper column leaves the other gap intact. Requiring two separate groups of two ink sites each would miss this solution entirely.

The theorem below handles any number of potential islands. It gives a disclosure and a matching lower bound, or a specific counterexample even to disclosure of the entire source. It makes no claim about digit identities, decimal positions, or layout outside the crop.

## Try it

```python
import json
from pathlib import Path

import numpy as np

from inkproof.runs import force_runs

crop = np.array([[0, 255, 0, 255, 0], [128, 255, 128, 255, 128]], dtype=np.uint8)
result = force_runs(crop, 2, budget=1, levels=(80, 176))
assert result["status"] == "forced"
assert result["observations"] == 7
Path("runs.json").write_text(json.dumps(result), encoding="utf-8")
Path("crop.raw").write_bytes(crop.tobytes())
```

From the repository root, verify the receipt with a standard-library Python 3.10+ interpreter.

```sh
python3 -I -S tools/check_runs.py runs.json --crop crop.raw
```

The crop is a nonempty two-dimensional uint8 array with at most 32,768 pixels. Levels are inclusive cutoffs for certain ink and certain paper, respectively. The default is `(80, 176)`. All values in between, and all undisclosed pixels, are free. The run count is a positive integer and the budget a nonnegative integer.

A `forced` result lists distinct `ink` sites as zero-based `[x, y]` pairs. Each `barriers` index discloses **every** paper site in that column. Thus `paper_count` counts columns, and `observations` counts pixels. The `capacity` field is $s$ from the theorem below, or $K+1$ when requesting one run. For more than one requested run, `lower_bound` is an occupancy pattern proving optimality. An `insufficient` result instead supplies a `counterexample` and null counts. Patterns give half-open column spans and the exact distance to that pattern using all certain pixels. Leading and trailing blanks are allowed.

The **detailed receipt contains the whole source** in base64 for independent checking. Only the selected observations count toward the sparse guarantee. Use `detail=False` for a summary without the source or witnesses. The checker requires a detailed receipt. With no `--crop` it checks the embedded bytes. The caller must establish crop provenance, dimensions, thresholds and the intended question independently.

## Exact minimum

Write $b=r-1$ and $d=K+1$. For any chosen disclosure, let $a_x$ count the disclosed ink pixels in column $x$. Let $p_x=1$ if the whole column is disclosed paper and $p_x=0$ otherwise. A column cannot have both $a_x$ and $p_x$ positive. For an occupancy string $Y$, let $j(Y)$ count its runs. Its exact minimum disagreement cost is

$$
c(Y)=\sum_{x:Y_x=0} a_x + \sum_{x:Y_x=1} p_x .
$$

Empty columns lose all their ink. Occupied columns can keep all disclosed ink. If none exists, use an undisclosed site whenever possible, paying one disagreement only in a fully disclosed paper column. These independent choices realize the stated cost. In particular, revealing part of a paper column cannot help. From now on $c$ refers to the full source unless a disclosure is specified.

If some $Y$ has $j(Y)\le b$ and $c(Y)<d$, the problem is infeasible. That same $Y$ defeats every subset. Otherwise, when $b=0$, any $d$ certain ink sites suffice and the empty image proves they are necessary.

**Theorem.** For a feasible instance with $b\ge 1$, put

$$
s=\max_{Y:\ j(Y)>b}\left\lceil\frac{d-c(Y)}{j(Y)-b}\right\rceil.
$$

Some occupancy pattern costs zero and feasibility forces it to have more than $b$ runs. Hence $1\le s\le d$. The first two minima below are attained simultaneously.

| Observation type | Minimum |
| --- | ---: |
| Ink sites | $N=d+bs$ |
| Complete paper columns | $P=d+(b-1)s=N-s$ |
| Total pixels | $N+HP$ |

Consequently the same disclosure minimizes every nonnegative linear combination of the two counts. This conclusion assumes a common cost per ink site and a common cost per full paper column. Spatially varying observation prices are outside the theorem.

### A single pattern proves both lower bounds

Take a pattern $Y$ with $j>b$ runs and

$$
c(Y)+(j-b)(s-1)<d. \tag{1}
$$

Such a pattern attains the maximum above. Consider *any* successful disclosure $E$. Its cost $c_E(Y)$ is at most $c(Y)$. For each occupied run of $Y$, compute the signed change in $c_E$ on deleting that run. These changes are integers and add over disjoint runs.

Delete the $j-b$ cheapest runs. The resulting pattern has $b$ runs, so its cost is at least $d$. By (1) the most expensive of these deletions costs at least $s$. Each of the $b$ remaining deletions therefore costs at least $s$ as well. Deleting them all gives the empty string, whose cost is the number of disclosed ink sites. It is at least $d+bs$.

Separately, start again at $Y$ and fill the $j-b$ cheapest **internal** gaps. Each filled gap merges two runs. The same argument makes every remaining internal gap cost at least $s$ to fill. Extend the outermost runs to the crop edges. This still leaves $b$ runs, so the extended pattern costs at least $d$, even if extension reduced the cost. Now fill the remaining $b-1$ gaps. The all-occupied string costs exactly the number of fully disclosed paper columns, proving the second lower bound.

### Finding a witness in linear time

Write one signed weight $a_x-p_x$ per column. Ignore zeros and add a fictitious weight $-d$ at each end. Combine adjacent terms of like sign by summing. Each block retains the span from its first to its last term. Occupy the spans of the positive blocks, leaving everything else empty. This starts with $j$ runs at cost $c=0$. These two fictitious terms are the sentinels. The blank end blocks keep the first and last real islands eligible for deletion.

For this construction take $b\ge1$. If fewer than $d$ full paper columns exist, occupying the entire crop is already an affordable counterexample. Otherwise $d\le W$. Try integer capacities $t=1,\dots,d$ in order. At the start of step $t$, every remaining block has magnitude at least $t$.

1. If $j\le b$, return the current pattern as a counterexample.
2. If $c+(j-b)t\ge d$, stop successfully at $s=t$ and keep the current pattern as the lower-bound witness.
3. Otherwise, while $j>b$ and a block of magnitude $t$ remains, merge it and its two neighbors into one block with their summed weight. Increment $c$ by $t$ and decrement $j$ by one. Then advance to the next capacity.

The middle block has opposite sign to its neighbors. If their magnitudes are $u,v\ge t$, the merged block has the neighbors' sign and magnitude $u+v-t\ge\max(u,v)$. A block containing a sentinel always remains negative and has magnitude at least $d$. A merge therefore either deletes a single occupied run or fills a single internal gap. In both cases the middle block alone flips among the nonzero weights, so the cost increases by exactly $t$. Neutral columns may change freely. Each merge preserves $c+(j-b)t$.

It follows that every step starts with $c+(j-b)(t-1)<d$. In step 1 the current cost is below $d$ because the algorithm begins at zero and stops merging as soon as $j=b$. In step 2 the current pattern satisfies (1). At $t=d$ one of these stops must occur. To finish the proof we need to construct a disclosure when step 2 succeeds.

### Why the successful capacity suffices

Scan the **original** columns left to right, starting with $s$ free units. At a positive weight $u$, accept as many ink sites as possible up to $u$, consuming one free unit for each. A negative weight $-v$ restores $v$ free units up to the limit $s$. Each individual paper column restores at most one. Neutral columns do nothing. Combining like signs does not affect the scan. The left sentinel acts on a full supply, and the right sentinel affects no subsequent ink.

Each earlier merge removed exactly $t$ acceptances from this scan without changing its outgoing supply, for any incoming supply $h\in[0,s]$. Indeed $t\le s$ and $u,v\ge t$.

* For $(+u,-t,+v)$, consuming $\min(h,u)$ leaves room to restore all $t$ units. The last block consumes those $t$ plus up to $v-t$ more. Total consumption is $t+\min(h,u+v-t)$ with the same final supply as for the merged weight $+(u+v-t)$.
* For $(-u,+t,-v)$, the middle block consumes exactly $t$. The final supply is $\min(s,h+u+v-t)$, the same as for the merged weight $-(u+v-t)$.

After the merges at success, every remaining positive block consumes $s$ units and every intervening negative block restores $s$. Hence the original scan accepts $c+js\ge d+bs=N$ sites.

Stop after the first $N$ acceptances. Disclose those sites and the first $P=N-s$ paper columns that restored a unit. There have to be at least $P$ restorations because the initial supply is $s$. After the $P$th restoration, exactly enough units remain to reach $N$, so later restorations can be omitted.

Give each selected ink site weight $+1$ and each selected paper column weight $-1$. The running sum starts at zero, stays in $[0,s]$ and ends at $s$. Thus any interval has weight at most $s$. Compared with the all-empty pattern, each occupied run saves its interval weight in disagreements. Every pattern therefore satisfies

$$
c(Y)\ \ge\ c_E(Y)\ \ge\ N-j(Y)s=d+(b-j(Y))s .
$$

This proves sufficiency for $j(Y)\le b$. For $j(Y)>b$ it bounds every ceiling in the theorem by $s$, with equality for the witness from (1). The checker verifies the interval bound and (1) directly. It never needs to reproduce a merge or trust a solver optimum. For $b=0$ it checks that exactly $d$ distinct ink sites and no barriers were selected.

### A case with an intermediate capacity

At height 3 take signed column weights $(3,-1,-1,3,-1,1)$ and request two runs against two errors. Then $b=1$ and $d=3$. The three initial runs give $c+(j-b)t=2$ at $t=1$. Deleting the final singleton costs one and leaves two runs. At $t=2$ the stopping expression reaches three, so $s=2$. Select two ink sites in each of the two large columns, the final singleton and all three paper columns. This gives $N=5$, $P=3$ and **14 pixels**. The two-run pattern at distance one proves that no smaller selection suffices.

### Cost

Store blocks in linked order and bucket them by integer magnitude below $d$. An absorbed neighbor is marked inactive, so its stale bucket entry can be skipped. Every merge removes two blocks, takes constant time and enqueues at most one new entry, in the current or a later bucket. Since $d\le W$ after the shortcuts, the witness takes $O(W)$ time and storage. Thresholding, selecting the sites and checking a valid receipt each take $O(HW)$ time. The implementation holds $O(HW)$ raster and receipt data. These bounds count arithmetic on input-sized integers as constant time.

## Special cases and related results

If the columns with any possible ink form exactly $r$ islands, each containing some certain ink, occupying every column with possible ink gives a zero-cost occupancy pattern with $j=r=b+1$. Thus $s=d$ whenever feasible, recovering $d(r+H(r-1))$ observations. If any island has fewer than $d$ certain ink sites or any internal gap has fewer than $d$ paper columns, deleting that island or filling that gap defeats the full source. In the five-column example above the extra island makes $s=1$ instead of $2$.

For fixed observations, minimizing $c$ is equivalent to maximizing the sum of weights $a_x-p_x$ over a bounded number of disjoint intervals. Miklós Csűrös studied deleting and merging segments in [Maximum-Scoring Segment Sets](https://doi.org/10.1109/TCBB.2004.43), Theorem 2. Bengtsson and Chen discuss the importance of allowing endpoint deletions in [Computing Maximum-Scoring Segments in Almost Linear Time, Section 2](https://ltu.diva-portal.org/smash/get/diva2%3A998499/FULLTEXT01.pdf#page=5) and give a linear algorithm for fixed-size covers in [Computing Maximum-Scoring Segments Optimally, Theorem 1](https://www.diva-portal.org/smash/get/diva2%3A995901/FULLTEXT01.pdf#page=10). The disclosure problem additionally chooses which source observations to retain. The stopping inequality, joint quotas and recovery scan above address that choice.

There is a second way to describe the disclosure problem. In column order, write one symbol 1 per certain ink site and one 0 per fully certain paper column. The target subsequence is $(10)^b1$. A family of copies is *role-disjoint* when two copies never reuse the same source position for the same position of the target. Ron and Rosin relate distance from subsequence-freeness to the maximum number of role-disjoint copies in [Optimal Distribution-Free Sample-Based Testing of Subsequence-Freeness](https://doi.org/10.1137/1.9781611976465.22). See also [Cohen Sidon and Ron, Section 1.2](https://doi.org/10.1007/s00453-024-01233-4).

Here the objective is the **minimum union** of the positions supporting $d$ such copies, charging one pixel per 1 and $H$ per 0. To see the connection directly, write $I_i$ and $B_i$ for the $i$th selected ink and barrier, numbered from one. The prefix bounds give $I_i<B_i<I_{i+s}$ for $1\le i\le P$. For $m=1,\ldots,d$ take

$$
\bigl((I_{m+ts},B_{m+ts})\bigr)_{t=0}^{b-1},\ I_{m+bs}.
$$

These copies are role-disjoint and cover the whole selection since $s\le d$. Conversely, suppose any $d$ role-disjoint copies have been selected. Read a rival's occupancy at their union of positions, repeating the occupancy within a column. At most $b$ runs imply this word lacks the target subsequence. Greedily match the longest possible target prefix in the rival word. For each selected copy, take its first role $i$ where the match has reached fewer than $i$ roles after that position. Just before it, exactly $i-1$ roles were matched. The rival therefore disagrees there. Two copies cannot charge the same position since the greedy progress uniquely determines $i$. These $d$ distinct symbol changes cost at least $d$ pixel disagreements. The two quota bounds therefore apply to any such union. This comparison concerns the particular alternating target and makes no priority claim.

## Reproducibility

With the package installed, run the fast tests or the exhaustive check.

```sh
python3 tests/test_runs.py -v
python3 tests/test_runs.py --exhaustive
```

The full check visits all 59,049 ternary two-row, five-column rasters. For each it measures literal pixel disagreements with all 1,024 binary rasters and computes three independent minima over the disclosure subsets by erasing one observation at a time. It compares the solver and checks the receipts for $r=1,\ldots,4$ and $K=0,\ldots,4$. The fast tests include every ternary two-by-three crop, minimum unions of alternating copies, alternate optimal disclosures, tampered witnesses, tied merges, both endpoint deletions and 256-by-128 crops for every possible successful capacity at budgets zero through four.
