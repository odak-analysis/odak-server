"""Validate edge payloads against the aggregate data format v1."""

import json
from functools import cache
from pathlib import Path

from django.conf import settings
from jsonschema import Draft202012Validator
from jsonschema.exceptions import best_match

SCHEMA_PATH = Path(settings.BASE_DIR) / "schemas" / "aggregate-v1.schema.json"


# Largest value a count column holds (PostgreSQL integer).
MAX_COUNT = 2_147_483_647


class PayloadError(Exception):
    """The payload breaks the format; the message says why."""


@cache
def validator():
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    return Draft202012Validator(
        schema, format_checker=Draft202012Validator.FORMAT_CHECKER
    )


def schema_error(payload):
    """Return a readable reason when the payload breaks the schema, else None."""
    error = best_match(validator().iter_errors(payload))
    if error is None:
        return None
    # A record matches neither the entry nor the aisle shape: report the error
    # of the shape it was meant to have (an aisle record has `aisle_id`).
    while error.validator == "oneOf" and error.context:
        branch = 1 if isinstance(error.instance, dict) and "aisle_id" in error.instance else 0
        errors = [e for e in error.context if e.relative_schema_path[0] == branch]
        if not errors:
            break
        error = best_match(errors)
    location = "/".join(str(part) for part in error.absolute_path) or "payload"
    return f"{location}: {error.message}"


def split_records(payload):
    """Split records into entry and aisle records; reject a repeated key."""
    entries, aisles = [], []
    seen = set()
    for index, record in enumerate(payload["records"]):
        if "aisle_id" in record:
            key = ("aisle", record["date"], record["hour"], record["aisle_id"])
            aisles.append(record)
        else:
            key = ("entry", record["date"], record["hour"])
            entries.append(record)
        for field in ("entry_count", "visit_count"):
            if record.get(field, 0) > MAX_COUNT:
                raise PayloadError(f"records/{index}/{field}: is too large.")
        if key in seen:
            raise PayloadError(f"records/{index}: repeats the key of an earlier record.")
        seen.add(key)
    return entries, aisles
