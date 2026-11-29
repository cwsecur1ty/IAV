"""Slice 1B: HMAC flags, tickets, dev origins, flag injection, capacity guard, TTL/extend, reaper, reconcile,
Docker events. Docker is faked; nothing here starts a container."""

import json
import time
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from conftest import REPO
from iav_api import flags
from iav_api.config import Settings, parse_dev_origins, parse_duration_minutes, validate
from iav_api.db import DB, iso, utcnow
from iav_api.dockercli import Result
from iav_api.events import EventBus, Tickets
from iav_api.instances import InstanceManager, LaunchRefused
from iav_api.labs import LabCatalog
from iav_api.main import Services, create_app
from iav_api.override import Forward, build_override, sidecar_networks
from iav_api.traefik import Routes

DIGEST = "localhost/x@sha256:" + "b" * 64
UI = "http://127.0.0.1:8470"


# --- flags ---------------------------------------------------------------------------------------------
def test_flag_derivation_is_stable_and_separated():
    secret = b"k" * 32
    f = flags.derive(secret, "abcdef", "admin-panel")
    assert flags.FLAG_RE.fullmatch(f)
    assert f == flags.derive(secret, "abcdef", "admin-panel")
    assert f != flags.derive(secret, "abcdeg", "admin-panel")
    assert flags.derive(secret, "ab", "c") != flags.derive(secret, "a", "bc")   # the 0x00 separator
    assert flags.check(secret, "abcdef", "admin-panel", f + "\n")
    assert not flags.check(secret, "abcdef", "admin-panel", "IAV{" + "0" * 32 + "}")
    assert flags.env_name("cache-secret") == "IAV_FLAG_CACHE_SECRET"


def test_flag_secret_is_created_once_with_0600(tmp_path):
    path = tmp_path / "flag-secret"
    a = flags.load_or_create_secret(str(path))
    assert len(a) == 32 and flags.load_or_create_secret(str(path)) == a
    if hasattr(path.stat(), "st_mode") and __import__("os").name != "nt":
        assert path.stat().st_mode & 0o777 == 0o600


# --- tickets -------------------------------------------------------------------------------------------
def test_tickets_are_single_use_bound_and_short_lived():
    now = [0.0]
    t = Tickets(clock=lambda: now[0])
    ticket = t.issue("session-token", "events")
    assert t.redeem(ticket, "events") == flags_sha("session-token")
    assert t.redeem(ticket, "events") is None                 # single use
    ticket = t.issue("session-token", "events")
    assert t.redeem(ticket, "terminal") is None               # bound to its purpose (and consumed)
    ticket = t.issue("session-token", "events")
    now[0] += 31
    assert t.redeem(ticket, "events") is None                 # 30 s lifetime
    assert t.redeem("", "events") is None


def flags_sha(token):
    import hashlib
    return hashlib.sha256(token.encode()).hexdigest()


# --- settings ------------------------------------------------------------------------------------------
def test_dev_origins_parsing_and_validation():
    assert parse_dev_origins("") == ()
    assert parse_dev_origins("http://127.0.0.1:5173, http://localhost:5173/") == (
        "http://127.0.0.1:5173", "http://localhost:5173")
    for bad in ("https://127.0.0.1:5173", "http://evil.example:5173", "http://127.0.0.1", "http://10.0.0.5:5173",
                "http://127.0.0.1:5173/path", "*"):
        with pytest.raises(ValueError):
            parse_dev_origins(bad)
    with pytest.raises(ValueError):
        validate(Settings(dev_origins=("http://127.0.0.1:41250",)))   # a lab port
    s = Settings(dev_origins=("http://127.0.0.1:5173",))
    validate(s)
    assert "http://127.0.0.1:5173" in s.allowed_origins and "http://127.0.0.1:8470" in s.allowed_origins
    assert "http://127.0.0.1:5173" not in Settings().allowed_origins


def test_durations():
    assert parse_duration_minutes("2h", 0) == 120
    assert parse_duration_minutes("90m", 0) == 90
    assert parse_duration_minutes("1h30m", 0) == 90
    assert parse_duration_minutes(None, 7) == 7
    with pytest.raises(ValueError):
        parse_duration_minutes("2 hours", 0)


