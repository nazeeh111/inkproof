# Review before the first test run

A fresh-context GPT-6 reviewer examined the protocol, implementation and tests at [80d1c3d](https://github.com/nazeeh111/inkproof/tree/80d1c3df9a88dc03d8fb1e3dc7a58cbebb4a276b). This was a bounded same-family code review with no test inputs. The reviewer recommended postponing the freeze. I accepted all four findings.

| Risk found | Resolution before evaluation | Discriminating check |
| --- | --- | --- |
| A generated rival could replace the second member of a forced choice | A separate `duel` entry point renders exactly the pair provided. The normal audit still searches for new rivals. | Give two incorrect readings of a third number and reverse their order. Probe gaps must negate. A visually identical pair ties. |
| Copies of the same source could act like independent observations | Overlapping fields stay in one fold. Exact tight glyphs from the scored fold are excluded from the training pool. Training copies have at most one vote. All regions in auto or number mode enter the pool regardless of submitted symbols. | Give three IDs to one donor and copy the same donor to new coordinates. Neither can produce a three-sample prototype. Change a neighboring claim to a letter. |
| Worse shape disagreement could abruptly reduce cost | Use a continuous monotone penalty. Fold assignment hashes the detected marks, independent of blank padding. | Sweep the earlier discontinuity. Refit with changed box margins and test exact copies under different padding. |
| A valid witness could accompany contradictory displayed evidence | Rebuild the comparison including the fixed nuisance probes and changed region from both full displayed raster layers and the observed page. | Swap displayed layers or change a reported probe gap, flip side, stability bit or scale. Each must fail replay. |

The [regressions](../../tests/test_independence.py) test these distinctions. Exact duplicates do not cover near-duplicates or correlated wrong assignments. Fold stability cannot survive arbitrary recropping. The arithmetic replay trusts the recorded model inputs and is not a signature. A claim about the generating algorithm requires a separate end-to-end rerun.
