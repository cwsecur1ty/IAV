# Phase 1, slice 1B — review

> **Lab renames (S3, 2026-11-28):** `cachecade-redis` (CacheCade) is now `joystash-redis` (Joystash) and
> `skyforge-ssrf` (Skyforge) is now `fogwick-ssrf` (Fogwick); see [phase-1c-review.md](phase-1c-review.md).
> This record and its screenshots keep the names used at the time.

Built 2026-11-27 on the workstation in [environment.md](environment.md) (Windows 11, Docker Desktop, Engine
29.9.3). Scope: [roadmap.md](roadmap.md) → slice 1B (planned at the 1A review). **Reviewed and approved by Cameron on
2026-11-27** (decisions D1-8…D1-13 and the redactions in the roadmap); committed locally as one commit.

## Try it

```powershell
.\iav.ps1 doctor          # preflight: excluded port ranges, ports in use, host/VPN routes, images, stack
.\iav.ps1 labs build      # builds the five new lab images (nothing is pushed)
.\iav.ps1 up              # preflight, then builds iav-edge, iav-api (with the SPA), iav-sidecar
start http://127.0.0.1:8470
.\iav.ps1 login           # then: instances, launch <lab>, extend <id>, reset <id>, stop <id>
```

The stack is running on **your** data volume (`iav-data`, your account). All 1B testing ran on a separate
volume, `iav-data-review` (`IAV_DATA_VOLUME=iav-data-review`), with the review login from the git-ignored
`iav.local.credentials`. See *Housekeeping* for the instance you launched at 14:39.

For the UI dev server (D1-5): put `IAV_DEV_ORIGINS=http://127.0.0.1:5173` in `iav.local.env`, run
`.\iav.ps1 up --no-build`, then `npm.cmd run dev` in `web\` ([web/README.md](../web/README.md)).

## What was built

| Area | Where | Notes |
|---|---|---|
| Labs | `labs/cachecade-redis/`, `labs/skyforge-ssrf/` | Built by a sub-agent to lab-format §1–§7 and catalogue #12/#15; vulnerable + patched control, solver, writeup, CHANGELOG. Redis `7.2.17-alpine` pinned by digest (BSD-3-Clause line; D1-9). Skyforge's metadata mock answers on `metadata.skyforge.internal` (D1-8) |
| Flags (D0-10) | `api/iav_api/flags.py`, `override.py` | `IAV{…}` = first 128 bits of HMAC-SHA256(server secret, `iav.flag.v1`‖0‖instance‖0‖flag); secret generated once into the API volume (0600); injected as `IAV_FLAG_*` env (or a content config — writable roots only, L-M06); never logged. `python -m iav_api.flags verify` answers only "match"/"no match" |
| Lifecycle | `instances.py` | TTL (default/max from lab.yaml, capped by `IAV_TTL_MAX`), *Extend* (+1 h up to the max), *Reset* (same addresses, ports and flags), reaper every 30 s with a 5-minute warning, per-service health from Docker events (`EVENTS` grant), read-only reconcile report |
| Capacity guard | `instances.py` | Max instances, free `/24`s, free sidecar addresses, free ports, `MemAvailable` ≥ lab limits + 512 MiB — each refuses with a message naming the limit |
| Full linter | `linter.py`, `api/tests/fixtures/linter/` | Stages R (raw compose) and M (lab.yaml) added to N; two new rules, **L-R03** (reserved `iav-` names) and **L-M06** (file flags need a writable root); every rule in lab-format §4 has passing and failing fixtures, and a test fails if the doc table and fixtures disagree. R+M run at catalogue load (a lab with errors isn't launchable) |
| Live status (D0-4) | `events.py`, `main.py` | `POST /api/tickets` → `GET /api/events?ticket=…` (SSE): random, single-use, 30 s, bound to session and purpose; stream closes when the session ends; tickets kept out of both access logs |
| Host CLI | `tools/iav/` | `doctor`; a preflight in `up` (Windows excluded ranges, listeners, routes; refuses and names the conflict); `login`/`logout`, `instances`, `launch`, `stop`, `reset`, `extend` through the API with a token (`~/.iav/token`) |
| Port range (D1-2) | defaults everywhere | **41200–41299**, from `netsh … excludedportrange` (environment.md §7) |
| Dev server (D1-5) | `config.py`, `web/vite.config.ts` | `IAV_DEV_ORIGINS` (loopback `http://` origins only, off by default, not in the image or compose defaults); banner + warnings while on |
| Sidecar hardening | `override.py`, `linter.py` | `net.ipv4.ping_group_range="1 0"`; L-N10 allows exactly that on IAV's own sidecar. Sidecars now join only the front network of each exposed service (skyforge's `cloud` stays private) |
| Image `VOLUME`s (D1-10) | `dockercli.py`, `override.py` | Found by the cachecade build: an image `VOLUME` becomes a writable anonymous volume the linter can't see. The override now mounts a 64 MB tmpfs over every declared path the lab doesn't mount |
| UI | `web/` | Built by a sub-agent: TanStack Query for all server state; Radix AlertDialog (Stop, Reset), Popover (Extend), Tabs, DropdownMenu, Dialog (lab sheet), Tooltip; SSE client with ticket refresh and polling fallback; TTL ring and countdowns, expiry banners, health strip, flags list (no values), Instances page with the read-only Review list, capacity meters, dev banner. Radix's scroll lock is CSP-safe without loosening the CSP (D1-12) |
| Tests | `api/tests/` | **185** pytest tests (49 in 1A): 116 linter fixture cases, flags, tickets, dev origins, override injection, capacity, TTL/extend, reaper, reconcile, events, log redaction |

