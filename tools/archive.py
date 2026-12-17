"""Rebuild selected historical demonstrations from three recorded recognizers."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path

from inkproof.archive import BIRR, BIRR_TARGET, NAME, TARGET, archive_demo
from inkproof.lattice import predict_mark
from inkproof.window import sufficient_window

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "src/inkproof/demo"
STUDY = ROOT / "benchmarks"


def pick(path, name):
    return next(p for p in map(json.loads, path.read_bytes().splitlines()) if p["id"] == name)


def write(name, data):
    name.write_text(
        json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf8"
    )


def location(name, word):
    # These identify positions in the printed table. Do not copy reference strings.
    row, col = word["row"], word["column"]
    if name == BIRR:
        measure = ("8am", "4pm", "Midn.", "Min", "Max", "Vap. 8am", "Vap. 4pm", "Vap. midn.")
        return f"{row + 1} Jan · {measure[col - 1]}"
    names = ("Jan", "Feb", "Mar", "Apr", "May", "Jun")
    return f"{row} {names[(col - 1) // 2]} · {('Max', 'Min')[(col - 1) % 2]}"


def prepare(name=NAME):
    p = pick(STUDY / "corpus/pages.jsonl", name)
    src = STUDY / "corpus" / p["image"]
    if hashlib.sha256(src.read_bytes()).hexdigest() != p["sha256"]:
        raise ValueError("The source pixels are not the pinned release")
    fields = [{"id": w["id"], "box": w["box"], "label": location(name, w)} for w in p["words"]]
    engines = []
    readers = {
        "captures/primary/ppocr": "PP-OCRv6",
        "captures/primary/tesseract": "Tesseract",
        "vision/primary": "Apple Vision",
    }
    for key, engine in readers.items():
        path = STUDY / f"results/{key}.jsonl"
        capture = pick(path, name)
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
                "name": engine,
                "version": capture["version"],
                "predictions": readings,
                "capture_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
        )
    shutil.copyfile(src, OUT / src.name)
    meta = {"sha256": p["sha256"], "fields": fields, "engines": engines}
    write(OUT / (name + ".json"), meta)
    write(OUT / "relay-vision.json", pick(STUDY / "results/vision/dev.jsonl", "relay"))
    return meta


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--case", choices=["aberdeen", "birr"], default="aberdeen")
    ap.add_argument("--report", type=Path)
    args = ap.parse_args()
    name, target = (BIRR, BIRR_TARGET) if args.case == "birr" else (NAME, TARGET)
    data = prepare(name)
    example = ROOT / "examples" / args.case
    example.mkdir(exist_ok=True)
    boxes = {w["id"]: w["box"] for w in data["fields"]}
    write(example / "boxes.json", boxes)
    if name == NAME:
        forecast = predict_mark(OUT / (NAME + ".png"), boxes, TARGET)
        write(example / "forecast.json", forecast)
        print("Predicted with the full cell masked", forecast.get("sha256"), flush=True)
    report = archive_demo(validate=True, birr=name == BIRR)
    item = next(i for i in report.findings if i["ids"] == [target])
    comparison = item["evidence"]["comparison"]
    proof = sufficient_window(comparison)
    if name == BIRR:
        for key, trial in report["example"]["samples"].items():
            write(example / ("samples-" + key + ".json"), trial)
    write(example / "witness.json", comparison["witness"])
    write(example / "window.json", proof["certificate"])
    write(example / "claims.json", report.transcription())
    report.save(ROOT / "docs" / (args.case + ".html"))
    if args.report:
        report.save(args.report)
    print(report["summary"], "Window", proof["window"])