def test_default_port_range_is_below_windows_dynamic_range():
    s = Settings()
    assert (s.port_first, s.port_last) == (41200, 41299) and s.port_last < 49152


# --- fake Docker ---------------------------------------------------------------------------------------
class FakeDocker:
    def __init__(self):
        self.subnets = ["10.212.0.0/24", "10.212.1.0/24", "10.212.2.0/24", "10.212.4.0/22"]
        self.edge_ips = ["10.212.4.2"]
        self.containers = []
        self.compose_calls = []

    def image_digest(self, ref, max_age=5.0):
        return ref.split(":")[0] + "@sha256:" + "c" * 64

    def network_subnets(self):
        return list(self.subnets)

    def image_volumes(self, ref):
        return []

    def network_ips(self, network):
        return list(self.edge_ips)

    def compose(self, project, args, **kw):
        self.compose_calls.append((project, args))
        return Result(0, "", "")

    def project_containers(self, project):
        return []

    def all_containers(self):
        return list(self.containers)

    def run(self, args, **kw):
        return Result(0, "", "")

    def server_version(self):
        return "29.9.3"

    def watch_events(self, on_event, stop):
        stop.wait()

    def stop_watching(self):
        pass


def catalog():
    cat = LabCatalog(str(REPO / "labs"), str(REPO / "schemas" / "lab.v1.json"))
    cat.load()
    return cat


@pytest.fixture()
def mgr(tmp_path):
    meminfo = tmp_path / "meminfo"
    meminfo.write_text("MemTotal:       8000000 kB\nMemAvailable:   4096000 kB\n", encoding="ascii")
    s = Settings(data_dir=str(tmp_path), routes_dir=str(tmp_path / "routes"), work_dir=str(tmp_path / "work"),
                 home_dir=str(tmp_path / "home"), meminfo_path=str(meminfo), max_instances=2)
    db = DB(":memory:")
    bus = EventBus()
    m = InstanceManager(s, db, FakeDocker(), catalog(), Routes(s), bus, flag_secret=b"s" * 32)
    return m


def insert_running(m, iid="abcdef", expires_in=timedelta(hours=1), latest_in=timedelta(hours=7), lab="acme-shop-sqli"):
    now = utcnow()
    data = {"t0": time.time(), "steps": [], "log": [], "alloc": {"subnets": {"default": "10.213.0.0/24"},
            "edge_ip": "10.212.4.16", "ports": {"web": 41200}}, "access": [], "images": [], "health": {},
            "resets": 0, "forwards": [], "ttl": {"default": 120, "max": 480, "requested": 120,
                                                  "latest": iso(now + latest_in)}}
    m.db.execute("INSERT INTO instances (id, lab, lab_version, variant, owner, status, created_at, updated_at, "
                 "ready_at, expires_at, data) VALUES (?, ?, '1.0.0', 'vulnerable', 'admin', 'running', ?, ?, ?, ?, ?)",
                 (iid, lab, iso(now), iso(now), iso(now), iso(now + expires_in), json.dumps(data)))
    return iid


# --- override: flags and sidecar ----------------------------------------------------------------------
def test_override_injects_env_flags_and_hardens_sidecar(mgr):
    lab = mgr.catalog.get("acme-shop-sqli")
    value = flags.derive(b"s" * 32, "abcdef", "admin-panel")
    lab_cfg = {"services": {"web": {"image": "x", "networks": {"default": None}}},
               "networks": {"default": {}}}
    doc = build_override(instance_id="abcdef", lab=lab, lab_config=lab_cfg, variant="vulnerable", owner="admin",
                         subnets={"default": "10.213.0.0/24"}, digests={"web": DIGEST}, sidecar_ip="10.212.4.16",
                         sidecar_ref=DIGEST, forwards=[Forward(9000, "web", 8080, 41200, "http", "proxy")],
                         settings=Settings(), flags={"admin-panel": value})
    assert doc["services"]["web"]["environment"]["IAV_FLAG_ADMIN_PANEL"] == value
    assert "configs" not in doc
    assert doc["services"]["iav-sidecar"]["sysctls"] == {"net.ipv4.ping_group_range": "1 0"}


