"""Rebuild and verify sealed PNGs using original PDF pages and external source labels."""

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

import numpy as np
import pypdfium2 as pdf
from PIL import Image

from anchor import markup, raw_page, vector
from fetch import ROOT, digest, verify
from geometry import info


def require(test, detail):
    if not test:
        raise ValueError(detail)


def bank(folder, stem):
    rows = [json.loads(line) for line in (folder / (stem + ".jsonl")).read_text().splitlines()]
    keys = [r["id"] for r in rows]
    require(keys == sorted(set(keys)), f"duplicate or unsorted id in {stem}")
    return {r["id"]: r for r in rows}


def validate_structure(folder):
    refs, blind, native, hashes = (
        bank(folder, s) for s in ["reference", "blind", "native", "images"]
    )
    require(
        refs and refs.keys() == blind.keys() == native.keys() == hashes.keys(),
        "manifest IDs differ",
    )
    require(len({r["pixels"] for r in hashes.values()}) == len(refs), "duplicate pixels")
    identities = set()
    matches = defaultdict(list)
    for key, r in refs.items():
        require(re.fullmatch("[0-9a-f]{24}", key), key)
        used = {(r["document"], r["page"], i) for i in r["indices"]}
        require(len(used) == len(r["base"] + r["operand"]) and not identities & used, key)
        identities.update(used)
        x0, y0, x1, y1 = r["crop"]
        w, h = x1 - x0, y1 - y0
        split = r["split"]
        require(0 < split < w and h > 0, key)
        windows = [[0, 0, split, h], [split, 0, w, h]]
        require(blind[key] == dict(id=key, boxes=windows), key)
        local = [[a - x0, b - y0, c - x0, d - y0] for a, b, c, d in r["native"]]
        require(native[key] == dict(id=key, boxes=local), key)
        for (left, t, a, b), (x, y, xm, ym) in zip(local, windows, strict=True):
            require(x <= left < a <= xm and y <= t < b <= ym, key)
        if r["arm"] == "matched":
            require(r["set"] and len(r["operand"]) == 1 and r["operand"].isdigit(), key)
            matches[r["set"]].append(r)
        else:
            require(
                r["arm"] == "power10"
                and r["set"] is None
                and r["base"] == "10"
                and r["position"] == "super",
                key,
            )
    for group, rows in matches.items():
        require(sorted(r["position"] for r in rows) == ["baseline", "sub", "super"], group)
        require(
            len({(r["family"], r["operand"], str(blind[r["id"]]["boxes"])) for r in rows}) == 1,
            group,
        )
    return refs, hashes


def confirm_markup(refs):
    files = defaultdict(dict)
    for r in refs.values():
        files[r["source"]][(r["start"], r["end"])] = r
    found = set()
    for src, targets in files.items():
        raw = (ROOT / src).read_text()
        for t in markup(ROOT / src):
            r = targets.get((t["start"], t["end"]))
            if r is None:
                continue
            key = r["id"]
            for prop in ("kind", "line", "column", "position", "base", "operand"):
                require(t[prop] == r[prop], (key, prop))
            snippet = raw[r["start"] : r["end"]]
            if r["kind"] == "digits":
                require(snippet == r["base"] + r["operand"] and r["position"] == "baseline", key)
            elif r["kind"] == "tex":
                token = "^" if r["position"] == "super" else "_"
                clean = re.sub(r"\s|<[^>]+>|<!\[CDATA\[", "", snippet)
                require(
                    snippet.startswith(r["base"])
                    and clean.endswith((token + r["operand"], token + "{" + r["operand"] + "}")),
                    key,
                )
            elif r["kind"] == "siunitx":
                require(
                    snippet[0] in "eE" and snippet[1:] == r["operand"] and r["base"] == "10", key
                )
                require(raw[: r["start"]].endswith("{" + r["mantissa"]), key)
            else:
                tag = "sup" if r["position"] == "super" else "sub"
                require(
                    r["kind"] == "jats"
                    and snippet.endswith(f"<{tag}>" + r["operand"] + f"</{tag}>"),
                    key,
                )
            support = r["anchor"]
            left, right = support["left"], support["right"]
            text = (
                t["left"][len(t["left"]) - left :] + t["base"] + t["operand"] + t["right"][:right]
            )
            require(
                left + right >= 10 and digest(text.encode()) == support["sha256"],
                (key, "source context"),
            )
            found.add(key)
    require(found == refs.keys(), "markup targets missing")


