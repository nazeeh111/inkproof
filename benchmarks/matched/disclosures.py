"""Post-unsealing sparse evidence analysis on every Birr matched image."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

from inkproof.disclosure import minimum_pattern
from inkproof.exposure import tonal_band
from inkproof.positions import position_set
from inkproof.runs import force_runs
from tools.check_disclosure import check as check_pattern
from tools.check_runs import verify as check_run

from .evaluate import bind, require
from .extra import CAP, PAIR, SOURCE
from .predict import aperture, encode

EXAMPLE = "6d21b3e9b6415e7ab2973fbcbc5077a2"


def save(path, content):
    if path.exists():
        require(path.read_bytes() == content, "Changing output " + path.name)
    else:
        path.write_bytes(content)


def study(out, example, items):
    out.mkdir(exist_ok=True, parents=True)
    example.mkdir(exist_ok=True, parents=True)
    records = []
    for item in items:
        key = item["id"]
        with Image.open(SOURCE / "views" / (key + ".png")) as im:
            a = aperture(im)
        for k in (0, 1, 2):
            result = position_set(a, 3, budget=k, levels=tonal_band(a), style="raised")
            if k == 2:
                require(result["position"] == item["pred"]["free_all"], "Wrong correspondence")
            row = dict(
                id=key,
                k=k,
                full=result["position"],
                legacy="separation" in result,
                runs=None,
                capacity=None,
                pattern=None,
                position=None,
            )
            if result["levels"]:
                runs = force_runs(a, 4, levels=result["levels"], budget=k)
                check_run(runs)
                row.update(runs=runs["observations"], capacity=runs["capacity"])
                slot = result["position"]
                if slot is not None and slot >= 0:
                    proof = minimum_pattern(
                        a, 3, slot, zone=result["zones"]["point"], levels=result["levels"], budget=k
                    )
                    if proof["status"] == "forced":
                        check_pattern(proof, a.tobytes())
                        require(runs["observations"] <= proof["observations"], "Invalid minimum")
                        row.update(pattern=proof["observations"], position=slot)
                        if key == EXAMPLE:
                            check_pattern(proof, a.tobytes(), minimum=True)
                            save(example / "crop.gray", a.tobytes())
                            for base, data in (
                                ("pattern", proof),
                                ("runs", runs),
                                ("positions", result),
                            ):
                                save(example / f"{base}-{k}.json", (encode(data) + "\n").encode())
            require(not row["legacy"] or row["pattern"] is not None, "Missed existing witness")
            row["target"] = item["target"]
            row["high"] = all(
                item["ocr"][m]["text"] == item["ocr"]["ppocr"]["text"] != ""
                and (item["ocr"][m]["confidence"] or 0) >= 0.9
                for m in ("ppocr", "vision")
            )
            records.append(row)
    save(out / "sparse.jsonl", "".join(encode(r) + "\n" for r in records).encode())
    summaries = {}
    for k in (0, 1, 2):
        sample = [r for r in records if r["k"] == k]
        accepted = [r for r in sample if r["pattern"]]
        values = [r["pattern"] for r in accepted]
        summaries[k] = dict(
            all=len(sample),
            force_four=sum(bool(r["runs"]) for r in sample),
            capacity=dict(Counter(r["capacity"] for r in sample if r["capacity"] is not None)),
            unique_mark=sum(r["full"] is not None and r["full"] >= 0 for r in sample),
            unique_unmarked=sum(r["full"] == -1 for r in sample),
            legacy=sum(r["legacy"] for r in sample),
            forced_position=len(accepted),
            wrong=sum(r["target"] != r["position"] for r in accepted),
            equal_minima=sum(r["runs"] == r["pattern"] for r in accepted),
            high=sum(r["high"] for r in accepted),
            sites=[min(values), float(np.median(values)), max(values)] if values else [],
        )
    text = json.dumps(summaries, sort_keys=True, indent=2) + "\n"
    save(out / "sparse.json", text.encode())
    return summaries


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=PAIR)
    p.add_argument("--example", type=Path, default=SOURCE.parent.parent / "examples/434")
    args = p.parse_args()
    items, _, _ = bind(SOURCE, PAIR, CAP)
    print(study(args.out, args.example, items))
