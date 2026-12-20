"""Exercise source-bound examples against the SDK, handler and offline schemas."""

from __future__ import annotations

import json
from base64 import b64decode, b64encode
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, ValidationError
from PIL import Image
from referencing import Registry, Resource

from inkproof.evidence import inspect_evidence
from inkproof.webapp import MAX_REQUEST, _evidence_api
from tools import check_disclosure, check_leading, check_runs

ROOT = Path(__file__).resolve().parents[1]
API = ROOT / "docs/api"
POST = json.loads((API / "openapi.json").read_bytes())["paths"]["/api/evidence"]["post"]
BODY = POST["requestBody"]["content"]["application/json"]
EXAMPLES = {k: v["value"] for k, v in BODY["examples"].items()}
SCHEMAS = {p.name: json.loads(p.read_bytes()) for p in API.glob("*.schema.json")}
REGISTRY = Registry().with_resources(
    (s["$id"], Resource.from_contents(s)) for s in SCHEMAS.values()
)
REQUEST = Draft202012Validator(SCHEMAS["evidence-request.schema.json"], registry=REGISTRY)
RESULT = Draft202012Validator(SCHEMAS["evidence.schema.json"], registry=REGISTRY)


def example(name, **changes):
    return {**EXAMPLES[name], **changes}


def exercise(payload):
    REQUEST.validate(payload)
    result = _evidence_api(payload)
    RESULT.validate(result)
    return result


def png(image):
    stream = BytesIO()
    image.save(stream, format="PNG")
    return b64encode(stream.getvalue()).decode("ascii")


def test_endpoint_contract():
    (header,) = POST["parameters"]
    assert header["name"] == "X-InkProof" and header["required"]
    assert header["schema"]["const"] == "1"
    assert POST["requestBody"]["required"]
    assert REQUEST.schema["properties"]["source"]["maxLength"] == MAX_REQUEST
    assert BODY["schema"] == {"$ref": "./evidence-request.schema.json"}
    assert set(POST["responses"]) == {"200", "400", "403", "404", "413", "415", "422"}
    response = POST["responses"]["200"]["content"]["application/json"]
    assert response["schema"] == {"$ref": "./evidence.schema.json"}
    assert set(EXAMPLES) == {"leading", "runs", "pattern", "ownership"}


@pytest.mark.parametrize("name", sorted(EXAMPLES))
def test_openapi_examples(name):
    payload = example(name)
    result = exercise(payload)
    source = b64decode(payload.pop("source"), validate=True)
    assert result == inspect_evidence(source, **payload)
    with Image.open(BytesIO(source)) as image:
        raw = image.convert("L").tobytes()
        assert result["origin"]["box"] == [0, 0, *image.size]
    digest = sha256(raw).hexdigest()
    evidence = result["evidence"]
    assert result["origin"]["file_sha256"] == sha256(source).hexdigest()
    assert result["origin"]["page_sha256"] == result["origin"]["crop_sha256"] == digest
    assert evidence["sha256"] == digest
    assert result["budget"] == evidence["budget"]
    if name in {"leading", "pattern"}:
        assert raw == (ROOT / "examples/434/crop.gray").read_bytes()
    if name != "ownership":
        assert result["status"] == "forced"
    if name == "leading":
        assert evidence["distance"] == 4 and evidence["observations"] == 126
        assert check_leading.check(evidence, raw)["minimum_checked"]
    elif name == "runs":
        assert evidence["observations"] == 7
        assert b64decode(evidence["source"], validate=True) == raw
        check_runs.verify(evidence, raw)
    elif name == "pattern":
        assert result["fit"]["position"] == evidence["slot"] == 0
        assert evidence["observations"] == 200
        assert check_disclosure.check(evidence, raw, minimum=True)["minimum_checked"]
        sparse = exercise(example("pattern", budget=2))
        assert sparse["reason"] == "insufficient" and sparse["fit"]["position"] == 0
        assert sparse["evidence"]["observations"] is None
    else:
        assert result["status"] == "abstain" and result["reason"] == "depends_on_ownership"
        assert evidence["full"]["compatible"] == [0]
        assert evidence["removed"]["compatible"] == [-1]
        assert evidence["envelope"]["compatible"] == [-1, 0]
        assert evidence["affected_ink"] == len(evidence["envelope"]["trials"][0]["released"]) == 6
        fixed = exercise(example("ownership", rim=0))
        assert fixed["status"] == "unique" and fixed["evidence"]["position"] == 0


def test_crop_coordinates_and_default_question():
    crop = Image.frombytes("L", (56, 32), (ROOT / "examples/434/crop.gray").read_bytes())
    page = Image.new("L", (90, 64), 220)
    page.paste(crop, (10, 6))
    result = exercise(dict(source=png(page), box=[10, 6, 66, 38], body=[11, 23], levels=[153, 179]))
    origin = result["origin"]
    assert origin["page_sha256"] == sha256(page.tobytes()).hexdigest()
    assert origin["crop_sha256"] == sha256(crop.tobytes()).hexdigest()
    assert origin["dpi"] == 180 and origin["page"] == 1
    assert result["kind"] == "leading" and result["budget"] == 1
    assert result["evidence"]["body"] == [11, 23]


