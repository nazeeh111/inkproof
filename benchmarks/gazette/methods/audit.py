"""Independently verify extraction, catalog separation, screening and pair geometry."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import hashlib
import itertools
import json
from pathlib import Path
import re
from statistics import median_low
import xml.etree.ElementTree as ET
from zipfile import ZipFile
from PIL import Image

from source import HOME, SHA, XML, FREEZE, check_seal, digest, require, store
from prepare import read_records


def xml_extrema(el):
    pts = [tuple(map(int, p.split(","))) for p in el.find("{*}Coords").attrib["points"].split()]
    xs, ys = zip(*pts)
    return [min(xs), min(ys), max(xs), max(ys)]


def audit_raw(cache, out, groups):
    archive = cache / "release.zip"
    require(digest(archive.read_bytes()) == SHA, "Original archive hash")
    sources = {r["scan"]: r for r in read_records(out / "source_audit/images.jsonl")}
    require(set(groups) == set(sources), "Image roster")
    original_limit = Image.MAX_IMAGE_PIXELS
    with ZipFile(archive) as z:
        names = {p.split("/",1)[1]: p for p in z.namelist() if "/" in p}
        for key, group in groups.items():
            data = z.read(names[XML + key + ".xml"])
            page = ET.fromstring(data).find("{*}Page")
            tables = page.findall(".//{*}TableRegion")
            extents = []
            for line in page.findall(".//{*}TableCell/{*}TextLine"):
                el = line.find("{*}Coords")
                if el is None or len(el.get("points", "").split()) < 3:
                    continue
                bb = xml_extrema(line)
                if bb[3] > bb[1]:
                    extents.append(bb[3] - bb[1])
            scale = median_low(extents)
            raw = cache / (key + ".jpg")
            require(digest(raw.read_bytes()) == sources[key]["sha256"], "Scan bytes")
            require(page.attrib["imageFilename"] == raw.name, "Scan filename")
            dims = tuple(int(page.attrib["image" + v]) for v in ("Width","Height"))
            require(dims[0]*dims[1] <= 200_000_000, "Page limit")
            try:
                Image.MAX_IMAGE_PIXELS = 200_000_000
                with Image.open(raw) as original:
                    require(original.size == dims, "Native dimensions")
                    im = original.convert("L")
            finally:
                Image.MAX_IMAGE_PIXELS = original_limit
            require(digest(im.tobytes()) == sources[key]["grayscale_sha256"], "Raw page pixels")
            for r in group:
                node = tables[r["table"]].findall("{*}TableCell")[r["cell"]]
                require(node.attrib["id"] == r["xml_id"], "External cell ID")
                lines = node.findall("{*}TextLine")
                require(len(lines) == 1, "Line count")
                s = lines[0].findtext("{*}TextEquiv/{*}Unicode")
                require(s == r["label"], "External reading")
                bb = xml_extrema(lines[0])
                n = sum(ch.isdigit() for ch in s)
                width = -(-scale*(69*n+50) // 100) + 2
                height = -(-scale*110 // 100) + 2
                x = (bb[0] + bb[2]) // 2 - width // 2
                y = (bb[1] + bb[3]) // 2 - height // 2
                require(r["box"] == [x,y,x+width,y+height], "Aperture mismatch")
                require(0 <= x and 0 <= y and x+width <= im.width and y+height <= im.height,
                        "Out of bounds")
                require(digest(im.crop(r["box"]).tobytes()) == r["pixels_sha256"], "Crop pixels")
            im.close()


def intersections(rows):
    hits = set()
    edges = 0
    line_hits = set()
    def overlap(b,c):
        return max(b[0],c[0]) < min(b[2],c[2]) and max(b[1],c[1]) < min(b[3],c[3])
    for a,b in itertools.combinations(rows, 2):
        if a["scan"] != b["scan"]:
            continue
        if overlap(a["box"],b["box"]):
            edges += 1
            hits.update([a["id"],b["id"]])
        if overlap(a["box"],b["line_extrema"]):
            line_hits.add(a["id"])
        if overlap(b["box"],a["line_extrema"]):
            line_hits.add(b["id"])
    return {"intersections":edges, "fields_intersecting":len(hits),
            "crop_intersects_other_sampled_line_extrema":len(line_hits)}


def diagnostics(rows):
    by_shape, by_scan, by_length = defaultdict(Counter), defaultdict(Counter), defaultdict(Counter)
    for r in rows:
        by_shape[(r["width"],r["height"],r["n_digits"])][r["mark"]] += 1
        by_scan[r["scan"]][r["mark"]] += 1
        by_length[r["n_digits"]][r["mark"]] += 1
    bound = sum(max(counts.values()) for counts in by_shape.values())
    binary_bound = sum(max(counts[0], sum(counts.values()) - counts[0]) for counts in by_shape.values())
    return {"n":len(rows), "n_shapes_including_digit_count":len(by_shape),
            "max_correct_given_shape_and_digit_count":bound,
            "max_presence_correct_given_shape_and_digit_count":binary_bound,
            "positions_by_scan":by_scan, "positions_by_length":by_length, **intersections(rows)}


def verify(out, cache=None):
    for f, h in [("BEFORE_TEST",FREEZE), ("INITIAL_DRAW",None), ("REVIEW",None), ("OBSERVED",None)]:
        check_seal("custody/" + f + ".sha256", h)
    all_rows = sorted(read_records(out/"sealed/annotations.jsonl"), key=lambda x: x["id"])
    keep = read_records(out/"sealed/labels.jsonl")
    withheld = read_records(out/"sealed/withheld.jsonl")
    require(len(all_rows) == len(keep) + len(withheld) == 600, "Audit population")
    require([r for r in all_rows if r["screen"]=="retain"] == keep, "Retained partition")
    require([r for r in all_rows if r["screen"]!="retain"] == withheld, "Withheld partition")
    drawn = {r["id"]: r for r in read_records(out/"source_audit/draw.jsonl")}
    source_groups, geometry, pairs = defaultdict(list), defaultdict(set), defaultdict(list)
    seen, answers = set(), {}
    for r in all_rows:
        k = r["id"]
        require(k not in seen and k in drawn, "Unknown or duplicate field")
        seen.add(k)
        require(drawn[k].items() <= r.items(), "Change to drawn metadata")
        s = r["label"]
        require(re.fullmatch(r"[0-9]+([.,·][0-9]+)?",s), "Non-numeric")
        digits = re.sub(r"[^0-9]", "", s)
        m = re.search(r"[^0-9]", s)
        mark = m.start() if m else 0
        require(r["n_digits"] == len(digits) and digits == r["digits"] and r["mark"] == mark,
                "Incorrect digit count or mark location")
        require(2 <= len(digits) <= 6 and mark < len(digits), "Out of scope")
        sheet, slot = r["sheet"],r["slot"]
        if sheet not in answers:
            answers[sheet] = (HOME/f"review/readings/{sheet:02}.txt").read_text().split()
        token = answers[sheet][slot-1]
        visual, _, flags = token.partition("/")
        require(visual == r["observation"] and flags == r["flags"], "Reading mismatch")
        good = (all(c in "re" for c in flags)
                and re.sub(r"[.,·]", ".", visual) == re.sub(r"[.,·]", ".", s))
        require(good == (r["screen"]=="retain"), "Screen decision")
        source_groups[r["scan"]].append(r)
        geometry[(r["scan"],r["n_digits"])].add((r["width"],r["height"]))
        pairs[r["pair_id"]].append(r)
    require(all(len(g)==1 for g in geometry.values()), "Class-dependent aperture")
    intact, exact = [], []
    for g in pairs.values():
        require(len(g)==2 and sum(bool(r["mark"]) for r in g)==1, "Broken draw pair")
        a,b = g
        require(all(a[k] == b[k] for k in ("scan","n_digits","width","height")), "Mismatch")
        if all(r["screen"]=="retain" for r in g):
            intact.extend(g)
            if a["digits"] == b["digits"]:
                exact.extend(g)
    index = read_records(out/"blind/inputs.jsonl")
    require(len(index)==len(keep), "Blind count")
    require({p.name for p in (out/"blind").iterdir()}=={"inputs.jsonl","images"}, "Public extras")
    require({p.name for p in (out/"blind/images").iterdir()} == {x["id"]+".png" for x in keep},
            "Public image roster")
    for entry, r in zip(index,keep):
        k = r["id"]
        require(re.fullmatch("[0-9a-f]{32}",k), "Nonopaque ID")
        require(entry=={"id":k,"image":"images/"+k+".png","n_digits":r["n_digits"]},
                "Blind fields")
        path = out/"blind"/entry["image"]
        require(digest(path.read_bytes())==r["blind_png_sha256"], "Blind hash")
        with Image.open(path) as im:
            require(im.format=="PNG" and im.mode=="L" and not im.info, "Unexpected image metadata")
            require(im.size==(r["width"],r["height"]) and digest(im.tobytes())==r["pixels_sha256"],
                    "Blind pixels")
    if cache:
        audit_raw(cache,out,source_groups)
    report = {k:diagnostics(rows) for k,rows in [("draw",all_rows),("retained",keep),
                                                ("intact_pairs",intact),("same_digits",exact)]}
    for k in ("draw","intact_pairs","same_digits"):
        require(2 * report[k]["max_correct_given_shape_and_digit_count"] == report[k]["n"],
                "Shape shortcut balance")
    store(out/"sealed/diagnostics.json",json.dumps(report,indent=2,sort_keys=True)+"\n")
    print(f"Verified {len(all_rows)} decisions and {len(keep)} blind crops across {len(source_groups)} scans.")
    print(f"Verified {len(intact)//2} retained pairs, {len(exact)//2} with identical digits.")
    if cache:
        print("Verified every native-pixel crop and external reference directly.")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--out",default=HOME,type=Path)
    parser.add_argument("--cache",type=Path)
    args = parser.parse_args()
    verify(args.out,args.cache)
