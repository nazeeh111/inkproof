# Does the crop stop in the middle of the field?

PP-OCRv6 returned `7,1` with a mean glyph score of 0.99231 on the left image. There is blank paper at the right edge. Revealing 27 more columns on each side shows the final 8.

| Original aperture | Horizontal context |
|---|---|
| ![A field reading 7,1](../../benchmarks/gazette-confirm/blind/images/f069ac074d9b533d7b520eaa1b251640.png) | ![Context revealing 7,18](../../benchmarks/results/attribution/context/images/f069ac074d9b533d7b520eaa1b251640.png) |

The [boundary test](../../src/inkproof/aperture.py) asks how many stored grayscale samples would have to disagree with an explanation for a cut between columns. It receives no reading, position on the full page, digit count or neighboring labels. It can succeed even with a **white border**. It can also flag a neighboring field or a correctly recognized partial digit. A reviewer decides what the field contains.

For this case, each of four explanations costs at least ten disagreements at the right cut. A subset of **646 of 9,900 samples** suffices to keep all four explanations above a five-sample allowance, even if every other pixel may change. That subset has minimum cardinality for this question, cut, threshold pair and source. This does not prove `7,18`. In the [development set](../../benchmarks/aperture/) six of twelve warnings concerned correct literal readings.

## Try it

The two functions use only the Python standard library. This example uses Pillow for the PNG. A grayscale two-dimensional uint8 buffer also works without `width`.

```python
from pathlib import Path

from PIL import Image

from inkproof.aperture import aperture_test
from inkproof.aperture_proof import disclose_aperture

folder = Path("benchmarks/results/attribution/context/images")
with Image.open(folder / "f069ac074d9b533d7b520eaa1b251640.png") as image:
    pixels, width = image.tobytes(), image.width
inner = [27, 0, 153, 55]
report = aperture_test(pixels, inner, width=width)
print(report["edges"]["right"]["costs"])
proof = disclose_aperture(pixels, inner, "right", width=width)
print(len(proof["samples"]), proof["minimum_proved"])
```

Give the original rectangle within the expanded image using half-open integer coordinates from the upper left. The original spans the full height. For a field of height $H$, the test needs $r=\lfloor H/2\rfloor$ pixels on each side of a cut. Inspect the other side when one edge lacks context. A side without enough context returns `None`. Avoid resampling, added blank margins and automatic rotation between the views. Use the same rendered page for both.

- `inspect` means at least one side exceeds the allowance. Check the field and its neighbors before accepting any change.
- `no_signal` means both sides admit at least one tested explanation.
- `insufficient` covers inadequate contrast, small fields and missing sides when no tested side raised an alert.

All three states leave the transcription unresolved. The top-level distance is the larger available side distance, useful for ranking. Each side has its own optimization. The two bands can overlap.

## Assumptions and exact costs

The default black and white anchors are the 3rd and 80th percentiles on the original crop. For percentile $p$, sort $N$ samples and use zero-based rank $\lfloor(p(N-1)+50)/100\rfloor$. With anchors $L,U$ and $D=U-L$, abstain when $D<32$. Samples at most $L+\lfloor9D/20\rfloor$ are definite ink. Those above $L+\lfloor13D/20\rfloor$ are definite paper. The rest are independently free. To supply explicit inclusive limits use `levels=[ink_max, paper_min]`. Keep the chosen limits fixed when changing a mask or hiding pixels.

At a cut, the inspected band has $H$ rows and $2r$ columns. A disagreement is one definite ink sample assigned paper or one definite paper sample assigned ink. Every assignment of free samples costs zero. Define $g=\lceil H/6\rceil$, $s=\lceil H/20\rceil$, $t=\lceil9H/10\rceil$, $b=\lceil H/2\rceil$ and $u=\lceil H/4\rceil$. These proportions are design choices for isolated printed numbers. They were explored on the development set.