def test_override_file_flags_use_content_configs(mgr):
    lab = mgr.catalog.get("acme-shop-sqli")
    lab.manifest = json.loads(json.dumps(lab.manifest))
    lab.manifest["flags"][0]["inject"] = {"service": "web", "file": "/run/iav/flags/admin-panel"}
    lab_cfg = {"services": {"web": {"image": "x", "user": "10001:10001"}}, "networks": {"default": {}}}
    doc = build_override(instance_id="abcdef", lab=lab, lab_config=lab_cfg, variant="vulnerable", owner="admin",
                         subnets={"default": "10.213.0.0/24"}, digests={"web": DIGEST}, sidecar_ip=None,
                         sidecar_ref=None, forwards=[], settings=Settings(), flags={"admin-panel": "IAV{x}"})
    assert doc["configs"] == {"iav-flag-admin-panel": {"content": "IAV{x}"}}
    assert doc["services"]["web"]["configs"] == [{"source": "iav-flag-admin-panel",
                                                  "target": "/run/iav/flags/admin-panel", "mode": 0o400,
                                                  "uid": "10001", "gid": "10001"}]
    assert not any(k.startswith("IAV_FLAG_") for k in doc["services"]["web"]["environment"])


def test_sidecar_joins_only_the_front_network():
    services = {"web": {"networks": {"default": None, "cloud": None}}, "db": {"networks": {"back": None}}}
    fwds = [Forward(9000, "web", 8080, 41200, "http", "proxy"), Forward(9001, "db", 5432, 41201, "tcp", "tcp")]
    assert sidecar_networks(services, fwds) == ["default", "back"]


# --- capacity -----------------------------------------------------------------------------------------
def test_capacity_counts_networks_ports_and_memory(mgr):
    cap = mgr.capacity()
    assert cap["freeSubnets"] == 256 and cap["freePorts"] == 100 and cap["memAvailableMiB"] == 4000
    assert cap["freeEdgeAddresses"] == 1024 - 16 - 1
    insert_running(mgr)
    cap = mgr.capacity()
    assert cap["freeSubnets"] == 255 and cap["freePorts"] == 99 and cap["activeInstances"] == 1
    assert cap["freeEdgeAddresses"] == 1024 - 16 - 2


def test_capacity_guard_messages(mgr, tmp_path):
    lab = mgr.catalog.get("acme-shop-sqli")
    mgr.check_capacity(lab)                                   # fine
    insert_running(mgr, "aaaaaa")
    insert_running(mgr, "bbbbbb")
    with pytest.raises(LaunchRefused, match="limit of 2 running instances"):
        mgr.check_capacity(lab)
    mgr.db.execute("UPDATE instances SET status = 'stopped'")
    (tmp_path / "meminfo").write_text("MemAvailable:     600000 kB\n", encoding="ascii")
    with pytest.raises(LaunchRefused, match="Not enough free memory"):
        mgr.check_capacity(lab)
    (tmp_path / "meminfo").write_text("MemAvailable:   4096000 kB\n", encoding="ascii")
    mgr.docker.subnets.append("10.213.0.0/16")                # pool exhausted by another network
    with pytest.raises(LaunchRefused, match="No free /24"):
        mgr.check_capacity(lab)


# --- TTL, extend, reaper -----------------------------------------------------------------------------
def test_extend_caps_at_latest_expiry(mgr):
    iid = insert_running(mgr, latest_in=timedelta(hours=1, minutes=30))
    view = mgr.extend(iid, "admin")
    assert view["expiresAt"] == view["ttl"]["latestExpiry"]
    with pytest.raises(LaunchRefused, match="maximum lifetime"):
        mgr.extend(iid, "admin")


