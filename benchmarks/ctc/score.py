"""Score blinded pairs. No catalog, trial generator, labels or study results."""

from __future__ import annotations

import argparse
import json
import platform
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path
from time import perf_counter

import PIL
from PIL import Image, ImageDraw, ImageFont, features

from .likelihood import check_frames, choices, encode, log_ctc
from .shared import FONT, PACKAGE, ROOT, canonical, digest, save, validate_page, verify_files


def extractor():
    # The frozen scripts import fetch_models as a sibling, not as a package.
    folder = ROOT / "benchmarks/extractors"
    verify_files(folder / "fetch_models.py", folder / "recognize.py", FONT)
    sys.path.insert(0, str(folder))
    try:
        import fetch_models
        import recognize
    finally:
        sys.path.pop(0)
    for obj in (fetch_models, recognize):
        if Path(obj.__file__).resolve().parent != folder:
            raise RuntimeError("Unexpected extractor import")
    return recognize, fetch_models


class Capture:
    """Intercept the unmodified PPRecognizer's ONNX call before greedy decoding."""

    def __init__(self, net):
        self.net = net
        self.frames = None

    def run(self, *args, **kwargs):
        outputs = self.net.run(*args, **kwargs)
        self.frames = outputs[0][0]
        return outputs


def render(text, font):
    x0, y0, x1, y1 = font.getbbox(text)
    image = Image.new("RGB", (x1 - x0 + 8, y1 - y0 + 8), "white")
    ImageDraw.Draw(image).text((4 - x0, 4 - y0), text, font=font, fill="black")
    return image


class Scorer:
    def __init__(self, reader):
        self.reader = reader
        self.reader.net = Capture(reader.net)
        counts = Counter(reader.alphabet)
        self.tokens = {s: k for k, s in enumerate(reader.alphabet) if k and counts[s] == 1}
        self.font = ImageFont.truetype(str(FONT), size=48, layout_engine=ImageFont.Layout.BASIC)
        self.cache = {}

    def likelihoods(self, image, texts):
        if image.width * 48 > 4096 * image.height:
            return None
        self.reader.net.frames = None
        self.reader.read(image)  # Discard greedy output. Only the captured frames matter.
        frames = self.reader.net.frames
        check_frames(frames, len(self.reader.alphabet))
        return [encode(log_ctc(frames, [self.tokens[c] for c in text])) for text in texts]

    def evaluate(self, crop, pair):
        if any(c not in self.tokens for text in pair for c in text):
            return None, None, "alphabet"
        raw = self.likelihoods(crop, pair)
        if raw is None:
            return None, None, "crop_width"
        for text in pair:
            if text not in self.cache:
                value = self.likelihoods(render(text, self.font), [text])
                if value is None:
                    return raw, None, "render_width"
                self.cache[text] = value[0]
        clean = [self.cache[t] for t in pair]
        return raw, clean, "zero_denominator" if "-inf" in clean else None

    def page(self, query, image):
        words = []
        for word in query["words"]:
            raw, clean, reason = self.evaluate(image.crop(word["box"]), word["pair"])
            words.append(
                dict(
                    id=word["id"],
                    crop=raw,
                    render=clean,
                    reason=reason,
                    choice=choices(raw, clean, reason),
                )
            )
        return {
            "id": query["id"],
            "query_sha256": sha256(canonical(query).encode()).hexdigest(),
            "words": words,
        }


def coordinates(query):
    """Validate the allowlist before passing bare rectangles to read_record."""
    if (
        set(query) != {"id", "image", "sha256", "words"}
        or not isinstance(query["id"], str)
        or not isinstance(query["sha256"], str)
        or len(query["sha256"]) != 64
        or any(c not in "0123456789abcdef" for c in query["sha256"])
        or query["image"] != f"images/{query['sha256']}.png"
        or not query["words"]
    ):
        raise ValueError("Expected a query-only page")
    boxes = []
    for word in query["words"]:
        if set(word) != {"id", "box", "pair"} or not isinstance(word["id"], str):
            raise ValueError("Expected only ID, box and pair")
        pair = word["pair"]
        if (
            not isinstance(pair, list)
            or len(pair) != 2
            or pair[0] == pair[1]
            or any(
                not isinstance(s, str)
                or not any(c in "0123456789" for c in s)
                or not set(s) <= set("0123456789.,·-+−")
                for s in pair
            )
        ):
            raise ValueError("Expected exactly two distinct numeric candidates")
        boxes.append({"id": word["id"], "box": word["box"]})
    return dict(query, words=boxes)