| Explanation | Exact price |
|---|---|
| A blank interval of $g$ adjacent columns touches or straddles the cut. | Count definite ink in each of the $g+1$ candidate intervals and take the minimum. |
| A possible table ruling occupies at least $t$ rows within a vertical stripe of width $s$ anywhere in the band. | Let $m$ be the greatest number of rows with a possible ink site in any stripe. The price is $\max(0,t-m)$. |
| Fewer than $b$ rows have any ink. | In each row count definite ink. Sum the smallest $H-b+1$ counts. |
| Fewer than $u$ rows have ink on both sides. | In each row take the smaller of the two definite ink counts. Sum the smallest $H-u+1$ of these values. |

For a blank interval every conflicting ink site must go. A ruling needs one added site per missing row. For the last two alternatives, rows are disjoint and the indicated sites suffice to eliminate each selected row. These arguments give matching lower bounds and constructions. A ruling may zigzag anywhere within its stripe. This deliberately accepts some digits and unrelated vertical strokes as possible rules.

Take the minimum over the four alternatives. The full receipt records a minimizing explanation, treatment of free samples, and a list of `[x, y]` coordinates to flip in the context. For a gap, sparse or unaligned explanation assign free sites to paper. For a ruling assign them to ink. The default review rule is distance greater than $K=\lfloor H/10\rfloor$. Change `allowance` to test another nonnegative integer budget. Interpret the result only for the fixed policy. Physically replicated samples count separately.

## Minimum disclosure problem

For a specified side and allowance $K$, reveal individual positions with their original grayscale values. Each hidden site becomes independent and free. A sufficient disclosure keeps the distance at least $d=K+1$. The [generator](../../src/inkproof/aperture_proof.py) and [standalone checker](../../tools/check_aperture.py) jointly test this claim.

Ink sites alone influence the gap and row tests. Paper sites alone rule out a stripe. Because definite ink and definite paper are disjoint, their costs add. Let $N=2r-s+1$ be the number of stripe starts. Set $p=H-t+d$.

### Exact number of paper samples

Every stripe must contain at least $p$ rows whose entire stripe is disclosed paper. Consider each **maximal available paper run in a row**. It admits an interval of stripe starts. We need a set of these intervals covering every start at least $p$ times. Write $M$ for the minimum number of such runs.

The exact paper cost is

$$pN+(s-1)M.$$

Each maximal disclosed paper block supporting $c>0$ starts costs $c+s-1$ samples. There are at least $pN$ supported starts counting multiplicity, and a feasible family must touch at least $M$ available runs. For attainment, visit starts from left to right. Keep active runs through their last possible start. Whenever fewer than $p$ remain, activate enough eligible new runs with the latest end positions. Disclose each chosen row from the moment of activation through the last column of its final stripe. A single row cannot supply two different runs at the same start. Exactly $p$ rows are active at every start.

The checker obtains a lower bound on $M$ independently. For an increasing list of stripe starts, charge $p$ per listed start and subtract the number of available runs spanning each pair of consecutive listed starts. Each selected available run can contribute at most one net unit. It covers a consecutive subsequence, and covering $k$ listed starts incurs $k-1$ subtractions. Subtracting unselected runs as well only weakens the bound. Maximize over lists by dynamic programming. If $C(i,j)$ counts rows entirely paper from column $i$ through $j+s-1$, the best list ending at $j$ has value

$$F(j)=p+\max\left(\{0\}\cup\{F(i)-C(i,j):i<j\}\right).$$

To see equality with the greedy construction, take its last activation start $j$. Let $i$ be the latest earlier start at which the algorithm activated a run ending before $j$. If there was none, all chosen runs still cover $j$, giving exactly $p$ runs. Otherwise, every available run spanning $i$ and $j$ was active at $i$. An unchosen such run would have outranked the shorter one activated there. All activations after $i$ are still active at $j$, so exactly $p-C(i,j)$ additional runs were selected after $i$. Inductively the displayed recursion bounds the activation count from below. The greedy count, the maximum list bound and $M$ coincide.

### A lower bound for ink

For nonnegative integer row counts $z_1,\ldots,z_H$, the sum of the smallest $H-v+1$ counts equals

$$\max_{c\ge0}\left(\sum_i\min(z_i,c)-(v-1)c\right).$$

