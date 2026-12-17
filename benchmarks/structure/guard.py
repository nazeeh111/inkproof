"""Compare support withdrawals on the original US set or the separate EU excerpts."""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from urllib.request import urlopen
from xml.etree import ElementTree

import cv2
import pypdfium2 as pdf

from .cases import HERE, SCALE, encode, prepare, prepare_region, sha
from .observations import STATUS, controls, pad, relations, words
from .run import verify_lock

METHODS = ("boxes", "simple", "geometry", "foreground", "exclusive", "connected")
TRUE = (0, 3, 5)
FALSE = (1, 2, 4, 6)


def prepare_eu(directory, fetch):
    """Apply the original region builder unchanged, recording unsupported PDF frames."""
    manifest = json.loads((HERE / "eu-sources.json").read_bytes())
    if fetch:
        directory.mkdir(parents=True, exist_ok=True)
    for name, expected in manifest["sha256"].items():
        target = directory / name
        if not target.exists() and fetch:
            with urlopen(manifest["base"] + name, timeout=60) as stream:
                body = stream.read(1 << 20)
            if sha(body) != expected:
                raise ValueError(f"Unexpected download for {name}")
            with target.open("xb") as handle:
                handle.write(body)
        if sha(target.read_bytes()) != expected:
            raise ValueError(f"Unexpected file contents for {name}")
    counts, entries, regions = Counter(), {}, []
    for name in sorted(manifest["sha256"]):
        if not name.endswith(".pdf"):
            continue
        counts["excerpts"] += 1
        path = directory / name
        xml = ElementTree.parse(path.with_name(path.stem + "-str.xml"))
        with pdf.PdfDocument(path) as doc:
            for ti, table in enumerate(xml.findall("table"), 1):
                counts["tables"] += 1
                for ri, node in enumerate(table.findall("region"), 1):
                    key = f"{path.stem}/{ti}/{ri}"
                    pn = int(node.attrib["page"])
                    page = doc[pn - 1]
                    try:
                        if page.get_rotation():
                            info = dict(
                                page=pn,
                                cells=len(node.findall("cell")),
                                invalid_region=f"rotation {page.get_rotation()} degrees",
                            )
                            record = None
                        else:
                            info, record = prepare_region(path, key, node, page)
                    finally:
                        page.close()
                    entries[key] = info
                    counts["regions"] += 1
                    counts["cells"] += info["cells"]
                    if record is None:
                        counts["invalid_regions"] += 1
                        counts["invalid_region_cells"] += info["cells"]
                        continue
                    if record.crosses:
                        regions.append(record)
                    counts.update(info["excluded"])
                    for field in ("numeric", "matching_numeric", "eligible"):
                        counts[field] += info[field]
    counts.update(
        eligible_regions=len(regions),
        eligible_tables=len({r.key.rsplit("/", 1)[0] for r in regions}),
        eligible_excerpts=len({r.path for r in regions}),
    )
    return {"counts": dict(counts), "regions": entries}, regions


