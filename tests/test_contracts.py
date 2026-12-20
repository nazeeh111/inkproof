"""Exercise the published JSON contracts against repository inputs and actual outputs."""

import json
from base64 import b64decode
from copy import deepcopy
from io import BytesIO
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, ValidationError
from PIL import Image
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

from inkproof import Report, audit, duel, inspect_window, predict_mark, refit, sufficient_window
from inkproof.webapp import EXAMPLES, MAX_REQUEST, _api
from inkproof.witness import replay

ROOT = Path(__file__).resolve().parents[1]
API = ROOT / "docs/api"
DEMO = ROOT / "src/inkproof/demo"
SCHEMAS = {p.name.split(".")[0]: json.loads(p.read_bytes()) for p in API.glob("*.schema.json")}
SPEC = json.loads((API / "openapi.json").read_bytes())
POST = SPEC["paths"]["/api/verify"]["post"]
BODY = POST["requestBody"]["content"]["application/json"]
CROP = BODY["examples"]["relayA3"]["value"]
REGISTRY = Registry().with_resources(
    (schema["$id"], Resource.from_contents(schema)) for schema in SCHEMAS.values()
)


def validate(name, value):
    Draft202012Validator(SCHEMAS[name], registry=REGISTRY).validate(value)


def references(value):
    if isinstance(value, list):
        for item in value:
            yield from references(item)
    if isinstance(value, dict):
        if "$ref" in value:
            yield value["$ref"]
        for item in value.values():
            yield from references(item)


def test_schemas_and_openapi_resolve_offline():
    assert SPEC["openapi"].startswith("3.1.")
    examples = SPEC["paths"]["/api/examples/{name}"]["get"]
    assert set(examples["parameters"][0]["schema"]["enum"]) == set(EXAMPLES)
    assert set(examples["responses"]) == {"200", "403", "404", "422"}
    assert BODY["schema"] == {"$ref": "./request.schema.json"}
    assert SCHEMAS["request"]["properties"]["source"]["maxLength"] == MAX_REQUEST
    response = POST["responses"]["200"]["content"]["application/json"]
    assert response["schema"] == {"$ref": "./report.schema.json"}
    uri = SCHEMAS["request"]["$id"].rsplit("/", 1)[0] + "/openapi.json"
    registry = REGISTRY.with_resource(uri, DRAFT202012.create_resource(SPEC))
    for name, schema in SCHEMAS.items():
        assert schema["$id"].endswith(f"/{name}.schema.json")
        Draft202012Validator.check_schema(schema)
        for ref in references(schema):
            registry.resolver(schema["$id"]).lookup(ref)
    for ref in references(SPEC):
        registry.resolver(uri).lookup(ref)


def test_published_artifacts():
    cases = {
        "relay": ("witness", "window", "rank"),
        "aberdeen": ("boxes", "claims", "forecast", "witness", "window"),
        "birr": ("boxes", "claims", "witness", "window", "rank"),
        "science": ("claims",),
        "wells": ("claims", "caught-witness", "caught-window", "missed-witness", "missed-window"),
    }
    for case, names in cases.items():
        for name in names:
            path = ROOT / "examples" / case / f"{name}.json"
            validate(name.rsplit("-", 1)[-1], json.loads(path.read_bytes()))
    validate("transfer", json.loads((DEMO / "intervention.json").read_bytes()))


def test_openapi_crop_through_review_and_replay(tmp_path):
    validate("request", CROP)
    raw = b64decode(CROP["source"], validate=True)
    with Image.open(BytesIO(raw)) as crop, Image.open(DEMO / "relay.png") as page:
        actual = page.crop((730, 465, 806, 501))
        assert crop.size == actual.size and crop.tobytes() == actual.tobytes()

    report = _api(CROP)
    assert report.findings[0]["status"] == "flag"
    report.review(1, "r3c2", ".147")
    report.undo()
    report.redo()
    saved = Report.read(report.save(tmp_path / "proof.json"))
    validate("report", saved)
    validate("replay", saved.replay(raw))
    validate("replay", refit(saved, raw))
    validate("claims", saved.transcription())
    assert saved.transcription()["pages"][0]["words"][0]["text"] == ".147"
    assert saved.findings[0]["text"] == "147"

    compact = audit(raw, CROP["claims"], embed=False, detail=False)
    validate("report", compact)
    assert compact["settings"]["profile"] == "table/1"
    assert compact.replay(raw)["witnesses"] == 0
    saved["reviews"].append({"action": "edit", "page": 1, "id": "r3c2"})
    with pytest.raises(ValidationError):
        validate("report", saved)


