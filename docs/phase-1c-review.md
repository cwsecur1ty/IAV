# Phase 1, slice 1C — review

Built 2026-11-27 on the workstation in [environment.md](environment.md) (Windows 11, Docker Desktop, Engine
29.9.3). Scope: [roadmap.md](roadmap.md) → slice 1C, plus the 1B review follow-ups. **Approved** at Cameron's 1C
review (2026-11-27) and committed as one local commit, with the follow-ups in
[After the review](#after-the-review-before-the-first-push). Pushed to `phase-1` on 2026-11-28 (PR #1). **The first
CI run on GitHub:** secrets and unit green; integration stopped at `iav up`'s preflight, see
[findings](#first-ci-run-on-github-2026-11-28--findings); fixed at the [push review](#push-review-2026-11-29).
The CI run after the push review found **F4** (labs reached host services through their network's gateway),
now [closed](#f4-and-f2-ci-after-the-push-review-2026-11-29).
The results below are from the workstation.

## What was done since the 1B review

| Item | Result |
|---|---|
| Decisions D1-8…D1-13 | Recorded in the roadmap (decision table and log); CLAUDE.md gains the D1-11 rule (flags leave environment variables before any hosted or multi-user mode) and the D1-10 tmpfs rule; Phase 2 gains the out-of-band callback catcher (interactsh, MIT per its README), Phase 4 the flags-out-of-env item |
| Redactions | Both local commits amended with `git filter-branch --index-filter` (byte-exact blob edits; author, dates and messages kept): **Phase 0 `12abf25`, 1A `b6a1dff`** (were `9625748`, `c2d89dc`). User-profile paths → `%USERPROFILE%\` in docs and `C:\Users\<user>\` in spike logs (a second pass caught a JSON-escaped (doubled-backslash) form in one log line); Wi-Fi LAN and WSL subnets → `<wifi-lan-subnet>` / `<wsl-vethernet-subnet>`; the two `/owa` log lines removed (the paragraph now says "two more requests … from another local process"). CPU and RAM details kept. Backup refs deleted; no stash; `origin/main` (`e9b3ae5`) is an ancestor, so a push is a fast-forward |
| Guard | `.gitleaks.toml` (gitleaks defaults + Windows user paths + Git Bash/WSL user paths + private-LAN addresses outside 10.212/16, 10.213/16 and Docker's documented defaults), `tools/git-hooks/pre-commit` (pinned gitleaks v8.30.1 image on the staged changes, plus a rule for the local username generated at run time so the username is never committed; installed with `git config core.hooksPath tools/git-hooks`), `tools/ci/gitleaks.py` (full history in CI, plus terms from an optional `IAV_PRIVATE_TERMS` secret) |
| 1B commit | **`c90cfc5`**, made through the hook ("no leaks found") |
| D1-9 Valkey | cachecade **1.1.0** on `valkey/valkey:9.1.3-alpine` (BSD-3-Clause per its `COPYING`), by the lab agent; scanner identification check recorded (below and catalogue §1.2 #12) |
| D1-8 skyforge | **1.0.1** (notes only): nothing assumed `169.254.169.254` probing; `expected[].notes` and the writeup say what a scanner needs |
| D1-10 tmpfs | L-N07 now rejects any tmpfs without a `size` (3 new failing and 2 passing fixture cases); the capacity guard adds every tmpfs (IAV's `/tmp`, tmpfs over image `VOLUME`s, the lab's own, the sidecar's) to the memory limits — conservatively, since tmpfs pages already count against each container's limit |

## What 1C built

| Area | Where | Notes |
|---|---|---|
| CI workflow | `.github/workflows/ci.yml` | Three jobs on `ubuntu-latest`: **secrets** (gitleaks, full history), **unit** (ruff, pytest, `tsc`, SPA build), **integration** (lab and control-plane image builds, no-buildx assert, first run with a throwaway account, `iav lab test`, `tests/integration/`, artifacts). Actions pinned by commit SHA (`actions/checkout` v7.0.1, `actions/upload-artifact` v7.0.2); Python and Node run from the repo's pinned images; `permissions: contents: read`; nothing is pushed anywhere |
| Schema pytest | `api/tests/test_schema_examples.py` | The Phase 0 scratch script as a test: schema is valid Draft 2020-12; §10/§11 examples and every repo lab validate; the 16 negative controls are rejected; every ```` ```yaml ```` block in `docs/*.md` parses |
| Solver image | `deploy/solver/` | `localhost/iav-solver:dev`: python 3.12-slim (digest-pinned) + requests, redis, psycopg, pymongo, paramiko, PyJWT, lxml, smbprotocol, hash-locked with `uv pip compile --exclude-newer 2026-11-13`; uid 10001; built by `iav up` |
| `iav lab test` | `tools/iav/` | Per lab: the default and every control variant. Launch through the API → run `solve.py` in the solver image on the instance's attack networks (read-only, `cap_drop ALL`, no egress, 256 MB, labelled `iav.role=solver`) → check each captured value with `iav-api`'s `flags verify` (match / no match only) → lab-format §6 verdicts → stop. `--json` for CI. Also `iav setup` (first run from the terminal, for CI) |
| Lab detail API | `labs.py`, `docs/api.md` | `attackBox` (mode, networks), `solverChecks`, `solver`, `variants[].keep` |
| Integration tests | `tests/integration/` | **isolation** a (lab egress: IP, DNS, host, Docker Desktop gateway and proxy, own gateway), b (sidecar egress), c (cross-instance; control plane), v (sidecars can't reach any Traefik listener, Traefik's API, the API or the proxy), D0-3 sidecar (no use of another sidecar's listener, no `ip addr add`, no raw socket, no ping, zero capabilities, read-only root, publishes nothing) and **positive controls**; **socket-proxy deny** (19 raw-HTTP requests → 403, 5 granted → 200, no buildx); **browser** (D1-4 lab-port page; gate screenshots); **exposure** (no IAV port answers on a non-loopback address of the host) |
| Lint config | `ruff.toml` | E, F, W, B at 120 columns over api/, tools/, labs/, tests/ (spikes excluded); the existing findings fixed |
| Dev locks | `api/requirements-dev.*`, `tests/integration/requirements.*` | + ruff 0.17.5; pytest 9.2.0, playwright 1.65.1 — Linux hashes (CI); on Windows use a scratch venv |

## Evidence (commands run, real results)

| Check | Result |
|---|---|
| `python tools/ci/gitleaks.py` with `IAV_PRIVATE_TERMS=<your username>` (secrets job) | full history: **no leaks found** |
| Pre-commit hook, staged throwaway files | a bad file → **exit 1**, each line caught by the right rule: Windows path, JSON-escaped path, Git Bash-style user path, 192.168.x, 10.x outside IAV, 172.20.x, the local username; a good file (placeholders, IAV ranges, Docker defaults, the RFC 1918 block names, "Cameron's camera") → **exit 0** |
| unit job, in `python:3.12-slim` as uid 1001 (as CI runs it) | `ruff check .`: **All checks passed!**; pytest **212 passed** |
| unit job, `tsc` + build in `node:24-alpine` as uid 1001 with a clean `npm ci` | typecheck exit 0; `vite build` ✓ |
| `actionlint` 1.7.12 (pinned image) on `ci.yml` | exit 0, no findings |
| No-buildx step (exact commands) | `cli-plugins: docker-compose`; `docker buildx` → "unknown command" (exit 1) |
| `iav labs build` (all) | 6 lab images; IDs identical to the lab agent's builds (reproducible) |
| `iav up` | preflight PASS ×3; labs load with lint 0/0: acme 1.0.0, cachecade 1.1.0, skyforge 1.0.1 |
| **`iav lab test`** (all labs) | **6/6 PASS** — acme vulnerable `admin-panel: match` / patched none; cachecade vulnerable `cache-secret` + `admin-session: match` / patched none; skyforge vulnerable `metadata` + `private-object` + `public-bucket: match` / patched none. `labtest.json` contains no flag values |
| Verdict negatives (fake solver results through the real launch and flag check) | wrong value → FAIL (`no match`); flag missing → FAIL; control solver crashed (exit 2) → FAIL; control captured a flag → FAIL |
| **Integration suite** (Windows host, Chrome 158 via Playwright 1.65.2) | **64 passed** in 107 s: 38 isolation (incl. positive controls), 25 socket-proxy (19 denied → 403, 5 granted → 200, no-buildx), 2 browser, 1 exposure |
| `iav setup` | on a fresh review volume: "IAV is set up: account … created, signed in" |
| Gate screenshots | `docs/screenshots/phase-1c/gate-01-login`, `-02-dashboard`, `-03-launch`, `-04-access-tab` |

**Not run:** the workflow on GitHub (nothing pushed); the integration job on a Linux Docker Engine (the
integration tests ran on Docker Desktop from the Windows host); the second-device LAN check (yours, below).

### Scanner identification (D1-9, run by the lab agent on its lab harness)

| Scanner | Redis 7.2.17 vuln / patched | Valkey 9.1.3 vuln / patched | How |
|---|---|---|---|
| Nuclei v3.11.1, nuclei-templates v10.5.3 (12 Redis-protocol templates) | yes (`exposed-redis`, `redis-default-logins`, `redis-info`, 4 CVE templates) / yes (`redis-detect`) | **yes, the same 12** / yes (`redis-detect`) | run |
| Kanine `service_fingerprint` | yes, version 7.2.17 / yes | **yes**, product Redis, version 7.2.4 / yes | run (from a read-only copy) |
| Kanine CVE mapping / Nuclei integration | no Redis CVEs | same | static |
| Sero | no native Redis check; covered through its Nuclei route | same, by inference | static |

Findings worth knowing for Phase 2: Valkey reports a constant `redis_version:7.2.4`, so banner checks map old
Redis CVEs onto it — Nuclei's CVE-2025-49844/46817/46818/46819 templates fire on Valkey *and fired on the fixed
Redis 7.2.17*, so the 1.0.0 decoy was already wrong in practice (now decoy above `possible`, tolerated at
`possible`; D1-15). The templates volume is nuclei-templates **v10.5.3** (published 2026-11-27 05:32 UTC; the
volume's `.new-additions` list matches that release's notes) — fetched the day it came out, which is fine for
a throwaway check; Phase 2 pins a release and records it per run (D1-17). Kanine reports "Exposed Redis Service" (high) on the password-protected `metrics` and on the
patched `cache` from the port alone. Nuclei's JavaScript templates returned 2 of 12 matches once, 12 on every
later run.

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
| Triggers | `pull_request`, `push` to `main` and `workflow_dispatch` (restored at the go, 2026-11-28, so `main` gets a result after every merge and the README can show a badge); never `pull_request_target`; the same read-only token for every trigger. Pushing a branch other than `main` runs nothing until its PR exists. `concurrency` cancels only superseded **PR** runs (`cancel-in-progress: ${{ github.event_name == 'pull_request' }}`), so no merge's run on `main` is cancelled by the next one |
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
| S1 | wireframes `workspace-dark-terminal`, `-logs`, `-stop-confirm`, `-topology` (and `docs/wireframes/workspace.html`) | Placeholder addresses `10.89.4.x` / `10.89.4.0/24`, from before IAV's ranges were chosen (allowlisted in `.gitleaks.toml` for that reason) | Leave for the push; replace with `10.213.x` in a normal later commit (Phase 3 rework of those screens) and drop the allowlist entry. **Decided (go): later, as proposed** |
| S2 | wireframes `dashboard-*` (3) | "Latest benchmark scores" shows invented precision/recall/F1 for **Nuclei 3.3.7** — a real scanner — next to Kanine and Sero | Label the panel as sample data or use a fictional scanner name, before the repo is public if it is going to be. **Done at the go:** the row is now the fictional **Examplescan 1.4.2** (no web hits for the name); the three PNGs re-rendered — the same render of the unchanged page matched the old PNGs pixel for pixel first. No other real product sits next to invented scores in the wireframes (the workspace mock's `nmap`/`sqlmap`/`ffuf` are the attack box's tools, not scored; Kanine and Sero are yours) |
| S3 | `labs/cachecade-redis`, `labs/skyforge-ssrf` (names on screenshots and in text) | **CacheCade** is also the name of an LSI/Broadcom MegaRAID caching product; **Skyforge** is the title of a published online game (reviewers' knowledge, not checked online) | A naming question for you: keep (fictional brands with "nothing here is real" footers, no trade dress) or rename both before the first public push, while no benchmark run references the lab IDs. **Decided (go): rename both**, web-check all 15 names — see [S3](#s3-lab-renames-after-the-pr-was-opened) |
| S4 | 1A screenshots, first-run and settings wireframes | Show the old `49200–49299` tool-port range (now 41200–41299, D1-2) | Historical, leave. **Decided (go): leave** |
| S5 | dashboards (1A/1B/1C) | Docker Engine 29.9.3 and ~6 GiB free memory; local clock times | You kept CPU/RAM details; leave |

Not part of the screenshots but checked at the same time: the author e-mail on the local commits is the
same personal address already on the two commits that are on GitHub (`9584cf5`, `e9b3ae5`), so pushing adds
no new exposure. Using GitHub's noreply address instead would mean another amend of all three local commits —
only if you want it. **Done at the go** — see [The go](#the-go-2026-11-28).

## The second-device check (yours)

From a phone or laptop on the same Wi-Fi, with the stack up: find the workstation's LAN address
(`ipconfig`), then open `http://<that address>:8470/` and try `http://<that address>:41200/` — both should fail
to connect. Record pass/fail and "WSL networking mode: NAT" in the roadmap (don't write the address anywhere;
the guard would refuse it). The same-host half is automated (`test_exposure.py`).

**Result (reported 2026-11-29): PASS.** From Cameron's phone on the same Wi-Fi, both `:8470` and `:41200` were
refused. WSL networking mode: NAT (no `.wslconfig`). Recorded in the roadmap.

## First push to GitHub

*Agreed at the 1C review (D1-18), with the pre-push steps above. Updated: no force-push anywhere, and first
failures are findings.*

**What goes up:** branch `main` as it is after the 1C commit — `9584cf5` and `e9b3ae5` (already on GitHub),
then Phase 0, 1A, 1B and 1C (`9e89ec0`, `a3d1a81`, `7461bde`, `17bd0a4` after the noreply rewrite) and the
commits made at the go. Nothing else: there are no other local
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
   into `main`. Pushing `phase-1` itself runs nothing (`push` runs only on `main`); the PR starts all three
   jobs; `main` is untouched.
4. If anything fails, the first failures come to you as **findings** (job, step, log excerpt, the Docker
   Desktop vs Linux Engine difference it points to) — not re-runs. Fixes then land as ordinary commits on
   `phase-1`; nothing is force-pushed, on any branch.
5. When **all three jobs are green**, fast-forward `main` to the same commits (`git push origin phase-1:main`,
   or "Create a merge commit" in the PR), delete `phase-1`, and add branch protection on `main` requiring the
   three checks. *Push review: Cameron merges; the agent then sets the protection with `gh` and shows the
   rules.*

**What CI has to show green first:** *secrets* — gitleaks "no leaks found" on the full history (with the
`IAV_PRIVATE_TERMS` secret set); *unit* — ruff clean, the 212 pytest tests (incl. the schema check and every
linter fixture), `tsc` and the SPA build; *integration* — every image builds, the API image has only the
compose plugin, `iav lab test` 6/6 PASS, the 64 integration tests pass, and the artifacts (`labtest.json`,
both junit files, four gate screenshots) are uploaded. Phase 1's gate isn't met until that's green on GitHub
and the second-device check is recorded.
*Since then:* 268 unit tests and 68 integration tests (push review and F4), and the secrets job shows the
private terms arriving (F2, [resolved](#f2--resolved-2026-11-29) on 2026-11-29).

## Decisions

D1-14…D1-19 were decided at the 1C review, the open items at the go (2026-11-28), and F1, F2, F3 and the
renames at the [push review](#push-review-2026-11-29), F4 after the CI run that followed it — see the roadmap's
"Phase 1 decisions (1C review)" table and the decision log. The second-device check passed (2026-11-29), and
F2 was resolved the same day (below). Nothing from this review is still open: Phase 1 closed when Cameron
merged PR #1 into `main` (2026-11-29, roadmap).

## The go (2026-11-28)

Cameron's go for the first push, with three changes first:

| # | Change | Result |
|---|---|---|
| 1 | Author identity | The four unpushed commits rewritten so author **and** committer are Cameron's GitHub noreply address (`<id>+<login>@users.noreply.github.com`, taken from the GitHub account `gh` is signed in as, which owns the repo — the message had a placeholder). Only the e-mail inside the author/committer lines and the parent pointers changed: names, dates, time zones, messages and **trees are byte-identical** (checked per commit). `12abf25`→`9e89ec0`, `b6a1dff`→`a3d1a81`, `c90cfc5`→`7461bde`, `7d4401a`→`17bd0a4`; `9584cf5` and `e9b3ae5` untouched. The repo's local git config now has `user.email` = that address and `user.name` = `Cameron` (the name already on the commits; without it git would fall back to the Windows account name) |
| 2 | CI triggers | `push: branches: [main]` and `workflow_dispatch` restored next to `pull_request`, same read-only permissions; only PR runs are cancelled by newer pushes. actionlint 1.7.12 exit 0; zizmor 1.32.0 regular/pedantic "No findings" (1 suppressed), auditor: the same `secrets-outside-env` as before |
| 3 | S2 | Done (table above) |
| — | Found while editing this file | The 1C-review update to this document (a script) dropped everything above "After the review" — the title, what 1C built and all the evidence — and that truncated file went into the 1C commit. Restored from the full copy read just before the script ran (session transcript), with the script's edits re-applied; the part from "After the review" on matched the committed file byte for byte. Restored in its own commit rather than folded into 1C, so the rewrite above changed identities only |

Then: the full-history gitleaks scan rerun, `git push origin main:refs/heads/phase-1`, the PR into `main`, and the
first CI run reported as findings (below).

## S3: lab renames (after the PR was opened)

Web check, 2026-11-28: one web search per name, plus one per candidate name. "Notable" means a known product,
company or game, not every small app that shares a name. CacheCade and Skyforge are renamed, as decided at the
go. The other renames are **proposals for Cameron**.

| # | Lab (ID) | What the search found | Verdict |
|---|---|---|---|
| 12 | CacheCade (`cachecade-redis`) | LSI/Broadcom **MegaRAID CacheCade**, an SSD caching feature ([Thomas-Krenn](https://www.thomas-krenn.com/en/wiki/MegaRAID_CacheCade_SSD_Cache_overview), [Dell](https://www.dell.com/support/article/SLN156205/fr)). Also a PyPI package `cachecade`, a Flask caching decorator with a Redis backend ([PyPI](https://pypi.org/project/cachecade/)) | **Renamed → Joystash** (`joystash-redis`); no hits. Keeps the arcade pun (joystick + stash). "Larderbox", checked first, was also clean but doesn't fit an arcade chain |
| 15 | Skyforge (`skyforge-ssrf`) | **Skyforge**, an MMORPG by Allods Team with Obsidian, published by My.com, 2015, on PC, PS4, Xbox One and Switch ([Wikipedia](https://en.wikipedia.org/wiki/Skyforge), [Steam](https://store.steampowered.com/app/414530)) | **Renamed → Fogwick** (`fogwick-ssrf`); no hits |
| 10 | Quokka Rides (`quokka-jwt`) | **Quokka** (formerly Kryptowire), a mobile-app security vendor, in the same industry as IAV ([quokka.io](https://quokka.io/company)) | Propose **Numbat Rides** (`numbat-jwt`); no hits |
| 7 | Invoicer (`invoicer-xxe`) | **Invoicer.ai**, an invoicing SaaS that claims more than 1.1M customers, plus several apps named "Invoicer" ([SourceForge](https://www.sourceforge.net/software/product/Invoicer)) | Propose **Tallycrate** (`tallycrate-xxe`); no hits |
| 11 | OrbitQL (`orbitql-graphql`) | The exact name of the query language of the open-source Orbit-RS project ([docs](https://turingworks.github.io/orbit-rs/content/server/ORBITQL_COMPLETE_DOCUMENTATION.html)). The project is small, but in the same domain | Propose **OrreryQL** (`orreryql-graphql`); no hits |
| 5 | DocuVault (`docuvault-portal`) | No exact hit, but one letter away from **Docsvault**, a document-management product sold since 2003, in the same domain ([Capterra](https://www.capterra.com/p/125213/Docsvault/)) | Propose **Folderwell** (`folderwell-portal`) or keep; no hits |
| 2 | Ledgerly | Several small finance apps, such as an iOS net-worth tracker and some expense trackers ([App Store](https://apps.apple.com/app/id6773573490)) | Keep (none is notable) |
| 14 | FileFerry | A 2026 Shopify app and two small open-source file-transfer tools ([Shopify](https://apps.shopify.com/fileferry), [GitHub](https://github.com/ColumPaget/fileferry)) | Keep (all small, though in the same domain) |
| 9 | TaskTide | Small iOS task apps and a CodeCanyon template ([App Store](https://apps.apple.com/us/app/tasktide-taskmanagement/id6754100917)) | Keep |
| 8 | Snapfolio | A portfolio builder on Product Hunt with 5 followers ([Product Hunt](https://www.producthunt.com/products/snapfolio)) | Keep |
| 3 | ParcelPost | No product by that name. "Parcel post" is also a generic postal term | Keep |
| 1 | Acme Shop | "Acme" is the stock placeholder name; only small demos and templates use it | Keep |
| 4, 6, 13 | PingHub, GreetCard, Harbourline | No exact hits. The closest is Harborline Interactive, an indie developer | Keep |

Only 1, 12 and 15 are built so far. The others exist only in the docs, so renaming them is cheap until they
are built. The `oldtown-distro`, `bannerbay-services` and `weakcipher-tls` labs proposed for `infra-core`
weren't checked; they aren't among the 15.

**What the rename changed** (a separate commit on `phase-1`, made after the PR was opened):

| | Joystash (`joystash-redis` **1.2.0**, was `cachecade-redis` 1.1.0) | Fogwick (`fogwick-ssrf` **1.1.0**, was `skyforge-ssrf` 1.0.1) |
|---|---|---|
| Brand | Joystash, a fictional arcade chain | Fogwick Cloud, a fictional hosting company |
| Names the lab serves | cookie `joy_session`; env vars `JOY_*`, `JOYSTASH_ROLE`; cache keys `joystash:*` | `metadata.fogwick.internal`, `storage.fogwick.internal`; bucket `fogwick-backups`; header `X-Fogwick-Metadata-Token*`; presign parameters `X-Fog-*`; user-data `FOG_*`; region `fw-north-1`; key prefix `FOGT` |
| Unchanged | services, ports, flags, variants, the solver's steps, ground-truth entries | the same, plus D1-8: a hostname, never `169.254.169.254` |

- **Versions** are MINOR bumps under lab-format §9 (served names and behaviour change). Image names follow
  the new IDs, and each CHANGELOG says the lab was renamed.
- **Files changed:** catalogue, lab-format (worked example B), benchmark, ux, the wireframe fixtures, two
  comments in `api/`, and the schema test's lab ID.
- **Records left as they were:** the 1B review, the spike records in environment.md, `spikes/`, the review
  screenshots, and the roadmap's decision tables and log. Each now carries a one-line note about the rename
  instead.
- **Wireframe screenshots:** 18 re-rendered: dashboard ×3, workspace ×7, first run ×2, benchmark run ×2,
  launch ×3 and the palette. The render was checked first against the committed images from the old
  sources: 13 states were pixel-identical; the rest differ only in the ticking timer, focus or
  anti-aliasing. The old-to-new diffs then cover only the renamed text. Catalogue, lab detail and the index
  don't show the names and are unchanged. *Correction (push review): `lab-detail-dark-options.png` did show
  "Skyforge: link preview"; this check rendered only the default lab-detail state. Re-rendered at the push
  review, below.*
- **Checks** (2026-11-28, workstation):
  - ruff clean; pytest **212 passed** (the CI unit job's commands in the pinned Python image).
  - `iav labs build`, then `iav lab test` on a throwaway data volume with a throwaway account, as in CI:
    **6/6 PASS**: `acme-shop-sqli` 1.0.0, `fogwick-ssrf` 1.1.0 and `joystash-redis` 1.2.0, each vulnerable
    (every flag a match) and patched (no flag).
  - The Fogwick solver's user-data parsing was checked against the metadata service's template: it reads the
    endpoint and both buckets, not its fallbacks.
  - Your stack was stopped for the test and restarted afterwards on `iav-data`, now on the current code. The
    throwaway volume and its token file were removed.

## First CI run on GitHub (2026-11-28) — findings

[PR #1](https://github.com/cwsecur1ty/IAV/pull/1), run `46168658996`, on `ubuntu-latest`, which is now
**Ubuntu 26.04** (image 20261122.9.1) with Docker Engine **29.4.2** and Compose **v5.1.3**. Not re-run.

| Job | Result |
|---|---|
| secrets | ✓ (6 s): gitleaks, 8 commits scanned, no leaks found. **But see F2** |
| unit | ✓ (37 s): ruff "All checks passed!", **212 passed**, `tsc` and the SPA build OK |
| integration | ✗ (20 s): the six lab images built; **`iav up` failed in preflight (F1)**, so nothing after it ran |

**F1 — preflight reports port 80 "used by another process" on Linux (blocking; a product bug, not a flake).**
The step printed `FAIL listeners 80 (IAV_LABS_HTTP_PORT) is used by another process` (the route check
passed). On Linux, `port_free_posix()` in `tools/iav/__main__.py` returns False for *any* `OSError` from a
test bind, including `EACCES`. A non-root user, such as the runner's, may not bind ports below 1024. Docker
publishes port 80 fine, because dockerd runs as root. So the check fails without finding a conflict, and the
message names the wrong cause. Reproduced locally in `python:3.12-slim` as uid 1001 with
`net.ipv4.ip_unprivileged_port_start=1024` (the stock Linux value):
`port_free_posix('127.0.0.1', 80) = False` (raw bind: `PermissionError 13`), while port 8470 returns `True`.
Docker Desktop on Windows never takes this path (it lists listeners with `Get-NetTCPConnection`). Any Linux
user who runs `iav up` without root would hit the same false FAIL. *Consequence:* the buildx check,
`iav setup`, `iav lab test` and the integration tests have **not run on Linux yet**.
*Proposed fix (needs your go):* tell the errors apart. `EADDRINUSE` stays a FAIL (in use). For `EACCES`, list
the listeners instead (`ss -ltnH` from iproute2, on the runner) and PASS when nothing listens, noting that
the port is privileged and Docker publishes it as root. Also make the message say which case it was.
*Not recommended:* moving `IAV_LABS_HTTP_PORT` off 80 in CI, which would hide the bug from Linux users.

**F2 — CI's gitleaks ran without the private terms.** The step's environment shows `IAV_PRIVATE_TERMS:`
empty: GitHub would show `***` for a set secret, and the script's "private term(s) added" line is missing.
The GitHub API lists **no Actions secrets on the repo**: no variables, no environments, and no Dependabot or
Codespaces secrets either. The secret isn't stored where Actions reads it. Pushing leaked nothing: the
full-history scan run locally before the push, with the Windows username, the computer name and the Gmail
local part as terms, found nothing. *To fix (yours):* Settings → Secrets and variables → Actions → **New
repository secret** `IAV_PRIVATE_TERMS` (comma-separated). *Optional hardening:* make `tools/ci/gitleaks.py`
print a notice when no terms are set, so this shows in the log rather than passing silently. Fork PRs never
get secrets, so it shouldn't fail.

**F3 — minor:** the integration job's upload step warns "No files were found with the provided path:
artifacts/" because the job stopped before anything wrote there. This is expected while F1 blocks; the
`unit-results` artifact was uploaded.

Also checked: the run's token was `Contents: read, Metadata: read`; Actions' default workflow permissions are
`read`, and Actions can't approve pull requests.

## Push review (2026-11-29)

Cameron's review of the first push: keep the noreply address; F1 go, with three cases; the `IAV_PRIVATE_TERMS`
secret is now added (F2); F3 fine; Joystash and Fogwick accepted, plus all four proposals; a new CLAUDE.md
rule; update the PR description; push to `phase-1` and stop when CI is green. The message's second-device line
was again a placeholder, so that result is still not recorded.

**F1 — the preflight's port check on Linux and macOS** (`tools/iav/__main__.py`). A failed test bind no longer
means "in use". The check tells three cases apart, and each output line names the one it hit:

| Case | When | Output |
|---|---|---|
| (a) in use | the test bind gives `EADDRINUSE`, or it gives `EACCES` and a listener collides with `IAV_BIND` | `FAIL listeners  in use: 80 (IAV_LABS_HTTP_PORT) is used by nginx (pid 812) on 0.0.0.0. Stop that program or move IAV's ports …` |
| (b) permission denied, nothing listening | `EACCES` (a privileged port for this user), and no listener collides | `PASS low-ports  permission denied, nothing listening: … That's fine: Docker publishes the port as root.` |
| (c) rootless Docker | `EACCES`, and `docker info` lists `name=rootless` in `SecurityOptions` | `FAIL low-ports  rootless Docker: 80 (IAV_LABS_HTTP_PORT) is a privileged port …` with both ways out: move the port (`IAV_LABS_HTTP_PORT=8080`), or allow it as Docker's rootless docs describe (`net.ipv4.ip_unprivileged_port_start`, or `CAP_NET_BIND_SERVICE` on rootlesskit) |

- **Naming the process.** Listeners come from `ss -ltnp`. It names only the user's own processes; another
  user's process shows as "a process this user cannot see". Without `ss` they come from `/proc/net/tcp*`,
  which gives the owner's uid only ("a root process").
- **Can't list listeners at all:** `WARN low-ports  permission denied, not checked`.
- **Any other bind error** (for example, `IAV_BIND` isn't an address of this host): FAIL, with the reason.
- **Windows** keeps `Get-NetTCPConnection`, which already names the process, and prints the same "in use"
  message.
- **CI stays on port 80.**

**The lab subdomain port.** `IAV_LABS_HTTP_PORT` (default 80) has existed since 1A:
- compose publishes it;
- the API adds `:<port>` to every browser URL and reports it in `/api/system`;
- the dashboard shows it.

What was missing: the README now tells people to set it when port 80 is taken or Docker is rootless. A new API
test pins the URLs, and it was checked end to end (below).

**Found while checking it — a CLI bug on Windows.** Windows PowerShell 5.1 puts a UTF-8 byte-order mark in
front of input it pipes to a program: `"abc" | python -c …` read `b'\xef\xbb\xbfabc\r\n'` on this
workstation. So `$pw | .\iav.ps1 setup --password-stdin` (and `login --password-stdin`) created an account
whose password begins with an invisible U+FEFF. The CLI's own token worked, but signing in to the UI with the
real password failed with "Wrong username or password". `iav` now drops a leading mark, whether it is read as
UTF-8 or as the ANSI code page, from the piped password and from a piped username. CI pipes with `printf` on
Linux and was never affected. An account created this way before the fix keeps the hidden character in its
password: if a UI sign-in with the right password fails, that's why.

**F2.** `tools/ci/gitleaks.py` still prints `N private term(s) added from IAV_PRIVATE_TERMS (values not
shown)` when the secret arrives. It now also prints a `::warning::` annotation when the secret is empty,
instead of passing silently. The result for this push is in the handover, because CI runs after this commit.

**Renames** (catalogue and wireframe data; none of the four labs is built, so the catalogue entries are their
ground-truth drafts):

| Was | Now | Also changed |
|---|---|---|
| Quokka Rides: token service (`quokka-jwt`) | **Numbat Rides** (`numbat-jwt`) | — |
| Invoicer: XML import (`invoicer-xxe`) | **Tallycrate** (`tallycrate-xxe`) | flag path `/etc/tallycrate/flag` |
| OrbitQL (`orbitql-graphql`) | **OrreryQL** (`orreryql-graphql`) | — |
| DocuVault: document portal (`docuvault-portal`) | **Folderwell** (`folderwell-portal`) | flag path `/etc/folderwell/flag`; the benchmark wireframe's proposal toast |

- **Files:** `catalogue.md`, the wireframe fixtures, `benchmark-run.html` and `dashboard.html`. `git diff
  --stat` showed 22 insertions and 22 deletions.
- **Kept on purpose:** this document's S3 table and the roadmap's log keep the old names as records.
- **Wireframe screenshots:** 11 re-rendered, each diffed against a render of the same state from the previous
  sources: dashboard ×3, benchmark run ×2, catalogue ×2, lab detail ×2, `lab-detail-dark-options` and the
  palette. The changed pixels sit only where the renamed labs appear.
  - The catalogue images keep their committed state, Acme Shop and Joystash selected. That state was found by
    rendering each pairing against the committed image, and it matched within 2 px.
  - `lab-detail-dark-options` also fixes the Skyforge leftover (S3 correction above).
  - The workspace, launch and settings states differ only by 1–115 px of timer and anti-aliasing noise, so
    they were left as they were.

**CLAUDE.md:** a new rule under "How to work": after any scripted doc edit, run `git diff --stat` and check for
unexpected deletions before committing.

**Checks** (2026-11-29, workstation):

- **Unit job** (pinned `python:3.12-slim`, uid 1001, the CI unit job's commands): ruff "All checks passed!";
  **233 passed**. That is 212 before, plus 20 in `api/tests/test_cli_preflight.py` and one in
  `test_lifecycle.py` (browser URLs follow the port).
- **Real sockets, no fakes**, in `python:3.12-slim` with `net.ipv4.ip_unprivileged_port_start=1024`. The
  image has no `ss`, so the `/proc/net/tcp` fallback ran. There's no Docker in the container, so rootless
  was passed in.
  - Non-root, nothing listening: probe errno 13 → `PASS low-ports permission denied, nothing listening`.
  - The same with rootless: `FAIL low-ports rootless Docker: …`.
  - With root's `http.server` on `0.0.0.0:80`: `FAIL listeners in use: 80 (IAV_LABS_HTTP_PORT) is used by a
    root process on 0.0.0.0`. The non-root user got errno 13 and root got 98; both gave this result.
- **Port 8081, end to end** (Docker Desktop; throwaway data volume and account, password generated and never
  printed; your stack restored on `iav-data` afterwards):
  - `iav up` with `IAV_LABS_HTTP_PORT=8081` passed the Windows preflight. `iav-edge` published
    `127.0.0.1:8081`, and nothing on 80.
  - `/api/system` → `labsHttpPort 8081`. The instance's browser URL was `http://<id>-web.iav.localhost:8081/`.
  - `curl.exe` → 200 through 8081; port 80 refused the connection (curl exit 7); an unknown host on 8081
    → 404.
  - In Chrome, after signing in to the UI: the dashboard showed `*.iav.localhost:8081`, the workspace showed
    the `:8081` URL, and opening it gave 200 "Acme Shop".
  - The first two UI attempts failed to sign in. That's how the PowerShell bug above surfaced; the third
    passed with the fix.
- **`iav doctor` on Windows**, with your stack up: docker, ports, listeners, routes (24) and stack all PASS.

## F4 and F2: CI after the push review (2026-11-29)

Run [`46263803529`](https://github.com/cwsecur1ty/IAV/actions/runs/46263803529) on `9aaf2aa`:

| Job | Result |
|---|---|
| secrets | ✓ (7 s): 11 commits, no leaks found, but still without the private terms (F2 below) |
| unit | ✓ (31 s): ruff clean, 233 passed, `tsc` and the SPA build |
| integration | ✗ (4 min 57 s). Everything before the integration tests passed, on Linux for the first time: the preflight took case (b) (`PASS low-ports permission denied, nothing listening … Docker publishes the port as root`), the API image has only the compose plugin, `iav setup` worked and **`iav lab test` passed 6/6**. Then **1 failed, 63 passed**: F4 |

**F4 — a lab reached host services through its network's gateway.** `test_a_lab_cannot_reach_its_network_gateway`
failed with `probe_from_lab(…, '10.213.0.1', 22)` = `open`: the lab connected to the runner's SSH server.

- **Why.** `internal: true` stops Docker forwarding traffic *through* the host, but the host still takes the
  gateway address on an internal bridge, and traffic *to* that address is accepted. So every lab could reach
  any host service listening on all addresses. Docker Engine 28 added
  `com.docker.network.bridge.gateway_mode_ipv4: isolated` (internal networks only), which gives the bridge no
  address on the host.
- **Why the workstation passed.** On Docker Desktop the gateway is in the VM, and nothing there listened on the
  probed ports. The networking spike (a-6, c-7…c-13) called the gateway "unreachable" for the same reason
  (security-model T-3.6, now corrected). The test also stopped at the first open port, so 80, 443, 2375 and 8470
  were never probed in CI.
- **Reproduced on Docker Desktop 29.9.3** before the fix, on throwaway networks with RFC 5737 subnets (removed
  afterwards). A listener on all addresses in the VM's host network was `open` from a container on a default
  internal network, through its gateway. On an `isolated` network it was unreachable (errno 111), and
  container-to-container traffic still worked.

**Cameron's go** (decision log): `gateway_mode_ipv4: isolated` on every IAV internal network; `enable_ipv6: false`
on all IAV networks; `doctor` and `up` refuse Docker Engine below 28; a deterministic test with its own host
canary and a positive control; F4 into the security model as found and closed; F4 and F2 into this document in
the same commit; `iav lab test` and the full integration suite locally before pushing.

| Where | Change |
|---|---|
| Lab networks (`api/iav_api/override.py`) | Every generated network gets `driver_opts: {com.docker.network.bridge.gateway_mode_ipv4: isolated}` and `enable_ipv6: false` |
| Stack (`deploy/compose.yaml`) | The same option on `iav-app`, `iav-ctl` and `iav-edge`; `enable_ipv6: false` on all four networks, `iav-front` included |
| Linter, L-N09 (lab-format §4) | Every lab network in the normalised document must carry exactly that driver option and `enable_ipv6: false`, so a lab can't drop it, change it or add other bridge options (for example `trusted_host_interfaces`). *Added beyond the letter of the go: the linter checks what actually runs* |
| `iav up`, `iav doctor` | Refuse Docker Engine below 28: `FAIL docker engine 27.5.1 is too old: IAV needs Docker Engine 28 or later. IAV's internal networks use gateway_mode_ipv4=isolated, …`. The check moved into the shared preflight (`doctor` used to print the version with no minimum) |
| Upgrade path (found while testing) | Compose recreates a changed network in place, but it reconnected the running Traefik container **without its static addresses**. With no gateway, `.1` is an ordinary address, so Traefik got `10.212.1.1` and `10.212.4.1`, couldn't bind `10.212.1.2:8081` and stayed unhealthy (sidecars would also have rejected it: they trust only `10.212.4.2`). `iav up` now finds stack networks created before F4, stops the stack and lets Compose recreate it (the data volume is kept); it refuses while lab instances still use those networks. `doctor` lists them as a WARN |
| Integration test | Replaced, below |
| Docs | security-model T-3.8 (found and closed) and the T-3.6 correction; architecture §5 and §5.1; lab-format §3.2, §4 and the override example; environment (Engine 28+); README; a CLAUDE.md invariant |

**The test** (`tests/integration`), deterministic now:

- **The canary.** A container in the Docker host's network namespace (`--network host`: the runner itself on
  Linux, the VM on Docker Desktop) listens on all addresses on six ports the kernel picks, and reports the
  host's local IPv4 addresses from `/proc/net/fib_trie`. It runs from the `iav-solver` image: non-root,
  read-only, no capabilities, memory and PID limits.
- **Labs and sidecars reach none of it** (`test_a_lab_cannot_reach_a_host_listener`,
  `test_b_sidecar_cannot_reach_a_host_listener`). A probe container shares the lab's or the sidecar's network
  namespace and connects to every canary port on every non-loopback host address, plus the host side of each of
  its own networks (Docker's gateway if it reports one, and the subnet's first address). Every target is
  probed, in parallel; the assertion lists all that answered.
- **Positive control** (`test_the_host_reaches_its_own_listener`): from the canary's own namespace, every address
  and port answers.
- **Sensitivity control** (`test_a_plain_internal_network_does_reach_the_host_listener`): on a throwaway internal
  network without the option (`198.51.100.0/28`), the same probe does reach the canary through the gateway.
  That's F4 itself, so the negative tests can't pass by accident. *Added beyond the go.*
- **Network settings** (`test_iav_networks_are_ipv4_only_and_the_internal_ones_have_no_host_address`): the option
  and the IPv6 flag on `iav-app`, `iav-ctl`, `iav-edge`, `iav-front` and an instance network, from
  `docker network inspect`.

**Checks** (2026-11-29, workstation; Docker Desktop, Engine 29.9.3):

- **Unit job** (pinned `python:3.12-slim`, uid 1001, the CI unit job's commands): ruff "All checks passed!";
  **268 passed**. That is 233 before, plus 35: the engine check, the handling of networks created before F4, and
  the new L-N09 cases and fixtures.
- **`iav lab test`** on a throwaway stack (fresh data volume, account `f4-check`, password generated and never
  printed): **6/6 PASS**. Every solver captured every flag on the vulnerable variants and none on the patched
  controls.
- **The full integration suite**, on the same stack: **68 passed** in 109 s. That is 64 before, minus the old
  gateway test, plus the five above. The browser tests ran on installed Chrome (`IAV_BROWSER_CHANNEL=chrome`):
  this workstation's Playwright lacks its headless shell, and CI installs its own Chromium. The first local
  run had one failure, in the new positive control: it listed `127.0.0.1` twice, so the results had fewer
  entries than the targets (fixed). The two browser tests also errored in that run, for the Chromium reason.
- **What the canary saw** on Docker Desktop: host addresses `10.212.0.1` (`iav-front`, which isn't internal),
  `127.0.0.1`, `172.17.0.1` and two in `192.168.65.0/24`. None is on `iav-app`, `iav-ctl`, `iav-edge` or a lab
  network.
- **Upgrade path:** the stack was started from the previous `deploy/compose.yaml`, then `iav up` ran with the new
  one. It printed `WARN networks created before the isolated-gateway setting (push review F4): iav-app: …;
  iav-ctl: …; iav-edge: …`, then "recreating IAV's networks …", then `IAV is up`. Traefik was back on
  `10.212.1.2` and `10.212.4.2`, the three internal networks had `gateway_mode_ipv4=isolated`, and all four had
  IPv6 off.
- **`iav doctor`** afterwards, on your stack (back on `iav-data`): docker (29.9.3, "IAV needs 28 or later"),
  ports, listeners, routes, networks, the four images and the stack all PASS. No lab instances, and no test
  containers or networks left; the throwaway volume and token were removed.

**F2 — still no private terms in CI.** Cameron added `IAV_PRIVATE_TERMS` with `gh secret set`. The rerun of
only the secrets job (run `46263803529`, attempt 2, 14:32 UTC) still got an empty value: the step's environment
line for it was empty, and the job printed the new warning, `gitleaks: IAV_PRIVATE_TERMS is empty, so only the
shared rules run (no private terms)`. gitleaks itself: 11 commits, no leaks found. GitHub's API lists **0 Actions
secrets** on `cwsecur1ty/IAV`, and no environments, variables, Dependabot or Codespaces repository secrets. (The
check read only whether that line was empty; no value was printed.) So the secret isn't where Actions reads
it: probably set for another repository or another app. To fix: Settings → Secrets and variables → Actions →
New repository secret, or `gh secret set IAV_PRIVATE_TERMS --app actions --repo cwsecur1ty/IAV`. Until then,
the local pre-push scan is the only one with the terms.

### F2 — resolved (2026-11-29)

Reruns of only the secrets job on run [`46275789916`](https://github.com/cwsecur1ty/IAV/actions/runs/46275789916)
(the F4 commit, `378cfa1`). The summary lines were read from each attempt's log; no value was printed.

| Attempt (UTC) | After | Secrets job |
|---|---|---|
| 1 (14:59) | the push | `IAV_PRIVATE_TERMS is empty` · 12 commits, no leaks found |
| 2 (15:27) | Cameron added the secret in the web UI (Settings → Secrets and variables → Actions) | still empty · 12 commits, no leaks found |
| 3 (15:35) | the secret reached the job | `3 private term(s) added` · **111 leaks found**: one term was a mistake and matched 111 times in the scanned history ✗ |
| 4 (15:53) | Cameron replaced that term | `3 private term(s) added from IAV_PRIVATE_TERMS (values not shown)` · 12 commits scanned, **no leaks found** ✓ |

CI's scan now has the same private terms as the local hook. The unit and integration jobs of the same run were
green (268 and 68 passed), so all three checks passed on PR #1 before the merge.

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
