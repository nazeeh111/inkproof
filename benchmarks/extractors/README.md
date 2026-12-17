# Two recognizers, one missing decimal

The [relay worksheet](relay/relay.png) contains two entries in the Delay column with identical digits. The first has a faint decimal point. The second is an integer. Tesseract and PP-OCRv6 both returned `147` for both entries, with high scores.

| Row | Printed delay in ms | PP-OCRv6 reading · score | Tesseract reading · score |
| --- | ---: | ---: | ---: |
| A3 | `.147` | `147` · 1.00000 | `147` · 0.96 |
| B1 | `147` | `147` · 0.99999 | `147` · 0.96 |

Reading the first value as an integer changes it by a factor of 1,000. Both models transcribed the other 23 localized numbers correctly. In the 76 × 36 pixel crops, **46 pixels differ**. All differences are inside the 9 × 9 region `[736, 488, 745, 497)` on row A3, including antialiasing fringes. The largest difference is 67 grayscale levels out of 255. A reviewer can compare the two crops directly.

This is a **selected synthetic stress case**. The numbers describe a fictional calibration run. A development sweep varied punctuation strength, typeface and size until the engines missed the same mark. We placed one of those stimuli on this worksheet and ran both recognizers again. It illustrates a failure mode. Exclude it from any estimate of natural error rates. A faint spot in a real scan could be dirt, a period, or unrelated damage. Send uncertain marks for human review.

## Inspect without running OCR

Run these commands from this directory. For inspection, only Python 3.10+ and Pillow are needed.

```sh
python check_case.py relay
python -m unittest test_recognize
```

Turn either prediction file into the 24 claims for InkProof with `python to_claims.py relay/pages.jsonl relay/ppocr.jsonl > claims.json`. The command reads only the source pixels, coordinates and recognizer output. It passes no confidence values, votes or reference labels into the verifier. Both OCR files yield the same claim list.

The checker binds both recorded predictions to the same image, compares the crops, and requires the precise pattern of agreement errors. It reads [coordinates](relay/pages.jsonl), [ground truth](relay/truth.jsonl), [PP-OCRv6 results](relay/ppocr.jsonl) and [Tesseract results](relay/tesseract.jsonl). The latter file also records a separate full-page run with raw TSV. That run has additional errors. The table above describes only the fixed regions.

## Rerun the models

Use a clean Python environment, a Node.js runtime with WebAssembly SIMD, and about 40 MB for model assets. The source code keeps model weights separate. Only `fetch_models.py` needs network access to obtain them. It verifies SHA-256 before use. If access to a model host is restricted, place the exact files listed in [the manifest](fetch_models.py) in the model directory and run the same command to verify them.

```sh
python -m pip install pillow numpy opencv-python-headless onnxruntime
node --version
python fetch_models.py models
mkdir -p replay
cp relay/relay.png relay/pages.jsonl relay/truth.jsonl replay/
python recognize.py ppocr models replay/pages.jsonl > replay/ppocr.jsonl
python recognize.py tesseract models replay/pages.jsonl --full-page > replay/tesseract.jsonl
python check_case.py replay
```

The reference run used Apple silicon, Node.js 24.14.0, Python 3.12.13 with Pillow 13.0.0 for rendering and the Tesseract bridge, and Python 3.13.2 with Pillow 12.3.0, NumPy 2.5.2, OpenCV 5.1.0 and ONNX Runtime 1.29.0 for PP-OCRv6. Rounding and rasterization can vary. Compare the recorded PNG first. Timing varies with load.

To regenerate the worksheet from scratch, point `case.py` at the repository's `src/inkproof/assets` directory. For example, from `benchmarks/extractors` use the commands below. FreeType 2.14.3 with Pillow's basic layout engine produced the reference raster. The generator uses 4× oversampling and a mild Gaussian blur. The decimal in A3 receives 30% of the nominal ink contrast. In B1 the same advance is blank. The digits are byte-for-byte identical.

```sh
python case.py ../../src/inkproof/assets regenerated
python probes.py ../../src/inkproof/assets new-sweep
```

## Why this example was chosen

