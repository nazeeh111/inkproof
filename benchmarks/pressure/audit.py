"""Reconstruct the Fort William field catalog and verify its source trail."""

from __future__ import annotations

import argparse
import csv
import json
import re
import subprocess
from calendar import monthrange
from collections import Counter
from hashlib import sha1, sha256
from io import BytesIO, StringIO
from pathlib import Path

from PIL import Image
from regions import MONTHS, locate
from sheets import CAPACITY, NCOL, NROW, generate, ordering

HERE = Path(__file__).resolve().parent
FAMILY = "fort-william"
COMMIT = "168a8d56cac059a52bdac83ae801d8aa99b3326f"
BASE = f"https://raw.githubusercontent.com/philip-brohan/OCR-weatherrescue/{COMMIT}/"
HEAD = (
    "page",
    "id",
    "row",
    "column",
    "left",
    "top",
    "right",
    "bottom",
    "sheet",
    "slot",
    "visual",
    "external",
    "decision",
)
OPENING = ("SELECTION.md", "regions.py", "landmarks.json", "sheets.py")
DOCS = (
    "docs/index.rst",
    "docs/credits.rst",
    "docs/source.rst",
    "docs/instructions.rst",
    "scripts/create_data_files.py",
    "scripts/select_images.py",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return sha256(data).hexdigest()


def line(record):
    return (
        json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
    ).encode()


def sha_list(files):
    """Reproduce shasum's ledger without depending on a working directory."""
    return digest("".join(f"{sha}  {path}\n" for path, sha in files).encode())


def decision(visual, reference):
    if visual == "?":
        return "unreadable"
    token = visual.removesuffix("!")
    if not re.fullmatch(r"[0-9]+(?:[.·][0-9]+)?", token):
        return "nonnumeric"
    match = token.replace("·", ".") == reference
    if token != visual:
        return "flagged" if match else "flagged-disagreement"
    return "accepted" if match else "disagreement"


def source_paths():
    return (
        [f"images/{month}.jpg" for month in MONTHS]
        + [f"data/{month}.csv" for month in MONTHS]
        + ["images/1898-01.jpg", *DOCS]
    )


def original(source_dir, path, pin, fetch):
    """Use only the known upstream names and pinned byte identities."""
    target = source_dir / Path(path).name
    url = BASE + path
    require(
        pin["url"] == url and pin["file"] == target.name, f"Wrong source name {path}"
    )
    if target.exists():
        data = target.read_bytes()
    else:
        require(fetch, f"Missing file {target} (use --fetch to download)")
        data = subprocess.run(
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
                "150",
                "--max-filesize",
                "2000000",
                url,
            ],
            stdout=subprocess.PIPE,
            check=True,
        ).stdout
    require(
        len(data) == pin["nbytes"] and digest(data) == pin["sha256"],
        f"Bad source {path}",
    )
    blob = sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
    require(blob == pin["git_blob"], f"Bad git object for {path}")
    if not target.exists():
        with target.open("xb") as stream:
            stream.write(data)
    return data


def read_month(raw, month):
    rows = list(csv.reader(StringIO(raw.decode("ascii")), quotechar="'", strict=True))
    year_num, month_num = map(int, month.split("-"))
    days = monthrange(year_num, month_num)[1]
    require(len(rows) == days + 2 and all(len(row) == 26 for row in rows), month)
    require(rows[-1][0].strip() == rows[0][-1].strip() == "Mean", month)
    require([int(x) for x in rows[0][1:25]] == list(range(1, 25)), month)
    require([int(r[0]) for r in rows[1:-1]] == list(range(1, days + 1)), month)
    return rows


def source_replay(directory, fetch, manifest, images):
    directory.mkdir(parents=True, exist_ok=True)
    paths = source_paths()
    require(list(manifest["sources"]) == paths, "Source scope differs")
    raw = {
        path: original(directory, path, manifest["sources"][path], fetch)
        for path in paths
    }
    tables = {month: read_month(raw[f"data/{month}.csv"], month) for month in MONTHS}
    for month in MONTHS:
        with Image.open(BytesIO(raw[f"images/{month}.jpg"])) as im:
            require(
                im.format == "JPEG" and im.mode == "RGB", f"Unexpected scan {month}"
            )
            page = images["fw-" + month]
            source = im.convert("L")
            require(
                source.size == page.size and source.tobytes() == page.tobytes(),
                f"Source pixels differ for {month}",
            )
            images["fw-" + month] = source
    for month in ("1898-01", "1898-02"):
        with Image.open(BytesIO(raw[f"images/{month}.jpg"])) as im:
            band = im.crop((0, 0, im.width, 80)).tobytes()
            require(
                digest(band) == manifest["shared_header_rgb_sha256"], "Header mismatch"
            )
    require(
        b"open-government-licence/version/2/" in raw["docs/index.rst"],
        "Licence mismatch",
    )
    return tables


