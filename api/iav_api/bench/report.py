"""`iav.bench-report.v1`: the run's report as JSON and Markdown (benchmark.md §7). The same content as the Run
detail screen. Reports carry finding summaries and outcomes, never evidence: evidence can hold flags or other
secrets, and reports get shared (CI artifacts)."""

from __future__ import annotations

from typing import Any

from .matcher import Options, Result
from .normalise import Finding

SCHEMA = "iav.bench-report.v1"


def build(run: dict[str, Any], findings: list[Finding], result: Result, scored: dict[str, Any],
          flags_captured: list[dict[str, Any]], opts: Options, generated_at: str, iav_version: str) -> dict[str, Any]:
    by_index = {f.index: f for f in findings}
    truth = run["truth"]
    scanners: dict[str, dict[str, set]] = {}
    for f in findings:
        s = scanners.setdefault(f.tool or "unknown", {"versions": set(), "runTokens": set(), "adapters": set()})
        for key, value in (("versions", f.tool_version), ("runTokens", f.run_token), ("adapters", f.adapter)):
            if value:
                s[key].add(value)
    rows = []
    for r in result.findings:
        f = by_index[r["index"]]
        rows.append({
            **{k: v for k, v in r.items() if k != "index"},
            "index": f.index,
            "tool": f.tool, "title": f.title, "cwe": f.cwe, "cves": f.cves, "ruleId": f.rule_id,
            "target": {"host": f.host, "port": f.port},
            "location": {"httpMethod": f.http_method, "path": f.path, "parameter": f.param},
            "method": f.method, "confidence": f.confidence, "severity": f.severity,
        })
    fns = []
    for e in result.entries:
        if e["outcome"] != "fn":
            continue
        x = next(x for x in truth[e["instance"]]["expected"] if x["id"] == e["entry"])
        fns.append({"instance": e["instance"], "lab": e["lab"], "entry": x["id"], "title": x.get("title"),
                    "cwe": x.get("cwe"), "service": x["service"], "location": x.get("location") or {},
                    "severity": x.get("severity"), "detectableBy": x.get("detectableBy")})
    first_seen = sorted(f.first_seen for f in findings if f.first_seen)
    tp_seen = sorted(by_index[e["finding"]].first_seen for e in result.entries
                     if e["outcome"] != "fn" and by_index[e["finding"]].first_seen)
    return {
        "schema": SCHEMA,
        "generatedAt": generated_at,
        "iav": {"version": iav_version},
        "run": {k: run.get(k) for k in ("id", "suite", "mode", "status", "createdAt", "readyAt", "endedAt",
                                         "expiresAt", "endReason", "withControls", "timeoutMinutes")},
        "pins": run["pins"],
        "scanners": [{"tool": t, **{k: sorted(v) for k, v in s.items()}} for t, s in sorted(scanners.items())],
        "submissions": run.get("submissions", []),
        "options": {"strictCwe": opts.strict_cwe, "strictLocation": opts.strict_location,
                    "includeInfo": opts.include_info},
        **scored,
        "flagsCaptured": flags_captured,
        "timing": {"readyAt": run.get("readyAt"), "firstFindingAt": first_seen[0] if first_seen else None,
                   "firstTpAt": tp_seen[0] if tp_seen else None},
        "findings": rows,
        "falseNegatives": fns,
    }


def _cell(value: Any) -> str:
    if value is None or value == [] or value == "":
        return "–"
    if isinstance(value, list):
        value = ", ".join(str(v) for v in value)
    text = str(value).replace("\r", " ").replace("\n", " ")
    for ch, rep in (("\\", "\\\\"), ("|", "\\|"), ("<", "&lt;"), (">", "&gt;"), ("`", "\\`")):
        text = text.replace(ch, rep)
    return text[:200]


def _pct(v: float | None) -> str:
    return "–" if v is None else f"{v:.2f}"


def _table(head: list[str], rows: list[list[Any]]) -> list[str]:
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    out += ["| " + " | ".join(_cell(c) for c in row) + " |" for row in rows]
    return out + [""]


def _loc(loc: dict[str, Any]) -> str:
    parts = [loc.get("httpMethod") or loc.get("method"), loc.get("path")]
    param = loc.get("parameter") or loc.get("param")
    text = " ".join(p for p in parts if p) or "(service)"
    return f"{text} [{param if isinstance(param, str) else ', '.join(param)}]" if param else text


