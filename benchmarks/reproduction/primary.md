# Replay the primary InkProof ledger

Start at the root of a checkout containing the original primary captures and ledger. The frozen source archive predates these results. Supply the same capture files separately if working directly from that archive. The commands below rerun the verifier and its fixed-box comparisons. They reuse OCR captures and do not compute performance metrics or refit VFV.

The original environment used CPython 3.12.13 on macOS arm64. In an activated Python 3.12 environment, the following installation matches the package versions in the replay environment.

```sh
python -m pip install -e . numpy==2.5.5 Pillow==13.0.0 scipy==1.18.1 opencv-python-headless==5.1.0.95 pypdfium2==5.13.0
```

Use a fresh destination. For POSIX shells, run the commands below from the repository root.

```sh
export PYTHONPATH=src OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
python -B -m benchmarks.study.lock
python -B -m benchmarks.study.run \
    benchmarks/corpus/pages.jsonl \
    benchmarks/results/captures/primary/ppocr.jsonl \
    benchmarks/results/captures/primary/tesseract.jsonl \
    replay-primary
```

Compare the ledger in Python to avoid platform-specific hash commands. The comparison checks all serialized fields, including continuous scores. Runtime metadata and timings are machine dependent. If only the bytes differ, the separate decision count helps locate which behavior changed.

```sh
python -B - <<'PY'
from hashlib import sha256
from pathlib import Path
import json

def load(path):
    raw = Path(path).read_bytes()
    rows = list(map(json.loads, raw.splitlines()))
    records = {(r["page"], r["track"], r["id"]): r for r in rows}
    assert len(rows) == len(records) == 4206
    return raw, records

a, reference = load("benchmarks/results/primary/fields.jsonl")
b, replay = load("replay-primary/fields.jsonl")
assert sha256(a).hexdigest() == "acb2fee0359c2717b3e500218b48ecd102515c6ef41e488ef8c4fd676a48ecbd"
assert reference.keys() == replay.keys()
changed = 0
for key, row in reference.items():
    columns = ["status", "suggestion"]
    if row["track"] == "controlled":
        columns += ["shifted_status", "shifted_suggestion", "unadapted_status",
                    "unadapted_suggestion", "closed_strict", "closed_tie", "closed_decision"]
    changed += any(row[k] != replay[key][k] for k in columns)
print("Rows with changed decisions or suggestions", changed)
print("Replay SHA-256", sha256(b).hexdigest())
assert changed == 0 and a == b
PY
```

| Input | SHA-256 |
| --- | --- |
| Frozen real catalog | `0fb04909e46d97b859d0e1048af1a73f1e08786160dea27a4bfd6974ceb8d056` |
| PP-OCRv6 capture | `47e3c31ef6e8151933aca6b47e7849fa4202ebb3303c1e9cb54d2fc056c09a40` |
| Tesseract capture | `854af3c6bd91e71896adab2d79f3efd949bbb6062b7fefddf7b07c00f97fbfab` |
