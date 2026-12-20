"""Write-once artifact commitments and deterministic serialization."""
from io import BytesIO
import gzip
import json
from pathlib import Path

from references import ROOT, digest
from sample import require


def packed(data):
    buf = BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0, filename="") as fh:
        fh.write(data)
    return buf.getvalue()


def jsonl(rows):
    return "".join(json.dumps(x, sort_keys=True, separators=(",",":"), ensure_ascii=False)
                   + "\n" for x in rows).encode()


def pretty(data):
    return (json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()


def check_or_write(rel, data, create=False):
    path = ROOT/rel
    if isinstance(data, str):
        data = data.encode("utf8")
    if create and not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as fh:
            fh.write(data)
    require(not path.is_symlink() and path.read_bytes() == data, "Mismatch: " + str(rel))


def verify(rel, expected=None):
    raw = (ROOT/rel).read_bytes()
    require(expected is None or digest(raw)==expected, "Commitment failed " + rel)
    paths = []
    for line in raw.decode("utf8").splitlines():
        h,p = line.split("  ", 1)
        file = ROOT/p
        require(file.resolve().is_relative_to(ROOT) and not file.is_symlink(), "Bad file " + p)
        require(digest(file.read_bytes())==h, "Committed file changed " + p)
        paths.append(p)
    require(bool(paths) and len(paths)==len(set(paths)), "Empty or duplicate paths")
    return digest(raw)


def seal(rel, paths, create=False):
    entries = sorted(str(p) for p in paths)
    require(rel not in entries and len(entries)==len(set(entries)), "Bad inventory")
    data = "".join(f"{digest((ROOT/p).read_bytes())}  {p}\n" for p in entries)
    check_or_write(rel, data, create)
    return verify(rel)


def freeze():
    files = ["PROTOCOL.md","methods/sample.py","methods/references.py","methods/lock.py",
             "sealed/originals.json","sealed/previous.tsv","sealed/prior_digests.json",
             "sealed/seed.hex"]
    print("Protocol", digest((ROOT/"PROTOCOL.md").read_bytes()))
    print("Before sampling", seal("BEFORE_SAMPLE.sha256",files,True))


if __name__ == "__main__":
    freeze()
