# Small examples to inspect and change

These pages are fictional. Each example has a narrow purpose, a known answer and a repeatable test. They never count toward held-out performance. Run the commands from the repository root after installing the package.

## Two equal readings

[Try the challenge](https://nazeeh111.github.io/inkproof/#challenge). Two engines returned the same text for every field on a relay timing sheet. Compare A3 and B1, then change the source using the four controls. Each result is a recorded rerun of the complete verifier with all 24 claims held fixed. Those interventions preserve even the original OCR errors. No recognition engine sees a modified image.

| Source pixels | A3 | B1 | Modified pixels |
| --- | --- | --- | ---: |
| Original | Flagged | Supported | 0 |
| Replace A3 with B1 | Supported | Supported | 46 |
| Replace B1 with A3 | Flagged | Flagged | 46 |
| Exchange both | Supported | Flagged | 92 |

The two boxes are the same size, so the experiment needs no resampling. See the [extractor captures](../benchmarks/extractors/README.md) and the [four run records](../benchmarks/extractors/relay/intervention.json). A smaller change can reverse one fixed comparison. The pixel sensitivity experiment holds the reconstructions fixed, while the transfer test refits them.

```sh
inkproof demo -o relay.html -o relay.json
inkproof replay relay.json --source src/inkproof/demo/relay.png
```

## A PDF with a hidden text layer

Open [the PDF](text-layer/worksheet.pdf), then copy the two delay values using a text extraction tool. The invisible layer reproduces the captured transcription. Comparing text extractors can reproduce the same hidden error. In this case the text box also ends just short of the decimal. The boundary check matters.

```sh
inkproof verify examples/text-layer/worksheet.pdf -o layer.html -o layer.json
inkproof replay layer.json --source examples/text-layer/worksheet.pdf
```

Compare the inspected and supplied boxes in **Source and coordinates**. Tests repeat the check at 144, 180 and 288 dpi.

## A visually right number in the wrong cell

[Open the scientific record](https://nazeeh111.github.io/inkproof/science.html) or inspect its [source](science/record.png) and [claims](science/claims.json). Both A1 and A2 have a printed value of 0.672 at 450 nm. The proposed association cites A2 on behalf of A1. No character comparison can resolve that error.

```sh
inkproof verify examples/science/record.png examples/science/claims.json -o science.html
```

The seven flags cover that wrong row, an omitted offset, a nonexistent reserve value, reversed column order, an exponent treated as baseline text, a decimal shift between a field and its citation, and a missing straight connection. The field check compares two supplied strings. The other spatial checks require explicit anchors. The nine layout anchors are read-only and undecided. They are excluded from the edit progress counter. These checks say nothing about the scientific validity of the example.

## Rebuild and test

```sh
python -m pip install -e '.[dev]'
python tools/demo.py
python tools/fixtures.py
python -m pytest tests/test_examples.py tests/test_intervention.py
```

The builders overwrite the corresponding example and demonstration files. The underlying numerical study and captures remain separate. Font rendering can vary between systems. For a review export to a shared viewer, see the [IIIF example](iiif_review.py) and [its assumptions](../docs/adoption.md).
