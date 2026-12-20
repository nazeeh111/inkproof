"""Run the OpenAPI inspection examples against the local upload handlers."""

import json
from base64 import b64decode
from fractions import Fraction
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import numpy as np
import pytest
from jsonschema import Draft202012Validator, ValidationError
from PIL import Image
from referencing import Registry, Resource

from inkproof.inspection import inspect_point, inspect_script
from inkproof.webapp import MAX_REQUEST, _position_api

ROOT = Path(__file__).resolve().parents[1]
API = ROOT / "docs/api"
SCIENCE = ROOT / "examples/science/record.png"
BIRR = ROOT / "src/inkproof/demo/quarter-18.png"
PATHS = json.loads((API / "openapi.json").read_bytes())["paths"]
SCHEMAS = {p.name: json.loads(p.read_bytes()) for p in API.glob("*.schema.json")}
REGISTRY = Registry().with_resources(
    (s["$id"], Resource.from_contents(s)) for s in SCHEMAS.values()
)


def validate(name, value):
    Draft202012Validator(SCHEMAS[name + ".schema.json"], registry=REGISTRY).validate(value)


def example(route, name):
    post = PATHS["/api/" + route]["post"]
    return post["requestBody"]["content"]["application/json"]["examples"][name]["value"]


def inspect(route, request):
    validate(route + "-request", request)
    result = _position_api(request, script=route == "script")
    validate(route, result)
    return result


@pytest.mark.parametrize(
    "route,name,path,box,expected",
    [
        ("positions", "science", SCIENCE, (526, 360, 626, 396), 1),
        ("positions", "birr", BIRR, (1213, 1325, 1269, 1357), None),
        ("script", "power", SCIENCE, (222, 676, 323, 727), "super"),
    ],
)
def test_openapi_and_sdk_inspect_the_same_pixels(route, name, path, box, expected):
    post = PATHS["/api/" + route]["post"]
    (header,) = post["parameters"]
    assert (
        header["name"] == "X-InkProof" and header["required"] and header["schema"]["const"] == "1"
    )
    assert post["requestBody"]["required"]
    body = post["requestBody"]["content"]["application/json"]
    assert body["schema"] == {"$ref": f"./{route}-request.schema.json"}
    schema = SCHEMAS[f"{route}-request.schema.json"]
    assert schema["properties"]["source"]["maxLength"] == MAX_REQUEST
    assert set(post["responses"]) == {"200", "400", "403", "404", "413", "415", "422"}
    response = post["responses"]["200"]["content"]["application/json"]
    assert response["schema"] == {"$ref": f"./{route}.schema.json"}

    request = example(route, name)
    raw = b64decode(request["source"], validate=True)
    with Image.open(BytesIO(raw)) as crop, Image.open(path) as original:
        assert crop.size == original.crop(box).size
        assert crop.tobytes() == original.crop(box).tobytes()
        page = crop.convert("L")
    result = inspect(route, request)
    sdk = inspect_point if route == "positions" else inspect_script
    assert result == sdk(**{**request, "source": raw})
    assert result["position"] == expected
    origin = {
        "file_sha256": sha256(raw).hexdigest(),
        "page_sha256": sha256(page.tobytes()).hexdigest(),
        "page": 1,
        "dpi": 180,
    }
    if route == "positions":
        origin["box"] = request["box"]
        assert result["size"] == list(page.size)
        assert result["sha256"] == origin["page_sha256"]
        assert b64decode(result["source"], validate=True) == page.tobytes()
    else:
        assert result["boxes"] == [request["base"], request["operand"]]
        for bounds, encoded, digest in zip(
            result["boxes"], result["crops"], result["hashes"], strict=True
        ):
            pixels = b64decode(encoded, validate=True)
            assert pixels == page.crop(bounds).tobytes()
            assert sha256(pixels).hexdigest() == digest
    assert result["origin"] == origin
    del result["origin"]["file_sha256"]
    with pytest.raises(ValidationError):
        validate(route, result)


def test_birr_drift_changes_the_answer_and_keeps_attaining_masks():
    request = example("positions", "birr")
    free = inspect("positions", {**request, "drift": None})
    exact = inspect("positions", {**request, "drift": 0})
    soft = inspect("positions", request)
    assert free["compatible"] == soft["compatible"] == [0, 1]
    assert soft["reason"] == "ambiguous" and soft["position"] is None
    assert exact["compatible"] == [1] and exact["position"] == 1
    assert exact["thresholds"] == [172, 189] and soft["thresholds"] == [174, 187]
    pixels = np.frombuffer(b64decode(soft["source"]), dtype=np.uint8)
    for result in (exact, soft):
        drift = result["drift"]
        low, high = result["thresholds"]
        head = low
        for left, right, bounds in result["cover"]:
            assert head == left <= right
            head = right + 1
            for bound, trial in zip(bounds, result["trials"], strict=True):
                assert bound >= trial["distance"]
        assert head == high + 1
        for independent, trial in zip(free["trials"], result["trials"], strict=True):
            assert independent["position"] == trial["position"]
            assert independent["distance"] == trial["free_distance"] <= trial["distance"]
            q = trial["threshold"]
            assert low <= q <= high
            packed = np.frombuffer(b64decode(trial["mask"], validate=True), dtype=np.uint8)
            ink = np.unpackbits(packed, count=pixels.size).astype(bool)
            mismatches = ((pixels <= q - drift) & ~ink) | ((pixels > q + drift) & ink)
            assert np.count_nonzero(mismatches) == trial["distance"]
    for broken in (dict(soft, position=0), dict(free, drift=0), dict(soft, cover=[])):
        with pytest.raises(ValidationError):
            validate("positions", broken)
    del soft["trials"][0]["threshold"]
    with pytest.raises(ValidationError):
        validate("positions", soft)


