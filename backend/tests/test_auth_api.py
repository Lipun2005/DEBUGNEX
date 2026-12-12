import pytest
from fastapi.testclient import TestClient

from app import database
from app.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    # Isolate every test from the real project database.
    monkeypatch.setattr(
        database,
        "DB_PATH",
        tmp_path / "auth_test.db",
    )
    monkeypatch.setattr(database, "DATABASE_URL", "")
    monkeypatch.setenv(
        "DEBUGNEX_AUTH_SECRET",
        "test-secret-that-is-at-least-32-characters-long",
    )

    with TestClient(app) as test_client:
        yield test_client


def register(client, email="one@example.test"):
    return client.post(
        "/api/auth/register",
        json={
            "name": "Test User",
            "email": email,
            "password": "StrongPass123!",
        },
    )


def test_registration_and_account_verification(client):
    response = register(client)

    assert response.status_code == 200
    data = response.json()
    assert data["user"]["email"] == "one@example.test"
    assert data["access_token"]

    verified = client.get(
        "/api/auth/me",
        headers={
            "Authorization": f"Bearer {data['access_token']}"
        },
    )

    assert verified.status_code == 200
    assert verified.json()["email"] == "one@example.test"


def test_duplicate_registration_rejected(client):
    assert register(client).status_code == 200
    response = register(client)

    assert response.status_code == 409


def test_login_with_correct_credentials(client):
    register(client)

    response = client.post(
        "/api/auth/login",
        json={
            "email": "ONE@example.test",
            "password": "StrongPass123!",
        },
    )

    assert response.status_code == 200
    assert response.json()["access_token"]


def test_login_with_wrong_password_rejected(client):
    register(client)

    response = client.post(
        "/api/auth/login",
        json={
            "email": "one@example.test",
            "password": "WrongPass123!",
        },
    )

    assert response.status_code == 401


def test_protected_endpoint_rejects_missing_token(client):
    response = client.get("/api/auth/me")

    assert response.status_code == 401


def test_protected_endpoint_rejects_invalid_token(client):
    response = client.get(
        "/api/auth/me",
        headers={"Authorization": "Bearer invalid.token"},
    )

    assert response.status_code == 401


def test_users_cannot_see_each_others_conversations(client):
    first = register(client, "one@example.test").json()
    second = register(client, "two@example.test").json()

    first_headers = {
        "Authorization": f"Bearer {first['access_token']}"
    }
    second_headers = {
        "Authorization": f"Bearer {second['access_token']}"
    }

    created = client.post(
        "/api/conversations",
        headers=first_headers,
    )
    assert created.status_code == 200

    first_list = client.get(
        "/api/conversations",
        headers=first_headers,
    )
    second_list = client.get(
        "/api/conversations",
        headers=second_headers,
    )

    assert len(first_list.json()) == 1
    assert len(second_list.json()) == 0
