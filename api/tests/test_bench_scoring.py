"""Slice 2A: scoring (benchmark.md §5) and the Markdown report."""

from iav_api.bench.matcher import Options, Target, match
from iav_api.bench.normalise import Finding
from iav_api.bench.report import _cell, build, markdown
from iav_api.bench.scoring import score

GT = {"lab": "lab-a", "category": "web", "control": False, "tolerate": [],
      "allow": [{"service": "web", "cwe": ["CWE-200"], "location": {}}],
      "mustNotReport": [{"service": "web", "cwe": ["CWE-89"], "location": {"path": "/safe"}}],
      "expected": [
          {"id": "sqli", "cwe": ["CWE-89"], "service": "web", "severity": "high", "detectableBy": ["remote-check"],
           "location": {"method": "POST", "path": "/login", "param": "u"}},
          {"id": "xss", "cwe": ["CWE-79"], "service": "web", "severity": "medium",
           "detectableBy": ["remote-check", "authenticated"], "location": {"path": "/q", "param": "s"}},
      ]}


def F(path, cwe, param=None, http=None, conf="probable", method="remote-check", tool="kanine", sev="high"):
    return Finding(adapter="t", host="127.0.0.1", port=41200, path=path, cwe=[cwe], param=param, http_method=http,
                   confidence=conf, method=method, tool=tool, severity=sev, title=f"{cwe} at {path}")


def scored(*findings):
    for i, f in enumerate(findings):
        f.index = i
    result = match(list(findings), [Target("aaaaaa", "web", 41200)], {"aaaaaa": GT}, Options())
    return result, score(result, list(findings), {"aaaaaa": GT})


def test_counts_metrics_and_breakdowns():
    _r, s = scored(
        F("/login", "CWE-89", "u", conf="confirmed"),             # TP, exact
        F("/login", "CWE-89", "u", "POST", conf="confirmed"),     # duplicate TP
        F("/safe", "CWE-89", conf="possible"),                     # FP decoy
        F("/safe", "CWE-89", conf="possible"),                     # duplicate FP
        F("/other", "CWE-22", conf="probable", method="banner"),   # FP untriaged
        F("/", "CWE-200", sev="low"),                              # allowed
        F("/", "CWE-200", sev="info"),                             # excluded
    )
    m = s["metrics"]
    assert (m["tp"], m["fn"], m["fp"], m["fpDecoy"], m["fpUntriaged"]) == (1, 1, 2, 1, 1)
    assert (m["allowed"], m["excludedInfo"], m["tolerated"], m["outOfScope"]) == (1, 1, 0, 0)
    assert m["duplicates"] == {"total": 2, "tp": 1, "fp": 1}
    # the exact finding (index 1) stands for the entry, so it isn't a weaker match
    assert m["weakerMatches"] == {"total": 0, "noParameter": 0, "noHttpMethod": 0}
    assert (m["precision"], m["recall"], m["f1"], m["precisionDecoysOnly"]) == (0.3333, 0.5, 0.4, 0.5)
    b = s["breakdowns"]
    assert b["byLab"]["lab-a"]["tp"] == 1 and b["byLab"]["lab-a"]["fp"] == 2 and b["byLab"]["lab-a"]["fn"] == 1
    assert b["byCwe"]["CWE-89"] == {"tp": 1, "fn": 0, "fp": 1, "precision": 0.5, "recall": 1.0, "f1": 0.6667}
    assert b["byCwe"]["CWE-79"]["fn"] == 1 and b["byCwe"]["CWE-22"]["fp"] == 1
    # FN counted under every method the entry is detectable by
    assert b["byMethod"]["authenticated"] == {"tp": 0, "fn": 1, "fp": 0, "precision": None, "recall": 0.0,
                                              "f1": None}
    assert b["byMethod"]["banner"]["fp"] == 1
    assert {(r["tool"], r["method"]): (r["tp"], r["fp"]) for r in b["toolMethod"]} == {
        ("kanine", "remote-check"): (1, 1), ("kanine", "banner"): (0, 1)}
    # calibration counts every matched or FP finding, duplicates included
    assert s["calibration"] == {"confirmed": {"matched": 2, "fp": 0, "precision": 1.0},
                                "probable": {"matched": 0, "fp": 1, "precision": 0.0},
                                "possible": {"matched": 0, "fp": 2, "precision": 0.0}}


def test_weaker_matches_are_counted_and_nothing_found_scores_none():
    _r, s = scored(F("/login", "CWE-89"))
    assert s["metrics"]["weakerMatches"] == {"total": 1, "noParameter": 1, "noHttpMethod": 1}
    _r, s = scored()
    assert (s["metrics"]["precision"], s["metrics"]["recall"], s["metrics"]["f1"]) == (None, 0.0, None)


def test_markdown_report_escapes_scanner_text():
    findings = [F("/other", "CWE-22")]
    findings[0].title = "evil | <script>alert(1)</script>\nnext"
    findings[0].index = 0
    result = match(findings, [Target("aaaaaa", "web", 41200)], {"aaaaaa": GT}, Options())
    run = {"id": "r_abcdef", "suite": "web-core", "mode": "external", "status": "ready", "truth": {"aaaaaa": GT},
           "pins": [{"lab": "lab-a", "labVersion": "1.0.0", "variant": "vulnerable", "control": False,
                     "instance": "aaaaaa", "images": [{"service": "web", "ref": "x@sha256:" + "d" * 64}]}]}
    rep = build(run, findings, result, score(result, findings, {"aaaaaa": GT}), [], Options(), "2026-12-06T00:00:00Z",
                "test")
    md = markdown(rep)
    assert "<script>" not in md and "evil \\| &lt;script&gt;" in md and "\nnext" not in md
    assert "## False negatives" in md and "## False positives" in md and "## Pins" in md
    assert [x["entry"] for x in rep["falseNegatives"]] == ["sqli", "xss"]
    assert _cell(None) == "–" and _cell(["a", "b"]) == "a, b"
