"""Compare offline position exports to Python and independently verify their proofs.

Run python -m tools.check_position_web with Node 18+ and InkProof installed.
The JavaScript runs as a strict inline script with only standard browser APIs.
No browser, server, external OCR data, or network connection is required.
"""

from __future__ import annotations

import argparse
import base64
import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image

from inkproof import positions
from inkproof.exposure import exposure_set, tonal_band

if __package__:
    from . import check_exposure, check_positions
else:
    import check_exposure
    import check_positions

ENGINE = Path(__file__).resolve().parents[1] / "src/inkproof/web/position_engine.js"
DEMO = Path(positions.__file__).parent / "demo"
INLINE = r"""
const fs = require('node:fs');
const source = fs.readFileSync(process.argv[1], 'utf8');
const cases = JSON.parse(fs.readFileSync(0, 'utf8'));
const exercise = `
  (async () => {
    const results = [];
    for (const [source, w, h, digits, options] of cases) {
      // A nonzero byte offset catches accidental hashing of the backing buffer.
      const bytes = new Uint8Array(w * h + 13).fill(37);
      const gray = bytes.subarray(7, 7 + w * h);
      gray.set(Uint8Array.from(atob(source), c => c.charCodeAt(0)));
      const band = PositionEngine.band(gray), contrast = PositionEngine.contrast(gray);
      const result = PositionEngine.solve(gray, w, h, digits, options);
      if ('sha256' in result) throw Error('Unexpected synchronous hash');
      bytes.fill(0);  // Reuse the display buffer before requesting a receipt.
      const record = await PositionEngine.receipt(result);
      if ('sha256' in result) throw Error('Export mutated the result');
      results.push({record, band, contrast});
    }
    return results;
  })();
`;
require('node:vm').runInNewContext("'use strict';\n" + source + '\n' + exercise, {
  cases, atob, btoa, crypto: require('node:crypto').webcrypto
}).then(results => console.log(JSON.stringify(results)))
  .catch(err => {console.error(err); process.exitCode = 1;});
"""


def public_cases():
    """Read the shipped page rasters directly. Use no OCR text or answer keys."""
    fields = (
        ("observatory-25.png", (195, 2038, 278, 2065), "raised"),
        ("quarter-18.png", (868, 908, 922, 934), "raised"),
        ("wells.tif", (1288, 692, 1352, 717), "baseline"),
        ("relay.png", (730, 465, 806, 501), "baseline"),
    )
    for name, box, style in fields:
        with Image.open(DEMO / name) as im:
            crop = np.asarray(im.crop(box).convert("L"))
        yield name, crop, 3, dict(style=style)
        yield name + "-exposure", crop, 3, dict(style=style, levels=tonal_band(crop), drift=1)


def compare(cases, engine=ENGINE):
    """Check complete exported records, including masks, thresholds, cover and source."""
    node = shutil.which("node")
    if node is None:
        raise RuntimeError("Install Node 18+ to run this comparison")
    cases = list(cases)
    data = [
        [base64.b64encode(a.tobytes()).decode(), a.shape[1], a.shape[0], n, opts]
        for _, a, n, opts in cases
    ]
    rows = json.loads(
        subprocess.check_output(
            [node, "-e", INLINE, str(engine)], input=json.dumps(data).encode(), timeout=60
        )
    )
    records = {}
    for (key, crop, n, opts), response in zip(cases, rows, strict=True):
        options = {"budget": 2, **opts}
        drift = options.pop("drift", None)
        record = response["record"]
        contrast = positions._contrast(crop)
        if response["band"] != tonal_band(crop) or response["contrast"] != (
            list(contrast) if contrast else None
        ):
            raise AssertionError(f"{key} threshold selection differs")
        if drift is None:
            expected = positions.position_set(crop, n, **options)
        else:
            expected = exposure_set(crop, n, drift=drift, **options)
        if record != expected:
            missing = object()
            diff = sorted(
                k
                for k in record.keys() | expected.keys()
                if record.get(k, missing) != expected.get(k, missing)
            )
            raise AssertionError(f"{key} differs in {diff}")
        if record["levels"] is not None:
            # Standard-library verifier, using independently read source bytes.
            if drift is None:
                check_positions.check(record, crop.tobytes())
            else:
                check_exposure.check(
                    record, crop.tobytes(), require_tonal_band=record["levels"] == response["band"]
                )
        records[key] = record
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, default=ENGINE)
    args = parser.parse_args()
    records = compare(public_cases(), args.engine)
    if not all(r["trials"] for r in records.values()):
        raise AssertionError("Expected complete trials for all public crops")
    print(json.dumps({"verified": list(records), "count": len(records)}))


if __name__ == "__main__":
    main()
