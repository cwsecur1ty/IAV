"""Slice 2A: benchmark runs in external mode — pinning, launch, targets, submissions, the timeout, ending,
reports and the HTTP API. Instances are faked; nothing here starts a container."""

import json
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from conftest import REPO
from iav_api import flags
from iav_api.bench.report import markdown
from iav_api.bench.runs import RunManager, RunRefused
from iav_api.config import Settings
from iav_api.db import DB, iso, utcnow
from iav_api.instances import LaunchRefused
from iav_api.labs import LabCatalog
from iav_api.main import Services, create_app

SCHEMA = str(REPO / "schemas" / "vendor" / "finding.v1.schema.json")
UI = "http://127.0.0.1:8470"


def catalog():
    cat = LabCatalog(str(REPO / "labs"), str(REPO / "schemas" / "lab.v1.json"))
    cat.load()
    return cat


class FakeInstances:
    """The parts of InstanceManager a run uses."""

    def __init__(self, cat, max_instances=8):
        self.s = Settings()
        self.cat = cat
        self.flag_secret = b"f" * 32
        self.items = {}
        self.max = max_instances
        self.next_port = 41200
        self.stopped = []

    def capacity(self):
        active = sum(1 for v in self.items.values() if v["status"] in ("starting", "running"))
        return {"maxInstances": self.max, "activeInstances": active}

    def create(self, lab_id, variant, owner, ttl_minutes=None, run=None):
        if lab_id == "refuse-me":
            raise LaunchRefused("no")
        iid = "inst" + "abcdefghijklmnopqrstuvwxyz"[len(self.items)] * 2
        self.items[iid] = {"id": iid, "lab": lab_id, "variant": variant, "status": "starting", "access": [],
                           "images": [], "run": run, "ttl": ttl_minutes}
        return dict(self.items[iid])

    def get(self, iid):
        v = self.items.get(iid)
        return dict(v) if v else None

    def stop(self, iid, actor, reason="user"):
        if self.items[iid]["status"] != "running":
            raise LaunchRefused("not running")
        self.items[iid]["status"] = "stopping"
        self.stopped.append((iid, reason))

    def run_all(self):
        for v in self.items.values():
            if v["status"] != "starting":
                continue
            lab = self.cat.get(v["lab"])
            v["status"] = "running"
            v["images"] = [{"service": "web", "ref": f"localhost/iav-lab-{v['lab']}-web@sha256:" + "d" * 64}]
            for svc in lab.manifest["services"]:
                if svc["expose"] in ("proxy", "tcp"):
                    v["access"].append({"service": svc["name"], "protocol": svc["protocol"], "hostPort": self.next_port,
                                        "browserUrl": "x" if svc["expose"] == "proxy" else None})
                    self.next_port += 1


@pytest.fixture()
def rm():
    cat = catalog()
    return RunManager(DB(":memory:"), cat, FakeInstances(cat), SCHEMA, version="test")


def record(port, path, cwe, param=None, http="POST", evidence="", **kw):
    return {"schema": "finding.v1", "schemaVersion": "1.1", "id": f"kanine:{port}{path}{param}",
            "fingerprint": "fp2:" + "a" * 40, "title": kw.pop("title", "A finding"), "severity": "high", "cves": [],
            "cwe": cwe, "asset": {"id": None, "host": "127.0.0.1", "port": port,
                                  "url": f"http://127.0.0.1:{port}{path}", "httpMethod": http, "parameter": param},
            "method": "remote-check", "confidence": "confirmed",
            "evidence": [{"kind": "http-exchange", "summary": evidence or "seen"}], "limitations": [],
            "state": "new", "firstSeen": "2026-12-06T10:00:00Z", "lastSeen": "2026-12-06T10:00:00Z",
            "tool": {"name": "kanine", "version": "0.9.0-test", "runToken": "k1a2b3c4d"}, **kw}


def ready_run(rm, **kw):
    run = rm.create("web-core", "admin", **kw)
    rm.instances.run_all()
    return rm.get(run["id"])


