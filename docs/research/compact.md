# How few samples force a short first run?

<img src="../../benchmarks/gazette/blind/images/9c94cf1ab9e0a11af1423a5196b4d52f.png" width="504" alt="A 1918 Gazette field with several specks to the left of 678">

The reference for this [Mannheim scan](../../benchmarks/gazette/NOTICE.md) reads **678**. Several small spots precede the digits. With two disagreements allowed, 255 of the 6,930 samples suffice to force the first run of ink to miss at least one mandatory row. No smaller disclosure works under these assumptions. The reference contains **no leading decimal**. The geometry alone cannot tell a dot from debris.

The original [first-run routine](../../src/inkproof/leading.py) disclosed 1,393 samples and gave a lower bound of 231. The [optimizer](../../src/inkproof/compact.py) keeps the same frame, thresholds, distance, decision and nearest rival. It chooses fewer observations when possible. Its arithmetic bound is exact when zero errors are allowed. At larger budgets an optional bounded search can tighten or close a remaining gap.

## Try it

From the project root with InkProof installed, use a fresh output directory.

```python
import json
from pathlib import Path

import numpy as np
from PIL import Image

from inkproof.compact import optimize_first

image = Path("benchmarks/gazette/blind/images/9c94cf1ab9e0a11af1423a5196b4d52f.png")
with Image.open(image) as im:
    gray = np.asarray(im.convert("L"))
result = optimize_first(gray, body=(16, 46), levels=(105, 164), budget=2)
assert result["lower_bound"] == result["observations"] == 255

out = Path("runs/compact")
out.mkdir(parents=True)
(out / "678.json").write_text(json.dumps(result["receipt"]), encoding="utf-8")
(out / "678.gray").write_bytes(gray.tobytes())
```

Recheck the smaller disclosure with standard-library Python.

```sh
python -B -S -m benchmarks.optimization.leading.verify runs/compact/678.json --crop runs/compact/678.gray --explain
```

The [independent arithmetic checker](../../benchmarks/optimization/leading/verify.py) runs the [original receipt checker](../../tools/check_leading.py), then solves difference constraints for the new bound. Expect `minimum_checked=false` and `arithmetic_minimum_checked=true` on this example. The two flags distinguish what each checker established. The `--explain` option includes the wall choices and both lower bounds for every feasible case. The arithmetic checker cannot certify additional improvements that rely on branch search.

### SDK contract

The input is a two-dimensional `uint8` crop of at most 32,768 samples and up to 512 columns. Body rows are a nonempty half-open interval relative to this crop. The two levels default to `(80, 176)`. Values at or below the first are certain ink and values at or above the second are certain paper. Other values are free. `budget` defaults to 1. This is an integer count of allowed disagreements, with no assumptions of statistical independence. Hold the crop, levels and body fixed throughout.

The return value has schema `inkproof.compact/1`. Its nested `receipt` keeps the [`inkproof.leading/1` contract](../api/evidence.md), including the original lower bound and that checker's definition of `minimum_proved`. Only the selected `samples`, their count and the corresponding flag may change. An insufficient result or an original witness already meeting the original bound passes through unchanged.

| Outer field | Meaning |
|---|---|
| `initial_observations` | Original disclosure size |
| `observations` | Best verified size, at most the original size |
| `arithmetic_bound` | Lower bound from the arithmetic argument below |
| `lower_bound` | Strongest lower bound reached, possibly through search |
| `gap` | Observations minus the strongest lower bound |
| `minimum_proved` | The lower and upper bounds coincide on a forced result |
| `nodes` and `node_limit` | Completed feasible search nodes and requested limit |
| `termination` | `optimal`, `node_limit`, `work_limit` or `insufficient` |

For `insufficient` the full crop admits a rival within budget. The counts of observations, both bounds and gap are then null. If the result has a positive gap, use the witness as sufficient evidence and keep the minimum unresolved.

The default `nodes=0` uses no flow or branching. It examines at most $K+2$ wall choices, each with at most one row window per source column. Set `nodes` to 1–1,024 to request search on unresolved instances. For example, on the [shifting-row test](../../tests/test_compact.py) the bounds go from 46–52 with the default to 47–49 after one node. Eight nodes establish 48. That last minimum also agrees with exhaustive enumeration of wall sets and row choices for the case.

## What has to be disclosed?

