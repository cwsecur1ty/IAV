# HTTP API (Phase 1, slice 1A)

The SPA and the `iav` CLI talk to the API under `/api`. Everything is JSON. This page is the contract for
slice 1A; later slices add endpoints (TTL, reset, SSE tickets, flags) and list them here.

## Conventions

- **Auth:** every endpoint except `GET /api/health`, `GET /api/setup`, `POST /api/setup` and `POST /api/login`
  needs `Authorization: Bearer <token>`. There are **no cookies** (D0-4, architecture §9). A `401` means the
  token is missing, expired or revoked: the SPA forgets it and shows *Sign in*.
- **Token storage (SPA):** `sessionStorage["iav.token"]`, per tab. Never `localStorage`, never a cookie.
- **State changes** (`POST`, `DELETE`) must send `Content-Type: application/json`; the API rejects them unless
  the `Origin` header is the UI's own origin (`http://127.0.0.1:<port>` or `http://localhost:<port>`).
- **Host allowlist:** requests whose `Host` isn't `127.0.0.1:<ui port>` or `localhost:<ui port>` get `421`.
- **Errors:** `{"detail": "<human-readable message>"}` with a 4xx/5xx status. `429` adds `"retryAfter"` (s).
- **Times:** ISO 8601 UTC strings (`2026-11-27T14:03:12Z`).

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
| `GET /api/instances` | ✓ | — | `[Instance]`, newest first |
| `POST /api/instances` | ✓ | `{"lab": "acme-shop-sqli", "variant": "vulnerable"}` | `202 Instance` (status `starting`) · `404` lab · `409` lab not launchable (`detail` says why, e.g. image not built) |
| `GET /api/instances/{id}` | ✓ | — | `Instance` |
| `POST /api/instances/{id}/stop` | ✓ | `{}` | `202 Instance` (status `stopping`) |

### System

```json
{
  "version": "0.1.0-dev",
  "bind": "127.0.0.1",
  "uiPort": 8470,
  "labsHttpPort": 80,
  "labDomain": "iav.localhost",
  "portRange": [49200, 49299],
  "portsInUse": 1,
  "subnetPool": "10.213.0.0/16",
  "instances": {"active": 1},
  "docker": {"reachable": true, "serverVersion": "29.9.3"}
}
```

### Lab

Summary fields (list): `id`, `name`, `summary`, `version`, `category`, `difficulty`, `estMinutes`, `tags[]`,
`cwe[]` (from `expected[]`, e.g. `"CWE-89"`), `owasp[]`, `services[]` (`{name, port, protocol, expose,
description}`), `resources` (`{cpus, memory, pids}`), `variants[]` (`{id, label, default?, control?}`),
`flags[]` (`{id, points}` — never values), `benchmarkReady`, `source` (`{type, licence}`), `launchable`
(bool) and `notLaunchableReason` (string or null; e.g. "image localhost/… not built — run `.\iav.ps1 labs
build acme-shop-sqli`").

Detail adds: `briefing` (Markdown), `objectives[]` (`{id, text, flag}`), `hints[]` (`{cost}` only — texts stay
hidden until the hints feature), `ttl` (`{default, max}`), `images[]` (`{service, ref, digest}`; `digest` is
null when the image isn't built).

### Instance

```json
{
  "id": "k3f9q2",
  "lab": "acme-shop-sqli", "labName": "Acme Shop: login bypass", "labVersion": "1.0.0",
  "category": "web", "variant": "vulnerable",
  "status": "starting",
  "steps": [
    {"id": "prepare", "label": "Prepare",           "state": "done",    "detail": "1 image(s) pinned; default 10.213.0.0/24; sidecar 10.212.4.16; port 49200"},
    {"id": "lint",    "label": "Validate and lint", "state": "done",    "detail": "0 errors, 0 warning(s) on the normalised output"},
    {"id": "start",   "label": "Start",             "state": "active",  "detail": "docker compose up -d (the linted document)"},
    {"id": "healthy", "label": "Healthy",           "state": "pending", "detail": ""},
    {"id": "ready",   "label": "Ready",             "state": "pending", "detail": ""}
  ],
  "lint": [{"rule": "L-N18", "severity": "warn", "service": "web", "message": "runs as root"}],
  "log": [{"t": 0.12, "level": "info", "msg": "lab.yaml valid against iav.lab.v1"}],
  "error": null,
  "createdAt": "2026-11-27T14:03:12Z", "readyAt": null, "stoppedAt": null,
  "network": {"name": "iav-k3f9q2_default", "subnet": "10.213.0.0/24", "internal": true},
  "access": [
    {
      "service": "web", "protocol": "http", "expose": "proxy",
      "hostPort": 49200,
      "tcp": "127.0.0.1:49200",
      "toolUrl": "http://127.0.0.1:49200/",
      "browserUrl": "http://k3f9q2-web.iav.localhost/",
      "inNetwork": "http://web:8080/"
    }
  ],
  "images": [{"service": "web", "ref": "localhost/iav-lab-acme-shop-sqli-web@sha256:…"}]
}
```

- `status`: `starting` → `running`, or `failed`; `running` → `stopping` → `stopped`. A failed launch cleans up
  after itself (`down -v`) and stays `failed` with `error` set.
- `steps[].state`: `pending` · `active` · `done` · `failed`. Launch steps are `prepare` (pin image digests,
  allocate subnets, sidecar address and ports), `lint` (normalise lab + override, run the linter), `start`
  (`up` the linted document), `healthy` (healthchecks) and `ready` (Traefik routes); a `stop` step is appended
  when stopping. Render them from the data — labels and details come from the API.
- `lint` lists the launch linter's findings for the merged config (`severity` `error` blocks the launch).
- `log[].t` is seconds since `createdAt`. Log lines never contain flags or environment values.
- `access` is empty until the instance is `running`. `browserUrl` is null for `expose: tcp` services and
  includes `:<port>` when the lab HTTP port isn't 80; `toolUrl` is null for non-HTTP services.