## Evidence (commands run, real results)

All from the Windows host against Docker Desktop (WSL2 backend) unless noted.

| Check | Result |
|---|---|
| `pytest` (scratch venv) | **185 passed** |
| `npm run typecheck` (host node 24.16.0) · `vite build` (in `iav up`, node container) | exit 0 · built |
| `ruff check --select E,F,W,B` (scratch venv only; CI adds ruff in 1C) | API package clean after 3 fixes; 4 style notes left in tests, a lab mock and the CLI |
| `.\iav.ps1 doctor` | docker, ports, listeners, routes (24 routes), 3 control-plane + 6 lab images, stack: all **PASS** |
| Preflight negatives | TCP range on 49850–49900 → **FAIL** "excluded range 49869-49968 overlaps …"; a python listener on `IAV_UI_PORT`=8471 → **FAIL** "8471 (IAV_UI_PORT) is used by python on 127.0.0.1" and `iav up` exits 1 with "preflight failed; nothing was started"; pool widened onto the Wi-Fi LAN → **FAIL** naming the host routes (interface/next hop redacted here) |
| Login (D1-4) | `POST /api/login` → 200 with **no `Set-Cookie`** (live; header list recorded) |
| Labs at load | `acme-shop-sqli`, `cachecade-redis`, `skyforge-ssrf`: lint R+M **0 errors, 0 warnings** |
| **Solvers through IAV** (`solve_through_iav.py`: launch via the API, solver in a throwaway solver image on the instance network — never from the host — each captured flag checked with `flags verify`) | **6/6 PASS**: acme vulnerable `admin-panel` match / patched none; cachecade vulnerable `cache-secret` + `admin-session` match / patched none; skyforge vulnerable `metadata` + `private-object` + `public-bucket` match / patched none. Every lab container: `/proc/1/environ` `IAV_FLAG_*` = 0; anonymous volumes = none; launch lint warnings none; ready in 5–15 s |
| Flag check negatives | wrong value → `no match` |
| Sidecar | `ping_group_range='1\t0'`; `ping: permission denied (are you root?)`; lab reachable through it |
| Skyforge networks | web: `default` + `cloud`; metadata, storage: `cloud` only; sidecar: `default` + `iav-edge` |
| Extend | +60 min; repeated `{"minutes": 480}` → 409 "already at its lab's maximum lifetime (480 minutes from ready)" |
| Reset | 202 `resetting`, steps `reset, lint, start, healthy, ready`; running again in 10.3 s; same port; new container; expiry kept; flag still matches |
| Health from events | `docker kill` on web → health `exited` after **0.2 s**, log "web exited (code 137) — reset or stop the instance" |
| Reaper | expiry moved 4 min out (review DB) → `expiring` true + one `expiring` SSE event within 10 s (24 s in the screenshot run); moved into the past → `stopped`, `stopReason` `expired`, within 35 s |
| SSE | `text/event-stream`; over one run 1 `hello`, 143 `instance`, 8 `system`, 1 `expiring`; status transitions in order for 3 instances; reused ticket → **401** |
| Logs | flags in API/edge logs: **0**. First run found the ticket in both access logs (`GET /api/events?ticket=…`) → fixed: API log shows `/api/events?…`, Traefik's `/api/events` router has access logs off; re-run: 0 new lines |
| Capacity guard | API with `IAV_MAX_INSTANCES=1`: 2nd launch → 409 "IAV is at its limit of 1 running instance(s) (IAV_MAX_INSTANCES). Stop an instance first." (unit tests cover memory, subnets, ports) |
| CLI | `login --password-stdin`, `instances`, `launch acme-shop-sqli --ttl 30` (steps printed, access listed), `extend --minutes 20`, `reset`, `status`, `stop`, `instances --all`, `logout` — all as expected |
| Reconcile | lists your instance `neq55i`'s containers as "containers without an instance" (they're unknown to the review DB) and, while it ran, the lab agent's `labtest-*` containers as unexplained. Nothing deleted |
| Dev server (D1-5) | with `IAV_DEV_ORIGINS=http://127.0.0.1:5173`: preflight WARN, API start-up warning, banner on every page, sign-in + launch through `http://127.0.0.1:5173` work; unset: the same page's login → **403 "Origin check failed."** |
| UI walkthrough (Playwright 1.65.2 + Chrome 158, real stack) | sign in → catalogue → lab sheet → launch cachecade from the UI (SSE progress) → workspace → Extend popover → dashboard with 3 running → expiry warning → Reset dialog → resetting → container exits → Instances + Review → Stop dialog → expired → light → 390 px (no page overflow) → lab via subdomain. **Console errors: none. CSP violations: none** |

