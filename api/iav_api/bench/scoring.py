"""Scoring (benchmark.md §5) over the matcher's result: counts, precision/recall/F1, weaker matches, duplicates,
breakdowns and confidence calibration. TPs and FPs are counted once per entry or FP group (benchmark-boxes F6);
duplicates are their own metric."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

from .matcher import Result
from .normalise import CONFIDENCES, Finding


def _ratio(num: int, den: int) -> float | None:
    return round(num / den, 4) if den else None


def _prf(tp: int, fp: int, fn: int) -> dict[str, Any]:
    p, r = _ratio(tp, tp + fp), _ratio(tp, tp + fn)
    if p is None or r is None:
        f1 = None
    else:
        f1 = round(2 * p * r / (p + r), 4) if p + r else 0.0
    return {"precision": p, "recall": r, "f1": f1}


def score(result: Result, findings: list[Finding], truth: dict[str, dict[str, Any]]) -> dict[str, Any]:
    by_index = {f.index: f for f in findings}
    outcomes = Counter(r["outcome"] for r in result.findings)
    dup = Counter(r["duplicateKind"] for r in result.findings if r["outcome"] == "duplicate")
    entries = result.entries
    tp_entries = [e for e in entries if e["outcome"] in ("tp", "tp-weaker")]
    fn_entries = [e for e in entries if e["outcome"] == "fn"]
    tp, fn = len(tp_entries), len(fn_entries)
    fp_decoy, fp_untriaged = outcomes["fp-decoy"], outcomes["fp-untriaged"]
    fp = fp_decoy + fp_untriaged
    weaker = Counter(reason for e in tp_entries for reason in e.get("weaker", []))

    metrics: dict[str, Any] = {
        "findings": len(result.findings),
        "inScope": len(result.findings) - outcomes["out-of-scope"],
        "outOfScope": outcomes["out-of-scope"],
        "excludedInfo": outcomes["excluded"],
        "tp": tp,
        "fn": fn,
        "fp": fp,
        "fpDecoy": fp_decoy,
        "fpUntriaged": fp_untriaged,
        "tolerated": outcomes["tolerated"],
        "allowed": outcomes["allowed"],
        "weakerMatches": {"total": sum(1 for e in tp_entries if e.get("weaker")),
                          "noParameter": weaker["parameter"], "noHttpMethod": weaker["httpMethod"]},
        "duplicates": {"total": sum(dup.values()), "tp": dup["tp"],
                       "fp": dup["fp-decoy"] + dup["fp-untriaged"]},
        **_prf(tp, fp, fn),
        "precisionDecoysOnly": _ratio(tp, tp + fp_decoy),
    }

    # --- breakdowns ---
    def bucket() -> dict[str, int]:
        return {"tp": 0, "fn": 0, "fp": 0}

    by_lab: dict[str, dict[str, int]] = defaultdict(bucket)
    by_category: dict[str, dict[str, int]] = defaultdict(bucket)
    by_cwe: dict[str, dict[str, int]] = defaultdict(bucket)
    by_method: dict[str, dict[str, int]] = defaultdict(bucket)
    by_severity: dict[str, dict[str, int]] = defaultdict(bucket)
    tool_method: dict[tuple[str, str], dict[str, int]] = defaultdict(lambda: {"tp": 0, "fp": 0})

    def entry_of(e: dict[str, Any]) -> dict[str, Any]:
        return next(x for x in truth[e["instance"]]["expected"] if x["id"] == e["entry"])

    for e in entries:
        kind = "fn" if e["outcome"] == "fn" else "tp"
        gt = truth[e["instance"]]
        x = entry_of(e)
        by_lab[gt.get("lab") or "?"][kind] += 1
        by_category[gt.get("category") or "?"][kind] += 1
        by_cwe[(x.get("cwe") or ["none"])[0]][kind] += 1
        by_severity[x.get("severity") or "?"][kind] += 1
        if kind == "tp":
            f = by_index[e["finding"]]
            by_method[f.method or "?"]["tp"] += 1
            tool_method[(f.tool or "?", f.method or "?")]["tp"] += 1
        else:
            for m in x.get("detectableBy") or ["?"]:
                by_method[m]["fn"] += 1
    for r in result.findings:
        if r["outcome"] not in ("fp-decoy", "fp-untriaged"):
            continue
        f = by_index[r["index"]]
        gt = truth[r["instance"]]
        by_lab[gt.get("lab") or "?"]["fp"] += 1
        by_category[gt.get("category") or "?"]["fp"] += 1
        by_cwe[(f.cwe or ["none"])[0]]["fp"] += 1
        by_method[f.method or "?"]["fp"] += 1
        by_severity[f.severity or "?"]["fp"] += 1
        tool_method[(f.tool or "?", f.method or "?")]["fp"] += 1

    def with_prf(d: dict[str, dict[str, int]]) -> dict[str, dict[str, Any]]:
        return {k: {**v, **_prf(v["tp"], v["fp"], v["fn"])} for k, v in sorted(d.items())}

    breakdowns = {
        "byLab": with_prf(by_lab),
        "byCategory": with_prf(by_category),
        "byCwe": with_prf(by_cwe),
        "byMethod": with_prf(by_method),
        "bySeverity": with_prf(by_severity),
        "toolMethod": [{"tool": t, "method": m, **v, "precision": _ratio(v["tp"], v["tp"] + v["fp"])}
                       for (t, m), v in sorted(tool_method.items())],
    }

    # --- confidence calibration: precision per reported confidence, over every matched or FP finding ---
    calib: dict[str, dict[str, int]] = {c: {"matched": 0, "fp": 0} for c in (*reversed(CONFIDENCES), "unknown")}
    for r in result.findings:
        o = r["outcome"]
        kind = "matched" if o in ("tp", "tp-weaker") or (o == "duplicate" and r["duplicateKind"] == "tp") else \
            "fp" if o in ("fp-decoy", "fp-untriaged") or (o == "duplicate" and r["duplicateKind"] != "tp") else None
        if kind:
            conf = by_index[r["index"]].confidence
            calib[conf if conf in CONFIDENCES else "unknown"][kind] += 1
    calibration = {c: {**v, "precision": _ratio(v["matched"], v["matched"] + v["fp"])} for c, v in calib.items()
                   if v["matched"] or v["fp"]}

    return {"metrics": metrics, "breakdowns": breakdowns, "calibration": calibration}
