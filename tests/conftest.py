"""Test fixtures: isolated temp data dir, offline hash embeddings, extractive LLM."""

import os
import shutil
import tempfile

import pytest

_TMP = tempfile.mkdtemp(prefix="researchrag-test-")
os.environ.update(
    {
        "DATA_DIR": _TMP,
        "EMBEDDING_PROVIDER": "hash",
        "LLM_PROVIDER": "none",
        "JWT_SECRET": "test-secret-not-for-production-0123456789",
        "ADMIN_USERNAME": "admin",
        "ADMIN_PASSWORD": "admin-pass-123",
        "ALLOW_SELF_REGISTRATION": "true",
    }
)

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c
    shutil.rmtree(_TMP, ignore_errors=True)


def login(client, username, password) -> dict:
    r = client.post("/api/auth/login", data={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="session")
def admin_headers(client):
    return login(client, "admin", "admin-pass-123")
