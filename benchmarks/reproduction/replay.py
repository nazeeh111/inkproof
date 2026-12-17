"""Rerun the pinned SDK on one cohort or compare an existing replay to the public ledger."""

import json
import sys
from argparse import ArgumentParser
from collections import Counter, deque
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

from .audit import CATALOG, READERS, SIZE, B, check_pins, digest, integrity, keyed, read, trials

DECISIONS = (
    "status",
    "suggestion",
    "shifted_status",
    "shifted_suggestion",
    "unadapted_status",
    "unadapted_suggestion",
    "closed_strict",
    "closed_tie",
    "closed_decision",
)


def compare_ledgers(name, directory):
    """Compare unique field identities and decisions first, then require byte equality."""
    published = B / "results" / name
    expected = json.loads((published / "runtime.json").read_bytes())
    actual = json.loads((directory / "runtime.json").read_bytes())
    for k in ("natural", "full_render", "catalog_sha256", "rows"):
        assert expected[k] == actual[k], k

    def index(folder, metadata):
        path = folder / "fields.jsonl"
        rows = read(path)
        indexed = {(r["page"], r["track"], r["id"]): r for r in rows}
        assert len(indexed) == len(rows) == metadata["rows"]
        assert digest(path) == metadata["field_sha256"]
        return indexed

    original = index(published, expected)
    replay = index(directory, actual)
    assert original.keys() == replay.keys()
    changes = Counter()
    for key, row in replay.items():
        ref = original[key]
        for k in ref.keys() | row.keys():
            if k not in row or k not in ref or type(row[k]) is not type(ref[k]) or row[k] != ref[k]:
                changes[k] += 1
    changed_decisions = {k: v for k, v in changes.items() if k in DECISIONS}
    equal = (published / "fields.jsonl").read_bytes() == (directory / "fields.jsonl").read_bytes()
    return dict(
        rows=len(original),
        changed_by_column=dict(changes),
        decision_changes=changed_decisions,
        identical_bytes=equal,
        sha256=actual["field_sha256"],
    )


def expected_inputs(catalog, captures, natural):
    """Build the expected verification and closed-choice calls from catalogs and captures."""
    from PIL import Image

    docs = read(catalog)
    inputs = deque()
    pairs = deque()
    readers = [keyed(read(file)) for file in captures]
    for page in docs:
        pid = page["id"]
        with Image.open(catalog.parent / page["image"]) as image:
            w, h = image.size
            gray_sha = sha256(image.convert("L").tobytes()).hexdigest()
        words = []
        expanded = []
        for t in trials(page):
            item = dict(id=t["id"], box=t["box"], text=t["claim"])
            words.append(item)
            x, y, r, b = t["box"]
            expanded.append(
                dict(item, box=[max(0, x - 1), max(0, y - 1), min(w, r + 1), min(h, b + 1)])
            )
            left = t["closed_first"]
            right = t["truth"] if left == t["foil"] else t["foil"]
            pairs.append((pid, item["id"], tuple(item["box"]), left, right))
        for items, adapt in ((words, True), (words, False), (expanded, True)):
            inputs.append((pid, gray_sha, items, adapt))
        if natural:
            for reader, index in zip(READERS, readers, strict=True):
                assert index[pid]["engine"] == reader and index[pid]["sha256"] == page["sha256"]
                captured = keyed(index[pid]["words"])
                assert captured.keys() == keyed(words).keys()
                submitted = [dict(item, text=captured[item["id"]]["text"]) for item in words]
                inputs.append((pid, gray_sha, submitted, True))
    return inputs, pairs


def source_sdk():
    """Import the local implementation, even when a wheel is also installed."""
    sys.path.insert(0, str(B.parent / "src"))
    import inkproof

    assert Path(inkproof.__file__).resolve() == B.parent / "src/inkproof/__init__.py"
    return inkproof


def rerun(name, destination):
    """Use the original collector only for inference. Never load the primary scoring routines."""
    source_sdk()
    from ..study import run

    assert Path(run.__file__).resolve() == B / "study/run.py"
    metadata = json.loads((B / "results" / name / "runtime.json").read_bytes())
    natural = metadata["natural"]
    passes = 5 if natural else 3
    catalog = B / CATALOG[name]
    captures = [B / "results/captures" / name / (reader + ".jsonl") for reader in READERS]
    inputs, pairs = expected_inputs(catalog, captures, natural)
    verify, duel = run.verify, run.compare_field
    n_pages, n_fields = SIZE[name]
    calls = submitted = contests = 0
    current = None

    def inspect_request(pixels, words, **options):
        nonlocal calls, submitted, current
        current, expected, request, adapt = inputs.popleft()
        assert pixels.ndim == 2 and pixels.dtype.name == "uint8"
        assert sha256(memoryview(pixels)).hexdigest() == expected, current
        assert words == request, (current, calls)
        assert options == dict(check_edges=False, detail=False, embed=False, adapt=adapt)
        calls += 1
        submitted += len(words)
        return verify(pixels, words, **options)

    def inspect_pair(field, crop, left, right, **options):
        nonlocal contests
        assert calls % passes == 3 % passes
        assert (current, field.key, tuple(field.box), left, right) == pairs.popleft()
        assert options == {"detail": False}
        contests += 1
        return duel(field, crop, left, right, **options)

    destination.mkdir(parents=True, exist_ok=False)
    with (
        patch.object(run, "verify", inspect_request),
        patch.object(run, "compare_field", inspect_pair),
    ):
        run.run(catalog, *captures, destination, natural=natural, complete=True)
    assert not inputs and not pairs
    assert (calls, submitted, contests) == (passes * n_pages, passes * n_fields, n_fields)
    return dict(calls=calls, submissions=submitted, closed_pairs=contests)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("cohort", choices=CATALOG)
    parser.add_argument(
        "directory", type=Path, help="Fresh output directory or existing replay with --compare-only"
    )
    parser.add_argument(
        "--compare-only",
        action="store_true",
        help="Check an existing replay without running the SDK",
    )
    args = parser.parse_args()
    check_pins(args.cohort)
    integrity()
    verified = {} if args.compare_only else rerun(args.cohort, args.directory)
    check_pins(args.cohort)
    comparison = compare_ledgers(args.cohort, args.directory)
    print(json.dumps({**verified, **comparison}, indent=2, sort_keys=True))
    if not comparison["identical_bytes"]:
        raise SystemExit(
            "The replay ledger differs. See changed_by_column and decision_changes above."
        )


if __name__ == "__main__":
    main()