Use zero-based coordinates. In a binary completion, a column is occupied if it contains ink. A run consists of consecutive occupied columns. A rival is a blank field or one whose first run touches **every** body row. Later ink is unconstrained. Hide any samples and let a rival choose their values freely. With $K$ errors allowed, a sufficient disclosure forces every rival to contradict at least $d=K+1$ disclosed samples.

**Reduction to intervals.** To start at $i$, the rival must erase all disclosed ink strictly before $i$. To span a nonempty interval $[i,j]$, count (1) wholly disclosed paper columns in the interval, called walls, and (2) body rows disclosed as paper throughout it. The additional cost of occupying each column and touching all mandatory rows is the **larger** count. Pair deficient rows with empty columns and fill each pair with a single ink site. Fill any remaining deficiencies one at a time. The chosen run may extend beyond $j$ without invalidating the crossing. Minimizing over intervals and the blank rival gives the exact conflict distance.

At least $d$ ink samples are necessary to rule out a blank field. Keeping just the first $d$ certain ink sites in column order loses nothing. At every start the number of earlier ink sites can only increase or already meet $d$. Let $D_i$ count the retained ink strictly before start $i$. Put $t_i=d-D_i$ and discard nonpositive demands. In a feasible instance $d<H$ because at most $H-1$ additions at the first ink column produce a crossing. The remaining demands decrease weakly as $i$ increases.

For a proposed set $S$ of designated walls let $e_i(S)$ be the position of its $t_i$-th wall at or after $i$, or the width $W$ if it is missing. Any interval reaching that wall already costs enough. To exclude all shorter spans it suffices and is necessary to disclose $t_i$ common body paper rows across $[i,e_i(S))$ when this interval is nonempty. Shorter spans inherit the same rows. Here we count only designated walls toward the wall test. Optimizing over designations is exact because a real disclosure can designate every wall it creates.

Let $f_i$ be the first column where the intersection of **available** body paper rows from $i$ through that column has fewer than $t_i$ members. Omit a constraint if the intersection never fails. Eligible walls are the columns consisting entirely of certain paper. Feasible designations are exactly the subsets of eligible walls satisfying

$$
|S\cap[i,f_i]|\ \ge\ t_i .
$$

Necessity follows by testing the failing interval. For sufficiency, its quota puts the required endpoint at or before the first failure. Choose the common rows on each required half-open interval. Their union and the designated walls give the disclosure.

## An arithmetic lower bound

For every distinct positive demand $t$, let $g_t$ be its last start. Consider the levels in decreasing order of $t$. Partition possible wall sets by the first level with fewer than $t$ designated walls at or after $g_t$. Include the case in which all levels succeed. There are at most $d+1$ cases. For each earlier successful level add the quota $|S\cap[g_t,W)|\ge t$ to the feasibility constraints. In a failing level the required rows run through the right edge. Later levels impose no higher price floor.

At a successful level let $r_t$ be the $t$-th **eligible** wall at or after $g_t$. Set a price floor of $t$ paper sites in every column through $r_t$ inclusive. Before $g_t$, this follows by testing each single-column start. From $g_t$ onward the required common rows extend up to the designated endpoint. The endpoint itself is a fully disclosed wall. At a failing level apply the same price floor through the whole field.

Let $u_x$ be the maximum of these floors at column $x$, or zero. The floors are nonincreasing. With height $H$ a valid disclosure with designated walls $S$ in this case costs at least

$$
C(u,S) = d + \sum_x u_x + \sum_{x\in S}(H-u_x).
$$

**Least suffix counts.** Process quota intervals in decreasing order of left endpoint. Whenever a quota is short, take the earliest eligible unchosen walls inside the interval until it is met. A shortage of candidates makes the case infeasible. Call the result $G$.

Take any feasible set containing the choices made so far. Its extra walls in the current interval can be shifted weakly left to include the new choices without displacing previous ones. Already processed quotas hold by the chosen subset alone. Future intervals start no later, so a shift left within the current interval cannot cost them a wall. This exchange only decreases counts in every suffix. Discarding any surplus at the end shows that $G$ minimizes all suffix counts simultaneously. If $G$ violates the failing level's strict upper bound, so does every alternative. The argument still holds when some walls are fixed in advance.

Any nonnegative nondecreasing wall price is a sum of nonnegative increments applied to suffixes. Thus $G$ minimizes the sum of the premiums $H-u_x$, including when prices tie.