@pytest.mark.parametrize("drift", [None, 0])
def test_early_and_infeasible_point_receipts(drift):
    request = {**example("positions", "science"), "drift": drift}
    unique = inspect("positions", request)
    assert unique["separation"]["anchors"]
    tiny = {**request, "box": [0, 0, 1, 1]}
    low = inspect("positions", tiny)
    short = inspect("positions", {**tiny, "levels": [0, 255]})
    outside = inspect("positions", {**request, "box": [8, 0, 9, 36]})
    assert low["reason"] == "low_contrast" and low["levels"] is None
    assert short["reason"] == "short" and short["levels"] == [0, 255]
    assert low["trials"] == short["trials"] == []
    assert outside["reason"] == "outside_model"
    assert all(t["distance"] is None and not t["spans"] for t in outside["trials"])
    for bad in (
        dict(low, zones=unique["zones"]),
        dict(short, cover=[]),
        dict(outside, separation=unique["separation"]),
        dict(unique, compatible=[]),
    ):
        with pytest.raises(ValidationError):
            validate("positions", bad)
    del unique["trials"][0]["mask"]
    with pytest.raises(ValidationError):
        validate("positions", unique)


def test_script_bounds_are_attained_in_page_coordinates():
    result = inspect("script", example("script", "power"))
    assert result["lower"]["fraction"] == [6203, 6936]
    assert result["upper"]["fraction"] == [26223, 28400]
    for side in ("lower", "upper"):
        witness = result[side]
        count = 0
        rows = []
        for i, label in enumerate(("first", "second")):
            left, top, right, bottom = result["boxes"][i]
            data = np.frombuffer(b64decode(result["crops"][i]), dtype=np.uint8)
            ink = data.reshape(bottom - top, right - left) <= witness["threshold"]
            for action, value in (("remove", False), ("insert", True)):
                for x, y in witness[label][action]:
                    assert left <= x < right and top <= y < bottom
                    assert ink[y - top, x - left] != value
                    ink[y - top, x - left] = value
                    count += 1
            rows.append(np.nonzero(ink)[0] + top)
        assert count <= result["budget"]
        delta = rows[0][:, None] - rows[1]
        score = 2 * int((delta > 0).sum()) + int((delta == 0).sum())
        assert Fraction(score, 2 * delta.size) == Fraction(*witness["fraction"])
    result["upper"]["fraction"][1] = 0
    with pytest.raises(ValidationError):
        validate("script", result)


def test_script_can_bound_without_a_label_or_abstain_without_bounds():
    source = example("positions", "science")["source"]
    request = {"source": source, "base": [0, 0, 24, 36], "operand": [24, 0, 40, 36]}
    bounded = inspect("script", request)
    assert bounded["status"] == "bounded" and bounded["position"] is None
    for operand, expected in (([24, 0, 33, 36], "sub"), ([34, 0, 100, 36], "baseline")):
        assert inspect("script", {**request, "operand": operand})["position"] == expected
    empty = inspect("script", {**request, "base": [0, 0, 1, 1]})
    assert empty["status"] == "abstain" and empty["reason"] == "ink_may_disappear"
    for bad in (dict(empty, lower=bounded["lower"]), dict(empty, position="super")):
        with pytest.raises(ValidationError):
            validate("script", bad)
    del bounded["upper"]
    with pytest.raises(ValidationError):
        validate("script", bounded)


@pytest.mark.parametrize(
    "route,changes",
    [
        ("positions", {"source": "bad!"}),
        ("positions", {"source": ""}),
        ("positions", {"digits": True}),
        ("positions", {"digits": 21}),
        ("positions", {"box": [0, 0, 1]}),
        ("positions", {"style": "middle"}),
        ("positions", {"budget": 32769}),
        ("positions", {"levels": [40, 40]}),
        ("positions", {"levels": [40, 90], "pale": True}),
        ("positions", {"drift": 128}),
        ("positions", {"detail": False}),
        ("script", {"page": 0}),
        ("script", {"dpi": 601}),
        ("script", {"levels": [80, 255]}),
        ("script", {"budget": 5}),
        ("script", {"drift": 0}),
        ("script", {"operand": None}),
    ],
)
def test_rejected_by_schema_and_handler(route, changes):
    request = {**example(route, "power" if route == "script" else "science"), **changes}
    with pytest.raises(ValidationError):
        validate(route + "-request", request)
    with pytest.raises(ValueError):
        _position_api(request, script=route == "script")


@pytest.mark.parametrize(
    "route,changes,reason",
    [
        ("positions", {"box": [0, 0, 101, 36]}, "outside"),
        ("positions", {"levels": [80, 100], "drift": 10}, "shared threshold"),
        ("positions", {"levels": [120, 100]}, "ordered"),
        ("script", {"base": [0, 0, 60, 51]}, "disjoint"),
        ("script", {"base": [90, 0, 101, 29], "operand": [0, 8, 59, 51]}, "left"),
        ("script", {"levels": [90, 80]}, "ordered"),
    ],
)
def test_runtime_checks_relationships_between_fields(route, changes, reason):
    request = {**example(route, "power" if route == "script" else "science"), **changes}
    validate(route + "-request", request)
    with pytest.raises(ValueError, match=reason):
        _position_api(request, script=route == "script")