def port_of(run, lab, service="web", control=False):
    return next(t["port"] for t in run["targets"]
                if t["lab"] == lab and t["service"] == service and t["control"] == control)


# --- create and pin ------------------------------------------------------------------------------------
def test_create_pins_the_suite_and_launches_its_labs(rm):
    run = rm.create("web-core", "admin")
    assert run["status"] == "starting" and run["mode"] == "external" and run["targets"] == []
    assert sorted((p["lab"], p["variant"], p["control"]) for p in run["pins"]) == [
        ("acme-shop-sqli", "vulnerable", False), ("fogwick-ssrf", "vulnerable", False)]
    for p in run["pins"]:
        inst = rm.instances.items[p["instance"]]
        assert inst["run"] == run["id"] and inst["ttl"] == 60
        assert p["labVersion"] == rm.catalog.get(p["lab"]).version
    with pytest.raises(RunRefused, match="still starting"):
        rm.report(run["id"])
    with pytest.raises(RunRefused, match="only while it's ready"):
        rm.targets_document(run["id"])


def test_with_controls_launches_the_patched_variants(rm):
    run = rm.create("web-core", "admin", with_controls=True)
    assert sorted((p["lab"], p["variant"]) for p in run["pins"]) == [
        ("acme-shop-sqli", "patched"), ("acme-shop-sqli", "vulnerable"),
        ("fogwick-ssrf", "patched"), ("fogwick-ssrf", "vulnerable")]


def test_create_refusals(rm):
    with pytest.raises(ValueError, match="no benchmark-ready labs"):
        rm.create("no-such-suite", "admin")
    with pytest.raises(ValueError, match="not benchmark-ready labs in suite web-core: joystash-redis"):
        rm.create("web-core", "admin", labs=["joystash-redis"])
    with pytest.raises(ValueError, match="timeoutMinutes must be between 15"):
        rm.create("web-core", "admin", timeout_minutes=5)
    rm.instances.max = 1
    with pytest.raises(LaunchRefused, match="needs 2 instances"):
        rm.create("web-core", "admin")
    assert rm.list() == []
    assert len(rm.create("web-core", "admin", labs=["acme-shop-sqli"])["pins"]) == 1


# --- ready, targets ------------------------------------------------------------------------------------
def test_ready_run_publishes_targets_with_its_id_and_expiry(rm):
    run = ready_run(rm)
    assert run["status"] == "ready" and run["active"] is True and run["readyAt"]
    assert all(p["images"] for p in run["pins"])
    doc = rm.targets_document(run["id"])
    assert doc["schema"] == "iav.bench-targets.v1" and doc["run"] == run["id"] and doc["active"] is True
    assert doc["expiresAt"] == run["expiresAt"] and doc["catcher"] is None
    t = next(t for t in doc["targets"] if t["lab"] == "acme-shop-sqli")
    assert t["url"] == f"http://127.0.0.1:{t['port']}/" and t["host"] == "127.0.0.1"
    assert t["name"] == f"{t['instance']}-web.iav.localhost"
    assert [r["id"] for r in rm.active()] == [run["id"]]


