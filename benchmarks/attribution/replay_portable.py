"""Evaluate the optional resizer on every original Gazette crop.

Native Mac predictions remain the immutable base. Score both variants only
after inference. A later platform can check the complete input bytes and
discrete output strings without expecting equal floating-point scores.
"""

from __future__ import annotations

import argparse
import json
import platform
from hashlib import sha256
from pathlib import Path
from time import perf_counter, process_time

from inkproof.reader import SeparatorReader

from .replay_reader import ROOT, STUDIES, compare, read


class Tensors:
    """Hash the exact arrays handed to ONNX Runtime, in blind order."""

    def __init__(self, net):
        self.net = net
        self.count = 0
        self.h = sha256()

    def run(self, outputs, inputs):
        (x,) = inputs.values()
        self.count += 1
        self.h.update(str(x.shape).encode("ascii") + b"\n")
        self.h.update(x.astype("<f4", copy=False).tobytes())
        return self.net.run(outputs, inputs)


def digest(obj):
    return sha256(
        json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def score(blind, src, path):
    expected, latest = read(src), read(path)
    delta = compare(src, expected, latest)
    refs = read(blind.parent / "sealed/labels.jsonl")
    ref = {r["id"]: r for r in refs}
    if len(expected) != len(latest) or set(ref) != {r["id"] for r in expected}:
        raise ValueError("Different evaluation population")

    def metrics(rows):
        right = literal = 0
        for row in rows:
            target = ref[row["id"]]
            right += row["slot"] == target["mark"]
            literal += row["greedy"]["text"].strip() == target["label"]
        return dict(position=right, literal=literal)

    decisions = [[r["id"], r["greedy"]["text"], r["slot"]] for r in latest]
    return dict(
        reference=metrics(expected),
        portable=metrics(latest),
        predictions_sha256=digest(decisions),
        **delta,
    )


def run(models, out, match=None):
    out.mkdir(parents=True, exist_ok=False)
    start = perf_counter()
    reader = SeparatorReader(models, resize="portable")
    report = dict(
        platform=[platform.system(), platform.machine()],
        load_seconds=perf_counter() - start,
        studies={},
    )
    t, c = perf_counter(), process_time()
    for name, (folder, _, count) in STUDIES.items():
        blind = ROOT / "benchmarks" / folder
        items = read(blind / "inputs.jsonl")
        if len({r["id"] for r in items}) != count or len(items) != count:
            raise ValueError("Incomplete roster")
        network = reader._reader.net
        tap = Tensors(network)
        reader._reader.net = tap
        with (out / (name + ".jsonl")).open("x") as stream:
            for r in items:
                image = (blind / r["image"]).resolve()
                if not image.is_relative_to(blind.resolve()) or set(r) != {
                    "id",
                    "image",
                    "n_digits",
                }:
                    raise ValueError("Wrong input")
                record = reader.read(image, r["n_digits"])
                stream.write(
                    json.dumps(
                        dict(id=r["id"], **record),
                        sort_keys=True,
                        ensure_ascii=False,
                        allow_nan=False,
                    )
                    + "\n"
                )
        if tap.count != count:
            raise ValueError("Different number of model calls")
        reader._reader.net = network
        report["studies"][name] = dict(count=count, input_sha256=tap.h.hexdigest())
        print(name, count, flush=True)
    report.update(elapsed=perf_counter() - t, cpu=process_time() - c)
    for name, (folder, result, _) in STUDIES.items():
        src = ROOT / "benchmarks/results" / result / "ctc.jsonl"
        new = out / (name + ".jsonl")
        report["settings"] = read(new)[0]["settings"]
        report["studies"][name].update(score(ROOT / "benchmarks" / folder, src, new))
    text = json.dumps(report, sort_keys=True, indent=2, allow_nan=False)
    (out / "report.json").write_text(text + "\n")
    print(text)
    if match:
        prior = json.loads(match.read_bytes())["studies"]
        for key in ("count", "input_sha256", "predictions_sha256"):
            if any(g[key] != prior[k][key] for k, g in report["studies"].items()):
                raise ValueError(f"Different {key}, inspect both reports")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("models", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--match", type=Path)
    run(**vars(p.parse_args()))
