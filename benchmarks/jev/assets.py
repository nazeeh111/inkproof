"""Fetch only these public files, then verify them again before inference."""

from __future__ import annotations

import argparse
import hashlib
import shutil
import tarfile
import urllib.request
from pathlib import Path
from time import monotonic

OPENBMB = "f8f866102ccfc8b8f8bd5e38549a92624e0cd0dd"
GGUF = "6bd2b4b932bbab92de97cea4cc6a754db96fc848"
LLAMA = "7b923e60af99239b876f33c192b736623ab573cf"  # v1.2.0 → b13368
MODEL = "MiniCPM-OCR-Jev-F16.gguf"
VISION = "mmproj-model-f16.gguf"
ARCHIVE = "llama-b13368-bin-ubuntu-x64.tar.gz"
FONT = "60a0e8ef0c04dd5dd69ffe91025fa2ae5836cbd35600a82ba031977557e2cb61"
REPO = f"https://huggingface.co/openbmb/MiniCPM-OCR-Jev-gguf/resolve/{GGUF}"
EXAMPLES = (
    f"https://raw.githubusercontent.com/OpenBMB/MiniCPM-OCR/{OPENBMB}"
    "/scripts/minicpm-ocr-jev/examples"
)
CASES = {
    "01_text_putnam": (
        "a606b4df23ff288fd608a03101eef9ecc8a8f2e13d97ee14dc69a220a8692754",
        "a05e3bf48c674d25b9dfe684fec813098816943895551161e0da3a8ce13eb069",
        "3f703d528157b3f25092db29a3cff7ab68e067669eb9093f80582f3a28d37a9d",
    ),
    "02_formula_putnam": (
        "c45f7dee39a26a6b395f097e09c73aa70511366ad8e3b0795f38045183849283",
        "a63f5675a76abfc6e7809051fa33b4c96ec358a5220cabecdf6a7f6401c374f9",
        "62267b9c26275fae150bd7d3298f0f9d37fadaa7744abef46bd6e163ce1e543c",
    ),
    "03_table_gb_standard": (
        "f8b572c41b4cb2a0f53712b4ed4cf2ad2c7db6574821b9d47d2cb79111daf101",
        "3a4835f45bebb1d23c945294ca6f187e90a0f06e604a6c3993a2b39da36c481d",
        "6675d7cdf5b09c09afe79573658fd8d055fd72988e6145bf3d48cbbfe16d363b",
    ),
}
FILES = {
    ARCHIVE: (
        f"https://github.com/ggml-org/llama.cpp/releases/download/b13368/{ARCHIVE}",
        24_501_903,
        "20bc773e5520fd593df1cd7f51d9845f4b7e565296fbda940db739727358ba83",
    ),
    VISION: (
        f"{REPO}/{VISION}",
        671_372_416,
        "cad9364b900f79a90c12e371aa07a7cb901966c9f673262379c31b051eeb313a",
    ),
    MODEL: (
        f"{REPO}/{MODEL}",
        3_775_717_760,
        "34c8b3216e614a92193898c68bac0cdcf28cf31b44ae470006fc2ae28033b4eb",
    ),
}
for name, hashes in CASES.items():
    for fn, digest in zip(("case.json", "block.png", "reference_render.png"), hashes, strict=True):
        FILES[f"examples/{name}/{fn}"] = (f"{EXAMPLES}/{name}/{fn}", 24_576, digest)


def checksum(path):
    sha = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            sha.update(block)
    return sha.hexdigest()


def verify(path, expected):
    if path.is_symlink() or not path.is_file() or checksum(path) != expected:
        raise ValueError(f"Incorrect or missing file {path.name}")


class HTTPSOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith("https://"):
            raise ValueError("Expected HTTPS redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(path, url, cap, expected):
    if path.exists():
        verify(path, expected)
        print(f"Verified existing {path.name}", flush=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(path.suffix + ".part")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), HTTPSOnly())
    sha = hashlib.sha256()
    size = 0
    start = monotonic()
    print(f"Fetching {path.name} (at most {cap} bytes)", flush=True)
    with partial.open("xb") as f, opener.open(url, timeout=90) as response:
        if response.status != 200 or int(response.headers.get("Content-Length", 0)) > cap:
            raise ValueError(f"Unexpected response for {path.name}")
        while data := response.read(1024 * 1024):
            size += len(data)
            if size > cap or monotonic() - start > 600:
                raise ValueError(f"Download exceeds limits for {path.name}")
            f.write(data)
            sha.update(data)
    if sha.hexdigest() != expected:
        raise ValueError(f"Digest mismatch for {path.name}")
    partial.replace(path)
    print(f"Verified {path.name} ({size} bytes, {monotonic() - start:.2f}s)", flush=True)


def unpack(root, out):
    for name, (_, _, digest) in FILES.items():
        verify(root / name, digest)
    out.mkdir(exist_ok=False)
    with tarfile.open(root / ARCHIVE, "r:gz") as archive:
        if sum(m.size for m in archive.getmembers()) > 512_000_000:
            raise ValueError("Unexpected unpacked archive size")
        archive.extractall(out, filter="data")
    [server] = out.rglob("llama-server")
    if not server.is_file() or server.is_symlink():
        raise ValueError("Expected one regular llama-server binary")
    return server.resolve()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    p.add_argument("--download", action="store_true", required=True)
    folder = p.parse_args().directory
    folder.mkdir(exist_ok=True, parents=True)
    required = sum(cap for name, (_, cap, _) in FILES.items() if not (folder / name).exists())
    if shutil.disk_usage(folder).free < required + 1_000_000_000:
        raise ValueError("Too little space for bounded download plus 1 GB reserve")
    for filename, spec in FILES.items():
        try:
            download(folder / filename, *spec)
        except Exception as exc:
            status = getattr(exc, "code", None)
            print(f"::notice title=Jev fetch stopped::{filename} {type(exc).__name__} {status}")
            raise
