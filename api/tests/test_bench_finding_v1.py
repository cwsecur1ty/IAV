"""Slice 2A: the finding.v1 1.1 adapter, on fixtures written for IAV (api/tests/fixtures/bench/)."""

import json

import pytest

from conftest import REPO
from iav_api.bench import finding_v1
from iav_api.bench.finding_v1 import AdapterError, ingest, parse

SCHEMA = str(REPO / "schemas" / "vendor" / "finding.v1.schema.json")
FIXTURES = REPO / "api" / "tests" / "fixtures" / "bench"


def load(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_golden_kanine_records():
    accepted, rejected = ingest(load("finding-v1-kanine.jsonl"), SCHEMA)
    assert rejected == []
    got = [f.to_dict() for _raw, f in accepted]
    common = {"adapter": "finding.v1", "tool": "kanine", "cves": [], "first_seen": "2026-12-06T10:00:00Z",
              "index": -1}
    assert got[0] == {**common, "title": "SQL injection (error-based) in login form", "tool_version": "0.9.0-test",
                      "run_token": "k1a2b3c4d", "cwe": ["CWE-89"], "rule_id": "kanine:sqli-error",
                      "host": "127.0.0.1", "port": 41200, "url": "http://127.0.0.1:41200/login",
                      "http_method": "POST", "path": "/login", "param": "username", "method": "remote-check",
                      "confidence": "confirmed", "severity": "high",
                      "evidence_text": "A single quote in username returns a database error"}
    # port null in the record: taken from the URL; the query string never reaches the path
    assert (got[1]["port"], got[1]["path"], got[1]["http_method"], got[1]["param"]) == (41200, "/search", "GET", "q")
    assert got[1]["evidence_text"] == "Marker reflected unencoded\n<b>marker</b>"
    # a 1.0 record: no cwe, no HTTP method, no parameter — it matches on CVE, then rule ID, and coarsely
    assert (got[2]["cwe"], got[2]["http_method"], got[2]["param"], got[2]["rule_id"]) == (
        [], None, None, "kanine:server-header")
    assert got[2]["tool_version"] == "0.8.0" and got[2]["run_token"] is None
    # `imported` stays the detection method (its own breakdown row); hosts are lower-cased
    assert (got[3]["method"], got[3]["host"], got[3]["rule_id"]) == ("imported", "localhost", None)
    assert [raw["id"] for raw, _f in accepted] == ["kanine:1", "kanine:2", "kanine:3", "kanine:4"]


def test_invalid_records_are_rejected_without_their_values():
    accepted, rejected = ingest(load("finding-v1-invalid.json"), SCHEMA)
    assert accepted == []
    assert rejected == [
        {"record": 0, "errors": ["(record): 'title' is a required property"]},
        {"record": 1, "errors": ["schemaVersion: 1.2 is newer than IAV's copy of the schema (1.1); "
                                 "ask for a newer copy from Tooling"]},
        {"record": 2, "errors": ["schema: not finding.v1"]},
        {"record": 3, "errors": ["(record): unexpected property"]},
        {"record": 4, "errors": ["asset.httpMethod: fails `pattern`"]},
        {"record": 5, "errors": ["(record): not an object"]},
    ]
    assert "p0st" not in json.dumps(rejected) and "blue" not in json.dumps(rejected)


def test_containers_are_detected():
    one = json.loads(load("finding-v1-kanine.jsonl").splitlines()[0])
    assert len(parse(json.dumps([one, one]))) == 2
    assert len(parse(json.dumps({"findings": [one]}))) == 1
    assert len(parse(json.dumps(one))) == 1
    assert len(parse("﻿" + json.dumps(one) + "\n\n" + json.dumps(one) + "\n")) == 2
    assert parse("  ") == []
    with pytest.raises(AdapterError, match="line 2"):
        parse(json.dumps(one) + "\n{not json\n")
    with pytest.raises(AdapterError):
        parse("42")


def test_record_limit(monkeypatch):
    monkeypatch.setattr(finding_v1, "MAX_RECORDS", 2)
    with pytest.raises(AdapterError, match="at most 2"):
        parse("[1, 2, 3]")
