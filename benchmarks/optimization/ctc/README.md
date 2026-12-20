# Check a bounded CTC word probability

[Proof and state bounds](THEORY.md) · [Integer reference](exact.py) · [Sparse alternative](sparse.py) · [Comparison](check.py) · [State witnesses](bounds.py)

A longer transcription can spell the same short word in multiple places. Counting every matching alignment separately inflates its probability. The bounded event counts each raw CTC path once if a contiguous match can explain all emissions except allowed exterior starts. A raw token continuing across a cut is different from a new token beginning there.

## Reproduce

Use Python 3.10 or later with NumPy. Run with assertions enabled. The scripts read only code and generate synthetic inputs in memory. With this directory as the working directory, supply the path to your checkout's `src/inkproof/ctc_window.py`.

```sh
python -B check.py "$INKPROOF/src/inkproof/ctc_window.py"
python -B bounds.py
```

The first command prints the tested source digest and NumPy version. It compares the supplied calculation and a sparse alternative to an independent integer implementation that retains a literal suffix. Enumerating every raw path checks the reference on 200 small queries, for 51,200 path–query pairs. Another 300 seeded cases include empty targets, zeros, repeated patterns, arbitrary cut order and different blank indices. The last 24 use length-32 targets, including long periodic strings. There are 100 additional checks of the two extreme cuts.

On the reviewed source `bb390ed92cd7cd6a2a0f7147de00213dfb4a35d103f847293b94303f9e4faa6d` with NumPy 2.5.5, the largest absolute difference against the rounded exact fraction on the 524 queries was below $5\times10^{-16}$ for both recurrences. This is an empirical comparison. No universal floating-point error bound is implied. The final section times three repetitions per synthetic input using process time. It measures recurrence cost only. The sparse code was faster on the long strings. Short cases varied by input and run.

The second command checks a border-count argument on all 4,095 binary targets of lengths zero through eleven, then constructs finite examples for the state bounds. At length 32, a repeated target with five classes admitted 1,125 distinguishable deterministic histories at the same cut. A separate seven-class construction forced rank at least 244 in the acceptance matrix. The [proof](THEORY.md) states the computational assumptions. Those checks concern state complexity, with no claims about recognition accuracy.

## Two ways to misread the numbers

**A score of zero can be rounded.** With 1,024 identical frames having probabilities $(0.1,0.45,0.45)$, blank zero and target class one, the path consisting entirely of ones emits the target. Its mass alone is positive. The strict full-word score nonetheless underflows to zero in float64. The path predicate and exact rational oracle are useful if impossibility matters. The latter is intended for small alphabets.

**The cuts are in model frames.** Indexing emissions by the first frame of a run gives a defined mathematical event. It does not prove which physical glyph or neighbor generated those frames. A long run can start in the left margin and continue through the center. This calculation is evidence about one decoder's timing and alternatives. Review the pixels independently.
