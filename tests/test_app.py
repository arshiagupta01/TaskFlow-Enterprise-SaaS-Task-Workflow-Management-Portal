import os
import tempfile

import pytest

from app import create_app


@pytest.fixture
def client(tmp_path):
    app = create_app({
        "TESTING": True,
        "DATABASE": str(tmp_path / "test.db"),
        "UPLOAD_FOLDER": str(tmp_path / "uploads"),
        "WTF_CSRF_ENABLED": False,
        "SECRET_KEY": "test-secret",
    })
    with app.test_client() as client:
        yield client


def register(client, name="Ada Admin", email="ada@example.com"):
    csrf = client.get("/auth/csrf").get_json()["csrfToken"]
    return client.post(
        "/auth/register",
        json={"name": name, "email": email, "password": "a-secure-password"},
        headers={"X-CSRF-Token": csrf},
    )


def test_registration_and_first_user_is_admin(client):
    response = register(client)
    assert response.status_code == 201
    assert response.get_json()["user"]["role"] == "admin"


def test_task_crud_and_activity(client):
    register(client)
    csrf = client.get("/auth/csrf").get_json()["csrfToken"]
    headers = {"X-CSRF-Token": csrf}
    created = client.post(
        "/api/tasks",
        json={"title": "Ship MVP", "status": "Backlog", "priority": "High"},
        headers=headers,
    )
    assert created.status_code == 201
    task_id = created.get_json()["id"]

    updated = client.patch(
        f"/api/tasks/{task_id}",
        json={"status": "In Progress"},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.get_json()["status"] == "In Progress"

    activity = client.get(f"/api/tasks/{task_id}/activity")
    assert activity.status_code == 200
    assert any(item["field"] == "status" for item in activity.get_json())
