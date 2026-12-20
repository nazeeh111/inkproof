# Read a separator with local PP-OCRv6

Use this optional reader when a crop contains **2–6 ASCII digits** and you
know the digit count independently. It locates at most one internal comma,
period or middle dot. It makes no claim about the digits, the type of
separator or its numerical meaning.

Install the optional reader with `python -m pip install '.[reader]'`. Supply the local PP-OCRv6 small model from
the [extractor manifest](../benchmarks/extractors/fetch_models.py). The
constructor accepts its directory or the file `PP-OCRv6_rec_small.onnx`.
It verifies the pinned SHA-256 and never fetches a model.

The example below downloads only the pinned recognition model from the public manifest when called explicitly from a checkout. It does not upload the document. Cache the weights for offline use.

```sh
python benchmarks/extractors/fetch_models.py models --engine ppocr
inkproof read-separator benchmarks/gazette/blind/images/da6cb9d72642f66f53127b4c0a62881b.png --models models --digits 2
```

```python
from pathlib import Path
from inkproof.reader import SeparatorReader

reader = SeparatorReader("models")
images = Path("benchmarks/gazette/blind/images")
result = reader.read(images / "da6cb9d72642f66f53127b4c0a62881b.png", n_digits=2)
print(result["status"], result["slot"], result["slot_mass"])
```

Reuse the reader for other crops. For a box on a page, call
`reader.read(source, 3, box=[120, 60, 218, 98], page=1, dpi=180)`.
Coordinates are integer, top-left, half-open pixels on the upright page.
Pages start at one. Omitting the box uses the entire selected page.
InkProof loads local paths, bytes, Pillow images and 8-bit grayscale arrays
through its grayscale source loader. The reader ignores embedded PDF text.
`origin` records the page, box and source digest. The crop digest `sha256`
covers grayscale pixels.

## Interpret the result

- `slot=0` suggests no mark. A positive slot k suggests a mark after digit
  k. Count leading zeroes. Check `slot is None` to detect abstention.
- `slot_mass` gives every position's conditional mass in index order.
  `top_mass` gives its maximum and `entropy` uses nats. `top_slot` retains
  the unique model winner even if the reader withholds a suggestion.
- `log_mass` contains the original log mass per slot. Null entries have
  zero mass. `grammar_log_mass` is the natural log of total mass assigned
  to **all** admissible strings before conditioning. If no path qualifies,
  the total log mass, conditional distribution and winner are null.
- `status` is `suggested` or `insufficient`. The reader withholds a slot
  on zero grammar mass, ties, constant crops or failure of either caller
  floor. See `reason`. Both constructor options `min_top_mass` and
  `min_grammar_mass` are inclusive lower bounds from 0 to 1, defaulting
  to 0. Validate any operational cutoffs on separate examples.
- `greedy` contains unrestricted OCR text and glyph scores from the same
  model pass. Agreement with another PP-OCRv6 reading is circular evidence.
  Neither the greedy scores nor the conditional masses establish correctness.

## Which resizer should I use?

The default `resize="native"` uses OpenCV as in the original benchmark. Pass `resize="portable"` to the constructor or `--resize portable` to the CLI when you need an unambiguous definition of the resampling step. The portable variant uses integer numerators and denominators, maps cell centers, clamps at the border and rounds each channel once with half values rounded up. Both modes use a 48-pixel target height, the same padding, weights and decoder. Neither can guarantee identical floats or text on every CPU. Read the `settings.preprocess` field before comparing runs.

This is an observable difference in processing. Native resizing gave `1.7` on one CPU and `1.8` on another for the [same field](../benchmarks/gazette-confirm/blind/images/8a2d95948503faf7901f0e937a48ccd8.png). [An intervention with identical inputs](../benchmarks/reproduction/READER.md) restored the first reading on both. An exact resize can still preserve an OCR error.

## Reproduce a miss

The example above is the known [Gazette miss](../benchmarks/gazette/blind/images/da6cb9d72642f66f53127b4c0a62881b.png).
The print reads **1.4**. In the original arm64 Mac capture only 0.6932% of the model's mass fits the two-digit
grammar. Within that small fraction, 88.23% favors the incorrect unmarked
reading. Its unrestricted OCR text is `差`. The
[second crop](../benchmarks/gazette/blind/images/00ab88dcc0b346b5f7d9bf37c7fb80d3.png)
reads **3,55**. With three digits supplied, 99.9882% fits the grammar and
99.9916% of that mass correctly favors slot 1. These two replays check
implementation behavior. They cannot establish a safe cutoff.

```sh
INKPROOF_PP_MODELS="$PWD/models" python -m pytest -q tests/test_reader.py
```

The reader disables ONNX telemetry before loading the optional runtime and
uses one CPU thread for inference. Calls are serialized while setting and
restoring OpenCV's process-wide thread setting. The API returns a dictionary
in memory. It writes no source, prediction or model files.
