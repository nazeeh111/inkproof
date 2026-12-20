# Three readers, one raised point

[**Open the interactive scan**](https://nazeeh111.github.io/inkproof/birr.html#challenge)

On 4 January 1873 the Birr Castle observatory printed a midnight entry for *Tension of Vapour* in inches. PP-OCRv6, Tesseract and Apple Vision all returned **197**. The scan shows a small raised mark before the 1. Reading that mark as a decimal gives **0.197**, a thousandfold difference. The literal transcription in this catalog is `·197`. That is a choice of notation for a visible shape. No claim about the physical conditions that night follows from it.

| Recognizer on the same 50 × 26 pixels | Reading | Native word score |
| --- | ---: | ---: |
| [PP-OCRv6 small](../../benchmarks/results/captures/primary/ppocr.jsonl) | 197 | .99944 |
| [Tesseract LSTM](../../benchmarks/results/captures/primary/tesseract.jsonl) | 197 | .50 |
| [Apple Vision, revision 3](../../benchmarks/results/vision/primary.jsonl) | 197 | 1.00 |

The [selected scan](../../src/inkproof/demo/quarter-18.png) is half of a [historical spread](https://raw.githubusercontent.com/floriancochard/extract-data-from-paper/e7d866a9be8002a814dfe1586601a2a3d2873634/src/data/input/1873/1873-001.png). The first two readers ran in the initial study. Vision ran later. The two [additional blind model readings](../../benchmarks/results/reading-check/) both copied the point, one tentatively. Score scales differ. No score belongs to the omitted character. A field-format check could also challenge three unpunctuated digits in this column.

## Where the evidence comes from

1. Find `quarter-18-r03c08` in the [claim file](claims.json). The rectangle [1364, 994, 1414, 1020) is measured from the top left. Day one precedes the sampled rows.
2. The [table profile](../../src/inkproof/points.py) uses the digit geometry to locate an exposed gap. Sixteen reference marks on this page supply the competing point shape. The foreground under review must pass a shape check. The estimator fits a **gap**, unlike the [fully masked Aberdeen cell](../aberdeen/). The method sees surrounding digit positions in this field.
3. The observed mark occupies [1366, 996, 1370, 1000). The fixed comparison is 14 × 26 pixels. A positive gap favors the point over blank paper. The nominal gap is 50,065. A [12 × 16 rectangle](window.json) suffices to preserve the preference under arbitrary hidden pixel values for these two fitted renderings and their specified blends.
4. The full raster is exactly repeated in 2 × 2 tiles. Only four such tiles fall inside the 4 × 4 mark. In the comparison frame there are 91 replicated samples. Neighboring samples can also be correlated. We have no record of the scanner or its native optical resolution.

## Try to overturn it

The browser recomputes both losses as you change the selected samples. The underlying scan stays intact. The table shows the **fewest** changes under each model that can erase the strict preference for at least one permitted blend.

| Change allowed | Minimum | A successful edit | Signed gap after edit |
| --- | ---: | --- | ---: |
| [Individual stored pixels](samples-pixel.json) | 4 | Brighten four copies to 255 and shift ½ pixel right | −1,282 |
| [Tied 2 × 2 blocks](samples-grid.json) | 1 | Brighten block (684, 499) to 255 with the same shift | −1,282 |
| [Tied blocks, replace with estimated paper](samples-paper.json) | 2 | Set (684, 499) and (683, 499) to 216 without shifting | −2,287 |

Coordinates in the last two rows index the reduced grid. Pure white is brighter than the nearby paper. One change to the paper shade is insufficient even across a continuum of shared template blends. These are interventions on the final pixel comparison. They say nothing about how a recognizer or the full fitting process would react to a new file. See the [mathematics](../../docs/research/samples.md).

## Replay

From the repository root, after installing InkProof, run the following.

~~~sh
inkproof demo --case birr -o birr.json -o birr.html
inkproof replay birr.json --source src/inkproof/demo/quarter-18.png --refit
inkproof samples birr.json quarter-18-r03c08 -o grid.json
inkproof samples birr.json quarter-18-r03c08 --limits 216 216 -o paper.json
inkproof samples birr.json quarter-18-r03c08 --pixels -o stored.json
python -I -S tools/check_samples.py paper.json --witness examples/birr/witness.json
python -I -S tools/check_window.py examples/birr/window.json --witness examples/birr/witness.json
~~~

The last two commands use the Python standard library. The full replay verifies correspondence to the scan. `python tools/archive.py --case birr` rebuilds the example from the archived captures.

**Selection matters.** We chose this field after seeing all results. The original visual verifier abstained. The table profile flagged 37 of 135 submissions and abstained on the other 98. All 135 PP submissions differ literally from the scored labels on this particularly difficult page. Thirty-three point-only flags show the exact alternative. This gives no estimate of false alarms on clean fields. In a nearby field, `quarter-18-r11c08`, the two high-scoring readers omitted a point and the profile proposed a minus sign instead. See [all intersections, misses and disputed cases](../../benchmarks/results/vision/).

## A separate consistency test

The later [MiniCPM-OCR Jev comparison](../../benchmarks/results/jev/) gave 0.01489 to `197` and 0.00328 to `·197`. At the 0.5 cutoff both would go to review. Ranking only the two would favor `197`. These independent classifier outputs serve different purposes from OCR word scores. [Measured scores for this crop](../../benchmarks/results/jev/primary/scores.jsonl#L666)
