"""Shared file formats and integrity checks. No labels or SDK imports."""

from __future__ import annotations

import json
from hashlib import sha256
from pathlib import Path

import benchmarks

from .likelihood import choices

ROOT = Path(benchmarks.__file__).resolve().parents[1]
FONT = ROOT / "src/inkproof/assets/Tinos.ttf"
PACKAGE = Path(__file__).resolve().parent


def digest(path: Path):
    return sha256(path.read_bytes()).hexdigest()


def freeze():
    path = ROOT / "benchmarks/freeze.json"
    if digest(path) != "c4bfd288bea8baccf9208a59187c04e406733b04982a2b7386640f7a45c54430":
        raise ValueError("Changed study freeze")
    return json.loads(path.read_bytes())["files"]


def verify_files(*files):
    pins = freeze()
    for path in files:
        if digest(path) != pins[path.relative_to(ROOT).as_posix()]:
            raise ValueError(f"Changed frozen dependency {path.name}")


def canonical(obj):
    return (
        json.dumps(obj, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    )


def save(path: Path, obj):
    # Only complete records are resumable.
    tmp = path.with_suffix(".part")
    tmp.write_text(canonical(obj), encoding="utf-8")
    tmp.replace(path)


def validate_page(query, output):
    """Accept only complete, ordered scores for this exact input page."""
    if (
        set(output) != {"id", "query_sha256", "words"}
        or output["id"] != query["id"]
        or output["query_sha256"] != sha256(canonical(query).encode()).hexdigest()
        or len(output["words"]) != len(query["words"])
    ):
        raise ValueError("Output page does not match query")
    for field, result in zip(query["words"], output["words"], strict=True):
        if (
            set(result) != {"id", "crop", "render", "reason", "choice"}
            or result["id"] != field["id"]
            or result["choice"] != choices(result["crop"], result["render"], result["reason"])
        ):
            raise ValueError("Mismatched field or inconsistent decision")