def test_reaper_warns_once_then_stops_expired(mgr):
    seen = []
    mgr.bus.publish = lambda event, data: seen.append((event, data))
    iid = insert_running(mgr, expires_in=timedelta(minutes=4))
    mgr.reap_once()
    mgr.reap_once()
    assert [e for e, _ in seen if e == "expiring"] == ["expiring"]
    assert mgr.get(iid)["expiring"] is True
    mgr.db.execute("UPDATE instances SET expires_at = ? WHERE id = ?", (iso(utcnow() - timedelta(seconds=1)), iid))
    mgr.reap_once()
    view = mgr.get(iid)
    assert view["status"] in ("stopping", "stopped") and view["stopReason"] == "expired"
    for _ in range(50):
        if mgr.get(iid)["status"] == "stopped":
            break
        time.sleep(0.05)
    assert mgr.get(iid)["status"] == "stopped"
    assert ("iav-" + iid, ["down", "-v", "--remove-orphans", "--timeout", "5"]) in mgr.docker.compose_calls


# --- reconcile and events -------------------------------------------------------------------------------
def test_reconcile_reports_but_never_deletes(mgr):
    insert_running(mgr, "aaaaaa")
    mgr.docker.containers = [
        {"Names": "iav-zzzzzz-web-1", "LabelMap": {"iav.instance": "zzzzzz"}},
        {"Names": "iav-api", "LabelMap": {"com.docker.compose.project": "iav"}},
        {"Names": "buildx_buildkit_default", "LabelMap": {}},
    ]
    report = mgr.build_reconcile(mgr.docker.containers, [])
    kinds = {i["kind"]: i for i in report["items"]}
    assert kinds["containers-without-instance"]["names"] == ["iav-zzzzzz-web-1"]
    assert kinds["instance-without-containers"]["instance"] == "aaaaaa"
    assert kinds["unexplained-container"]["names"] == ["buildx_buildkit_default"]
    mgr.reap_once()
    assert not [c for c in mgr.docker.compose_calls if c[0] == "iav-zzzzzz"]   # nothing removed


def test_docker_events_update_health(mgr):
    iid = insert_running(mgr)
    ev = {"Type": "container", "Action": "health_status: healthy",
          "Actor": {"Attributes": {"iav.instance": iid, "com.docker.compose.service": "web"}}}
    mgr.on_docker_event(ev)
    assert mgr.get(iid)["health"] == {"web": "healthy"}
    mgr.on_docker_event({**ev, "Action": "die",
                         "Actor": {"Attributes": {**ev["Actor"]["Attributes"], "exitCode": "137"}}})
    view = mgr.get(iid)
    assert view["health"] == {"web": "exited"} and "exited (code 137)" in view["log"][-1]["msg"]


# --- API: tickets, events auth, dev origin ----------------------------------------------------------
@pytest.fixture()
def client(tmp_path):
    settings = Settings(
        data_dir=str(tmp_path / "data"), routes_dir=str(tmp_path / "routes"), work_dir=str(tmp_path / "work"),
        home_dir=str(tmp_path / "home"), labs_dir=str(REPO / "labs"),
        schema_path=str(REPO / "schemas" / "lab.v1.json"), static_dir=str(tmp_path / "web"),
        docker_host="tcp://127.0.0.1:1", dev_origins=("http://127.0.0.1:5173",),
    )
    services = Services(settings)
    with TestClient(create_app(settings, services), base_url=UI) as c:
        code = (tmp_path / "data" / "setup-code").read_text().strip()
        r = c.post("/api/setup", json={"code": code, "username": "admin", "password": "correct horse battery"},
                   headers={"Origin": UI})
        yield c, r.json()["token"]


def test_ticket_endpoint_and_event_stream_auth(client):
    c, token = client
    auth = {"Authorization": f"Bearer {token}", "Origin": UI}
    assert c.post("/api/tickets", json={"purpose": "events"}, headers={"Origin": UI}).status_code == 401
    assert c.post("/api/tickets", json={"purpose": "shell"}, headers=auth).status_code == 422
    r = c.post("/api/tickets", json={"purpose": "events"}, headers=auth)
    assert r.status_code == 201 and r.json()["expiresIn"] == 30
    assert c.get("/api/events?ticket=not-a-ticket").status_code == 401
    assert c.get("/api/events").status_code == 401