def test_duel_window_and_abstentions():
    raw = b64decode(CROP["source"])
    box = CROP["claims"][0]["box"]
    comparison = duel(raw, box, "147", ".147")
    validate("comparison", comparison)
    validate("comparison", duel(raw, box, "147", "147"))
    validate("comparison", duel(raw, [0, 0, 4, 4], "1", "2"))
    validate("forecast", predict_mark(raw, {"only": box}, "only"))
    validate("window-result", sufficient_window(None))
    validate("window-result", inspect_window(None, box))
    result = sufficient_window(comparison, diagnostics=True)
    assert result["status"] == "certified"
    validate("window-result", result)
    validate("window-result", inspect_window(comparison, result["window"]))
    adverse = inspect_window(comparison, result["window"], tolerance=255)
    assert adverse["status"] == "counterexample"
    validate("window-result", adverse)
    result["certificate"]["lower_bounds"][0] = 0
    with pytest.raises(ValidationError):
        validate("window", result["certificate"])
    del comparison["probes"]["nominal"]
    with pytest.raises(ValidationError):
        validate("comparison", comparison)


@pytest.mark.parametrize(
    "changes",
    [
        {"source": "invalid!"},
        {"profile": "unknown"},
        {"dpi": 49},
        {"pages": [1, 1]},
        {"adapt": "false"},
        {"claims": "147", "format": "csv"},
        {"claims": [{"text": 147, "box": [0, 0, 20, 10]}]},
        {"claims": [{"text": "147", "box": [1, 2, 3]}]},
        {"claims": [{"text": "1\n2", "box": [1, 2, 3, 4]}]},
        {"claims": {"words": CROP["claims"], "relations": [{"kind": "cell", "ids": ["r3c2"]}]}},
    ],
)
def test_request_rejections(changes):
    request = {**CROP, **changes}
    with pytest.raises(ValidationError):
        validate("request", request)
    with pytest.raises(ValueError):
        _api(request)


def test_runtime_checks_go_beyond_structure():
    request = deepcopy(CROP)
    request["claims"][0]["box"][2] += 1
    validate("request", request)
    with pytest.raises(ValueError, match="outside"):
        _api(request)

    witness = json.loads((ROOT / "examples/relay/witness.json").read_bytes())
    witness["metrics"]["gap"] += 1
    validate("witness", witness)
    with pytest.raises(ValueError, match="metrics"):
        replay(witness)


@pytest.mark.parametrize(
    "name,field,replacement",
    [
        ("witness", "planes", ["AA==", "AA=="]),
        ("forecast", "column", []),
        ("forecast", "masked_page_sha256", "bad digest"),
        ("window", "preference", 0),
        ("window", "lower_bounds", [1] * 20),
    ],
)
def test_invalid_receipts(name, field, replacement):
    record = json.loads((ROOT / f"examples/aberdeen/{name}.json").read_bytes())
    record[field] = replacement
    with pytest.raises(ValidationError):
        validate(name, record)


def test_optional_inspection_binding():
    from inkproof.spotcheck import SpotCheck

    p = Report(_api(CROP))
    survey = SpotCheck.start(p, 0)
    item = survey.draw()
    validate("report", p)
    survey.judge(item["page"], item["id"], "unclear")
    validate("report", p)
    broken = deepcopy(p)
    broken["spotcheck"]["events"][0]["action"] = "resolve"
    with pytest.raises(ValidationError):
        validate("report", broken)
