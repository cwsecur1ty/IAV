## After the review (before the first push)

### Decisions applied

| ID | Change |
|---|---|
| D1-14 | cachecade's ground truth records CVE-2026-130822 as **incidental**: the `tolerate` entry (banner, up to `probable`) became an `allow` entry, so a report at any method or confidence is neither scored nor a false positive (the schema has no `incidental` kind yet; `allow` is the existing "not scored either way" bucket — lab-format §7.4). Still 1.1.0, since 1.1.0 was never committed; CHANGELOG updated. Re-pin to 9.1.4 on or after 2026-12-02 |
| D1-15 | benchmark.md §4 step 5: three outcomes (matched / false positive / tolerated-incidental) and the compatibility-banner rule; lab-format §7.3 |
| Phase 2 | Roadmap item: Trivy or Grype on every lab image at its pinned digest in CI, recorded as incidental ground truth (both Apache-2.0; re-check at pin time) |
| D1-16 | Checked first (below). benchmark.md §4 step 2 now matches normalised CVE/CWE first and uses `ruleIds` only as a per-scanner fallback; §6.1's Nuclei row takes a CVE-shaped template ID as the CVE |
| D1-17 | benchmark.md §6.2 and §7: run metadata records the scanner's rule/template release (nuclei-templates tag); this check's release is recorded above |
| Git | CLAUDE.md: outside IAV every git command uses `git --no-optional-locks` |

**D1-16 check** (the `labtest-nuclei-templates` volume, nuclei-templates v10.5.3, read-only):

| Question | Result |
|---|---|
| Do CVE templates use the CVE as template ID? | **Yes** — 4,877 of 4,879 files under `*/cves/` |
| Do they carry `info.classification.cve-id` / `cwe-id`? | 4,658 / 4,483 of 4,879 do |
| The templates that fired on cachecade | `CVE-2025-49844/46817/46818/46819` (JavaScript): ID = CVE, **no `classification` block**, so no `cve-id` in the JSONL. `exposed-redis`: `cwe-id: CWE-306`. `redis-default-logins`: no classification. `redis-detect`: `CWE-200` |

So your premise holds and my earlier wording — "Nuclei's CVE templates carry no `cve-id`" — was wrong as a general
statement: it is true only of those four. With a CVE-shaped template ID read as the CVE, cachecade's ground
truth matches every Nuclei hit on CVE/CWE except `redis-default-logins`, which is what the rule-ID fallback is
for. The `ruleIds` aliases stay as that fallback. I recorded D1-16 as decided with your rule, since the check
confirmed its premise; say if you'd rather re-decide it.

### Workflow hardening

| Item | State |
|---|---|
| Top-level `permissions: contents: read` | was already there; no job widens it |
| Actions pinned to full commit SHAs | `actions/checkout` `3d3c42e5…` = v7.0.1 and `actions/upload-artifact` `cf430e03…` = v7.0.2, re-verified against the tags through the GitHub API; no other `uses:` |
| Triggers | **`pull_request` only** — removed `push: main` and `workflow_dispatch`; no `pull_request_target`. Consequence: nothing runs on `main` after a merge, and pushing `phase-1` runs nothing until the PR exists. Say if you want `push: main` back for post-merge runs |
| Dependabot | `.github/dependabot.yml`: `github-actions`, weekly, all actions grouped into one PR, `cooldown.default-days: 14` (matches the two-week pinning rule; security updates aren't delayed) |
| Also | `persist-credentials: false` on every checkout; images by digest; Python deps `--require-hashes`; no PR-controlled text in `run:` steps; artifacts hold no flag values (`labtest.json` has match/no-match only and masks `IAV{…}` in solver stderr) |

Checks run on the edited files: **actionlint 1.7.12** (pinned image) → exit 0, no findings. **zizmor 1.32.0**
(MIT, released 2026-11-02, offline) → "No findings to report" with the regular and pedantic personas (1
suppressed). The auditor persona shows the suppressed one: `secrets-outside-env` (medium) — `IAV_PRIVATE_TERMS`
is a repository secret, not scoped to a GitHub *environment*. I left it: an environment with required reviewers
would put a manual approval on every CI run, and fork PRs never receive the secret anyway (the scan then runs
with the committed rules only).

Expect the Linux runner to differ from Docker Desktop. Likely spots, **predictions, not observations**:
`*.docker.internal` names don't exist on Linux Engine (those isolation probes then pass on DNS failure, which
tests less); the Engine version differs from 29.9.3; `iav up`'s preflight takes the `ip route` / bind-test path;
Playwright installs its system packages with apt. **The first run's failures get reported to you as findings,
with logs — not re-run to get green.**

### Screenshots under `docs/` (gitleaks doesn't read images)

All **61** images reviewed: 14 (1A), 17 (1B), 4 (1C) and 26 wireframe renders. Two reviewers opened every image
against a checklist (Windows username, computer name, commit identity, user paths, IPs outside IAV's ranges,
hostnames, browser or desktop chrome, terminal prompts, flags, setup codes, tokens, account names, real
branding); I spot-checked two myself. A metadata parse found **pixel data only** in all 61 (no text, EXIF or
time chunks).

**No machine details found:** no browser or desktop chrome in any image (all viewport captures), no username,
computer name, user path, LAN address or hostname, no full flag (`IAV{` + 32 hex), setup code, token or
password. The IAV account shows only as the avatar initials "AD" and once as `admin` in the 1A first-run
username field — the generic review account name; its password never appears.

**Worth a decision (none is a leak, so nothing is changed):**

