"""Check and reconstruct the InkProof real-data release. Offline by default."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from urllib.request import urlopen

from PIL import Image

HERE = Path(__file__).resolve().parent
SOURCE_URL = re.compile(
    r"https://raw\.githubusercontent\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/"
    r"[a-f0-9]{40}/[A-Za-z0-9./_-]+"
)


def check(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def source_file(cache, name, source, fetch):
    url = source["url"]
    check(SOURCE_URL.fullmatch(url) and ".." not in url, f"Unexpected source {url}")
    check(name == url.rsplit("/", 1)[1], f"Unexpected file name {name}")
    size = source["bytes"]
    check(0 < size <= 16 * 1024 * 1024, f"Unexpected file size {size}")
    path = cache / name
    if not path.exists() and fetch:
        cache.mkdir(parents=True, exist_ok=True)
        print(f"Fetching {name}", flush=True)
        with urlopen(url, timeout=120) as response:
            content = response.read(size + 1)
        check(digest(content) == source["sha256"], f"Download mismatch for {url}")
        with path.open("xb") as fh:
            fh.write(content)
    check(path.is_file(), f"Missing {path}. Add --fetch to retrieve pinned originals.")
    check(path.stat().st_size == size, f"Size mismatch for {path}")
    check(digest(path.read_bytes()) == source["sha256"], f"Digest mismatch for {path}")
    return path


def source_image(path, page):
    if page["method"] == "image":
        with Image.open(path) as raw:
            image = raw.convert("L")
        if "source_rect" in page:
            image = image.crop(tuple(page["source_rect"]))
        return image

    import pypdfium2 as pdf

    with pdf.PdfDocument(path) as document:
        leaf = document[page["page"] - 1]
        if page["method"] == "embedded-image":
            # The scan has one full-page image. Ignore the OCR text layer entirely.
            (scan,) = list(leaf.get_objects(filter=[pdf.raw.FPDF_PAGEOBJ_IMAGE]))
            bitmap = scan.get_bitmap()
        else:
            check(page["method"] == "pdf-raster", f"Unknown method on {page['id']}")
            bitmap = leaf.render(scale=page["scale"])
        return bitmap.to_pil().convert("L").copy()


def check_source_labels(path, page, words):
    """For born-digital pages only, compare text and geometry to the source PDF."""
    import pdfplumber

    with pdfplumber.open(path, pages=[page["page"]]) as document:
        items = document.pages[0].extract_words(x_tolerance=1, y_tolerance=1)
    scale = page["scale"]
    for word in words:
        x0, y0, x1, y1 = word["box"]
        x = (x0 + x1) / (2 * scale)
        y = (y0 + y1) / (2 * scale)
        matches = [
            item["text"]
            for item in items
            if item["x0"] <= x < item["x1"] and item["top"] <= y < item["bottom"]
        ]
        check(matches == [word["text"]], f"PDF text mismatch for {word['id']}")


def annotations(pages):
    """Reconstruct release labels solely from the two reads or published vectors."""
    words = defaultdict(list)
    seen = set()
    slots = set()
    counts = Counter()
    with (HERE / "annotations.tsv").open(encoding="utf-8", newline="") as fh:
        for entry in csv.DictReader(fh, delimiter="\t"):
            pid, wid = entry["page"], entry["id"]
            page = pages[pid]
            row, column = int(entry["row"]), int(entry["column"])
            check(wid == f"{pid}-r{row:02d}c{column:02d}", f"Invalid ID {wid}")
            check(wid not in seen, f"Duplicate {wid}")
            seen.add(wid)
            x0, y0, x1, y1 = (int(entry[k]) for k in ("x0", "y0", "x1", "y1"))
            w, h = page["size"]
            check(0 <= x0 < x1 <= w and 0 <= y0 < y1 <= h, f"Invalid box for {wid}")
            first, second = entry["first"], entry["second"]
            check(entry["note"] in ("", "review", "mark"), f"Unknown flag for {wid}")
            if page["kind"] == "born-digital":
                check(not any(entry[k] for k in ("second", "slot", "sheet", "note")), wid)
                status = "source"
            else:
                sheet, slot = entry["sheet"], int(entry["slot"])
                check((sheet, slot) not in slots and 1 <= slot <= 48, wid)
                slots.add((sheet, slot))
                check(bool(second), f"Missing second reading for {wid}")
                if first != second or "?" in (first, second):
                    status = "disputed"
                elif entry["note"]:
                    status = "flagged"
                else:
                    status = "agreed"
            check(entry["status"] == status, f"Invalid decision for {wid}")
            counts[status] += 1
            if status in {"flagged", "disputed"}:
                continue
            check(re.fullmatch(r"[0-9,.·]+", first), f"Unexpected glyph for {wid}")
            box = [x0, y0, x1, y1]
            for other in words[pid]:
                a, b, c, d = other["box"]
                check(
                    max(x0, a) >= min(x1, c) or max(y0, b) >= min(y1, d),
                    f"Overlapping fields {wid}, {other['id']}",
                )
            item = {"id": wid, "text": first, "box": box, "row": row, "column": column}
            if "·" in first:
                item["normalized_text"] = first.replace("·", ".")
            words[pid].append(item)
    check(len(slots) == 960, "Expected 960 paired scan readings")
    expected = {"agreed": 919, "source": 608, "flagged": 24, "disputed": 17}
    check(dict(counts) == expected, f"Unexpected counts {counts}")
    return words


def artifact(split):
    check(split in ("test", "dev"), f"Unexpected split {split}")
    return "pages.jsonl" if split == "test" else "dev.jsonl"


def audit(cache=None, fetch=False, output=None):
    manifest = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
    pages = {p["id"]: p for p in manifest["pages"]}
    check(len(pages) == len(manifest["pages"]) == 13, "Unexpected page inventory")
    words = annotations(pages)
    check(set(words) == set(pages), "Missing page annotations")
    check(not fetch or cache is not None, "--fetch requires --sources")
    check(output is None or cache is not None, "--rebuild requires --sources")
    if output is not None:
        output.mkdir(parents=True, exist_ok=True)
        check(not any(output.iterdir()), "Choose an empty reconstruction directory")
        (output / "images").mkdir()
    splits = defaultdict(set)
    catalogs = defaultdict(list)
    images = set()
    for pid, metadata in pages.items():
        page = dict(metadata)
        split = page["split"]
        name = page["source"].rsplit("/", 1)[1]
        source = manifest["sources"][name]
        check(page["source"] == source["url"], f"Bad URL for {pid}")
        check(page["source_sha256"] == source["sha256"], f"Bad source digest for {pid}")
        splits[split].update((page["family"], source["sha256"]))
        check(page["image"] == f"images/{pid}.png", f"Bad path for {pid}")
        path = HERE / page["image"]
        if cache is not None:
            original = source_file(cache, name, source, fetch)
            image = source_image(original, page)
            if page["kind"] == "born-digital":
                check_source_labels(original, page, words[pid])
            check(
                digest(image.tobytes()) == page["pixel_sha256"],
                f"Decoded pixels differ on {pid}. Check renderer and font environment.",
            )
            if output is not None:
                path = output / page["image"]
                image.save(path)
        check(digest(path.read_bytes()) == page["sha256"], f"PNG digest mismatch on {pid}")
        with Image.open(path) as image:
            check(image.mode == "L" and list(image.size) == page["size"], pid)
            raw_hash = digest(image.tobytes())
            check(raw_hash == page["pixel_sha256"] and raw_hash not in images, pid)
            images.add(raw_hash)
            for item in words[pid]:
                low, high = image.crop(item["box"]).getextrema()
                check(high - low >= 15, f"Insufficient pixel variation in {item['id']}")
        # Preserve the original development record and its byte representation.
        if split == "dev":
            for key in ("pixel_sha256", "typefaces", "method"):
                page.pop(key, None)
        page["words"] = words[pid]
        catalogs[artifact(split)].append(json.dumps(page, ensure_ascii=False))
        print(f"{pid}  {len(words[pid])} fields", flush=True)
    check(not splits["test"] & splits["dev"], "Family or source leaked across splits")
    for name, lines in catalogs.items():
        payload = ("\n".join(lines) + "\n").encode()
        if output is None:
            check((HERE / name).read_bytes() == payload, f"Catalog differs for {name}")
        else:
            (output / name).write_bytes(payload)
    print("Verified 13 pages, 1,402 test fields, 125 development fields and 41 exclusions.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", type=Path, help="also compare pinned original files")
    parser.add_argument(
        "--fetch", action="store_true", help="download missing originals into --sources"
    )
    parser.add_argument(
        "--rebuild", type=Path, help="regenerate images and JSONL in an empty directory"
    )
    args = parser.parse_args()
    audit(args.sources, args.fetch, args.rebuild)
