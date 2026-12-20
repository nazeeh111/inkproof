"""Re-infer positions from the blind Gazette PNGs with the optional SDK.

Keep fresh predictions separate from the original ledgers. First score the
entire blind list, then compare identities, settings, decisions and masses.
This job does not require the answer key or screen annotations.
"""

from __future__ import annotations

import argparse
import json
import platform
from hashlib import sha256
from pathlib import Path
from time import perf_counter, process_time

from inkproof.reader import SeparatorReader

ROOT = Path(__file__).resolve().parents[2]
STUDIES = {
    "first": ("gazette/blind", "separator", 504),
    "disjoint": ("gazette-confirm/blind", "attribution", 600),
}


def read(path):
    return list(map(json.loads, path.read_bytes().splitlines()))


def compare(source, expected, latest):
    changed_slot = []
    changed_text = []
    examples = []
    sdk_withheld = []
    maximum = 0.0
    maximum_log = 0.0
    zero_mismatches = 0
    for old, new in zip(expected, latest, strict=True):
        if (
            old["id"] != new["id"]
            or old["image_sha256"] != new["origin"]["file_sha256"]
            or any(old[name] != new[name] for name in ["n_digits", "frames"])
        ):
            raise ValueError("Input or frame alignment changed")
        if old["settings"]["model_sha256"] != new["settings"]["model_sha256"]:
            raise ValueError("Weight mismatch")
        if old["slot"] != new["top_slot"]:
            changed_slot.append(new["id"])
        if new["top_slot"] != new["slot"]:
            sdk_withheld.append(new["id"])
        if old["greedy"]["text"] != new["greedy"]["text"]:
            changed_text.append(new["id"])
            examples.append([new["id"], old["greedy"]["text"], new["greedy"]["text"]])
        if old["top_mass"] is not None and new["top_mass"] is not None:
            maximum = max(maximum, abs(old["top_mass"] - new["top_mass"]))
        for x, y in zip(old["log_mass"], new["log_mass"], strict=True):
            if x is None or y is None:
                zero_mismatches += int(x != y)
            else:
                maximum_log = max(maximum_log, abs(x - y))
    return dict(
        original_sha256=sha256(source.read_bytes()).hexdigest(),
        changed_winner=changed_slot,
        changed_greedy=changed_text,
        greedy_examples=examples,
        sdk_withheld=sdk_withheld,
        max_top_delta=maximum,
        max_log_mass_delta=maximum_log,
        changed_log_zero=zero_mismatches,
    )


# Only this exact, separately documented pair differed in the first Linux
# replay. The primary separator decision is strict even on this image.
OBSERVED = ("8a2d95948503faf7901f0e937a48ccd8", "1.7", "1.8")


def require_replay(report, known_variant=False):
    for name, g in report["studies"].items():
        if g["changed_winner"] or g["sdk_withheld"]:
            raise ValueError(f"Separator decision changed on {name}, inspect the fresh report")
        drift = g["changed_greedy"]
        if drift:
            if (
                known_variant
                and name == "disjoint"
                and drift == [OBSERVED[0]]
                and g["greedy_examples"] == [list(OBSERVED)]
            ):
                print("Recorded cross-platform greedy difference, see reader-linux-initial.json")
                continue
            raise ValueError(f"Greedy text changed on {name}, inspect the fresh report")


def run(models, out, known_variant=False):
    out.mkdir(exist_ok=False, parents=True)
    begin = perf_counter()
    engine = SeparatorReader(models)
    report = dict(
        platform=[platform.system(), platform.machine()],
        load_seconds=perf_counter() - begin,
        studies={},
    )
    clock = perf_counter(), process_time()
    for name, (folder, _, count) in STUDIES.items():
        root = ROOT / "benchmarks" / folder
        source = read(root / "inputs.jsonl")
        if len(source) != count or len({r["id"] for r in source}) != count:
            raise ValueError("Missing or repeated fields")
        data = []
        for r in source:
            file = (root / r["image"]).resolve()
            if not file.is_relative_to(root.resolve()) or set(r) != {"id", "image", "n_digits"}:
                raise ValueError("Invalid blind input")
            prediction = engine.read(file, r["n_digits"])
            data.append(dict(id=r["id"], **prediction))
        with (out / (name + ".jsonl")).open("x") as f:
            for item in data:
                print(json.dumps(item, ensure_ascii=False, sort_keys=True, allow_nan=False), file=f)
    report.update(elapsed=perf_counter() - clock[0], cpu=process_time() - clock[1])
    for name, (_, key, count) in STUDIES.items():
        src = ROOT / "benchmarks/results" / key / "ctc.jsonl"
        fresh = read(out / (name + ".jsonl"))
        block = compare(src, read(src), fresh)
        report["studies"][name] = dict(
            count=count,
            fresh_sha256=sha256((out / (name + ".jsonl")).read_bytes()).hexdigest(),
            **block,
        )
        report["settings"] = fresh[0]["settings"]
    encoded = json.dumps(report, sort_keys=True, indent=2, allow_nan=False)
    (out / "report.json").write_text(encoded + "\n")
    print(encoded)
    require_replay(report, known_variant)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("models", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument(
        "--known-variant",
        action="store_true",
        help="Also accept the documented 1.7 to 1.8 unrestricted reading, with unchanged separator",
    )
    run(**vars(p.parse_args()))