| # | Where | What | Proposal |
|---|---|---|---|
| S1 | wireframes `workspace-dark-terminal`, `-logs`, `-stop-confirm`, `-topology` (and `docs/wireframes/workspace.html`) | Placeholder addresses `10.89.4.x` / `10.89.4.0/24`, from before IAV's ranges were chosen (allowlisted in `.gitleaks.toml` for that reason) | Leave for the push; replace with `10.213.x` in a normal later commit (Phase 3 rework of those screens) and drop the allowlist entry |
| S2 | wireframes `dashboard-*` (3) | "Latest benchmark scores" shows invented precision/recall/F1 for **Nuclei 3.3.7** — a real scanner — next to Kanine and Sero | Label the panel as sample data or use a fictional scanner name, before the repo is public if it is going to be |
| S3 | `labs/cachecade-redis`, `labs/skyforge-ssrf` (names on screenshots and in text) | **CacheCade** is also the name of an LSI/Broadcom MegaRAID caching product; **Skyforge** is the title of a published online game (reviewers' knowledge, not checked online) | A naming question for you: keep (fictional brands with "nothing here is real" footers, no trade dress) or rename both before the first public push, while no benchmark run references the lab IDs |
| S4 | 1A screenshots, first-run and settings wireframes | Show the old `49200–49299` tool-port range (now 41200–41299, D1-2) | Historical, leave |
| S5 | dashboards (1A/1B/1C) | Docker Engine 29.9.3 and ~6 GiB free memory; local clock times | You kept CPU/RAM details; leave |

Not part of the screenshots but checked at the same time: the author e-mail on the local commits is the
same personal address already on the two commits that are on GitHub (`9584cf5`, `e9b3ae5`), so pushing adds
no new exposure. Using GitHub's noreply address instead would mean another amend of all three local commits —
only if you want it.

## The second-device check (yours)

From a phone or laptop on the same Wi-Fi, with the stack up: find the workstation's LAN address
(`ipconfig`), then open `http://<that address>:8470/` and try `http://<that address>:41200/` — both should fail
to connect. Record pass/fail and "WSL networking mode: NAT" in the roadmap (don't write the address anywhere;
the guard would refuse it). The same-host half is automated (`test_exposure.py`).

## First push to GitHub

*Agreed at the 1C review (D1-18), with the pre-push steps above. Updated: no force-push anywhere, and first
failures are findings.*

**What goes up:** branch `main` as it is after the 1C commit — `9584cf5` and `e9b3ae5` (already on GitHub),
then `12abf25` Phase 0, `b6a1dff` 1A, `c90cfc5` 1B and the 1C commit. Nothing else: there are no other local
refs or stashes, and git-ignored files (`iav.local.*`, `artifacts/`, `node_modules/`, `web/dist/`,
`.git/gitleaks.local.toml`) aren't tracked. No images are pushed anywhere; CI builds them on the runner only.

**Recommended order:**

1. **Done:** 1C committed locally through the hook; `python tools/ci/gitleaks.py` with
   `IAV_PRIVATE_TERMS=<your username>` rerun on the full history (result in the handover).
2. On GitHub, before pushing: add the repository secret `IAV_PRIVATE_TERMS` (your Windows username, plus any
   other private words); in Settings → Actions, keep the default workflow permissions read-only and require
   approval for workflows from outside collaborators. If the repo is public, remember that the spike logs,
   screenshots and docs become public with the history.
3. On your go: `git push origin main:refs/heads/phase-1` — a new branch, not `main` — and open a pull request
   into `main`. CI triggers on `pull_request` only, so the PR is what starts all three jobs; `main` is untouched.
4. If anything fails, the first failures come to you as **findings** (job, step, log excerpt, the Docker
   Desktop vs Linux Engine difference it points to) — not re-runs. Fixes then land as ordinary commits on
   `phase-1`; nothing is force-pushed, on any branch.
5. When **all three jobs are green**, fast-forward `main` to the same commits (`git push origin phase-1:main`,
   or "Create a merge commit" in the PR), delete `phase-1`, and add branch protection on `main` requiring the
   three checks.

**What CI has to show green first:** *secrets* — gitleaks "no leaks found" on the full history (with the
`IAV_PRIVATE_TERMS` secret set); *unit* — ruff clean, the 212 pytest tests (incl. the schema check and every
linter fixture), `tsc` and the SPA build; *integration* — every image builds, the API image has only the
compose plugin, `iav lab test` 6/6 PASS, the 64 integration tests pass, and the artifacts (`labtest.json`,
both junit files, four gate screenshots) are uploaded. Phase 1's gate isn't met until that's green on GitHub
and the second-device check is recorded.

## Decisions

D1-14…D1-19 were decided at the 1C review — see the roadmap's "Phase 1 decisions (1C review)" table and the
decision log. Still open: S2 and S3 above, whether to bring back `push: main` in CI, and the second-device result.

## Notes

- **Tooling:** the lab agent read Kanine's and Sero's code in `C:\Users\<user>\Tooling` and ran Kanine's
  fingerprinting from a copy in the scratch folder (since deleted). It also ran `git status` there several
  times, which can refresh `Tooling\kanine\.git\index` stat data — no file contents changed, but that is a
  write inside a folder you asked us not to modify. It also saw `Tooling\kanine` being edited during the session
  (a `scope_asset` feature, from 16:02 UTC) — not by us. From the 1C review on, git outside IAV always runs as
  `git --no-optional-locks` (CLAUDE.md).
- **Your stack:** all 1C testing ran on the review volume (`iav-data-review`, recreated empty — it looked like it
  had been removed after the 1B handover — then set up with `iav setup`); the stack is back on `iav-data`.
- Kept locally: the `labtest-nuclei-templates` volume and the `localhost/iav-labtest-kanine:dev` and
  `localhost/iav-labtest-solver:dev` images (the lab agent's), the 1.0.0 lab images.
