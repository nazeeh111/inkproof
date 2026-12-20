"""Verify matched inputs and regenerate unmodified script-transfer crops."""

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

import numpy as np
import pypdfium2 as pdf
from PIL import Image

from anchor import assign, reduced
from build_panel import attribution
from choose import ROLES, features
from fetch import ROOT, digest, require, verify
from geometry import info, raster_pages
from windows import split_guard, trim_hash


def manifest(folder, stem):
    rows = [
        json.loads(line)
        for line in (folder / (stem + ".jsonl")).read_text().splitlines()
    ]
    ids = [r["id"] for r in rows]
    require(ids == sorted(set(ids)), ("duplicate or unsorted IDs", stem))
    return {r["id"]: r for r in rows}


def validate_receipt(refs, receipt):
    """Check the archived second-reader evidence even without source downloads."""
    require([r["id"] for r in receipt] == list(refs), "missing independent receipts")
    positions = {
        "p": "baseline",
        "sub": "sub",
        "sup": "super",
        "msub": "sub",
        "msup": "super",
    }
    for item in receipt:
        uid = item["id"]
        row = refs[uid]
        origin = item["xml"]
        require(positions.get(origin["tag"]) == row["position"], (uid, "XML role"))
        require(
            reduced(origin["raw_base"]) == row["base"]
            and reduced(origin["raw_operand"]) == row["operand"],
            (uid, "XML characters"),
        )
        letters = item["pdfminer"]
        require(
            len(letters) == len(row["indices"]), (uid, "incomplete second extraction")
        )
        for wanted, seen in zip(row["base"] + row["operand"], letters, strict=True):
            require(reduced(seen["text"]) == wanted, (uid, "text layer differs"))
            require(
                len(seen["origin"]) == len(seen["pdfium"]) == 2
                and all(
                    abs(x - y) <= 0.10001
                    for x, y in zip(seen["origin"], seen["pdfium"], strict=True)
                ),
                (uid, "independent origins differ"),
            )


def validate(folder):
    refs, blind, native, hashes = [
        manifest(folder, stem) for stem in ("reference", "blind", "native", "images")
    ]
    require(
        refs and refs.keys() == blind.keys() == native.keys() == hashes.keys(),
        "mismatched manifests",
    )
    require(len({r["pixels"] for r in hashes.values()}) == len(refs), "repeated raster")
    require(len({r["core"] for r in refs.values()}) == len(refs), "repeated tight ink")
    membership = defaultdict(list)
    used = set()
    spans = set()
    for uid, r in refs.items():
        require(re.fullmatch("[a-f0-9]{24}", uid), uid)
        require(
            r["arm"] in ("matched", "challenge") and r["features"] == features(r), uid
        )
        require(r["anchor"]["left"] + r["anchor"]["right"] >= 10, uid)
        loc = {(r["document"], r["page"], idx) for idx in r["indices"]}
        require(
            len(loc) == len(r["base"] + r["operand"]) and not used & loc,
            (uid, "reused PDF glyph"),
        )
        used.update(loc)
        span = {
            (r["document"], r["paragraph"], idx) for idx in range(r["start"], r["end"])
        }
        require(not spans & span, (uid, "reused source occurrence"))
        spans.update(span)
        x0, y0, x1, y1 = r["crop"]
        w, h, split = x1 - x0, y1 - y0, r["split"]
        require(0 < split < w and h > 0, uid)
        primary = [[0, 0, split, h], [split, 0, w, h]]
        secondary = [[x - x0, y - y0, a - x0, b - y0] for x, y, a, b in r["native"]]
        require(blind[uid] == {"id": uid, "boxes": primary}, (uid, "blind fields"))
        require(native[uid] == {"id": uid, "boxes": secondary}, (uid, "native fields"))
        for (l, t, rx, b), (x, y, a, c) in zip(primary, secondary, strict=True):
            require(
                l <= x < a <= rx and t <= y < c <= b,
                (uid, "native outside blind aperture"),
            )
        membership[r["set"]].append(r)
    for gid, rows in membership.items():
        require(
            gid == digest("".join(sorted(r["id"] for r in rows)).encode())[:16], gid
        )
        require(
            sorted(r["position"] for r in rows) == sorted(ROLES),
            (gid, "unbalanced placement"),
        )
        require(len({r["arm"] for r in rows}) == 1, (gid, "mixed arms"))
        require(
            len({str(blind[r["id"]]["boxes"]) for r in rows}) == 1,
            (gid, "unmatched boxes"),
        )
        if rows[0]["arm"] == "matched":
            require(len({r["operand"] for r in rows}) == 1, (gid, "different operand"))
    require(
        {r["arm"] for r in refs.values()} == {"matched", "challenge"}, "missing stratum"
    )
    validate_receipt(refs, json.loads((folder / "crosscheck.json").read_bytes()))
    return refs, hashes