### Coupling wall positions across levels

A tighter bound splits the same case according to the number of walls. If $|S|>|G|$, then $C(u,S)\ge C(u,G)+H-d$. Each surplus wall pays at least $H-d$. The remaining premium $d-u_x$ is nonnegative and nondecreasing, so its sum cannot be less than for $G$.

If $|S|=|G|$, least suffix counts imply that the $t$-th wall of $S$ lies no earlier than the $t$-th wall of $G$. The $t$-th wall at or after a given start lies at least as far right as the $t$-th wall overall. Consequently each successful level's price floor extends through **the later** of $r_t$ and the $t$-th wall of $G$. Denote the resulting column prices by $v_x$. They too are nonincreasing. A valid lower bound for the case is therefore

$$
\min\{C(u,G)+H-d,\ C(v,G)\}.
$$

Minimize this quantity across feasible cases. The [separate checker](../../benchmarks/optimization/leading/verify.py) replaces the greedy exchange algorithm with a least solution of difference constraints. If $c_x$ counts walls in the suffix starting at $x$, then $c_W=0$ and $0\le c_x-c_{x+1}\le 1$ at an eligible wall, with difference zero elsewhere. Each quota $[a,b]$ of demand $t$ gives $c_a\ge c_{b+1}+t$. Starting from zero and propagating lower bounds gives the least suffix counts. Exceeding the number of available walls in any suffix proves infeasibility. The checker extends a floor of $t$ through column $x$ whenever $c_0-c_x<t$ and the level succeeds.

**Exactness for $K=0$.** With $d=1$, the last positive start is the first ink column. In the suffix-success case the greedy sweep selects the earliest eligible wall following that column as its last wall. In the failure case it selects no wall there. Removing walls leaves disjoint active stretches. Each stretch has a common paper row by feasibility. Disclose one such row on each stretch and nothing on the inactive tail. This attains the price floor for the case. At larger budgets the SDK first tries a greedy row assignment that reuses already disclosed intervals. Equality with the bound still proves a minimum.

### Why the Gazette example costs exactly 255

In the crop above $H=55$, $W=126$, $d=3$. The first three ink samples are $(18,18)$, $(19,18)$ and $(29,22)$ in $(x,y)$ order.

* A start at 18 has no three common body paper rows through column 64. At least three walls are mandatory, the earliest available after the start being 21, 22 and 23. The basic 231-site bound rises by at least 52 if a fourth wall is used.
* If there is no wall at or beyond 29, the start there needs one common row to the right edge. This gives a lower bound of 333.
* With exactly three walls and one at or beyond 29, the third wall cannot precede 31. The floor of three paper sites therefore extends through 31. The price is at least $3+3\cdot55+3(32-3)=255$.
* Attain it with those three ink sites, walls 21, 22 and 31, and body rows 16, 24 and 25 in all remaining columns from 0 through 30.

This is the only smaller witness in the real replay below. It challenges the efficiency of the original fallback, without changing which fields it flags.

### Why a minimum can use an extra wall

Consider three rows and eleven columns, with `+` for ink and `.` for paper. Require the full body and allow one disagreement.

```text
+.......+.+
..........+
..........+
```

The start at 0 needs two walls by the last column. A start at 8 still needs one wall, which must be column 9. With just two walls, the second wall is therefore 9. Both body paper rows must be disclosed through that point. Including the two ink samples, this costs $2+2\cdot3+8\cdot2=24$ sites.

Add a third wall. Use walls 1, 2 and 9, both ink samples at 0 and 8 in the top row, both paper sites at 0, and the middle row over 3 through 8. The price falls to $2+3\cdot3+2+6=19$. The weaker price vector with the greedy pair of walls has cost 18. A surplus wall costs at least $H-d=1$, so 19 is optimal. Enforcing equal-cardinality ranks on **all** disclosures would overstate the minimum. The arithmetic method gives bounds 19–24 here and [the bounded search](../../tests/test_compact.py) closes them at 19.

## When incompatible rows require more evidence

A constructed family illustrates the possible size of a fallback. Choose disjoint row sets $A,B$ of $d$ rows each, $H\ge2d$ and $m\ge d$. The body comprises every row. From left to right place a column with exactly $A$ known paper, $m$ all-paper columns, a column with $A$ ink and $B$ paper, then $d$ all-paper columns. All unspecified sites are uncertain.