def metadata(reader, fetch, queries):
    return {
        "queries_sha256": digest(queries),
        "model_sha256": fetch.FILES["ppocr"][0][2],
        "font_sha256": digest(FONT),
        "source_sha256": {
            name: digest(PACKAGE / name)
            for name in ("likelihood.py", "shared.py", "score.py", "PREREGISTRATION.md")
        },
        "version": reader.version,
        "options": dict(reader.options, decoder="log CTC forward, all frames, blank 0"),
        "pillow": PIL.__version__,
        "freetype": features.version("freetype2"),
        "python": platform.python_version(),
        "platform": [platform.system(), platform.machine()],
    }


def restore(scorer, query, checkpoint, run_key):
    saved = json.loads(checkpoint.read_bytes())
    page = saved["page"]
    if saved["run"] != run_key or saved["sha256"] != sha256(canonical(page).encode()).hexdigest():
        raise ValueError("Wrong run or changed checkpoint")
    validate_page(query, page)
    for field, row in zip(query["words"], page["words"], strict=True):
        if row["render"] is None:
            continue
        for text, score in zip(field["pair"], row["render"], strict=True):
            if scorer.cache.setdefault(text, score) != score:
                raise ValueError("Inconsistent cached render score")
    return page


def score(queries: Path, directory: Path, models: Path, *, resume=False):
    path = queries / "queries.jsonl"
    jobs = [json.loads(line) for line in path.read_bytes().splitlines()]
    if not jobs or len({q["id"] for q in jobs}) != len(jobs):
        raise ValueError("Empty or duplicate page list")
    boxes = [coordinates(q) for q in jobs]
    recognize, fetch = extractor()
    fetch.verify(models, "ppocr")
    reader = recognize.PPRecognizer(models)
    reader.cv2.setNumThreads(1)
    try:
        scorer = Scorer(reader)
        run = metadata(reader, fetch, path)
        run_key = sha256(canonical(run).encode()).hexdigest()
        directory.mkdir(parents=True, exist_ok=resume)
        pages = directory / "pages"
        pages.mkdir(exist_ok=resume)
        results = []
        skipped = 0
        for index, (query, coords) in enumerate(zip(jobs, boxes, strict=True)):
            _, _, image, _ = recognize.read_record(coords, queries)
            checkpoint = pages / f"{index:04d}.json"
            if resume and checkpoint.exists():
                result = restore(scorer, query, checkpoint, run_key)
                skipped += 1
                print(query["id"], "verified checkpoint", flush=True)
            else:
                start = perf_counter()
                result = scorer.page(query, image)
                validate_page(query, result)
                checksum = sha256(canonical(result).encode()).hexdigest()
                save(checkpoint, {"run": run_key, "page": result, "sha256": checksum})
                print(
                    query["id"],
                    len(result["words"]),
                    "pairs",
                    round(perf_counter() - start, 2),
                    "s",
                    flush=True,
                )
            results.append(result)
        ledger = directory / "scores.jsonl"
        tmp = ledger.with_suffix(".part")
        tmp.write_text("".join(canonical(r) for r in results), encoding="utf-8")
        tmp.replace(ledger)
        run.update(scores_sha256=digest(ledger), fields=sum(len(r["words"]) for r in results))
        save(directory / "runtime.json", run)
        print(run["fields"], "fields,", skipped, "pages reused")
    finally:
        reader.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("queries", type=Path)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--models", required=True, type=Path)
    parser.add_argument("--resume", action="store_true")
    score(**vars(parser.parse_args()))
