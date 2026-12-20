# The cell under the cover

[Play the three-step reveal](https://nazeeh111.github.io/inkproof/aberdeen.html#challenge) · [Inspect the scan](../../benchmarks/corpus/images/observatory-25.png) · [Source, selection and rights](../../benchmarks/corpus/README.md)

On page 25 of *The Observatories’ Year Book, 1922*, Table 15 gives Aberdeen's daily pressure extremes. Look at the **March minimum on day 13**. All three recognizers working on the identical crop read `028-0`. Both original screeners and [both later readers](../../benchmarks/results/reading-check/README.md) read `028·0`. They are model readers from the same family. The entire word occupies the half-open rectangle `[755, 2499, 836, 2525)` in a 2,856 × 3,606 image.

| Engine | Text | Word score | Evidence |
| --- | --- | ---: | --- |
| PP-OCRv6 small | 028-0 | 0.90375 | [Original capture](../../benchmarks/results/captures/primary/ppocr.jsonl) |
| Tesseract | 028-0 | 0.94 | [Original capture](../../benchmarks/results/captures/primary/tesseract.jsonl) |
| Apple Vision (later) | 028-0 | 1.00 | [Retrospective capture](../../benchmarks/results/vision/) |

A later [independent consistency check](../../benchmarks/results/jev/) also favored the dash. MiniCPM-OCR Jev scored `028-0` **0.97069** and `028·0` **0.93318** on this crop with a Tinos rendering of each string. Both passed the 0.5 cutoff. These two outputs are separate classifier scores. They need not sum to one. See [candidate row 375](../../benchmarks/results/jev/primary/scores.jsonl#L375) and [the extraction from the raw scores](../../benchmarks/jev/intersections.py). This was the single high-scoring PP–Tesseract punctuation discrepancy beyond spacing or mark height, out of 658 high agreements. The original verifier abstained. The table method was developed with this case.

The PP-OCR score for the dash alone was **0.58436**. The word average hides that weakness. A regular expression for unsigned decimals can flag the dash too. See [the comparison with format and confidence checks](../../benchmarks/results/alternatives.md). The verification question is what the source supports at that position.

## Remove the target before estimating the mark

The [input to this step](boxes.json) contains rectangles only. InkProof overwrites all 2,106 pixels of the selected field and excludes every overlapping box. It finds compact marks in other cells by their relative size, occupancy and position between taller components. Eleven marks across the row give a height trend. Thirteen down the column give a horizontal position trend. The two disjoint splits of those supporting marks predict centers of (814.71, 2513.41) and (814.50, 2512.93). Templates come from other fields.

Run from the repository root after installing the project. Produce the [forecast](forecast.json) before supplying any text.

~~~sh
inkproof forecast src/inkproof/demo/observatory-25.png examples/aberdeen/boxes.json observatory-25-r13c06 -o prediction.json
inkproof verify src/inkproof/demo/observatory-25.png examples/aberdeen/claims.json --table --exact-boxes -o checked.json -o checked.html
inkproof replay checked.json --source src/inkproof/demo/observatory-25.png --refit
~~~

Then compare `prediction.json` to the forecast inside the report. The standalone forecast also has a hash of the full masked page.

~~~python
import json
from pathlib import Path

before = json.loads(Path("prediction.json").read_bytes())
masked_digest = before.pop("masked_page_sha256")
after = json.loads(Path("checked.json").read_bytes())
field = next(f for f in after["pages"][0]["findings"]
             if f["ids"] == ["observatory-25-r13c06"])
assert before == field["evidence"]["forecast"]
print(masked_digest, field["status"], field["evidence"]["proposal"])
~~~

Separate tests substitute black, middle gray, white and random noise, add an overlapping field, and reverse input order. They require identical forecasts. The supplied rectangles remain an external source of information. The entire scan is embedded in the visual demonstration. Its reveal replays the experiment, which can be rerun independently with the commands here.

## Open the target

Only now check whether the small component is present, whether the predicted position is spatially consistent with the visible digits and whether the two held-out estimates agree on the direction of the comparison. The comparison replaces one separator. The digits play no part in its loss difference.

The tested compact point fits better than a short horizontal dash. It wins on all six probes. A 9 × 3 strip at `[810, 2512, 819, 2515)` suffices under every shared convex blend of these probes. Alternative registrations outside that set, another typeface or an atypical printing defect could change the outcome. Check [the mathematical scope](../../docs/research/window.md) before interpreting a certificate.

~~~sh
inkproof window checked.json observatory-25-r13c06 --certificate-only -o spot.json
python -I -S tools/check_window.py examples/aberdeen/window.json --witness examples/aberdeen/witness.json
inkproof demo --case aberdeen -o archive.html
~~~

**Literal and derived values must stay separate.** A note under the table says to omit the leading one for pressures above 1,000 mb, except for monthly means. A data model might interpret the reading as 1028.0 mb while retaining the printed `028·0`. InkProof does not validate the pressure or the observation.

## What this example can establish

The [original profile](../../benchmarks/results/README.md) abstained. This was one failure that drove the experimental table profile. It is a selected development example, with actual captured predictions on an original historical image. It is no estimate of future performance. A blinded review cannot turn previously inspected material back into a test set. Rendering and rounding can change small details across platforms. The packaged numerical results were computed on the recorded Mac environment. The [builder](../../tools/archive.py) refuses to reproduce the example if its assertion fails.
