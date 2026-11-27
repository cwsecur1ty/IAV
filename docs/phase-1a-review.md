# Phase 1, slice 1A — review

Built 2026-11-27 on the workstation in [environment.md](environment.md) (Windows 11, Docker Desktop 4.100.1,
Engine 29.9.3). Scope: [roadmap.md](roadmap.md) → slice 1A. **Reviewed and approved by Cameron on 2026-11-27**
(decisions D1-1…D1-7 in the roadmap); committed locally as one commit. The open questions below are answered
there.

## Try it

```powershell
.\iav.ps1 labs build      # builds localhost/iav-lab-acme-shop-sqli-web:1.0.0 (nothing is pushed)
.\iav.ps1 up              # builds iav-edge, iav-api (with the SPA), iav-sidecar; starts the stack
start http://127.0.0.1:8470
```

The stack is running now with a review account; its login is in the git-ignored `iav.local.credentials`.
For your own first run instead: `.\iav.ps1 down; docker volume rm iav-data; .\iav.ps1 up; .\iav.ps1 setup-code`.

## What was built

| Area | Where | Notes |
|---|---|---|
| Stack | `deploy/compose.yaml`, `deploy/edge/`, `deploy/sidecar/` | `iav-edge` (Traefik 3.8.0, static config generated from env), `iav-api`, `iav-socket-proxy` (compose grants only); networks `iav-front` (Traefik only, non-internal), `iav-app`, `iav-ctl`, `iav-edge` (all internal), explicit subnets in `10.212.0.0/16` |
| API | `api/iav_api/` | FastAPI 0.165 / Starlette 1.10 / Python 3.12; SQLite; contract in [api.md](api.md) |
| Auth (D0-4) | `auth.py`, `security.py` | Setup code in a 0600 file, shown by `iav setup-code`, never logged; scrypt; bearer token in `sessionStorage`; no cookies; `Host` allowlist, `Origin` + JSON on state changes; throttle; CSP/COOP/CORP/`Origin-Agent-Cluster` |
| Launch | `instances.py`, `override.py`, `linter.py`, `netalloc.py`, `traefik.py` | normalise lab → pin local digests → allocate `/24`, sidecar address, port → override (PyYAML) → normalise lab + override → **lint (N rules)** → `up` the exact linted JSON → healthchecks → Traefik routes → *Ready* only once Traefik reports the routers loaded |
| Sidecar (D0-3) | `deploy/sidecar/` | HAProxy 3.4.8; binds to its own edge address; accepts only Traefik's `10.212.4.2`; `cap_drop: ALL`, read-only, uid 99, no ports |
| UI | `web/` | React 19.3 + TypeScript 7 + Vite 8, `wire.css` from the wireframes; First run, Sign in, Dashboard, Catalogue, Lab detail, Launch progress, Workspace (Access tab, Stop) |
| Host CLI | `iav.ps1`, `tools/iav/` | stdlib-only Python: `up`, `down`, `status`, `setup-code`, `labs build`, `logs` |
| Lab | `labs/acme-shop-sqli/` | Flask app with fictional data; consume-and-scrub entrypoint; patched variant; solver written (runs in 1C) |
| Tests | `api/tests/` | 49 pytest tests: auth, request checks, every N rule failing, override + lint, allocators |

## Evidence (commands run, real results)

