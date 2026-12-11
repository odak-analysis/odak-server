"""The endpoint the edge computer sends aggregates to.

The edge signs in with its store's edge token in the `Authorization: Bearer`
header, not with a session, so the endpoint does not use CSRF.
"""

import datetime
import json

from django.db import transaction
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

from stores.models import Store, hash_edge_token

from .api import allow_methods
from .models import HourlyAisleVisit, HourlyEntry
from .validation import PayloadError, schema_error, split_records

WRONG_TOKEN = {"detail": "Send a valid edge token in the Authorization header."}
OTHER_STORE = {"detail": "The edge token does not belong to this store."}


def bad_request(reason):
    return JsonResponse({"detail": reason}, status=400)


def reject_constant(name):
    """Refuse NaN and Infinity, which JSON does not allow."""
    raise ValueError(name)


def store_for_token(request):
    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    token = token.strip()
    if scheme.lower() != "bearer" or not token:
        return None
    store = Store.objects.filter(edge_token_hash=hash_edge_token(token)).first()
    # Compare once more in constant time.
    if store is None or not store.check_edge_token(token):
        return None
    return store


@csrf_exempt
@allow_methods("POST")
def receive_aggregates(request):
    store = store_for_token(request)
    if store is None:
        return JsonResponse(WRONG_TOKEN, status=401)

    try:
        payload = json.loads(request.body, parse_constant=reject_constant)
    except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
        return bad_request("The body is not valid JSON.")

    reason = schema_error(payload)
    if reason is not None:
        return bad_request(reason)

    if payload["store_id"] != store.code:
        return JsonResponse(OTHER_STORE, status=403)

    try:
        entries, aisle_records = split_records(payload)
    except PayloadError as error:
        return bad_request(str(error))

    aisles = {aisle.code: aisle for aisle in store.aisles.all()}
    unknown = sorted({r["aisle_id"] for r in aisle_records} - aisles.keys())
    if unknown:
        return bad_request(f"Unknown aisle code for this store: {', '.join(unknown)}.")

    save(store, entries, aisle_records, aisles)
    return JsonResponse(
        {"stored": {"entries": len(entries), "aisles": len(aisle_records)}}
    )


@transaction.atomic
def save(store, entries, aisle_records, aisles):
    """Insert the records; a repeated key replaces the stored values."""
    HourlyEntry.objects.bulk_create(
        [
            HourlyEntry(
                store=store,
                date=datetime.date.fromisoformat(r["date"]),
                hour=r["hour"],
                entry_count=r["entry_count"],
            )
            for r in entries
        ],
        update_conflicts=True,
        unique_fields=["store", "date", "hour"],
        update_fields=["entry_count", "updated_at"],
    )
    HourlyAisleVisit.objects.bulk_create(
        [
            HourlyAisleVisit(
                aisle=aisles[r["aisle_id"]],
                date=datetime.date.fromisoformat(r["date"]),
                hour=r["hour"],
                visit_count=r["visit_count"],
                total_dwell_seconds=r["total_dwell_seconds"],
            )
            for r in aisle_records
        ],
        update_conflicts=True,
        unique_fields=["aisle", "date", "hour"],
        update_fields=["visit_count", "total_dwell_seconds", "updated_at"],
    )
