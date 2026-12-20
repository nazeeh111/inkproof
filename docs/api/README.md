# InkProof API

[Check stroke evidence and border ownership](evidence.md) · [Local separator reader](../reader.md)

[Check point placement or mathematical scripts](inspection.md) · [Audit a sample of unreviewed fields](../review.md)

Use `verify` to check submitted readings against the rendered page. Use `audit` for the experimental table profile. Both return a [Report](report.schema.json) with normalized claims, findings and a separate review history.

[Loopback HTTP](#loopback-http) · [Claims and coordinates](#claims-and-coordinates) · [Review and export](#review-and-export) · [Pixel evidence](#pixel-evidence) · [Offline validation](#offline-validation)

## Check a page with Python

Run from the repository root after `python -m pip install -e '.[dev]'`. The [relay worksheet](../../examples/README.md#two-equal-readings) contains two readings of `147`. The known answer for A3 is `.147`. This example records an explicit reviewer decision for A3 and leaves B1 alone.

~~~python
from pathlib import Path
from tempfile import TemporaryDirectory

from inkproof import Report, refit, verify

source = Path("src/inkproof/demo/relay.png")
report = verify(source, source.with_name("claims.json"))
for finding in report.findings:
    if finding["ids"] in (["r3c2"], ["r5c2"]):
        print(finding["ids"], finding["status"], finding["reason"])

report.review(1, "r3c2", ".147")
with TemporaryDirectory() as directory:
    proof = report.save(Path(directory) / "proof.json")
    saved = Report.read(proof)
    print(saved.replay(source))
    print(refit(saved, source))

reviewed = saved.transcription()
rechecked = verify(source, reviewed)
print(report["summary"], rechecked["summary"])
~~~

On the bundled page, A3 is flagged and B1 is supported. After the edit, A3 becomes undecided because the point is faint. The original report still records the flag.

The temporary file disappears when the block ends. To retain evidence, use `report.save("proof.json")` or `report.save("review.html")` with a new file name. The [CLI](../../src/inkproof/cli.py) exposes the same check as `inkproof verify SOURCE [CLAIMS]`, with `--table` for `audit`.

## Loopback HTTP

Start `inkproof serve` in a separate terminal. [OpenAPI 3.1](openapi.json) contains a runnable [request](request.schema.json) with a lossless crop of A3. For a whole page, send the original file bytes in standard base64 without a data URL prefix.

~~~python
import json
from base64 import b64encode
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path

from inkproof import Report

page = Path("src/inkproof/demo/relay.png")
body = {
    "source": b64encode(page.read_bytes()).decode("ascii"),
    "claims": json.loads(page.with_name("claims.json").read_bytes()),
    "profile": "visual",
}
headers = {"Content-Type": "application/json", "X-InkProof": "1"}
with closing(HTTPConnection("127.0.0.1", 8765, timeout=120)) as connection:
    connection.request("POST", "/api/verify", json.dumps(body).encode(), headers)
    response = connection.getresponse()
    data = json.loads(response.read())
if response.status != 200:
    raise RuntimeError(response.status, data["error"])
print(Report(data).replay(page))
~~~

The server handles one request at a time on `127.0.0.1`. It accepts `Host` values of `127.0.0.1:8765` or `localhost:8765` with the actual listening port. If present, `Origin` must be `http://` followed by that exact host and port. The custom header guards POST requests. Any local process can supply it. Keep the service off shared networks.

| Route | Success |
| --- | --- |
| `GET /` | Workbench HTML with the initial demonstration or `--report` |
| `GET /api/health` | `{"version":"0.1.0"}` for a report produced by 0.1.0. The version comes from the initial report. |
| `POST /api/rank` | [Fixed alternative set](rank-request.schema.json) on one numeric field. Returns a [ranking](rank.schema.json), possibly undecided. |
| `GET /api/examples/{name}` | The packaged `relay`, `aberdeen`, `birr` or `wells` report with embedded pages and supplemental `example` metadata |
| `POST /api/verify` | A complete report with embedded pages and detailed evidence. The initial report stays unchanged. |

For example, `GET /api/examples/wells` returns a two-page report with `example.kind` set to `wells`. Look up the word IDs in `example.target` and `example.missed` to compare a detected discrepancy on the first page with a controlled error that received support on the second. The GET routes require no custom header.

The HTTP client above sets `Content-Length`. The entire request, including base64 and claims, must fit in 48 MiB. Use exact paths without query strings. Handled GET and POST failures return `{"error":"…"}`. A successful HTTP response can still contain flags and abstentions.

| Status | Check |
| --- | --- |
| 400 | JSON, source decoding, options, page selection or claims. Read the error for details. |
| 403 | Host, origin and the required `X-InkProof` value `1` on POST |
| 404 | Method, exact route and example name |
| 413 | Missing, zero, negative or oversized body length |
| 415 | POST requires `application/json` |
| 422 | The example could not be prepared or document processing failed. For uploads, try an unlocked PDF or a supported image. |

## Claims and coordinates

### Source files

Python accepts a local path, file bytes, a Pillow image or an H×W NumPy `uint8` grayscale array. Files can be PDF, PNG, JPEG, TIFF, WebP or BMP, up to 80 MiB. Images are oriented using EXIF and transparency is composited on white. A page can contain up to 35 million pixels, at most 25,000 along either side. The selected pages together can contain up to 90 million pixels.

### Claim formats

Pass a `Path` to read a UTF-8 claims file in Python. A plain Python `str` is transcription text. HTTP accepts decoded [boxed JSON](claims.schema.json) directly or a string containing a claims file. For a string, `format` defaults to `auto` and also accepts `json`, `tsv`, `alto`, `xml` and `txt`. Claims files and HTTP string claims have an 8 MiB limit.

- Tesseract TSV preserves original page numbers and reads words at level 5. ALTO XML uses `Page` dimensions and `String` rectangles in document order.
- Plain text uses estimated positions, one line per ink line, with a form feed between selected pages and up to 120,000 characters per page. If localization fails, supply boxes.
- Omitting claims or passing `None` (`null` over HTTP) uses the PDF text layer as untrusted input. Supply explicit claims for an image or a PDF without usable embedded text. Try `inkproof verify examples/text-layer/worksheet.pdf -o layer.html` to see an [embedded discrepancy](../../examples/README.md#a-pdf-with-a-hidden-text-layer).

### Boxes and IDs

The following claim describes both delay cells in the full relay image. The `order` relation asks whether their ink progresses down a column.

~~~json
{
  "size": [1180, 976],
  "words": [
    {"id": "r3c2", "text": "147", "box": [730, 465, 806, 501]},
    {"id": "r5c2", "text": "147", "box": [730, 593, 806, 629]}
  ],
  "relations": [{"kind": "order", "axis": "y", "ids": ["r3c2", "r5c2"]}]
}
~~~

- A box is `[left, top, right, bottom]` from the upper left. Right and bottom are exclusive. The first box covers `gray[465:501, 730:806]`. Omit `size` for rendered pixels. If `[width, height]` is given, coordinates may be fractional in those units. The engine scales each axis and rounds outward.
- Pass a word array or page object for one page. For several pages pass `{"pages":[…]}` with one record per selected page in selection order. Optional `page` numbers must match the original one-based indices.
- Each page accepts up to 4,000 words and 4,000 [relations](../layout.md). Each normalized word box must be nonempty and inside the page, with at most 1 million pixels. The per-page sum of word areas is capped at 40 million, counting overlaps.
- Keep numbers as literal strings, including leading zeros. Use `""` for an empty field. IDs must be unique and nonblank within the page. Omitted IDs become `w1`, `w2` and so on. IDs, text, optional labels and each of up to 16 alternatives have a 128-character limit and exclude C0 controls. The engine removes duplicate alternatives and repeats of the claim.
- `mode` defaults to `auto`. Use `number` for the digit and separator model, `text` for a short text comparison or `region` for a layout anchor. The numeric alphabet includes ASCII digits, space and `.,·+-−`. Explicit alternatives guide the test. Use `duel` to fix exactly two numeric readings.

### Options

| Option | Default | Effect |
| --- | --- | --- |
| `pages` | All | Select 1–50 distinct one-based page or frame numbers. Select a subset for longer documents. |
| `dpi` | `180` | Integer from 50 through 600. Controls PDF rendering. |
| `coverage` | Per page, initially false | Override every page to screen for unclaimed ink. An empty word list requires coverage. A clean screen cannot establish completeness. |
| `adapt` | `true` | Use unlabeled source marks for adaptation. Disabling it also disables table point forecasts. |
| `share_typography` | `false` | Pool typography across selected pages. Point forecasts use the target page. |
| `check_edges` | `true` | Inspect nearby signs and separators. A finding can retain `input_box` and expand its inspected `box`. Check ownership before editing. |
| `title` | File name or `Document` | Display title, up to 256 characters |
| `profile` | `visual` | HTTP only. `table` calls `audit` and records `settings.profile` as `table/1`. `guarded` calls `verify_guarded` and records `guarded/1`. The visual profile omits that key. |
| `embed`, `detail` | Both true | Python only. Control full-page images and detailed comparisons separately. CLI equivalents are `--no-embed` and `--compact`. |

`audit` also accepts `points="auto"` and `replicated=True`. The automatic check can use a withheld cell or a gap between digits. Inspect `comparison.models.fit` to see which test produced a point flag. The diagnostic `points` choices are `row`, `gap` and `off`. The server exposes only the profile choice for these settings.

Invalid claims usually raise `ValueError` in Python. File access and decoding can raise I/O or decoder exceptions. A completed check can return `abstain` for weak evidence. To surface findings in a shell pipeline, `inkproof verify --fail-on flag` exits 2 on flags. Use `--fail-on review` to include abstentions.

## Review and export

`report.findings` flattens the per-page lists. `summary.fields` counts words. `summary.observations` includes layout and coverage findings. Within each page, flags come first, followed by abstentions and supported findings. Use `page` and word `id` to record decisions. A finding's `key` identifies an observation, and its list position can change with review priority.

- `flag` signals a conflict worth reviewing. `abstain` leaves it unresolved. `supported` applies only to the tested hypotheses. `review_score` can be negative and has no probability interpretation.
- Check `evidence.basis`. A `field` relation compares strings (`transcript`). Other checks can use `ink_geometry` or `pixels`. An `unclaimed` finding has no word IDs. A `point` flag addresses punctuation alone. `proposal` is a candidate reading, and `suggestion` can remain null even when a rival wins.
- `report.review(page, id)` keeps the original. Passing a third string records an edit. `undo()` and `redo()` append events to the shared history. A new decision clears the redo stack. The latest active decision for each word wins. Python accepts journal entries up to 256 characters. Keep edits within the single-line 128-character claim limit for resubmission.
- `transcription()` exports fresh claims with active edits, original normalized coordinates and unchanged relations. Review any separately asserted field values. Run a new verification with the same page selection, DPI and profile to assess edits. The live workbench's recheck uses one rendered page as a fresh image.
- The workbench keeps decisions in memory until export. Verification JSON and interactive HTML preserve the history. HTML requires embedded pages. Corrected claims omit the evidence and history. The [IIIF example](../../examples/iiif_review.py) exports comments about original flags.

**Handle every export as sensitive.** Page images, reconstructions, crop pixels, labels, donor locations and reviewed values can reveal source material. `embed=False` still permits witnesses. `detail=False` still permits full pages and table forecasts. Neither option provides redaction.

## Pixel evidence

A [comparison](comparison.schema.json) can appear under `finding["evidence"]["comparison"]`. A [witness](witness.schema.json) carries the source, A and B planes in that order, each encoded as standard base64 of row-major 8-bit luminance. Its `box` is the comparison frame on the page. The strongest pixel and patch intersection use offsets within that frame.

~~~python
from inkproof import duel, inspect_window, sufficient_window

pair = duel("src/inkproof/demo/relay.png", [730, 465, 806, 501], "147", ".147")
print(pair["status"], pair["preference"])
result = sufficient_window(pair, tolerance=0, diagnostics=True)
if result["status"] == "certified":
    print(result["window"], result["lower_area"], result["upper_area"])
    print(inspect_window(pair, result["window"])["status"])
else:
    print(result["reason"])
~~~

`duel` accepts optional `context_boxes` on the same page for unlabeled typography fitting. Its decision can be `a`, `b` or `abstain`. The nominal gap is the sum of squared errors for A minus that for B. Preference `1` favors B, `-1` favors A, and `0` is a tie. A nominal preference can coexist with an abstention. `stable` requires the same strict preference at nominal registration, four shared half-pixel shifts and a shared blur.

The [relay witness](../../examples/relay/witness.json) has gap 35,710. Erasing its strict preference takes at least four carefully chosen source-pixel replacements (`flip_pixels`). A square of side two suffices (`flip_patch.side`). Pinning 12 well-chosen pixels preserves the preference for any replacement of the rest (`pin_pixels`). Those values hold for the fixed nominal pair. `envelope.uniform_flip_pixels` gives the minimum failure count across the six probes.

### What a window certifies

The [search and inspection results](window-result.schema.json) concern fixed templates. Inside the proposed rectangle each observed luminance can vary by the integer `tolerance` from 0 through 255, clipped to byte range. Outside it every luminance can vary independently over that full range.

- A [certificate](window.schema.json) proves strict preference under every shared convex blend of the six template pairs using the declared rounding rule. `lower_area` is the exact minimum for the six probes. `upper_area` suffices for all shared blends. Equality proves minimum area. The certificate alone proves sufficiency.
- Search abstains for a missing detailed pair, a tie, a frame exceeding 512 pixels on either side or 16,384 pixels in area, a failed probe or an inconclusive mixed bound. `inspect_window` takes an absolute page rectangle and can return a `counterexample` with an adverse completion of the full frame. `inconclusive` leaves the blend question open.
- The [15-pixel example](../../examples/relay/window.json) includes both fitted templates. Fitting could use more of the page. The bound cannot establish an intended reading, authenticate the scan or predict a refit. See the [derivation](../research/window.md).

Check the bounds with standard Python. Adding `--witness` also checks the frame, labels, templates and disclosed crop against the full witness.

~~~sh
python -I -S tools/check_window.py examples/relay/window.json --witness examples/relay/witness.json
~~~

### Forecasts and transfer tests

`predict_mark(source, boxes, target, page=1, dpi=180)` accepts a [map of pixel boxes](boxes.schema.json) without readings. It whites out the entire target and excludes overlapping fields. A [forecast](forecast.schema.json) can abstain or predict a mark conditional on the supplied geometry. The two `half_ink` arrays hold little-endian float32 ink values in row-major order over the predicted aperture. The standalone record adds `masked_page_sha256` after hashing the prediction. See the [Aberdeen example](../../examples/aberdeen/README.md) for the before-and-after comparison.

`transfer_test(source, claims, first, second)` needs one page and two disjoint, equally sized fields with identical literal claims and different pixels. The [four conditions](transfer.schema.json) refit the visual verifier with fixed claims while changing only differing pixels. `difference_box` is local to either field. [The relay results](../../src/inkproof/demo/intervention.json) measure sensitivity on this example. No OCR engine reruns.

## Offline validation

Keep the schema files together. The [shared types](types.schema.json) and sibling references resolve locally using the registry below. The `$id` identifiers require no network access. Use Draft 2020-12 and the development dependencies.

~~~python
import json
from pathlib import Path

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

schemas = {p.name: json.loads(p.read_bytes()) for p in Path("docs/api").glob("*.schema.json")}
registry = Registry().with_resources(
    (s["$id"], Resource.from_contents(s)) for s in schemas.values()
)
validator = Draft202012Validator(schemas["witness.schema.json"], registry=registry)
validator.validate(json.loads(Path("examples/relay/witness.json").read_bytes()))
~~~

The schemas check structure. The request schema also rejects unknown option names that the current server may ignore. Use integer JSON tokens for integer options. The runtime checks decoded data, byte budgets, coordinate ordering, references, history and arithmetic. `Report.read` checks the report format marker only.

| Check | Evidence |
| --- | --- |
| `inkproof.witness.replay(witness, page)` | Recompute fixed-pair metrics and, with an optional grayscale array, match the patch to its page. |
| `report.replay(source)` | Match source bytes, page rasters and normalized claim hashes, replay available witnesses and check journal consistency. Omitting the source requires embedded pages and skips the original file check. |
| `refit(report, source)` | Replay, regenerate findings with recorded settings and compare the summary and observations. Original inputs should be retained separately. Review decisions, titles and supplemental metadata stay outside this comparison. |

[Replay and refit results](replay.schema.json) count the witnesses actually checked. Zero is possible for a compact report. `source.sha256` covers file bytes, or grayscale bytes for Pillow images and NumPy arrays. Page `sha256` covers rendered grayscale bytes. `claims_sha256` covers `page`, `size`, `words`, `relations` and `coverage` using [canonical JSON](../../src/inkproof/report.py). These digests allow consistency checks. They confer no authority on whoever supplied the report.

Run `python -m pytest -q tests/test_contracts.py` to check the schemas, public examples and rejection cases.

## Inspect an opening in a printed digit

Use `from inkproof.opening import opening_certificate`. The input is the complete `finding["evidence"]["comparison"]` for an aligned substitution of exactly one digit. Optionally supply `page=` with the original page’s grayscale array to replay the witness against the source. `shared=False` omits the second graph restricted to paths also predicted as paper by every tested rival.

The [two well examples](../../examples/wells/) include a worked case and counterexamples. The function raises `ValueError` on an incompatible comparison. A zero path count is inconclusive. The result never changes a review status. The [standalone checker](../../tools/check_opening.py) verifies the count, crossings and sensitivity on the supplied planes. Check font provenance separately with the SDK.

```python
import json
from pathlib import Path
from inkproof.opening import opening_certificate

pair = json.loads(Path("examples/wells/comparison.json").read_bytes())
proof = opening_certificate(pair)
print(proof["box"], proof["k"], proof["shared"]["k"])
```

The CLI equivalent is `inkproof opening wells.json wsp887-144-r14c04 --page 2 -o paths.json` after `inkproof demo --case wells -o wells.json`. An unsuitable comparison exits 2. Missing words and invalid inputs exit 1.

## Optional challenges

Use `from inkproof.guard import verify_guarded` with the same arguments as `audit`, `inkproof verify --guarded`, or the **Guarded** profile in the local workbench. This later profile is separate from both registered verifiers in the first two studies. Inference runs all table checks before applying the following challenges.

* **Margin**. Where the crop hides faint punctuation, changing the extent by one pixel of white paper can reveal an isolated impression inside the original rectangle. Require exactly one new faint mark and identical locations and shape classes for all old slots. The test compares a mark with blank paper using seven fonts at six settings. It flags if at least two erasures are necessary within the fixed model, otherwise abstains. Dust may still win this test. See [mark evidence](../research/marks.md).
* **Opening**. A supported digit with an enclosed region can be challenged by open paths visible in the source. The closed and open interpretations must meet strict cross-font tests. The verifier withdraws support and makes no edit. [Conditions and failures](../../benchmarks/openings/)
* **Ownership**. A supported relation can depend on a neighbor's ink inside overlapping boxes. Remeasure after excluding components without unshared foreground. Conflicting remeasurements withdraw support. A table rule crossing both words can defeat the test. [Transfer test](../../benchmarks/results/ownership/)

For word changes inspect `evidence.challenge`. It includes `original_status`, `original_score`, `original_reason`, an `alternative`, a `kind` and the local `test`. The earlier comparison still describes the original table decision. A layout change has `evidence.ownership`. No challenge creates a suggested edit or converts a flag or abstention to support. `detail=False` omits certificate planes from the output, though the guarded method still computes the detailed table fit internally. `refit` compares the regenerated findings, including challenges. Replay alone checks available underlying witnesses and journal structure. Use the dedicated checkers for additional certificates. Example metadata and native scores stay outside inference and refit.

## Replication and sensitivity

Use `from inkproof.samples import sample_bounds` on one detailed comparison. A page array binds the comparison to that source and detects exact replication on the whole page. A specified `repeat=(sx,sy)` ties equal values on the corresponding grid. `limits=(lo,hi)` restricts replacement shades. Both default to ordinary byte values on an unreplicated page. See [mathematical scope, validation and CLI options](../research/samples.md).

For example, `inkproof samples birr.json quarter-18-r03c08 --limits 216 216` provides a standalone record of the number of paper-colored edits needed to remove the preference. Check this JSON with `python -I -S tools/check_samples.py FILE`. The `lower` bound certifies survival up to one fewer changes, the optional `upper` includes an explicit reversal, and the two need not coincide. One source tile can include many displayed pixels. No statistical independence is assumed.

## Compare your own numeric alternatives

Choose **Rank alternative readings** on a numeric finding in the local workbench. Enter two to twelve distinct readings, one per line. Leading zeros and spaces are retained. Leave the context option off for a separate font fit on this field. With it on, the workbench uses up to 48 nearby unlabeled boxes on the same page. No text is taken from those boxes. Page references in the new raster test are local to the single uploaded page. The result does not change a review decision.

~~~python
from inkproof.ranking import rank_numeric

test = rank_numeric(
    "src/inkproof/demo/relay.png", [730, 465, 806, 501],
    ["147", ".147", "1.47", "14.7"],
)
print(test["decision"], test["minimum_changes"])
~~~

~~~sh
inkproof rank src/inkproof/demo/relay.png 147 .147 1.47 14.7 --box 730 465 806 501 -o rank.json
python -I -S tools/check_rank.py rank.json
~~~

In a closed comparison every supplied hypothesis may be wrong. The [example](../../examples/relay/rank.json) returns a strict preference for `.147` against all three rivals. Each fit uses the same full frame and physical perturbations. A decision requires a unique lowest nominal squared loss, adequate segmentation, a consistent number of digits and a strict preference after any one sample edit under every shared blend of six registrations against every rival. A tie, insufficient separation, changing the number of digits, or unreliable alignment forces abstention. The nominal order is still available when possible. The checker verifies the winning arithmetic against all saved rivals. It does not recompute alignment, confirm that all plausible readings were nominated or establish their correctness.

On [Birr](../../examples/birr/rank.json) the generic font fit favors the three bare digits, but fails both the alignment and stability requirements. The separate table comparison uses the page’s raised points and flags a possible omission. Both results should remain visible to the reviewer. Selecting only the more confident result after looking at the answer would invalidate an evaluation.

For `POST /api/rank` send the usual JSON base64 source and header, one `box` and `readings`. Optional `context_boxes` may specify up to 400 additional boxes, without labels. Each rectangle must fit a 512-pixel side and 16,384-pixel area. The total limit is 2 megapixels. Use `page` and `dpi` for multi-page inputs. `adapt=false` disables document adaptation. `detail=false` omits the proof rasters, like the CLI’s `--compact`. The CLI returns 2 on abstention and 1 on invalid input. [Request](rank-request.schema.json) · [Response](rank.schema.json) · [Sample proof](samples.schema.json)


## Auditing the unreviewed set

Use [Spot check](../review.md) to lock a tolerated number of unseen discrepancies before random sampling. The [optional report property](spotcheck.schema.json) stores the scope, original page and claim digests, selected IDs, draw indices and outcomes. Use `inkproof spotcheck report.json` or `inkproof.spotcheck.check_review(report)` to validate the history. The general `Report.replay` method covers the earlier pixel evidence and ordinary edit history. It leaves supplemental spot checks to the dedicated verifier.