Indeed, the largest $v-1$ counts contribute at most the subtracted term. Set $c$ to the largest remaining count to reach equality. To test whether this sum is at least $d$, only caps $1,\ldots,d$ are needed. A larger maximizing cap entails at least $v$ counts at or above $d$, making $d$ itself sufficient.

With the full available ink counts, find the feasible caps for all rows ($v=b$) and for the smaller half counts ($v=u$). For any disclosure giving a warning, its feasible caps also work on the full band. For each feasible total-row cap $c$ put $A=d+(b-1)c$. Let $e$ be the smallest feasible cap for the half counts and put $B=d+(u-1)e$. Any successful disclosure has at least $B$ pairs of ink sites in shared rows, one site on each side. This remains true when that disclosure needs a larger half-count cap.

Let $V$ count rows with available definite ink in both halves. In each of the two extreme gaps (the $g$ columns immediately to one side of the cut), count how many distinct rows contain definite ink. If the smaller count is $J$, put $\delta=\max(0,d-J)$. The number $I$ of disclosed ink sites satisfies the following bounds for some feasible $c$.

- $I\ge A$ and $I\ge 2B$ by the two quotas.
- $I\ge A+2B-cV$. The two quota charges together can exceed the price paid by at most $c$ in each shared row. Every other row pays only toward the first quota.
- $I\ge\lceil A/c\rceil+B+\delta$. Each occupied row pays one site, plus its smaller half count, plus any excess of the larger half count over one. The first charge must occur in at least $\lceil A/c\rceil$ rows. The second contributes at least $B$. In the extreme gap with $J$ rows available we need $d$ ink sites. At least $\delta$ of these repeat a row on the same side, contributing to the third charge.

Take the maximum of these bounds for each $c$, then the minimum over feasible $c$. Separately construct a sufficient witness by first reserving ink for the gap test. Choose $d$ sites on each side, trying distinct rows before allowing duplicates, each time preferring the nearest sites to the cut. Match the two lists in opposite distance order. Count the adjacent columns as distance one.

Every candidate gap intersects at least one member of each pair if the paired distances sum to at most $g+1$. Conversely, if the ordered nearest lists fail this condition, write $L_i$ for the $i$-th smallest distance on the left. A gap with $\min(g,L_i-1)$ left columns then contains at most $i-1$ left sites and $d-i$ right sites, contradicting feasibility. Both lists exist because the two extreme gaps each require $d$ sites. Finish the paired-row quota, then the total-row quota, and discard redundant sites while preserving the chosen quotas and all gaps.

The ink construction can leave a gap between its cost and the lower bound. In a [small eight-row fixture](../../tests/test_aperture_proof.py) the lower bound is 33 and the witness uses 34 sites. Exhaustive testing rules out every nine-ink-site choice alongside the required 24 paper samples. Although 34 is optimal there, the general solver correctly withholds the minimum claim. Every returned witness is replayed after hiding the other pixels. `minimum_proved` is true only when the total achieved price equals the lower bound on the original source. No assumption that this happens universally is needed.

### Example and independent checks

For `7,1` the 55-row context has a right band 54 columns wide. The four full costs are 10, 10, 104 and 104. Under the default allowance of five, the stripe test needs 11 full-paper rows per stripe. It costs $11\times52+2\times11=594$ paper sites. At cap one the row quotas need 33 occupied rows and 19 pairs, or 52 ink sites. A total-row cap of two or more already requires at least 60 sites. The generated 646-sample witness has costs 6, 6, 6 and 6. Supplying the full grayscale source lets the checker validate minimality and sample identity. Without it, the checker verifies sufficiency under the supplied assumptions and withholds the minimum claim.

[Bitmap tests](../../tests/test_aperture.py) enumerate all binary completions of ternary rasters for three small policies. [Disclosure tests](../../tests/test_aperture_proof.py) use deletion of individual revelations to check exact minimum prices on four small families, covering 129 forced disclosures among 20,412 ternary cases. See the [replay instructions](../../benchmarks/aperture/) to verify the two real missing-digit examples and all other alerts. Any scan excerpt or disclosed pixels may contain sensitive information. This operation provides no privacy guarantee.
