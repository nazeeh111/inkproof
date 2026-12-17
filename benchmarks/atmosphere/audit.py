"""Check a frozen selection and reconstruct a two-reader historical panel."""

import argparse
import csv
import json
import re
import subprocess
from collections import Counter
from hashlib import sha1, sha256
from io import BytesIO, StringIO
from pathlib import Path

from PIL import Image
from regions import locate
from scans import PAGES, SOURCE_SHA, decode, page_id, stored_box
from sheets import CAPACITY, NCOL, NROW, generate, ordering

ROOT = Path(__file__).resolve().parent
FAMILY = "standard-atmosphere"
BASE = "https://raw.githubusercontent.com/NWiktor/Celestial_navigation_system/"
ORIGIN = (
    BASE
    + "dcea13b1ee7e777a06ea81c7f417868dd71598ce/Docs/US_Standard_Atmosphere_1976.pdf"
)
INPUTS = ("SELECTION.md", "regions.py", "scans.py", "sheets.py")
COLUMNS = (
    "page",
    "id",
    "row",
    "column",
    "left",
    "top",
    "right",
    "bottom",
    "stored_left",
    "stored_top",
    "stored_right",
    "stored_bottom",
    "sheet",
    "slot",
    "first",
)
SHEETS = 8


def check(test, message):
    if not test:
        raise ValueError(message)


def digest(raw):
    return sha256(raw).hexdigest()


