# InkProof

**Check a transcription against the page that produced it.** InkProof is a local review tool for printed numbers, short text and document layout. It compares competing readings against the same image and lets you inspect the pixels that change the result.

[**Try the three-reader challenge**](https://nazeeh111.github.io/inkproof/birr.html#challenge) · [Inspect a tenfold error and a wrong verification](https://nazeeh111.github.io/inkproof/wells.html#challenge) · [Predict a hidden cell in a 1922 scan](https://nazeeh111.github.io/inkproof/aberdeen.html#challenge) · [Try the blind challenge](https://nazeeh111.github.io/inkproof/#challenge) · [Check the scientific worksheet](https://nazeeh111.github.io/inkproof/science.html) · [Review the study design](benchmarks/STUDY.md) · [Explore the source evidence](benchmarks/extractors/README.md)

Built by [Nazeeh Abdul-Hadi](https://nazeeh111.github.io/).

## Three readers, one thousandfold discrepancy

PP-OCRv6, Apple Vision and Tesseract all read **197** in a [Birr Castle weather table](examples/birr/). Two scores exceed .99. Reveal the printed entry, inspect the other sixteen marks that predict its shape and replace a single source sample to overturn the visual comparison. [Check the proof](docs/research/samples.md) · [See where all three readers agreed](benchmarks/results/vision/)

## Even a correct proof can favor the wrong digit

The most useful case we found includes a mistake by InkProof itself. Try [two well measurements from 1942](examples/wells/). Uncover the missing point, fade its 22 pixels, then add a single pixel of paper to the inspection border. In the second measurement, try blocking the six paths that contradict the verifier’s own reading of an 8.

## Before you uncover the paper

On a [real Aberdeen pressure sheet](examples/aberdeen/README.md), three OCR engines read **028-0**. InkProof can fit a point from neighboring rows and columns with the entire target field covered. Uncover it, inspect the registered shape, and test how much evidence is needed to prefer **028·0**. The experimental table profile was developed with this example. The original verifier abstained.

## Two recognizers. One missing point.

In a [controlled laboratory worksheet](benchmarks/extractors/relay/relay.png), PP-OCRv6 and Tesseract both read **147** at A3 and B1. The two crops differ by just 46 pixels. The heading says milliseconds. A point before the 1 makes A3 a thousand times smaller than B1.

| Delay | PP-OCRv6 | Tesseract | Printed |
| --- | ---: | ---: | ---: |
| A3 | 147 | 147 | .147 |
| B1 | 147 | 147 | 147 |

[Inspect the captured reads and reproduce the example](benchmarks/extractors/README.md). Apple Vision read both fields correctly in a later run. This synthetic case was selected after varying punctuation contrast. It illustrates a real failure of two local recognizers. It cannot estimate how often they agree incorrectly on naturally occurring documents.

See how the flag follows the point when it moves between cells. [Inspect all four reruns and the hidden-layer PDF](examples/README.md).

**How much of the page is needed?** In this example a 3 × 5 rectangle suffices for the same strict preference under every shared blend of six fixed renderings, even if all hidden source pixels are replaced. The argument is conditional on those renderings. [Inspect the bound](docs/research/window.md) or check the 15 supplied luminances with plain Python.

~~~sh
python -I -S tools/check_window.py examples/relay/window.json --witness examples/relay/witness.json
~~~

## Try it

Use Python 3.11–3.13. Run these commands from a fresh checkout.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install .
inkproof serve
```

Open [the local workbench](http://127.0.0.1:8765/). Select **Compare A3 and B1**, then **Test the pixel evidence**. Choose a different reading to change the registered overlay. Review decisions stay in memory until exported.

To make a self-contained report, use the command line.

```sh
inkproof demo --case birr -o birr.html -o birr.json
inkproof samples birr.json quarter-18-r03c08 --limits 216 216 -o sample-proof.json
inkproof demo --case wells -o wells.html
inkproof demo --case aberdeen -o weather.html
inkproof demo -o review.html -o proof.json
inkproof replay proof.json --source src/inkproof/demo/relay.png --refit
inkproof window proof.json r3c2 --certificate-only -o window.json
inkproof verify benchmarks/extractors/relay/relay.png benchmarks/extractors/relay/claims.json -o fields.html
```

To test your own readings, select **Rank alternative readings** in the local workbench. To plan human inspection with a fixed tolerance for unseen errors, use [**Spot check**](docs/review.md). It can combine targeted review, random draws and unresolved judgments. [Inspect the workload calculations](benchmarks/review/) and [the stopping rule](benchmarks/review/COUPLING.md).

### Python

```python
from inkproof import verify

report = verify("benchmarks/extractors/relay/relay.png", [
    {"id": "a3", "text": "147", "box": [730, 465, 806, 501]},
    {"id": "b1", "text": "147", "box": [730, 593, 806, 629]},
])
for finding in report.findings:
    print(finding["ids"], finding["status"], finding["reason"])
report.save("comparison.html")
```

Boxes use top-left pixel coordinates with exclusive right and bottom edges. Use UTF-8 text for simple upright lines or supply Tesseract TSV, ALTO XML or boxed JSON. With a PDF and no claims, InkProof treats the embedded text as untrusted input and renders the visible page separately.

## Interpreting the result

- **Flagged** means contradictory evidence deserves review. A faint spot might also be dust.
- **Undecided** means the evidence cannot reliably distinguish the hypotheses.
- **Supported** applies to the tested visual alternatives. It does not establish factual truth, document authenticity or an unambiguous source encoding.

InkProof never trains glyphs on the submitted values. A bank of rendered digits proposes labels for other marks, then uses disjoint source regions for adaptation. A disagreement can survive two identical OCR outputs. The same shape model can still make a systematic mistake. The exact sensitivity numbers refer to one fixed pair of rasters. Recomputing the model on a changed image is a different test.

## A second test on unopened scans

On [741 fields from two new series](benchmarks/results/engineering/), the table profile caught a real tenfold discrepancy that both readers missed. It also supported a planted **5.87** where the scan reads **5.37**. The model's templates can favor the wrong reading even when a small proof checks out.

The profile raised 90 correct alerts and no false alerts on 148 planted errors, with 456 abstentions across all fields. It missed the recall and coverage targets. AP reached .927, compared with .942 for PP-OCRv6. All 265 point-specific alerts in a separate deletion trial localized the missing mark, but missed 240 other points. [Check the blind sheets](benchmarks/engineering/blind/) · [Inspect all decisions](benchmarks/results/engineering/fields.jsonl)

## What the first study found

On 1,402 localized numbers in six publication series, the independent visual score ranked controlled errors at **.854 average precision**. The strongest single OCR comparator reached .851. The paired interval includes a loss. The original verifier flagged three of 32 real shared transcription discrepancies, with three false alerts. It missed all 12 shared discrepancies above the high-score threshold. These results rule out general claims of superiority or hands-off correction.

[See every decision criterion](benchmarks/results/README.md) · [Reproduce the tables](benchmarks/REPRODUCE.md) · [Inspect uncertain labels](benchmarks/results/reading-check/README.md)

[![InkProof's synchronized source, reconstructed number, and editable finding](docs/images/workbench.jpg)](https://nazeeh111.github.io/inkproof/)

## Inspect the research

| Resource | What you can check |
| --- | --- |
| [API and JSON schemas](docs/api/) | Local HTTP, Python SDK, replay and export |
| [Matched receipt comparison](benchmarks/locus/) | LOCUS and PARSeq did substantially better on 924 Tesseract claims |
| [Guarded review](docs/api/#optional-challenges) | Optional margin, opening and overlap checks |
| [Fort William](benchmarks/pressure/) | Six scans aligned to volunteer-derived measurements and a [prospective plan](benchmarks/boundary/PLAN.md) |
| [Placement and omission study](benchmarks/results/structure/) | Paired trials on 1,198 cell neighborhoods from 37 tables |
| [Prior work](docs/research/prior-art.md) | Related systems, 13 patent publications, and limits on novelty claims |
| [Differentiable registration](docs/research/inverse.md) | Why fitting blur and contrast can hide an error |
| [Published visual baseline](benchmarks/vfv/README.md) | Reproduce a word-level comparison and its sensitivity to thresholding |
| [Adoption](docs/adoption.md) | Two pilot designs and a working IIIF review export |
| [Registration experiment](docs/research/translation.md) | Five approaches to small positioning errors |
| [Benchmark protocol](benchmarks/PROTOCOL.md) | Scope, held-out rules and decision thresholds |
| [Document corpus](benchmarks/corpus/README.md) | 1,402 held-out fields from six publication series, annotation procedure and exclusions |
| [Layout checks](docs/layout.md) | Explicit claims about order, exponents, cells, connectors and structured data |

Research preview. This version focuses on dark, upright printed numerals. Handwriting, general diagram interpretation, mathematical equivalence and open-ended fact checking are outside the validated task. The source and every crop are sensitive if your input is sensitive. Keep exported evidence under the same access controls.

## Development

```sh
python -m pip install -e '.[dev]'
python -m pytest
python benchmarks/corpus/audit.py
```

The [CORD receipt test](benchmarks/receipts/README.md) has separate human annotation provenance and [CC BY 4.0 credits](benchmarks/receipts/NOTICE.md).

Code is [Apache-2.0](LICENSE). [Packaged typefaces](docs/fonts.md) and [source pages](benchmarks/corpus/README.md#reuse) retain their own licenses and credits.
