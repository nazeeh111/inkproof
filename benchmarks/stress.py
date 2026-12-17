"""Replay the selected punctuation contrast sweep in the verification engine."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from PIL import Image

from inkproof import verify

from .extractors.probes import compose

ROOT = Path(__file__).resolve().parent
SWEEP = ROOT / "extractors" / "sweep"


def read(name):
    return [json.loads(line) for line in (SWEEP / (name + ".jsonl")).read_text().splitlines()]


def run():
    counts = {}
    for page, truth in zip(read("pages"), read("truth"), strict=True):
        assert page["id"] == truth["id"]
        _, family, h = page["id"].split("-")
        image = Image.open(SWEEP / page["image"])
        absent = Image.new("L", image.size, 248)
        words = []
        blank = []
        strength = {}
        for field, target in zip(page["words"], truth["words"], strict=True):
            assert field["id"] == target["id"]
            word = dict(field, text=target["text"])
            words.append(word)
            strength[word["id"]] = target["strength"]
            if target["strength"] == 1:
                box = word["box"]
                absent.paste(
                    compose(
                        word["text"],
                        ROOT.parent / "src/inkproof/assets" / (family + ".ttf"),
                        int(h),
                        0,
                    ),
                    box,
                )
                blank.append(word)
        for source, claims in [(image, words), (absent, blank)]:
            for item in verify(source, claims, detail=False, embed=False).findings:
                alpha = strength[item["ids"][0]] if source is image else 0.0
                row = counts.setdefault(alpha, Counter())
                row[item["status"]] += 1
                row["proposed"] += int(item.get("suggestion") is not None)
    return counts


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True, indent=2))
