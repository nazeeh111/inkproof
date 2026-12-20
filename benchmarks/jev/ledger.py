"""Bounded query validation and lossless recovery of public job annotations."""

from __future__ import annotations

import base64
import json
import math
import re
import zlib
from hashlib import sha256
from pathlib import Path

import assets
import engine
from PIL import Image

PINS = {
    "smoke": "9adac4488e35ee067de0e4d3d14bf5abe669cfccb044aaaeb1f7c1fb7f5500a1",
    "primary": "139b2f60429f488afbba9d4542e2ce9b40192765c290eee15f29266b282c92e3",
    "pilot": "72e6d8a0ffb6a812aa7e4a5025ccc37eefe38d2b892165cf8eeb8b5be8582209",
}
BLOCK = 48
MAX_BLOCKS = 8
PATTERN = re.compile(r"JEV1\.([a-f0-9]{64})\.([A-Za-z0-9_-]+=*)")


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def identity():
    root = Path(__file__).resolve().parent
    files = (
        "assets.py",
        "project.py",
        "engine.py",
        "ledger.py",
        "score.py",
        "requirements-linux.txt",
    )
    return sha256(encode({f: assets.checksum(root / f) for f in files})).hexdigest()


def unpack(query):
    if set(query) != {"size", "rgb", "texts"}:
        raise ValueError("Expected pixels and literal strings only")
    w, h = query["size"]
    if (
        any(type(x) is not int or x < 1 or x > 256 for x in (w, h))
        or w * h > 4096
        or max(w, h) > 20 * min(w, h)
    ):
        raise ValueError("Invalid crop size")
    raw = base64.b64decode(query["rgb"], validate=True)
    if len(raw) != w * h * 3:
        raise ValueError("Invalid pixels")
    texts = query["texts"]
    if (
        not isinstance(texts, list)
        or not 2 <= len(texts) <= 4
        or not all(
            isinstance(t, str) and t.strip() and len(t) <= 16 and t.isprintable() for t in texts
        )
        or len(set(texts)) != len(texts)
    ):
        raise ValueError("Expected distinct literal strings")
    return Image.frombytes("RGB", (w, h), raw), texts


def load(path, panel):
    if panel not in PINS:
        raise ValueError("This panel has no public projection lock yet")
    assets.verify(path, PINS[panel])
    data = [json.loads(line) for line in path.read_bytes().splitlines()]
    for row in data:
        unpack(row)
    return data


def token(record):
    raw = encode(record)
    data = base64.urlsafe_b64encode(zlib.compress(raw, 9)).decode()
    blob = f"JEV1.{sha256(raw).hexdigest()}.{data}"
    if len(blob) > 4700:
        raise ValueError("Oversized result notice")
    return blob


def decode(blob):
    match = PATTERN.fullmatch(blob)
    if not match or len(blob) > 4700:
        raise ValueError("Invalid notice")
    digest, data = match.groups()
    dec = zlib.decompressobj()
    raw = dec.decompress(base64.urlsafe_b64decode(data), 16384)
    if not dec.eof or dec.unused_data or sha256(raw).hexdigest() != digest:
        raise ValueError("Incomplete or changed notice")
    return json.loads(raw)


def check(record, queries, panel):
    if (
        set(record) != {"panel", "query", "code", "start", "scores", "seconds", "probes", "runtime"}
        or record["panel"] != panel
        or record["query"] != PINS[panel]
        or record["code"] != identity()
    ):
        raise ValueError("Wrong panel, input or implementation")
    engine.check_probes(record["probes"])
    start = record["start"]
    scores = record["scores"]
    if (
        type(start) is not int
        or not isinstance(scores, list)
        or not 0 <= start < start + len(scores) <= len(queries)
        or len(scores) > BLOCK
        or type(record["seconds"]) not in (int, float)
        or not math.isfinite(record["seconds"])
        or record["seconds"] < 0
        or not isinstance(record["runtime"], dict)
    ):
        raise ValueError("Wrong block coordinates or timing")
    for offset, values in enumerate(scores):
        if (
            not isinstance(values, list)
            or len(values) != len(queries[start + offset]["texts"])
            or not all(map(engine.probability, values))
        ):
            raise ValueError("Incomplete or invalid candidate scores")


def recover(files, queries, panel):
    results = {}
    for path in files:
        text = path.read_text()
        handles = [m[0] for m in PATTERN.finditer(text)]
        if not handles or len(handles) != text.count("JEV1."):
            raise ValueError("Expected intact public notices")
        for handle in handles:
            record = decode(handle)
            check(record, queries, panel)
            for i, row in enumerate(record["scores"], start=record["start"]):
                if i in results:
                    raise ValueError(f"Repeated result {i}")
                results[i] = row
    return results
