"""Verify a strict top reading against every registered rival without the SDK.

This checks arithmetic and internal consistency of the preferred result.
The image acquisition, construction of candidates and fit require separate checks.
"""

import argparse
import json
from pathlib import Path
from runpy import run_path

check_pair = run_path(str(Path(__file__).with_name("check_samples.py")))["check"]


def require(ok):
    if not ok:
        raise ValueError("Inconsistent ranking or unavailable pair certificate")


def check(record):
    require(record["schema"] == "inkproof.rank/1" and record["status"] == "preferred")
    require(record["blocked"] == [])
    labels = record["choices"]
    require(
        2 <= len(labels) <= 12
        and all(isinstance(v, str) for v in labels)
        and labels == sorted(set(labels))
    )
    ranking = record["ranking"]
    require(len(labels) == len(ranking) and sorted(r["text"] for r in ranking) == labels)
    require(all(type(r["loss"]) is int for r in ranking))
    require(ranking == sorted(ranking, key=lambda r: (r["loss"], r["text"])))
    top = ranking[0]
    require(record["decision"] == top["text"])
    require(record["nominal_margin"] == ranking[1]["loss"] - top["loss"])
    low, high, signature = [], [], None
    for other, r in zip(ranking[1:], record["comparisons"], strict=True):
        cert = r["certificate"]
        info = check_pair(cert)
        wit = cert["witness"]
        require(info["preference"] == -1 and info["lower"] >= 2)
        require(cert["repeat"] == record["repeat"] and cert["paper"] == record["paper"])
        require(cert["limits"] == [0, 255] and cert["rounding"] == "half_even")
        require(wit["labels"] == [top["text"], other["text"]] and r["rival"] == other["text"])
        require(
            wit["source_sha256"] == record["source_crop_sha256"] and wit["box"] == record["box"]
        )
        if signature is None:
            signature = wit["planes"][:2]
        require(signature == wit["planes"][:2])
        require(
            wit["metrics"]["loss_a"] == top["loss"] and wit["metrics"]["loss_b"] == other["loss"]
        )
        require(r["gap"] == other["loss"] - top["loss"] and r["gap"] > 0)
        require(r["lower"] == info["lower"] and r["upper"] == info["upper"])
        low.append(info["lower"])
        if info["upper"] is not None:
            high.append(info["upper"])
    bound = dict(lower=min(low), upper=min(high, default=None))
    require(record["minimum_changes"] == bound)
    return dict(preferred=top["text"], rivals=len(low), minimum_changes=bound)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("file", type=Path)
    try:
        path = ap.parse_args().file
        require(path.stat().st_size <= 16 * 1024 * 1024)
        print(json.dumps(check(json.loads(path.read_bytes())), ensure_ascii=False))
    except (
        ValueError,
        KeyError,
        OSError,
        TypeError,
        IndexError,
        OverflowError,
        RecursionError,
    ) as exc:
        ap.error(str(exc))