# --- findings and the report ---------------------------------------------------------------------------
def test_submit_and_report(rm):
    run = ready_run(rm)
    acme, fog = port_of(run, "acme-shop-sqli"), port_of(run, "fogwick-ssrf")
    acme_inst = next(p["instance"] for p in run["pins"] if p["lab"] == "acme-shop-sqli")
    flag = flags.derive(rm.instances.flag_secret, acme_inst, "admin-panel")
    records = [
        record(acme, "/login", ["CWE-89"], "username", evidence=f"admin panel shows {flag}"),
        record(acme, "/login", ["CWE-89"], "password"),                         # duplicate TP
        record(acme, "/search", ["CWE-89"], "q", http="GET"),                   # decoy
        record(fog, "/preview", ["CWE-918"], "url"),                            # TP
        record(8470, "/api/me", ["CWE-200"], http="GET"),                       # out of scope
        {"schema": "finding.v1", "title": "broken"},                            # rejected
    ]
    sub = rm.submit(run["id"], "\n".join(json.dumps(r) for r in records), "finding.v1", "admin")
    assert (sub["n"], sub["accepted"], sub["rejected"]) == (1, 5, 1)
    assert sub["errors"][0]["record"] == 5
    rep = rm.report(run["id"])
    m = rep["metrics"]
    assert (m["tp"], m["fpDecoy"], m["fpUntriaged"], m["outOfScope"]) == (2, 1, 0, 1)
    assert m["duplicates"] == {"total": 1, "tp": 1, "fp": 0}
    assert rep["flagsCaptured"] == [{"instance": acme_inst, "lab": "acme-shop-sqli", "flag": "admin-panel",
                                     "finding": 0}]
    assert flag not in json.dumps(rep) and flag not in markdown(rep)       # reports never carry flag values
    assert "evidence" not in json.dumps(rep["findings"])
    assert rep["scanners"] == [{"tool": "kanine", "versions": ["0.9.0-test"], "runTokens": ["k1a2b3c4d"],
                                "adapters": ["finding.v1"]}]
    assert rep["schema"] == "iav.bench-report.v1" and rep["run"]["id"] == run["id"]
    # a second submission keeps numbering
    sub2 = rm.submit(run["id"], json.dumps([record(acme, "/login", ["CWE-89"], "username")]), "finding.v1", "admin")
    assert sub2["n"] == 2 and rm.findings(run["id"])[-1].index == 5
    with pytest.raises(ValueError, match="unknown adapter"):
        rm.submit(run["id"], "[]", "sarif", "admin")


def test_controls_catch_reports_of_fixed_flaws(rm):
    run = ready_run(rm, with_controls=True)
    control = port_of(run, "acme-shop-sqli", control=True)
    rm.submit(run["id"], json.dumps([record(control, "/login", ["CWE-89"], "username")]), "finding.v1", "admin")
    rep = rm.report(run["id"])
    assert rep["findings"][0]["outcome"] == "fp-decoy" and rep["findings"][0]["entry"] == "control:sqli-login"


# --- ending -------------------------------------------------------------------------------------------
def test_end_stops_the_instances_and_keeps_the_report(rm):
    run = ready_run(rm)
    acme = port_of(run, "acme-shop-sqli")
    ended = rm.end(run["id"], "admin")
    assert ended["status"] == "ended" and ended["endReason"] == "user" and ended["targets"] == []
    assert sorted(r for _i, r in rm.instances.stopped) == ["run-ended", "run-ended"]
    with pytest.raises(RunRefused):
        rm.end(run["id"], "admin")
    # findings can still arrive after the end, and are scored against the snapshot
    rm.submit(run["id"], json.dumps([record(acme, "/login", ["CWE-89"], "username")]), "finding.v1", "admin")
    assert rm.report(run["id"])["metrics"]["tp"] == 1
    assert rm.active() == []


def test_timeout_ends_the_run(rm):
    run = ready_run(rm)
    rm.db.execute("UPDATE runs SET expires_at = ? WHERE id = ?", (iso(utcnow() - timedelta(seconds=1)), run["id"]))
    rm.tick()
    run = rm.get(run["id"])
    assert run["status"] == "ended" and run["endReason"] == "expired" and len(rm.instances.stopped) == 2


def test_a_stopped_instance_ends_the_run(rm):
    run = ready_run(rm)
    rm.instances.items[run["pins"][0]["instance"]]["status"] = "stopped"
    run = rm.get(run["id"])
    assert run["endReason"] == "instance-stopped" and len(rm.instances.stopped) == 1


