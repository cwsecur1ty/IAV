"""Slice 2A: the host CLI's `iav bench` helpers — thresholds and exit codes (benchmark.md §7), and the
targets files. Nothing here needs IAV running."""

import importlib.util
import json

import pytest

from conftest import REPO

_spec = importlib.util.spec_from_file_location("iav_cli_bench", REPO / "tools" / "iav" / "__main__.py")
cli = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cli)

REPORT = {"metrics": {"precision": 0.9, "recall": 0.75, "f1": 0.8182, "precisionDecoysOnly": 1.0, "fpDecoy": 1},
          "breakdowns": {"byMethod": {"remote-check": {"recall": 0.8, "precision": 0.9},
                                      "authenticated": {"recall": None, "precision": None}}}}


def test_thresholds_parse_and_check():
    t = cli.parse_thresholds("precision=0.95, recall=0.7,recall[method=remote-check]=0.8")
    assert t == [("precision", None, 0.95), ("recall", None, 0.7), ("recall", "remote-check", 0.8)]
    assert cli.check_thresholds(REPORT, t, None) == ["precision 0.9 < 0.95"]
    assert cli.check_thresholds(REPORT, cli.parse_thresholds("recall=0.75"), 1) == []
    assert cli.check_thresholds(REPORT, [], 0) == ["fpDecoy 1 > 0"]
    assert cli.check_thresholds(REPORT, cli.parse_thresholds("recall[method=authenticated]=0.5"), None) == [
        "recall[method=authenticated] (no data) < 0.5"]
    assert cli.check_thresholds(REPORT, cli.parse_thresholds("recall[method=banner]=0.1"), None) == [
        "recall[method=banner] (no data) < 0.1"]
    assert cli.parse_thresholds("") == []


def test_bad_threshold_is_an_infrastructure_error():
    with pytest.raises(SystemExit) as exc:
        cli.parse_thresholds("accuracy=0.9")
    assert exc.value.code == 2


def test_bad_run_id_is_an_infrastructure_error():
    with pytest.raises(SystemExit) as exc:
        cli.check_run("r_UPPER1")
    assert exc.value.code == 2
    cli.check_run("r_abc234")


def test_targets_files(tmp_path):
    doc = {"schema": "iav.bench-targets.v1", "run": "r_abc234", "expiresAt": "2026-12-07T12:00:00Z",
           "targets": [{"url": "http://127.0.0.1:41200/", "host": "127.0.0.1", "port": 41200},
                       {"url": None, "host": "127.0.0.1", "port": 41201}]}
    js, txt = cli.write_targets(doc, tmp_path / "r_abc234")
    assert json.loads(js.read_text(encoding="utf-8")) == doc
    assert txt.read_text(encoding="utf-8") == "http://127.0.0.1:41200/\n127.0.0.1:41201\n"
