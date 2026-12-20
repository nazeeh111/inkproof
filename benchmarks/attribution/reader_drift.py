"""Separate resizing from later CPU inference drift.

Five diagnostic examples were selected after the first Linux replay.
They include the changed string and both panels' largest changes in
two scores. Store all three channels after resizing, before padding.
"""

from __future__ import annotations

import argparse
import base64
import json
import math
import os
import platform
from hashlib import sha256
from pathlib import Path

import numpy as np

from benchmarks.separator import ctc

ROOT = Path(__file__).resolve().parents[1]
PICK = {
    "8a2d95948503faf7901f0e937a48ccd8": "changed string",
    "2bc5e0d4a2c7774694398c524e1c3a69": "disjoint mass",
    "fe3ca3a99a700ce3a9761e450c14a711": "disjoint greedy score",
    "da6cb9d72642f66f53127b4c0a62881b": "first mass",
    "02330cb1c359cc045c28fe4fa0a779b4": "first greedy score",
}
SOURCE = ROOT / "reproduction/resize-mac.json"


def prepare(crop, cv2):
    width = math.ceil(48 * crop.width / crop.height)
    a = cv2.resize(np.asarray(crop)[:, :, ::-1], (width, 48), interpolation=cv2.INTER_LINEAR)
    if not np.array_equal(np.asarray(crop).min(2), np.asarray(crop).max(2)):
        raise ValueError("Expected grayscale channels")
    return a


def infer(engine, one, n):
    w = one.shape[1]
    tensor = np.zeros((1, 3, 48, max(320, w)), dtype=np.float32)
    tensor[0, :, :, :w] = (one.transpose(2, 0, 1).astype(np.float32) / 255 - 0.5) / 0.5
    matrix = engine.net.run(None, {engine.input: tensor})[0][0]
    output = ctc.summarize(ctc.slot_log_masses(matrix, engine.alphabet, n))
    return {
        "tensor_sha256": sha256(tensor.astype("<f4", copy=False).tobytes()).hexdigest(),
        "greedy": ctc.greedy(matrix, engine.alphabet),
        "slot": output["slot"],
        "top_mass": output["top_mass"],
    }


def audit(models, out, save=None):
    os.environ["ORT_DISABLE_TELEMETRY"] = "1"
    engine = ctc.PPReader(models)
    reference = json.loads(SOURCE.read_bytes()) if save is None else None
    examples = {}
    report = {
        "platform": [platform.system(), platform.machine()],
        "settings": engine.settings,
        "examples": {},
        "studies": {},
    }
    for group, folder in (("first", "gazette"), ("disjoint", "gazette-confirm")):
        blind = ROOT / folder / "blind"
        entries = list(map(json.loads, (blind / "inputs.jsonl").read_bytes().splitlines()))
        h = sha256()
        color = 0
        for r in entries:
            key = r["id"]
            buf = (blind / r["image"]).read_bytes()
            crop = ctc.load_crop(buf)
            resized = prepare(crop, engine.cv2)
            color += int(not np.array_equal(resized.min(2), resized.max(2)))
            h.update(key.encode())
            h.update(sha256(resized.tobytes()).digest())
            if key not in PICK:
                continue
            n = r["n_digits"]
            own = infer(engine, resized, n)
            full = engine.read(crop, n)
            if any(own[k] != full[k] for k in ("greedy", "slot", "top_mass")):
                raise ValueError("Manual tensor differs from the ordinary inference")
            examples[key] = {
                "size": list(resized.shape),
                "file_sha256": sha256(buf).hexdigest(),
                "pixels": base64.b64encode(resized.tobytes()).decode("ascii"),
            }
            saved = examples[key] if reference is None else reference[key]
            if any(saved[k] != examples[key][k] for k in ("size", "file_sha256")):
                raise ValueError("Earlier tensor does not match source")
            old = np.frombuffer(
                base64.b64decode(saved["pixels"], validate=True), dtype=np.uint8
            ).reshape(saved["size"])
            delta = np.abs(old.astype(int) - resized)
            report["examples"][key] = dict(
                reason=PICK[key],
                study=group,
                different_pixels=int(np.count_nonzero(delta.max(2))),
                different_channels=int(np.count_nonzero(delta)),
                max_difference=int(delta.max()),
                native=own,
                fixed=infer(engine, old, n),
            )
        count = {"first": 504, "disjoint": 600}[group]
        if len(entries) != count or len({r["id"] for r in entries}) != count:
            raise ValueError("Wrong study roster")
        report["studies"][group] = dict(
            n=count, resized_sha256=h.hexdigest(), unequal_channels=color
        )
    if set(examples) != set(PICK) or reference is not None and set(reference) != set(PICK):
        raise ValueError("Missing comparator")
    for file, record in [(out, report), (save, examples)]:
        if file:
            with file.open("x") as f:
                print(json.dumps(record, sort_keys=True, indent=2, allow_nan=False), file=f)
    print(report["studies"])
    for key, example in report["examples"].items():
        print(
            key,
            example["different_pixels"],
            example["native"]["greedy"]["text"],
            example["fixed"]["greedy"]["text"],
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("models", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--save", type=Path)
    audit(**vars(p.parse_args()))
