"""Rebuild the packaged high-word-score example from two benchmark captures."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path

from inkproof.archive import NAME, TARGET, archive_demo
from inkproof.lattice import predict_mark
from inkproof.window import sufficient_window

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "src/inkproof/demo"
EXAMPLE = ROOT / "examples/aberdeen"
STUDY = ROOT / "benchmarks"


def pick(path):
    return next(p for p in map(json.loads, path.read_bytes().splitlines()) if p["id"] == NAME)


def write(name, data):
    name.write_text(
        json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf8"
    )


def prepare():
    p = pick(STUDY / "corpus/pages.jsonl")
    src = STUDY / "corpus" / p["image"]
    if hashlib.sha256(src.read_bytes()).hexdigest() != p["sha256"]:
        raise ValueError("The source pixels are not the pinned release")
    names = ("Jan", "Feb", "Mar", "Apr", "May", "Jun")
    fields = []
    for w in p["words"]:
        # Structured labels are for navigation only. Do not copy the reference text.
        row, col = int(w["id"][-5:-3]), int(w["id"][-2:])
        label = f"{row} {names[(col - 1) // 2]} · {('Max', 'Min')[(col - 1) % 2]}"
        fields.append({"id": w["id"], "box": w["box"], "label": label})
    engines = []
    for key, name in (("ppocr", "PP-OCRv6"), ("tesseract", "Tesseract")):
        path = STUDY / f"results/captures/primary/{key}.jsonl"
        capture = pick(path)
        if capture["sha256"] != p["sha256"] or [f["id"] for f in fields] != [
            w["id"] for w in capture["words"]
        ]:
            raise ValueError("The recognizer did not see these source regions")
        readings = {}
        for w in capture["words"]:
            result = {"text": w["text"], "score": w["confidence"]}
            if "glyph_scores" in w:
                result["glyph_scores"] = w["glyph_scores"]
            readings[w["id"]] = result
        engines.append(
            {
                "name": name,
                "version": capture["version"],
                "predictions": readings,
                "capture_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
        )
    shutil.copyfile(src, OUT / src.name)
    meta = {"sha256": p["sha256"], "fields": fields, "engines": engines}
    write(OUT / (NAME + ".json"), meta)
    return meta


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--report", type=Path)
    args = ap.parse_args()
    data = prepare()
    EXAMPLE.mkdir(exist_ok=True)
    boxes = {w["id"]: w["box"] for w in data["fields"]}
    write(EXAMPLE / "boxes.json", boxes)
    forecast = predict_mark(OUT / (NAME + ".png"), boxes, TARGET)
    write(EXAMPLE / "forecast.json", forecast)
    print("Predicted with the full cell masked", forecast.get("sha256"), flush=True)
    report = archive_demo(validate=True)
    target = next(i for i in report.findings if i["ids"] == [TARGET])
    comparison = target["evidence"]["comparison"]
    proof = sufficient_window(comparison)
    write(EXAMPLE / "witness.json", comparison["witness"])
    write(EXAMPLE / "window.json", proof["certificate"])
    write(EXAMPLE / "claims.json", report.transcription())
    report.save(ROOT / "docs/aberdeen.html")
    if args.report:
        report.save(args.report)
    print(report["summary"], "Window", proof["window"])
