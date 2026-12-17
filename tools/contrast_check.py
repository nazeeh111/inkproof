"""Run the three scrutiny tests on the known well examples.

This is a post hoc regression on the case that prompted the new check.
The existing unmodified-page decisions and the study ledger are untouched.
"""

import argparse
import json
from pathlib import Path

from inkproof.guard import verify_guarded
from tools.wells import MISSED, PACKAGE, TARGET, dump, inputs, variations

OUT = Path(__file__).resolve().parents[1] / "examples/wells/guarded.json"


def replay():
    images, data, _, raw = inputs()
    base = json.loads((PACKAGE / "wells.json").read_bytes())["experiment"]
    scans = {}
    for i, (level, image, _) in enumerate(variations(images[0], raw[TARGET]["box"])):
        report = verify_guarded(
            image, data["pages"][0]["words"], embed=False, check_edges=False, coverage=False
        )
        item = next(f for f in report.findings if f["ids"] == [TARGET])
        additional = item["evidence"].get("challenge")
        first = additional["original_status"] if additional else item["status"]
        if first != base["runs"][i]["status"]:
            raise ValueError("Original contrast decision did not reproduce")
        scans[str(level)] = dict(
            status=item["status"], challenge=additional, suggestion=item["suggestion"], field=TARGET
        )
        print(level, first, item["status"], flush=True)
    original = verify_guarded(images[1], data["pages"][1]["words"], embed=False, check_edges=False)
    bad = next(f for f in original.findings if f["ids"] == [MISSED])
    marker = bad["evidence"]["challenge"]["test"]
    if (
        bad["status"] != "abstain"
        or marker["source_sha256"]
        != json.loads((PACKAGE / "opening.json").read_bytes())["source_sha256"]
    ):
        raise ValueError("Expected the open paper conflict")
    return dict(
        contrast=scans,
        opening=dict(
            field=MISSED, status=bad["status"], k=marker["k"], shared=marker["shared"]["k"]
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true", help="Replace the worked example output")
    args = p.parse_args()
    record = replay()
    if args.write:
        dump(OUT, record)
        dump(OUT.with_name("faint-mark.json"), record["contrast"]["40"]["challenge"]["test"])
    elif json.loads(OUT.read_bytes()) != record:
        raise SystemExit("A result differed from the reference. Check rasterization and versions.")
