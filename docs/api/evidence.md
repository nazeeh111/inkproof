# What do these pixels force?

Use [`inspect_evidence`](../../src/inkproof/evidence.py) to test a geometric statement on one source field. It takes no extracted text. For example, the first mark in a number can be too short to begin with a digit under the stated height model. That is a reason to inspect the scan. A stain or a broken digit could explain the same observation.

[Request schema](evidence-request.schema.json) · [Response schema](evidence.schema.json) · [OpenAPI examples](openapi.json) · [Source-bound tests](../../tests/test_evidence_contract.py)

| `kind` | Question | Extra inputs | Positive result |
|---|---|---|---|
| `leading` (default) | Must the first run of ink miss at least one required body row? | Optional `body` | `forced` |
| `runs` | Must there be at least this many runs of occupied columns? | `runs` from 1 to 32,768 | `forced` |
| `pattern` | Does a unique marked placement also have a sufficient ordered pattern of ink and paper? | `digits` from 1 to 20 | `forced` |
| `ownership` | Does only one placement survive if edge ink may belong elsewhere? | `digits` from 1 to 20, optional `rim` | `unique` |

An occupied column contains at least one ink pixel. A run is a maximal block of adjacent occupied columns. Two letters that touch can share a run. A single broken letter can make two runs.

## Try all four questions

The [OpenAPI document](openapi.json) includes complete request bodies. The `leading` and `pattern` examples share the [Birr 434 field](../../examples/434/crop.gray), encoded as a lossless PNG. Credit the [British Meteorological Office, 1873](../../benchmarks/birr-pairs/PROVENANCE.md). The `runs` and `ownership` examples use small synthetic controls. Run this from the repository root after installing InkProof.

~~~python
import json
from base64 import b64decode
from pathlib import Path

from inkproof.evidence import inspect_evidence

api = json.loads(Path("docs/api/openapi.json").read_bytes())
post = api["paths"]["/api/evidence"]["post"]
examples = post["requestBody"]["content"]["application/json"]["examples"]
for name, row in examples.items():
    args = row["value"].copy()
    source = b64decode(args.pop("source"), validate=True)
    result = inspect_evidence(source, **args)
    proof = result["evidence"] or {}
    print(name, result["status"], result.get("reason"), proof.get("observations"))
~~~

| Example | Expected result |
|---|---|
| `leading` | At a budget of two, 126 of 1,792 sites suffice. The nearest blank or full-height-start rival costs four conflicts. |
| `runs` | Two rows, five columns, one permitted conflict. Three ink sites and two complete paper columns cost seven samples and force at least two runs. |
| `pattern` | With three digits and a raised point, slot zero is the only fit at budget one. The minimum ordered disclosure costs 200 pixels. Set the budget to two and the fit stays unique, but the ordered proof becomes insufficient. |
| `ownership` | Only the leading position fits when the edge spot belongs to the number. Letting that ink belong elsewhere admits the unmarked alternative. The system abstains. |

