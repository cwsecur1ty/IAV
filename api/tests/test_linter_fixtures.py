"""Every rule in lab-format §4 has a fixture file with passing and failing cases (roadmap 1B: full linter).

A fixture is a JSON merge patch (RFC 7386: objects merge, null deletes, anything else replaces) applied to the
base documents in fixtures/linter/_base.yaml. A passing case must not raise the rule; every failing case must.
"""

import copy
import json
from pathlib import Path

import pytest
import yaml
from jsonschema import Draft202012Validator, FormatChecker

from conftest import REPO
from iav_api import linter

FIXTURES = Path(__file__).parent / "fixtures" / "linter"
BASE = yaml.safe_load((FIXTURES / "_base.yaml").read_text(encoding="utf-8"))
SCHEMA = Draft202012Validator(json.loads((REPO / "schemas" / "lab.v1.json").read_text(encoding="utf-8")),
                              format_checker=FormatChecker())
RULE_IDS_IN_DOC = {
    line.split("|")[1].strip()
    for line in (REPO / "docs" / "lab-format.md").read_text(encoding="utf-8").splitlines()
    if line.startswith("| L-")
}


def merge_patch(target, patch):
    if not isinstance(patch, dict):
        return copy.deepcopy(patch)
    out = copy.deepcopy(target) if isinstance(target, dict) else {}
    for key, value in patch.items():
        if value is None:
            out.pop(key, None)
        else:
            out[key] = merge_patch(out.get(key), value)
    return out


def load_fixtures():
    return [yaml.safe_load(p.read_text(encoding="utf-8")) for p in sorted(FIXTURES.glob("L-*.yaml"))]


def lab_dir(tmp_path):
    (tmp_path / "solve").mkdir(exist_ok=True)
    (tmp_path / "solve" / "solve.py").write_text("print('fixture')\n", encoding="utf-8")
    (tmp_path / "writeup.md").write_text("# Fixture\n", encoding="utf-8")
    return str(tmp_path)


def findings_for(fx, case, tmp_path):
    case = dict(case or {})
    declared = case.pop("declared", None)
    stage = fx["stage"]
    if stage == "N":
        cfg = merge_patch(BASE["normalised"], case)
        return linter.lint_normalised(cfg, edge_network="iav-edge", declared=declared)
    if stage == "labels":
        return linter.lint_lab_labels(merge_patch(BASE["compose"], case))
    if stage == "R":
        return linter.lint_raw({"compose.yaml": merge_patch(BASE["compose"], case)}, lab_dir(tmp_path))
    if stage == "M":
        manifest = merge_patch(BASE["manifest"], case.get("manifest") or {})
        compose = merge_patch(BASE["compose"], case.get("compose") or {})
        schema_errors = linter.schema_messages(SCHEMA, manifest)
        return linter.lint_manifest(manifest, compose, lab_dir(tmp_path), schema_errors=schema_errors)
    raise AssertionError(f"unknown stage {stage}")


ALL = load_fixtures()
CASES = [(fx["rule"], "pass", i) for fx in ALL for i in range(len(fx["pass"]))] + \
        [(fx["rule"], "fail", i) for fx in ALL for i in range(len(fx["fail"]))]


def test_every_documented_rule_has_a_fixture_with_both_cases():
    by_rule = {fx["rule"]: fx for fx in ALL}
    assert set(by_rule) == RULE_IDS_IN_DOC, "fixtures and lab-format.md §4 disagree"
    for fx in ALL:
        assert fx["pass"] and fx["fail"], fx["rule"]


def test_base_documents_are_clean(tmp_path):
    assert SCHEMA.is_valid(BASE["manifest"])
    for fx in ALL:
        assert not [f for f in findings_for(fx, {}, tmp_path) if f.rule == fx["rule"]], fx["rule"]


@pytest.mark.parametrize("rule,kind,index", CASES)
def test_fixture(rule, kind, index, tmp_path):
    fx = next(f for f in ALL if f["rule"] == rule)
    found = [f for f in findings_for(fx, fx[kind][index], tmp_path) if f.rule == rule]
    if kind == "pass":
        assert found == [], [f.message for f in found]
    else:
        assert found, f"{rule} fail case {index} raised nothing"
        assert all(f.severity == fx["severity"] for f in found)


def test_a_path_of_only_double_star_points_to_a_service_level_entry(tmp_path):
    """Cameron, 2A review (2026-12-08): `/**` alone is a service-level entry in disguise. L-M01 rejects it and
    says what to write instead. The last two L-M01 fail cases are `/**` and `//**`."""
    fx = next(f for f in ALL if f["rule"] == "L-M01")
    cases = fx["fail"][2:]
    assert len(cases) == 2
    for case in cases:
        found = [f for f in findings_for(fx, case, tmp_path) if f.rule == "L-M01"]
        assert len(found) == 1, [f.message for f in found]
        assert found[0].message.endswith("would match every path on the service: for anywhere on this service, "
                                         "use a service-level entry, with no path (lab-format §7.1)")


def test_builtin_labs_lint_clean():
    """Stages R and M on every lab in the repo (what CI and the catalogue run)."""
    from iav_api.labs import LabCatalog
    cat = LabCatalog(str(REPO / "labs"), str(REPO / "schemas" / "lab.v1.json"))
    cat.load()
    assert cat.labs
    for lab in cat.labs.values():
        assert lab.error is None, (lab.id, lab.error)
        assert linter.errors(lab.findings) == [], (lab.id, lab.findings)
