"""Local-only direct use of llama.cpp's OpenBMB decision-model implementation."""

from __future__ import annotations

import base64
import io
import json
import math
import subprocess
import tempfile
from contextlib import contextmanager
from http.client import HTTPConnection
from pathlib import Path
from time import monotonic, sleep

import assets
from PIL import Image, ImageDraw, ImageFont

PORT = 18499
FLAGS = [
    "--offline",
    "--host",
    "127.0.0.1",
    "--port",
    str(PORT),
    "--no-webui",
    "-ngl",
    "0",
    "--no-mmproj-offload",
    "-c",
    "4096",
    "-np",
    "1",
    "-t",
    "4",
    "-tb",
    "4",
    "--cache-ram",
    "0",
]
REFERENCE = [0.00702, 0.96552, 0.00116]
TOLERANCE = 0.02


def png(image):
    with io.BytesIO() as stream:
        image.save(stream, format="PNG")
        return stream.getvalue()


def render(text, font):
    # Same per-string geometry as benchmarks/ctc/score.py.
    x0, y0, x1, y1 = font.getbbox(text)
    image = Image.new("RGB", (x1 - x0 + 8, y1 - y0 + 8), "white")
    ImageDraw.Draw(image).text((4 - x0, 4 - y0), text, font=font, fill="black")
    return image


def font_for(path):
    assets.verify(path, assets.FONT)
    return ImageFont.truetype(str(path), size=48, layout_engine=ImageFont.Layout.BASIC)


def body(original, text, rendered):
    # Matches OpenBMB's official SDK llama.cpp backend. No second prompt.
    files = ["data:image/png;base64," + base64.b64encode(b).decode() for b in (original, rendered)]
    return {
        "state": text,
        "files": files,
        "questions": {"consistency": {"type": "choice", "criteria": {"0": None, "1": None}}},
    }


def probability(value):
    return type(value) in (int, float) and math.isfinite(value) and 0 <= value <= 1


def parse(payload):
    if payload.get("error") is not None:
        raise ValueError("Classification error")
    answer = payload["answers"]["consistency"]
    probs = answer["probabilities"]
    if (
        answer.get("error") is not None
        or set(probs) != {"0", "1"}
        or not all(map(probability, probs.values()))
        or abs(sum(probs.values()) - 1) > 1e-5
    ):
        raise ValueError("Expected two valid class probabilities")
    return probs["1"]  # The server has already applied the classifier's softmax.


def local(path, payload=None):
    # No redirects, proxy, URLs from input, model hub or third-party inference.
    client = HTTPConnection("127.0.0.1", PORT, timeout=120 if payload else 3)
    try:
        if payload:
            client.request("POST", path, json.dumps(payload), {"Content-Type": "application/json"})
        else:
            client.request("GET", path)
        response = client.getresponse()
        data = response.read(65537)
        if response.status != 200 or len(data) > 65536:
            raise OSError(f"llama-server HTTP {response.status} or oversized response")
        return json.loads(data)
    finally:
        client.close()


def predict(original, text, rendered):
    return parse(local("/v1/systemone", body(original, text, rendered)))


def check_probes(scores):
    if (
        len(scores) != 3
        or not all(map(probability, scores))
        or any(abs(x - ref) > TOLERANCE for x, ref in zip(scores, REFERENCE, strict=True))
    ):
        raise ValueError("OpenBMB reference probes differ by more than 0.02")


def probes(folder, infer=predict):
    # Check shape, then all three official examples using their original PNG bytes.
    pixel = png(Image.new("RGB", (1, 1), "white"))
    infer(pixel, "test", pixel)
    scores = []
    for name, expected in zip(assets.CASES, REFERENCE, strict=True):
        case = folder / "examples" / name
        source = json.loads((case / "case.json").read_bytes())
        role = source["reference_render_of"]
        [text] = [item["text"] for item in source["candidates"] if item["role"] == role]
        if source["observed_prob_yes"][role] != expected:
            raise ValueError("Unexpected example")
        value = infer(
            (case / "block.png").read_bytes(), text, (case / "reference_render.png").read_bytes()
        )
        print(f"{name} probability {value:.8g} reference {expected:.5f}", flush=True)
        scores.append(value)
    try:
        check_probes(scores)
    except ValueError as exc:
        raise ValueError(f"Probe scores {scores}, reference {REFERENCE}") from exc
    return scores


@contextmanager
def server(folder, work):
    folder = folder.resolve()
    with tempfile.TemporaryDirectory(dir=work) as temporary:
        scratch = Path(temporary).resolve()
        binary = assets.unpack(folder, scratch / "bin")
        cmd = [
            str(binary),
            "-m",
            str(folder / assets.MODEL),
            "--mmproj",
            str(folder / assets.VISION),
            *FLAGS,
        ]
        env = {
            "PATH": "/usr/bin:/bin",
            "HOME": str(scratch),
            "LD_LIBRARY_PATH": str(binary.parent),
            "OMP_NUM_THREADS": "4",
            "OPENBLAS_NUM_THREADS": "1",
        }
        log = scratch / "server.log"
        with (
            log.open("xb") as stream,
            subprocess.Popen(
                cmd, env=env, cwd=scratch, stdout=stream, stderr=subprocess.STDOUT
            ) as child,
        ):
            try:
                deadline = monotonic() + 180
                while child.poll() is None and monotonic() < deadline:
                    try:
                        if local("/health")["status"] == "ok":
                            break
                    except OSError:
                        pass
                    sleep(1)
                else:
                    print(log.read_text(errors="replace")[-1600:])
                    raise RuntimeError("Jev did not start")
                if (
                    child.poll() is not None
                    or b"decision model type: openbmb-minicpm-ocr-jev" not in log.read_bytes()
                ):
                    raise RuntimeError("Expected Jev classification server")
                yield child
            finally:
                if child.poll() is None:
                    child.terminate()
                    try:
                        child.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        child.kill()
