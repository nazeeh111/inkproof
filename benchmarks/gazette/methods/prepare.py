"""Reproduce fixed native crops and order-blind visual inspection sheets."""
from argparse import ArgumentParser
from collections import defaultdict
from io import BytesIO
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

from source import (HOME, audit_selection, check_seal, digest, encode, jsonl,
                    load_sample, require, scan_image, store)


def png(im):
    buf = BytesIO()
    im.save(buf, format="PNG", compress_level=6)
    return buf.getvalue()


def read_records(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def sheets(pieces, selected, out):
    out.mkdir(parents=True, exist_ok=True)
    font = ImageFont.load_default(size=20)
    for start in range(0, len(selected), 30):
        batch = selected[start:start + 30]
        # 3 columns x 10 rows. Native crops are integer enlarged for review only.
        max_w = max(pieces[x["id"]].width for x in batch)
        max_h = max(pieces[x["id"]].height for x in batch)
        z = max(1, min(4, 600 // max_w, 173 // max_h))
        w = max(250, z * max_w + 56)
        h = max(100, z * max_h + 18)
        canvas = Image.new("L", (3 * w, 10 * h), 220)
        d = ImageDraw.Draw(canvas)
        for i, row in enumerate(batch):
            require(row["slot"] == i+1 and row["sheet"] == 1 + start//30, "Review order")
            im = pieces[row["id"]]
            im = im.resize((im.width*z, im.height*z), Image.Resampling.NEAREST)
            x, y = (i % 3) * w, (i // 3) * h
            d.text((x+5, y+h//2-12), f"{i+1:02}", fill=15, font=font)
            canvas.paste(im, (x+35+(w-40-im.width)//2, y+(h-im.height)//2))
        store(out / f"{1+start//30:02}.png", png(canvas))


def prepare(cache, out, fetch):
    scans, rows, selected = load_sample(cache, fetch)
    info = audit_selection(scans, rows, selected, out / "source_audit")
    check_seal("custody/INITIAL_DRAW.sha256")
    print(f"Reverified the draw of {len(selected)} crops from {info['images']} scans.", flush=True)
    grouped, pieces, hashes = defaultdict(list), {}, {}
    for row in selected:
        grouped[row["scan"]].append(row)
    records = []
    saved = HOME / "source_audit/images.jsonl"
    expected = {x["scan"]: x["sha256"] for x in read_records(saved)} if saved.exists() else {}
    for i, scan in enumerate(sorted(grouped), 1):
        print(f"Checking scan {i} of {len(grouped)}", flush=True)
        image, receipt = scan_image(scan, scans[scan], cache, fetch, expected.get(scan))
        records.append(receipt)
        for r in grouped[scan]:
            im = image.crop(r["box"])
            pieces[r["id"]] = im
            data = png(im)
            hashes[r["id"]] = dict(id=r["id"], width=im.width, height=im.height,
                                   png_sha256=digest(data), pixels_sha256=digest(im.tobytes()))
            store(out / "review/crops" / (r["id"] + ".png"), data)
        image.close()
    require(len(pieces) == len(selected), "Missing crop")
    store(out / "source_audit/images.jsonl", jsonl(records))
    store(out / "source_audit/pixels.jsonl", jsonl(hashes[k] for k in sorted(hashes)))
    sheets(pieces, selected, out / "review/sheets")
    print(f"Visual inspection sheets ready. {sum(x['size'] for x in records):,} scan bytes.")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--cache", default=HOME / "cache", type=Path)
    parser.add_argument("--out", default=HOME, type=Path)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    prepare(args.cache, args.out, args.fetch)
