"""Post hoc contrast sensitivity of the published visual word baseline.

Run from the checkout with python -m benchmarks.vfv.diagnostics.report.
Every comparison uses the original controlled claims, crops, and labels.
"""

import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image

from ...study.analyze import join_vfv, load
from ...study.metrics import group, ranking
from ...trials import read_corpus
from .contrast import adjustment

BASE = Path(__file__).resolve().parents[2]
PRIMARY = BASE / "results/primary"
CATALOG = BASE / "corpus/pages.jsonl"
PUBLISHER = "df7f404630f8dc68855c4e5285a873ddca7cb4d5"


def collect(path, contrast):
    rows = load(PRIMARY)[0]["controlled"]
    info = join_vfv(rows, path, CATALOG)
    pages = {p["id"]: p for p in read_corpus(CATALOG)}
    blank = set()
    for doc in map(json.loads, path.read_bytes().splitlines()):
        if (
            doc["upstream"] != PUBLISHER
            or doc["mode"] != "pruned"
            or doc["denoise"] is not (not contrast)
            or (contrast and doc["sensitivity"] != "contrast")
        ):
            raise ValueError("Unexpected adaptation or source")
        source = CATALOG.parent / pages.pop(doc["id"])["image"]
        with Image.open(source) as im:
            for w in doc["words"]:
                if contrast:
                    a = adjustment(np.asarray(im.crop(w["box"]).convert("L")))
                    if hashlib.sha256(a.tobytes()).hexdigest() != w["input_sha256"]:
                        raise ValueError("Changed input " + w["id"])
                if w.get("error"):
                    continue
                if w["empty"]:
                    blank.add((doc["id"], w["id"]))
                metrics = w["metrics"]
                viewer = (metrics["jaccard_similarity"] + metrics["chamfer_similarity"]) / 2
                export = math.fsum(metrics.values()) / 5
                for value, key in [(viewer, "anomaly"), (export, "export_anomaly")]:
                    if not math.isclose(w[key], 1 - value, abs_tol=1e-10):
                        raise ValueError("Changed VFV aggregation")
    if len(rows) != 1402 or pages:
        raise ValueError("Coverage changed")

    def score(subset):
        bad = [r["truth"] != r["claim"] for r in subset]
        return {
            "fields": len(subset),
            "errors": sum(bad),
            "empty": sum((r["page"], r["id"]) in blank for r in subset),
            **{
                k: ranking(bad, [r["scores"][k] for r in subset])["ap"]
                for k in ("vfv", "vfv_export", "inkproof")
            },
        }

    strata = group(rows, lambda r: r["family"])
    return {
        **info,
        "all": score(rows),
        "by_family": {name: score(s) for name, s in strata.items()},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "capture", type=Path, nargs="?", default=BASE / "results/vfv-contrast/capture.jsonl"
    )
    args = parser.parse_args()
    out = {
        "prespecified": collect(PRIMARY / "vfv.jsonl", False),
        "post_hoc": collect(args.capture, True),
    }
    print(json.dumps(out, ensure_ascii=False, allow_nan=False, indent=2, sort_keys=True))
