# An omitted mark at a white margin

[Try the well example](https://nazeeh111.github.io/inkproof/wells.html#challenge) · [Input and trace](../../examples/wells/) · [Implementation](../../src/inkproof/marks.py) · [Small checker](../../tools/check_mark.py)

The well scan contains a point next to the 4. Reduce its ink to 40% of full darkness and use the original tight crop. The table verifier now supports **4**. Include one extra pixel of white on each side and it finds the missing mark. Both versions contain the same nonwhite samples. The segmentation code rejects partial faint components at a crop boundary to avoid treating cut-off neighbors as punctuation.

The optional guarded profile asks whether that defense concealed a whole mark. It requires a white exterior frame, matching tone endpoints, one unchanged slot per submitted character, and exactly one additional faint component wholly inside the original rectangle and touching its boundary. The mark must have a white one-pixel margin. All previously recognized slots must retain the same geometry, shape class and faintness. Failing an eligibility test leaves the table verdict in place. This narrow rule has no claim on textured paper or arbitrary strokes. Expanding the crop directly is a serious [alternative](../../benchmarks/boundary/PLAN.md).

## Is the impression distinguishable from blank paper?

Given a proposed glyph and its fixed tight box, write $X=255-\text{gray}$ for the observed ink including one pixel of surrounding paper. Render seven typefaces to that size. Retain their nominal versions, four cardinal half-pixel shifts and one blur, giving 42 byte-valued stamps. Let $T$ be **any convex blend** of these stamps. Use exposure $\alpha$ from half the observed peak through the smaller of 255 and 1.25 times that peak. These limits are modeling choices, frozen at the original values even when testing hypothetical edits.

The improvement of this impression over empty paper, in squared ink error, is

$$
\|X\|^2-\|X-\alpha T/255\|^2
=\frac{\alpha}{255^2}(510 X\cdot T-\alpha\|T\|^2).
$$

The sign is hardest to preserve at the upper exposure. For fixed edited pixels the bracket is concave in $T$. Its minimum on the convex hull is attained at a vertex. For that vertex a change at position $i$ can reduce the bracket by at most $510 X_i T_i$, attained by erasing the ink there. The largest capacities can be taken together. Sort the capacities per stamp and count how many suffice to reach zero. Take the minimum over stamps. Each step is exact with the bracket multiplied by four.

The result is the least number of arbitrary source edits that allow *at least one* permitted impression to lose or tie. It may be zero before any edits. It does not separate punctuation from a dust spot with the same appearance, or adjudicate point versus comma. On the 40% case the answer is four. With at least two required erasures the guarded profile flags for inspection. Otherwise it withdraws support. The challenge never supplies an edit.

~~~sh
python -I -S tools/check_mark.py examples/wells/faint-mark.json
python tools/contrast_check.py
~~~

The [recorded six-level trace](../../examples/wells/guarded.json) includes zero contrast, at which the mark has disappeared. No visual method can recover the intended decimal from those pixels alone. For your own grayscale scan use `inkproof mark PAGE.png --box X Y RIGHT BOTTOM --glyph . -o mark.json`, substituting the tight mark bounds. Exit code 2 means a tie or loss is already possible. The checker verifies supplied rasters and arithmetic. Binding them to an external scan and reproducing the glyph renders are separate tasks.
