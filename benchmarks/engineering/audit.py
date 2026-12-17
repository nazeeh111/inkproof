"""Validate the frozen catalog and reconstruct the selected fields without reading any PDF text."""

import argparse
import csv
import hashlib
import io
import json
import re
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from cells import BLOCKS, cells, pgid, sheets
from PIL import Image

ROOT = Path(__file__).resolve().parent


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fetch_pdf(directory, filename, meta, fetch):
    path = directory / filename
    if not path.exists() and fetch:
        require(
            re.fullmatch(
                r"https://raw\.githubusercontent\.com/[^/]+/[^/]+/[a-f0-9]{40}/.*",
                meta["url"],
            ),
            filename,
        )
        directory.mkdir(exist_ok=True, parents=True)
        with urlopen(meta["url"], timeout=100) as response:
            data = response.read(meta["bytes"] + 1)
        require(
            sha(data) == meta["sha256"],
            f"Download failed integrity check for {filename}",
        )
        with path.open("xb") as f:
            f.write(data)
    data = path.read_bytes()
    require(
        len(data) == meta["bytes"] and sha(data) == meta["sha256"],
        f"Invalid original {filename}",
    )
    git_blob = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
    require(git_blob == meta["git_blob"], f"Unexpected git blob for {filename}")
    return data


def decode(pdf, index):
    pg = pdf[index - 1]
    try:
        (obj,) = pg.get_objects(filter=[3])
        bounds = (0.0, 0.0, *pg.get_size())
        require(
            all(
                abs(a - b) < 0.01 for a, b in zip(obj.get_bounds(), bounds, strict=True)
            ),
            "Expected a page-filling image",
        )
        bm = obj.get_bitmap(render=False)
        try:
            image = bm.to_pil().convert("L")
            require(image.size == obj.get_px_size(), "Wrong original dimensions")
            return image
        finally:
            bm.close()
    finally:
        pg.close()


def status(first, second):
    if "?" in first + second:
        return "illegible"
    if first.rstrip("!") != second.rstrip("!"):
        return "disagree"
    if "!" in first + second:
        return "flagged"
    return "keep"


def read_annotations():
    with (ROOT / "annotations.tsv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    entries = {r["id"]: r for r in rows}
    require(len(entries) == len(rows), "Duplicate annotation")
    return entries


def serialize(pages):
    return "".join(
        json.dumps(p, ensure_ascii=False, separators=(",", ":")) + "\n" for p in pages
    ).encode()


def audit(args):
    m = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    for filename in ("annotations.tsv", "pages.jsonl"):
        require(
            sha((ROOT / filename).read_bytes()) == m["checksums"][filename], filename
        )
    entries = read_annotations()
    refs = {}
    if args.sources:
        import pypdfium2 as pdfium

        for filename, source in m["sources"].items():
            refs[filename] = pdfium.PdfDocument(
                fetch_pdf(args.sources, filename, source, args.fetch)
            )
    if args.rebuild:
        args.rebuild.mkdir(exist_ok=False, parents=True)
        (args.rebuild / "images").mkdir()
    require([p["page"] for p in m["pages"]] == list(BLOCKS), "Page list changed")
    pairs = []
    pages = []
    seen = set()
    for p in m["pages"]:
        pn = p["page"]
        require(p["id"] == pgid(pn) and p["image"] == f"images/{p['id']}.png", p["id"])
        meta = m["sources"][p["original"]]
        require(
            (p["source"], p["source_sha256"]) == (meta["url"], meta["sha256"]), p["id"]
        )
        data = (ROOT / p["image"]).read_bytes()
        require(sha(data) == p["sha256"], p["image"])
        im = Image.open(io.BytesIO(data))
        require(
            im.mode == "L"
            and list(im.size) == p["size"]
            and sha(im.tobytes()) == p["pixel_sha256"],
            p["image"],
        )
        if refs:
            im = decode(refs[p["original"]], pn)
            require(sha(im.tobytes()) == p["pixel_sha256"], p["image"])
            regenerated = io.BytesIO()
            im.save(regenerated, format="PNG")
            require(
                regenerated.getvalue() == data, f"PNG bytes differ for {p['image']}"
            )
            if args.rebuild:
                (args.rebuild / p["image"]).write_bytes(regenerated.getvalue())
        all_boxes = []
        words = []
        for word in cells(pn, im):
            key = word["id"]
            require(key not in seen, key)
            seen.add(key)
            x, y, r, b = word["box"]
            require(0 <= x < r <= im.width and 0 <= y < b <= im.height, key)
            for other, (u, v, s, t) in all_boxes:
                if r <= u or x >= s or b <= v or y >= t:
                    continue
                # Only a single shared row of scan debris on two withheld candidates.
                require(
                    (other, key) == ("wsp679a-55-r03c01", "wsp679a-55-r04c01")
                    and t - y == 1
                    and entries[key]["status"] == entries[other]["status"] == "flagged",
                    f"Overlap near {key}",
                )
            all_boxes.append((key, word["box"]))
            crop = im.crop(word["box"])
            require(crop.getextrema() == (0, 255), f"Check contrast for {key}")
            pairs.append((key, crop))
            entry = entries[key]
            require(json.loads(entry["box"]) == word["box"], key)
            a, c = entry["first"], entry["second"]
            require(entry["status"] == status(a, c), key)
            if entry["status"] == "keep":
                require(
                    re.fullmatch(
                        r"[+-]?(?:[0-9]+(?:,[0-9]{3})*(?:[.·][0-9]+)?|[.·][0-9]+)", a
                    ),
                    f"Invalid number at {key}",
                )
                words.append(dict(**word, text=a))
        pages.append(
            {**{k: p[k] for k in ("id", "family", "image", "sha256")}, "words": words}
        )
    require(seen == set(entries), "Unexpected annotations")
    require(
        len({p["pixel_sha256"] for p in m["pages"]}) == len(pages), "Duplicate page"
    )
    for pdf in refs.values():
        pdf.close()
    catalog = serialize(pages)
    require(
        (ROOT / "pages.jsonl").read_bytes() == catalog,
        "Catalog differs from the screened readings",
    )
    if args.rebuild:
        (args.rebuild / "pages.jsonl").write_bytes(catalog)
    with TemporaryDirectory() as tmp:
        folder = args.sheets or Path(tmp)
        if args.sheets:
            folder.mkdir(exist_ok=False, parents=True)
        mapping = sheets(pairs, folder)
        hashes = {f.name: sha(f.read_bytes()) for f in folder.glob("*.png")}
        require(
            hashes == m["blind_sheets"],
            "The regenerated blind sheets differ from the originals",
        )
        for key, (sheet, slot) in mapping.items():
            require(
                (entries[key]["sheet"], int(entries[key]["slot"])) == (sheet, slot), key
            )
    counts = Counter(r["status"] for r in entries.values())
    print(f"{len(pages)} pages, {len(entries)} candidates, {counts['keep']} retained")
    print("catalog SHA-256", sha(catalog))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--sources",
        type=Path,
        help="Directory of original PDFs for full reconstruction",
    )
    parser.add_argument(
        "--fetch",
        action="store_true",
        help="Download missing, hash-pinned PDF originals",
    )
    parser.add_argument(
        "--rebuild",
        type=Path,
        help="Reconstruct images and catalog in this new directory",
    )
    parser.add_argument(
        "--sheets",
        type=Path,
        help="Write new shuffled reading sheets into this new directory",
    )
    options = parser.parse_args()
    if (options.fetch or options.rebuild) and not options.sources:
        parser.error("Pass --sources too")
    audit(options)
