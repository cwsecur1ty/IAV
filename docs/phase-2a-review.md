# Phase 2, slice 2A — review

**Status:** built 2026-12-07, at its gate. Cameron's review changes applied 2026-12-08
([below](#review-changes-2026-12-08)). Branch `phase-2a`, on top of PR #4's branch (`benchmark-boxes-plan`)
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
- **The end-to-end test** (`tests/integration/test_bench.py`) wasn't run locally for the first push: this
  machine has no saved token, and I don't have the existing account's password. CI ran it on the PR (run
  47794178386, all three jobs passed; integration `70 passed`, including both bench tests). At the review it
  became runnable locally on a throwaway stack, and was run that way ([below](#review-changes-2026-12-08)).
  - The test launches acme and its control through `iav bench run --external --with-controls`.
  - It takes the flag through the login bypass on the run's `127.0.0.1` target, and submits two finding.v1
    records.
  - It expects TP 1, FN 0, FP decoy 1 and `flagsCaptured` naming `admin-panel`. The flag value must appear in
    no report or CLI output.
  - Then `--max-fp-decoy 0` exits `1`, `iav bench end` ends the run, and its instances stop.
- **Not run:** `tsc` (no web changes).

## Open points at the gate, and what Cameron decided (2026-12-08)

1. **Specificity beats exactness.** Benchmark §4 assigns a finding to the most specific entry (param > path >
   service). So a finding that is a *weaker* match for a param-level entry goes there, not to an exact
   path-level entry. Built and tested as written; a test documents it. Keep it, or let an exact match win
   across levels? **Decided: exact matches win**, assigned in two passes (below).
2. **Environment artefacts (F10)** land in B1 as planned. They come with lab 22, which needs them. *Recommend:*
   keep them in B1. **Decided: B1, with lab 22.**
3. **The schema copy's header** says "Tooling's private repo" rather than the repo's name. IAV is public, and
   a pushed name can't be removed without a force-push. The path and commit are recorded. Say if you want the
   name in. **Decided: keep the name out.** "Tooling's private repo" plus the path and commit is enough.
4. **The `/**` schema rule**, as built:
   - `**` is allowed only as the whole last segment, and never with `param`.
   - A single `*` stays a literal character, so the only paths that stop validating are ones with `**`
     elsewhere. This keeps the §14 change additive.
   - `/**` alone is valid and matches every path on the service. Unlike a service-level entry, it still needs
     the finding to have a path.

   Say if you'd rather forbid `/**` alone. **Decided: forbidden**, as a service-level entry in disguise
   (below).
5. **Smaller choices made in 2A**, for your check (no change asked at the review):
   - `iav bench run` writes the targets files on the host (`~/.iav/runs/<run>/`, or `--out`). The API serves
     the document.
   - Findings are accepted after a run ends, scored against its snapshot. They're refused while it is
     starting, or once it has failed.
   - `iav bench submit` exits `1` if any record was rejected. A threshold on a metric with no data fails.
   - Runs aren't per user, like instances today. Run-scoped tokens come with containerised runs (2D).
   - Submitted records are kept whole in the API's database (`run_findings.raw`) for the later triage view.
     Evidence, and so flag values, are never put in reports, logs or API responses.

## Review changes (2026-12-08)

Cameron's 2A review, applied on PR #5 (decision log, 2026-12-08):

| Decision | What changed |
|---|---|
| 1. Exact matches win | `matcher.py` assigns in two passes. Pass 1: every finding with an exact match goes to its most specific exact entry, then the earliest. Pass 2: a finding with only weaker matches goes to the most specific, then earliest, of its entries that pass 1 left unmatched; if pass 1 matched them all, it's a duplicate of the most specific one. Pass 2 looks only at what pass 1 matched, so where a weaker finding goes doesn't depend on the other weaker findings or their order. Benchmark §4 step 4 rewritten; the old specificity test replaced by four (most specific exact entry; exact beats weaker; weaker only for unmatched entries, in both orders; weaker to an already matched entry is a duplicate) |
| 2. Environment artefacts | Stay in B1, with lab 22. No change in 2A |
| 3. Schema copy header | Unchanged: "Tooling's private repo", the path and the commit |
| 4. `/**` alone forbidden | The schema's `path` pattern rejects a path of only `/**` (also `//**`). L-M01 reports it as "a path of only /** would match every path on the service: for anywhere on this service, use a service-level entry, with no path (lab-format §7.1)" (`linter.schema_messages`, used by the catalogue and the linter fixtures). Lab-format §7.1 and §14, roadmap, schema tests and L-M01 fixtures updated |
| 5. End-to-end test runs locally | `tools/ci/integration_local.py` runs the integration tests the way CI does: a fresh data volume (`iav-test-<hex>`), a throwaway account `it-local` with a generated password that's never printed, and a token file of its own (`IAV_TOKEN_FILE`, new in the CLI). If your stack is running, it's stopped for the run and started again on its own volume afterwards; it refuses to start while lab instances exist. `test_bench.py` now gives the CLI the test's own token through `IAV_TOKEN_FILE`, so it never uses a token saved for your account. README and CLAUDE.md map updated |

Evidence (2026-12-08, workstation; Docker Desktop, Engine 29.9.3):

- **Unit suite**, in the CI unit job's image, on the final tree: ruff `All checks passed!`;
  `332 passed, 1 warning in 8.56s`. That's 323, minus the old specificity test, plus the four matcher tests,
  three L-M01 fixture cases, the L-M01 message test and two net schema cases.
- **Mutation check** on a copy in Claude's scratch folder (the repo was only read): with the previous
  matcher, three of the four new matcher tests fail; the fourth checks behaviour both versions share.
- **Integration suite on a throwaway stack**: `python tools/ci/integration_local.py`, with
  `IAV_BROWSER_CHANNEL=chrome`, in a scratch venv from `tests/integration/requirements.txt` (hash-checked;
  `colorama` installed first, since the Linux-compiled lock file lacks it). Your stack on `iav-data` was
  stopped; `iav up` rebuilt the images and created volume `iav-test-6ab6e0`; `iav setup` created `it-local`;
  pytest: **`70 passed in 119.75s`**, none skipped, so both bench tests ran and passed. Afterwards the
  throwaway stack went down, `iav-test-6ab6e0` was removed, the temporary token directory was deleted, and
  your stack came back up on `iav-data`. The run's output contains no `IAV{` string.
- **Not run:** `iav lab test` (no lab changed; the schema change only rejects `/**` alone, which no lab uses,
  and the unit test that lints every built-in lab passes); `tsc` (no web changes).
