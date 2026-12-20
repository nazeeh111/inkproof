"""Reconstruct the original standalone-number population from Reichsanzeiger-GT."""
import csv
import json
from collections import Counter
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
from statistics import median_low
from xml.etree import ElementTree
from zipfile import ZipFile

from PIL import Image

from sample import PILOT, require

ROOT = Path(__file__).resolve().parent.parent
XML_PATH = "data/reichsanzeiger-1820-1939_with-TableRegion/GT-PAGE/"
NATIVE = "https://digi.bib.uni-mannheim.de/reichsanzeiger.fcgi?FIF=/reichsanzeiger/film/"
DEFAULT_CACHE = ROOT.parent/"external-point"/"cache"
NUMBER = re.compile(r"[0-9]+(?:[.,·][0-9]+)?")


def digest(buf):
    return sha256(buf).hexdigest()


def records(path):
    return [json.loads(s) for s in path.read_text(encoding="utf8").splitlines()]


def previous():
    with (ROOT/"sealed/previous.tsv").open() as stream:
        items = list(csv.DictReader(stream, delimiter="\t"))
    out = {r["source_key"]: {"box": list(map(int,r["box"].split(","))),
                             "pixels_sha256":r["pixels_sha256"]} for r in items}
    require(len(out) == len(items) == 600, "Incomplete earlier sample")
    return out


def extrema(el):
    coords = el.find("{*}Coords")
    if coords is None:
        return None
    try:
        pairs = [tuple(map(int, text.split(","))) for text in coords.get("points","").split()]
    except ValueError:
        return None
    if len(pairs) < 3 or any(len(p) != 2 for p in pairs):
        return None
    xs,ys = zip(*pairs)
    return [min(xs),min(ys),max(xs),max(ys)]


