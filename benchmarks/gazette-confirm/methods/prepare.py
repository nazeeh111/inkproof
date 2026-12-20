"""Offline draw and source reproduction. No image, annotation or corpus downloads."""
from argparse import ArgumentParser
from collections import defaultdict
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from references import (ROOT, DEFAULT_CACHE, population, previous, originals,
                        prior_match, decode, digest)
from sample import sample, require, SLOTS
from lock import check_or_write, seal, verify, pretty, packed, jsonl

FROZEN = "00cd2ff9f04bc9fa17ee02bddcc951215dd460acd0af0cce0ca317092d85b6a8"


def png(image):
    buf = BytesIO()
    image.save(buf, format="PNG", compress_level=6)
    return buf.getvalue()


def sheet(rows, crops):
    font = ImageFont.load_default(size=20)
    largest_width = max(crops[x["id"]].width for x in rows)
    largest_height = max(crops[x["id"]].height for x in rows)
    zoom = max(1, min(4, 600//largest_width, 172//largest_height))
    w = max(225, zoom * largest_width + 56)
    h = max(90, zoom * largest_height + 18)
    canvas = Image.new("L", (3*w, 10*h), 220)
    draw = ImageDraw.Draw(canvas)
    for j, r in enumerate(rows):
        require(j+1 == r["slot"], "Visual position")
        raw = crops[r["id"]]
        im = raw.resize((raw.width*zoom,raw.height*zoom), Image.Resampling.NEAREST)
        x, y = j%3 * w, j//3 * h
        draw.text((x+5, y+h//2-12), f"{j+1:02}", font=font, fill=15)
        canvas.paste(im, (x+35+(w-40-im.width)//2, y+(h-im.height)//2))
    return png(canvas)


def export_frame(frame):
    keys = ["key","status","stratum","pi_num","pi_den","box","hits","id"]
    lines = ["\t".join(keys)]
    for name in sorted(frame):
        row = frame[name]
        fields = []
        for key in keys:
            x = row.get(key,"")
            fields.append(",".join(map(str, x)) if isinstance(x,list) else str(x))
        lines.append("\t".join(fields))
    return packed(("\n".join(lines)+"\n").encode("ascii"))


def build(cache, create=False, prior=None, show=False):
    verify("BEFORE_SAMPLE.sha256", FROZEN)
    seed = bytes.fromhex((ROOT/"sealed/seed.hex").read_text().strip())
    require(len(seed)==32,"Seed length")
    manifest = originals()
    available = {s["scan"]:s for s in manifest["scans"]}
    old = previous()
    print("Reconstructing the pinned external population.", flush=True)
    eligible, pages = population(cache, manifest)
    if prior is not None:
        prior_match(prior, eligible)
    frame, chosen, stats = sample(eligible, old, set(available), seed)
    check_or_write("sealed/frame.tsv.gz", export_frame(frame), create)
    check_or_write("sealed/pages.jsonl.gz", packed(jsonl(pages)), create)
    check_or_write("sealed/design.json",pretty(stats),create)
    print("Mapped all cells. Confirming original scan identities and native pixels.", flush=True)
    old_pixels = {r["pixels_sha256"] for r in old.values()}
    by_scan = defaultdict(list)
    for row in chosen:
        by_scan[row["scan"]].append(row)
    crops = {}
    for k in sorted(available):
        info = available[k]
        image = decode(cache,info)
        for key,prev in old.items():
            if key.split("/")[0]==k:
                require(digest(image.crop(prev["box"]).tobytes())==prev["pixels_sha256"],
                        "Earlier crop pixel identity")
        for r in by_scan.get(k,[]):
            b = r["box"]
            require(0<=b[0]<b[2]<=image.width and 0<=b[1]<b[3]<=image.height,
                    "Outside source page")
            raw = image.crop(b)
            pixels = raw.tobytes()
            im = Image.frombytes("L", raw.size, pixels)
            encoded = png(im)
            relative = "images/"+r["id"]+".png"
            check_or_write("blind/"+relative,encoded,create)
            r.update(image=relative,width=im.width,height=im.height,pixels_sha256=digest(pixels),
                     png_sha256=digest(encoded),scan_sha256=info["sha256"],
                     earlier_pixel_duplicate=digest(pixels) in old_pixels,
                     weight_num=r["pi_den"],weight_den=r["pi_num"])
            crops[r["id"]] = im
        image.close()
    require(len(crops)==len(chosen), "Unrecovered field")
    ordered = sorted(chosen,key=lambda r:r["id"])
    inputs = [{k:r[k] for k in ("id","image","n_digits")} for r in ordered]
    check_or_write("blind/inputs.jsonl",jsonl(inputs),create)
    expected = ["blind/inputs.jsonl"]+["blind/"+r["image"] for r in ordered]
    require(sorted(str(p.relative_to(ROOT)) for p in (ROOT/"blind").rglob("*") if p.is_file())
            ==sorted(expected), "Unexpected blind file")
    anonymous = seal("BLIND.sha256",expected,create)
    check_or_write("sealed/draw.jsonl.gz",packed(jsonl(chosen)),create)
    outputs = []
    for start in range(0,len(chosen),SLOTS):
        batch = chosen[start:start+SLOTS]
        num = 1+start//SLOTS
        require(all(r["sheet"]==num for r in batch), "Visual assignment")
        data = sheet(batch,crops)
        outputs.append(dict(sheet=num,slots=len(batch),sha256=digest(data)))
        if create or show:
            check_or_write(f"readback/{num:02}.png",data,True)
    check_or_write("sealed/sheets.jsonl",jsonl(outputs),create)
    files = ["BLIND.sha256","BEFORE_SAMPLE.sha256","methods/prepare.py",
             "sealed/draw.jsonl.gz","sealed/frame.tsv.gz","sealed/pages.jsonl.gz",
             "sealed/design.json","sealed/sheets.jsonl"]
    result = seal("DRAW.sha256",files,create)
    print("Anonymous catalog",digest(jsonl(inputs)))
    print("Anonymous inventory",anonymous)
    print("Draw",result)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    p.add_argument("--prior", type=Path, help="Optional check of the older project artifacts")
    p.add_argument("--create", action="store_true", help="Initial local construction only")
    p.add_argument("--sheets", action="store_true", help="Recreate the exact review sheets")
    args = p.parse_args()
    build(args.cache,args.create,args.prior,args.sheets)