def markdown(rep: dict[str, Any]) -> str:
    m, run = rep["metrics"], rep["run"]
    lines = [f"# IAV benchmark report: run {run['id']} ({run['suite']})", ""]
    scanners = ", ".join(f"{s['tool']} {'/'.join(s['versions'])}".strip() for s in rep["scanners"]) or "none"
    lines += [f"Generated {rep['generatedAt']} by IAV {rep['iav']['version']}. Mode: {run['mode']}. "
              f"Status: {run['status']}. Scanners: {_cell(scanners)}.", ""]
    lines += _table(["Precision", "Recall", "F1", "TP", "FP (decoy + untriaged)", "FN", "Precision on decoys only"],
                    [[_pct(m["precision"]), _pct(m["recall"]), _pct(m["f1"]), m["tp"],
                      f"{m['fp']} ({m['fpDecoy']} + {m['fpUntriaged']})", m["fn"], _pct(m["precisionDecoysOnly"])]])
    w, d = m["weakerMatches"], m["duplicates"]
    lines += [f"- Weaker matches: {w['total']} (no parameter {w['noParameter']}, no HTTP method "
              f"{w['noHttpMethod']}), counted as TPs.",
              f"- Duplicates: {d['total']} (TP {d['tp']}, FP {d['fp']}), not counted again.",
              f"- Not scored: tolerated {m['tolerated']}, allowed or incidental {m['allowed']}, out of scope "
              f"{m['outOfScope']}, severity info {m['excludedInfo']}.",
              f"- Flags captured: {len(rep['flagsCaptured'])}.", ""]
    b = rep["breakdowns"]
    for title, key in (("By lab", "byLab"), ("By detection method", "byMethod"), ("By CWE", "byCwe"),
                       ("By severity", "bySeverity")):
        if b[key]:
            lines += [f"## {title}", ""]
            lines += _table(["", "TP", "FP", "FN", "Precision", "Recall"],
                            [[k, v["tp"], v["fp"], v["fn"], _pct(v["precision"]), _pct(v["recall"])]
                             for k, v in b[key].items()])
    if b["toolMethod"]:
        lines += ["## Tool × method", ""]
        lines += _table(["Tool", "Method", "TP", "FP", "Precision"],
                        [[r["tool"], r["method"], r["tp"], r["fp"], _pct(r["precision"])] for r in b["toolMethod"]])
    if rep["calibration"]:
        lines += ["## Confidence calibration", ""]
        lines += _table(["Confidence", "Matched", "FP", "Precision"],
                        [[c, v["matched"], v["fp"], _pct(v["precision"])] for c, v in rep["calibration"].items()])
    if rep["falseNegatives"]:
        lines += ["## False negatives", ""]
        lines += _table(["Lab", "Entry", "CWE", "Location", "Detectable by"],
                        [[f"{x['lab']} ({x['instance']})", x["entry"], x["cwe"], _loc(x["location"]),
                          x["detectableBy"]] for x in rep["falseNegatives"]])
    fps = [r for r in rep["findings"] if r["outcome"] in ("fp-decoy", "fp-untriaged")]
    if fps:
        lines += ["## False positives", ""]
        lines += _table(["#", "Outcome", "Lab", "Title", "CWE / CVE / rule", "Location", "Method", "Confidence",
                         "Decoy"],
                        [[r["index"], r["outcome"], r.get("lab"), r["title"], r["cwe"] or r["cves"] or r["ruleId"],
                          _loc(r["location"]), r["method"], r["confidence"], r.get("entry")] for r in fps])
    if rep["flagsCaptured"]:
        lines += ["## Flags captured", ""]
        lines += _table(["Lab", "Instance", "Flag", "Finding"],
                        [[x["lab"], x["instance"], x["flag"], x["finding"]] for x in rep["flagsCaptured"]])
    lines += ["## Pins", ""]
    lines += _table(["Lab", "Version", "Variant", "Instance", "Images"],
                    [[p["lab"], p["labVersion"], p["variant"] + (" (control)" if p.get("control") else ""),
                      p["instance"], [f"{i['service']}: {i['ref']}" for i in p.get("images", [])]]
                     for p in rep["pins"]])
    return "\n".join(lines).rstrip() + "\n"
