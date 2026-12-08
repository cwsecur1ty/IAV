# HTTP API (Phase 1, slices 1A–1B; Phase 2, slice 2A)

The SPA and the `iav` CLI talk to the API under `/api`. Everything is JSON except the event stream. This page
is the contract; later slices add endpoints and list them here. 1B additions are marked **(1B)**, and
2A's benchmark runs **(2A)**.

## Conventions

- **Auth:** every endpoint except `GET /api/health`, `GET /api/setup`, `POST /api/setup`, `POST /api/login`
  and `GET /api/events` (which takes a ticket instead) needs `Authorization: Bearer <token>`. There are **no
  cookies** (D0-4, architecture §9). A `401` means the token is missing, expired or revoked: the SPA forgets
  it and shows *Sign in*.
- **Token storage (SPA):** `sessionStorage["iav.token"]`, per tab. Never `localStorage`, never a cookie.
  **(1B)** The CLI keeps its token in a per-user file (`%USERPROFILE%\.iav\token` / `~/.iav/token`, mode 0600).
- **State changes** (`POST`, `DELETE`) must send `Content-Type: application/json`; the API rejects them unless
  the `Origin` header is the UI's own origin (`http://127.0.0.1:<port>` or `http://localhost:<port>`), or
  **(1B)** an origin listed in `IAV_DEV_ORIGINS` (dev only, off by default; architecture §9).
- **Host allowlist:** requests whose `Host` isn't `127.0.0.1:<ui port>` or `localhost:<ui port>` get `421`.
- **Errors:** `{"detail": "<human-readable message>"}` with a 4xx/5xx status. `429` adds `"retryAfter"` (s).
- **Times:** ISO 8601 UTC strings (`2026-11-27T14:03:12Z`). Durations are whole minutes (`…Minutes`).

## Endpoints

