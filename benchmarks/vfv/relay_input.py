"""Join the relay page coordinates to captured OCR claims, keeping only necessary fields."""

import json
import sys
from pathlib import Path


def relay(directory):
    page = json.loads((directory / "pages.jsonl").read_text())
    predictions = json.loads((directory / "ppocr.jsonl").read_text())
    if not (page["id"] == predictions["id"] and page["sha256"] == predictions["sha256"]):
        raise ValueError("Predictions do not match the source")
    readings = {w["id"]: w["text"] for w in predictions["words"]}
    page["words"] = [dict(w, text=readings[w["id"]]) for w in page["words"]]
    return page


if __name__ == "__main__":
    print(json.dumps(relay(Path(sys.argv[1]))))
