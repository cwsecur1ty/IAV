# Phase 2, slice 2A — review

**Status:** built 2026-12-07, at its gate. Branch `phase-2a`, on top of PR #4's branch (`benchmark-boxes-plan`)
because both change slice 2A in the roadmap. Merge PR #4 first; this PR's diff then shrinks to 2A alone.

2A is external-mode benchmark runs, the finding.v1 1.1 adapter, matching, scoring, reports and the `iav bench`
CLI ([roadmap](roadmap.md), slice 2A; [benchmark.md](benchmark.md) §1–7). It launches no scanner container, so
it doesn't need the policy proxy (D1-1).

## What 2A built

| Roadmap item | Where |
|---|---|
| Runs, external mode: pins, launch, `127.0.0.1` targets, targets files, submissions, timeout, cleanup | `api/iav_api/bench/runs.py`; `POST/GET /api/runs…` in `api/iav_api/main.py`; instances record their `run` |
| Tooling's C0-12 | The run's `active` field; `iav bench status [--json]`; `active` and `expiresAt` in `targets.json` |
| finding.v1 1.1 adapter | `api/iav_api/bench/finding_v1.py`, fixtures in `api/tests/fixtures/bench/` |
| The schema copy | `schemas/vendor/finding.v1.schema.json` (header line only added), in the API image; `api/tests/test_finding_schema_copy.py`; benchmark §6.1 |
| Normalised finding, matcher, scoring | `api/iav_api/bench/normalise.py`, `groundtruth.py`, `matcher.py`, `scoring.py` |
| Duplicates (F6) | `matcher.py` (TP groups by entry, FP groups by decoy/tolerate entry or the untriaged key); benchmark §4 steps 4–5, §5 |
| HTTP method | `matcher.py` `location_match`; tests on acme's `POST /login` |
| `/**` paths and broad CWEs | `matcher.py` `path_matches`; `schemas/lab.v1.json` path pattern + `if`/`then`; lab 16 tests with a fixture of catalogue §1.4's ground truth |
| CLI and reports | `tools/iav/__main__.py` (`iav bench run/submit/status/report/end`); `api/iav_api/bench/report.py` (`iav.bench-report.v1` JSON and Markdown) |

Docs updated: benchmark.md (status, run statuses, targets document, assignment and FP groups, duplicates,
adapter and schema copy, external mode, CLI and report), api.md (runs endpoints, the Run object, the
instance's `run`), lab-format.md (§7.1 wording and the §14 row), CLAUDE.md (map, and the mutation-test rule
written after the 1C crash), roadmap (2A ticked).

## Evidence (commands run, real results)

- **Unit suite**, in a `python:3.12` container like CI's unit job (`ruff check .`, then pytest in `api/`):
  `All checks passed!` and `323 passed, 1 warning in 8.55s`. The warning is Starlette's existing `httpx`
  deprecation notice. The bench tests alone: `45 passed`.
  - matcher: every classification (TP, weaker TP, duplicate, FP decoy, FP untriaged, tolerated, allowed,
    out-of-scope, excluded, FN), HTTP method (acme `POST /login`: TP; no method: weaker; `GET`: no match),
    `/**` and lab 16's five cases, controls, specificity, rule-ID fallback and `--strict-cwe`, FP groups;
  - adapter: golden records, invalid records (messages without values), containers, the record limit;
  - runs: create, controls, refusals, targets, submit and report (the flag isn't in the report), end,
    timeout, a stopped instance, a failed launch with cleanup, the HTTP API;
  - scoring and Markdown escaping; CLI thresholds, exit codes and targets files; the schema copy; the
    `/**` schema rule (10 cases).
- **Stack:** `python tools/iav up` on Docker Desktop (engine 29.9.3) rebuilt the API image. Then
  `python tools/iav doctor`: every check PASS, exit `0`. The image holds
  `/opt/iav/schemas/vendor/finding.v1.schema.json`.
- **CLI against the live stack:** `iav bench --help` lists the five commands. `iav bench status` with no
  token exits `2`.
- **Not run locally: the end-to-end test** (`tests/integration/test_bench.py`). This machine has no saved
  token, and I don't have the existing account's password, so I didn't sign in. CI creates its own account
  and runs it; the result is on the PR.
  - The test launches acme and its control through `iav bench run --external --with-controls`.
  - It takes the flag through the login bypass on the run's `127.0.0.1` target, and submits two finding.v1
    records.
  - It expects TP 1, FN 0, FP decoy 1 and `flagsCaptured` naming `admin-panel`. The flag value must appear in
    no report or CLI output.
  - Then `--max-fp-decoy 0` exits `1`, `iav bench end` ends the run, and its instances stop.
- **Not run:** `tsc` (no web changes).

## Open points for you

1. **Specificity beats exactness.** Benchmark §4 assigns a finding to the most specific entry (param > path >
   service). So a finding that is a *weaker* match for a param-level entry goes there, not to an exact
   path-level entry. Built and tested as written; a test documents it. Keep it, or let an exact match win
   across levels?
2. **Environment artefacts (F10)** land in B1 as planned. They come with lab 22, which needs them. *Recommend:*
   keep them in B1.
3. **The schema copy's header** says "Tooling's private repo" rather than the repo's name. IAV is public, and
   a pushed name can't be removed without a force-push. The path and commit are recorded. Say if you want the
   name in.
4. **The `/**` schema rule**, as built:
   - `**` is allowed only as the whole last segment, and never with `param`.
   - A single `*` stays a literal character, so the only paths that stop validating are ones with `**`
     elsewhere. This keeps the §14 change additive.
   - `/**` alone is valid and matches every path on the service. Unlike a service-level entry, it still needs
     the finding to have a path.

   Say if you'd rather forbid `/**` alone.
5. **Smaller choices made in 2A**, for your check:
   - `iav bench run` writes the targets files on the host (`~/.iav/runs/<run>/`, or `--out`). The API serves
     the document.
   - Findings are accepted after a run ends, scored against its snapshot. They're refused while it is
     starting, or once it has failed.
   - `iav bench submit` exits `1` if any record was rejected. A threshold on a metric with no data fails.
   - Runs aren't per user, like instances today. Run-scoped tokens come with containerised runs (2D).
   - Submitted records are kept whole in the API's database (`run_findings.raw`) for the later triage view.
     Evidence, and so flag values, are never put in reports, logs or API responses.
