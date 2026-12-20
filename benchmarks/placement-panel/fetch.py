"""Fetch and verify the fixed open-access frame from the NLM public archive."""

import argparse
import hashlib
import json
import re
import subprocess
import time
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path("sources")
ARCHIVE = "https://pmc-oa-opendata.s3.amazonaws.com/"
SELECTION = "0cd8679719cb8bd378437c1bca54665d32fd208c65c83b327f486ce4bbf1b60a"
CATALOG = "4a3f108f3cea345adedb84c1725f99ea17d69cbd3bf017a1ca002c00d88a58cd"
XLINK = "{http://www.w3.org/1999/xlink}href"
LIMIT = {"json": 250_000, "xml": 3_000_000, "pdf": 12_000_000}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def require(ok, why):
    if not ok:
        raise ValueError(why)


def frame():
    raw = Path("SELECTION.md").read_bytes()
    require(digest(raw) == SELECTION, "Selection commitment differs")
    ids = {}
    for prefix, fields in re.findall(
        r"^\| (10\.\d+) \| ([0-9, ]+) \|$", raw.decode(), re.MULTILINE
    ):
        for field in fields.split(", "):
            ids[f"PMC{field}.1"] = prefix
    require(len(ids) == 26, len(ids))
    return ids


def source_url(name, ext):
    return f"{ARCHIVE}{name}/{name}.{ext}"


def pull(url, path, limit):
    if path.exists():
        data = path.read_bytes()
        require(len(data) <= limit, str(path))
        return data
    time.sleep(0.35)
    r = subprocess.run(
        [
            "curl",
            "-q",
            "--proto",
            "=https",
            "--max-time",
            "60",
            "--retry",
            "2",
            "--max-filesize",
            str(limit),
            "-fsS",
            url,
        ],
        capture_output=True,
        check=False,
    )
    if (
        r.returncode == 63
        or len(r.stdout) > limit
        or (not r.returncode and not r.stdout)
    ):
        headers = subprocess.check_output(
            ["curl", "-q", "--proto", "=https", "--max-time", "20", "-fsSI", url]
        )
        size = re.search(rb"(?im)^content-length:\s*(\d+)", headers)
        if size and int(size[1]) > limit:
            raise LookupError(f"size limit ({int(size[1])} bytes)")
        raise RuntimeError((url, "incomplete response"))
    if b"404" in r.stderr and r.returncode == 22:
        raise LookupError("missing")
    if r.returncode:
        raise RuntimeError((url, r.returncode, r.stderr[:300]))
    return r.stdout


def license_url(art):
    policy = art.find("permissions/license")
    if policy is None:
        return ""
    hrefs = [policy.get(XLINK, "")]
    hrefs.extend(e.get(XLINK, "") for e in policy.findall(".//ext-link"))
    # Some publishers place the version in ALI and the grant in plain prose.
    if "Creative Commons Attribution License (CC BY)" in "".join(policy.itertext()):
        hrefs.extend(
            e.text or ""
            for e in policy.findall("{http://www.niso.org/schemas/ali/1.0/}license_ref")
        )
    for href in hrefs:
        if re.fullmatch(
            r"https?://creativecommons.org/licenses/by/(?:2\.5|3\.0|4\.0)/?", href
        ):
            return href.replace("http://", "https://").rstrip("/") + "/"
    return ""


def check_data(name, prefix, ext, data, meta):
    require(0 < len(data) <= LIMIT[ext], (name, ext, len(data)))
    if ext == "json":
        row = json.loads(data)
        require(f"{row['pmcid']}.{row['version']}" == name, name)
        require(row["doi"].startswith(prefix + "/"), row["doi"])
        if (
            row.get("license_code") != "CC BY"
            or not row.get("is_pmc_openaccess")
            or row.get("is_manuscript")
            or row.get("is_retracted")
            or row.get("is_historical_ocr")
            or not row.get("pdf_url")
        ):
            raise LookupError("archive metadata ineligible")
        return row
    part = meta[ext + "_url"].split("?md5=")
    require(part[0] == "s3://pmc-oa-opendata/" + name + "/" + name + "." + ext, part)
    require(
        len(part) == 2
        and hashlib.md5(data, usedforsecurity=False).hexdigest() == part[1],
        (name, ext, "archive checksum differs"),
    )
    if ext == "xml":
        root = ET.fromstring(data)
        if root.get("article-type") != "research-article":
            raise LookupError("not original research")
        art = root.find("front/article-meta")
        require(art.findtext("article-id[@pub-id-type='doi']") == meta["doi"], name)
        if not license_url(art):
            raise LookupError("unconfirmed CC BY URL")
        require(root.find("body") is not None, name)
    if ext == "pdf":
        require(data.startswith(b"%PDF-"), name)


def save_new(path, data):
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as f:
            f.write(data)
    require(path.read_bytes() == data, (path, "existing bytes differ"))


def record():
    ledger = []
    for name, prefix in frame().items():
        meta = None
        entry = {"document": name, "prefix": prefix, "files": [], "status": "ok"}
        for ext, limit in LIMIT.items():
            raw = None
            p = ROOT / f"{name}.{ext}"
            u = source_url(name, ext)
            print("Frame", name, ext, flush=True)
            try:
                raw = pull(u, p, limit)
                got = check_data(name, prefix, ext, raw, meta)
            except LookupError as error:
                if isinstance(error, (KeyError, IndexError)):
                    raise
                if raw is not None:
                    entry["ineligible"] = {
                        "url": u,
                        "bytes": len(raw),
                        "sha256": digest(raw),
                    }
                entry["status"] = f"{ext}: {error}"
                print(name, entry["status"], flush=True)
                break
            if ext == "json":
                meta = got
                entry["doi"] = meta["doi"]
            save_new(p, raw)
            entry["files"].append(
                {"path": p.name, "url": u, "bytes": len(raw), "sha256": digest(raw)}
            )
        ledger.append(entry)
    save_new(Path("sources.json"), (json.dumps(ledger, indent=2) + "\n").encode())


def verify(fetch=False):
    raw = Path("sources.json").read_bytes()
    require(digest(raw) == CATALOG, "Source catalog changed")
    ledger = json.loads(raw)
    require(
        {r["document"]: r["prefix"] for r in ledger} == frame()
        and len(ledger) == len(frame()),
        "Frame mismatch",
    )
    for r in ledger:
        name = r["document"]
        meta = None
        for file, ext in zip(r["files"], LIMIT, strict=r["status"] == "ok"):
            url = source_url(name, ext)
            p = ROOT / f"{name}.{ext}"
            require(file["url"] == url and file["path"] == p.name, p.name)
            data = pull(url, p, file["bytes"]) if fetch else p.read_bytes()
            require(
                len(data) == file["bytes"] and digest(data) == file["sha256"], p.name
            )
            got = check_data(name, r["prefix"], ext, data, meta)
            if ext == "json":
                meta = got
                require(r["doi"] == meta["doi"], name)
            if fetch:
                save_new(p, data)
    return [r for r in ledger if r["status"] == "ok"]


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--fetch",
        action="store_true",
        help="Retrieve missing files in the recorded catalog",
    )
    cli.add_argument("--record", action="store_true", help="Initial freeze only")
    opts = cli.parse_args()
    if opts.record:
        require(not Path("sources.json").exists(), "catalog already exists")
        record()
        print(digest(Path("sources.json").read_bytes()))
    else:
        rows = verify(opts.fetch)
        print("Eligible document pairs", len(rows))
