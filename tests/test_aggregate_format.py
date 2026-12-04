import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, ValidationError


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def validator():
    schema = json.loads(
        (ROOT / "schemas" / "aggregate-v1.schema.json").read_text(encoding="utf-8")
    )
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(
        schema, format_checker=Draft202012Validator.FORMAT_CHECKER
    )


@pytest.fixture
def payload():
    reference = (ROOT / "docs" / "aggregate-format.md").read_text(encoding="utf-8")
    example = reference.split("```json\n", 1)[1].split("```", 1)[0]
    return json.loads(example)


def test_reference_example(validator, payload):
    validator.validate(payload)


@pytest.mark.parametrize(
    ("record_index", "field", "value"),
    [
        pytest.param(None, "extra", 1, id="extra-payload-field"),
        pytest.param(0, "extra", 1, id="extra-entry-field"),
        pytest.param(1, "extra", 1, id="extra-aisle-field"),
        pytest.param(0, "track_id", 12, id="track-number"),
        pytest.param(1, "coordinates", [10, 20], id="coordinates"),
        pytest.param(0, "entry_count", -1, id="negative-count"),
        pytest.param(0, "entry_count", 1.5, id="fractional-count"),
        pytest.param(1, "visit_count", "4", id="non-numeric-count"),
        pytest.param(1, "total_dwell_seconds", -0.5, id="negative-dwell"),
        pytest.param(1, "total_dwell_seconds", "135", id="non-numeric-dwell"),
        pytest.param(0, "hour", 24, id="hour-24"),
        pytest.param(None, "version", 2, id="unknown-version"),
        pytest.param(None, "version", "1", id="string-version"),
        pytest.param(0, "date", "2026-02-30", id="invalid-date"),
        pytest.param(None, "sent_at", "2026-12-01T11:05:00", id="missing-offset"),
        pytest.param(None, "store_id", "", id="empty-store-code"),
        pytest.param(1, "aisle_id", "", id="empty-aisle-code"),
    ],
)
def test_invalid_payload(validator, payload, record_index, field, value):
    target = payload if record_index is None else payload["records"][record_index]
    target[field] = value

    with pytest.raises(ValidationError):
        validator.validate(payload)


def test_missing_version(validator, payload):
    del payload["version"]

    with pytest.raises(ValidationError):
        validator.validate(payload)


def test_dwell_without_visits_rejected(validator, payload):
    payload["records"][1]["visit_count"] = 0

    with pytest.raises(ValidationError):
        validator.validate(payload)


def test_aisle_without_visits_accepted(validator, payload):
    payload["records"][1]["visit_count"] = 0
    payload["records"][1]["total_dwell_seconds"] = 0

    validator.validate(payload)
