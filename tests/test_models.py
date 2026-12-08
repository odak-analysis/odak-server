import hashlib

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError

from stores.models import Aisle, Store, StoreMembership

pytestmark = pytest.mark.django_db


@pytest.fixture
def store():
    return Store.objects.create(code="store-01", name="Store", time_zone="Europe/Istanbul")


def test_edge_token_is_stored_only_as_a_hash(store):
    token = store.generate_edge_token()
    store.refresh_from_db()

    assert token not in store.edge_token_hash
    assert store.edge_token_hash == hashlib.sha256(token.encode()).hexdigest()
    assert store.edge_token_created_at is not None
    stored_values = Store.objects.filter(pk=store.pk).values().get()
    assert token not in str(stored_values)


def test_edge_token_check(store):
    assert not store.check_edge_token("anything")

    token = store.generate_edge_token()
    assert store.check_edge_token(token)
    assert not store.check_edge_token(token + "x")
    assert not store.check_edge_token("")


def test_new_edge_token_replaces_the_old_one(store):
    old = store.generate_edge_token()
    new = store.generate_edge_token()
    assert old != new
    assert not store.check_edge_token(old)
    assert store.check_edge_token(new)


def test_unknown_time_zone_is_rejected():
    store = Store(code="store-02", name="Store", time_zone="Mars/Olympus")
    with pytest.raises(ValidationError):
        store.full_clean()


def test_aisle_code_is_unique_per_store(store):
    other = Store.objects.create(code="store-02", name="Other")
    Aisle.objects.create(store=store, code="aisle-01", name="Dairy")
    Aisle.objects.create(store=other, code="aisle-01", name="Dairy")
    with pytest.raises(IntegrityError):
        Aisle.objects.create(store=store, code="aisle-01", name="Bakery")


def test_store_membership_is_unique(store):
    user = get_user_model().objects.create_user("manager")
    StoreMembership.objects.create(user=user, store=store)
    with pytest.raises(IntegrityError):
        StoreMembership.objects.create(user=user, store=store)