def decisions(layout, image, submitted, claims):
    """One base pass, two overlap vetoes, two ways to remeasure contested ink."""
    from inkproof import ownership

    base = layout.inspect_layout(image, submitted, claims)
    boxes, _ = layout._index(submitted, image.shape)
    wanted = {k for o in base if o["status"] == "supported" for k in o["ids"]}
    overlaps = {"geometry": set(), "foreground": set()}
    for key, b, shared in ownership._overlaps(boxes, wanted):
        overlaps["geometry"].add(key)
        _, ink = cv2.threshold(b.crop(image), 0, 1, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
        if int(ink[shared].sum()) >= max(6, 0.02 * cv2.countNonZero(ink)):
            overlaps["foreground"].add(key)
    codes = {"original": "".join(STATUS[o["status"]] for o in base)}
    matched = [controls(layout, boxes, rel) for rel in claims]
    codes["boxes"] = "".join(a for a, _ in matched)
    codes["simple"] = "".join(b for _, b in matched)
    for method, rejected in overlaps.items():
        codes[method] = "".join(
            "a"
            if o["status"] == "supported" and rejected.intersection(o["ids"])
            else STATUS[o["status"]]
            for o in base
        )
    for method in ("exclusive", "connected"):
        revised = ownership.inspect_ownership(
            image, submitted, claims, observations=base, method=method
        )
        codes[method] = "".join(STATUS[o["status"]] for o in revised)
        for a, b in zip(codes["original"], codes[method], strict=True):
            if a != b and (a, b) != ("s", "a"):
                raise ValueError("Unexpected status change")
    return codes


def measure(layout, regions):
    for region in regions:
        with pdf.PdfDocument(region.path) as doc:
            page = doc[region.page - 1]
            try:
                bitmap = page.render(scale=SCALE, grayscale=True)
                try:
                    image = bitmap.to_numpy().copy()
                finally:
                    bitmap.close()
            finally:
                page.close()
        claims = [r for cross in region.crosses for r in relations(cross)]
        altered = {k: pad(k, b, image.shape[1], image.shape[0]) for k, b in region.boxes.items()}
        arms = {
            "source": decisions(layout, image, words(region.boxes), claims),
            "padded": decisions(layout, image, words(altered), claims),
        }
        for index, cross in enumerate(region.crosses):
            row = {"table": region.key, "center": cross[0]}
            for arm, codes in arms.items():
                row[arm] = {k: v[7 * index : 7 * (index + 1)] for k, v in codes.items()}
            yield row


def tally(rows, arm, detail=False):
    out = {}
    for method in ("original", *METHODS):
        values = [row[arm][method] for row in rows]
        n = [sum(v[j] == "s" for v in values) for j in range(7)]
        out[method] = {"correct": sum(n[j] for j in TRUE), "incorrect": sum(n[j] for j in FALSE)}
        if detail:
            out[method]["supported_by_claim"] = n
    return out


def evaluate(rows, cohort):
    result = {"cohort": cohort, "centers": len(rows)}
    for arm in ("source", "padded"):
        result[arm] = tally(rows, arm, True)
    if cohort == "eu":
        before, after = result["padded"]["original"], result["padded"]["connected"]
        enough = before["incorrect"] >= 30 and before["correct"] > 0
        passed = (
            100 * after["incorrect"] <= 20 * before["incorrect"]
            and 100 * after["correct"] >= 97 * before["correct"]
        )
        result["decision"] = ("met" if passed else "missed") if enough else "unevaluable"
    return result


def grouped(rows, by_excerpt):
    groups = defaultdict(list)
    for row in rows:
        key = row["table"].split("/")[0] if by_excerpt else row["table"].rsplit("/", 1)[0]
        groups[key].append(row)
    return {
        k: {"centers": len(v), "source": tally(v, "source"), "padded": tally(v, "padded")}
        for k, v in groups.items()
    }


def main():
    from inkproof import ownership

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cohort", choices=("eu", "us"), required=True)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--fetch", action="store_true")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--output", type=Path)
    args = parser.parse_args()
    cv2.setNumThreads(1)
    layout = verify_lock()
    lock = json.loads((HERE / "ownership-lock.json").read_bytes())
    if sha(Path(ownership.__file__).read_bytes()) != lock["ownership_sha256"]:
        raise ValueError("Changed ownership module")
    for name, expected in lock["files"].items():
        if sha((HERE / name).read_bytes()) != expected:
            raise ValueError(f"Changed protocol file: {name}")
    if args.cohort == "eu":
        inventory, regions = prepare_eu(args.data, args.fetch)
        expected = HERE / "eu-eligibility.json"
    else:
        inventory, regions = prepare(args.data, args.fetch)
        expected = HERE / "eligibility.json"
    if encode(inventory) != expected.read_bytes():
        raise ValueError("Eligibility has changed")
    print(json.dumps(inventory["counts"], sort_keys=True), flush=True)
    if args.check:
        return
    if args.output.exists():
        parser.error("Use a new results directory")
    rows = list(measure(layout, regions))
    if len(rows) != inventory["counts"]["eligible"]:
        raise ValueError("Unexpected number of centers")
    if args.cohort == "us":
        path = HERE.parent / "results" / "structure" / "claims.jsonl"
        original = {r["center"]: r for r in map(json.loads, path.read_bytes().splitlines())}
        if any(
            r[arm][key] != original[r["center"]][arm][old]
            for r in rows
            for arm in ("source", "padded")
            for key, old in (("original", "ink"), ("boxes", "boxes"), ("simple", "simple"))
        ):
            raise ValueError("Base decisions differ from published US results")
    summary = evaluate(rows, args.cohort)
    summary["lock_sha256"] = sha((HERE / "ownership-lock.json").read_bytes())
    summary["pdfium"] = str(pdf.PDFIUM_INFO)
    summary["opencv"] = cv2.__version__
    args.output.mkdir(parents=True)
    with (args.output / "claims.jsonl").open("x", encoding="utf8") as handle:
        for row in rows:
            print(json.dumps(row, sort_keys=True, separators=(",", ":")), file=handle)
    for name, data in [
        ("summary", summary),
        ("tables", grouped(rows, False)),
        ("excerpts", grouped(rows, True)),
    ]:
        (args.output / f"{name}.json").write_bytes(encode(data))


if __name__ == "__main__":
    main()