def test_dev_origin_is_accepted_only_when_listed_and_reported(client):
    c, token = client
    auth = {"Authorization": f"Bearer {token}"}
    assert c.post("/api/logout", json={}, headers={**auth, "Origin": "http://127.0.0.1:5174"}).status_code == 403
    sysinfo = c.get("/api/system", headers=auth).json()
    assert sysinfo["devOrigins"] == ["http://127.0.0.1:5173"] and sysinfo["portRange"] == [41200, 41299]
    assert c.post("/api/logout", json={}, headers={**auth, "Origin": "http://127.0.0.1:5173"}).status_code == 204


def test_lab_summary_has_ttl_and_lint(client):
    c, token = client
    labs = c.get("/api/labs", headers={"Authorization": f"Bearer {token}"}).json()
    acme = next(lab for lab in labs if lab["id"] == "acme-shop-sqli")
    assert acme["ttl"] == {"defaultMinutes": 120, "maxMinutes": 480}
    assert acme["lint"]["errors"] == 0


# --- secrets never reach access logs -----------------------------------------------------------------------
def test_access_log_strips_query_strings():
    import logging
    from iav_api.main import StripQueryStrings
    rec = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d',
                            ("10.212.1.2:1", "GET", "/api/events?ticket=SECRET", "1.1", 200), None)
    StripQueryStrings().filter(rec)
    assert "SECRET" not in rec.getMessage() and "/api/events?…" in rec.getMessage()


def test_event_stream_router_has_no_traefik_access_log(tmp_path):
    import yaml
    s = Settings(routes_dir=str(tmp_path))
    Routes(s).write_ui()
    doc = yaml.safe_load((tmp_path / "_ui.yml").read_text(encoding="utf-8"))
    events = doc["http"]["routers"]["iav-ui-events"]
    assert events["observability"] == {"accessLogs": False} and "Path(`/api/events`)" in events["rule"]
    assert events["priority"] > 100


def test_image_declared_volumes_get_a_tmpfs(mgr):
    lab = mgr.catalog.get("acme-shop-sqli")
    lab_cfg = {"services": {"web": {"image": "x", "tmpfs": ["/already:size=1m"]}}, "networks": {"default": {}}}
    doc = build_override(instance_id="abcdef", lab=lab, lab_config=lab_cfg, variant="vulnerable", owner="admin",
                         subnets={"default": "10.213.0.0/24"}, digests={"web": DIGEST}, sidecar_ip=None,
                         sidecar_ref=None, forwards=[], settings=Settings(),
                         image_volumes={"web": ["/data", "/already", "/tmp"]})
    assert doc["services"]["web"]["tmpfs"] == ["/tmp:size=16m", "/data:size=64m"]


def test_required_memory_counts_every_tmpfs(mgr):
    from iav_api.override import required_memory_mib
    lab = mgr.catalog.get("acme-shop-sqli")
    limits, tmpfs = required_memory_mib(lab, ["web"], True, {"web": {"tmpfs": ["/cache:size=8m"]}},
                                        {"web": ["/data", "/cache"]})
    assert limits == 256 + 64                      # web limit + sidecar limit
    assert tmpfs == 8 + 16 + 64 + 1                # lab tmpfs + IAV /tmp + image VOLUME /data + sidecar


def test_browser_urls_follow_the_lab_http_port(mgr):
    # IAV_LABS_HTTP_PORT moves the lab subdomains off port 80 (push review); the UI shows these URLs as given.
    from dataclasses import replace
    fwd = [Forward(9000, "web", 8080, 41200, "http", "proxy"), Forward(9001, "cache", 6379, 41201, "tcp", "tcp")]
    web, cache = mgr._access("abcdef", fwd)
    assert web["browserUrl"] == "http://abcdef-web.iav.localhost/"
    assert cache["browserUrl"] is None and cache["tcp"] == "127.0.0.1:41201"
    mgr.s = replace(mgr.s, labs_http_port=8081)
    web, _ = mgr._access("abcdef", fwd)
    assert web["browserUrl"] == "http://abcdef-web.iav.localhost:8081/"
    assert web["toolUrl"] == "http://127.0.0.1:41200/"
