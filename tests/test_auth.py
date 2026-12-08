import pytest
from django.contrib.auth import get_user_model
from django.test import Client

pytestmark = pytest.mark.django_db

PASSWORD = "test-pass-8431"


@pytest.fixture
def user():
    return get_user_model().objects.create_user("manager", password=PASSWORD)


@pytest.fixture
def csrf_client():
    """A client that enforces CSRF like a browser, with the token cookie set."""
    client = Client(enforce_csrf_checks=True)
    client.get("/api/auth/session")
    return client


def post_json(client, url, data=None):
    token = client.cookies["csrftoken"].value
    return client.post(
        url, data or {}, content_type="application/json", headers={"X-CSRFToken": token}
    )


def test_session_without_sign_in_is_401_and_sets_csrf_cookie():
    client = Client()
    response = client.get("/api/auth/session")
    assert response.status_code == 401
    assert "csrftoken" in response.cookies


def test_sign_in_with_correct_credentials(csrf_client, user):
    response = post_json(
        csrf_client, "/api/auth/login", {"username": "manager", "password": PASSWORD}
    )
    assert response.status_code == 200
    assert response.json() == {"user": {"username": "manager"}}

    session = csrf_client.get("/api/auth/session")
    assert session.status_code == 200
    assert session.json() == {"user": {"username": "manager"}}


def test_sign_in_with_wrong_password(csrf_client, user):
    response = post_json(
        csrf_client, "/api/auth/login", {"username": "manager", "password": "wrong"}
    )
    assert response.status_code == 401
    assert "detail" in response.json()
    assert csrf_client.get("/api/auth/session").status_code == 401


def test_sign_in_with_unknown_user(csrf_client):
    response = post_json(
        csrf_client, "/api/auth/login", {"username": "nobody", "password": PASSWORD}
    )
    assert response.status_code == 401


@pytest.mark.parametrize(
    "body", ["not json", "[]", '{"username": "manager"}', '{"username": 1, "password": 2}']
)
def test_sign_in_with_malformed_body(csrf_client, body):
    token = csrf_client.cookies["csrftoken"].value
    response = csrf_client.post(
        "/api/auth/login", body, content_type="application/json",
        headers={"X-CSRFToken": token},
    )
    assert response.status_code == 400


def test_sign_in_without_csrf_token_is_rejected(user):
    client = Client(enforce_csrf_checks=True)
    response = client.post(
        "/api/auth/login",
        {"username": "manager", "password": PASSWORD},
        content_type="application/json",
    )
    assert response.status_code == 403
    assert response["Content-Type"] == "application/json"
    assert "X-CSRFToken" in response.json()["detail"]
    assert client.get("/api/auth/session").status_code == 401


def test_admin_keeps_the_html_csrf_page():
    client = Client(enforce_csrf_checks=True)
    response = client.post("/admin/login/", {"username": "x", "password": "y"})

    assert response.status_code == 403
    assert response["Content-Type"].startswith("text/html")


def test_sign_out(csrf_client, user):
    post_json(csrf_client, "/api/auth/login", {"username": "manager", "password": PASSWORD})
    assert csrf_client.get("/api/auth/session").status_code == 200

    response = post_json(csrf_client, "/api/auth/logout")
    assert response.status_code == 204
    assert csrf_client.get("/api/auth/session").status_code == 401


def test_session_cookie_is_not_readable_by_javascript(csrf_client, user):
    response = post_json(
        csrf_client, "/api/auth/login", {"username": "manager", "password": PASSWORD}
    )
    assert response.cookies["sessionid"]["httponly"]


def test_auth_endpoints_reject_wrong_methods(client):
    assert client.get("/api/auth/login").status_code == 405
    assert client.get("/api/auth/logout").status_code == 405
    assert client.post("/api/auth/session").status_code == 405
