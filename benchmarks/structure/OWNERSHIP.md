# Do overlapping boxes borrow enough ink to change a placement decision?

The [original US assay](PLAN.md) exposed false support for adjacent rows after padding. We developed an optional [ownership check](../../src/inkproof/ownership.py) on those known failures. US comparisons are exploratory. The separate EU comparison uses the fixed rule below. The source inventory and eligibility counts were available before the EU decisions were run. Keep every case, baseline, threshold and failure in the results.

## Decision fixed before EU scoring

On **padded EU inputs**, pool all seven claim positions across eligible centers and count each true cell claim just once. Among originally supported incorrect claims, the connected rule must withdraw support from at least **80%**. Among originally supported correct claims, it must retain at least **97%**. Both targets must hold. Fewer than **30** originally supported incorrect claims, or no supported correct claims, makes the joint test unevaluable. Report observed counts regardless. A withdrawal is an abstention. It cannot establish that the alternative is correct.

Report source boxes separately as a control. Show the number of supported correct and incorrect claims by table and excerpt in both conditions. Adjacent trials overlap and publication templates recur. The decisions are descriptive for this set. No independent sampling or population inference is assumed.

## Sources and scope

Use the [ICDAR 2013 Table Competition](https://tamirhassan.com/html/competition.html) EU excerpts from [the same Tabula revision](https://github.com/tabulapdf/tabula-java/tree/2cdf3b4fd3f7e921dca8cc6814cdd9316be40f0f/src/test/resources/technology/tabula/icdar2013-dataset/competition-dataset-eu). The [EU manifest](eu-sources.json) pins the 27 PDFs and 27 matching XML files by SHA-256. There is no identical PDF in the US set. Fifteen EU PDFs had already been downloaded for earlier corpus exploration. These are different source files from the ownership development set, within the same competition and annotation process. This is an internal follow-up.

[Source rights and annotation limitations](PLAN.md#source-and-rights) apply equally here. Download the files locally for evaluation. This repository supplies no original PDF, XML, image or transcription from this dataset.

The [EU inventory](eu-eligibility.json) uses the same-stem structure annotations, including `eu-009a`. These contain 76 table elements and 76 regions with 3,743 cells. The original unrotated frame requirement excludes 234 cells on five rotated regions in `eu-015`. Another 88 cells span multiple slots, 1,334 fail the numeric grammar, 1,105 have fewer than three digits, 732 lack a qualifying numeric neighbor and 10 repeat the right or lower text. No remaining center fails the five-way PDF text check. **240 centers in 27 tables from 16 excerpts** give 720 true and 960 false claims per condition.

## Fixed comparisons

Reuse [the original builder](cases.py), [claims, geometry controls and padding recipe](observations.py) and [implementation lock](lock.json). Each neighborhood produces a true cell, one-column and one-row slips, then true and reversed local pairs along x and y. The layout method sees the original 216 dpi raster, the submitted boxes with opaque IDs and placeholder text, and claims. It cannot access XML addresses, the labels, the original unpadded boxes in the padded condition or alternative transcriptions.

- **Original** uses the unchanged layout verifier. **Boxes** and **simple** retain the two earlier geometry controls.
- **Geometry** withdraws support when any participating box overlaps another submitted box by positive area.
- **Foreground** withdraws support if another box covers at least six local foreground pixels and at least 2% of the local foreground. Use the local Otsu mask and count the union of overlaps.
- **Exclusive** remeasures a contested crop using only pixels outside all other submitted boxes. It estimates the threshold on those pixels and keeps the original coordinates.
- **Connected** retains a whole eight-connected foreground component if it reaches at least one foreground pixel outside all competing boxes in its crop. A ruled line can join neighboring text and cause both crops to retain a shared stroke. The rule cannot prove unique ownership.

The last two methods recheck cell and order relations using the same decision rules on the remaining ink. A supported relation becomes an abstention only when that support fails the recheck. Existing flags and abstentions stay unchanged. The two vetoes and two remeasurement rules operate on original support only. They cannot repair previously missed claims.

## Reproduction

Use the [reference environment](PLAN.md#reproduction). The [supplement lock](ownership-lock.json) pins the new module, runner, plan, EU manifest, eligibility and original lock. From the repository root, run the following with new output directories.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
PYTHONPATH=src python -m benchmarks.structure.guard --cohort eu --data runs/eu-inputs --fetch --check
PYTHONPATH=src python -m benchmarks.structure.guard --cohort eu --data runs/eu-inputs --output runs/eu-ownership
PYTHONPATH=src python -m benchmarks.structure.guard --cohort us --data runs/structure-inputs --fetch --output runs/us-ownership
```

The [runner](guard.py) verifies the original US codes against the archived records. Both outputs contain `claims.jsonl` with the same seven status codes as the original study. In `summary.json`, `tables.json` and `excerpts.json`, `correct` and `incorrect` count **supported** true and false claims. Subtract each guarded count from the corresponding original count to find withdrawals.