def test_a_failed_launch_fails_the_run_and_cleans_up_later(rm):
    run = rm.create("web-core", "admin")
    first, second = (p["instance"] for p in run["pins"])
    rm.instances.items[first]["status"] = "failed"
    rm.tick()
    assert rm.get(run["id"])["status"] == "failed"
    with pytest.raises(RunRefused, match="failed"):
        rm.submit(run["id"], "[]", "finding.v1", "admin")
    assert rm.instances.stopped == []                     # the other one is still starting
    rm.instances.items[second]["status"] = "running"
    rm.tick()
    assert rm.instances.stopped == [(second, "run-ended")]
    rm.tick()
    assert rm.instances.stopped == [(second, "run-ended")]   # cleanup done once


# --- HTTP API ------------------------------------------------------------------------------------------
@pytest.fixture()
def client(tmp_path):
    settings = Settings(
        data_dir=str(tmp_path / "data"), routes_dir=str(tmp_path / "routes"), work_dir=str(tmp_path / "work"),
        home_dir=str(tmp_path / "home"), labs_dir=str(REPO / "labs"),
        schema_path=str(REPO / "schemas" / "lab.v1.json"), finding_schema_path=SCHEMA,
        static_dir=str(tmp_path / "web"), docker_host="tcp://127.0.0.1:1",
    )
    services = Services(settings)
    cat = catalog()
    services.runs = RunManager(services.db, cat, FakeInstances(cat), SCHEMA, version="test")
    with TestClient(create_app(settings, services), base_url=UI) as c:
        code = (tmp_path / "data" / "setup-code").read_text().strip()
        r = c.post("/api/setup", json={"code": code, "username": "admin", "password": "correct horse battery"},
                   headers={"Origin": UI})
        yield c, {"Authorization": f"Bearer {r.json()['token']}", "Origin": UI}, services


def test_runs_api(client):
    c, auth, services = client
    assert c.get("/api/runs").status_code == 401
    assert c.post("/api/runs", json={"suite": "web-core", "mode": "containerised"}, headers=auth).status_code == 422
    r = c.post("/api/runs", json={"suite": "web-core", "timeoutMinutes": 30}, headers=auth)
    assert r.status_code == 202, r.text
    rid = r.json()["id"]
    assert c.get(f"/api/runs/{rid}/targets", headers=auth).status_code == 409
    assert c.get("/api/runs?active=true", headers=auth).json() == []      # starting: not active yet
    assert [r["status"] for r in c.get("/api/runs", headers=auth).json()] == ["starting"]
    services.runs.instances.run_all()
    run = c.get(f"/api/runs/{rid}", headers=auth).json()
    assert run["status"] == "ready" and run["timeoutMinutes"] == 30
    assert c.get("/api/runs?active=true", headers=auth).json()[0]["id"] == rid
    targets = c.get(f"/api/runs/{rid}/targets", headers=auth).json()
    acme = next(t["port"] for t in targets["targets"] if t["lab"] == "acme-shop-sqli")
    body = json.dumps(record(acme, "/login", ["CWE-89"], "username"))
    assert c.post(f"/api/runs/{rid}/findings", content=body,
                  headers={**auth, "Content-Type": "text/plain"}).status_code == 415
    json_ct = {**auth, "Content-Type": "application/json"}
    r = c.post(f"/api/runs/{rid}/findings", content=body, headers=json_ct)
    assert r.status_code == 200 and r.json()["accepted"] == 1
    r = c.post(f"/api/runs/{rid}/findings", content="{not json\n{", headers=json_ct)
    assert r.status_code == 422 and "line 1" in r.json()["detail"]
    rep = c.get(f"/api/runs/{rid}/report", headers=auth).json()
    assert rep["metrics"]["tp"] == 1
    md = c.get(f"/api/runs/{rid}/report?format=md", headers=auth)
    assert md.headers["content-type"].startswith("text/markdown") and md.text.startswith("# IAV benchmark report")
    assert c.get("/api/runs/r_zzzzz1", headers=auth).status_code == 404
    assert c.get("/api/runs/nope", headers=auth).status_code == 404
    assert c.post(f"/api/runs/{rid}/end", json={}, headers=auth).json()["status"] == "ended"
    assert c.post(f"/api/runs/{rid}/end", json={}, headers=auth).status_code == 409
