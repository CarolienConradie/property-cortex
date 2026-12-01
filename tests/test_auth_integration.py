"""Integration tests for auth endpoints (requires DB + TestClient)."""

import pytest
from app.core.auth import hash_password
from app.core.config import settings
from app.infrastructure.db.models.auth import User


@pytest.fixture
def invited(monkeypatch):
    """
    Open registration to the addresses a test uses.

    Registration is invite-only and closed by default, so a test that wants an
    account has to say which address is invited — exactly as an operator would.
    These two tests used to pass because the endpoint accepted anyone; asserting
    the old behaviour would now be asserting the bug.
    """

    def _invite(*emails: str) -> None:
        monkeypatch.setattr(settings, "registration_allowlist", ",".join(emails))

    return _invite


def test_register_user(client, invited):
    invited("newuser@example.com")
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": "newuser@example.com",
            "display_name": "New User",
            "password": "securepassword123",
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert "access_token" in data
    assert "refresh_token" in data
    assert data["token_type"] == "bearer"


def test_register_duplicate_email(client, db_session, invited):
    invited("existing@example.com")
    db_session.add(
        User(
            email="existing@example.com",
            display_name="Existing",
            password_hash=hash_password("test1234"),
        )
    )
    db_session.commit()

    response = client.post(
        "/api/v1/auth/register",
        json={"email": "existing@example.com", "display_name": "Dup", "password": "test12345678"},
    )
    assert response.status_code == 409
    assert "already registered" in response.text


def test_login_success(client, db_session):
    db_session.add(
        User(
            email="login@example.com",
            display_name="Login User",
            password_hash=hash_password("correct-password"),
        )
    )
    db_session.commit()

    response = client.post(
        "/api/v1/auth/login",
        json={"email": "login@example.com", "password": "correct-password"},
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert "refresh_token" in data


def test_login_wrong_password(client, db_session):
    db_session.add(
        User(
            email="wrongpw@example.com",
            display_name="Wrong PW",
            password_hash=hash_password("correct-password"),
        )
    )
    db_session.commit()

    response = client.post(
        "/api/v1/auth/login",
        json={"email": "wrongpw@example.com", "password": "wrong-password"},
    )
    assert response.status_code == 401
    assert "Invalid credentials" in response.text


def test_login_nonexistent_user(client):
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "any-password"},
    )
    assert response.status_code == 401


def test_get_me_authenticated(client, db_session):
    user = User(
        email="me@example.com",
        display_name="Me",
        password_hash=hash_password("test1234"),
    )
    db_session.add(user)
    db_session.commit()

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "me@example.com", "password": "test1234"},
    )
    token = login_resp.json()["access_token"]

    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["email"] == "me@example.com"
    assert data["display_name"] == "Me"
    assert data["is_superuser"] is False


def test_get_me_unauthenticated(client):
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 401


def test_refresh_token(client, db_session):
    user = User(
        email="refresh@example.com",
        display_name="Refresh",
        password_hash=hash_password("test1234"),
    )
    db_session.add(user)
    db_session.commit()

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "refresh@example.com", "password": "test1234"},
    )
    refresh_token = login_resp.json()["refresh_token"]

    response = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert "refresh_token" in data


def test_create_and_list_api_keys(client, db_session):
    user = User(
        email="apikey@example.com",
        display_name="API Key User",
        password_hash=hash_password("test1234"),
    )
    db_session.add(user)
    db_session.commit()

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "apikey@example.com", "password": "test1234"},
    )
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    create_resp = client.post(
        "/api/v1/auth/api-keys",
        json={"name": "Test Key", "scopes": ["properties:read"]},
        headers=headers,
    )
    assert create_resp.status_code == 201
    key_data = create_resp.json()
    assert key_data["name"] == "Test Key"
    assert "raw_key" in key_data
    assert key_data["raw_key"].startswith("pc_")

    list_resp = client.get("/api/v1/auth/api-keys", headers=headers)
    assert list_resp.status_code == 200
    keys = list_resp.json()
    assert len(keys) >= 1
    assert keys[0]["name"] == "Test Key"
    assert "raw_key" not in keys[0]  # raw key only returned on creation


def test_delete_api_key(client, db_session):
    user = User(
        email="deletekey@example.com",
        display_name="Delete Key",
        password_hash=hash_password("test1234"),
    )
    db_session.add(user)
    db_session.commit()

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "deletekey@example.com", "password": "test1234"},
    )
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    create_resp = client.post(
        "/api/v1/auth/api-keys",
        json={"name": "Delete Me"},
        headers=headers,
    )
    key_id = create_resp.json()["id"]

    delete_resp = client.delete(f"/api/v1/auth/api-keys/{key_id}", headers=headers)
    assert delete_resp.status_code == 204


def test_change_password(client, db_session):
    user = User(
        email="changepw@example.com",
        display_name="Change PW",
        password_hash=hash_password("old-password"),
    )
    db_session.add(user)
    db_session.commit()

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "changepw@example.com", "password": "old-password"},
    )
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    resp = client.put(
        "/api/v1/auth/me/password",
        json={"current_password": "old-password", "new_password": "new-secure-password"},
        headers=headers,
    )
    assert resp.status_code == 204

    # Verify can login with new password
    login_resp2 = client.post(
        "/api/v1/auth/login",
        json={"email": "changepw@example.com", "password": "new-secure-password"},
    )
    assert login_resp2.status_code == 200


def test_admin_endpoint_requires_superuser(client, db_session):
    user = User(
        email="regular@example.com",
        display_name="Regular",
        password_hash=hash_password("test1234"),
        is_superuser=False,
    )
    db_session.add(user)
    db_session.commit()

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "regular@example.com", "password": "test1234"},
    )
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    response = client.get("/api/v1/admin/stats", headers=headers)
    assert response.status_code == 403


def test_admin_endpoint_with_superuser(client, db_session):
    user = User(
        email="super@example.com",
        display_name="Super",
        password_hash=hash_password("test1234"),
        is_superuser=True,
    )
    db_session.add(user)
    db_session.commit()

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "super@example.com", "password": "test1234"},
    )
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    response = client.get("/api/v1/admin/stats", headers=headers)
    # Should be accessible (even if stats are 0)
    assert response.status_code == 200
