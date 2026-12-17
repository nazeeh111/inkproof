"""Project annotated pages on stdin to image IDs and geometry on stdout."""

import json
import sys


def project(record):
    page = {k: record[k] for k in ("id", "image")}
    if "sha256" in record:
        page["sha256"] = record["sha256"]
    page["words"] = [{"id": word["id"], "box": word["box"]} for word in record["words"]]
    return page


if __name__ == "__main__":
    for line in sys.stdin:
        if line.strip():
            print(json.dumps(project(json.loads(line)), allow_nan=False))