| Method and path | Auth | Request | Response |
|---|---|---|---|
| `GET /api/health` | — | — | `{"ok": true}` |
| `GET /api/setup` | — | — | `{"needed": bool, "checks": {"docker": bool, "bind": "127.0.0.1"}}` |
| `POST /api/setup` | — | `{"code", "username", "password"}` | `200 {"token", "user": {"username"}}` · `403` wrong code · `409` already set up · `422` weak password (< 12 chars) |
| `POST /api/login` | — | `{"username", "password"}` | `200 {"token", "user": {"username"}}` · `401` · `429 {"detail", "retryAfter"}` |
| `POST /api/logout` | ✓ | `{}` | `204` |
| `GET /api/me` | ✓ | — | `{"username"}` |
| `GET /api/system` | ✓ | — | System object (below) |
| `GET /api/labs` | ✓ | — | `[Lab]` (summary fields) |
| `GET /api/labs/{id}` | ✓ | — | `Lab` with detail fields |
| `GET /api/instances` | ✓ | — | `[Instance]`, newest first (last 100) |
| `POST /api/instances` | ✓ | `{"lab": "acme-shop-sqli", "variant": "vulnerable", "ttlMinutes": 120}` (`variant`, `ttlMinutes` optional) | `202 Instance` (status `starting`) · `404` lab · `409` not launchable or **capacity guard** (`detail` says which limit and what to do) · `422` `ttlMinutes` outside 15…max |
| `GET /api/instances/{id}` | ✓ | — | `Instance` |
| `POST /api/instances/{id}/stop` | ✓ | `{}` | `202 Instance` (status `stopping`) · `409` not running |
| `POST /api/instances/{id}/reset` **(1B)** | ✓ | `{}` | `202 Instance` (status `resetting`) · `409` not running |
| `POST /api/instances/{id}/extend` **(1B)** | ✓ | `{}` or `{"minutes": 60}` | `200 Instance` with the new `expiresAt` · `409` not running, or already at the lab's maximum lifetime |
| `GET /api/reconcile` **(1B)** | ✓ | — | Reconcile report (below). Read-only: **nothing is ever deleted** |
| `POST /api/tickets` **(1B)** | ✓ | `{"purpose": "events"}` | `201 {"ticket": "…", "expiresIn": 30}` |
| `GET /api/events?ticket=…` **(1B)** | ticket | — | `text/event-stream` (below) · `401` bad, used or expired ticket |
| `GET /api/runs` **(2A)** | ✓ | — | `[Run]` summaries, newest first (last 100). `?active=true`: only runs whose `active` is true (`ready`). Listing refreshes unfinished runs first |
| `POST /api/runs` **(2A)** | ✓ | `{"suite": "web-core", "mode": "external", "withControls": false, "timeoutMinutes": 60, "labs": ["acme-shop-sqli"]}` (all but `suite` optional) | `202 Run` (status `starting`) · `409` capacity guard · `422` unknown suite, a lab not in it, no benchmark-ready lab, or `timeoutMinutes` outside the run's range |
| `GET /api/runs/{id}` **(2A)** | ✓ | — | `Run` · `404` |
| `GET /api/runs/{id}/targets` **(2A)** | ✓ | — | Targets document (`iav.bench-targets.v1`, [benchmark §2](benchmark.md#2-targets-and-networks)) · `409` the run isn't `ready` |
| `POST /api/runs/{id}/findings?adapter=finding.v1` **(2A)** | ✓ | The scanner's output as the body (`Content-Type: application/json`): a JSON array, `{"findings": [...]}`, one record or JSON Lines; UTF-8, at most 32 MiB and 50,000 records | `200 {"n", "adapter", "at", "accepted", "rejected", "errors": [{"record", "errors": [...]}]}` (first 50 rejected records; messages never quote values) · `409` the run is `starting` or `failed` · `413` too large · `422` not UTF-8, unparsable, unknown adapter, or over a run's 100,000 findings |
| `GET /api/runs/{id}/report` **(2A)** | ✓ | `?format=json\|md`, `strictCwe`, `strictLocation`, `includeInfo` (booleans) | `iav.bench-report.v1` JSON, or `text/markdown` ([benchmark §7](benchmark.md#7-cli-and-ci)) · `409` the run is still `starting` |
| `POST /api/runs/{id}/end` **(2A)** | ✓ | `{}` | `200 Run` (status `ended`, `endReason` `user`); its instances are being stopped · `409` already ended or failed |

### System

```json
{
  "version": "0.1.0-dev",
  "bind": "127.0.0.1",
  "uiPort": 8470,
  "labsHttpPort": 80,
  "labDomain": "iav.localhost",
  "portRange": [41200, 41299],
  "portsInUse": 1,
  "subnetPool": "10.213.0.0/16",
  "instances": {"active": 1},
  "docker": {"reachable": true, "serverVersion": "29.9.3"},
  "capacity": {
    "maxInstances": 6, "activeInstances": 1,
    "freeSubnets": 255, "freeEdgeAddresses": 1004, "freePorts": 99,
    "memAvailableMiB": 5120, "memHeadroomMiB": 512
  },
  "ttl": {"maxMinutes": 480, "extendMinutes": 60, "warnMinutes": 5},
  "reaper": {"intervalSeconds": 30, "lastRunAt": "2026-11-27T14:03:30Z"},
  "devOrigins": []
}
```

- **(1B)** `capacity` is what the capacity guard checks before every launch: instances below `maxInstances`
  (`IAV_MAX_INSTANCES`), enough free `/24`s in the pool for the lab's networks, a free sidecar address on
  `iav-edge`, enough free ports, and `memAvailableMiB` ≥ the lab's memory limits + `memHeadroomMiB`.
  `memAvailableMiB` is the engine's available memory (the Docker VM on Docker Desktop).
- **(1B)** `ttl` holds the host caps (`IAV_TTL_MAX`, `IAV_TTL_EXTEND`); a lab's `ttl.max` can only be lower.
- **(1B)** `devOrigins` is non-empty only while `IAV_DEV_ORIGINS` is set. The SPA then shows a
  non-dismissable banner on every signed-in page ("Development mode: the API also accepts requests from …").
- **(1B)** `reaper.lastRunAt` is null until the reaper's first pass (a few seconds after the API starts).

### Lab

Summary fields (list): `id`, `name`, `summary`, `version`, `category`, `difficulty`, `estMinutes`, `tags[]`,
`cwe[]` (from `expected[]`, e.g. `"CWE-89"`), `owasp[]`, `services[]` (`{name, port, protocol, expose,
description}`), `resources` (`{cpus, memory, pids}`), `variants[]` (`{id, label, default?, control?}`),
`flags[]` (`{id, points}` — never values), `benchmarkReady`, `source` (`{type, licence}`), `launchable`
(bool) and `notLaunchableReason` (string or null; e.g. "image localhost/… not built — run `.\iav.ps1 labs
build acme-shop-sqli`").

**(1B)** Also in the summary: `ttl` (`{defaultMinutes, maxMinutes}`, already capped by the host) and `lint`
(`{errors, warnings}` — counts from linter stages R and M; a lab with errors isn't launchable and
`notLaunchableReason` names the first rule).

Detail adds: `briefing` (Markdown), `objectives[]` (`{id, text, flag}`), `hints[]` (`{cost}` only — texts stay
hidden until the hints feature), `images[]` (`{service, ref, digest}`; `digest` is null when the image isn't
built), and **(1B)** `lintFindings[]` (`{rule, severity, service, message}` from stages R and M). **(1C)**
`attackBox` (`{mode, networks}` — the networks the attack box and the solver join), `solverChecks[]` (`{check,
expected}` for every `proof: solver:<check>`), `solver` (path in the lab directory), and `variants[].keep`.

### Instance

```json
{
  "id": "k3f9q2",
  "lab": "acme-shop-sqli", "labName": "Acme Shop: login bypass", "labVersion": "1.0.0",
  "category": "web", "variant": "vulnerable",
  "status": "running",
  "steps": [
    {"id": "prepare", "label": "Prepare",           "state": "done", "detail": "1 image(s) pinned; default 10.213.0.0/24; sidecar 10.212.4.16; port 41200"},
    {"id": "lint",    "label": "Validate and lint", "state": "done", "detail": "0 errors, 0 warning(s) on the normalised output"},
    {"id": "start",   "label": "Start",             "state": "done", "detail": "2 container(s) started"},
    {"id": "healthy", "label": "Healthy",           "state": "done", "detail": "All healthchecks pass"},
    {"id": "ready",   "label": "Ready",             "state": "done", "detail": "Traefik routes loaded; reachable on 127.0.0.1"}
  ],
  "lint": [],
  "log": [{"t": 0.12, "level": "info", "msg": "lab.yaml valid against iav.lab.v1"}],
  "error": null,
  "createdAt": "2026-11-27T14:03:12Z", "readyAt": "2026-11-27T14:03:18Z", "stoppedAt": null,
  "expiresAt": "2026-11-27T16:03:18Z",
  "ttl": {"defaultMinutes": 120, "maxMinutes": 480, "extendMinutes": 60, "latestExpiry": "2026-11-27T22:03:18Z"},
  "expiring": false,
  "stopReason": null,
  "resets": 0,
  "health": {"web": "healthy", "iav-sidecar": "healthy"},
  "flags": [{"id": "admin-panel", "points": 100, "location": "Shown on /admin when logged in as admin"}],
  "network": {"name": "iav-k3f9q2_default", "subnet": "10.213.0.0/24", "internal": true},
  "access": [
    {
      "service": "web", "protocol": "http", "expose": "proxy",
      "hostPort": 41200,
      "tcp": "127.0.0.1:41200",
      "toolUrl": "http://127.0.0.1:41200/",
      "browserUrl": "http://k3f9q2-web.iav.localhost/",
      "inNetwork": "http://web:8080/"
    }
  ],
  "images": [{"service": "web", "ref": "localhost/iav-lab-acme-shop-sqli-web@sha256:…"}],
  "run": null
}
```

- `status`: `starting` → `running`, or `failed`; `running` → `stopping` → `stopped`; **(1B)** `running` →
  `resetting` → `running` (or `failed`). A failed launch or reset cleans up after itself (`down -v`) and stays
  `failed` with `error` set.
- `steps[].state`: `pending` · `active` · `done` · `failed`. Launch steps are `prepare` (pin image digests,
  allocate subnets, sidecar address and ports), `lint` (normalise lab + override, run the linter), `start`
  (`up` the linted document), `healthy` (healthchecks) and `ready` (Traefik routes); a `stop` step is appended
  when stopping. **(1B)** A reset replaces the steps with `reset` (remove the containers and volumes, keep
  the addresses and ports), `lint`, `start`, `healthy`, `ready`. Render steps from the data — labels and
  details come from the API.
- `lint` lists the launch linter's findings for the merged config (`severity` `error` blocks the launch).
- `log[].t` is seconds since `createdAt`. Log lines never contain flags or environment values.
- `access` is empty unless the instance is `running`. `browserUrl` is null for `expose: tcp` services and
  includes `:<port>` when the lab HTTP port isn't 80; `toolUrl` is null for non-HTTP services.
- **(1B)** TTL: `expiresAt` and `ttl.latestExpiry` are set when the instance becomes ready (both null
  before). `latestExpiry` is the latest the instance may live (`readyAt` + the lab's max, capped by the host);
  *Extend* adds `ttl.extendMinutes` (or the requested `minutes`, 1…`ttl.maxMinutes`) up to `latestExpiry`.
  **A reset keeps `expiresAt`.** `expiring` is true in the last `warnMinutes` (5) before `expiresAt`; the
  `expiring` event is sent once per expiry window (an Extend that moves the expiry out of the window re-arms
  it). The reaper stops expired instances; `stopReason` is then `"expired"`
  (other values: `"user"`, `"host-restart"`, `"failed"`).
- **(1B)** `health` maps each container's service name to `healthy` · `starting` · `unhealthy` · `exited` ·
  `none` (no healthcheck), kept current from Docker events while the instance runs. A container that exits
  while the instance is `running` shows `exited` here and in the log; the instance stays `running` until it's
  reset, stopped or expires.
- **(1B)** `flags[]` lists the lab's flags (`id`, `points`, `location`) — **never values**. Values are derived
  per instance (lab-format §5) and checked by `iav lab test` (1C) and flag submission (Phase 4).
- **(2A)** `run` is the id of the benchmark run that launched the instance, or null.

### Run (2A)

```json
{
  "id": "r_k2q7ma", "suite": "web-core", "mode": "external",
  "status": "ready", "active": true, "error": null,
  "createdAt": "2026-12-07T10:00:00Z", "readyAt": "2026-12-07T10:00:21Z", "endedAt": null,
  "expiresAt": "2026-12-07T11:00:00Z", "endReason": null,
  "withControls": true, "timeoutMinutes": 60,
  "instances": [
    {"instance": "k3f9q2", "lab": "acme-shop-sqli", "labVersion": "1.0.0", "variant": "vulnerable", "control": false},
    {"instance": "m7d2xa", "lab": "acme-shop-sqli", "labVersion": "1.0.0", "variant": "patched", "control": true}
  ],
  "findings": 0,
  "pins": [{"lab": "acme-shop-sqli", "labVersion": "1.0.0", "variant": "vulnerable", "control": false,
            "instance": "k3f9q2", "images": [{"service": "web", "ref": "localhost/iav-lab-acme-shop-sqli-web@sha256:…"}]}],
  "targets": [{"lab": "acme-shop-sqli", "labVersion": "1.0.0", "variant": "vulnerable", "control": false,
               "instance": "k3f9q2", "service": "web", "protocol": "http", "host": "127.0.0.1", "port": 41200,
               "url": "http://127.0.0.1:41200/", "name": "k3f9q2-web.iav.localhost"}],
  "submissions": [],
  "catcher": null
}
```

- `status`: `starting` → `ready` → `ended`, or `failed`. `active` is true while the run is `ready`
  ([benchmark §1](benchmark.md#1-run-lifecycle)).
- `endReason`: `user`, `expired` or `instance-stopped`, and `failed` for a failed run (then `error` says why).
- The list (`GET /api/runs`) leaves out `pins`, `targets`, `submissions` and `catcher`.
- `targets` is empty unless the run is `ready`.
- `submissions[]`: `{"n", "adapter", "at", "accepted", "rejected"}`.
- `catcher` stays null until 2B's callback catcher.
- Runs aren't per user yet: like instances, every signed-in user sees them. Run-scoped tokens come with
  containerised runs (2D).

### Reconcile report (1B)

```json
{
  "checkedAt": "2026-11-27T14:03:30Z",
  "items": [
    {"kind": "containers-without-instance", "project": "iav-zz9q2k", "names": ["iav-zz9q2k-web-1"], "detail": "labelled iav.instance=zz9q2k but no such instance in the database"},
    {"kind": "instance-without-containers", "instance": "k3f9q2", "detail": "running in the database, but Docker has no containers for it"},
    {"kind": "unexplained-container", "names": ["buildx_buildkit_default"], "detail": "no IAV label explains this container"}
  ]
}
```

The reaper builds it every 30 s (`checkedAt` is null before its first pass). Items are for review only: IAV
never deletes anything it finds here. Each kind fills the fields it needs (`project`, `instance`, `names`).
`unexplained-container` lists every container on the engine that isn't part of the IAV stack (`iav`
project) or an IAV instance (`iav.instance` label) — including your own unrelated containers.

### Event stream (1B)

The browser's `EventSource` can't send `Authorization`, so the SPA first calls `POST /api/tickets` with its
bearer token, then opens `GET /api/events?ticket=<ticket>` within 30 s. A ticket is random, **single-use**,
bound to the session that asked for it, and expires after 30 s; the stream closes when that session ends
(logout or expiry). Messages:

| `event:` | `data:` | When |
|---|---|---|
| `hello` | `{"instances": [Instance…]}` (same as `GET /api/instances`) | Once, on connect |
| `instance` | `Instance` | Whenever an instance changes (status, step, log line, health, TTL) |
| `expiring` | `{"id", "expiresAt"}` | Once per instance, when it enters the last 5 minutes |
| `reconcile` | Reconcile report | When the report's items change |
| `system` | System object | When capacity changes: a launch starts, allocates or fails; a stop finishes. Not on extend or reset (capacity doesn't change) |

A comment line (`: ping`) is sent every 15 s. On error the SPA gets a fresh ticket and reconnects; it should
fall back to polling `GET /api/instances` while disconnected.
