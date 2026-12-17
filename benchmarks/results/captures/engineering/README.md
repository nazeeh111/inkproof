# Two readers on the new series

These are the raw word-box readings for the [second, locked experiment](../../../FOLLOWUP.md). [Source catalog and exclusions](../../../engineering/README.md) · [Recognition code and weights](../../../extractors/README.md) · [Code freeze](https://github.com/nazeeh111/inkproof/tree/7c6e9f51c787074f8efea7f4d3e3e07a494c9ebf)

Each reader received only the image, identifiers and coordinates. All 741 fields from all nine pages are present. The only scoring inputs from this directory are [ppocr.jsonl](ppocr.jsonl) and [tesseract.jsonl](tesseract.jsonl). Never use the other engine to establish ground truth.

## Run record

After writing its ninth complete page the local PP-OCR process exited abnormally with a C++ recursive mutex error. The source hashes, page and field identities and completeness checks passed before scoring. A [full repeat](repeat.jsonl) with the same command exited normally and matched every output except elapsed times. Keep the first run for the study. From the repository root the following checks the match without any inference.

```python
import json
from pathlib import Path

root = Path("benchmarks/results/captures/engineering")
def readings(name):
    pages = list(map(json.loads, (root / name).read_bytes().splitlines()))
    assert len(pages) == 9 and sum(len(p["words"]) for p in pages) == 741
    for page in pages:
        del page["seconds"], page["load_seconds"]
    return pages

assert readings("ppocr.jsonl") == readings("repeat.jsonl")
```

To reproduce inference with the stored reads and then run the separate evaluator, use a new output folder.

```sh
python -m benchmarks.followup lock
python -m benchmarks.followup run benchmarks/engineering/pages.jsonl benchmarks/results/captures/engineering runs/new-series
python -B -S -m benchmarks.reproduction.table runs/new-series
```

The evaluator checks reconstructed trial identities, the two readings against the catalog, all 14 arm records, non-bootstrap metric values, the design of the page resampling and the five decisions. It does not independently draw the resamples. Add `--pr controlled table` to emit the threshold curve.
