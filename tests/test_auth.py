from tests.conftest import login


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_bootstrap_admin_can_login(client, admin_headers):
    me = client.get("/api/auth/me", headers=admin_headers).json()
    assert me["username"] == "admin" and me["role"] == "admin"


def test_register_login_and_me(client):
    r = client.post(
        "/api/auth/register",
        json={"username": "alice", "email": "alice@uni.edu", "password": "password123", "full_name": "Alice"},
    )
    assert r.status_code == 201, r.text
    assert r.json()["role"] == "user"  # self-registration can never create admins
    h = login(client, "alice", "password123")
    assert client.get("/api/auth/me", headers=h).json()["email"] == "alice@uni.edu"


def test_login_with_email(client):
    login(client, "alice@uni.edu", "password123")


def test_duplicate_registration_rejected(client):
    r = client.post("/api/auth/register", json={"username": "alice", "email": "x@y.com", "password": "password123"})
    assert r.status_code == 409


def test_bad_password_rejected(client):
    r = client.post("/api/auth/login", data={"username": "alice", "password": "wrong-password"})
    assert r.status_code == 401


def test_invalid_token_rejected(client):
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_change_password(client):
    client.post("/api/auth/register", json={"username": "carol", "email": "carol@uni.edu", "password": "password123"})
    h = login(client, "carol", "password123")
    r = client.post(
        "/api/auth/change-password", headers=h, json={"current_password": "password123", "new_password": "newpass456"}
    )
    assert r.status_code == 204
    login(client, "carol", "newpass456")


def test_non_admin_cannot_manage_users(client):
    h = login(client, "alice", "password123")
    assert client.get("/api/users", headers=h).status_code == 403
    assert client.post("/api/profiles", headers=h, json={"name": "Hack"}).status_code == 403


def test_disabled_user_cannot_login(client, admin_headers):
    r = client.post(
        "/api/users",
        headers=admin_headers,
        json={"username": "dave", "email": "dave@uni.edu", "password": "password123"},
    )
    uid = r.json()["id"]
    client.patch(f"/api/users/{uid}", headers=admin_headers, json={"is_active": False})
    r = client.post("/api/auth/login", data={"username": "dave", "password": "password123"})
    assert r.status_code == 403


def test_cannot_delete_self(client, admin_headers):
    me = client.get("/api/auth/me", headers=admin_headers).json()
    assert client.delete(f"/api/users/{me['id']}", headers=admin_headers).status_code == 400
