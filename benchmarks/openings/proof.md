# A minimum disclosure for fixed enclosure

## Establish the seeds

The [saved comparison](../../examples/wells/comparison.json) fits an 8 and a 3 to the same crop, x = 1772–1787 and y = 1620–1644 inclusive. The [opening record](../../src/inkproof/demo/opening.json) also carries both glyphs in the seven [packaged faces](../../docs/fonts.md). Some are relatives. The bank is a finite set of hypotheses.

The [generator](../../src/inkproof/opening.py) scales ink from 0 for paper to 255 for dark. Use the nominal stamp, four cardinal half-pixel translations and a separable [49,158,49]/256 blur. Shifts round ties to even. The blur rounds half up after both passes. Space beyond the stamp has zero ink. These are 48 discrete views per digit.

At integer threshold t, a pixel is paper if its ink is strictly below t. Paper uses four-neighbor connectivity. An exit reaches any crop edge. The escape value of a point is the minimum, over exit paths, of the maximum ink on the path. The [independent checker](../../tools/check_opening.py) computes it from the boundary inwards.

A seed must be paper in every 8 at 115, have no exit in any 8 at 140, and have an exit in every 3 at 115. Monotonicity covers every intermediate threshold. The resulting 39 sites retain the two relations from 115 through 147. At the wider 102–153 band no common seed survives. The blurred Tinos 8 loses closure.

## Six exits and one narrow repair

Use observed paper at ink ≤ 63. This particular scan is binary, so any source cutoff from 0 to 254 has the same effect. Six disjoint source paths from protected seeds reach the left edge. Any repair preserving the seeds as paper must darken a different nonseed pixel on each path. The matching six-pixel cut disconnects them all. This counts binary separation edits at fixed calibration and registration. It says nothing about the cost to refit or change the verifier’s verdict.

The first path stays at y ≤ 1628 and the sixth at y ≥ 1635. Any single axis-aligned rectangle meeting both must span at least eight rows. At x = 1776, darken rows 1628–1630 and 1633–1635. The middle two pixels already contain ink. The [constructor](evidence.py) finds this alternative cut and the checker verifies it. Thus area eight and minimum square side eight are both attained.

Three disjoint exits remain when every step must also be paper in every 3. Each of these selected routes has a single point dark in every 8.

| Crossing x, y | Least 8 ink there | Greatest 3 ink anywhere on route |
| --- | ---: | ---: |
| 1774, 1628 | 218 | 34 |
| 1775, 1629 | 199 | 93 |
| 1774, 1635 | 157 | 8 |

The three local contrasts hold at thresholds 94–157 even under pointwise convex mixtures of the supplied views. That argument gives no guarantee of full enclosure after blending.

## Why 45 samples suffice

The target condition alone requires the 39 fixed sites to be white and disconnected from the exterior. The [sparse record](disclosure.json) gives six routes whose nonseed vertices are disjoint. Only the 45 nonseed luminances are disclosed, all white. If a hidden seed is dark, a compliant completion must first make it white. Keeping every disclosed point along a route would then connect the seed to the boundary. At least six disclosed samples must change, regardless of the other 355 source pixels.

This counts luminance positions, with templates, scale, coordinates and seeds fixed. The digest binds the original during replay and does not restrict hypothetical hidden values. No privacy protection follows from hiding the rest of the crop.

## Why 44 cannot suffice

Any proposed disclosure may use only actual source values. All seeds here are white. Leave observed nonseed ink dark, set every hidden nonseed to ink and set all seeds to paper. If five edits separate this completion, that disclosure cannot force six.

Otherwise six disjoint routes after their starts must be available using only disclosed nonseed paper. To see this, split each available pixel into input and output joined by a unit-capacity arc. Connect neighbors, the source to neighbors of seeds, and boundary outputs to the sink with larger capacities. Integral max-flow/min-cut gives the paths. A path may start at its last seed, and seeds may be reused.

Charge one per nonseed step and add these tolls.

| Site | Toll |
| --- | ---: |
| (1776, 1628) | 2 |
| (1777, 1629) | 1 |
| (1778, 1629) | 1 |
| (1778, 1634) | 2 |
| (1777, 1635) | 3 |

The [standalone checker](check_disclosure.py) applies Dijkstra’s algorithm to the full original crop at 140, including every path usable anywhere in the threshold band. Every path costs at least nine. No toll can be used twice among the disjoint nonseed vertices. The minimum number of disclosed samples is therefore at least **6 × 9 − 9 = 45**. The supplied paths attain it. Checking this optimality claim needs the full source, which could otherwise contain an unseen shortcut.

At equality, every route costs exactly nine and every toll is used. The final two sites already cost nine taking their own unit, their toll and the shortest remaining distance to the boundary. Each must be a first paid step. Both have the same sole neighboring seed, (1778, 1635). With distinct starts the cost must therefore rise to at least 46. The original six routes attain 46 nonseed samples.

| Required changes | 1 | 2 | 3 | 4 | 5 | 6 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Minimum disclosure | 6 | 13 | 20 | 27 | 36 | 45 |

The constructor uses successive shortest augmenting paths with a unit cost per editable vertex. Residual shortest-path potentials provide the nonnegative tolls. The checker needs no optimization library. [Tests](test_openings.py) compare the result with exhaustive disclosure and repair searches on 35 small grids for demands one through three.

## Scope

Cavity analysis has a long history in [character recognition](https://patents.google.com/patent/US4066998A/en). See also [related work on image comparisons](../../docs/research/prior-art.md). The graph arguments use standard flow and shortest-path methods. The claim here is a reproducible optimum for a specific geometric question, without a claim of priority or an automatic reading of the page.
