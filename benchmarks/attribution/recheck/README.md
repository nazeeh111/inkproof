# Independent rescoring

A separate model session wrote a second scorer from the frozen inputs, predictions and protocol before looking at the main evaluator's output. It used the same Mac and the supplied model captures. This checks implementation and denominator choices. It is neither a human replication nor another blind study. The second implementation imports no InkProof code.

The [compact check](score.py) reconstructs both registered verdicts. [The longer audit](independent.py) reconstructs the population, random sample, references, predictions and cluster checks. It also verified all 600 grayscale crops against 13 original JPEGs. [The four disagreements](cases.py) use an independent row-mask recurrence and a border flood fill. The final [comparison](cross.py) verifies all 6,000 positions and uses SciPy for the 30 finite-population intervals.

| Check | Result |
|---|---|
| Originally correct proposals retained | 84/108 |
| Originally wrong proposals suppressed | 37/39 |
| Accuracy among remaining decisions | 84/86 |
| Remaining decisions | 86/600 |
| Thin filter on the full draw | 550 correct, 26 wrong, 24 withheld |
| Thin filter on the screened subset | 493 correct, 2 wrong, 15 withheld |
| Conditional PP | 598 correct, 2 wrong |
| Registered verdicts | Both missed |

Reassigning the 90 disputed or flagged fields to an exclusion set would flip the thin-filter verdict. We retain them in the denominator. Correcting the score convention also matters. A zero in the CTC output means no separator, while zero in the raw pixel fit means a *leading* point. Five raw proposals and one surviving proposal have this latter value.

[Recorded full check](validate.log) · [Failure reconstructions](cases.log) · [Main report](../../results/attribution/)

Use Python 3.12 and keep assertions enabled. The extended checks use Pillow, NumPy and SciPy. Run from the repository root.

```sh
python -B -S benchmarks/attribution/recheck/score.py .
python -B benchmarks/attribution/recheck/independent.py .
python -B benchmarks/attribution/recheck/cases.py .
python -B benchmarks/attribution/recheck/cross.py .
```

For original JPEG comparisons pass `--originals "$CACHE"` to the second command as described in the [source release](../../gazette-confirm/). The comparison reads the checked-in audit transcript for the independent resampling numbers. Formatting, explicit equal-length zip checks and the transcript name were standardized for this repository after the original run.
