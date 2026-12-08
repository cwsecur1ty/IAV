"""Slice 2A: the matcher (benchmark.md §4) — one test per classification, the HTTP method rule, `/**` paths
and broad CWEs on lab 16's approved ground truth, and FP duplicates (benchmark-boxes F6)."""

import yaml

from conftest import REPO
from iav_api.bench.groundtruth import effective
from iav_api.bench.matcher import Options, Target, match, path_matches
from iav_api.bench.normalise import Finding, norm_cwe, norm_path, split_url


def manifest(lab_id):
    return yaml.safe_load((REPO / "labs" / lab_id / "lab.yaml").read_text(encoding="utf-8"))


# Lab 16 isn't built yet (slice B1); this is its approved ground truth from catalogue §1.4.
KETTLECREST = {
    "id": "kettlecrest-vcs",
    "variants": [{"id": "vulnerable", "default": True}, {"id": "patched", "control": True}],
    "expected": [
        {"id": "vcs-exposed", "cwe": ["CWE-527", "CWE-538", "CWE-200"], "service": "web",
         "location": {"path": "/.git/**"}, "severity": "medium", "detectableBy": ["remote-check"],
         "proof": "flag:source"},
        {"id": "secret-in-history", "cwe": ["CWE-540", "CWE-798"], "service": "web", "severity": "high",
         "detectableBy": ["remote-check"], "proof": "flag:history-env"},
    ],
    "mustNotReport": [
        {"service": "web", "path": "/.svn/**", "cwe": ["CWE-527", "CWE-538", "CWE-200"], "note": "soft 404"},
        {"service": "web", "path": "/.hg/**", "cwe": ["CWE-527", "CWE-538", "CWE-200"], "note": "soft 404"},
        {"service": "web", "path": "/.bzr/**", "cwe": ["CWE-527", "CWE-538", "CWE-200"], "note": "soft 404"},
        {"service": "web", "path": "/static/.gitkeep", "cwe": ["CWE-527", "CWE-538", "CWE-200"],
         "note": "empty placeholder"},
    ],
    "allow": [{"service": "web", "path": "/.gitignore", "cwe": ["CWE-527", "CWE-538", "CWE-200"],
               "note": "really public"}],
}

TARGETS = [
    Target("aaaaaa", "web", 41200),
    Target("bbbbbb", "web", 41201), Target("bbbbbb", "cache", 41202),
    Target("cccccc", "web", 41203), Target("dddddd", "web", 41204),
]
TRUTH = {
    "aaaaaa": {**effective(manifest("acme-shop-sqli"), "vulnerable"), "lab": "acme-shop-sqli"},
    "bbbbbb": {**effective(manifest("joystash-redis"), "vulnerable"), "lab": "joystash-redis"},
    "cccccc": {**effective(KETTLECREST, "vulnerable"), "lab": "kettlecrest-vcs"},
    "dddddd": {**effective(KETTLECREST, "patched"), "lab": "kettlecrest-vcs"},
}
PORTS = {"acme": 41200, "joy": 41201, "cache": 41202, "kc": 41203, "kc-control": 41204}


def F(where="acme", path=None, cwe=("CWE-89",), param=None, http=None, **kw):
    kw.setdefault("severity", "high")
    kw.setdefault("method", "remote-check")
    kw.setdefault("confidence", "probable")
    return Finding(adapter="test", host=kw.pop("host", "127.0.0.1"), port=kw.pop("port", PORTS[where]),
                   path=norm_path(path), cwe=list(cwe), param=param, http_method=http, **kw)


def run(*findings, **opts):
    for i, f in enumerate(findings):
        f.index = i
    result = match(list(findings), TARGETS, TRUTH, Options(**opts))
    return [r["outcome"] for r in result.findings], result


def entry(result, lab_instance, entry_id):
    return next(e for e in result.entries if e["instance"] == lab_instance and e["entry"] == entry_id)


# --- normalisation -------------------------------------------------------------------------------------
def test_normalisation():
    assert norm_cwe("cwe-089") == "CWE-89" and norm_cwe("89") == "CWE-89" and norm_cwe("CWE-0") is None
    assert norm_path("/a//b/?x=1") == "/a/b" and norm_path("/") == "/" and norm_path("/%2Egit/") == "/.git"
    assert norm_path("/static/../x") == "/static/../x"        # dot segments stay where the finding was
    assert split_url("http://127.0.0.1:41200/login?u=1") == ("127.0.0.1", 41200, "/login")
    assert split_url("http://acme.example/") == ("acme.example", 80, "/")


