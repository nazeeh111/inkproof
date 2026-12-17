# Integration notes

**Scope.** The reranker competes with the original digit classifier at fixed mark locations. This development check measures proposed strings only. No held-out images, fonts or recognizer outputs were used. Hyperparameters were selected after inspecting development results.

**Recommended use.** Change the highly localized plus detector first. See SIGN-CHECK.md. For degraded digits keep the baseline atlas and use the projection as a separate comparison or an experimental ablation. An unguarded reordering can contradict the original pixel witness. SOURCE-CHECK.md describes the prospective safeguard, including the effects of donor selection.

Call `donor_check.source_pairs(fields, gray)` on the same single-page list already passed through `atlas.fit`. It never overwrites a claim. It returns one entry for each disputed mark, identifying the field and mark index. A state of `alternative` means the second raster comparison favors the rival under the tested probes. A state of `atlas` means it favors the original label. States `unstable` or `missing_donors` leave insufficient evidence. Keep the result as a review hint. This helper needs the two files `donor_check.py` and `scan_projection.py` beside one another. Its witnesses can be replayed directly against the input page with `inkproof.witness.replay`.

**Portable artifacts.** Put `scan_projection.py` beside `atlas.py`, `assets/scan_projection.npz` with the existing TTF files, `replay.py` in benchmarks and `test_scan_projection.py` in tests. The optional checkpoint is about 50 KiB. Its SHA-256 is `afd973689928e84c8b3d0920938051dde82b930e46fa0fc8151425a55a7fa6a2`. It contains just two arrays and has a source-only fallback. The test of exact coefficient regeneration is environment-dependent. Keep the packaged checkpoint for portable inference.

**Compare before integrating.** Run the probe from the repository root against the original atlas in this order. The development manifest names are arguments and can change. The two input manifests must contain only pages with `split=dev`.

```sh
python -m benchmarks.synthetic --split dev --out runs/synthetic-dev
python benchmarks/replay.py runs/synthetic-dev/pages.jsonl PATH_TO_REAL_DEV_JSONL > runs/scan-probe.json
python -m pytest tests/test_scan_projection.py
python -m inkproof.scan_projection runs/regenerated.npz
```

The local development result is in `replay.json`. The JSON excludes hardware-dependent elapsed time. The probe logs reranking process CPU time on stderr. It does not measure input parsing, rasterization, segmentation, enrollment, report generation or the pilot experiments.

**Optional bounded-ranking experiment.** Preserve the original atlas function as the baseline. After fitting and before comparing the candidate text, collect digit slots in one group. If used for ranking, filter changed slots from automatic suggestions and keep the current pixel-witness requirement. If used only for review, simply attach a warning when the winner would change. In both cases ensure the current shape proposal and raw observed source stay recoverable. This example is illustrative.

```python
slots = [
    (field, index, mark)
    for field in fields
    for index, mark in enumerate(field.strip.marks)
    if index in field.readings
]
if slots:
    costs, changed = resolve(
        np.stack([f.readings[i].costs for f, i, _ in slots]),
        np.stack([mark.sample for _, _, mark in slots]),
        np.array([mark.aspect for _, _, mark in slots]),
        np.array([mark.height for _, _, mark in slots]),
    )
    for k in np.flatnonzero(changed):
        field, index, _ = slots[k]
        # For the ranking variant only. Do not change the fitted pixel templates.
        field.readings[index].costs = costs[k]
        field.strip.warnings = tuple(sorted(set(field.strip.warnings) | {"shape_disagreement"}))
```

For this extra warning, withhold suggestions in `numeric.analyze`. No change is needed to the source array or pairwise score arithmetic. Reranking can disagree with the local pixel certificate. Such a contradiction is a reason to abstain.

**Pinned baseline.** A fresh run using the six source modules at InkProof commit `80d1c3df9a88dc03d8fb1e3dc7a58cbebb4a276b` reproduced all page totals for both sign variants. The original sign rule produced 92 disputed marks and 90 replayable donor comparisons. The revised sign rule produced 87 disputed marks and 86 replayable donor comparisons. Each witness passed arithmetic and source-page checks. Three marks had insufficient donors across the two runs. The two runs share data and should not be pooled as independent evidence.

The source comparisons use only single-mark costs to filter donors. Filtering by cross-fitted atlas cost risks a second-order dependence on the target through a donor's own fit. All published counts here use the single-mark filter. The additional checks are in `verify_projection.py` and `check_outputs.py`. Recompute the results after any segmenter or baseline changes.

**Selection limits.** The development investigation tried unnormalized density, normalized density, gradients, pooled and per-class covariance, nearest prototypes, switching by score margin and several cap sizes. Raw gradient LDA was harmful on the clearest sheets. Most of the gain came from an individual typeface. Neither a near-perfect correction rate nor a guarantee of generalization follows from this exploration.