| Check | Result |
|---|---|
| `pytest` (scratch venv, Windows host) | **49 passed** |
| `.\iav.ps1 up` | exit 0; `iav-edge`, `iav-api` healthy |
| Host listeners (`Get-NetTCPConnection`) | 102 ports, **all `127.0.0.1`** (UI 8470, labs HTTP 80, 49200–49299) |
| Networks | `iav-front` internal=false: only `iav-edge`; `iav-app`, `iav-ctl`, `iav-edge` internal=true |
| API image | `cli-plugins/`: `docker-compose` only (**no buildx**); runs as uid 10001 |
| `Host: evil.example:8470` | 404 at Traefik (no router); the API also returns 421 (unit test) |
| Response headers | CSP with `frame-ancestors 'none'`, COOP/CORP `same-origin`, `Origin-Agent-Cluster: ?1`, no `Set-Cookie` |
| Launch via API | `running` in ~5–6 s; lint 0 errors 0 warnings; `127.0.0.1:49200` → 200 and `http://<id>-web.iav.localhost/` → 200 (`Server: Werkzeug/3.1.9`) **immediately after Ready** |
| First attempt | Ready was reported ~1 s before Traefik served the route (both URLs 404, then 200 three seconds later) → fixed: the API waits on Traefik's read-only API (on `iav-app` only; port 8081 refused from the host) |
| Stop | containers, the instance network and volumes removed; 0 lab containers left |
| API restart with a running instance | reconcile kept it; route rewritten; 200 |
| Sidecar (D0-3), two instances | sidecar A → B's listener: 0 response bytes (refused); A → its own listener: refused; B listens on `10.212.4.17:9000` only; `ip addr add 10.212.4.2/22`: **EPERM**; `AF_PACKET` socket (`arping`): **EPERM**; CapPrm/CapEff/CapBnd all 0; root read-only; no ports. Note: ICMP echo works (Docker's default `ping_group_range 0 2147483647` — datagram ICMP, kernel-chosen source, not spoofable) |
| Variants from the host (`curl.exe`, 127.0.0.1 port) | vulnerable: bypass `POST /login` → 302, `/admin` → 200; **patched: 401, `/admin` → login** |
| Digests | `--provenance=false` / no default attestations: rebuilding unchanged images keeps their digest (lab `9c6de926…`, sidecar `b69bdff5…`) |
| UI walkthrough (Playwright 1.65.2 + Chrome 158, real stack) | first run → sign in in a new tab → catalogue → launch → workspace → lab via subdomain and via port → bypass → stop; **no console errors** |

## Screenshots (`docs/screenshots/phase-1a/`, real stack, 1440×900 dark unless noted)

`01-first-run` · `02-sign-in` · `03-dashboard-empty` · `04-catalogue` · `05-lab-detail` · `06-launch-progress` ·
`07-workspace-access` · `08-lab-via-subdomain` · `09-lab-admin-via-127-port` · `10-dashboard-running` ·
`11-workspace-light` · `12-workspace-narrow` (390 px, full page) · `13-stop-confirm` · `14-stopped`

## Where 1A departs from the plan or the docs

- **Launch linter in 1A** (you put the linter in 1B): CLAUDE.md forbids starting containers unlinted, so the
  N-stage rules run on every launch now; 1B adds stages R and M and a passing/failing fixture per rule.
- **Traefik's read-only API on `iav-app`** (architecture §4, updated): needed so *Ready* is true.
- **Launch steps** are `prepare → lint → start → healthy → ready` (api.md, updated).
- **Flags:** the lab shows a placeholder until 1B injects HMAC flags; the solver therefore can't capture one yet.
- **UI:** no TanStack/Radix/Tailwind (architecture §2 lists them) — 1A reuses `wire.css` directly with plain
  React; revisit in Phase 3. A "Recently finished" list on the Dashboard (so a failed launch stays reachable).
  Features after 1A are shown disabled with their phase.
- **Dev dependencies' lockfile** is compiled on Linux (CI); on Windows, pytest needs `colorama`, so the local
  run installed the dev tools without hash checking (scratch venv only).

## Open questions

| ID | Question | Rec |
|---|---|---|
| D1-1 | D0-15 "Phase 2" after the swap | New Phase 2 (benchmark) — placed there |
| D1-2 | Lab port range inside Windows' dynamic range | Move the default below 49152 |
| D1-3 | Local image names `localhost/iav-…` until a registry is approved | Keep |
| D1-4 | Separate loopback IP for lab ports | Not now (not spiked) |
| D1-5 | UI dev server: none (a Vite proxy would have to forge `Origin`) | Keep none; iterate with build + API |
| D1-6 | Phase labels on disabled nav items: Instances and Settings say "Later" | Instances → 1B, Settings → Phase 3 |
| D1-7 | Commit 1A as one local commit after your review? | Yes, once you've looked |

Housekeeping: Docker volume `iav-web-node-modules` (the UI build cache) can be removed with
`docker volume rm iav-web-node-modules`; the Phase 0 spike images are still cached.
