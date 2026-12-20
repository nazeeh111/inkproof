# Inspect a decimal point or a script mark

These checks use the ink in specified boxes. Neither takes a proposed transcription. Keep the original page and choose the boxes and assumptions before looking at the result.

| Question | Python | Local POST | JSON contracts |
| --- | --- | --- | --- |
| Where can a point fit among a known number of digits? | `inspect_point` | `/api/positions` | [Request](positions-request.schema.json) · [Receipt](positions.schema.json) |
| Does the right mark sit above, below or level with the left one? | `inspect_script` | `/api/script` | [Request](script-request.schema.json) · [Receipt](script.schema.json) |

## Try the science record

Run from the repository root with InkProof installed. The [record](../../examples/science/record.png) has a measurement in the first row and a power below the table. The two boxes for the power meet at column 281 so they share no pixels.

~~~python
from pathlib import Path

from inkproof.inspection import inspect_point, inspect_script

page = Path("examples/science/record.png")
point = inspect_point(page, [526, 360, 626, 396], digits=4)
print(point["status"], point["compatible"])  # unique [1]

power = inspect_script(page, [222, 684, 281, 727], [281, 676, 323, 705])
print(power["status"], power["position"])  # bounded super
print(power["lower"]["fraction"], power["upper"]["fraction"])
# [6203, 6936] [26223, 28400]
~~~

The only compatible point comes after the first digit. The right mark in the second check sits high enough for the `super` label. Neither result identifies the characters or establishes what the expression means.

