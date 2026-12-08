import datetime

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from aggregates.models import HourlyAisleVisit, HourlyEntry
from stores.models import Aisle, Store, StoreMembership

pytestmark = pytest.mark.django_db

DAY = datetime.date(2026, 12, 5)


@pytest.fixture
def stores():
    linked = Store.objects.create(code="store-01", name="Linked Store", time_zone="Europe/Istanbul")
    second = Store.objects.create(code="store-03", name="Second Store", time_zone="UTC")
    other = Store.objects.create(code="store-02", name="Other Store")
    return linked, second, other


@pytest.fixture
def user(stores):
    user = get_user_model().objects.create_user("manager", password="unused")
    StoreMembership.objects.create(user=user, store=stores[0])
    StoreMembership.objects.create(user=user, store=stores[1])
    return user


@pytest.fixture
def signed_in(client, user):
    client.force_login(user)
    return client


@pytest.fixture
def data(stores):
    store = stores[0]
    dairy = Aisle.objects.create(store=store, code="aisle-01", name="Dairy")
    bakery = Aisle.objects.create(store=store, code="aisle-02", name="Bakery")
    Aisle.objects.create(store=store, code="aisle-03", name="Drinks")
    HourlyEntry.objects.create(store=store, date=DAY, hour=9, entry_count=0)
    HourlyEntry.objects.create(store=store, date=DAY, hour=10, entry_count=15)
    HourlyEntry.objects.create(store=store, date=DAY, hour=11, entry_count=7)
    HourlyEntry.objects.create(store=store, date=DAY + datetime.timedelta(days=1), hour=10, entry_count=99)
    HourlyAisleVisit.objects.create(aisle=dairy, date=DAY, hour=10, visit_count=4, total_dwell_seconds=135.5)
    HourlyAisleVisit.objects.create(aisle=dairy, date=DAY, hour=11, visit_count=2, total_dwell_seconds=60)
    HourlyAisleVisit.objects.create(aisle=bakery, date=DAY, hour=10, visit_count=0, total_dwell_seconds=0)
    # Another store's data must never leak into the overview.
    other_aisle = Aisle.objects.create(store=stores[2], code="aisle-01", name="Other")
    HourlyEntry.objects.create(store=stores[2], date=DAY, hour=10, entry_count=500)
    HourlyAisleVisit.objects.create(aisle=other_aisle, date=DAY, hour=10, visit_count=50, total_dwell_seconds=5000)


def overview(client, store="store-01", date=DAY.isoformat()):
    url = f"/api/stores/{store}/overview"
    return client.get(url, {"date": date} if date else {})


# Store list


def test_store_list_shows_only_linked_stores(signed_in):
    response = signed_in.get("/api/stores")

    assert response.status_code == 200
    assert response.json() == {
        "stores": [
            {"code": "store-01", "name": "Linked Store", "time_zone": "Europe/Istanbul"},
            {"code": "store-03", "name": "Second Store", "time_zone": "UTC"},
        ]
    }


def test_store_list_without_session_is_401(client, stores):
    assert client.get("/api/stores").status_code == 401


def test_store_list_without_links_is_empty(client, stores):
    client.force_login(get_user_model().objects.create_user("new", password="unused"))
    assert client.get("/api/stores").json() == {"stores": []}


# Store overview


def test_overview_values(signed_in, data):
    response = overview(signed_in)

    assert response.status_code == 200
    body = response.json()
    assert body["store"] == {"code": "store-01", "name": "Linked Store", "time_zone": "Europe/Istanbul"}
    assert body["date"] == "2026-12-05"
    assert body["total_entries"] == 22
    assert len(body["entries_by_hour"]) == 24
    hours = {row["hour"]: row["entry_count"] for row in body["entries_by_hour"]}
    assert (hours[9], hours[10], hours[11]) == (0, 15, 7)
    assert hours[8] is None  # Not measured.
    assert body["aisles"] == [
        {"code": "aisle-01", "name": "Dairy", "visits": 6, "average_dwell_seconds": 32.6},
        {"code": "aisle-02", "name": "Bakery", "visits": 0, "average_dwell_seconds": None},
        {"code": "aisle-03", "name": "Drinks", "visits": 0, "average_dwell_seconds": None},
    ]


def test_overview_for_a_day_without_data(signed_in, data):
    body = overview(signed_in, date="2026-11-01").json()

    assert body["total_entries"] == 0
    assert all(row["entry_count"] is None for row in body["entries_by_hour"])
    assert [aisle["visits"] for aisle in body["aisles"]] == [0, 0, 0]
    assert all(aisle["average_dwell_seconds"] is None for aisle in body["aisles"])


def test_overview_defaults_to_today_in_the_store_time_zone(signed_in, stores, monkeypatch):
    # 22:30 UTC on 5 December is already 6 December in Istanbul (UTC+3).
    now = datetime.datetime(2026, 12, 5, 22, 30, tzinfo=datetime.UTC)
    monkeypatch.setattr(timezone, "now", lambda: now)

    assert overview(signed_in, date=None).json()["date"] == "2026-12-06"
    assert overview(signed_in, store="store-03", date=None).json()["date"] == "2026-12-05"


@pytest.mark.parametrize("date", ["05-12-2026", "2026-02-30", "20261205", "today"])
def test_overview_with_an_invalid_date_is_400(signed_in, stores, date):
    assert overview(signed_in, date=date).status_code == 400


def test_overview_without_session_is_401(client, data):
    response = overview(client)

    assert response.status_code == 401
    assert "Linked Store" not in response.content.decode()


def test_overview_of_unlinked_store_is_403_without_data(signed_in, data):
    response = overview(signed_in, store="store-02")

    assert response.status_code == 403
    body = response.content.decode()
    assert "Other Store" not in body
    assert "500" not in body


def test_overview_of_missing_store_is_403(signed_in, data):
    assert overview(signed_in, store="store-99").status_code == 403


# Caching and methods


@pytest.mark.parametrize("url", ["/api/stores", "/api/stores/store-01/overview"])
def test_store_data_is_not_cached(signed_in, data, url):
    response = signed_in.get(url)

    assert response.status_code == 200
    assert "no-store" in response["Cache-Control"]
    assert "private" in response["Cache-Control"]


def test_refused_answers_are_not_cached_either(client, signed_in, data):
    assert "no-store" in overview(signed_in, store="store-02")["Cache-Control"]


@pytest.mark.parametrize("url", ["/api/stores", "/api/stores/store-01/overview"])
def test_post_is_not_allowed_and_answers_json(signed_in, data, url):
    response = signed_in.post(url)

    assert response.status_code == 405
    assert response["Allow"] == "GET"
    assert response.json()["detail"]


# Admin


@pytest.fixture
def admin_client(client):
    admin = get_user_model().objects.create_superuser("admin", password="unused")
    client.force_login(admin)
    return client


@pytest.mark.parametrize("model", ["hourlyentry", "hourlyaislevisit"])
def test_edge_data_is_read_only_in_the_admin(admin_client, data, model):
    assert admin_client.get(f"/admin/aggregates/{model}/").status_code == 200
    assert admin_client.get(f"/admin/aggregates/{model}/add/").status_code == 403


def test_edge_data_cannot_be_edited_in_the_admin(admin_client, data):
    entry = HourlyEntry.objects.get(store__code="store-01", date=DAY, hour=10)

    admin_client.post(
        f"/admin/aggregates/hourlyentry/{entry.pk}/change/",
        {"store": entry.store_id, "date": DAY.isoformat(), "hour": 10, "entry_count": 999},
    )

    entry.refresh_from_db()
    assert entry.entry_count == 15
