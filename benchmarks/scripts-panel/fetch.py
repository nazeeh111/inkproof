"""Retrieve the fixed markup and existing publisher PDFs. No TeX is compiled."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

PHYS = "0f855aea4ab07beafe56413fe9f35c1f37c4c469"
MATH = "ec8fafcda113946734e11b3eb2b621af70898a23"
JOSS = "bb380e77c05cfffe2b612a2f1a9a2ea6060db173"
FRAME = {
    "physics": (
        f"OSTP/PhysicsArtofModelling/{PHYS}",
        [
            "README.md",
            "tex/BuildingModelsToDescribeOurWorld.pdf",
            "tex/TextbookPreamble.tex",
            "tex/BuildingModelsToDescribeOurWorld.tex",
            *[
                f"tex/{c}.tex"
                for c in (
                    "ChargesFields Gravity MagneticForce Current SpecialRelativity "
                    "Gauss Induction Circuits Potential FluidMechanics DescribingMotionIn1D"
                ).split()
            ],
        ],
    ),
    "math": (
        f"pelegs/maths_book/{MATH}",
        [
            "README.md",
            "LICENSE",
            "bookmain.pdf",
            "bookmain.tex",
            *[
                f"chapters/{chapter}/{section}.tex"
                for chapter, sections in {
                    "intro": (
                        "exponentials_logarithms complex_numbers polynomials combinatorics "
                        "relations_functions math_symbols_sets trigonomentry exercises"
                    ),
                    "calculus_1D": "sequences derivatives taylor_series",
                    "linear_algebra_intuitive": "vectors matrices linear_systems eigenvectors",
                }.items()
                for section in sections.split()
            ],
        ],
    ),
    "journal": (
        f"openjournals/joss-papers/{JOSS}",
        [
            "LICENSE",
            *[
                f"joss.{num}/10.21105.joss.{num}.{ext}"
                for num in (
                    "04383 04992 06003 06393 06481 06644 06737 07009 07357 "
                    "08028 08448 08817 09344 09386 10605 10833"
                ).split()
                for ext in ("jats", "pdf")
            ],
        ],
    ),
}
BASE = "https://raw.githubusercontent.com/"
ROOT = Path("sources")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def attempt(url, path, limit):
    if path.is_file():
        return path.read_bytes(), "ok"
    ret = subprocess.run(
        [
            "curl",
            "-q",
            "--proto",
            "=https",
            "--max-time",
            "50",
            "--max-filesize",
            str(limit),
            "--retry",
            "2",
            "--silent",
            "--show-error",
            "-f",
            url,
        ],
        capture_output=True,
    )
    if ret.returncode == 63:
        return None, "oversize"
    if ret.returncode in (22, 56) and b"404" in ret.stderr:
        return None, "missing"
    if ret.returncode:
        raise RuntimeError((url, ret.returncode, ret.stderr))
    data = ret.stdout
    if len(data) > limit:
        return None, "oversize"
    if path.suffix == ".pdf" and not data.startswith(b"%PDF"):
        raise ValueError(path)
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("xb") as f:
        f.write(data)
    return data, "ok"


def catalog():
    rows = []
    for family, (repo, paths) in FRAME.items():
        for name in paths:
            key = f"{family}/{name}"
            path = ROOT / key
            url = BASE + repo + "/" + name
            if path.suffix == ".jats" and path.parent.name[-5:] not in (
                "04383",
                "04992",
                "06393",
                "06481",
            ):
                url = url.rsplit("/", 1)[0] + "/paper.jats/" + path.name
            print(key, flush=True)
            if (
                path.suffix == ".pdf"
                and family == "journal"
                and not path.with_suffix(".jats").exists()
            ):
                data, status = None, "no-markup"
            else:
                data, status = attempt(url, path, 3000000 if family == "journal" else 25000000)
            rows.append(
                dict(
                    path=key,
                    url=url,
                    status=status,
                    bytes=len(data) if data else None,
                    sha256=digest(data) if data else None,
                )
            )
    return rows


def verify(fetch=False):
    pinned = "f5ed5a05ed29cafbea5a96b122427a0c42895a771ddfcffdec2736f39720c752"
    raw = Path("sources.json").read_bytes()
    if digest(raw) != pinned:
        raise ValueError("The source catalog differs from the pinned input.")
    rows = json.loads(raw)
    for entry in rows:
        if entry["status"] != "ok":
            continue
        path = ROOT / entry["path"]
        if fetch and not path.is_file():
            attempt(entry["url"], path, entry["bytes"])
        if digest(path.read_bytes()) != entry["sha256"]:
            raise ValueError(f"hash mismatch {path}")
    return rows


if __name__ == "__main__":
    if sys.argv[1:] == ["--record"] and not Path("sources.json").exists():
        Path("sources.json").write_text(json.dumps(catalog(), indent=2, ensure_ascii=False) + "\n")
    records = verify(fetch=sys.argv[1:] == ["--fetch"])
    print(len(records), sum(r["bytes"] or 0 for r in records))
    print([r["path"] + " " + r["status"] for r in records if r["status"] != "ok"])
