# SPDX-License-Identifier: Apache-2.0
"""Unpack previously downloaded public files into an empty, external work area."""

from __future__ import annotations

import argparse
import json
import shutil
import tarfile
from hashlib import sha256
from pathlib import Path

PINS = json.loads(Path(__file__).with_name("pins.json").read_bytes())


def checked(path, expected):
    if sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(f"Unexpected file {path.name}")


def copy_members(archive, prefix, folder, wanted):
    with tarfile.open(archive, "r:gz") as bundle:
        for entry in bundle:
            name = entry.name.removeprefix(prefix + "/")
            if not wanted(name) or not entry.isfile():
                continue
            if name == entry.name or Path(name).is_absolute() or ".." in Path(name).parts:
                raise ValueError("Unexpected archive layout")
            dest = folder / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            with bundle.extractfile(entry) as src, dest.open("xb") as target:
                shutil.copyfileobj(src, target)


def prepare(scribe: Path, canvas: Path, native: Path, target: Path):
    checked(scribe, PINS["scribe_archive"])
    checked(canvas, PINS["canvas_archive"])
    checked(native, PINS["assets"][native.name])
    target.mkdir(parents=True)
    copy_members(
        scribe,
        "scribe.js-" + PINS["scribe_commit"],
        target,
        lambda name: (
            name in {"package.json", "LICENSE"}
            or name.startswith(("js/", "lib/", "tess/", "fonts/"))
        ),
    )
    module = target / "node_modules/@scribe.js/canvas"
    copy_members(
        canvas,
        "canvas-" + PINS["canvas_tag"][1:],
        module,
        lambda name: name in PINS["canvas_files"] or name == "LICENSE",
    )
    shutil.copyfile(native, module / native.name)
    print("Prepared local upstream files at", target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("scribe", "canvas", "native", "target"):
        parser.add_argument(arg, type=Path)
    prepare(**vars(parser.parse_args()))
