"""Audit the fixed relay comparison without downloading or running upstream code."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from audit import check  # noqa: E402


def sweep(upstream, crops):
    """Alter only the threshold before applying the published speck filter."""
    import cv2
    import numpy as np
    from reference import publisher
    from run import DEFAULT_FONTS

    cv2.setNumThreads(1)
    remove = publisher(upstream, DEFAULT_FONTS).ImageDegradationAlgorithms()._remove_specks
    a, b = (np.asarray(image) for image in crops)
    changes = {}
    for cutoff in range(256):
        x, y = (remove(cv2.threshold(im, cutoff, 255, cv2.THRESH_BINARY)[1]) for im in (a, b))
        n = int(np.count_nonzero(x != y))
        if n:
            changes[cutoff] = n
    return changes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("relay", type=Path)
    parser.add_argument(
        "--capture", type=Path, default=Path(__file__).resolve().parents[1] / "relay.jsonl"
    )
    parser.add_argument(
        "--sweep", type=Path, required=True, help="Use VFV source to probe all 256 thresholds"
    )
    args = parser.parse_args()
    result = check(args.relay, args.capture)
    rows = {w["id"]: w for w in json.loads(args.capture.read_text())["words"]}
    with Image.open(args.relay / "relay.png") as page:
        crops = [page.crop(rows[k]["box"]).convert("L") for k in ("r3c2", "r5c2")]
    result["thresholds_retaining_differences_after_denoise"] = sweep(args.sweep, crops)
    print(json.dumps(result, indent=2))
