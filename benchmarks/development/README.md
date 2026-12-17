# Development study of uncertain numeric marks

These files compare three decisions. The first concerns a plus sign with a centered crossing stroke. The second asks whether simulated printing defects change the rank of a digit interpretation. The third asks whether off-target source examples support a candidate at the original pixel scale.

- Read [the sign study](SIGN-CHECK.md) and [the proposed digit model](scan_projection.md).
- Inspect [the physical verification result](SOURCE-CHECK.md). Most rank reversals cannot be confirmed with the original templates.
- Read [integration notes](INTEGRATION.md) before altering the verification engine.

## Reproduce

Use the InkProof source at commit `80d1c3df9a88dc03d8fb1e3dc7a58cbebb4a276b` and its development dependencies. Install the package editable or put its `src` directory on the Python path. Generate the synthetic development set from the repository root.

```sh
python -m benchmarks.synthetic --split dev --out runs/synthetic-dev
```

Keep the files in this study together. From the study directory, set `SYNTHETIC` to that development set's `pages.jsonl` and `PUBLISHED` to the government PDF development manifest. These programs accept development manifests only.

```sh
python -m pytest -q test_plus_shape.py test_scan_projection.py test_donor_check.py
python replay.py "$SYNTHETIC" "$PUBLISHED" > replay.json
python combined.py "$SYNTHETIC" "$PUBLISHED" > combined.json
python source_check.py "$SYNTHETIC" "$PUBLISHED" > source_check.json
python verify_projection.py "$SYNTHETIC" "$PUBLISHED" > verified.json
python check_outputs.py
python stress_plus.py
```

The seed and file formats are fixed in the sources. The hardware-dependent timing line is sent to stderr. The coefficient rebuilding test applies to the original linear algebra and rasterization environment. Use the shipped checkpoint for a run that does not depend on a locally regenerated fit.

The full-field denominator includes segmentation failures. The digit and plus diagnostics require alignment. Hyperparameters were explored against the same development set, so these data are unsuitable for final validation.