The [development sweep](sweep/) covers 720 controlled fields across four fonts, two sizes, 18 repeated numeric strings and five punctuation contrasts. Of 496 matching nonempty readings, 27 differed from the source. Among the 419 agreements with both scores at least 0.90, 17 differed from the source. Thirteen of those 17 were copies of the same leading decimal error. Two dropped a positive sign, and two replaced a thousands separator with a space. These are repeated probes, with extensive dependence across examples. Treat them as discovery data only. [Counts and confusions](sweep/summary.json) can be checked with `python summarize.py sweep`.

The antecedent to row A3 is `signs-Tinos-24`, row 12, column 4. The optional commands below replay the entire selection exercise on regenerated stimuli. Use the supplied images and predictions to audit the original selection if local font rendering differs.

```sh
python recognize.py ppocr models new-sweep/pages.jsonl > new-sweep/ppocr.jsonl
python recognize.py tesseract models new-sweep/pages.jsonl > new-sweep/tesseract.jsonl
python summarize.py new-sweep
```

## What each adapter sees

The input is one JSON object per page, with an image inside the manifest directory and top-left, half-open pixel coordinates. The optional `sha256` binds the original image. Coordinates refer to stored pixels before any EXIF transform. Alpha is composited over white. The loader rejects transcriptions and duplicate IDs. The recognizers receive only the cropped pixels. Neither receives another recognizer's prediction, a list of digits, a vocabulary constraint, or InkProof's preferred reading.

```json
{"id":"page-1","image":"page.png","words":[{"id":"field-1","box":[12,35,96,68]}]}
```

To produce a manifest from annotated JSONL, run `python coordinates.py < pages.jsonl > boxes.jsonl` next to the original file. Preserve the relative image paths. The projection retains only page and field IDs, image path, optional image checksum and boxes.

Each output line has the page identifier, source checksum, engine version, settings, setup time, recognition time and every field's text and score. Empty outputs are retained. `load_seconds` repeats the one-time initialization duration for that process. `seconds` includes cropping, preprocessing, inference, decoding and any Python-to-Node transport. Input decoding, model checksum verification, optional full-page OCR and output serialization are excluded. Full-page timing is recorded separately. The coordinates provide localization assistance to both methods, so these results do not measure page segmentation or detection quality.

### PP-OCRv6 small

We use the [ONNX weights and digest distributed by RapidAI](https://github.com/RapidAI/RapidOCR/blob/v3.10.0/python/rapidocr/default_models.yaml), with a single CPU execution thread and one crop per inference. The adapter implements [recognizer preprocessing](https://github.com/RapidAI/RapidOCR/blob/v3.10.0/python/rapidocr/ch_ppocr_rec/main.py) directly. It resizes BGR pixels to 48 px high, keeps the aspect ratio, normalizes the tensor and pads it to at least 320 columns. See the [input shape](https://github.com/RapidAI/RapidOCR/blob/v3.10.0/python/rapidocr/config.yaml). The [greedy CTC decoder](https://github.com/RapidAI/RapidOCR/blob/v3.10.0/python/rapidocr/ch_ppocr_rec/utils.py) removes duplicate adjacent labels and blank frames. We report its arithmetic mean of retained frame maxima, rounded to five decimals. Missing marks contribute no term to that mean. A perfect displayed score can result from rounding. The adapter omits RapidOCR's detection, orientation and filtering stages.

### Tesseract English LSTM

The Node bridge uses [tesseract.js-core 7.0.0](https://github.com/naptha/tesseract.js-core/releases/tag/v7.0.0), which identifies its engine as `5.1.0-288-g2a9c1`, and [tessdata_best English](https://github.com/tesseract-ocr/tessdata_best/tree/e12c65a915945e4c28e237a9b52bc4a8f39a0cec). Crops shorter than 48 px are enlarged bicubically to 48 px high. All receive a 10 px white border, 300 dpi metadata and [single-line PSM 7](https://github.com/tesseract-ocr/tessdoc/blob/main/ImproveQuality.md). We trim outer whitespace and divide the native integer `MeanTextConf` by 100. Optional full-page mode uses PSM 3 on the original page, with no crop enlargement or border. The API and model hashes are pinned in `fetch_models.py`.

These two confidence scales describe different model internals. Treat 0.90 on each as an operational threshold for finding examples. Neither is a calibrated probability that every character is present.
