import pytest

from tests.conftest import auth


def register(client, email="new@example.com", password="password123"):
    return client.post(
        "/auth/register", json={"email": email, "password": password}
    )


def login(client, email="new@example.com", password="password123"):
    return client.post(
        "/auth/login", data={"username": email, "password": password}
    )


def test_register_login_me(client):
    response = register(client)
    assert response.status_code == 201
    assert response.json()["role"] == "user"

    token = login(client).json()["access_token"]
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "new@example.com"


def test_duplicate_email_is_case_insensitive(client):
    register(client, "Mixed@Example.com")
    assert register(client, "mixed@example.com").status_code == 409
    assert login(client, "MIXED@example.com").status_code == 200


def test_short_password_is_rejected(client):
    assert register(client, password="short").status_code == 422


def test_wrong_password_returns_401(client):
    register(client)
    assert login(client, password="wrong-password").status_code == 401


def test_sixth_attempt_after_five_failures_gets_429(client):
    register(client)
    for _ in range(5):
        assert login(client, password="wrong-password").status_code == 401
    blocked = login(client)  # even the correct password is blocked now
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) > 0


def test_missing_or_bad_token_returns_401(client):
    assert client.get("/auth/me").status_code == 401
    bad = {"Authorization": "Bearer nonsense"}
    assert client.get("/auth/me", headers=bad).status_code == 401


@pytest.mark.parametrize(
    ("method", "url"),
    [
        ("get", "/admin/review-queue"),
        ("get", "/admin/stats"),
        ("post", "/admin/users/1/role"),
        ("patch", "/admin/tasks/1"),
        ("post", "/admin/tasks/1/approve"),
        ("post", "/admin/tasks/1/reject"),
        ("post", "/positions"),
        ("patch", "/positions/1"),
        ("delete", "/positions/1"),
    ],
)
def test_regular_user_gets_403_on_admin_routes(client, user, method, url):
    response = client.request(method, url, headers=auth(user), json={})
    assert response.status_code == 403


def test_admin_routes_require_authentication(client):
    assert client.get("/admin/review-queue").status_code == 401