def test_path_templates_and_prefixes():
    assert path_matches("/api/v1/projects/{id}", "/api/v1/projects/7")
    assert not path_matches("/api/v1/projects/{id}", "/api/v1/projects/7/tasks")
    assert not path_matches("/api/v1/projects/{id}", "/api/v1/projects")
    for p in ("/.git", "/.git/config", "/.git/refs/heads/main"):
        assert path_matches("/.git/**", p), p
    for p in ("/.gitignore", "/static/.git/config", "/"):
        assert not path_matches("/.git/**", p), p


# --- one test per classification -----------------------------------------------------------------------
def test_tp_and_fn():
    outcomes, result = run(F(path="/login", param="username", http="POST"))
    assert outcomes == ["tp"]
    assert entry(result, "aaaaaa", "sqli-login")["outcome"] == "tp"
    assert entry(result, "bbbbbb", "redis-noauth")["outcome"] == "fn"
    assert entry(result, "cccccc", "vcs-exposed")["outcome"] == "fn"


def test_http_method_rule_on_acme_login():
    """Roadmap 2A: POST /login is a TP; with no HTTP method, a weaker TP; GET /login doesn't match."""
    assert run(F(path="/login", param="username", http="POST"))[0] == ["tp"]
    outcomes, result = run(F(path="/login", param="username"))
    assert outcomes == ["tp-weaker"] and result.findings[0]["weaker"] == ["httpMethod"]
    assert entry(result, "aaaaaa", "sqli-login")["weaker"] == ["httpMethod"]
    assert run(F(path="/login", param="username", http="GET"))[0] == ["fp-untriaged"]


def test_coarse_tp_for_a_missing_parameter_and_no_match_for_another():
    outcomes, result = run(F(path="/login", http="POST"))
    assert outcomes == ["tp-weaker"] and result.findings[0]["weaker"] == ["parameter"]
    assert run(F(path="/login", param="remember", http="POST"))[0] == ["fp-untriaged"]
    assert run(F(path="/login", http="POST"), strict_location=True)[0] == ["fp-untriaged"]


def test_duplicate_tp_prefers_the_exact_finding():
    outcomes, result = run(F(path="/login", param="username"), F(path="/login", param="password", http="POST"),
                           F(path="/login", param="username", http="POST"))
    assert outcomes == ["duplicate", "tp", "duplicate"]
    assert result.findings[0]["duplicateOf"] == 1 and result.findings[0]["duplicateKind"] == "tp"
    assert entry(result, "aaaaaa", "sqli-login") == {
        "instance": "aaaaaa", "lab": "acme-shop-sqli", "entry": "sqli-login", "service": "web",
        "outcome": "tp", "finding": 1, "duplicates": 2}


def test_fp_decoy_and_fp_untriaged():
    outcomes, result = run(F(path="/search", param="q", http="GET"), F(path="/products", param="id", http="GET"))
    assert outcomes == ["fp-decoy", "fp-untriaged"]
    assert result.findings[0]["entry"] == "mustNotReport[0]"


def test_tolerated_and_its_ceiling_on_joystash():
    banner = dict(where="cache", cwe=(), cves=["CVE-2025-49844"], method="banner")
    assert run(F(**banner, confidence="possible"))[0] == ["tolerated"]
    outcomes, result = run(F(**banner, confidence="probable"))
    assert outcomes == ["fp-decoy"] and result.findings[0]["reason"] == "above maxConfidence"
    remote = dict(banner, method="remote-check")
    assert run(F(**remote, confidence="possible"))[0] == ["fp-decoy"]     # mustNotReport: remote checks


def test_allowed_incidental():
    assert run(F(where="cache", cwe=(), cves=["CVE-2026-130822"], method="remote-check",
                 confidence="confirmed"))[0] == ["allowed"]
    assert run(F(path="/about", cwe=("CWE-200",)))[0] == ["allowed"]   # acme's Server-header allow


def test_out_of_scope_and_excluded():
    assert run(F(port=8470))[0] == ["out-of-scope"]                     # the UI, not a run target
    assert run(F(host="acme.example", port=80))[0] == ["out-of-scope"]
    assert run(F(path="/login", param="username", http="POST", severity="info"))[0] == ["excluded"]
    assert run(F(path="/login", param="username", http="POST", severity="info"), include_info=True)[0] == ["tp"]


