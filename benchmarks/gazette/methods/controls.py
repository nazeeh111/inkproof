"""Check the auditor fails closed on in-memory mutations of the real catalog."""
from unittest.mock import patch

import audit
from prepare import read_records
from source import HOME, require

inputs = read_records(HOME/"blind/inputs.jsonl")
reference = read_records(HOME/"sealed/labels.jsonl")
full = read_records(HOME/"sealed/annotations.jsonl")
key = reference[0]["id"]


def control(title, expected, mutation):
    original = audit.read_records

    def changed(path):
        records = original(path)
        mutation(path.name, records)
        return records

    try:
        with patch.object(audit, "read_records", changed):
            audit.verify(HOME)
    except ValueError as error:
        require(str(error) == expected, f"Unexpected failure during {title}: {error}")
        print(f"Rejected {title}")
    else:
        raise AssertionError(f"Accepted {title}")


def leak(name, rows):
    if name=="inputs.jsonl":
        rows[0]["mark"] = reference[0]["mark"]


def omission(name, rows):
    if name=="inputs.jsonl":
        rows.pop()


def different_count(name, rows):
    if name=="inputs.jsonl":
        rows[0]["n_digits"] += 1


def changed_box(name, rows):
    if name in {"annotations.jsonl","labels.jsonl"}:
        row = next(r for r in rows if r["id"] == key)
        row["box"][0] += 1


def changed_read(name, rows):
    if name in {"annotations.jsonl","labels.jsonl"}:
        row = next(r for r in rows if r["id"] == key)
        row["observation"] = "?"


if __name__ == "__main__":
    require(inputs[0]["id"]==key and len(full)==600, "Unexpected real catalog")
    control("leaked reference in blind input", "Blind fields", leak)
    control("missing blind field", "Blind count", omission)
    control("changed digit count", "Blind fields", different_count)
    control("moved crop", "Change to drawn metadata", changed_box)
    control("revised visual reading", "Reading mismatch", changed_read)
    audit.verify(HOME)

