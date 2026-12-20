# Why did more context change the reading?

[Interactive comparison](https://nazeeh111.github.io/inkproof/#aperture) · [Geometric warning](aperture.md) · [Implementation](../../src/inkproof/aperture_reader.py) · [CTC calculation](../../src/inkproof/ctc_window.py)

The crop of `7,1` cuts off a final 8. An adjacent field can have the same effect on an OCR string without belonging to the number. There is a third possibility. Expanding a crop with blank paper moves the original relative to the recognizer's sampling grid. A changed reading need not depend on any new ink.

## Five interventions on one source

The optional reader computes an original reading and four more at identical expanded dimensions. In those four controls the central bytes and alignment are held fixed. A concealed margin is filled with white (255). Revealing it restores its actual source pixels. There is no resampling before this intervention. Every view is then independently resized with the [integer bilinear adapter](../reader.md) and given to the same pinned PP-OCRv6 recognizer.

| View | Left | Center | Right |
|---|---|---|---|
| Original | Omitted | Original | Omitted |
| Paper | White | Original | White |
| Left | Source | Original | White |
| Right | White | Original | Source |
| Wide | Source | Original | Source |

Any change between the first and second rows occurs **without revealing new source information**. It can reflect sampling, padding, the position of the word relative to the model or the artificial contrast with pure white. Comparing the other rows with the second one tests the effect of exposing the margins. The comparison does not identify which pixels *ought* to belong to the field.

A set of revealed sides suffices for the final greedy string if that string is emitted with just those sides visible. The report lists the inclusion-minimal sets. If paper already gives the result, no margin is needed. If either side works alone, both singletons are returned. `both` means neither singleton worked. These are interventions on one fixed program, without a natural-population causal assumption.

From a checkout with the [reader dependencies](../reader.md), pass a full image and an original rectangle. The geometry-only call needs no weights.

```sh
case=benchmarks/results/attribution/context/images/f069ac074d9b533d7b520eaa1b251640.png
inkproof aperture "$case" --box 27 0 153 55
inkproof aperture "$case" --box 27 0 153 55 --proof right -o warning.json
inkproof aperture "$case" --box 27 0 153 55 --models models -o controls.json
```

```python
from inkproof.aperture_reader import ApertureReader

reader = ApertureReader("models")
name = "benchmarks/results/attribution/context/images/f069ac074d9b533d7b520eaa1b251640.png"
report = reader.read(name, [27, 0, 153, 55], claim="7,1")
for name, row in report["views"].items():
    print(name, row["greedy"]["text"], row["support"])
```

Omit the claim to freeze the original greedy classes before scoring the four controls. The alternative is a supplied string of up to 32 characters with unique model tokens. No explicit digit count is needed. Supplied text never changes the geometric warning. When greedy recognition produces zero or more than 32 tokens, its support field is null. A low model score does not justify an edit.

## Which extra symbols can be set aside?

Use the original claim $y$ with $m$ nonblank labels. A raw CTC path emits a token at frame $t$ if the label is nonblank and differs from that at $t-1$, treating the initial predecessor as blank. A repeated nonblank immediately after a blank really is a new token. Retain the frame of each emission.

For cuts $L,R$ in the range $0$ through $T$, ask whether the emitted word can be split into $u y v$. Every emission of $u$ must precede $L$ and every emission of $v$ must be at or after $R$. Tokens in $y$ can extend into either margin. The probability is the sum over **paths**, not over matching splits. For example, an emission sequence `111` contains `11` twice. Counting those two matches independently can more than exhaust the entire mass.

- **Literal** uses $L=0,R=T$ and permits no exterior token.
- **Window** uses the nearest frame cuts to the boundaries of the field.
- **Substring** uses $L=T,R=0$ and allows arbitrary exterior text.

For the window, project the native box onto the resized part of the padded input. Place $T$ frame centers uniformly over the padded width. The cut index counts the centers strictly to the left of the projected coordinate. An absent physical margin admits no exterior emissions on its side. This alignment is a convention. A recognized label can depend on distant pixels. The emissions do not establish a character box. The three path sets are nested so their masses are ordered. The difference between window and literal measures how much additional model mass is explained by this *possible* ownership of exterior emissions.

## Counting the union once

Each path lives in a single state consisting of its previous raw label and a set $D$ of possible matched prefix lengths. Initially $D=\{0\}$. Blank and repeated frames preserve $D$. When emitting $a$ at $t$, update

$$
D'=\{i+1:i\in D,\ i<m,\ y_{i+1}=a\}
       \cup\begin{cases}\{0\}&t<L\\\varnothing&t\ge L.\end{cases}
$$

The first term extends any compatible prefix. The second assigns all emissions through this one to the exterior prefix, allowed because their times are increasing. Immediately before consuming a frame with $t\ge R$, any state containing $m$ can put this and all later emissions in the exterior suffix. Its whole probability is accepted and removed. At the end also accept states containing $m$. These transitions preserve precisely the admissible partial splits by induction on frames. Each raw path takes exactly one transition per step and is accepted at most once. Adding state masses therefore computes the desired union.

At most a quadratic number of nonempty sets can occur in a given frame. If the longest live prefix has length $b$, shorter candidates correspond to suffixes of that prefix that are also prefixes of $y$. Only suffixes covering all emissions since $L$ remain eligible. Knowing $b$ and that number of mandatory emissions determines $D$ on each unabsorbed path, and both are at most $m$. This is a bound on live states, independent of the number of distinct alignments.

A label outside the target alphabet can survive only with $D=\{0\}$ in an active state. Before $L$, its probability is the frame label probability times total unabsorbed mass. After that cut, it must repeat the very same raw label without a fresh emission to remain viable. The implementation keeps a separate vector for these classes. Pooling them as a single catch-all token would let two distinct letters on opposite sides of a cut look like a repetition.

Each row must sum to one within $2\times10^{-4}$ before float64 renormalization. The sum is exact as a path enumeration rule, subject to finite precision and possible underflow. [The test oracle](../../tests/test_ctc_window.py) enumerates raw alignments on tiny alphabets, inspects each admissible split, and credits the path just once. It includes nonzero blank indices, overlap, empty targets, repeated target characters and unrelated tokens spanning the edge. A separate check agrees with the [ordinary CTC scorer](../../benchmarks/ctc/likelihood.py) on a longer literal.

[An independent implementation](../../benchmarks/optimization/ctc/) uses integers on synthetic examples and derives tighter state bounds, including a sparse alternative. It also gives a 1,024-frame case in which a positive probability rounds down to zero. Treat zero in a floating-point receipt as a numerical value. An impossibility claim would require a separate support or exact-arithmetic check.

## Relation to earlier work

The [original CTC forward algorithm](https://www.cs.toronto.edu/~graves/icml_2006.pdf) marginalizes alignments, and [Star Temporal Classification](https://arxiv.org/abs/2201.12208) explicitly admits missing labels in sequence training. [Wildcard CTC keyword spotting](https://arxiv.org/abs/2506.01263) also allows context around a phrase. [CN122392084A](https://patents.google.com/patent/CN122392084A/en) discusses retrying recognition with adjusted slices. [Parmar, Zhang and Zhu](https://openaccess.thecvf.com/content/CVPR2022/papers/Parmar_On_Aliased_Resizing_and_Surprising_Subtleties_in_GAN_Evaluation_CVPR_2022_paper.pdf) show that different resize choices can materially affect evaluation in computer vision. These are relevant precedents for the ingredients. The local question here is whether arbitrary exterior emissions consistent with fixed cuts can explain a changed crop reading, together with a separate pixel-based reason to question the cut.

This was a targeted search on 20 December 2026, extending the [earlier survey](prior-art.md). Searches covered CTC wildcard keyword spotting, partial labels, OCR crop padding and confidence, and numerical resampling differences across libraries, using public papers and Google Patents. This is neither an exhaustive priority search nor a legal assessment. The suggested mechanism is testable on the local reader. Whether it usefully ranks transcription errors requires a separate evaluation. [Calibration of structured events](https://cs.stanford.edu/people/pliang/papers/calibration-nips2015.pdf) is a further problem. Neither the model masses nor the five views are independent confirmation of the original text.
