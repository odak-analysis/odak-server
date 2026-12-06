import pytest
from django.contrib.auth import get_user_model
from django.contrib.messages import get_messages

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


def test_generate_edge_token_action_shows_the_token_once(admin_client):
    store = Store.objects.create(code="store-01", name="Store")

    response = admin_client.post(
        "/admin/stores/store/",
        {"action": "generate_edge_token", "_selected_action": [store.pk]},
        follow=True,
    )

    messages = [str(m) for m in get_messages(response.wsgi_request)]
    assert len(messages) == 1
    token = messages[0].split("store-01: ", 1)[1].split(" ", 1)[0]
    store.refresh_from_db()
    assert store.check_edge_token(token)
    assert token not in store.edge_token_hash

    # The token is not shown again on the store page.
    detail = admin_client.get(f"/admin/stores/store/{store.pk}/change/")
    assert token not in detail.content.decode()
