"""Post hoc: can cheaper signals already find the agreements under review?"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from .study.analyze import load, save
from .study.metrics import ranking
from .trials import NUMERIC


def analyze(directory, observations=None):
    data, _ = load(directory)
    capture = directory.parent / "captures" / directory.name / "ppocr.jsonl"
    raw = {
        (p["id"], c["id"]): c
        for p in map(json.loads, capture.read_text().splitlines())
        for c in p["words"]
    }
    rows = []
    for r in data["ppocr"]:
        entry = raw.pop((r["page"], r["id"]))
        if entry["text"] != r["claim"] or entry["confidence"] != r["confidence"]:
            raise ValueError("PP capture mismatch")
        if not r["agreed"]:
            continue
        claim = r["claim"]
        pattern = "".join("#" if c.isdigit() else c for c in claim)
        scores = {
            "inkproof": r["score"],
            "pp_word": 1 - r["confidence"],
            "pp_min_glyph": 1 - min(entry["glyph_scores"], default=0.0),
            "tesseract": 1 - r["other_confidence"],
            "invalid_literal": int(not NUMERIC.fullmatch(claim)),
        }
        if observations is not None:
            scores["audit"] = observations[(r["page"], r["id"])]
        rows.append({**r, "scores": scores, "pattern": pattern})
    if raw:
        raise ValueError("Extra PP words")
    count = Counter((r["page"], r["pattern"]) for r in rows)
    pages = Counter(r["page"] for r in rows)
    for r in rows:
        n = pages[r["page"]]
        similar = count[(r["page"], r["pattern"])] - 1
        r["scores"]["rare_format"] = 1 - similar / (n - 1) if n > 1 else 0.0

    def summarize(subset):
        if not subset:
            return {"n": 0}
        errors = [r["claim"] != r["truth"] for r in subset]
        methods = {
            k: ranking(errors, [r["scores"][k] for r in subset]) for k in subset[0]["scores"]
        }
        return {
            "n": len(subset),
            "errors": sum(errors),
            "methods": methods,
            "trials": [
                {
                    "name": name,
                    "alerts": sum(choose(r) for r in subset),
                    "true": sum(choose(r) and r["claim"] != r["truth"] for r in subset),
                }
                for name, choose in [
                    ("min_glyph_below_.9", lambda r: r["scores"]["pp_min_glyph"] > 1 - 0.9),
                    ("outside_grammar", lambda r: bool(r["scores"]["invalid_literal"])),
                    ("inkproof", lambda r: r["status"] == "flag"),
                ]
            ],
        }

    high = [r for r in rows if r["high"]]
    return {
        "all": summarize(rows),
        "high": summarize(high),
        "high_and_glyph": [
            {"cut": t, **summarize([r for r in high if r["scores"]["pp_min_glyph"] <= 1 - t])}
            for t in [0.8, 0.9]
        ],
        "valid": summarize([r for r in rows if not r["scores"]["invalid_literal"]]),
        "high_valid": summarize([r for r in high if not r["scores"]["invalid_literal"]]),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    arg = parser.parse_args()
    values = {
        name: analyze(Path("benchmarks/results") / name)
        for name in ("primary", "receipts", "sheets")
    }
    save(arg.output, values)
    for k, t in values.items():
        print(k, t["high"]["trials"], t["high_valid"].get("errors"))