For the same checks over HTTP, start `inkproof serve`. Send any `row["value"]` unchanged as UTF-8 JSON to `POST /api/evidence`. Include `Content-Type: application/json`, `X-InkProof: 1` and the body length. The [loopback restrictions](README.md#loopback-http) apply. The entire body, including base64, must fit within 48 MiB. A 200 response can document an abstention. Malformed input or an invalid option yields 400. A search resource limit is an error, separate from evidence of infeasibility.

## Fix assumptions before inspecting the result

- Supply the original page bytes in standard base64 to the HTTP route. Python also accepts a local path, a Pillow image or a two-dimensional `uint8` array. The reader uses upright grayscale, ignoring embedded PDF text.
- `page` starts at one. Rasterize PDFs at `dpi` from 50 to 600, default 180. `box` is a top-left-origin page rectangle `[left, top, right, bottom]` with the right and bottom edges excluded. Omitting it selects the entire page. The selected area is limited to 512 pixels wide, 160 high and 32,768 samples. All **inner coordinates** are relative to this crop.
- Set `levels=[ink, paper]` to two increasing byte values. Samples at or below the first level count as ink. Those at or above the second count as paper. Intermediate samples can change freely. Omit the levels for automatic contrast. Set `pale=true` for the pale-print estimate, which falls back to standard contrast if unavailable. Explicit levels and pale mode are mutually exclusive.
- `budget` is an inclusive count of disagreements with certain samples from 0 to 32,768, default 1. Repeated stored pixels count separately. The row frame and cutoffs stay fixed while alternative layouts vary.
- For `leading`, `body=[top, bottom]` selects a half-open band of mandatory rows in the crop. The default estimates this band from the certain ink. For `pattern` and `ownership`, choose `style="baseline"` (default) or `"raised"` to set the permitted point band. Only `ownership` accepts a nondefault `rim` from 0 to 512, default 1.

A point test admits one separated run per digit and at most one additional run for a point before a digit. Slot **−1** is absence, **0** is a leading point and **j** is a point after j digits. Trailing punctuation is outside this model. If you need a full attaining mask or a shared exposure model, use [point placement](inspection.md).

## Interpret a receipt

The outer record has `schema="inkproof.evidence/1"`, `kind`, `budget`, `status`, `origin` and `evidence`. An `abstain` result always carries a `reason`. The inner record may be null if the check stopped early. A `low_contrast` result stops the selected test before analysis. Insufficient vertical extent can produce `short` for leading or pattern and `height` for ownership. When a proof is missing, keep the opposite reading unresolved too.

**Leading.** The `inkproof.leading/1` receipt gives the minimum `distance` to either a blank image or a first run spanning every body row. `interval` is a half-open column interval for a closest rival, or null for the blank rival. `edits` lists paid changes as `[x, y, ink_bit]` with one for ink. Free assignments can complete that rival. When the distance exceeds the budget, `samples` gives sufficient observations as `[x, y, gray]`. A lower bound on disclosure size appears alongside the actual count. Claim a minimum only if `minimum_proved` is true.

**Runs.** A forced `inkproof.runs/1` receipt gives the optimal counts of individual `ink` sites and whole-column `barriers`. Each barrier costs the crop height. For more than one requested run, `lower_bound` gives an occupancy witness. An insufficient result gives a `counterexample` with spans and a distance. **The runs receipt includes the entire crop** in `evidence.source` as base64 of raw grayscale bytes, even when few observations suffice. See [the count bound](../research/runs.md).

**Pattern.** After contrast selection, `fit` records the full-crop trial distances and spans, excluding masks. If no placement fits, several fit or the only fit is unmarked, the respective reasons are `outside_model`, `ambiguous` and `no_mark`. The ordered test runs only on a unique marked fit. Its `inkproof.disclosure/1` receipt uses `A` for any occupied column, `T` for ink outside the point zone and `P` for a complete paper column. The sequence must occur in order, with arbitrary skipped columns. On success the retained `ink` triples and `paper` columns force that sequence under all completions of the hidden pixels within budget. Each paper entry contains the column index and every byte from top to bottom. The minimum applies to this pattern alone. The placement interpretation still assumes the digit count, the separated runs and the point band.

**Ownership.** The `inkproof.ownership-envelope/1` receipt admits every possible ink component connected by eight-neighbor steps to the border strip. Compare `full` (all ink stays), `removed` (all suspect sites start as paper) and `envelope` (union over every partial attribution). In each table, `compatible` gives the positions within budget. A null trial distance denotes impossible geometry. Each finite envelope trial lists the certain dark sites `released` by one attaining layout. The `first` distances independently describe a full-height start or blank field under those same three conditions.

| Ownership outcome | What the comparison found |
|---|---|
| `original_outside` | Nothing fits the unaltered field within budget. |
| `ambiguous` | Several positions already fit the original. |
| `depends_on_ownership` | A rival enters the union if some edge ink can belong elsewhere. |
| `removal_outside` | The original and union each have a single placement, but the fully removed endpoint admits none. |
| `unique` | Both endpoints admit a fit. Only the reported position is possible across all assignments that admit a fit. An intermediate assignment could still admit none. |

## Bind the evidence back to the source

Preserve the input options and the complete outer record. `origin` binds the page, DPI, box and SHA-256 digests. For files and HTTP uploads, `file_sha256` covers the original bytes. For Pillow and NumPy inputs it covers the grayscale page. `page_sha256` and `crop_sha256` always cover raw grayscale bytes in row-major order. The crop digest should equal `evidence.sha256` whenever inner evidence exists. An image editor can produce identical raw pixels with a different file digest.

For the CLI, `inkproof evidence SOURCE` returns the outer record. Use `--kind` and the corresponding options. `--bare` returns only the inner evidence when present and otherwise retains the outer abstention. Before sharing even a small proof, inspect it for sensitive samples, original coordinates and the disclosed crop.

The independent checkers take the **inner** object. These commands check existing examples with the original grayscale bytes. The raw crop file is not an upload format.

~~~sh
python -I -S tools/check_leading.py examples/434/edge-stored.json --crop examples/434/edge-stored.gray
python -I -S tools/check_runs.py examples/434/runs-1.json --crop examples/434/crop.gray
python -I -S tools/check_disclosure.py examples/434/pattern-1.json --crop examples/434/crop.gray --minimum
~~~

The pattern checker requires a forced disclosure. For ownership, rerun the check with the supplied crop and options and inspect all three tables. The [offline schema registry](README.md#offline-validation) validates shape and status combinations. Recheck interval order, source dimensions, crop hashes, trial counts, actual fits and minimum claims separately. A structural check cannot establish that a mark belongs to the field or that any digit is correct.
