"""Read the deposited files as data, verify identities, map the original scans."""
from collections import Counter
from hashlib import sha1, sha256
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
import zipfile

from PIL import Image
from selection import PILOT, positions, select

HOME = Path(__file__).resolve().parent.parent
ZIP_URL = ("https://zenodo.org/api/records/10144428/files/"
           "UB-Mannheim/reichsanzeiger-gt-1.0.0.zip/content")
SHA = "cba67835dada2ec95052894932bbdab43ea03add034ae255d172249636f4b58a"
COMMIT = "a5498863e83e9e020e61d347b45207e0a9bfe62a"
IMAGES = "https://digi.bib.uni-mannheim.de/reichsanzeiger.fcgi?FIF=/reichsanzeiger/film/"
XML = "data/reichsanzeiger-1820-1939_with-TableRegion/GT-PAGE/"
FREEZE = "6ffe35cea6eb842d3cac0268987af8e90f9831da21a87f9e7024adebdb74c158"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return sha256(data).hexdigest()


def check_seal(manifest, expected=None):
    raw = (HOME / manifest).read_bytes()
    if expected is not None:
        require(digest(raw) == expected, f"Commitment mismatch {manifest}")
    for line in raw.decode("utf-8").splitlines():
        h, path = line.split("  ", 1)
        file = (HOME / path).resolve()
        require(file.is_relative_to(HOME), "Path outside sample")
        require(digest(file.read_bytes()) == h, f"Changed file {path}")


def encode(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def jsonl(data):
    return "".join(encode(x) + "\n" for x in data).encode("utf-8")


def store(path, content):
    """Write once. A rerun checks existing content and never silently replaces it."""
    if isinstance(content, str):
        content = content.encode("utf-8")
    if path.exists():
        require(path.read_bytes() == content, f"Output differs {path}")
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(content)


def source(path, url, fetch=False, expected=None):
    require(url == ZIP_URL or url.startswith(IMAGES), "Unexpected URL")
    if path.exists():
        data = path.read_bytes()
    elif fetch:
        data = subprocess.run([
            "curl", "-q", "-fsSL", "--proto", "=https", "--proto-redir", "=https",
            "--connect-timeout", "16", "--max-time", "360", "--retry", "2",
            "--limit-rate", "500k" if url.startswith(IMAGES) else "5m", url,
        ], check=True, stdout=subprocess.PIPE).stdout
    else:
        raise FileNotFoundError(path)
    if expected is not None:
        require(digest(data) == expected, f"Source mismatch {path.name}")
    if url == ZIP_URL:
        store(path, data)
    return data


def load_sample(cache, fetch=False):
    check_seal("custody/BEFORE_TEST.sha256", FREEZE)
    seed = bytes.fromhex((HOME / "custody/shuffle.seed").read_text().strip())
    listing = json.loads((HOME / "prospect/v1tree.json").read_bytes())
    require(listing["sha"] == COMMIT and not listing.get("truncated"), "Tree listing")
    raw = source(cache / "release.zip", ZIP_URL, fetch, SHA)
    require(len(raw) == 26105896, "Archive size")
    # Do not extract or execute arbitrary ZIP entries. Check each original Git blob.
    scans, rows = {}, []
    with zipfile.ZipFile(BytesIO(raw)) as z:
        require(z.comment.decode() == COMMIT, "Release commit")
        files = {name.split("/", 1)[1]: name for name in z.namelist() if not name.endswith("/")}
        tree = {e["path"]: e for e in listing["tree"] if e["type"] == "blob"}
        require(set(tree) == set(files), "Archive entries")
        for name, item in tree.items():
            data = z.read(files[name])
            git = sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
            require(item["sha"] == git and item["size"] == len(data), "Git object " + name)
        url_list = z.read(files["data/imageurls.list"])
        require(url_list == (HOME / "prospect/v1imageurls.list").read_bytes(), "Image manifest")
        urls = {}
        for line in url_list.decode("ascii").splitlines():
            suffix, fn = line.split()
            require(re.fullmatch(r"[0-9]+-[0-9]+/[0-9]+\.jp2&CVT=jpeg", suffix), "Image path")
            require(re.fullmatch(r"[0-9]+_[0-9]+_[0-9]+\.jpg", fn), "Image name")
            urls[fn[:-4]] = IMAGES + suffix
        keys = sorted(name[len(XML):-4] for name in files if name.startswith(XML)
                      and name.endswith(".xml"))
        require(set(keys) == set(urls) and len(keys) == 101, "File pair count")
        for key in keys:
            if key == PILOT:
                require(z.read(files[XML + key + ".xml"]) == (HOME / "pilot/v1.xml").read_bytes(),
                        "Pilot differs from release")
                scans[key] = dict(scan=key, disposition="pilot")
            elif int(key[:4]) >= 1926:
                scans[key] = dict(scan=key, disposition="year")
            else:
                xml = z.read(files[XML + key + ".xml"])
                info, entries = positions(key, xml, seed)
                info.update(disposition="eligible", url=urls[key])
                scans[key] = info
                rows.extend(entries)
    require(sum(s["disposition"] == "eligible" for s in scans.values()) == 87, "Scan count")
    chosen = select(rows, seed)
    return scans, rows, chosen


def audit_selection(scans, rows, chosen, out):
    selected = Counter(a["scan"] for a in chosen)
    info = {
        "release_sha256": SHA, "source_url": ZIP_URL,
        "authoritative_commit": COMMIT, "sampling_commitment": FREEZE,
        "files": len(scans), "disposition": Counter(x["disposition"] for x in scans.values()),
        "all_cells": len(rows), "reasons": Counter(x["reason"] for x in rows),
        "drawn": len(chosen), "images": len(selected),
        "draw_types": Counter(x["draw"] for x in chosen),
        "eligible_by_arm": Counter("marked" if x["mark"] else "plain"
                                   for x in rows if x["reason"] in {"drawn", "cap"}),
    }
    store(out / "scans.jsonl", jsonl(scans.values()))
    store(out / "cells.jsonl", jsonl(rows))
    store(out / "draw.jsonl", jsonl(chosen))
    store(out / "counts.json", json.dumps(info, indent=2, sort_keys=True) + "\n")
    return info


def scan_image(scan, info, cache, fetch=False, expected=None):
    path = cache / (scan + ".jpg")
    data = source(path, info["url"], fetch, expected)
    W, H = info["shape"]
    require(0 < W * H <= 200_000_000, "Unexpected scan size")
    original_limit = Image.MAX_IMAGE_PIXELS
    try:
        Image.MAX_IMAGE_PIXELS = 200_000_000
        with Image.open(BytesIO(data)) as im:
            require(im.format == "JPEG" and im.size == (W, H), "Image format or size " + scan)
            im.load()
            source_mode = im.mode
            gray = im.convert("L")
    finally:
        Image.MAX_IMAGE_PIXELS = original_limit
    store(path, data)
    return gray, dict(scan=scan, url=info["url"], size=len(data), sha256=digest(data),
                      mode=source_mode, shape=[W, H], grayscale_sha256=digest(gray.tobytes()))

