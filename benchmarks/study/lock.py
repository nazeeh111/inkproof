"""Verify frozen experiment inputs or deliberately record a new protocol."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOCK = ROOT / "benchmarks" / "freeze.json"
PATHS = [
    *[
        f"src/inkproof/{name}.py"
        for name in (
            "atlas",
            "borders",
            "claims",
            "comparison",
            "duel",
            "engine",
            "layout",
            "numeric",
            "raster",
            "report",
            "segments",
            "source",
            "text",
            "witness",
        )
    ],
    "src/inkproof/assets/*.ttf",
    "benchmarks/PROTOCOL.md",
    "benchmarks/STUDY.md",
    "benchmarks/study/*.py",
    "benchmarks/calibration.json",
    "benchmarks/trials.py",
    "benchmarks/synthetic.py",
    "benchmarks/development/scan_projection.py",
    "benchmarks/development/assets/scan_projection.npz",
    "benchmarks/extractors/recognize.py",
    "benchmarks/extractors/fetch_models.py",
    "benchmarks/extractors/tesseract.cjs",
    "benchmarks/vfv/*.py",
    "benchmarks/corpus/*.jsonl",
    "benchmarks/corpus/images/*.png",
    "benchmarks/sheets/*/pages.jsonl",
    "benchmarks/sheets/*/images/*.png",
    "benchmarks/receipts/pages.jsonl",
    "benchmarks/receipts/images/*.png",
    "benchmarks/fonts/*/*.ttf",
    "benchmarks/results/captures/*dev*/*.jsonl",
]


def hashes():
    files = {}
    for pattern in PATHS:
        paths = list(ROOT.glob(pattern))
        if not paths:
            raise ValueError(f"Missing experiment input for {pattern}")
        for path in paths:
            if path.is_symlink() or not path.is_file():
                raise ValueError("Expected a regular file")
            files[path.relative_to(ROOT).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return files


def verify_inputs(path=LOCK):
    expected = json.loads(path.read_text())["files"]
    current = hashes()
    changed = sorted(p for p in set(current) | set(expected) if current.get(p) != expected.get(p))
    if changed:
        raise ValueError("Experiment input drift: " + ", ".join(changed))
    print(
        f"Verified {len(expected)} frozen files. Protocol SHA-256 {hashlib.sha256(path.read_bytes()).hexdigest()}"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--record", type=Path, help="New file only. Does not replace a prior protocol."
    )
    arg = parser.parse_args()
    if arg.record:
        with arg.record.open("x", encoding="utf8") as f:
            json.dump(
                {"protocol": 1, "hash_algorithm": "sha256", "files": hashes()},
                f,
                indent=2,
                sort_keys=True,
            )
            f.write("\n")
    verify_inputs(arg.record or LOCK)