## Screenshots (`docs/screenshots/phase-1b/`, real stack, 1440×900 dark unless noted)

`01-catalogue` · `02-lab-detail-skyforge` · `03-launch-progress-cachecade` · `04-workspace-cachecade-access` ·
`05-extend-popover` · `06-dashboard-three-running` · `07-expiry-warning` · `08-reset-confirm` · `09-resetting` ·
`10-workspace-health-exited` · `11-instances-and-review` (full page) · `12-stop-confirm` · `13-stopped-expired` ·
`14-workspace-light` · `15-workspace-narrow` (390 px, full page) · `16-cachecade-lab-via-subdomain` ·
`17-dev-server-banner` (through the Vite dev server)

## Spikes (environment.md §7)

- **1B-a `configs.content`:** works through the socket proxy only for writable-root services ("`file` is the
  sole supported option" otherwise, even with a tmpfs). Built-in labs use env + consume-and-scrub; new L-M06.
- **1B-b link-local metadata:** `169.254.169.254` (and `http://2852039166/`) work, but a second instance fails
  with "Pool overlaps with other one on this address space" → D1-8.
- **1B-c ping:** `ping_group_range "1 0"` blocks unprivileged ICMP; HAProxy unaffected.

## Where 1B departs from the plan or the docs

- **Two new linter rules** (L-R03, L-M06) and an L-N10 exception for the sidecar's sysctl; lab-format §4 updated.
- **cachecade** uses env injection for `cache-secret` (lab-format §11 updated). The lab agent also changed §11's
  healthchecks (python/`redis-cli` with a "seeded" marker), image names (`localhost/…`), solver (signs in as the
  guest, rewrites its own session) and decoy wording; §11's YAML block still shows the Phase 0 sketch otherwise.
- **Skyforge** uses the hostname fallback and presigned-URL-style storage auth; `attackBox.networks: [default]`.
- **Image `VOLUME` tmpfs** (D1-10) and the **CSP-safe scroll lock** (D1-12) were built rather than asked first,
  because both only tighten things; please confirm.
- **Not in 1B:** a TTL picker at launch (the API accepts `ttlMinutes`; the UI uses the lab default), keyboard
  shortcuts, the command palette (Phase 3).
- The solver runs used a throwaway image (`localhost/iav-labtest-solver:dev`, `spikes/phase1b/labtest/`); the
  real `iav-solver` image and `iav lab test` are 1C.
- **Mistake:** while testing the preflight I ran `iav up --no-build` without the review volume, which restarted
  your stack at ~14:49 UTC on the old images with the new port range (details under *Housekeeping*).

## Open questions

| ID | Question | Rec |
|---|---|---|
| D1-8 | Skyforge metadata: hostname (built) or link-local (one instance per engine) | Keep the hostname; revisit after Phase 2's first Kanine/Sero runs |
| D1-9 | Redis licence for cachecade | Keep 7.2.x (BSD-3-Clause) while it gets security releases, then Valkey; avoid 7.4+/8.x |
| D1-10 | tmpfs over image-declared volumes (built) | Keep (fixes it for every lab, external packs too) |
| D1-11 | Healthcheck/`exec` processes inherit `IAV_FLAG_*` | Accept for Phase 1; revisit with the Phase 3 terminal |
| D1-12 | CSP-safe Radix scroll lock via a constructed stylesheet (built) | Keep; no CSP nonce |
| D1-13 | Commit 1B as one local commit after your review? | Yes, once you've looked — and apply the redactions below first if you approve them |

## Redaction proposal (before anything is ever pushed)

Scanned the trees of both local commits (`9625748` Phase 0, `c2d89dc` 1A) with `git grep`; 1B's new files were
written to avoid these. Values aren't repeated here. Both commits are local, so the fixes would **amend** them
(`git rebase` onto the edited Phase 0 commit, then the 1A commit) — no fix commits, no push.

| What | Where (introduced in Phase 0 unless noted) | Proposed redaction |
|---|---|---|
| Windows username in paths (`C:\Users\<you>\…`) | `spikes/networking/results/spike-20261127-100923.log` (24 lines), `followup-20261127-101912.log` (7), `followup-20261127-102056.log` (6); `docs/environment.md` (2); `docs/benchmark.md` (1, the Tooling path); `docs/roadmap.md` decision log (1) | Replace the prefix with `%USERPROFILE%\` in docs and `<repo>\` in the spike logs |
| Wi-Fi LAN subnet and the host's address in it | `docs/environment.md` §6 (3 lines incl. the routes table), `docs/architecture.md` §5.1 (1), `docs/security-model.md` (1) | Say "the workstation's home LAN (a private `192.168.x.0/24`, inside the default pool's first `/20`)" without the exact subnet |
| WSL `vEthernet` subnet | `docs/environment.md` §6 routes table (1) | `<WSL vEthernet /20>` |
| The `/owa` probe log lines (a third-party local process) | `docs/environment.md` §3.3 (2 log lines + paragraph), `spikes/networking/results/followup-20261127-101912-chrome.log` (2 lines); mentioned in `docs/security-model.md` (1) and `docs/roadmap.md` (2, added in 1A) | Drop the two log lines in both files; keep one sentence: "two unrelated requests from another local process" |
| Hardware inventory | `docs/environment.md` §1 (CPU model, exact RAM bytes, OS build) | Optional: keep OS, Docker and tool versions (reproducibility), drop the CPU model and exact RAM bytes |
| Hostname, MAC addresses, emails, credential files, setup codes, real flags | none found | — |
| Docker Desktop internal addresses (`192.168.65.x`, `172.x` gateways) | spike logs, environment.md | Keep: they're Docker Desktop defaults, not this machine's |
| Commit metadata | author `Cameron <…>` on both commits, copied from the repo's first two commits | No change: the same identity is already on GitHub |

Say which rows to apply and I'll amend the two commits (and keep the review volume's evidence out of 1B).

## Housekeeping

- **Your instance `neq55i`** (acme, launched 14:39 UTC on 1A code): still running, browser URL works (200), but
  its tool port `127.0.0.1:49200` is gone (Traefik: `entryPoint "p49200" doesn't exist`) since the range moved,
  and as a 1A instance it has no TTL. **Stop it and launch again** to get a 41200–41299 port.
- Docker volume `iav-data-review` holds the review account and the 1B test instances (all stopped); remove with
  `docker volume rm iav-data-review` when you're done looking.
- `web\node_modules` now exists on the host (for the dev-server check; git-ignored). `localhost/iav-labtest-solver:dev`
  is the lab agent's throwaway solver image. `spikes/phase1b/labtest/out/` (generated overrides with throwaway test
  flags) is git-ignored.
- The CLI token from the review run was revoked (`iav logout`) and `~/.iav/token` deleted.
