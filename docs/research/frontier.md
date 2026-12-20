# Sparse exact search for prescribed alternating evidence

[Overview](disclosure.md) · [Solver](../../src/inkproof/frontier.py) · [Independent checks](../../benchmarks/optimization/ordered/)

This note uses only the frozen geometry of a single crop. **A fitted pixel model and a sparse certificate answer different questions.** Here a completion may assign any hidden sample and pay at most K disagreements on the samples disclosed. The goal is to force a subsequence of columns described by an alternating role word. There are two ink roles. T requires an ink site outside a fixed vertical point band. A requires any ink. Every intervening P requires a completely blank column. A T observation can serve either ink role. No polarity can serve an adjacent role.

The algorithm uses a finite-state recurrence. The speedups are a computable lower bound, a matching fast construction for many instances, and an exact search over surviving states. The bounds need not coincide. Worst-case search can still be exponential as both pattern length and error budget vary.

## Events and role-disjoint copies

Write d = K+1. For each column, emit one unit event per observed ink sample, type T or A. Charge one observation per event. A full column of certain paper emits one P event with cost H, the height. Partial paper never helps. A candidate completion wishing to avoid A in this column must destroy all observed ink. Avoiding T costs only the observed T count. Avoiding a P can always be done for free with one unobserved pixel, or for one disagreement on a fully disclosed paper column. These costs can be attained separately.

Let x_i be the minimum number of disagreements needed to avoid the first i roles in the events disclosed so far, truncated at d. Set x_0=d and initially x_i=0 for i>0. For a column with cost c_i of failing role i,

    new x_i = min(x_{i-1}, x_i + c_i).

Indeed if the preceding image contains the first i−1 roles and lacks i, the final column must fail role i. Alternatively the preceding image may already lack i−1. Both choices are sufficient. Minima exist because only binary completions matter. Splitting one column into unit events gives exactly the same result. All nonzero costs are for the same polarity and the preceding role has opposite polarity. The same argument applies across consecutive columns of the same polarity, including neutral intervening columns.

Take one unit event at a time. Incrementing x_i from h−1 to h records a token for cell (i,h). A recorded cell can only occur after (i−1,h) and (i,h−1) when these exist. The h-th records across all roles form an ordered copy. Each role uses distinct events across copies. Different roles can reuse an event. Thus final x_m=d supplies d role-disjoint copies of m roles.

Conversely, for any d such copies, sort their event indices separately for each role. The h-th index in one role strictly precedes the h-th in the next role, since the h earliest occurrences of the latter had h different predecessors in the former. Within a role the indices are strictly increasing. Induction on these ordered cells gives x_i≥h by the time (i,h) has arrived. Hence d copies suffice. This proof works with the wildcard acceptance T→A and the original pixel semantics even when multiple events correspond to one column.

