"""Reproduce the 15 small restraint checks on the five development fonts."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image

from inkproof import duel

from .trials import read_corpus

ROOT = Path(__file__).resolve().parent


def probes():
    catalog = ROOT / "sheets/dev/pages.jsonl"
    for page in read_corpus(catalog):
        if page["condition"] != "print":
            continue
        field = next(w for w in page["words"] if w["text"].startswith("-"))
        ascii_text = field["text"]
        unicode_text = "−" + field["text"][1:]
        with Image.open(catalog.parent / page["image"]) as image:
            for a, b in [
                (ascii_text, ascii_text),
                (ascii_text, unicode_text),
                (unicode_text, ascii_text),
            ]:
                view = duel(image, field["box"], a, b)
                if (
                    view["preference"] != 0
                    or view["status"] != "abstain"
                    or view["visible_difference"]
                ):
                    raise ValueError("Unexpected distinction on an equivalent pair")
                yield {
                    "page": page["id"],
                    "id": field["id"],
                    "family": page["family"],
                    "box": field["box"],
                    "sha256": page["sha256"],
                    "a": a,
                    "b": b,
                    "preference": view["preference"],
                    "status": view["status"],
                    "visible_difference": view["visible_difference"],
                }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--write", type=Path, help="Create a fresh ledger instead of checking the saved one."
    )
    args = ap.parse_args()
    rows = list(probes())
    if len(rows) != 15 or len({v["family"] for v in rows}) != 5:
        raise SystemExit("Expected three trials on each of five fonts")
    text = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows)
    if args.write:
        with args.write.open("x", encoding="utf-8") as stream:
            stream.write(text)
    elif text != (ROOT / "results/restraint/fields.jsonl").read_text(encoding="utf8"):
        raise SystemExit("Different restraint ledger")
    print("All 15 fixed tests tied and abstained.")
