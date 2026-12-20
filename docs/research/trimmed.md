# Trimmed midpoint comparator

This post hoc comparator checks whether a chosen vertical-placement heuristic
gives the same answer throughout a specified set of perturbations. It makes
no claim of superior accuracy. Choose the trim rule before evaluation and
report each rule separately.

```python
from inkproof.trimmed import trimmed_position

receipt = trimmed_position(gray, base, operand, trim="budget", levels=(80, 176), budget=2)
print(receipt["position"] or receipt["reason"])
```

Use a 2D uint8 plane, upright y increasing downward and half-open
`[left, top, right, bottom]` boxes. The base A is left of operand B.
Each aperture holds at most 32,768 samples and the pair spans at most
512 rows. Ink means gray at most a single common integer cutoff in the
inclusive range. Change up to K binary labels in total across both boxes,
with K from 0 to 4.

For each mark sort its **edited** m ink samples by y, retaining duplicates.
Drop t at each end. The rules `raw`, `budget` and `2pct` use t = 0, K and
⌊m / 50⌋ respectively. The budget rule uses K even when fewer edits occurred.
If any scenario has m ≤ 2t, the result is `insufficient_ink` with a literal
counterexample. Checking the minimum attainable count suffices. It occurs
at the lowest cutoff after spending as many erasures as possible on that
mark. For `2pct`, every positive count retains ink.

## Why the bounds are sharp

Let l and u be the smallest and largest retained y. Write C = (l + u) / 2
and H = u − l + 1. Define two integer margins

```text
minus = 50(C_A − C_B) − 9H_A = 34l_A + 16u_A − 25(l_B + u_B) − 9
plus  = 50(C_A − C_B) + 9H_A = 16l_A + 34u_A − 25(l_B + u_B) + 9
```

For a fixed threshold and fixed numbers of erasures and insertions per
mark, m and t are fixed. Let I and P count ink and paper through a given
row, and let N and R be their totals. Erasing the earliest d ink samples
and inserting the latest a paper samples leaves
`max(I − d, 0) + max(P − (R − a), 0)` ink samples through that row. This
is the least possible at **every** row simultaneously, so both retained
endpoints are maximized. Reversing the choices gives the greatest prefix
`min(I, N − d) + min(P, a)` and minimizes both endpoints.

Both margins increase with either A endpoint and decrease with either B
endpoint. Opposite extremes on the two marks thus attain each bound.
Enumerate every feasible allocation of the four counts with sum at most K
(at most 70 allocations), including doing nothing. The lowest cutoff and
each observed intensity above it through the upper cutoff exhaust all
distinct pairs of binary masks. Each endpoint of each reported margin
has its own attaining cutoff and image-coordinate `[x, y]` edits.

The decision is `super` if min(minus) ≥ 0, `sub` if max(plus) ≤ 0, or
`baseline` if max(minus) < 0 < min(plus). All other defined cases give
`position_varies`. Both abstentions return `position=None`. At a single
cutoff with `trim="raw"` and K = 0 this is the ordinary ink-bounds center
test at ±0.18 times the inclusive base height, with equality assigned to
the script classes.

## Replay and scope

Save the default detailed receipt as JSON and run
`python -I -S tools/verify_trimmed.py receipt.json`. The standard-library
checker replays the literal edits, scans all cutoffs and uses sorted row
lists to recompute extrema. For a compact receipt (`detail=False`) pass
`verify_trimmed(receipt, crops=(a_bytes, b_bytes))` from
`tools.verify_trimmed` with the original row-major grayscale crop bytes.
The same argument can pin a detailed receipt to an independent copy.

The receipt checks stability conditional on those crops, coordinates,
axis and perturbations. It cannot establish page provenance, box selection,
glyph identity or mathematical meaning. Rotation, different thresholds
per mark and movement of either aperture lie outside this model.