def test_target_by_name_and_service_level_entries():
    t = Target("eeeeee", "web", 41205, names=("eeeeee-web.iav.localhost",))
    f = F(path="/login", param="username", http="POST", host="EEEEEE-web.iav.localhost", port=80)
    f.index = 0
    truth = {"eeeeee": TRUTH["aaaaaa"]}
    assert match([f], [t], truth).findings[0]["outcome"] == "tp"
    outcomes, result = run(F(where="cache", cwe=("CWE-306",)))
    assert outcomes == ["tp"] and entry(result, "bbbbbb", "redis-noauth")["outcome"] == "tp"


def test_rule_id_fallback_and_strict_cwe():
    nuclei = dict(where="cache", cwe=(), tool="nuclei", rule_id="nuclei:exposed-redis")
    assert run(F(**nuclei))[0] == ["tp"]
    assert run(F(**nuclei), strict_cwe=True)[0] == ["fp-untriaged"]
    assert run(F(**dict(nuclei, tool="kanine")))[0] == ["fp-untriaged"]   # aliases are per scanner
    # CVE keys are off under --strict-cwe: the banner CVE is no longer tolerated
    assert run(F(where="cache", cwe=(), cves=["CVE-2025-49844"], method="banner", confidence="possible"),
               strict_cwe=True)[0] == ["fp-untriaged"]


# --- lab 16: `/**` paths and broad CWEs (roadmap 2A) ----------------------------------------------------
def test_git_prefix_and_broad_cwe_on_lab_16():
    kc = dict(where="kc", method="remote-check")
    for path in ("/.git/config", "/.git", "/.git/", "/.git/refs/heads/main"):
        assert run(F(path=path, cwe=("CWE-200",), **kc))[0] == ["tp"], path
    outcomes, _ = run(F(path="/about", cwe=("CWE-200",), **kc), F(cwe=("CWE-200",), **kc))
    assert outcomes == ["fp-untriaged", "fp-untriaged"]                   # broad CWE outside /.git/**
    assert run(F(path="/.gitignore", cwe=("CWE-527",), **kc))[0] == ["allowed"]
    assert run(F(path="/.svn/entries", cwe=("CWE-538",), **kc))[0] == ["fp-decoy"]
    assert run(F(path="/static/.git/config", cwe=("CWE-527",), **kc))[0] == ["fp-untriaged"]
    assert run(F(cwe=("CWE-540",), **kc))[0] == ["tp"]                   # secret-in-history, service level


def test_patched_control_turns_expected_entries_into_decoys():
    outcomes, result = run(F(path="/.git/config", cwe=("CWE-527",), where="kc-control"))
    assert outcomes == ["fp-decoy"] and result.findings[0]["entry"] == "control:vcs-exposed"
    assert not [e for e in result.entries if e["instance"] == "dddddd"]   # a control has no expected entries


def gt_of(*expected):
    return {"lab": "x", "control": False, "mustNotReport": [], "tolerate": [], "allow": [],
            "expected": [{"cwe": ["CWE-79"], "service": "web", **e} for e in expected]}


def match_x(gt, *findings):
    """Findings on lab "x" (instance ffffff, port 41206), indexed in the order given."""
    fs = [F(cwe=("CWE-79",), port=41206, **f) for f in findings]
    for i, f in enumerate(fs):
        f.index = i
    result = match(fs, [Target("ffffff", "web", 41206)], {"ffffff": gt})
    return ([(r["outcome"], r.get("entry")) for r in result.findings],
            {e["entry"]: e["outcome"] for e in result.entries}, result)


def test_most_specific_exact_entry_wins():
    gt = gt_of({"id": "svc", "location": {}}, {"id": "page", "location": {"path": "/p"}},
               {"id": "param", "location": {"path": "/p", "param": "q"}})
    found, entries, _ = match_x(gt, dict(path="/p", param="q"), dict(path="/p"), dict(path="/other"))
    # /p?q meets all three entries exactly and goes to the most specific; /p meets `page` and `svc` exactly.
    assert found == [("tp", "param"), ("tp", "page"), ("tp", "svc")]
    assert entries == {"svc": "tp", "page": "tp", "param": "tp"}


