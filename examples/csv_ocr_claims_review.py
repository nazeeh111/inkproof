# SPDX-License-Identifier: Apache-2.0
"""Verify CSV-exported OCR readings against a page image and export findings.

Exports the boxed relay worksheet claims (benchmarks/extractors/relay) to
a per-field CSV (id, text, pixel box) and reads it back to build two claim
sets: the raw export and a corrected copy changing cell r3c2 from 147 to
.147. Runs inkproof.verify on both against the worksheet image, saves JSON
and HTML reports, writes combined findings to findings.csv, and prints the
per-set status counts and status changes.

Run from the repository root after installing the package:
    python examples/csv_ocr_claims_review.py [OUTPUT_DIR]
"""

import csv
import json
import sys
import tempfile
from pathlib import Path

from inkproof import verify

ROOT = Path(__file__).resolve().parent.parent
IMAGE = ROOT / "benchmarks" / "extractors" / "relay" / "relay.png"
CLAIMS = ROOT / "benchmarks" / "extractors" / "relay" / "claims.json"
CORRECTIONS = {"r3c2": ".147"}
CSV_COLUMNS = ["id", "text", "left", "top", "right", "bottom"]


def export_claims_csv(claims_path, csv_path):
    claims = json.loads(claims_path.read_text(encoding="utf-8"))
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(CSV_COLUMNS)
        for word in claims["words"]:
            writer.writerow([word["id"], word["text"], *word["box"]])
    return claims["size"]


def read_claims_csv(csv_path):
    with csv_path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        row["box"] = [int(row[k]) for k in ("left", "top", "right", "bottom")]
    return rows


def boxed_claims(rows, size, corrections=None):
    corrections = corrections or {}
    return {
        "size": size,
        "words": [
            {
                "id": row["id"],
                "text": corrections.get(row["id"], row["text"]),
                "box": row["box"],
            }
            for row in rows
        ],
    }


def check(label, claims, out_dir):
    claims_path = out_dir / f"{label}-claims.json"
    claims_path.write_text(json.dumps(claims, indent=2) + "\n", encoding="utf-8")
    report = verify(IMAGE, claims_path, check_edges=True)
    report.save(str(out_dir / f"{label}-report.json"))
    report.save(str(out_dir / f"{label}-report.html"))
    saved = json.loads((out_dir / f"{label}-report.json").read_text(encoding="utf-8"))
    findings = {}
    for page in saved["pages"]:
        for finding in page["findings"]:
            if len(finding["ids"]) == 1:
                findings[finding["ids"][0]] = finding
    return saved["summary"], findings


def main():
    if len(sys.argv) > 2:
        raise SystemExit("usage: csv_ocr_claims_review.py [OUTPUT_DIR]")
    holder = None
    if len(sys.argv) == 2:
        out_dir = Path(sys.argv[1]).resolve()
        out_dir.mkdir(parents=False, exist_ok=False)
    else:
        holder = tempfile.TemporaryDirectory(prefix="inkproof-csv-review-")
        out_dir = Path(holder.name)

    export = out_dir / "ocr_export.csv"
    size = export_claims_csv(CLAIMS, export)
    rows = read_claims_csv(export)
    print(f"ocr_export.csv: {len(rows)} readings read back for a {size[0]} x {size[1]} page")

    sets = {
        "exported": boxed_claims(rows, size),
        "corrected": boxed_claims(rows, size, CORRECTIONS),
    }
    results = {}
    findings_csv = out_dir / "findings.csv"
    with findings_csv.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["claim_set", "id", "text", "status", "reason"])
        for label, claims in sets.items():
            summary, findings = check(label, claims, out_dir)
            results[label] = findings
            for field_id in sorted(findings):
                f = findings[field_id]
                writer.writerow([label, field_id, f["text"], f["status"], f["reason"]])
            print(
                f"{label}: {summary['fields']} fields, {summary['flag']} flagged, "
                f"{summary['abstain']} undecided, {summary['supported']} supported"
            )

    with findings_csv.open(newline="", encoding="utf-8") as handle:
        back = list(csv.DictReader(handle))
    print(f"findings.csv: {len(back)} rows read back")
    for label in sets:
        counts = {}
        for row in back:
            if row["claim_set"] == label:
                counts[row["status"]] = counts.get(row["status"], 0) + 1
        print(f"  {label}: " + ", ".join(f"{k} {counts[k]}" for k in sorted(counts)))

    before, after = results["exported"], results["corrected"]
    changed = [i for i in sorted(before) if before[i]["status"] != after[i]["status"]]
    for field_id in changed:
        print(
            f"  {field_id}: {before[field_id]['text']} {before[field_id]['status']} -> "
            f"{after[field_id]['text']} {after[field_id]['status']}"
        )
    flagged = sorted(i for i, f in before.items() if f["status"] == "flag")
    print(f"exported readings flagged: {', '.join(flagged) if flagged else 'none'}")
    if holder is not None:
        holder.cleanup()


if __name__ == "__main__":
    main()
