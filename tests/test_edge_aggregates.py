import copy
import json

import pytest
from django.test import Client

from aggregates.models import HourlyAisleVisit, HourlyEntry
from stores.models import Aisle, Store

pytestmark = pytest.mark.django_db

URL = "/api/edge/aggregates"

PAYLOAD = {
    "version": 1,
    "store_id": "store-01",
    "sent_at": "2026-12-01T11:05:00+03:00",
    "records": [
        {"date": "2026-12-01", "hour": 10, "entry_count": 15},
        {"date": "2026-12-01", "hour": 11, "entry_count": 0},
        {
            "date": "2026-12-01",
            "hour": 10,
            "aisle_id": "aisle-02",
            "visit_count": 4,
            "total_dwell_seconds": 135.5,
        },
    ],
}


@pytest.fixture
def store():
    store = Store.objects.create(code="store-01", name="Store One")
    Aisle.objects.create(store=store, code="aisle-01", name="Dairy")
    Aisle.objects.create(store=store, code="aisle-02", name="Bakery")
    return store


@pytest.fixture
def token(store):
    return store.generate_edge_token()


@pytest.fixture
def edge():
    # Enforce CSRF like a browser would: the edge must not need a CSRF token.
    return Client(enforce_csrf_checks=True)


def send(edge, payload, token=None, raw=None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    body = raw if raw is not None else json.dumps(payload)
    return edge.post(URL, body, content_type="application/json", headers=headers)


def payload(**changes):
    data = copy.deepcopy(PAYLOAD)
    data.update(changes)
    return data


def stored():
    entries = sorted(HourlyEntry.objects.values_list("store__code", "date", "hour", "entry_count"))
    visits = sorted(
        HourlyAisleVisit.objects.values_list(
            "aisle__code", "date", "hour", "visit_count", "total_dwell_seconds"
        )
    )
    return entries, visits


def test_valid_payload_is_stored(edge, store, token):
    response = send(edge, PAYLOAD, token)

    assert response.status_code == 200
    assert response.json() == {"stored": {"entries": 2, "aisles": 1}}
    entries, visits = stored()
    assert [(code, hour, count) for code, _, hour, count in entries] == [
        ("store-01", 10, 15),
        ("store-01", 11, 0),
    ]
    assert [(code, hour, n, dwell) for code, _, hour, n, dwell in visits] == [
        ("aisle-02", 10, 4, 135.5)
    ]


def test_repeated_payload_leaves_totals_unchanged(edge, store, token):
    send(edge, PAYLOAD, token)
    first = stored()

    response = send(edge, PAYLOAD, token)

    assert response.status_code == 200
    assert stored() == first
    assert HourlyEntry.objects.count() == 2
    assert HourlyAisleVisit.objects.count() == 1


def test_newer_running_total_replaces_the_stored_value(edge, store, token):
    send(edge, PAYLOAD, token)
    newer = payload()
    newer["records"][0]["entry_count"] = 18
    newer["records"][2].update(visit_count=5, total_dwell_seconds=170.0)

    send(edge, newer, token)

    assert HourlyEntry.objects.get(hour=10).entry_count == 18
    visit = HourlyAisleVisit.objects.get()
    assert (visit.visit_count, visit.total_dwell_seconds) == (5, 170.0)


@pytest.mark.parametrize(
    "headers",
    [
        pytest.param({}, id="no-header"),
        pytest.param({"Authorization": "Bearer wrong-token"}, id="wrong-token"),
        pytest.param({"Authorization": "Bearer "}, id="empty-token"),
        pytest.param({"Authorization": "Basic abc"}, id="other-scheme"),
    ],
)
def test_wrong_token_is_401(edge, store, token, headers):
    response = edge.post(URL, json.dumps(PAYLOAD), content_type="application/json", headers=headers)

    assert response.status_code == 401
    assert stored() == ([], [])


def test_store_without_token_rejects_any_token(edge, store):
    assert send(edge, PAYLOAD, "anything").status_code == 401


def test_payload_for_another_store_is_403(edge, store, token):
    Store.objects.create(code="store-02", name="Store Two")

    response = send(edge, payload(store_id="store-02"), token)

    assert response.status_code == 403
    assert stored() == ([], [])


def test_token_of_another_store_is_403(edge, store):
    other = Store.objects.create(code="store-02", name="Store Two")
    other_token = other.generate_edge_token()

    assert send(edge, PAYLOAD, other_token).status_code == 403


def test_unknown_aisle_is_400_and_saves_nothing(edge, store, token):
    data = payload()
    data["records"][2]["aisle_id"] = "aisle-99"

    response = send(edge, data, token)

    assert response.status_code == 400
    assert "aisle-99" in response.json()["detail"]
    assert stored() == ([], [])


def test_aisle_of_another_store_is_unknown(edge, store, token):
    other = Store.objects.create(code="store-02", name="Store Two")
    Aisle.objects.create(store=other, code="aisle-07", name="Other aisle")
    data = payload()
    data["records"][2]["aisle_id"] = "aisle-07"

    assert send(edge, data, token).status_code == 400
    assert stored() == ([], [])


def invalid(change):
    data = payload()
    change(data)
    return data


@pytest.mark.parametrize(
    "data",
    [
        pytest.param(invalid(lambda d: d["records"][0].update(hour=24)), id="hour-24"),
        pytest.param(invalid(lambda d: d["records"][0].update(entry_count=-1)), id="negative-count"),
        pytest.param(invalid(lambda d: d["records"][0].update(track_id=7)), id="extra-field"),
        pytest.param(invalid(lambda d: d.update(version=2)), id="unknown-version"),
        pytest.param(invalid(lambda d: d.pop("sent_at")), id="missing-field"),
        pytest.param(invalid(lambda d: d["records"][1].update(date="2026-02-30")), id="invalid-date"),
        pytest.param(
            invalid(lambda d: d["records"].append(dict(d["records"][0]))), id="repeated-key"
        ),
        pytest.param(
            invalid(lambda d: d["records"][0].update(entry_count=2**31)), id="count-too-large"
        ),
        pytest.param([1, 2], id="not-an-object"),
    ],
)
def test_invalid_payload_is_400_and_saves_nothing(edge, store, token, data):
    response = send(edge, data, token)

    assert response.status_code == 400
    assert response.json()["detail"]
    assert stored() == ([], [])


@pytest.mark.parametrize(
    "raw",
    [
        pytest.param("{not json", id="broken-json"),
        pytest.param(
            json.dumps(PAYLOAD).replace("135.5", "NaN"), id="nan"
        ),
    ],
)
def test_body_that_is_not_json_is_400(edge, store, token, raw):
    response = send(edge, None, token, raw=raw)

    assert response.status_code == 400
    assert stored() == ([], [])


def test_invalid_payload_names_the_reason(edge, store, token):
    data = payload()
    data["records"][0]["hour"] = 24

    detail = send(edge, data, token).json()["detail"]

    assert detail.startswith("records/0")
    assert "23" in detail


def test_get_is_not_allowed_and_answers_json(edge, store, token):
    response = edge.get(URL, headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 405
    assert response["Allow"] == "POST"
    assert response.json()["detail"]


def test_token_is_never_echoed(edge, store, token):
    data = payload(store_id="store-02")
    for response in (send(edge, data, token), send(edge, {"bad": 1}, token)):
        assert token not in response.content.decode()
