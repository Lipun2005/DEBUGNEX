import io
import zipfile

import app.main as main_module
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

def test_project_analysis_is_saved_to_owner_history_only(
    client,
    monkeypatch,
):
    async def skip_gemini(*args, **kwargs):
        return None

    monkeypatch.setattr(
        main_module,
        "analyze_with_gemini",
        skip_gemini,
    )

    first = register(client, "project-owner@example.test").json()
    second = register(client, "other-user@example.test").json()

    first_headers = {
        "Authorization": f"Bearer {first['access_token']}"
    }
    second_headers = {
        "Authorization": f"Bearer {second['access_token']}"
    }

    archive_buffer = io.BytesIO()

    with zipfile.ZipFile(archive_buffer, "w") as archive:
        archive.writestr(
            "main.py",
            "def calculate_total(items)\n"
            "    return sum(items)\n",
        )

    response = client.post(
        "/api/analyze-project",
        headers=first_headers,
        files={
            "file": (
                "sample-project.zip",
                archive_buffer.getvalue(),
                "application/zip",
            )
        },
    )

    assert response.status_code == 200

    result = response.json()

    assert result["findings_count"] >= 1
    assert len(result["saved_analysis_ids"]) == result["findings_count"]

    first_history = client.get(
        "/api/history",
        headers=first_headers,
    )
    second_history = client.get(
        "/api/history",
        headers=second_headers,
    )

    assert first_history.status_code == 200
    assert second_history.status_code == 200

    first_items = first_history.json()["items"]
    second_items = second_history.json()["items"]

    saved_ids = {str(value) for value in result["saved_analysis_ids"]}
    history_ids = {str(item["id"]) for item in first_items}

    assert saved_ids.issubset(history_ids)
    assert all(
        item["project_name"] != "sample-project.zip"
        for item in second_items
    )


def test_password_reset_email_otp_changes_password_and_is_single_use(
    client,
    monkeypatch,
):
    registered = register(client).json()
    sent = {}

    def capture_email(email, otp):
        sent["email"] = email
        sent["otp"] = otp

    monkeypatch.setenv("SMTP_USERNAME", "debugnex@example.test")
    monkeypatch.setenv("SMTP_PASSWORD", "test-smtp-password")
    monkeypatch.setattr(main_module, "send_password_reset_otp", capture_email)

    requested = client.post(
        "/api/auth/forgot-password",
        json={"email": "ONE@example.test"},
    )

    assert requested.status_code == 200
    assert sent["email"] == "one@example.test"
    assert len(sent["otp"]) == 6

    stored = database.get_password_reset_otp("one@example.test")
    assert stored is not None
    assert stored["otp_hash"] != sent["otp"]

    reset = client.post(
        "/api/auth/reset-password",
        json={
            "email": "one@example.test",
            "otp": sent["otp"],
            "new_password": "NewStrongPass456!",
        },
    )
    assert reset.status_code == 200

    old_login = client.post(
        "/api/auth/login",
        json={"email": "one@example.test", "password": "StrongPass123!"},
    )
    new_login = client.post(
        "/api/auth/login",
        json={"email": "one@example.test", "password": "NewStrongPass456!"},
    )

    assert old_login.status_code == 401
    assert new_login.status_code == 200
    assert database.get_password_reset_otp("one@example.test") is None


def test_password_reset_rejects_incorrect_otp(client, monkeypatch):
    register(client)
    monkeypatch.setenv("SMTP_USERNAME", "debugnex@example.test")
    monkeypatch.setenv("SMTP_PASSWORD", "test-smtp-password")
    sent = {}

    def capture_email(email, otp):
        sent["otp"] = otp

    monkeypatch.setattr(
        main_module,
        "send_password_reset_otp",
        capture_email,
    )

    assert client.post(
        "/api/auth/forgot-password",
        json={"email": "one@example.test"},
    ).status_code == 200

    wrong_otp = "000000" if sent["otp"] != "000000" else "000001"
    response = client.post(
        "/api/auth/reset-password",
        json={
            "email": "one@example.test",
            "otp": wrong_otp,
            "new_password": "NewStrongPass456!",
        },
    )
    assert response.status_code == 400


def test_forgot_password_does_not_reveal_unknown_accounts(client, monkeypatch):
    monkeypatch.setenv("SMTP_USERNAME", "debugnex@example.test")
    monkeypatch.setenv("SMTP_PASSWORD", "test-smtp-password")

    response = client.post(
        "/api/auth/forgot-password",
        json={"email": "unknown@example.test"},
    )

    assert response.status_code == 200
    assert "If an account exists" in response.json()["message"]


def test_test_generation_falls_back_to_rule_engine_when_gemini_unavailable(
    client,
    monkeypatch,
):
    account = register(client).json()
    headers = {"Authorization": f"Bearer {account['access_token']}"}

    async def no_gemini(*args, **kwargs):
        return None

    monkeypatch.setattr(main_module, "generate_tests_with_gemini", no_gemini)

    response = client.post(
        "/api/tests/generate",
        headers=headers,
        json={
            "language": "python",
            "error_type": "TypeError",
            "original_code": "total = '10' + 5",
        },
    )

    assert response.status_code == 200
    assert response.json()["engine"] == "rule-based (Gemini unavailable)"
    assert response.json()["execution_status"] == "not_run"
    assert response.json()["ai_assisted"] is False


def test_test_generation_uses_validated_gemini_suggestions_when_available(
    client,
    monkeypatch,
):
    account = register(client).json()
    headers = {"Authorization": f"Bearer {account['access_token']}"}

    async def gemini_result(*args, **kwargs):
        return {
            "test_cases": [{
                "name": "Reject mixed numeric and text addition",
                "input": "integer 10 plus string '5'",
                "expected": "An explicit conversion is required",
                "purpose": "Protect against the reported TypeError",
            }],
            "test_code": None,
            "engine": "gemini-assisted-test-generation",
            "ai_assisted": True,
            "status": "generated",
            "execution_status": "not_run",
            "message": "AI-assisted test suggestions generated; not executed.",
        }

    monkeypatch.setattr(main_module, "generate_tests_with_gemini", gemini_result)

    response = client.post(
        "/api/tests/generate",
        headers=headers,
        json={
            "language": "python",
            "error_type": "TypeError",
            "original_code": "total = '10' + 5",
        },
    )

    assert response.status_code == 200
    assert response.json()["ai_assisted"] is True
    assert response.json()["engine"] == "gemini-assisted-test-generation"
    assert response.json()["execution_status"] == "not_run"
