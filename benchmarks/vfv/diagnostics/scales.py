"""Create a parity probe with the first numeric field of each synthetic development sheet."""

from __future__ import annotations

import json
import sys
from pathlib import Path


def collect(path):
    for line in path.read_text(encoding="utf-8").splitlines():
        page = json.loads(line)
        if page["split"] != "dev" or page["source"] != "synthetic":
            raise ValueError("This parity check is restricted to synthetic development images.")
        yield {
            "id": page["id"],
            "image": page["image"],
            "sha256": page["sha256"],
            "words": [{key: page["words"][0][key] for key in ("id", "box", "text")}],
        }


if __name__ == "__main__":
    for record in collect(Path(sys.argv[1])):
        print(json.dumps(record))