@pytest.mark.parametrize("name", sorted(EXAMPLES))
def test_no_contrast_stops_before_any_fit(name):
    value = exercise(example(name, source=png(Image.new("L", (8, 16), 220))))
    assert value["status"] == "abstain" and value["reason"] == "low_contrast"
    assert value["evidence"] is None and "fit" not in value


def test_insufficient_short_and_unmarked_are_distinct():
    leading = exercise(example("leading", budget=4))
    assert leading["reason"] == "insufficient"
    assert "samples" not in leading["evidence"]
    runs = exercise(example("runs", budget=2))
    assert runs["reason"] == "insufficient"
    assert "counterexample" in runs["evidence"]
    one = exercise(example("runs", runs=1))
    assert one["status"] == "forced" and "lower_bound" not in one["evidence"]
    for kind, reason in (("leading", "short"), ("pattern", "short"), ("ownership", "height")):
        small = exercise(example(kind, source=example("runs")["source"]))
        assert small["reason"] == reason
    clear = exercise(example("ownership", box=[4, 0, 16, 12], kind="pattern"))
    assert clear["reason"] == "no_mark" and clear["evidence"] is None
    assert clear["fit"]["position"] == -1
    for kind in ("pattern", "ownership"):
        many = exercise(example("ownership", kind=kind, budget=4))
        assert many["reason"] == "ambiguous"
        none = exercise(example("ownership", kind=kind, digits=15))
        assert none["reason"] == ("outside_model" if kind == "pattern" else "original_outside")
    thin = Image.new("L", (12, 16), 255)
    thin.paste(0, (0, 2, 1, 14))
    thin.paste(0, (5, 2, 7, 14))
    missed = exercise(example("ownership", source=png(thin), budget=0))
    assert missed["reason"] == "removal_outside"


@pytest.mark.parametrize(
    "name,changes",
    [
        ("leading", {"kind": "digit"}),
        ("leading", {"source": "not base64"}),
        ("leading", {"page": 0}),
        ("leading", {"dpi": 601}),
        ("leading", {"budget": False}),
        ("leading", {"body": [5, 5]}),
        ("leading", {"levels": [50, 120]}),
        ("leading", {"digits": 1}),
        ("leading", {"runs": 1}),
        ("leading", {"rim": 0}),
        ("leading", {"style": "top"}),
        ("leading", {"box": [0, 1, 4]}),
        ("leading", {"path": "crop.png"}),
        ("leading", {"bare": True}),
        ("runs", {"runs": 0}),
        ("runs", {"runs": None}),
        ("runs", {"runs": 32769}),
        ("pattern", {"body": [0, 8]}),
        ("pattern", {"digits": None}),
        ("pattern", {"digits": 21}),
        ("ownership", {"rim": 513}),
        ("ownership", {"rim": False}),
        ("ownership", {"digits": 0}),
    ],
)
def test_reject_malformed_requests(name, changes):
    payload = example(name, **changes)
    with pytest.raises(ValidationError):
        REQUEST.validate(payload)
    with pytest.raises((ValueError, TypeError)):
        _evidence_api(payload)


def test_dynamic_bounds_remain_server_checks():
    for bad in ({"levels": [120, 50]}, {"body": [5, 2]}, {"box": [0, 0, 1000, 20]}):
        with pytest.raises(ValueError):
            _evidence_api(example("leading", pale=False, **bad))


@pytest.mark.parametrize(
    "kind,path,value",
    [
        ("leading", ("status",), "unique"),
        ("leading", ("reason",), "insufficient"),
        ("leading", ("evidence", "samples", 0, 2), 256),
        ("leading", ("evidence", "edits", 0, 2), 2),
        ("leading", ("evidence", "minimum_proved"), 1),
        ("runs", ("evidence", "counterexample"), {"spans": [], "distance": 0}),
        ("runs", ("evidence", "capacity"), None),
        ("runs", ("evidence", "source"), ""),
        ("pattern", ("fit", "trials", 0, "mask"), "AAAA"),
        ("pattern", ("fit", "compatible"), []),
        ("pattern", ("evidence", "zone"), [0, 161]),
        ("pattern", ("evidence", "pattern"), "APP"),
        ("ownership", ("reason",), "ambiguous"),
        ("ownership", ("evidence", "envelope", "compatible"), [0]),
        ("ownership", ("evidence", "full", "trials", 0, "released"), []),
        ("ownership", ("evidence", "removed", "trials", 0, "position"), 1),
    ],
)
def test_reject_invalid_receipt_shapes(kind, path, value):
    result = deepcopy(_evidence_api(example(kind)))
    container = result
    for part in path[:-1]:
        container = container[part]
    container[path[-1]] = value
    assert not RESULT.is_valid(result)


def test_reject_missing_source_binding_and_witness_fields():
    for name, field in (
        ("leading", "lower_bound"),
        ("runs", "lower_bound"),
        ("pattern", "paper"),
        ("ownership", "first"),
    ):
        result = _evidence_api(example(name))
        del result["evidence"][field]
        assert not RESULT.is_valid(result)
        result = _evidence_api(example(name))
        del result["origin"]["crop_sha256"]
        assert not RESULT.is_valid(result)
