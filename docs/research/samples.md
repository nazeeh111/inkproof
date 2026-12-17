# How many source samples would have to change?

Magnification can make a few source values look like dozens of observations. In the [1873 table](../../examples/birr/) **every** tile of two columns by two rows contains four identical luminances. A model that lets these copies change separately needs at least four edits to overturn the point. If the four copies move together, one change to white suffices. Constrain the replacement to the estimated paper color and the minimum is two.

[Try the intervention](https://nazeeh111.github.io/inkproof/birr.html#challenge) · [SDK](../../src/inkproof/samples.py) · [Independent checker](../../tools/check_samples.py) · [Brute-force tests](../../tests/test_samples.py)

## What the numbers cover

The template pair, alignment bank, paper shade, proposed characters and crop are fixed. A variable is one tile in the **source image**. It may change at most once and to just one common luminance within an allowed interval. The mixture is shared across both competing renderings. The question is how few variables could be changed to bring the current preference to a tie or loss **at any one blend**. This differs from finding a single change that works at every blend.

Use `inkproof samples REPORT.json ID`. An original supplied by `--source` also checks the file digest. The whole page determines the largest exact repetition starting at the upper left. For either axis take the greatest common divisor of its length and every position at which adjacent lines differ anywhere. Any allowed tile width or height must divide those numbers. Conversely, all other positions inside that grid agree. A constant axis carries no information and defaults to one. Use `--pixels` to disengage ties and `--limits LOW HIGH` to restrict fills. Setting both limits to the same value allows erasures to one color.

This procedure can detect an exact nearest-neighbor expansion. It does not infer the physical scanner's resolution or statistical independence. JPEG artifacts or a single crop offset can hide replication. A repeated pattern could be genuine artwork. Treat each grid as an explicit model assumption. Without a supplied page the SDK checks only the witness crop and defaults to one variable per stored pixel.

## A certificate for a continuum

Let $A_i,B_i$ be the same six paired byte rasters as in the [window proof](window.md). Let $x$ denote the source pixel plane and $s$ the sign of the nonzero nominal gap. For weights $\lambda$ on the simplex, the signed gap is

$$
D(x,\lambda)=s\left(\|x-\sum_i\lambda_i A_i\|_2^2-\|x-\sum_i\lambda_i B_i\|_2^2\right)=\lambda^\top Q(x)\lambda .
$$

The symmetric coefficient $Q_{ij}$ is the sum over pixels of

$$
s\{A_i A_j - B_i B_j + x(B_i+B_j-A_i-A_j)\}.
$$

All terms in $x^2$ cancel. In particular the slope for a single grid tile is the sum of the signed slopes at all pixel positions it covers inside the frame. **Sum first.** Maximizing damage separately at each displayed copy might prescribe different values for the same sample.

For each coefficient and tile $g$ with slope $a_g$, value $x_g$, and allowed replacement interval $[\ell,u]$, its largest possible decrease is

$$
c_g=\max\{0,\ a_g(x_g-\ell),\ a_g(x_g-u)\}.
$$

Zero corresponds to leaving it alone. Subtracting the sum of the largest $k$ capacities from each coefficient gives a matrix $M_k$. Every entry is sharp by itself, since different tiles may be filled independently. The entries can require incompatible edits. But for every legal edit set and nonnegative $\lambda$,

$$
D(x',\lambda)\ \geq\ \lambda^\top M_k \lambda.
$$

Consequently strict copositivity of $M_k$ certifies survival under **all** changes of at most $k$ samples. A negative entry by itself is inconclusive.

### Exact sign test

On the compact simplex take a minimum with smallest support $S$. It is stationary in the relative interior of this face. Solve

$$
M_{SS}v=t\mathbf{1},\qquad\mathbf{1}^\top v=1 .
$$

If the bordered system is singular, a nonzero null direction $(d,h)$ satisfies $M_{SS}d=h\mathbf{1}$ and $\mathbf{1}^\top d=0$. Multiplication by $v^\top$ gives $h=0$ by symmetry and stationarity. The value is constant along this tangent line. Moving to its boundary produces a minimizer on a smaller face, contradicting the choice of support. A minimum therefore occurs among nonsingular systems with strictly positive solutions on their face.

Visit at most 63 nonempty faces for six views using exact rational arithmetic. A feasible $t\leq0$ defeats the lower certificate. Since entries can only decrease as $k$ increases, binary search locates the last certified budget. When all diagonal entries are positive and all other entries nonnegative, the result is immediate.

### An attainable upper bound

Each pure view permits the same capacity sort applied to its actual signed gap. For a nonpositive face witness we also try those rational weights against the **original** joint loss, using the slope of the blend. Save a concrete edit list whenever it suffices. Integer weights encode the blend and their squared sum-of-weights denominator is shared by both signed loss numerators. The certificate stores the integers as decimal strings to avoid JavaScript rounding.

**Exact** means the lower and upper bounds coincide. A gap between them means the minimum remains unresolved. A lower bound of zero is vacuous. A zero-edit witness means a blend already ties or loses. A missing upper bound means no attack was supplied. When the lower bound exceeds the number of tiles even replacing every tile in the specified range is insufficient.

## Check the assumptions

~~~python
from inkproof.archive import archive_demo
from inkproof.samples import sample_bounds

r = archive_demo(birr=True)
field = next(f for f in r.findings if f["ids"] == [r["example"]["target"]])
comparison = field["evidence"]["comparison"]
proof = sample_bounds(comparison, repeat=(2, 2), limits=(216, 216))
print(proof["lower"], proof["upper"])
~~~

The [separate checker](../../tools/check_samples.py) uses ordinary Python, the byte filters from the independent window checker and no SDK code. It reconstructs the signed loss, per-tile capacities and copositivity check, and evaluates the proposed edit list. An optional external witness binds the pair. The [adversarial tests](../../tests/test_samples_external.py) include a blend tying despite all six pure preferences, a minimizer in the interior of a six-dimensional orthant, and a clipped tile with slopes of opposite signs. These are finite verifications of the implementation. The certificate provides neither statistical confidence nor factual or textual truth. A valid proof can favor a [wrong digit](../../examples/wells/).
