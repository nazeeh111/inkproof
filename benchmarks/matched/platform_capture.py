"""Transmit and verify only the public matched Vision ledger.

A redundant transport for clients unable to fetch signed Actions artifacts.
Each numbered block carries the SHA-256 of the entire uncompressed record.
No extraction input or model setting changes in either direction.
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import zlib
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
B = HERE.parent
PAT = re.compile(r"^BIRR1\.([0-9a-f]{64})\.(\d+)\.(\d+)\.([A-Za-z0-9_=.-]+)$")
LIMIT = 4 * 1024 * 1024


def validate(raw):
    pages = (B / "results/matched/coordinates.jsonl").read_bytes()
    if (
        sha256(pages).hexdigest()
        != "940674a7c52633227c709e80471b57d70d30915ab22700f9fd8ca79049522903"
    ):
        raise ValueError("Incorrect public coordinate set")
    if len(raw) > LIMIT or len(raw.splitlines()) != 406:
        raise ValueError("Incorrect output length")
    for record, page in zip(
        map(json.loads, raw.splitlines()), map(json.loads, pages.splitlines()), strict=True
    ):
        if (
            record["engine"] != "vision"
            or record["id"] != page["id"]
            or record["sha256"] != page["sha256"]
            or record["options"]["revision"] != 3
            or [w["id"] for w in record["words"]] != ["inner", "outer"]
            or any(w["status"] not in ("read", "empty") for w in record["words"])
        ):
            raise ValueError("Missing or unbound platform observation")


def send(raw, group):
    validate(raw)
    checksum = sha256(raw).hexdigest()
    payload = base64.urlsafe_b64encode(zlib.compress(raw, 9)).decode()
    chunks = [payload[i : i + 3400] for i in range(0, len(payload), 3400)]
    if len(chunks) > 40:
        raise ValueError("Public ledger exceeds the secondary transport cap")
    for i, value in enumerate(chunks):
        if i // 8 == group:
            print(f"::notice title=Matched Vision {i}::BIRR1.{checksum}.{i}.{len(chunks)}.{value}")


def recover(lines, target):
    chunks = {}
    totals = set()
    for line in lines:
        found = PAT.fullmatch(line)
        if not found:
            raise ValueError("Expected one BIRR1 record per line")
        sha, i, n, data = found.groups()
        totals.add((sha, int(n)))
        if int(i) in chunks or int(n) > 40 or len(data) > 3400:
            raise ValueError("Duplicate or oversized block")
        chunks[int(i)] = data
    [(digest, n)] = totals
    if set(chunks) != set(range(n)):
        raise ValueError("Missing blocks")
    compressed = base64.b64decode(
        "".join(chunks[i] for i in range(n)), altchars=b"-_", validate=True
    )
    decoder = zlib.decompressobj()
    raw = decoder.decompress(compressed, LIMIT + 1)
    if not decoder.eof or decoder.unused_data or sha256(raw).hexdigest() != digest:
        raise ValueError("Incomplete or altered compression stream")
    validate(raw)
    with target.open("xb") as out:
        out.write(raw)
    print("Verified all 812 observations", digest)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", type=Path)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--group", type=int, choices=range(5))
    mode.add_argument("--output", type=Path)
    args = p.parse_args()
    if args.output is not None:
        recover(args.input.read_text().splitlines(), args.output)
    else:
        send(args.input.read_bytes(), args.group)
