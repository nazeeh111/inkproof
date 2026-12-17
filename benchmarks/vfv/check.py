"""Compare pruned search to Engqvist's grid on the 13 published development probes.

No test set is needed. Supply the two reference folders from InkProof.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

if __name__ == "__main__":
    for name in (
        "OMP_NUM_THREADS",
        "VECLIB_MAXIMUM_THREADS",
        "MKL_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
    ):
        os.environ[name] = "1"


import cv2
from fast import accelerate
from reference import publisher
from relay_input import relay
from run import DEFAULT_FONTS, compare_page


def claims(relay_directory, development):
    selected = relay(relay_directory)
    lookup = {w["id"]: w for w in selected["words"]}
    trial = [("r3c2", "147"), ("r5c2", "147"), ("r3c2", ".147"), ("r3c2", "167"), ("r1c1", "15.92")]
    selected["words"] = [
        {**lookup[key], "id": f"{key}.{i}", "text": text} for i, (key, text) in enumerate(trial)
    ]
    yield selected, relay_directory
    dev = json.loads(development.read_text(encoding="utf-8"))
    if dev.get("split") != "dev" or dev.get("id") != "nics-01":
        raise ValueError("Supply the NICS development page only")
    testcases = []
    for word in dev["words"][:4]:
        for idx, prefix in enumerate(("", "0")):
            testcases.append(
                {
                    "id": word["id"] + "." + str(idx),
                    "box": word["box"],
                    "text": prefix + word["text"],
                }
            )
    yield (
        {"id": dev["id"], "image": dev["image"], "sha256": dev["sha256"], "words": testcases},
        development.parent,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("relay", type=Path)
    parser.add_argument("dev", type=Path)
    parser.add_argument("--fonts", type=Path, default=DEFAULT_FONTS)
    parser.add_argument(
        "--saved",
        action="store_true",
        help="Use recorded results as the comparison, bypassing the slower direct engine",
    )
    args = parser.parse_args()
    cv2.setNumThreads(1)
    vfv = publisher(args.upstream, args.fonts)
    processor = accelerate(vfv)
    direct = None if args.saved else vfv.WordPairProcessor
    results = []
    for record, directory in claims(args.relay, args.dev):
        row = compare_page(record, directory, processor, reference=direct)
        for field in row["words"]:
            field["id"] = field["id"].rsplit(".", 1)[0]
            field.pop("box")
            results.append(field)
    if args.saved:
        expected = json.loads(Path(__file__).with_name("probes.json").read_text(encoding="utf-8"))
        if expected != results:
            raise ValueError(
                "Recorded and computed scores differ. Check the pinned renderer versions."
            )
    print(json.dumps(results, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
