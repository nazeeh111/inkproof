"""Build the public self-contained demo with four verified intervention states."""

import argparse
import json
from pathlib import Path

from inkproof.intervention import transfer_test
from inkproof.webapp import demo

ROOT = Path(__file__).resolve().parents[1]
CAPTURES = ROOT / "benchmarks/extractors/relay"


def build():
    report = demo()
    example = report["example"]
    experiment = transfer_test(
        CAPTURES / "relay.png", report.transcription(), example["target"], example["control"]
    )
    if experiment["source_sha256"] != report["source"]["sha256"]:
        raise ValueError("The worksheet no longer matches the captured image")
    if experiment["claims_sha256"] != report["pages"][0]["claims_sha256"]:
        raise ValueError("Different claims used in intervention")
    expected = (
        ("flag", "supported"),
        ("supported", "supported"),
        ("flag", "flag"),
        ("supported", "flag"),
    )
    for run, states in zip(experiment["conditions"], expected, strict=True):
        actual = tuple(v["status"] for v in run["observations"])
        if actual != states or run["summary"]["flag"] != states.count("flag"):
            raise ValueError((run["condition"], actual))
    example["intervention"] = experiment
    return report


if __name__ == "__main__":
    app = argparse.ArgumentParser(description=__doc__)
    app.add_argument("--output", type=Path, default=ROOT / "docs/index.html")
    app.add_argument("--report", type=Path)
    args = app.parse_args()
    result = build()
    result.replay(CAPTURES / "relay.png")
    result.save(args.output)
    if args.report:
        result.save(args.report)
    for folder in (CAPTURES, ROOT / "src/inkproof/demo"):
        (folder / "intervention.json").write_text(
            json.dumps(result["example"]["intervention"], indent=2) + "\n"
        )
    print(result["summary"])
