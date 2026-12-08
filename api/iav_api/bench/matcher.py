"""The matcher (benchmark.md §4): every in-scope finding ends in one of three outcomes (D1-15) — matched,
false positive, or tolerated/incidental — and every expected entry is a TP or an FN.

Outcomes per finding:

- `tp`, `tp-weaker`: the finding that stands for an expected entry. Weaker means it lacked the parameter or
  the HTTP method the entry sets (counted, flagged, shown separately). Exact matches are assigned first; a
  weaker match only takes an entry no finding matches exactly (Cameron, 2A review).
- `duplicate`: a further finding in a group that already has one, TP or FP (benchmark-boxes F6, decided for
  2A on 2026-12-06). `duplicateOf` names the finding that counts and `duplicateKind` the group's outcome.
- `fp-decoy`: matched a `mustNotReport` entry (control decoys included), or a `tolerate` entry above its
  `maxConfidence`. Confirmed: it can't be triaged as valid.
- `fp-untriaged`: matched nothing.
- `tolerated`, `allowed`: not scored either way.
- `out-of-scope`: the target isn't one of the run's services (never an FP).
- `excluded`: severity `info`, left out by default.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .normalise import Finding, confidence_rank

MATCHED = ("tp", "tp-weaker")
FALSE_POSITIVE = ("fp-decoy", "fp-untriaged")
NOT_SCORED = ("tolerated", "allowed")


@dataclass
class Options:
    strict_cwe: bool = False        # the spec's CWE-only rule: no CVE keys, no rule-ID fallback
    strict_location: bool = False   # a weaker match is no match
    include_info: bool = False      # score severity-info findings too


@dataclass
class Target:
    instance: str
    service: str
    port: int | None = None
    hosts: tuple[str, ...] = ("127.0.0.1", "localhost")
    names: tuple[str, ...] = ()     # host names that resolve to this service whatever the port


@dataclass
class Result:
    findings: list[dict[str, Any]] = field(default_factory=list)   # one per finding, in index order
    entries: list[dict[str, Any]] = field(default_factory=list)    # one per expected entry: TP or FN


# --- targets -------------------------------------------------------------------------------------------
def resolve_target(f: Finding, targets: list[Target]) -> Target | None:
    host = (f.host or "").strip().lower().strip("[]")
    if not host:
        return None
    for t in targets:
        if host in t.names:
            return t
    for t in targets:
        if host in t.hosts and f.port is not None and f.port == t.port:
            return t
    return None


# --- keys ----------------------------------------------------------------------------------------------
def keys_meet(entry: dict[str, Any], f: Finding, opts: Options) -> bool:
    """CVE/CWE first (D1-16): the normalised key sets intersect."""
    if set(entry.get("cwe") or []) & set(f.cwe):
        return True
    if opts.strict_cwe:
        return False
    if set(entry.get("cves") or []) & set(f.cves):
        return True
    return bool(entry.get("anyCve")) and bool(f.cves)


def rule_meets(entry: dict[str, Any], f: Finding, opts: Options) -> bool:
    """The per-scanner rule-ID aliases, tried only as a fallback."""
    if opts.strict_cwe or not f.rule_id or not f.tool:
        return False
    return f.rule_id in (entry.get("ruleIds") or {}).get(f.tool, [])


# --- locations -----------------------------------------------------------------------------------------
def path_matches(pattern: str, path: str) -> bool:
    """`{name}` matches one segment; a trailing `/**` matches the path before it and everything below it,
    whole segments only (lab-format §7.1)."""
    pat = [s for s in pattern.split("/") if s != ""]
    segs = [s for s in path.split("/") if s != ""]
    prefix = bool(pat) and pat[-1] == "**"
    if prefix:
        pat = pat[:-1]
        if len(segs) < len(pat):
            return False
        segs = segs[: len(pat)]
    elif len(segs) != len(pat):
        return False
    for p, s in zip(pat, segs, strict=True):
        if p.startswith("{") and p.endswith("}") and len(p) > 2:
            continue
        if p != s:
            return False
    return True


def location_match(loc: dict[str, Any] | None, f: Finding) -> tuple[bool, int, list[str]]:
    """(matches, specificity, weaker reasons). Specificity: 2 parameter, 1 path, 0 service."""
    loc = loc or {}
    weaker: list[str] = []
    specificity = 0
    path = loc.get("path")
    if path:
        if f.path is None or not path_matches(path, f.path):
            return False, 0, []
        specificity = 1
        params = loc.get("param")
        if params:
            specificity = 2
            names = [params] if isinstance(params, str) else list(params)
            if f.param is None:
                weaker.append("parameter")
            else:
                header = loc.get("paramIn") == "header"
                fp = f.param.lower() if header else f.param
                if fp not in ([n.lower() for n in names] if header else names):
                    return False, 0, []
    method = loc.get("method")
    if method and method != "ANY":
        if f.http_method is None:
            weaker.append("httpMethod")
        elif f.http_method != method:
            return False, 0, []
    return True, specificity, weaker


def _entry_label(kind: str, entry: dict[str, Any], index: int) -> str:
    if entry.get("id"):
        return entry["id"]
    if entry.get("fromExpected"):
        return f"control:{entry['fromExpected']}"
    return f"{kind}[{index}]"


def _method_ok(entry: dict[str, Any], f: Finding, rule: str) -> bool:
    """`methods` on decoys is optional (default: any); on `tolerate` it's required and must list f.method."""
    methods = entry.get("methods") or []
    if rule == "optional":
        return not methods or f.method in methods
    if rule == "required":
        return f.method in methods
    return True


