import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.contrib.messages import get_messages
from django.contrib.sessions.models import Session

from stores.models import Store

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin_client(client):
    admin = get_user_model().objects.create_superuser("admin", password="unused")
    client.force_login(admin)
    return client


@pytest.mark.parametrize(
    "url",
    [
        "/admin/stores/store/",
        "/admin/stores/store/add/",
        "/admin/stores/aisle/",
        "/admin/stores/storemembership/",
        "/admin/auth/user/",
    ],
)
def test_admin_pages_open(admin_client, url):
    assert admin_client.get(url).status_code == 200


def generate_tokens(client, *stores):
    return client.post(
        "/admin/stores/store/",
        {"action": "generate_edge_token", "_selected_action": [s.pk for s in stores]},
    )


def shown_tokens(response):
    page = response.content.decode()
    return [part.split("</code>", 1)[0] for part in page.split("<code>")[1:]]


def test_generate_edge_token_action_shows_the_token_once(admin_client):
    store = Store.objects.create(code="store-01", name="Store")

    response = generate_tokens(admin_client, store)

    assert response.status_code == 200
    [token] = shown_tokens(response)
    store.refresh_from_db()
    assert store.check_edge_token(token)
    assert token not in store.edge_token_hash
    assert "no-store" in response["Cache-Control"]

    # The token is not shown again on the store page.
    detail = admin_client.get(f"/admin/stores/store/{store.pk}/change/")
    assert token not in detail.content.decode()


def test_bulk_rotation_keeps_tokens_out_of_messages_and_sessions(admin_client):
    stores = [Store.objects.create(code=f"store-{i:02d}", name=f"Store {i}") for i in range(30)]

    response = generate_tokens(admin_client, *stores)

    tokens = shown_tokens(response)
    assert len(tokens) == 30
    assert list(get_messages(response.wsgi_request)) == []
    stored_sessions = " ".join(
        session.session_data for session in Session.objects.all()
    ) + " ".join(
        str(session.get_decoded()) for session in Session.objects.all()
    )
    for token in tokens:
        assert token not in stored_sessions
    assert token not in str(response.cookies)


@pytest.fixture
def view_only_client(client):
    staff = get_user_model().objects.create_user("viewer", password="unused", is_staff=True)
    staff.user_permissions.add(Permission.objects.get(codename="view_store"))
    client.force_login(staff)
    return client


def test_view_only_staff_cannot_rotate_tokens(view_only_client):
    store = Store.objects.create(code="store-01", name="Store")

    page = view_only_client.get("/admin/stores/store/")
    assert page.status_code == 200
    assert "generate_edge_token" not in page.content.decode()

    generate_tokens(view_only_client, store)

    store.refresh_from_db()
    assert not store.has_edge_token