The first interval from column zero to the ink column has no common paper row. At least $d$ walls are necessary before the ink. Every other column must disclose at least $d$ paper sites. This follows from single-column starts through the ink column. After it, either the last $d$ columns are all walls or the ink start needs $d$ common paper rows to the end. Counting the ink sites too gives a minimum of $d(H+m+3)$. Select the first $d$ walls, $A$ in the initial column, $B$ on all columns after those walls, and the ink. The original fallback selected all available walls, using $H(m+d)+3d$ sites.

| Height × width | Budget | Original lower bound | Original witness | New verified minimum |
|---|---:|---:|---:|---:|
| 2 × 4 | 0 | 5 | 7 | 6 |
| 4 × 6 | 1 | 14 | 22 | 18 |
| 9 × 17 | 2 | 54 | 144 | 72 |
| 128 × 256 | 0 | 257 | 32,515 | 384 |

## Min-cost flow for a fixed wall set

Fix the designated walls. Remove their fully paid columns from the axis. Retain the required windows $[i,e_i(S))$ with nonempty compressed extent and discard any window contained in an earlier one. Its earlier quota is at least as large. The remaining compressed windows $[a_j,b_j)$ have weakly increasing endpoints and nonincreasing quotas $q_j$. Let $R_j$ be the body rows available as paper throughout the window. Set $q_{m+1}=0$ for $m$ windows.

Create timeline vertices $v_0,\ldots,v_m$. Supply $q_1$ at $v_0$, demand $q_j-q_{j+1}$ at $v_j$ and add free backward arcs from $v_j$ to $v_{j-1}$. For every $y\in R_j$ create an entry and exit joined by a unit-capacity, zero-cost arc. This arc assigns row $y$ to window $j$.

* Enter from $v_{j-1}$ for free.
* Exit to $v_j$ at cost $b_j-a_j$.
* When windows $j$ and $j+1$ overlap and both admit $y$, connect its exit at $j$ to its entry at $j+1$ at cost $a_{j+1}-a_j$.

**Flow to disclosure.** A path along one row from window $p$ to $q$ costs $b_q-a_p$ by telescoping. Every timeline cut through the row arcs of window $j$ needs net forward flow $q_j$. An integral flow therefore visits at least $q_j$ distinct rows there. Revealing the union of these rows across their windows costs no more than the flow.

**Disclosure to flow.** Group the paid nonwall sites in each row into maximal contiguous strips on the compressed axis. A strip contains a consecutive set of complete windows because both endpoints are ordered. Send a path for the row through those windows, splitting it whenever consecutive windows fail to overlap. Its charge is at most the strip length. Each row is used at most once per window. Quotas hold, so excess forward traffic across each cut can return on the free backward arcs. Removing nonnegative cycles shows that capacity $q_1$ suffices for each backward arc.

