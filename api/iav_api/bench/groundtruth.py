"""Effective ground truth for one lab variant (lab-format §5, §7), as a run snapshots it.

A control variant turns every `expected[]` entry not listed in its `keep` into a `mustNotReport` decoy at the
same location and keys, so a scanner that reports the fixed flaw on the control is caught (benchmark.md §1).
"""

from __future__ import annotations

import copy
from typing import Any

from .normalise import norm_cves, norm_cwes

KEY_FIELDS = ("cwe", "cves", "ruleIds", "anyCve")


def _location(entry: dict[str, Any]) -> dict[str, Any]:
    """`location`, with the decoy shorthand `path` folded in."""
    loc = dict(entry.get("location") or {})
    if entry.get("path") and "path" not in loc:
        loc["path"] = entry["path"]
    return loc


def _norm_entry(entry: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(entry)
    out.pop("path", None)
    out["location"] = _location(entry)
    out["cwe"] = norm_cwes(entry.get("cwe"))
    out["cves"] = norm_cves(entry.get("cves"))
    out["ruleIds"] = {k: list(v) for k, v in (entry.get("ruleIds") or {}).items()}
    return out


def effective(manifest: dict[str, Any], variant_id: str) -> dict[str, Any]:
    """{control, expected, mustNotReport, tolerate, allow} for this variant, with keys normalised."""
    variant = next((v for v in manifest.get("variants", []) if v.get("id") == variant_id), None) or {}
    control = bool(variant.get("control"))
    keep = set(variant.get("keep") or [])
    expected, decoys = [], []
    for e in manifest.get("expected", []):
        entry = _norm_entry(e)
        if control and e["id"] not in keep:
            decoys.append({
                "service": entry["service"],
                "location": entry["location"],
                "cwe": entry["cwe"],
                "cves": entry["cves"],
                "ruleIds": entry["ruleIds"],
                "note": f"patched control: expected entry {e['id']} is fixed in this variant",
                "fromExpected": e["id"],
            })
        else:
            expected.append(entry)
    decoys = [_norm_entry(d) for d in manifest.get("mustNotReport", [])] + decoys
    return {
        "control": control,
        "expected": expected,
        "mustNotReport": decoys,
        "tolerate": [_norm_entry(t) for t in manifest.get("tolerate", [])],
        "allow": [_norm_entry(a) for a in manifest.get("allow", [])],
    }
