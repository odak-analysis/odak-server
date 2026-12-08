import pytest
from django.contrib.auth import get_user_model
from django.http import JsonResponse
from django.urls import path

from stores.access import store_access_required
from stores.models import Store, StoreMembership


@store_access_required
def store_data_view(request, store):
    return JsonResponse({"store": store.code, "name": store.name})


# The data endpoints arrive in ODK-55; this test-only route applies the same rule.
urlpatterns = [path("stores/<slug:store_code>/data", store_data_view)]

pytestmark = [pytest.mark.django_db, pytest.mark.urls(__name__)]


@pytest.fixture
def stores():
    linked = Store.objects.create(code="store-01", name="Linked Store")
    other = Store.objects.create(code="store-02", name="Other Store")
    return linked, other


@pytest.fixture
def signed_in_client(client, stores):
    user = get_user_model().objects.create_user("manager", password="unused")
    StoreMembership.objects.create(user=user, store=stores[0])
    client.force_login(user)
    return client


def test_no_session_is_401(client, stores):
    response = client.get("/stores/store-01/data")
    assert response.status_code == 401
    assert "Linked Store" not in response.content.decode()


def test_linked_store_is_200(signed_in_client):
    response = signed_in_client.get("/stores/store-01/data")
    assert response.status_code == 200
    assert response.json() == {"store": "store-01", "name": "Linked Store"}


def test_unlinked_store_is_403_without_store_data(signed_in_client):
    response = signed_in_client.get("/stores/store-02/data")
    assert response.status_code == 403
    body = response.content.decode()
    assert "store-02" not in body
    assert "Other Store" not in body


def test_missing_store_is_403_with_the_same_body(signed_in_client):
    missing = signed_in_client.get("/stores/store-99/data")
    unlinked = signed_in_client.get("/stores/store-02/data")
    assert missing.status_code == 403
    assert missing.json() == unlinked.json()


def test_superuser_without_link_is_also_403(client, stores):
    admin = get_user_model().objects.create_superuser("admin", password="unused")
    client.force_login(admin)
    assert client.get("/stores/store-01/data").status_code == 403