def check_pages(refs, hashes, folder, destination):
    targets = defaultdict(lambda: defaultdict(list))
    for r in refs.values():
        targets[r["pdf"]][r["page"]].append(r)
    if destination:
        destination.mkdir(exist_ok=False, parents=True)
    for file, pages in sorted(targets.items()):
        print(f"Checking {file}", flush=True)
        doc = pdf.PdfDocument(ROOT / file)
        for pn, rows in sorted(pages.items()):
            page = doc[pn - 1]
            require(page.get_rotation() == 0 and page.get_bbox()[:2] == (0, 0), file)
            vec = vector(raw_page(page))
            normalized = "".join(c for c, i in vec)
            lookup = {idx: at for at, (_, idx) in enumerate(vec)}
            tp = page.get_textpage()
            bmp = page.render(scale=3, grayscale=True)
            full = bmp.to_numpy().reshape(bmp.height, bmp.width)
            for r in rows:
                key = r["id"]
                expected = r["base"] + r["operand"]
                details = info(r, tp, *page.get_size())
                require(
                    isinstance(details, dict) and all(r[k] == v for k, v in details.items()),
                    (key, "native bounds"),
                )
                offset = lookup[r["indices"][0]]
                end = offset + len(expected)
                require(
                    [i for _, i in vec[offset:end]] == r["indices"], (key, "text-layer indices")
                )
                ctx = r["anchor"]
                area = normalized[offset - ctx["left"] : end + ctx["right"]]
                require(digest(area.encode()) == ctx["sha256"], (key, "PDF context"))
                x0, y0, x1, y1 = r["crop"]
                raw = full[y0:y1, x0:x1]
                require(raw.shape == (y1 - y0, x1 - x0), key)
                require(digest(raw.tobytes()) == hashes[key]["pixels"], (key, "pixels"))
                surround = full[y0 - 1 : y1 + 1, x0 - 1 : x1 + 1]
                edge = surround[0, 0]
                require(
                    all(
                        np.all(z == edge)
                        for z in [surround[0], surround[-1], surround[:, 0], surround[:, -1]]
                    ),
                    (key, "edge guard"),
                )
                require(
                    any(np.all(raw[:, c] == edge) for c in (r["split"] - 1, r["split"])),
                    (key, "split guard"),
                )
                name = f"{key}.png"
                if destination:
                    Image.fromarray(raw).save(destination / name)
                path = (destination or folder / "images") / name
                with Image.open(path) as loaded:
                    require(
                        loaded.mode == "L" and np.array_equal(np.asarray(loaded), raw),
                        (key, "PNG content"),
                    )
                if destination is None:
                    require(digest(path.read_bytes()) == hashes[key]["png"], (key, "PNG bytes"))
            bmp.close()
            tp.close()
            page.close()
        doc.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--panel", type=Path, default=Path("sealed"))
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--output", type=Path, help="Rebuild PNGs in this new directory")
    parser.add_argument(
        "--independent", action="store_true", help="Also match the source glyphs with pdfminer.six"
    )
    args = parser.parse_args()
    verify(fetch=args.fetch)
    refs, hashes = validate_structure(args.panel)
    confirm_markup(refs)
    check_pages(refs, hashes, args.panel, args.output)
    if args.independent:
        from crosscheck import extract

        records = [r | dict(uid=r["id"]) for r in refs.values()]
        matches, defects = extract(ROOT, records)
        require(not defects, defects[:4])
        receipt = args.panel / "crosscheck.json"
        require(matches == json.loads(receipt.read_text()), "Second-parser coordinates differ")
        print("Cross-checked", sum(len(r["boxes"]) for r in matches), "glyphs")
    print("Verified", len(refs), "locations and source crops")


if __name__ == "__main__":
    main()