def json_file(data):
    return (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode()


def ledger(entries):
    return digest("".join(f"{sha}  {name}\n" for name, sha in entries).encode())


def fetch_source(target, pin, fetch):
    check(pin["url"] == ORIGIN and pin["sha256"] == SOURCE_SHA, "Unexpected source")
    if target.exists():
        raw = target.read_bytes()
    else:
        check(fetch, "Missing archival PDF, use --fetch")
        raw = subprocess.run(
            [
                "curl",
                "--fail",
                "--silent",
                "--show-error",
                "--location",
                "--proto",
                "=https",
                "--proto-redir",
                "=https",
                "--retry",
                "2",
                "--max-time",
                "300",
                "--max-filesize",
                "18000000",
                ORIGIN,
            ],
            stdout=subprocess.PIPE,
            check=True,
        ).stdout
    check(
        len(raw) == pin["nbytes"] and digest(raw) == SOURCE_SHA, "Source hash mismatch"
    )
    check(
        sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest() == pin["git_blob"],
        "Wrong git blob",
    )
    if not target.exists():
        target.parent.mkdir(exist_ok=True, parents=True)
        with target.open("xb") as stream:
            stream.write(raw)


def verify_images(manifest, source, fetch):
    if source:
        fetch_source(source, manifest["source"], fetch)
        originals = iter(decode(source))
    images = {}
    for number, pin in zip(PAGES, manifest["pages"], strict=True):
        name = page_id(number)
        check(
            pin["id"] == name
            and pin["number"] == number
            and pin["image"] == f"images/{name}.png",
            name,
        )
        check(pin["printed"] == number - 15 and pin["clockwise_degrees"] == 90, name)
        png = (ROOT / pin["image"]).read_bytes()
        check(digest(png) == pin["sha256"], f"File mismatch {name}")
        image = Image.open(BytesIO(png))
        check(image.format == "PNG" and image.mode == "L", name)
        check(image.size == (2544, 3296) == (pin["width"], pin["height"]), name)
        check(digest(image.tobytes()) == pin["pixels_sha256"], name)
        if source:
            page, stored, upright = next(originals)
            check(
                page == number and upright.tobytes() == image.tobytes(),
                f"Source mismatch {name}",
            )
            image = upright
        else:
            stored = image.transpose(Image.Transpose.ROTATE_90)
        check(
            stored.size == (3296, 2544) == (pin["source_width"], pin["source_height"]),
            name,
        )
        check(
            digest(stored.tobytes()) == pin["stored_pixels_sha256"],
            f"Stored pixels {name}",
        )
        images[name] = image
    if source:
        check(next(originals, None) is None, "Unexpected page")
    return images


def table_order(images):
    cells = sorted(
        ordering(locate(images)), key=lambda x: (x["page"], x["row"], x["column"])
    )
    check(len(cells) == 400, "Candidate count")
    for k, number in enumerate(PAGES):
        name = page_id(number)
        im = images[name]
        stored = im.transpose(Image.Transpose.ROTATE_90)
        used = []
        for j, field in enumerate(cells[80 * k : 80 * (k + 1)]):
            check(
                (field["page"], field["row"], field["column"])
                == (name, j // 4 + 1, 1 + j % 4),
                name,
            )
            box = field["box"]
            lft, top, right, bottom = box
            check(
                0 <= lft < right <= im.width and 0 <= top < bottom <= im.height,
                "Invalid box",
            )
            for a, b, c, d in used:
                check(
                    right <= a or lft >= c or bottom <= b or top >= d,
                    "Overlapping boxes",
                )
            used.append(box)
            raw = stored.crop(stored_box(box)).transpose(Image.Transpose.ROTATE_270)
            check(raw.tobytes() == im.crop(box).tobytes(), "Stored coordinate mismatch")
    return cells


def verify_sheets(images, cells, manifest, folder):
    entries = [
        (f"release/{file}", digest((ROOT / file).read_bytes())) for file in INPUTS
    ]
    check(entries[0][1] == manifest["selection_sha256"], "Selection changed")
    if folder:
        folder.mkdir(exist_ok=False, parents=True)
    exact = 0
    for i, sheet in generate(images, cells):
        name = f"{i:02d}.png"
        pin = manifest["sheets"][name]
        check(digest(sheet.tobytes()) == pin["pixels_sha256"], f"Sheet changed {name}")
        entries.append(("blind/" + name, pin["sha256"]))
        out = BytesIO()
        sheet.save(out, format="PNG")
        raw = out.getvalue()
        exact += int(digest(raw) == pin["sha256"])
        if folder:
            (folder / name).write_bytes(raw)
    check(
        len(entries) == SHEETS + len(INPUTS)
        and ledger(entries) == manifest["opening_sha256"],
        "Selection, scripts or original sheets changed",
    )
    return exact


def read_folder(folder):
    values = {}
    entries = []
    for i in range(1, SHEETS + 1):
        name = f"{i:02d}.txt"
        raw = (folder / name).read_bytes()
        entries.append((name, digest(raw)))
        rows = [row.split() for row in raw.decode().splitlines()]
        check(len(rows) == NROW and all(len(row) == NCOL for row in rows), name)
        for r, row in enumerate(rows):
            for c, value in enumerate(row):
                values[i, r * NCOL + c + 1] = value
    receipt = folder / "SHA256SUMS"
    if receipt.exists():
        check(
            ledger(entries) == digest(receipt.read_bytes()),
            "Reader checksum file mismatch",
        )
    return values


def reading_hash(values):
    entries = []
    for i in range(1, SHEETS + 1):
        lines = [
            " ".join(values[i, j + c] for c in range(NCOL)) + "\n"
            for j in range(1, CAPACITY + 1, NCOL)
        ]
        entries.append((f"{i:02d}.txt", digest("".join(lines).encode())))
    return ledger(entries)


def collect_values(path, key):
    rows = csv.DictReader(StringIO(path.read_text(encoding="utf-8")), delimiter="\t")
    return {(int(row["sheet"]), int(row["slot"])): row[key] for row in rows}


def decision(first, second):
    if "?" in first or "?" in second:
        return "unreadable"
    if first.endswith("!") or second.endswith("!"):
        return (
            "flagged"
            if first.removesuffix("!") == second.removesuffix("!")
            else "flagged-disagreement"
        )
    numeric = r"[+−-]?[0-9]+(?:[.·][0-9]+)?"
    if not re.fullmatch(numeric, first) or not re.fullmatch(numeric, second):
        return "nonnumeric"
    return "accepted" if first == second else "disagreement"


def annotate(cells, first, second=None):
    out = StringIO()
    writer = csv.writer(out, delimiter="\t", lineterminator="\n")
    writer.writerow(COLUMNS + (("second", "decision") if second else ()))
    words = {page_id(page): [] for page in PAGES}
    decisions = Counter()
    for cell in cells:
        key = (cell["sheet"], cell["slot"])
        page = cell["page"]
        row, col = cell["row"], cell["column"]
        identifier = f"r{row:02d}c{col}"
        box = cell["box"]
        item = (page, identifier, row, col, *box, *stored_box(box), *key, first[key])
        if second:
            choice = decision(first[key], second[key])
            decisions[choice] += 1
            item += (second[key], choice)
            if choice == "accepted":
                words[page].append(
                    {
                        "id": identifier,
                        "row": row,
                        "column": col,
                        "box": box,
                        "text": first[key],
                    }
                )
        writer.writerow(item)
    return out.getvalue().encode(), words, dict(decisions)


def output_files(cells, first, second, manifest):
    tsv, words, totals = annotate(cells, first, second)
    pages = []
    complete = 0
    periods = 0
    for pin in manifest["pages"]:
        fields = words[pin["id"]]
        complete += sum(n == 4 for n in Counter(w["row"] for w in fields).values())
        periods += sum("." in w["text"] for w in fields)
        pages.append(
            {
                "id": pin["id"],
                "family": FAMILY,
                "image": pin["image"],
                "sha256": pin["sha256"],
                "words": fields,
            }
        )
    catalog = "".join(
        json.dumps(p, ensure_ascii=False, separators=(",", ":")) + "\n" for p in pages
    ).encode()
    summary = {
        "second_sha256": reading_hash(second),
        "annotations_sha256": digest(tsv),
        "catalog_sha256": digest(catalog),
        "decisions": totals,
        "complete_rows": complete,
        "accepted_periods": periods,
    }
    return {
        "annotations.tsv": tsv,
        "pages.jsonl": catalog,
        "agreement.json": json_file(summary),
    }


def record(files):
    for path, data in files.items():
        target = ROOT / path
        if target.exists():
            check(target.read_bytes() == data, f"Refusing to replace {target}")
    for path, data in files.items():
        target = ROOT / path
        if not target.exists():
            with target.open("xb") as stream:
                stream.write(data)


def replay(args):
    manifest = json.loads((ROOT / "manifest.json").read_bytes())
    check(manifest["family"] == FAMILY, "Family mismatch")
    images = verify_images(manifest, args.source, args.fetch)
    cells = table_order(images)
    exact = verify_sheets(images, cells, manifest, args.sheets)
    first = collect_values(ROOT / "candidates.tsv", "first")
    check(reading_hash(first) == manifest["first_sha256"], "First reading changed")
    audit, _, _ = annotate(cells, first)
    check(
        digest(audit) == manifest["candidates_sha256"]
        and audit == (ROOT / "candidates.tsv").read_bytes(),
        "First reading table changed",
    )
    summary = {
        "pages": len(images),
        "positions": len(cells),
        "pdf_checked": bool(args.source),
        "matching_sheet_pixels": SHEETS,
        "matching_sheet_pngs": exact,
    }
    if args.seal_second:
        second = read_folder(args.seal_second)
        record(output_files(cells, first, second, manifest))
    if args.preparation:
        print(json.dumps({**summary, "scope": "preparation only"}, indent=2))
        return
    second = collect_values(ROOT / "annotations.tsv", "second")
    files = output_files(cells, first, second, manifest)
    for name, data in files.items():
        check((ROOT / name).read_bytes() == data, f"Screening file differs {name}")
    if args.rebuild:
        target = args.rebuild
        target.mkdir(exist_ok=False, parents=True)
        (target / "images").mkdir()
        for pin in manifest["pages"]:
            path = target / pin["image"]
            images[pin["id"]].save(path)
            check(
                digest(path.read_bytes()) == pin["sha256"],
                f"Encoded bytes differ {path}",
            )
        (target / "candidates.tsv").write_bytes(audit)
        for name, data in files.items():
            (target / name).write_bytes(data)
    print(json.dumps({**summary, **json.loads(files["agreement.json"])}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, help="verify a copy of the pinned PDF")
    parser.add_argument(
        "--fetch", action="store_true", help="download the source if missing"
    )
    parser.add_argument(
        "--sheets", type=Path, help="write shuffled crops to a fresh directory"
    )
    parser.add_argument(
        "--rebuild", type=Path, help="write a screened replica to a fresh directory"
    )
    parser.add_argument(
        "--preparation", action="store_true", help="stop at the first reading"
    )
    parser.add_argument(
        "--seal-second",
        type=Path,
        help="assemble the screen from separate original readings",
    )
    args = parser.parse_args()
    if args.fetch and not args.source:
        parser.error("--fetch requires --source")
    if args.preparation and (args.rebuild or args.seal_second):
        parser.error("--preparation cannot combine or export the screened set")
    replay(args)