Both Python functions accept a [local source](README.md#source-files) and return a dictionary. Pass `page=1` for the first page or frame and `dpi=180` for the default PDF render. DPI must be an integer from 50 through 600. Use integer pixel coordinates on the upright rendered page. Each box is `[left, top, right, bottom]`, measured from the upper left with right and bottom excluded.

## Make the same calls over HTTP

Start `inkproof serve` in another terminal. This example sends the full page, so the coordinates and origin hashes match the Python calls above.

~~~python
import json
from base64 import b64encode
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path

source = b64encode(Path("examples/science/record.png").read_bytes()).decode("ascii")

def inspect(route, **options):
    body = json.dumps({"source": source, **options}).encode("utf-8")
    headers = {"Content-Type": "application/json", "X-InkProof": "1"}
    with closing(HTTPConnection("127.0.0.1", 8765, timeout=120)) as connection:
        connection.request("POST", route, body, headers)
        response = connection.getresponse()
        result = json.loads(response.read())
    if response.status != 200:
        raise RuntimeError(response.status, result["error"])
    return result

point = inspect("/api/positions", box=[526, 360, 626, 396], digits=4)
power = inspect("/api/script", base=[222, 684, 281, 727], operand=[281, 676, 323, 705])
print(point["compatible"], power["position"])  # [1] super
~~~

The [OpenAPI examples](openapi.json) use lossless PNG crops with coordinates relative to each crop. For your own upload, send standard base64 of the image or PDF bytes without a data URL prefix. The client above sets `Content-Length` automatically. The entire JSON body must fit in 48 MiB.

Use the exact path without a query string. The server accepts `127.0.0.1` or `localhost` with its listening port. An `Origin` header, if present, must equal `http://` followed by that exact host and port. Keep the server local. Both endpoints return detailed receipts, including on abstention. Fields such as `claims`, `detail` and unknown options are rejected.

| HTTP status | What to check |
| --- | --- |
| 200 | Read `status` and `position` before acting on a result. |
| 400 | Read `error` for malformed JSON, base64, source, geometry, options or computational limits. |
| 403 | Check the host, origin and required `X-InkProof: 1` header. |
| 404 | Check the path and method. |
| 413 | Supply a positive body length of at most 50,331,648 bytes. |
| 415 | Use `application/json`. |
| 422 | The document could not be processed. Try an unlocked PDF or a supported image. |

## Read a point receipt

Supply a single `box` up to 512 pixels wide, 160 high and 32,768 pixels in area. Use `digits` from 1 through 20. The count excludes the point. Each digit must occupy a separate run of columns crossing the central body rows. A point needs its own run in the chosen vertical zone. This model can fail for touching characters, clipped digits or unrelated ink.

| Option | Default | Meaning |
| --- | --- | --- |
| `style` | `"baseline"` | Use `"raised"` for a mark printed higher on the line. |
| `budget` | `1` | Allow 0–32,768 disagreements with certain pixels over the whole crop. |
| `levels` | Automatic | Choose integer levels `[a, b]` with `0 ≤ a < b ≤ 255`. Values at or below `a` are ink, those at or above `b` are paper. |
| `pale` | `false` | Estimate a band for pale print. Omit explicit levels when true. |
| `drift` | Omitted | Let every pixel strictly between the levels vary independently. An integer selects the shared cutoff model below. |

A **slot** of `-1` means no point. Slot `0` means a leading point. Slot `j` means a point after `j` digits. The last slot is `digits - 1`, so a trailing mark is outside the model. Test explicitly for a null position because zero is a valid answer.

| `status` | `reason` | Interpretation |
| --- | --- | --- |
| `unique` | `only_compatible_position` | Exactly one slot fits the budget. Its number appears in `position` and `compatible`. |
| `abstain` | `ambiguous` | Two or more slots fit. Keep the whole `compatible` list. |
| `abstain` | `outside_model` | No slot fits. Check the crop, digit count and assumptions. |
| `abstain` | `low_contrast` | Automatic levels were unavailable. `levels` is null and `trials` is empty. |
| `abstain` | `short` | The registered ink height is under seven pixels. The receipt includes levels and no trials. |

All abstentions have a null `position`. Once registration succeeds, `zones` records the fixed row intervals and point width limit. `uncertain` counts pixels strictly between the original levels. Each entry in `trials` gives the minimum disagreement count `distance` for a slot. A null distance means the geometry is impossible and `spans` is empty. A finite distance includes half-open column spans and one attaining `mask`. Decode its base64 as row-major bits, most significant bit first, with 1 for ink. Discard padding after `width × height` bits. A unique marked slot may also include `separation`, with ink anchors and paper columns that rule out rivals. All of these coordinates are relative to the crop.

### Check sensitivity to a shared cutoff

For `drift=g` from 0 through 127, a single integer cutoff `q` ranges from `a + g` through `b - 1 - g`, inclusive. Each pixel can use a cutoff within `g` of `q`. Ink includes equality. **Zero requires one common cutoff.** Omitting `drift` or passing null selects independent ambiguity.

~~~python
from inkproof.inspection import inspect_point

for drift in (None, 0, 2):
    receipt = inspect_point(
        "src/inkproof/demo/quarter-18.png", [1213, 1325, 1269, 1357], 3,
        style="raised", pale=True, budget=2, drift=drift,
    )
    print(drift, receipt.get("thresholds"), receipt["compatible"])
~~~

On this [Birr scan](../../src/inkproof/demo/NOTICE.md), the pale band is `[172, 190]`. Independent ambiguity admits slots `[0, 1]`. A common cutoff in `[172, 189]` leaves only slot `1`. With drift of two, the common range is `[174, 187]` and both slots fit again. The stronger conclusion depends on the assumption of uniform exposure.

A shared cutoff requires a nonempty range. For a registered crop, the number of possible cutoffs times `width² × (height + digits)` must be at most 300,000,000. Reduce the field or narrow the range if this limit is exceeded.

The independent receipt has schema `inkproof.positions/1`. The shared version, `inkproof.exposure/1`, adds `drift` and, when levels exist, `thresholds`. After registration each trial includes the independent `free_distance` and an attaining `threshold`, both null for impossible geometry. Each `cover` entry is `[first, last, lower_bounds]` for an inclusive cutoff interval, with one bound per slot in trial order. Together the intervals cover the full range. `level_classes` counts distinct cutoff regions and `interval_solves` counts intervals examined.

## Read a script receipt

Use a `base` box on the left and an `operand` box on the right. The base's right edge may equal the operand's left edge. Each box can contain at most 32,768 pixels and the total vertical span must fit in 512 pixels.

Here `levels` is an **inclusive range of shared cutoffs**. It defaults to `[80, 176]` and allows `0 ≤ low ≤ high ≤ 254`. Equal endpoints fix a single cutoff. A pixel is ink at or below that cutoff. The `budget` of 0–4 changes, default 2, is shared across both boxes.

For every pair of ink pixels, score 1 if the operand pixel lies above the base pixel, ½ if they share a row and 0 otherwise. With `status="bounded"`, the `lower` and `upper` witnesses attain the exact minimum and maximum mean scores under the allowed cutoffs and edits. Each `fraction` is a reduced `[numerator, denominator]`. The heuristic label uses the entire interval.

| `position` | Condition |
| --- | --- |
| `super` | Lower bound at least 2/3 |
| `sub` | Upper bound at most 1/3 |
| `baseline` | Entire interval between 3/8 and 5/8 inclusive |
| null | No rule applies |

A bounded receipt can have **no label**. It still gives both witnesses, with a `threshold` and `insert` and `remove` lists for the base (`first`) and operand (`second`). These pixels use page coordinates `[x, y]`. The `distinct_thresholds` count covers threshold settings that yield distinct ink patterns.

If either mark can lose all ink, the receipt has `status="abstain"`, `reason="ink_may_disappear"`, a null position and no bounds. Inspect the boxes before interpreting this result.

## Keep and check the evidence

Each receipt contains sensitive crop pixels. In a point receipt, `source` is the raw grayscale crop in base64 and `sha256` covers its decoded bytes. In a script receipt, `boxes`, `crops` and `hashes` are ordered base first. Each crop uses one byte per pixel in row-major order without an image header.

The `origin` records the one-based page, DPI, original file digest and rendered grayscale page digest. A point receipt also records `origin.box`. When Python receives a Pillow image or grayscale array, `file_sha256` covers its grayscale bytes. Retain the original file and request options so you can repeat the inspection and match the digests.

The [offline registry](README.md#offline-validation) resolves all sibling schemas locally. Validate the request and the receipt separately. The server checks cross-field rules such as rectangle ordering, cutoff order and fit within the page. Checking receipt structure alone cannot establish that its evidence matches the source.

To save the two point examples from the command line, choose unused output names and run the corresponding standalone checker. They check the fixed levels and crop evidence. The optional `--crop` argument takes independently obtained raw grayscale bytes. A `low_contrast` receipt has no fixed levels to check.

~~~sh
inkproof positions examples/science/record.png --box 526 360 626 396 --digits 4 -o point.json
python -I -S tools/check_positions.py point.json

inkproof positions src/inkproof/demo/quarter-18.png --box 1213 1325 1269 1357 \
  --digits 3 --style raised --pale --budget 2 --drift 2 -o birr-drift.json
python -I -S tools/check_exposure.py birr-drift.json --tonal-band
~~~

Run `inkproof script examples/science/record.png --base 222 684 281 727 --operand 281 676 323 705` to print the script receipt. Both CLI commands return success for a completed inspection, including an abstention.