def parse(scan, raw):
    page = ElementTree.fromstring(raw).find("{*}Page")
    require(page is not None, "Missing PAGE root")
    shape = [int(page.get("imageWidth")), int(page.get("imageHeight"))]
    name = page.get("imageFilename")
    sizes = []
    for line in page.findall(".//{*}TableCell/{*}TextLine"):
        bound = extrema(line)
        if bound and bound[1] < bound[3]:
            sizes.append(bound[3]-bound[1])
    scale = median_low(sizes) if sizes else None
    eligible = []
    reasons = Counter()
    for t, table in enumerate(page.findall(".//{*}TableRegion")):
        for i, cell in enumerate(table.findall("{*}TableCell")):
            lines = cell.findall("{*}TextLine")
            if len(lines) != 1:
                reasons["multiple_lines" if lines else "no_line"] += 1
                continue
            texts = lines[0].findall("{*}TextEquiv/{*}Unicode")
            if len(texts) != 1:
                reasons["no_unique_text"] += 1
                continue
            s = texts[0].text or ""
            if NUMBER.fullmatch(s) is None:
                reasons["not_standalone"] += 1
                continue
            digits = re.sub(r"[.,·]", "", s)
            n = len(digits)
            if not 2 <= n <= 6:
                reasons["digit_count"] += 1
                continue
            if name != scan+".jpg":
                reasons["filename_mismatch"] += 1
                continue
            bb = extrema(lines[0])
            if not (bb and scale and 0 <= bb[0] < bb[2] <= shape[0]
                    and 0 <= bb[1] < bb[3] <= shape[1]):
                reasons["bad_geometry"] += 1
                continue
            w = -(-(69*n+50)*scale // 100) + 2
            h = -(-110*scale // 100) + 2
            x = (bb[0]+bb[2])//2 - w//2
            y = (bb[1]+bb[3])//2 - h//2
            if not (0 <= x < x+w <= shape[0] and 0 <= y < y+h <= shape[1]):
                reasons["edge"] += 1
                continue
            symbol = re.search("[.,·]", s)
            eligible.append(dict(key=f"{scan}/{t}/{i}", scan=scan, table=t, cell=i,
                row=cell.get("row"), column=cell.get("col"), xml_id=cell.get("id"),
                line_extrema=bb, cell_extrema=extrema(cell), box=[x,y,x+w,y+h],
                n_digits=n, digits=digits, label=s, mark=symbol.start() if symbol else 0,
                symbol=symbol.group() if symbol else ""))
            reasons["eligible"] += 1
    require(sum(reasons.values()) == len(page.findall(".//{*}TableCell")), "Unexpected cell nesting")
    return eligible, dict(scan=scan, shape=shape, scale=scale, xml_sha256=digest(raw),
                          dispositions=dict(reasons))


def originals():
    return json.loads((ROOT/"sealed/originals.json").read_text())


def population(cache, manifest):
    archive = (cache/"release.zip").read_bytes()
    require(len(archive) == manifest["archive"]["bytes"] and
            digest(archive) == manifest["archive"]["sha256"], "Original ZIP failed integrity check")
    eligible, pages = [], []
    published = {r["scan"]:r for r in manifest["scans"]}
    with ZipFile(BytesIO(archive)) as z:
        files = {p.split("/",1)[1]:p for p in z.namelist() if "/" in p and not p.endswith("/")}
        urls = {}
        for line in z.read(files["data/imageurls.list"]).decode("ascii").splitlines():
            suffix, name = line.split()
            urls[name[:-4]] = NATIVE + suffix
        stems = sorted(p[len(XML_PATH):-4] for p in files if p.startswith(XML_PATH)
                       and p.endswith(".xml"))
        require(len(stems)==101 and set(stems)==set(urls), "File correspondence")
        for s in stems:
            if s == PILOT or int(s[:4]) >= 1926:
                pages.append({"scan":s,"outside":"pilot" if s==PILOT else "year"})
                continue
            rows, meta = parse(s, z.read(files[XML_PATH+s+".xml"]))
            if s in published:
                require(published[s]["shape"] == meta["shape"] and
                        published[s]["url"] == urls[s], "Scan and PAGE mismatch")
            eligible.extend(rows)
            pages.append(meta)
    require(len(eligible) == 6554, "Mismatch in original qualifying positions")
    return eligible, pages


def prior_match(prior, eligible):
    expected = json.loads((ROOT/"sealed/prior_digests.json").read_text())
    for name, checksum in expected.items():
        require(digest((prior/name).read_bytes()) == checksum, "Changed prior artifact " + name)
    frame = {e["key"]:e for e in eligible}
    ledger = records(prior/"source_audit/cells.jsonl")
    eligible_ledger = [e for e in ledger if e["reason"] in {"drawn","cap"}]
    require(len(eligible_ledger) == len(frame) == len(eligible), "Eligibility count mismatch")
    for row in eligible_ledger:
        current = frame.get(row["key"])
        require(current and all(row[k] == v for k,v in current.items()), "Release frame mismatch")
    earlier = records(prior/"source_audit/draw.jsonl")
    pixels = {p["id"]: p for p in records(prior/"source_audit/pixels.jsonl")}
    old = {e["key"]:dict(box=e["box"],pixels_sha256=pixels[e["id"]]["pixels_sha256"])
           for e in earlier}
    require(old == previous(), "Prior excluded position list")
    require({e["key"] for e in eligible_ledger if e["reason"]=="drawn"} == set(old),
            "Prior sampling scope")


def decode(cache, source):
    raw = (cache/(source["scan"]+".jpg")).read_bytes()
    require(len(raw)==source["size"] and digest(raw)==source["sha256"], "Image file check failed")
    width, height = source["shape"]
    require(0 < width*height <= 200_000_000, "Expected bounded image")
    previous_limit = Image.MAX_IMAGE_PIXELS
    try:
        Image.MAX_IMAGE_PIXELS = 200_000_000
        with Image.open(BytesIO(raw)) as im:
            require(im.format=="JPEG" and im.mode==source["mode"] and im.size==(width,height),
                    "Unexpected scan encoding")
            image = im.convert("L")
    finally:
        Image.MAX_IMAGE_PIXELS = previous_limit
    require(digest(image.tobytes())==source["grayscale_sha256"], "Decoded source changed")
    return image