def _first_hit(entries: list[dict[str, Any]], f: Finding, service: str, opts: Options,
               methods: str = "ignore") -> tuple[int, dict[str, Any], list[str]] | None:
    """The first entry for `service` that meets `f` by CVE/CWE and location; failing that, by rule ID."""
    for meets in (keys_meet, rule_meets):
        for i, e in enumerate(entries):
            if e.get("service") != service or not meets(e, f, opts) or not _method_ok(e, f, methods):
                continue
            ok, _spec, weaker = location_match(e.get("location"), f)
            if ok:
                return i, e, weaker
    return None


def _primary_key(f: Finding) -> str | None:
    if f.cves:
        return f.cves[0]
    if f.cwe:
        return f.cwe[0]
    return f.rule_id


# --- the match -----------------------------------------------------------------------------------------
def match(findings: list[Finding], targets: list[Target], truth: dict[str, dict[str, Any]],
          opts: Options | None = None) -> Result:
    """`truth` maps an instance id to its effective ground truth (groundtruth.effective) plus `lab`."""
    opts = opts or Options()
    out: dict[int, dict[str, Any]] = {}
    unmatched: list[tuple[Finding, Target]] = []
    # Per finding that meets an entry: its exact candidates and its weaker ones, each as
    # (-specificity, entry index, weaker reasons), so min() picks the most specific entry, then the earliest.
    candidates: list[tuple[Finding, Target, list[tuple], list[tuple]]] = []

    for f in findings:
        rec: dict[str, Any] = {"index": f.index}
        out[f.index] = rec
        t = resolve_target(f, targets)
        if t is None:
            rec["outcome"] = "out-of-scope"
            continue
        rec.update(instance=t.instance, lab=truth[t.instance].get("lab"), service=t.service)
        if f.severity == "info" and not opts.include_info:
            rec["outcome"] = "excluded"
            continue
        gt = truth[t.instance]
        expected = gt["expected"]
        # Step 2: candidates by CVE/CWE; only if there are none, by rule ID.
        cands = [i for i, e in enumerate(expected) if e["service"] == t.service and keys_meet(e, f, opts)]
        if not cands:
            cands = [i for i, e in enumerate(expected) if e["service"] == t.service and rule_meets(e, f, opts)]
        # Step 3: location. A weaker match lacks the parameter or HTTP method the entry sets.
        exact: list[tuple] = []
        weak: list[tuple] = []
        for i in cands:
            ok, spec, weaker = location_match(expected[i].get("location"), f)
            if not ok:
                continue
            if not weaker:
                exact.append((-spec, i, []))
            elif not opts.strict_location:
                weak.append((-spec, i, weaker))
        if not exact and not weak:
            unmatched.append((f, t))
            continue
        candidates.append((f, t, exact, weak))

    # Step 4, assignment in two passes (Cameron, 2A review 2026-12-08: exact matches win).
    # Pass 1: every finding with an exact match goes to its most specific exact entry, then the earliest.
    tp_groups: dict[tuple[str, int], list[tuple[Finding, list[str]]]] = {}
    for f, t, exact, _weak in candidates:
        if exact:
            _, ei, _ = min(exact, key=lambda c: c[:2])
            tp_groups.setdefault((t.instance, ei), []).append((f, []))
    # Pass 2: findings with only weaker matches, and only for entries pass 1 left unmatched (most specific,
    # then earliest), so a weaker match never takes an entry from an exact one. A finding whose weaker entries
    # were all matched exactly is a duplicate of the most specific of them. Pass 2 looks only at what pass 1
    # matched, so the entry a weaker finding goes to doesn't depend on the other weaker findings or their order.
    exactly_matched = set(tp_groups)
    for f, t, exact, weak in candidates:
        if exact:
            continue
        free = [c for c in weak if (t.instance, c[1]) not in exactly_matched]
        _, ei, weaker = min(free or weak, key=lambda c: c[:2])
        tp_groups.setdefault((t.instance, ei), []).append((f, weaker))

    # One finding counts per entry: an exact one if there is one, then the earliest. The rest are duplicates.
    matched_entries: dict[tuple[str, int], dict[str, Any]] = {}
    for (iid, ei), hits in tp_groups.items():
        rep_f, rep_weaker = min(hits, key=lambda h: (bool(h[1]), h[0].index))
        entry = truth[iid]["expected"][ei]
        out[rep_f.index].update(outcome="tp-weaker" if rep_weaker else "tp", entry=entry["id"])
        if rep_weaker:
            out[rep_f.index]["weaker"] = rep_weaker
        for f, _weaker in hits:
            if f is not rep_f:
                out[f.index].update(outcome="duplicate", duplicateKind="tp", duplicateOf=rep_f.index,
                                    entry=entry["id"])
        matched_entries[(iid, ei)] = {"finding": rep_f.index, "weaker": rep_weaker, "duplicates": len(hits) - 1}

    # Step 5: unmatched findings, in order: decoys, tolerate, allow, else untriaged. FPs are grouped (F6).
    fp_seen: dict[tuple, int] = {}
    for f, t in sorted(unmatched, key=lambda p: p[0].index):
        gt = truth[t.instance]
        rec = out[f.index]
        group: tuple | None = None
        hit = _first_hit(gt["mustNotReport"], f, t.service, opts, methods="optional")
        if hit:
            i, e, _ = hit
            rec.update(outcome="fp-decoy", entry=_entry_label("mustNotReport", e, i))
            group = ("decoy", t.instance, "mustNotReport", i)
        else:
            hit = _first_hit(gt["tolerate"], f, t.service, opts, methods="required")
            if hit:
                i, e, _ = hit
                rank, ceiling = confidence_rank(f.confidence), confidence_rank(e.get("maxConfidence"))
                if rank is not None and ceiling is not None and rank <= ceiling:
                    rec.update(outcome="tolerated", entry=f"tolerate[{i}]")
                else:
                    rec.update(outcome="fp-decoy", entry=f"tolerate[{i}]", reason="above maxConfidence")
                    group = ("decoy", t.instance, "tolerate", i)
            else:
                hit = _first_hit(gt["allow"], f, t.service, opts)
                if hit:
                    rec.update(outcome="allowed", entry=f"allow[{hit[0]}]")
                else:
                    rec["outcome"] = "fp-untriaged"
                    group = ("untriaged", t.instance, t.service, f.http_method, f.path, f.param, _primary_key(f))
        if group is not None:
            if group in fp_seen:
                kind = rec["outcome"]
                rec.update(outcome="duplicate", duplicateKind=kind, duplicateOf=fp_seen[group])
            else:
                fp_seen[group] = f.index

    entries = []
    for iid in truth:
        for ei, e in enumerate(truth[iid]["expected"]):
            m = matched_entries.get((iid, ei))
            entries.append({
                "instance": iid, "lab": truth[iid].get("lab"), "entry": e["id"], "service": e["service"],
                "outcome": ("tp-weaker" if m["weaker"] else "tp") if m else "fn",
                **({"finding": m["finding"], "duplicates": m["duplicates"]} if m else {}),
                **({"weaker": m["weaker"]} if m and m["weaker"] else {}),
            })
    return Result(findings=[out[k] for k in sorted(out)], entries=entries)