For literal words this is the role-disjoint characterization of Ron and Rosin, summarized by [Cohen Sidon and Ron, Section 1.2](https://doi.org/10.1007/s00453-024-01233-4). The additional optimization in InkProof seeks a **minimum price union** of witnesses, including the costs of fully disclosed paper columns. No priority claim is required.

## Exact polynomial-size mixed-integer formulation

For event t let z_t be a binary decision to disclose it, let c_t be its price and let a_{ti} indicate acceptance in role i. Minimize the sum of c_t z_t. Use continuous variables X_{ti} in [0,d] with X_{t0}=d, X_{0i}=0 for positive i, and X_{Nm}=d. Impose

    X_{ti} ≤ X_{t−1,i−1},
    X_{ti} ≤ X_{t−1,i} + a_{ti} z_t.

For fixed z the recurrence computes the pointwise largest feasible profile by induction. Its entries are integral. Thus this is exact with N binary variables and O(Nm) further variables and inequalities. The linear relaxation can be strictly optimistic. For A P A under d=3 on AAPP AAPP AA (spaces for grouping), the unweighted integer minimum is five ink and three paper events. With z=3/4 on all ten events the profile reaches 3, for a cost of 4.5 ink plus three paper. This formulation does not establish polynomial running time.

## Exact joint quotas for every alternating binary subpattern

Project ink to one type, written +. Paper is −. The labels can also be interchanged. For a target starting and ending with +, use the run-count theorem in InkProof's `docs/research/runs.md`. If the target is even, starting + and ending −, the following boundary variant is useful.

Let the target be (+−) repeated r times. Set b=r−1. Write c(Y) for the disagreement cost with a proposed sign string Y on all available events. Let j(Y) count adjacent transitions from + to −. Exactly j(Y) is the maximum number of alternating pairs that can be matched. Assume no Y with j(Y)≤b has cost below d. Put

    s = max_{Y: j(Y)>b} ceil((d−c(Y))/(j(Y)−b)).

Then s lies in [1,d]. The minimum numbers of positive and negative observations are both d+b s, attained simultaneously.

For the lower bound, choose a maximizing Y. Consider any successful subset E and write c_E for disagreement cost on it alone. Delete the j−b cheapest positive runs immediately before a transition, measuring the signed cost change in c_E. The resulting sign string has b transitions. Since c_E(Y)+(j−b)(s−1)<d, the last of these deletions costs at least s, hence so does every remaining deletion. Remove the trailing positive run if present. There are still b transitions and cost at least d regardless of the sign of that extra change. Now deleting the remaining b positive runs takes us to the all-negative sign word at cost at least d+b s. This is the positive quota. Flip the j−b cheapest negative runs immediately after transitions, then any initial negative prefix, for the symmetric negative quota. This argument also covers b=0.

For the construction, append a fictitious negative block of size d to the left and a positive block of size d to the right. Coalesce equal signs. In increasing integer capacities t from 1 to d, maintain the sign pattern Y of the current blocks and its cost c. Begin with cost zero. The first and last blocks contain the sentinels and never need to flip.

* Stop unsuccessfully if j≤b. The current c<d then gives a counterexample.
* Stop successfully when c+(j−b)t≥d.
* Otherwise merge any nonsentinel block of size t with its two neighbors by adding signed weights. This flips only the middle block, increases c by t and decreases j by one. Repeat at t until no such block remains or j=b, then increase t.

All block magnitudes at a new level t are at least t. Merging sizes u,t,v has magnitude u+v−t≥max(u,v). The sentinels therefore remain at their respective ends with magnitudes at least d. Merges preserve c+(j−b)t. At success we obtain c+(j−b)(t−1)<d≤c+(j−b)t.

Scan the original sequence with an integer balance in [0,t], starting at zero. At + increase if possible. At − decrease if possible. Every preceding merge of magnitude h≤t removed exactly h increases and h decreases without changing outgoing balance, for any incoming balance. For +u,−h,+v the total increases are h+min(t−balance,u+v−h), with h decreases. For −u,+h,−v swap increases with decreases and replace the initial balance by t−balance. With all remaining block magnitudes at least t, each of the j transitions restores exactly t units. The original scan therefore made c+jt≥d+b t decreases. Neither sentinel contributes any decreases.

Retain the first d+b t increases and the first d+b t decreases. The selected balance stays in [0,t] and ends at zero. Indeed every retained decrease is preceded by at least as many retained increases, and stopping increases early cannot enlarge an intermediate balance. Compare any Y to all negative signs. Each positive run ending before a − can save at most t disagreements, by the balance bound. A trailing positive suffix can save at most zero, since the final balance is zero. Thus c_E(Y)≥d+(b−j(Y))t. This proves sufficiency and bounds every ceiling in the formula for s by t. The stopping witness gives equality. All steps have the same linear implementation by signed blocks and integer buckets as in the odd case.

Consequently for either parity the minimum number of events of a given sign that occurs u≥1 times in the alternating target is d+(u−1)s. A sign omitted by the target has minimum zero. A simpler O(Nd) computation tries capacities from 1 to d. In a forward scan starting with the target's first sign, check the number of increases for an odd length, or decreases for an even length. For target maximum sign count v, require at least d+(v−1)s of these. The first capacity satisfying this criterion is optimal. The scan may instead reverse both pattern and sequence.

## A cheap exact route for the typed problem

Let the typed word have n+1 ink roles with first and last roles ink, separated by n papers. Ignore the distinction between A and T to compute the untyped optimum. For every feasible typed disclosure this gives lower bounds N = d+n s ink events and B = N−s paper events. Also drop all wildcard A roles, retaining the T roles and one P between consecutive T roles. Keep a P at either boundary whenever available. This second projection uses only T and P events and may strengthen either lower bound. Copies remain role-disjoint because the projection selects the same named roles in each copy. Take the maximum of the two lower bounds separately for ink and paper.

One upper bound comes from all the increments of the capped profile. Another comes from reversing both word and source. Either is optimal if its price meets the combined lower bound. In particular, if the untyped optimum has s=d, then every feasible typed instance has exactly d(n+1) disclosed ink events and dn disclosed paper events at optimum. A union of d copies cannot contain more.

The following canonical construction often closes the remaining gap. Try its untyped capacity s. List the selected ink events as I_h and paper events as B_h in increasing source order, starting with index 1. Require

    I_h < B_h < I_{h+s}  for h=1,…,N−s.

For the zero-based ink role i, the d copies take I_{k+is}, k=1,…,d and, if i<n, B_{k+is}. Flag an ink index for T whenever it falls in any interval [1+is,d+is] belonging to a T role. Overlaps are allowed. Scan left to right with balance #ink−#paper. Accept each qualifying ink while the balance is below s and the ink quota remains, and each paper while the balance is positive and the paper quota remains. Within adjacent ink events assign flexible roles A-only observations first, saving T observations for the mandatory T indices. Ink events may be reordered within their block because no two ink roles within a copy can share the same block. Construct the tall flags in linear time using interval differences.

This scan is complete **within that canonical schedule**. I_h requires I_{h−1} and B_{h−s} where defined. B_h requires B_{h−1} and I_h. All requirements precede the event being scheduled, and the two kinds of events are disjoint. Induction in a feasible schedule's order proves the greedy scan places each event no later. One must allow the exchange of indistinguishable ink ordering inside a polarity block when arranging the copies. The schedule is only sufficient for the unrestricted optimum. A failure requires further search.

## Exact frontier with a backward test

For a split U,V and nonempty pattern w of length m, write δ(U,w) for minimum disagreements to avoid w on the disclosed part U. Then

    δ(UV,w) = min_{i=1,…,m} δ(U,w[1:i]) + δ(V,w[i:m]),

using **inclusive** indices. In any avoiding completion let i−1 be the longest prefix of w contained in U. The suffix cannot match roles i through m. Conversely avoiding those two overlapping subpatterns prevents a complete match for every split of the matched roles between U and V. The two parts carry independent disagreement costs. The identity remains valid after clipping sums and terms at d.

Precompute suffix profiles on the **whole available** tail, processing events backward. At a block boundary, a capped prefix state x is extendible exactly if x_i ≥ d−δ(V,w[i:m]) for every i. Each block of one polarity can be reduced to d tokens with all eligible T first. An optimal use of q tokens in such a block uses the q strongest available. A stronger ink token has both uses and costs the same. A full block and its reverse thus both admit exactly the same substitutions for block choices.

For each surviving profile, derive a lower bound on q from the slack to this test. No role can gain more than q. An upper bound is the largest increment of any role under the full block. Larger choices cannot help. For each viable q keep the cheapest trace arriving at its new capped profile. This is an exact acyclic shortest-path computation.

A further admissible bound uses the ordered cells (i,k). Any role i with x_i<d still requires d−x_i different events. All those positions occur no later than cell (i,d), which strictly precedes (j,d) for every subsequent role j. Hence the undisclosed part needs at least d−x_i plus the number of later roles of the same polarity in events of that polarity. Maximize separately for ink and paper and sum with their prices. For any successful extension, the earliest rank placements from profile increments justify the bound. No claim is made that these events occupy different physical columns when they are ink tokens.

With N input events and G blocks, the code uses O(N + G × (m+d)) preparation plus ordering chosen indices, and O(m × transitions) for profile updates. It also stores and recovers witness traces. If F is the maximum number of surviving profiles the transition count is at most blocks × (d+1) × F. Worst-case F may still be binomial(m+d,d). An explicit work limit throws a resource error. This is never evidence against a mark. The Python implementation is intended to complement the existing vectorized solver, especially for instances where the binomial bound prevents allocating the latter. For large d, a preliminary call to the linear untyped solver can exclude some impossible cases before this search.

## Four attempts to break the argument

Take height 3 and d=2. Each letter in the input represents one available token. Positions below are zero-based.

| Input | Target | Untyped lower bound | With T projection | Best initial greedy cost | Exact |
| --- | --- | ---: | ---: | ---: | ---: |
| TTPAPTPT | TPAPA | 13 | 13 | 14 | 14 |
| TTPTPTPTT | TPAPA | 13 | 13 | 14 | 13 |
| TTPPTTPAPT | APTPA | 13 | 16 | 18 | 18 |
| TTPPAPTPTT | TPAPA | 13 | 13 | 15 | 14 |

In the first row both initial T events are necessary. A T at position 5 or 7 cannot start a copy with four remaining roles. Two copies require at least two distinct middle A events and distinct last A events. The earliest first and last of these middle and terminal demands force at least three further ink events. All three barriers are necessary since the untyped bound also requires three. The copies (0,2,3,4,5) and (1,4,5,6,7) attain the bound of 14. An untyped argument alone would miss one ink site.

In the second row the canonical schedule attains 13 by disclosing (0,2,3,4,5,6,7). In the third the projected pattern P T P already needs four paper tokens. In the fourth the sparse solver discloses (0,1,2,4,5,6,7,8), reducing it to the first row. Extra barriers ahead of the only short mark and extra ink at the end do not remove the need for five separate ink events. The example separates the exact search from both the relaxed and greedy answers.

## Reproduction

Use a development checkout with InkProof installed and assertions enabled. Run these commands from its root. The first compares event optimizers. The second uses the synthetic relay demo. The last two tests are raster stress cases.

```sh
python -B benchmarks/optimization/ordered/check.py --length 8 --random 200
python -B benchmarks/optimization/ordered/check_demo.py
python -m pytest -q tests/test_evidence.py -k long_pattern
```

The independent subword oracle tries deleting each token, caching the best result for every shorter string. It computes the minimum number of deletions needed to lose a copy or zero when no copy exists. This equals the prefix disagreement recurrence since deleting an event stops it from serving the next needed role. A disagreement can always substitute a token failing that role. For the pixel semantics the same-polarity argument handles the events sharing a column. This oracle tests events and complements InkProof's separate raster enumeration.

The checks cover all binary words through length 10 on nine designated alternating patterns and all ternary words through length 8 on five designated typed patterns. Across the indicated combinations they verify 33,193 binary quota optima, 34,371 support minima, and 22,092 first infeasible requests. These checks overlap. Of the 34,371 support minima, the initial greedy witness matched a lower bound in 33,716 cases, the canonical construction in a further 303, and search handled the remaining 352. Another 200 seeded cases use the full unpruned prefix DP. These are solver tests, with no statistical interpretation for document populations.

On 22 crops in the synthetic relay demo, 222 slot and budget queries matched the vectorized solver exactly in minimum value or infeasibility. There were 44 forced patterns and 178 infeasible. The selected sites can differ under ties. Two constructed 20-digit patterns with d=9 would have 2,505,433,700 possible vectorized states. With height 23 and 410 or 790 events, the new solver returns 4,329 and 673 observations, respectively, before frontier search. These are constructed solver stress tests. The [23-row stress tests](../../tests/test_evidence.py) compare the sparse answer with the separate run-count bound and the standalone checker.

## Interpretation

Sufficient reasons for a classifier are a related established idea, including [Darwiche and Ji's treatment](https://arxiv.org/abs/2203.10451). This problem asks for the fewest disclosed pixels under a specified adversarial tolerance and a particular ordered grammar. A subset that cannot be improved by deleting a single site still need not have the smallest cardinality. A guarantee within this model does not prove the model fits the document. A stray rule or split digit can satisfy the order constraint. Source provenance, digit count, segmentation assumptions and geometric compatibility require separate checks.
