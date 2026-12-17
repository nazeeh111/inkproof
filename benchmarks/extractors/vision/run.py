"""Measure only public relay and NICS development crops. No accuracy labels enter Vision."""

import json
import subprocess
import sys

from reader import EXTRACTORS, HERE, measure, worker


def inputs():
    relay = EXTRACTORS / "relay"
    yield relay, json.loads((relay / "pages.jsonl").read_text(encoding="utf-8")), "relay", 24
    corpus = EXTRACTORS.parent / "corpus"
    with (corpus / "dev.jsonl").open("rb") as source:
        bare = subprocess.check_output(
            [sys.executable, "-B", EXTRACTORS / "coordinates.py"], stdin=source
        )
    yield corpus, json.loads(bare), "nics-01", 125


def summary(page):
    words = page["words"]
    errors = [w["error"] for w in words if w["status"] == "error"]
    result = {
        "id": page["id"],
        "fields": len(words),
        "nonempty": sum(bool(w["text"].strip()) for w in words),
        "empty": sum(w["status"] != "error" and not w["text"].strip() for w in words),
        "errors": len(errors),
        "seconds": page["seconds"],
    }
    if errors:
        result["first_error"] = errors[0]
    return result


def viable(results):
    return (
        set(results) == {"relay", "nics-01"}
        and results["relay"]["fields"] == 24
        and results["nics-01"]["fields"] == 125
        and all(item["errors"] == 0 for item in results.values())
        and results["nics-01"]["nonempty"] >= 94
    )


def main():
    results = {}
    with worker() as active, (HERE / "build/dev.jsonl").open("w", encoding="utf-8") as output:
        print(json.dumps(active[1]["options"], sort_keys=True), flush=True)
        for root, record, name, count in inputs():
            if record["id"] != name or len(record["words"]) != count:
                raise ValueError(f"Unexpected development input for {name}")
            page = measure(active, record, root)
            print(json.dumps(page, ensure_ascii=False, allow_nan=False), file=output, flush=True)
            results[name] = summary(page)
            print(json.dumps(results[name]), flush=True)
    passed = viable(results)
    print(json.dumps({"vision_dev_passed": passed}))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
