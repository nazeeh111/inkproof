"""Fetch only the pinned MIT word scoring sources. No account or token needed."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
from urllib.request import urlopen

from reference import FILES, REV

URL = "https://raw.githubusercontent.com/mengqvist/ocr_visual_fidelity_verification/" + REV + "/"


def fetch(root, offline):
    for name, sha in FILES.items():
        path = root / name
        if path.exists() or offline:
            blob = path.read_bytes()
        else:
            with urlopen(URL + name, timeout=90) as r:
                blob = r.read(500000)
        if hashlib.sha256(blob).hexdigest() != sha:
            raise ValueError(f"Upstream source hash mismatch for {name}")
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as f:
                f.write(blob)
        print(sha, name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--offline", action="store_true", help="Only check local hashes")
    args = parser.parse_args()
    fetch(args.destination, args.offline)