def test_exact_matches_win_over_weaker_ones():
    """Cameron, 2A review (2026-12-08): a finding with no parameter is only a weaker match for `param` but an
    exact one for `page`, so it goes to `page`; a weaker match never takes an entry from an exact one."""
    gt = gt_of({"id": "page", "location": {"path": "/p"}},
               {"id": "param", "location": {"path": "/p", "param": "q"}})
    found, entries, _ = match_x(gt, dict(path="/p"))
    assert found == [("tp", "page")] and entries == {"page": "tp", "param": "fn"}


def test_weaker_matches_only_take_entries_left_unmatched():
    gt = gt_of({"id": "q", "location": {"path": "/p", "param": "q"}},
               {"id": "r", "location": {"path": "/p", "param": "r"}})
    # Pass 1 gives `q` to the exact finding; pass 2 gives the weaker one the entry still unmatched, `r`.
    found, entries, result = match_x(gt, dict(path="/p", param="q"), dict(path="/p"))
    assert found == [("tp", "q"), ("tp-weaker", "r")] and entries == {"q": "tp", "r": "tp-weaker"}
    assert result.findings[1]["weaker"] == ["parameter"]
    # The same whichever finding comes first: the weaker one never takes `q`.
    found, entries, _ = match_x(gt, dict(path="/p"), dict(path="/p", param="q"))
    assert found == [("tp-weaker", "r"), ("tp", "q")] and entries == {"q": "tp", "r": "tp-weaker"}
    # Two weaker findings for the same free entry: the earliest stands for it, the other is its duplicate.
    found, _, result = match_x(gt, dict(path="/p", param="q"), dict(path="/p"), dict(path="/p", http="GET"))
    assert found == [("tp", "q"), ("tp-weaker", "r"), ("duplicate", "r")]
    assert result.findings[2]["duplicateOf"] == 1


def test_a_weaker_match_to_an_entry_already_matched_is_a_duplicate():
    gt = gt_of({"id": "q", "location": {"path": "/p", "param": "q"}})
    found, entries, result = match_x(gt, dict(path="/p"), dict(path="/p", param="q"))
    assert found == [("duplicate", "q"), ("tp", "q")] and entries == {"q": "tp"}
    assert result.findings[0]["duplicateOf"] == 1 and result.findings[0]["duplicateKind"] == "tp"
    # Without the exact finding, the weaker one stands for `q`.
    found, entries, _ = match_x(gt, dict(path="/p"))
    assert found == [("tp-weaker", "q")] and entries == {"q": "tp-weaker"}


def test_header_parameters_ignore_case():
    gt = {"lab": "x", "control": False, "mustNotReport": [], "tolerate": [], "allow": [], "expected": [
        {"id": "h", "cwe": ["CWE-113"], "service": "web",
         "location": {"path": "/r", "param": "X-Forwarded-Host", "paramIn": "header"}}]}
    f = F(path="/r", param="x-forwarded-host", cwe=("CWE-113",), port=41206)
    f.index = 0
    assert match([f], [Target("ffffff", "web", 41206)], {"ffffff": gt}).findings[0]["outcome"] == "tp"


# --- duplicates (benchmark-boxes F6, Cameron 2026-12-06) ----------------------------------------------
def test_fp_duplicates_count_once_per_group():
    outcomes, result = run(
        F(path="/search", param="q", http="GET"),                     # decoy
        F(path="/search", param="q", http="POST", cwe=("CWE-89",)),   # same decoy entry: duplicate
        F(path="/products", param="id", http="GET"),                  # untriaged
        F(path="/products", param="id", http="GET", cwe=("CWE-89", "CWE-20")),   # same group
        F(path="/products", param="id", http="POST"),                 # other HTTP method: new group
        F(path="/products", param="sort", http="GET"),                # other parameter: new group
        F(path="/products", param="id", http="GET", cwe=("CWE-79",)),  # other primary key: new group
    )
    assert outcomes == ["fp-decoy", "duplicate", "fp-untriaged", "duplicate", "fp-untriaged", "fp-untriaged",
                        "fp-untriaged"]
    assert result.findings[1]["duplicateKind"] == "fp-decoy" and result.findings[1]["duplicateOf"] == 0
    assert result.findings[3]["duplicateKind"] == "fp-untriaged" and result.findings[3]["duplicateOf"] == 2


def test_tolerate_ceiling_fps_group_per_entry():
    banner = dict(where="cache", cwe=(), method="banner", confidence="confirmed")
    outcomes, _ = run(F(cves=["CVE-2025-49844"], **banner), F(cves=["CVE-2025-46817"], **banner))
    assert outcomes == ["fp-decoy", "duplicate"]
