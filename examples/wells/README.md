# A missing point and a wrong verification

[Walk through both cases](https://nazeeh111.github.io/inkproof/wells.html#challenge) · [Source catalog](../../benchmarks/engineering/README.md) · [All 741 results](../../benchmarks/results/engineering/README.md) · [Detector before evaluation](https://github.com/nazeeh111/inkproof/tree/7c6e9f51c787074f8efea7f4d3e3e07a494c9ebf)

The [two original scans](../../src/inkproof/demo/wells.tif) are pages 120 and 144 of the USGS *Water-Supply Paper 887* by Leland K. Wenzel and Vinton C. Fishel, published in 1942. Grayscale pixels are identical to the two benchmark pages. Both examples were chosen after scoring. The contrast and opening experiments below were designed after seeing these errors. Results describe those particular images and choices.

## Page 120 · one number, two readers

The submitted value is the height of a measuring point above the land surface, in feet. At `[1529,1031,1559,1055)` both readers said **4**. The [printed entry](../../benchmarks/engineering/images/wsp887-120.png) says **.4**. A cluster of 22 black pixels changes the reading tenfold. The independent verifier flagged the missing point.

The [12-pixel certificate](caught-window.json) shows that a 4 × 3 rectangle from that mark determines the sign of the squared-error comparison under all shared blends of six fixed variants. Nine arbitrary pixel changes to the full observed comparison suffice for a tie or reversal of the nominal preference. Those numbers answer different questions. Neither resolves whether the mark is genuine punctuation or damage. [Scope and proof](../../docs/research/window.md)

### Change the ink, then the crop

The [contrast experiment](contrast/) changes only the black pixels of that component, at `[1529,1049,1534,1055)`. The six crops were read separately by the same local recognizers. Each InkProof call uses the whole first page with the original [PP-OCRv6 claims](claims.json) for its 82 selected fields. The comparison below keeps the claim **4** throughout. The padded pass exposes a one-pixel frame around the target alone. Every additional pixel is white.

| Point contrast | PP-OCRv6 small | Score | Tesseract | Score | InkProof, tight | InkProof, 1 px border |
| --- | --- | ---: | --- | ---: | --- | --- |
| 100% · original | 4 | .99934 | 4 | .39 | Flag | Flag |
| 80% | 4 | .99933 | .4 | .62 | Flag | Flag |
| 60% | 4 | .99937 | .4 | .62 | Flag | Flag |
| 40% | 4 | .99945 | 4 | .96 | Support | Flag |
| 20% | 4 | .99959 | 4 | .96 | Support | Flag |
| 0% · erased | 4 | .66204 | 4 | .96 | Support | Support |

For the two faint cases the table check on tight crops failed too. The low-contrast detector [discards components touching the boundary](../../src/inkproof/segments.py) to avoid borrowing ink from neighbors. The mark touches two edges. Adding 112 white pixels leaves its physical coordinates unchanged but moves it off the crop boundary. The signal reappears with a `faint` warning and no correction suggestion. The two- and four-pixel extensions gave the same flag pattern as the one-pixel extension. All results and altered-page pixel hashes are stored under `experiment` in the [case record](../../src/inkproof/demo/wells.json).

Only the first row measures an unmodified page. Neither engine's raw score is an error probability. The high-score agreements on faint points come from controlled interventions.

## Page 144 · a wrong but stable decision

The [source](../../benchmarks/engineering/images/wsp887-144.png) at `[1740,1619,1805,1645)` reads **5.37**. PP-OCRv6 scored its reading of 5.37 at .99931 and Tesseract at .96. The benchmark planted **5.87**. The table verifier supported the planted error. Its fitted 8 beat the 3 in pixel loss, and the [425-pixel sufficient rectangle](missed-window.json) proves that the sign stays the same under the specified uncertainty set.

Zoom into just the disputed digit. A very different test asks whether the white interior of an 8 is sealed off from the surrounding paper. In this crop there are **six disjoint open paper paths** reaching the edge. Six changes can seal all exits. Three disjoint paths also remain clear in every tested rendering of 3. Each crosses a pixel dark in every tested rendering of 8. This directly challenges the explanation selected by the loss. Damaged 8s can have open loops too. The argument is conditional and should lead to review.

The [original comparison](comparison.json) and [opening evidence](../../src/inkproof/demo/opening.json) are separate records. The latter includes the source digit, the fitted pair and seven typefaces under six settings. The later analysis leaves the original support decision intact.

## Check the evidence without installing InkProof

From a checkout, run the following commands with Python 3.11 or later. The optional pixel inspection prints all 48 corresponding probe values. The checkers require no network or numeric libraries.

```sh
python -I -S tools/check_window.py examples/wells/caught-window.json --witness examples/wells/caught-witness.json
python -I -S tools/check_window.py examples/wells/missed-window.json --witness examples/wells/missed-witness.json
python -I -S tools/check_opening.py src/inkproof/demo/opening.json --comparison examples/wells/comparison.json --inspect 1774 1628
```

The checks bind the supplied records to one another. To check them against the full original pages, install the project and rerun the model.

```sh
inkproof demo --case wells -o wells.html -o wells.json
inkproof replay wells.json --source src/inkproof/demo/wells.tif --refit
inkproof opening wells.json wsp887-144-r14c04 --page 2 -o openings.json
python -I -S tools/check_opening.py openings.json
```

To repeat the contrast trial, follow the [model preparation instructions](../../benchmarks/extractors/README.md). The last step rebuilds the tracked example files. Run this in a disposable checkout if you wish to compare bytes. Replace `runs/models` with the local model directory.

```sh
python tools/wells.py prepare runs/wells
python benchmarks/extractors/recognize.py ppocr runs/models runs/wells/coordinates.jsonl > runs/wells/ppocr.jsonl
python benchmarks/extractors/recognize.py tesseract runs/models runs/wells/coordinates.jsonl > runs/wells/tesseract.jsonl
python tools/wells.py package runs/wells
```

Regeneration requires the published outputs for the original crop and field decisions. Different versions of the font, image and numerical libraries can change their outputs. If something changes, inspect that discrepancy before relying on the rebuilt files.
