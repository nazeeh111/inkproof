"""Two matched examples from the engineering holdout, selected after scoring."""

import hashlib
import json
from pathlib import Path

from .audit import audit

DATA = Path(__file__).with_name("demo")


def wells_demo(*, validate=False):
    """Verify a natural submission and a controlled page before attaching context."""
    src = DATA / "wells.tif"
    data = json.loads((DATA / "wells.json").read_bytes())
    if data["sha256"] != hashlib.sha256(src.read_bytes()).hexdigest():
        raise ValueError("Packaged pages have changed")
    report = audit(
        src, data["claims"], check_edges=False, coverage=False, title="Well records · 1942"
    )
    for page, member in zip(report["pages"], data["members"], strict=True):
        if page["sha256"] != member["gray"]:
            raise ValueError("Decoded pixels differ from the source scan")
    report["example"] = {
        "kind": "wells",
        **{
            k: data[k]
            for k in ("members", "engines", "target", "missed", "references", "experiment")
        },
    }
    # This case also carries a second, post hoc test of open paper paths.
    # Keep it outside the report's frozen visual decision.
    path = DATA / "opening.json"
    if path.is_file():
        shape = json.loads(path.read_bytes())
        item = next(f for f in report.findings if f["ids"] == [data["missed"]])
        pair = item["evidence"].get("comparison", {})
        if pair.get("witness", {}).get("source_sha256") == shape["witness_source_sha256"]:
            report["example"]["opening"] = shape
        elif validate:
            raise ValueError("Opening counterexample and observed pixels differ")
    if validate:
        index = {f["ids"][0]: f for f in report.findings}
        expected = (
            (data["target"], "flag", "4", ".4", 1),
            (data["missed"], "supported", "5.87", "5.37", -1),
        )
        for key, status, given, reference, side in expected:
            f = index[key]
            cmp = f["evidence"].get("comparison", {})
            if (
                f["status"] != status
                or cmp.get("labels") != [given, reference]
                or cmp.get("preference") != side
                or not cmp["stable"]
                or data["references"][key] != reference
            ):
                raise ValueError("The historical result did not reproduce on this installation")
        report.replay(src)
    return report