def image_id(name, im, png):
    return {
        "id": name,
        "image": "images/" + name + ".png",
        "sha256": digest(png),
        "width": im.width,
        "height": im.height,
        "pixels_sha256": digest(im.tobytes()),
    }


def table_order(cells):
    return sorted(cells, key=lambda item: (item["page"], item["row"], item["column"]))


def validate_cells(images, cells):
    require(len(cells) == 600, "Unexpected count of candidates")
    for i, month in enumerate(MONTHS):
        name = "fw-" + month
        page = images[name]
        checked = []
        for j, cell in enumerate(cells[100 * i : 100 * i + 100]):
            day = 1 + 10 * (i % 3) + j // 10
            hour = 1 + 14 * (i // 3) + j % 10
            require(
                (cell["page"], cell["row"], cell["column"]) == (name, day, hour),
                f"Unexpected table position {name} {j}",
            )
            a, b, c, d = cell["box"]
            require(0 <= a < c <= page.width and 100 <= b < d <= page.height, "Bad box")
            for x, y, right, bottom in checked:
                require(
                    c <= x or a >= right or d <= y or b >= bottom, "Overlapping fields"
                )
            checked.append((a, b, c, d))


def assemble(cells, pages, visual, external):
    """Return the exact audit TSV, accepted JSONL and screening summary."""
    readings = {p["id"]: [] for p in pages}
    stream = StringIO()
    writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
    writer.writerow(HEAD)
    counts = Counter()
    for cell, seen, expected in zip(cells, visual, external, strict=True):
        day, hour = cell["row"], cell["column"]
        identifier = f"d{day:02d}h{hour:02d}"
        require(re.fullmatch(r"[0-9]\.[0-9]{3}", expected), "Unexpected monthly value")
        choice = decision(seen, expected)
        counts[choice] += 1
        writer.writerow(
            (
                cell["page"],
                identifier,
                day,
                hour,
                *cell["box"],
                cell["sheet"],
                cell["slot"],
                seen,
                expected,
                choice,
            )
        )
        if choice == "accepted":
            readings[cell["page"]].append(
                {
                    "id": identifier,
                    "row": day,
                    "column": hour,
                    "box": cell["box"],
                    "text": seen,
                }
            )
    catalog = b"".join(
        line(
            {
                "id": p["id"],
                "family": FAMILY,
                "image": p["image"],
                "sha256": p["sha256"],
                "words": readings[p["id"]],
            }
        )
        for p in pages
    )
    return stream.getvalue().encode(), catalog, dict(counts)


def visual_commitment(cells, visual):
    keyed = {
        (x["sheet"], x["slot"]): token for x, token in zip(cells, visual, strict=True)
    }
    files = []
    for i in range(1, 1 + len(cells) // CAPACITY):
        rows = [
            " ".join(keyed[i, j + 1] for j in range(r * NCOL, (r + 1) * NCOL))
            for r in range(NROW)
        ]
        files.append(
            (f"scratch/reading/{i:02d}.txt", digest(("\n".join(rows) + "\n").encode()))
        )
    return sha_list(files)


def external_values(cells, tables):
    return [tables[x["page"][3:]][x["row"]][x["column"]] for x in cells]


def check_sheets(images, cells, manifest, export):
    # The reading-time scripts were formatted after capture. Preserve their
    # historical digests, then check the current implementation against every
    # recorded box, shuffled position and pixel.
    entries = []
    for name in OPENING:
        pin = (
            manifest["opening_code_sha256"][name]
            if name.endswith(".py")
            else digest((HERE / name).read_bytes())
        )
        entries.append((f"release/{name}", pin))
    require(len(manifest["sheets"]) == len(cells) // CAPACITY, "Reading sheet count")
    if export:
        export.mkdir(parents=True, exist_ok=False)
    exact = 0
    for i, sheet in generate(images, cells):
        target = f"{i:02d}.png"
        pin = manifest["sheets"][target]
        require(
            digest(sheet.tobytes()) == pin["pixels_sha256"], f"Sheet pixels differ {i}"
        )
        out = BytesIO()
        sheet.save(out, format="PNG")
        png = out.getvalue()
        exact += digest(png) == pin["sha256"]
        entries.append(("blind/" + target, pin["sha256"]))
        if export:
            (export / target).write_bytes(png)
    require(
        sha_list(entries) == manifest["opening_sha256"],
        "Selection or sheet commitment differs",
    )
    return exact


def check_secondary(cells, records, manifest):
    """Compare the separate reading without changing the catalog or screen."""
    base = HERE / "secondary"
    files = []
    responses = {}
    for i in range(1, 1 + len(cells) // CAPACITY):
        name = f"{i:02d}.txt"
        raw = (base / name).read_bytes()
        files.append((name, digest(raw)))
        rows = [line.split() for line in raw.decode().splitlines()]
        require(
            len(rows) == NROW and all(len(row) == NCOL for row in rows),
            f"Reader sheet shape differs {name}",
        )
        for r, row in enumerate(rows):
            for j, token in enumerate(row):
                responses[i, r * NCOL + j + 1] = token
    require(
        sha_list(files)
        == manifest["secondary_sha256"]
        == digest((base / "SHA256SUMS").read_bytes()),
        "Independent reading mismatch",
    )
    total = Counter()
    for cell, record in zip(cells, records, strict=True):
        value = responses[cell["sheet"], cell["slot"]]
        total["flagged"] += int(value.endswith("!"))
        total["partial_or_unknown"] += int("?" in value)
        if record["decision"] == "accepted":
            if value.removesuffix("!") != record["visual"]:
                total["different"] += 1
            elif value.endswith("!"):
                total["flagged_match"] += 1
            else:
                total["unflagged_match"] += 1
    return dict(total)


def replay(args):
    manifest = json.loads((HERE / "manifest.json").read_bytes())
    require(
        manifest["commit"] == COMMIT and manifest["family"] == FAMILY, "Wrong release"
    )
    require(
        digest((HERE / "SELECTION.md").read_bytes()) == manifest["selection_sha256"],
        "Sampling rule mismatch",
    )
    images = {}
    pages = []
    for month in MONTHS:
        name = "fw-" + month
        png = (HERE / f"images/{name}.png").read_bytes()
        im = Image.open(BytesIO(png))
        require(im.mode == "L" and im.format == "PNG", "Wrong image format")
        images[name] = im
        pages.append(image_id(name, im, png))
    require(pages == manifest["pages"], "Page, file or pixel mismatch")
    tables = (
        source_replay(args.sources, args.fetch, manifest, images)
        if args.sources
        else None
    )
    cells = table_order(ordering(locate(images)))
    validate_cells(images, cells)
    raw = (HERE / "annotations.tsv").read_bytes()
    records = list(csv.DictReader(StringIO(raw.decode()), delimiter="\t"))
    seen = [row["visual"] for row in records]
    require(
        visual_commitment(cells, seen) == manifest["reading_sha256"],
        "Visual record changed",
    )
    refs = [row["external"] for row in records]
    if tables is not None:
        refs_from_csv = external_values(cells, tables)
        require(refs_from_csv == refs, "Monthly CSV mismatch")
        refs = refs_from_csv
    tsv, catalog, screen = assemble(cells, pages, seen, refs)
    require(screen == manifest["decisions"], "Screening counts differ")
    require(
        tsv == raw and digest(tsv) == manifest["annotations_sha256"],
        "Audit table mismatch",
    )
    require(
        catalog == (HERE / "pages.jsonl").read_bytes()
        and digest(catalog) == manifest["catalog_sha256"],
        "Catalog mismatch",
    )
    secondary = check_secondary(cells, records, manifest)
    exact = check_sheets(images, cells, manifest, args.sheets)
    if args.rebuild:
        root = args.rebuild
        root.mkdir(exist_ok=False, parents=True)
        (root / "images").mkdir()
        for page in pages:
            path = root / page["image"]
            images[page["id"]].save(path)
            require(
                digest(path.read_bytes()) == page["sha256"], f"PNG byte mismatch {path}"
            )
        (root / "pages.jsonl").write_bytes(catalog)
        (root / "annotations.tsv").write_bytes(tsv)
    print(
        json.dumps(
            {
                "pages": len(pages),
                "candidates": len(cells),
                "decisions": screen,
                "secondary": secondary,
                "checked_source_files": len(source_paths()) if args.sources else 0,
                "matching_sheet_pixels": len(manifest["sheets"]),
                "matching_sheet_pngs": exact,
                "catalog_sha256": digest(catalog),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--sources",
        type=Path,
        help="check the original image, CSV and provenance files",
    )
    parser.add_argument(
        "--fetch", action="store_true", help="download absent originals with curl"
    )
    parser.add_argument(
        "--rebuild", type=Path, help="write a replica to a new directory"
    )
    parser.add_argument(
        "--sheets", type=Path, help="write shuffled reading sheets to a new directory"
    )
    options = parser.parse_args()
    if options.fetch and not options.sources:
        parser.error("--fetch needs --sources")
    replay(options)
