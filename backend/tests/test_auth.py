from datetime import datetime, timezone
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.auth import hash_password, verify_password
from backend.db import DuplicateEmailError
from backend.main import app


def test_password_hashing_and_verification():
    hashed = hash_password("StrongPass123!")
    assert hashed != "StrongPass123!"
    assert hashed.startswith("$2b$") or hashed.startswith("$2a$")
    assert verify_password("StrongPass123!", hashed) is True
    assert verify_password("WrongPass123!", hashed) is False


@patch.dict("os.environ", {"JWT_SECRET": "test-secret-key-for-unit-tests"}, clear=False)
def test_register_login_and_me_flow():
    stored_users = {}
    next_id = {"value": 1}

    def fake_get_by_email(email: str):
        return stored_users.get(email.lower())

    def fake_get_by_id(user_id: int):
        for u in stored_users.values():
            if u["id"] == user_id:
                return {k: v for k, v in u.items() if k != "password_hash"}
        return None

    def fake_create_user(email: str, password_hash: str, full_name=None, role="farmer"):
        key = email.lower()
        if key in stored_users:
            raise DuplicateEmailError("Duplicate")
        user_record = {
            "id": next_id["value"],
            "email": key,
            "full_name": full_name,
            "password_hash": password_hash,
            "role": role,
            "is_active": True,
            "created_at": datetime.now(timezone.utc),
        }
        next_id["value"] += 1
        stored_users[key] = user_record
        return {k: v for k, v in user_record.items() if k != "password_hash"}

    with (
        patch("backend.main.init_db"),
        patch("backend.main.get_user_by_email", side_effect=fake_get_by_email),
        patch("backend.main.create_user", side_effect=fake_create_user),
        patch("backend.auth.get_user_by_id", side_effect=fake_get_by_id),
    ):
        with TestClient(app) as client:
            client.app.state.db_ready = True

            reg_resp = client.post(
                "/auth/register",
                json={
                    "email": "farmer@example.com",
                    "password": "Password123!",
                    "full_name": "Test Farmer",
                },
            )
            assert reg_resp.status_code == 201
            reg_body = reg_resp.json()
            assert reg_body["user"]["email"] == "farmer@example.com"
            assert "password_hash" not in reg_body["user"]
            assert reg_body["access_token"]

            dup_resp = client.post(
                "/auth/register",
                json={"email": "farmer@example.com", "password": "Password123!"},
            )
            assert dup_resp.status_code == 409

            login_resp = client.post(
                "/auth/login",
                json={"email": "farmer@example.com", "password": "Password123!"},
            )
            assert login_resp.status_code == 200
            token = login_resp.json()["access_token"]

            bad_login = client.post(
                "/auth/login",
                json={"email": "farmer@example.com", "password": "WrongPassword!"},
            )
            assert bad_login.status_code == 401

            me_resp = client.get(
                "/auth/me",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert me_resp.status_code == 200
            assert me_resp.json()["email"] == "farmer@example.com"