These constructions establish equality. The [solver](../../src/inkproof/_barriers.py) uses a [successive shortest paths algorithm](https://web.cs.dal.ca/~nzeh/Teaching/4113/book/mincostflow/successive_shortest_paths/algorithm.html) with integer costs. It checks nonnegative reduced costs on residual arcs and checks that the selected sites attain the flow price. The network has $O(HW)$ vertices and arcs. At most $d$ augmentations take $O(dHW\log(HW))$ graph work with a binary heap, excluding window construction and raster processing.

## Bounded search over walls

At each node $F$ is the set of fixed walls and $A$ the set still allowed. Use the same case partition with $F$ selected at the outset. For any $F\subseteq S\subseteq A$, every window ends at least as far right as for $A$. In a failing-level case extend its last start's window through the right edge as well. Treat all columns of $A$ as free walls and solve the resulting row assignment on the remaining columns. Any true solution in the case restricts to a feasible row assignment for these relaxed windows. Its cost outside $A$ is at least the flow minimum $R$.

In the earlier formula, replace the contribution of columns outside $A$ in $C(u,G)$ by $R$. Every such column still has to pay its price floor in the relaxed windows. For the equal-cardinality term $C(v,G)$ replace the same contribution by the larger of $R$ and the sum of the tighter floors outside $A$. Premiums on eligible walls and the surplus charge apply unchanged.

For upper bounds, solve the fixed-wall flow for $A$ and the greedy choices. If bounds disagree, branch on including or excluding an optional wall. Once all starts already reach their quotas among $F$, a wall beyond every forced endpoint cannot improve the solution. Each pending child inherits the parent's lower bound. On interruption an unfinished node retains its previous bound as well. The least remaining frontier bound capped by the best known price gives a global lower bound. Equality or an empty frontier closes the gap.

Worst-case search is exponential in the number of eligible walls. In addition to the requested node limit, the implementation allows at most 4,096 eligible row-window pairs per flow and 500,000 cumulative work units for search. For a flow the charge is the number of augmentations times the sum of the window count and eligible pair count. Additional charges cover the width, constraints, scanned intervals and selected row lengths. These implementation caps are deterministic. Elapsed time depends on the machine. The SDK always rechecks an improved witness against the full set of first-run rivals.

## Reproduction and limits

With a development installation, run from the repository root with assertions enabled.

```sh
python -m pytest -q tests/test_compact.py
python -m benchmarks.optimization.leading.check --cases 450 --literal 160 --all-grids
python -m benchmarks.optimization.leading.challenge --compare-milp
python -m benchmarks.optimization.leading.compare
```

* The [small oracles](../../benchmarks/optimization/leading/check.py) enumerate binary rivals directly. On 160 seeded 3 × 4 fields, all 39 feasible and 121 infeasible cases agreed. The separate exhaustive pass uses all ternary sources, including every partial disclosure, at each of two sizes. Each proposed witness is itself considered as a ternary source against every binary rival. For the full-height body, all 531,441 ternary 3 × 4 fields and all 531,441 ternary 4 × 3 fields agreed. The arithmetic witness met its bound in all 30,060 and 78,066 feasible (source, budget) combinations respectively. These tiny fields cannot demonstrate accuracy on real images.
* On another 450 seeded fields, 158 were feasible. Explicit row enumeration covered 1,744 fixed wall subsets. All 158 global optima matched, and all 632 sampled subproblem lower bounds held. The arithmetic bound strictly raised 11 original bounds and the arithmetic witness met it in 157 fields.
* A [deliberately difficult generator](../../benchmarks/optimization/leading/challenge.py) placed incompatible row sets near delayed ink. Of 350 draws, 287 were feasible. Arithmetic improved the earlier lower bound in 203 and attained its own bound in 187. Search closed 284 by 40 completed nodes. Three retries closed at 47, 74 and 113 nodes. These counts describe constructed tests only.
* In 33 of those cases the root flow bound was below the best witness reached by 40 nodes. For each of these, the optional [all-interval formulation](../../benchmarks/optimization/leading/intervals.py) makes every known ink and paper site a binary decision. For every candidate start and end it requires enough whole columns or enough common rows after paying for prior ink. It uses neither the earliest-ink reduction nor the wall search. [SciPy's mixed-integer solver](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.milp.html) returned the same objective as the completed search in all 33 cases. The test checks the rounded integer constraints and the disclosed-site witness separately. The original numerical comparison used SciPy 1.18.1. It provides a cross-check of the implementation and does not supply an independently verifiable lower-bound certificate.

The [real replay](../../benchmarks/optimization/leading/compare.py) reuses the archived cutoffs and mandatory rows. It checks the source digests, recomputes the original receipts, preserves every first-run decision and verifies each disclosure. The second Birr row uses the same fields after collapsing repeated samples. It is not an independent group.

| Archived view | Budget | Fields | Forced | Original minima checked | Arithmetic minima checked | Disclosed sites before → after |
|---|---:|---:|---:|---:|---:|---:|
| [Birr as stored](../../benchmarks/results/matched/edge.jsonl) | 2 | 406 | 151 | 151 | 151 | 19,596 → 19,596 |
| [Birr collapsed](../../benchmarks/results/matched/edge.jsonl) | 1 | 406 | 149 | 149 | 149 | 6,856 → 6,856 |
| [Gazette](../../benchmarks/results/separator/edge.jsonl) | 2 | 504 | 60 | 59 | 60 | 15,691 → 14,553 |

This is a retrospective check of disclosure size. A small sufficient sample count estimates neither recognition accuracy nor human review time. The [Birr provenance](../../benchmarks/birr-pairs/PROVENANCE.md) and [Gazette notice](../../benchmarks/gazette/NOTICE.md) document the source rights and preparation.
