"""Auth (no cookies, D0-4) and request checks, through the real app with Docker unavailable."""

import pytest
from fastapi.testclient import TestClient

from conftest import REPO
from iav_api.auth import AuthError, Throttle, hash_password, verify_password
from iav_api.config import Settings
from iav_api.db import iso, utcnow
from iav_api.main import Services, create_app

UI = "http://127.0.0.1:8470"
JSON = {"Origin": UI, "Content-Type": "application/json"}


@pytest.fixture()
def env(tmp_path):
    settings = Settings(
        data_dir=str(tmp_path / "data"), routes_dir=str(tmp_path / "routes"), work_dir=str(tmp_path / "work"),
        home_dir=str(tmp_path / "home"), labs_dir=str(REPO / "labs"),
        schema_path=str(REPO / "schemas" / "lab.v1.json"), static_dir=str(tmp_path / "web"),
        docker_host="tcp://127.0.0.1:1",
    )
    services = Services(settings)
    app = create_app(settings, services)
    with TestClient(app, base_url=UI) as client:
        yield client, services, tmp_path


def setup_code(tmp_path):
    return (tmp_path / "data" / "setup-code").read_text().strip()


def do_setup(client, tmp_path, password="correct horse battery"):
    r = client.post("/api/setup", json={"code": setup_code(tmp_path), "username": "admin", "password": password},
                    headers=JSON)
    assert r.status_code == 200, r.text
    return r.json()["token"]


def test_password_hash_roundtrip():
    stored = hash_password("s3cret-passphrase")
    assert stored.startswith("scrypt$") and verify_password("s3cret-passphrase", stored)
    assert not verify_password("wrong", stored) and not verify_password("x", "garbage")


def test_throttle_backs_off():
    now = [0.0]
    t = Throttle(free=2, clock=lambda: now[0])
    t.failed()
    t.check()
    t.failed()
    with pytest.raises(AuthError) as exc:
        t.check()
    assert exc.value.status == 429 and exc.value.retry_after >= 1
    now[0] += 2
    t.check()
    t.succeeded()
    t.check()


def test_setup_flow_and_bearer_session(env):
    client, services, tmp_path = env
    assert client.get("/api/setup").json()["needed"] is True
    assert client.get("/api/me").status_code == 401
    r = client.post("/api/setup", json={"code": "WRONG-CODE", "username": "admin", "password": "x" * 12},
                    headers=JSON)
    assert r.status_code == 403
    r = client.post("/api/setup", json={"code": setup_code(tmp_path), "username": "admin", "password": "short"},
                    headers=JSON)
    assert r.status_code == 422
    token = do_setup(client, tmp_path)
    assert not (tmp_path / "data" / "setup-code").exists()          # consumed
    assert client.get("/api/setup").json()["needed"] is False
    auth = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/me", headers=auth).json() == {"username": "admin"}
    # second setup refused
    r = client.post("/api/setup", json={"code": "ABCD", "username": "x", "password": "y" * 12}, headers=JSON)
    assert r.status_code in (403, 409)
    # login / logout
    r = client.post("/api/login", json={"username": "admin", "password": "nope-nope-nope"}, headers=JSON)
    assert r.status_code == 401
    r = client.post("/api/login", json={"username": "admin", "password": "correct horse battery"}, headers=JSON)
    token2 = r.json()["token"]
    assert client.post("/api/logout", json={}, headers={**JSON, "Authorization": f"Bearer {token2}"}).status_code == 204
    assert client.get("/api/me", headers={"Authorization": f"Bearer {token2}"}).status_code == 401
    assert client.get("/api/me", headers=auth).status_code == 200    # other session unaffected


def test_no_cookies_ever(env):
    client, _services, tmp_path = env
    token = do_setup(client, tmp_path)
    responses = [
        client.get("/api/setup"),
        client.post("/api/login", json={"username": "admin", "password": "correct horse battery"}, headers=JSON),
        client.get("/api/me", headers={"Authorization": f"Bearer {token}"}),
    ]
    assert all("set-cookie" not in r.headers for r in responses)


def test_expired_and_idle_sessions(env):
    client, services, tmp_path = env
    token = do_setup(client, tmp_path)
    auth = {"Authorization": f"Bearer {token}"}
    services.db.execute("UPDATE sessions SET last_seen = '2000-01-01T00:00:00Z'")
    assert client.get("/api/me", headers=auth).status_code == 401
    token = client.post("/api/login", json={"username": "admin", "password": "correct horse battery"},
                        headers=JSON).json()["token"]
    services.db.execute("UPDATE sessions SET expires_at = ?", (iso(utcnow()),))
    assert client.get("/api/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_host_allowlist_and_health_exemption(env):
    client, _s, _t = env
    assert client.get("/api/setup", headers={"Host": "evil.example:8470"}).status_code == 421
    assert client.get("/api/setup", headers={"Host": "127.0.0.1:49200"}).status_code == 421   # a lab port
    assert client.get("/api/health", headers={"Host": "anything"}).status_code == 200
    assert client.get("/api/setup", headers={"Host": "localhost:8470"}).status_code == 200


def test_origin_and_content_type_on_state_changes(env):
    client, _s, tmp_path = env
    body = {"username": "admin", "password": "x" * 12}
    assert client.post("/api/login", json=body).status_code == 403                                   # no Origin
    assert client.post("/api/login", json=body, headers={"Origin": "http://127.0.0.1:49200"}).status_code == 403
    r = client.post("/api/login", content="username=admin", headers={"Origin": UI,
                    "Content-Type": "application/x-www-form-urlencoded"})
    assert r.status_code == 415


def test_security_headers(env):
    client, _s, _t = env
    r = client.get("/api/setup")
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert r.headers["cross-origin-opener-policy"] == "same-origin"
    assert r.headers["cross-origin-resource-policy"] == "same-origin"
    assert r.headers["origin-agent-cluster"] == "?1"
    assert r.headers["cache-control"] == "no-store"
    assert "access-control-allow-origin" not in r.headers


def test_labs_listed_but_not_launchable_without_images(env):
    client, _s, tmp_path = env
    auth = {"Authorization": f"Bearer {do_setup(client, tmp_path)}"}
    labs = client.get("/api/labs", headers=auth).json()
    acme = next(lab for lab in labs if lab["id"] == "acme-shop-sqli")
    assert acme["name"] == "Acme Shop: login bypass" and acme["cwe"] == ["CWE-89"]
    assert acme["launchable"] is False and "isn't built" in acme["notLaunchableReason"]
    assert all("value" not in f for f in acme["flags"])
    detail = client.get("/api/labs/acme-shop-sqli", headers=auth).json()
    assert detail["hints"] == [{"cost": 10}, {"cost": 25}]          # hint texts stay hidden
    r = client.post("/api/instances", json={"lab": "acme-shop-sqli"}, headers={**JSON, **auth})
    assert r.status_code == 409
    assert client.post("/api/instances", json={"lab": "../etc"}, headers={**JSON, **auth}).status_code == 422
