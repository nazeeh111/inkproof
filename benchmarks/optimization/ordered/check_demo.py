"""Cross-check a public synthetic InkProof demo. No study panels."""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

from inkproof import disclosure, positions
from inkproof.frontier import minimum, solve

root = Path(disclosure.__file__).parent / "demo"
data = np.asarray(Image.open(root / "relay.png").convert("L"))
counts = Counter()
examples = []
for field in json.loads((root / "claims.json").read_bytes())["words"]:
    if not re.fullmatch(r"[0-9]+(?:[.][0-9]+)?", field["text"]):
        continue
    n = sum(c.isdigit() for c in field["text"])
    if n > 8:
        continue
    x, y, r, b = field["box"]
    crop = data[y:b, x:r]
    levels = positions._contrast(crop)
    if levels is None:
        continue
    area = positions._zones(crop <= levels[0], "baseline")
    if area is None:
        continue
    counts["crops"] += 1
    for d in (1, 2, 3):
        tokens = list(disclosure._tokens(crop, levels, area["point"], d))
        events = "".join(t[0] for t in tokens)
        for slot in range(n):
            word = disclosure._pattern(n, slot)
            old = disclosure._minimum(word, tokens, len(crop), d, False)[0]
            new, chosen = minimum(word, tokens, len(crop), d, True)
            assert old == new
            stats = {}
            solve(events, word, d, len(crop), stats=stats)
            counts[stats["route"]] += 1
            counts["queries"] += 1
            if new is not None:
                assert disclosure._distance(word, chosen) >= d
                assert sum(len(crop) if q[0] == "P" else 1 for q in chosen) == new
                if len(examples) < 3:
                    examples.append((field["id"], slot, d, new))
print(dict(counts), examples)
for d in (1, 3, 9):
    pattern = disclosure._pattern(20, 3)
    for noisy in (False, True):
        events = "".join((("TPT" if c == "T" else c) if noisy else c) * 10 for c in pattern)
        tokens = [(c, i, 0) for i, c in enumerate(events)]
        new, taken = minimum(pattern, tokens, 23, d, True)
        assert disclosure._distance(pattern, taken) >= d
        try:
            old = disclosure._minimum(pattern, tokens, 23, d, False)[0]
            assert old == new
        except ValueError as exc:
            old = str(exc)
        print(d, noisy, new, old)
