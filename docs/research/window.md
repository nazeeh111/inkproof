# How much of a scan can a reviewer hide?

In [the relay example](../../benchmarks/extractors/README.md), consider the two fixed images that InkProof proposes for **147** and **.147**. Imagine covering part of the source with opaque paper. Can an adversary fill the hidden pixels to make the other reading win?

The [original 9-by-9 comparison](../../examples/relay/witness.json) contains 81 luminances. Revealing only the **three columns and five rows** at x = 739…741 and y = 490…494 is enough. The source may take any values in the rest of the comparison. With these two templates the decimal still wins, even if we blend six different registrations in any shared proportions. No smaller rectangle works for this instance. See the [15-pixel certificate](../../examples/relay/window.json) and [test plan](window-plan.md).

The certificate concerns a comparison the model has already chosen. It uses the proposed renders, which carry information from the fitting process. A real dot could be damage. This argument cannot prove that a decimal was intended, that the source is authentic, that hidden text stays private, or that refitting on a new image would reproduce the decision. A verifier can issue a perfectly valid certificate for an incorrect reading.

## Run the small checker

From the repository root, run this with ordinary Python. The first argument is enough to verify sufficiency. The second additionally binds the templates, observed patch and source digest to a supplied witness. Neither command imports InkProof, OpenCV or NumPy.

~~~sh
python -I -S tools/check_window.py examples/relay/window.json
python -I -S tools/check_window.py examples/relay/window.json --witness examples/relay/witness.json
~~~

The public checker recomputes every bound. To check correspondence to the original file and the size search, use the full SDK.

~~~python
from inkproof import sufficient_window
from inkproof.webapp import demo

report = demo()
report.replay("src/inkproof/demo/relay.png")
item = next(f for f in report.findings if f["ids"] == ["r3c2"])
test = sufficient_window(item["evidence"]["comparison"])
print(test["lower_area"], test["upper_area"], test["window"])
~~~

## A certificate for a continuum of reconstructions

Let a and b be the two byte-valued luminance images in the registered frame. Retain only the part of the field in which a change occurs plus the fixed two-pixel comparison margin. All results below concern that specific frame. Generate six versions of each, with identical nuisance settings on both sides. These are the nominal raster, translations by half a pixel along four axial directions, and a 3-by-3 Gaussian blur. For nonnegative weights summing to one, consider the two *blended images*

$$
A(\lambda)=\sum_j\lambda_j a_j,\quad
B(\lambda)=\sum_j\lambda_j b_j.
$$

Use floating intensities after mixing, with no second quantization. The same weights apply everywhere on both sides. This uncertainty set includes intensity interpolations. It does not capture arbitrary re-registration, a continuous range of Gaussian kernels or all physical camera models.

Use $s=1$ if B wins at the nominal source, or $s=-1$ if A wins. A tie is undecided. For a possible source $z$ the oriented squared-error difference is

$$
D(z,\lambda)=s\left(\|z-A(\lambda)\|^2-\|z-B(\lambda)\|^2\right)
            =\sum_{j,k}\lambda_j\lambda_k\,C_{jk}(z).
$$

Writing the inner product pixel by pixel gives

$$
C_{jk}(z)=s\sum_i\left[a_{ji}a_{ki}-b_{ji}b_{ki}
                 +z_i(b_{ji}+b_{ki}-a_{ji}-a_{ki})\right].
$$

The quadratic terms in the uncertain source cancel. For pixel $i$ the worst case for a given coefficient is exactly one endpoint of an interval. Outside a disclosed rectangle $R$ the interval is $[0,255]$. Inside it is the recorded value $x_i$ plus or minus a chosen tolerance, clipped to byte range. The endpoints are integers, so allowing real-valued completions gives the same minima. The source values are independently variable within their intervals.

Let $m_{jk}(R)$ be the sum of these pixelwise minima. There are 21 different coefficients by symmetry. Each may use a different adverse completion. The resulting test is sufficient since

$$
D(z,\lambda) \geq \sum_{j,k}\lambda_j\lambda_k\,m_{jk}(R)
                 \geq \min_{j,k} m_{jk}(R).
$$

The weights of the ordered pairs sum to one. A strictly positive last bound guarantees the preference everywhere in the specified set. The proof is a degree-two instance of [positivity by coefficients on a simplex](https://doi.org/10.1016/j.cam.2022.114430).

## The gap between sufficient and necessary

For a fixed probe, put all weight on vertex $j$. Its true worst case equals $m_{jj}(R)$. If any diagonal term is nonpositive, a real completion removes the strict win. The SDK function `inspect_window` returns that adverse image. A nonpositive off-diagonal term alone proves nothing about the existence of a reversing mixture. The result stays inconclusive in that case.

Let $L$ be the minimum area satisfying the six strict diagonal tests. Let $U$ be the minimum area satisfying all 21 tests. Then the true minimum area $M$ over the continuous uncertainty set satisfies $L\le M\le U$ whenever both exist. If $L=U$, we have exhibited an optimal rectangle. If $U$ is unavailable we make no sufficiency claim. It is possible to prove sufficiency from just the disclosed pixels, but checking the search for a smaller rectangle requires the complete source frame.

The idea of pinning enough input features already has a formal literature. See [Marques-Silva et al. on linear classifiers](https://proceedings.neurips.cc/paper/2020/file/eccd2a86bae4728b38627162ba297828-Paper.pdf) and [Fernandes and Rocha on two simultaneous affine inequalities](https://arxiv.org/abs/2603.14096). Here we ask for one contiguous source rectangle meeting all the constraints at once. A union of independent explanations can be larger than necessary. The [four-pixel example](locus.md#which-pixels-suffice-across-several-fixed-renderings) illustrates this.

## Find an area optimum without enumerating every rectangle

Start from the worst case with every source pixel hidden. Revealing a pixel restricts its interval and can only increase each coefficient minimum. Precompute one summed-area table of these nonnegative gains per constraint. For a given height and width, test each origin by four accesses per table.

Feasibility is monotone in each dimension. Any rectangle can be extended by one row or column inside the frame until the corresponding dimension is full. Begin with height one and the full width. Try narrowing at the same height while feasible, then increase height without resetting the width. The minimum feasible width cannot increase. At most $2H+W$ dimension checks suffice, each costing $O(KHW)$ for $K$ coefficient constraints. Memory is $O(KHW)$. Break ties by top, left, height, then width. The implementation caps frames at 16,384 pixels and 512 pixels in either direction. Failed eligibility is an explicit abstention.

## Reproducibility details

The half steps use constant paper outside the frame and integer midpoint rounding. Different image libraries implement half ties differently. The certificate records either nearest even or half up. The SDK checks that the defined arithmetic reproduces the six stored gaps. If both match, nearest even takes precedence. Equivalent aggregate gaps need not uniquely determine the original implementation's per-pixel rounding. The certificate refers specifically to its declared convention.

The blur uses separable weights $[49,158,49] / 256$ with reflection excluding the boundary pixel. There is one half-up rounding after both directions. The certificate keeps only the disclosed source patch, both entire registered templates, metadata and 21 integer bounds ordered by $(j,k)$ with $0\le j\le k<6$. The SHA-256 values bind bytes for cross-checking and confer no identity or authority. The [checker](../../tools/check_window.py) uses explicit loops, independent of the [array implementation](../../src/inkproof/window.py).

For the exact relay instance, the minimum nominal count of arbitrarily placed changes to the source for a tie or reversal is four. A square two pixels on a side suffices. Across the six variants three changes can suffice. The rectangle experiment asks the inverse question, how little to *retain* so no assignment outside it can reverse a preference. These four quantities are different.