def verify_png(file, r, hashes, exact):
    if exact:
        require(digest(file.read_bytes()) == hashes["png"], (r["id"], "PNG file"))
    with Image.open(file) as img:
        require(
            img.format == "PNG" and img.mode == "L" and not img.info,
            (file, "PNG format or metadata"),
        )
        pixels = np.asarray(img)
    x0, y0, x1, y1 = r["crop"]
    require(pixels.shape == (y1 - y0, x1 - x0), (r["id"], "PNG dimensions"))
    require(
        digest(pixels.tobytes()) == hashes["pixels"] and trim_hash(pixels) == r["core"],
        (file, "PNG pixels"),
    )
    require(split_guard(pixels, r["split"]) == r["split_guard"], (file, "split guard"))
    return pixels


def recheck_anchors(entry, rows):
    targets = {r["id"]: r for r in rows}
    found = set()
    for a in assign(entry, preselected=targets):
        a = json.loads(json.dumps(a))
        uid = a.pop("uid")
        require(uid not in found, ("duplicate source", uid))
        for key, value in a.items():
            require(value == targets[uid][key], (uid, "source or PDF context", key))
        found.add(uid)
    require(found == targets.keys(), ("unregistered source", entry["document"]))


def check_crops(entry, rows, hashes, folder, output):
    groups = defaultdict(list)
    for row in rows:
        groups[row["page"]].append(row)
    file = ROOT / (entry["document"] + ".pdf")
    doc = pdf.PdfDocument(file)
    for pn, page, pixels in raster_pages(file, doc, groups):
        tp = page.get_textpage()
        proof = digest(pixels.tobytes())
        for r in groups[pn]:
            uid = r["id"]
            require(proof == r["page_pixels"], (uid, "full-page render differs"))
            expected = info(r, tp, page.get_height())
            require(
                isinstance(expected, dict)
                and all(r[k] == v for k, v in expected.items()),
                (uid, "glyph boxes"),
            )
            x0, y0, x1, y1 = r["crop"]
            raw = pixels[y0:y1, x0:x1]
            pad = pixels[y0 - 1 : y1 + 1, x0 - 1 : x1 + 1]
            sp = r["split"]
            require(
                all(
                    np.all(edge == 255)
                    for edge in (pad[:3], pad[-3:], pad[:, 0], pad[:, -1])
                ),
                (uid, "page guard"),
            )
            require(
                split_guard(raw, sp) == r["split_guard"],
                (uid, "unseparated groups"),
            )
            require(
                np.any(raw[:, :sp] != 255) and np.any(raw[:, sp:] != 255),
                (uid, "empty group"),
            )
            path = (output or folder / "images") / (uid + ".png")
            if output:
                Image.fromarray(raw).save(path)
            actual = verify_png(path, r, hashes[uid], exact=not output)
            require(
                np.array_equal(raw, actual), (uid, "PNG differs from intact page cut")
            )
        tp.close()
    doc.close()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--panel", type=Path, default=Path("sealed"))
    cli.add_argument(
        "--output", type=Path, help="Regenerate stimuli inside a fresh directory"
    )
    cli.add_argument(
        "--fetch",
        action="store_true",
        help="Fetch missing registered source files first",
    )
    cli.add_argument(
        "--independent",
        action="store_true",
        help="Use lxml and pdfminer.six to verify the second extraction",
    )
    cli.add_argument(
        "--compact",
        action="store_true",
        help="Check packaged manifests and PNGs only, without upstream files",
    )
    args = cli.parse_args()
    refs, hashes = validate(args.panel)
    if not args.output:
        require(
            {p.name for p in (args.panel / "images").iterdir()}
            == {uid + ".png" for uid in refs},
            "unexpected stimulus files",
        )
    if args.compact:
        require(
            not (args.output or args.fetch or args.independent),
            "compact checks are local only",
        )
        for uid, row in refs.items():
            verify_png(args.panel / "images" / (uid + ".png"), row, hashes[uid], True)
        print("Checked registered inputs and PNGs", len(refs))
        return
    docs = {d["document"]: d for d in verify(args.fetch)}
    groups = defaultdict(list)
    for r in refs.values():
        groups[r["document"]].append(r)
    require(set(groups) <= docs.keys(), "out-of-frame source")
    require(
        (args.panel / "ATTRIBUTION.md").read_text() == attribution(refs.values()),
        "attribution mismatch",
    )
    if args.output:
        args.output.mkdir(parents=True, exist_ok=False)
    for name, rows in sorted(groups.items()):
        print("Replaying", name, len(rows), flush=True)
        recheck_anchors(docs[name], rows)
        check_crops(docs[name], rows, hashes, args.panel, args.output)
    if args.independent:
        from crosscheck import inspect

        candidates = [r | {"uid": r["id"]} for r in refs.values()]
        checks, bad = inspect(candidates)
        require(not bad, (len(bad), "unconfirmed by independent parser"))
        require(
            json.loads((args.panel / "crosscheck.json").read_bytes()) == checks,
            "independent evidence differs",
        )
        print(
            "Second parsers confirm", sum(len(r["pdfminer"]) for r in checks), "glyphs"
        )
    print("Confirmed", len(refs), "unaltered publisher crops")


if __name__ == "__main__":
    main()
