# Architecture

Status: **Phase 0 decided (2026-11-27), spike-checked.** Network and orchestration claims below cite spike
evidence IDs from [environment.md](environment.md) §3 (run 1: a-*, b-*, c-*, d-*; follow-up: v-*, g-*, m-*),
measured on Docker Desktop 4.100.1 / Engine 29.9.3 / Compose v5.7.1 on 2026-11-27. Rows marked *Design* weren't
spike-tested. Cameron's decisions (D0-1…D0-15) are in the [roadmap](roadmap.md) decision log.

## 1. Recommendation in one paragraph

Keep the spec's architecture with five refinements: (1) Traefik learns routes from **files the API writes**
(file provider), so the API stays the only Docker-socket client; (2) the **control plane is served from
`http://127.0.0.1:<IAV_UI_PORT>`** (default 8470, never 80), not `iav.localhost`, with **no cookie auth** — a
per-origin bearer token — because lab ports on `127.0.0.1` share its host and cookies ignore ports (D0-4, §9);
(3) **every service also gets a `127.0.0.1:<port>`**, HTTP included, because Windows' resolver doesn't resolve
`*.localhost` for non-browser tools (spike e); (4) **the edge network is `internal` and Traefik publishes every
host port** — UI, lab HTTP and the TCP range through TCP routers — with its entrypoints bound to its `iav-front`
address only, so sidecars have no egress, no host route and can't connect to Traefik (spike v; the first idea,
an edge network without NAT, was **disproved** by b-8); (5) an **HAProxy-based sidecar** that publishes
nothing, binds its listeners to its own edge address, accepts connections only from Traefik's static edge
address, and runs with `cap_drop: ALL` and a read-only root so it can't pose as Traefik (D0-3). Stack:
FastAPI/Python 3.12 + React/TS, as specified. Orchestration: Compose CLI with a generated override, run from
inside the API container through the socket proxy — **confirmed** (d-0…d-4, d-9, m-1, m-8), with a measured
grant set and **no buildx** in the API image (d-5, g-0b). Lab images are **prebuilt**, never built by the API
(§5.2).

## 2. Stack

| Layer | Choice | Verdict |
|---|---|---|
| API | Python 3.12, FastAPI, Pydantic, SQLAlchemy + Alembic, SQLite (WAL) | **Confirm.** Matches Kanine and the solvers; Pydantic models double as the lab-manifest and API schemas; SQLite is enough for one host. Run the reaper, events and stats workers as asyncio tasks **in the API process** in Phase 1 (one writer, no SQLite locking games); split out only if needed |
| Docker access | `docker compose` CLI (subprocess) + Docker SDK for Python (events, stats, logs, exec) | **Confirm** (§3) |
| Web | React + TypeScript + Vite, Radix primitives, TanStack Query, xterm.js; SSE for status, WebSocket for the terminal | **Confirm.** Built SPA served by the API as static files (no Node at runtime). Decided at the 1A review: the wireframe CSS instead of Tailwind/shadcn, but no hand-rolled interactive components — Radix for dialogs, menus, tabs, popovers and the command palette; TanStack Query for server state. Routing stays a small hash router |
| CLI | `iav` with Typer, talking to the same HTTP API with a token | **Confirm** |
| Tests | pytest, Vitest, Playwright (+ axe for WCAG AA) | **Confirm** |

**Go instead?** Go would give a single static binary and `compose-go` for in-process normalisation, and
Docker itself is written in it. But the normalised JSON from `docker compose config` gives the linter the same
canonical input without reimplementing Compose; the solvers, Kanine and the attack-box tooling are Python; and
the hard parts here (isolation, linting, matching) aren't CPU-bound. Not worth splitting the codebase's
language. **Recommendation: Python.**

## 3. Orchestration

**Compose CLI with a generated override** (spec) — **confirmed by spike d**: `compose config`, `up -d --wait`,
`exec` and `down -v --remove-orphans` all work from a container whose only Docker access is
`DOCKER_HOST=tcp://<socket-proxy>:2375` (d-1…d-4, d-9).

- Labs are ordinary Compose files, so authors and external packs need nothing special.
- `docker compose config --format json` over lab + variant + override gives one **normalised** document;
  linting that (not the raw YAML) closes the gap between what was reviewed and what runs.
- `up -d --wait` uses healthchecks for readiness (the Launch progress screen's *healthy* step);
  `down -v --remove-orphans` is a complete teardown; project labels make reconciliation simple.
- The API container carries pinned `docker` CLI + **compose plugin only — no buildx**. Spike d-5/g-0b: the
  stock `docker:cli` image's default builder is buildx's `docker-container` driver, and a plain `docker build`
  through the proxy made it create and start a **privileged** BuildKit container, despite `BUILD=0`. Without
  buildx, compose can't build at all (and L-N12 rejects `build:` at launch anyway). A CI check asserts the API
  image has no buildx plugin.
- Compose runs with a scrubbed environment (`PATH`, `DOCKER_HOST`, generated `IAV_*` only).
- Consequence of running against a *remote* engine: host-path features (bind mounts, file-based configs and
  secrets, `build:` contexts) don't work — which matches the linter's rules anyway. **All lab content is baked
  into images.**

**Docker SDK only** (the alternative) would mean reimplementing Compose's merge rules, dependency/health
ordering and network/volume lifecycle — weeks of work for no safety gain, since the linter would need its own
normaliser. Rejected. The SDK is still used for events, stats, logs and exec, which Compose doesn't expose well.

**Socket-proxy grants (measured, spike d-min and m-1…m-8):**

| Grant | Needed by | Evidence |
|---|---|---|
| `CONTAINERS`, `NETWORKS`, `VOLUMES`, `IMAGES`, `POST` | `docker compose` config/up/ps/down | m-1, m-8 pass with only these; d-min: `VOLUMES=0` → 403 on up, `IMAGES=0` → "unable to get image … 403" |
| `PING`, `VERSION` | client handshake | On by default in the proxy image |
| `EXEC` | terminal (attack box), `docker exec` | m-4: denied with `EXEC=0` |
| `EVENTS` | live status (SSE) | m-6: denied with `EVENTS=0` |
| `INFO` | Settings → Host (CPUs, memory, runtimes), capacity guard | m-5: proxy returns 403 with `INFO=0` |
| ~~`ALLOW_START`, `ALLOW_STOP`, `ALLOW_RESTARTS`~~ | — | Only *add* access; redundant once `CONTAINERS`+`POST` are granted (m-7: restart works with `ALLOW_RESTARTS=0`). Set to 0 |
| everything else (`BUILD`, `COMMIT`, `AUTH`, `DISTRIBUTION`, `PLUGINS`, `SYSTEM`, `SWARM`, `SECRETS`, `CONFIGS`, `SERVICES`, `NODES`, `TASKS`, `SESSION`, `GRPC`) | — | 0. Raw-API 403 confirmed for `/build`, `/session`, `/grpc` (g-1…g-3), `system df`, `plugin ls` (d-6, d-7) |

These grants still let the API create *any* container — privileged, host-root mount — (d-8): the proxy filters
URL paths, not request bodies. The linter on normalised output is the gate for bugs; a body-inspecting policy
proxy (security-model T-2.4, decision D0-15) is the gate for an API compromise. Deny tests in CI send raw HTTP
and assert **403**, not CLI exit codes: d-5 "passed" for the wrong reason and `docker info` exits 0 on a 403
(m-5).

## 4. Access

```
Browser  ──► http://127.0.0.1:8470                 (UI; IAV_UI_PORT, never 80)
         ──► http://<inst>-<svc>.iav.localhost     (lab HTTP; IAV_LABS_HTTP_PORT, default 80)
Host tools ► 127.0.0.1:41200-41299                 (one port per exposed service, HTTP included)
                    │   all published by iav-edge only, all bound to 127.0.0.1
┌──────────── iav-front (bridge, Traefik only) ────────────┐
│ iav-edge (Traefik, file provider)   entrypoints listen on │
│   its iav-front address only                              │
└───────────────────────────────────────────────────────────┘
   │ Traefik dials out:                  │
   │ TCP/HTTP routers                    │ UI router (Host 127.0.0.1 / localhost)
   ▼                                     ▼
┌──── iav-edge (internal) ────┐   iav-app (internal) ──► iav-api (FastAPI + SPA, workers, compose CLI)
│ sidecar <A>   sidecar <B> … │                                │
│ listen on own edge IP,      │                          iav-ctl (internal)
│ accept only Traefik's IP    │                                ▼
└──────┬──────────────┬───────┘                          iav-socket-proxy ─► Docker Engine
 [iav-<A>_default]  [iav-<B>_default]   (internal, explicit /24 each from IAV_SUBNET_POOL)
  lab containers     lab containers + attack box
```

| Element | Design | Evidence |
|---|---|---|
| Internal-only networks | Labs sit only on `internal` networks: no egress by IP or DNS, no route to Docker Desktop's HTTP proxy or to the host; Docker doesn't bind ports published from them. **`internal` alone isn't enough** (push review F4): the host still takes the gateway address on an internal bridge, and a lab reaches any host service listening on all addresses through it. So every internal IAV network also sets `gateway_mode_ipv4: isolated` (no host address, no gateway; Docker Engine 28+) and every IAV network sets `enable_ipv6: false` | **Spike a: PASS** (a-1…a-8), b-6, b-7, v-15. F4: found by CI on Linux, closed and tested with a host canary ([phase-1c-review.md](phase-1c-review.md#push-review-2026-11-29)) |
| Edge network | `iav-edge` is **`internal: true`**. Sidecars on it have no egress, no DNS, no host route and no route to `iav-front` | **Spike v: PASS** (v-6…v-9, v-12, v-13). The original "edge without NAT" leaked: sidecar → `1.1.1.1`, Desktop proxy, host (b-8, c-i5, c-i6) |
| Host ports | Traefik is the only container on a non-internal network and publishes **all** host ports: the UI port, the lab HTTP port and `127.0.0.1:41200-41299` (one TCP entrypoint per port, TCP router ``HostSNI(`*`)`` → `<inst>.sidecar:<port>`). The API allocates a port per exposed service and writes the router into the instance's route file | **Spike v: PASS** (v-1, v-2, v-5; Chrome on `127.0.0.1:49213`). Range = 100 static entrypoints, defined at Traefik start |
| Traefik entrypoints | Bound to Traefik's **`iav-front` address** (static IP from a configurable subnet), so nothing on `iav-edge` can connect to Traefik — no forged-`Host` routing from a sidecar, no path to the API. One exception (slice 1A): Traefik's **read-only API** (`api.insecure`, no dashboard) on its `iav-app` address, port 8081, which only `iav-api` shares and nothing publishes; the API reads it to confirm an instance's routers are loaded before reporting *Ready* (the file provider reloads asynchronously — a launch reported ready ~1 s before Traefik served it) | **Spike v: PASS** (v-10, v-11); first design: c-i1, c-i4 reachable. 1A: port 8081 refused from the host, reachable from `iav-api` |
| Sidecar | One per instance, on the instance's lab networks + `iav-edge` (alias `<inst>.sidecar`). Listens on one port per exposed service; publishes **nothing** | **Spike b + v: PASS** (b-1…b-4, v-0…v-4, v-19) |
| Sidecar ↔ sidecar | Still reachable at L3 on the shared edge network (v-14). Closed in the sidecar (D0-3): HAProxy listeners bind to the sidecar's **own edge address** only and accept connections only from Traefik's static edge address (`tcp-request connection reject unless { src <traefik> }`); `cap_drop: ALL` (no `NET_ADMIN`/`NET_RAW`, so no extra address and no raw packets) and a read-only root keep a compromised sidecar from posing as Traefik | *Design*; isolation test in slice 1C. Phase 5 option: one edge network per instance |
| Traefik | On `iav-front` + `iav-app` + `iav-edge` only, **never** an instance network; routes from per-instance files the API writes into a shared volume (`providers.file.directory`, `watch: true`); no Docker provider, no socket | Spike b/v use exactly this; c-4, c-5, v-16, v-17 |
| Control-plane origin | UI on `http://127.0.0.1:<IAV_UI_PORT>` (+ `localhost`), default 8470; labs on `*.iav.localhost` (different site) and on `127.0.0.1:<port>` (**same site**, different origin). The UI therefore uses no cookies (§9) | Design; D0-4 |
| Name resolution | `*.iav.localhost` → loopback in Chrome and `curl.exe`; **not** via the Windows resolver (PowerShell, .NET, Python) | **Spike e** |
| Bind address | Every listener on the Windows host is `127.0.0.1` | b-5, v-5 (`Get-NetTCPConnection`) |
| Ports | UI `IAV_UI_PORT` (default 8470); lab HTTP `IAV_LABS_HTTP_PORT` (default 80, free on this machine; a `:<port>` suffix in URLs if moved); TCP `IAV_PORT_FIRST`–`IAV_PORT_LAST` (default 41200–41299: below Windows' dynamic range 49152–65535, where Hyper-V reserves blocks at boot, and clear of every excluded block on the workstation; D1-2). `iav up` refuses to start and names the range when a port is excluded or already in use | Checked 2026-11-26/27 (environment.md §6); D1-2 decided at the 1A review |
| Sidecar implementation | HAProxy (alpine, non-root, read-only, `cap_drop: ALL`): TCP mode per listener now, HTTP mode with request logging for the Traffic tab later. Config generated at start from env into a tmpfs. The spike uses socat for brevity | Design |
| Cross-instance isolation | Lab A can't reach lab B, B's sidecar, Traefik, the API, the gateway, `host.docker.internal` (by name or IP) or Docker Desktop's HTTP proxy | **Spike c: PASS** (c-1…c-14, c-dns-*), v-16…v-18 |

## 5. Containers and volumes (Phase 1)

| Container | Networks | Notes |
|---|---|---|
| `iav-edge` | `iav-front`, `iav-app`, `iav-edge` (static address on each) | Traefik pinned by digest; publishes the UI port, the lab HTTP port and the TCP range, all on `127.0.0.1`; entrypoints on its `iav-front` address; `cap_drop: ALL`; read-only. **The only container on a non-internal network and the only one that publishes** (CLAUDE.md invariant) |
| `iav-api` | `iav-app`, `iav-ctl` (both internal) | FastAPI + SPA + workers + pinned docker CLI and compose plugin (**no buildx**, CLAUDE.md invariant); volumes `iav-data` (SQLite, secrets 0600) and `iav-routes` (writes Traefik files); overrides and normalised configs on a tmpfs. No published port, **no egress** |
| `iav-socket-proxy` | `iav-ctl` (internal) | Only container with `/var/run/docker.sock` (read-only); grants per §3, added feature by feature (1A: the compose set; **`EVENTS` added in 1B** for live status; `EXEC` with the terminal in Phase 3; `INFO` with Settings → Host) |
| per instance | `iav-<id>_*` (internal) + sidecar on `iav-edge` (internal) | Created by the API through the proxy; no published ports (L-N08) |

The Phase 0 option is now the design: `iav-front` carries Traefik alone, so the API has no egress (image
pulls happen in the engine, not the API). Traefik reaches the API over `iav-app`, an internal network like
`iav-edge` (same mechanism as spike v).

### 5.1 Addressing (decided 2026-11-27)

Docker's default address pools allow **29** user networks on this machine (environment.md §6: 14 × `/16` in
172.18–31 and 15 × `/20` in 192.168/16), which would cap concurrent instances, and the 192.168 pool overlaps
this machine's Wi-Fi LAN (`<wifi-lan-subnet>`). So **no IAV network uses the default pools**:

| Range | Setting (default) | Use |
|---|---|---|
| Control | `IAV_SUBNET_CONTROL` (`10.212.0.0/16`) | `iav-front` `.0.0/24`, `iav-app` `.1.0/24`, `iav-ctl` `.2.0/24`, `iav-edge` `.4.0/22` (Traefik `.4.2`; sidecars from `.4.16`, ~1000 addresses) |
| Instances | `IAV_SUBNET_POOL` (`10.213.0.0/16`) | One `/24` per lab network (`IAV_SUBNET_PREFIX`, default 24 → 256 networks), set in the override's `ipam` |

The API allocates instance subnets and sidecar addresses, skips any subnet an existing Docker network uses, and
releases them on stop. 1B adds: the capacity guard counts free subnets and edge addresses; the control and
instance ranges are checked against host and VPN routes (`Get-NetRoute` / `ip route`) before the stack starts.
An explicit subnet still works when the default pools are exhausted (verified, §6).

Every IAV network is IPv4-only (`enable_ipv6: false`), and the internal ones (`iav-app`, `iav-ctl`, `iav-edge`,
every lab network) set `com.docker.network.bridge.gateway_mode_ipv4: isolated`: the host takes no address on
them, so `.1` is an ordinary address and containers there have no gateway (push review F4). That needs Docker
Engine 28 or later, which `iav up` and `iav doctor` check. `iav up` recreates stack networks created before
this setting (it refuses while lab instances still use them).

### 5.2 Images (decided 2026-11-27)

The API can't build (no buildx, L-N12), so **labs ship as prebuilt images pinned by digest**. Until Cameron
approves publishing to a registry, images are built locally: `iav labs build` (host CLI, the local Docker)
for lab images and `iav up` for the control plane; CI builds both from slice 1C without pushing. Local names use
the `localhost/` prefix so an accidental pull can never fetch a squatted Docker Hub name (roadmap D1-3). At
launch the API resolves each lab image to its local digest, writes `image@sha256:…` into the override, runs
with `--pull never`, and records the digests on the instance. When publishing is approved, `iav lab pin`
writes registry digests into each lab's `compose.yaml` and release mode requires them (L-N12).

## 6. Lifecycle

As in the spec: reaper every 30 s (TTL expiry with a 5-minute warning; reconcile `iav.*` labels against the
DB; orphans shown for review), capacity guard (max instances, per-user quota, free memory ≥ requirement +
headroom), pre-pulled starter pack with cached/size badges. Additions: `restart: "no"` on all lab containers
(the reaper owns lifecycle, so a Docker Desktop restart leaves instances "stopped (host restart)" rather
than half-alive), and a startup self-check that lists actual listening addresses (security-model T-5.1).
The reconciler also flags containers that **no** IAV label explains (e.g. a `buildx_buildkit_*` builder like
the one spike d-5 left behind) — shown for review, never deleted silently.

**As built in slice 1B** (`api/iav_api/instances.py`):

| Part | Behaviour |
|---|---|
| TTL | Set when an instance becomes ready: the requested minutes (default the lab's `ttl.default`, at least 15), never past `readyAt` + the lab's `ttl.max`, which `IAV_TTL_MAX` (8 h) caps. *Extend* adds `IAV_TTL_EXTEND` (1 h) up to that limit; *Reset* keeps the expiry |
| Reset | `down -v`, then the launch pipeline again from linting with the **same** subnets, sidecar address, ports and flags (flags derive from the instance id); refused if the lab's services or networks changed since launch |
| Reaper | A thread in the API process, every `IAV_REAPER_INTERVAL` (30 s): warns once 5 minutes ahead (`expiring` event, log line), stops expired instances (`stopReason: expired`), refreshes per-service health from `docker ps`, and rebuilds the reconcile report |
| Live status | A second thread runs `docker events` filtered to `label=iav.instance` (socket-proxy grant `EVENTS`) and updates per-service health within a second of a `die` or `health_status` event; the API publishes every instance change to SSE subscribers (`docs/api.md`) |
| Reconcile report | Containers labelled with an instance that's unknown, stopped or failed; running instances without containers; instance-labelled networks left behind; containers no IAV label explains. Read-only: nothing is ever deleted |
| Capacity guard | Before a launch: instances below `IAV_MAX_INSTANCES`; free `/24`s in the pool for the lab's networks; a free sidecar address on `iav-edge`; free ports; `MemAvailable` ≥ the lab's memory limits + every tmpfs it will get (IAV's `/tmp`, tmpfs over image `VOLUME`s, the lab's own, the sidecar's; D1-10 — conservative, since tmpfs pages also count against each container's limit) + `IAV_MEM_HEADROOM_MIB`. Memory comes from `/proc/meminfo` inside `iav-api`, which isn't namespaced, so it's the Docker VM's (Docker Desktop) or the host's view — no `INFO` grant needed |

## 7. Isolation runtime

`runsc` (gVisor) isn't available on Docker Desktop (`docker info` runtimes: `io.containerd.runc.v2`, `nvidia`,
`runc`); the Settings → Host screen shows the runtimes `docker info` reports, and the override sets
`runtime: runsc` only when an admin enables it on a host that has it (Phase 5).

## 8. Where this disagrees with the spec

| Topic | Spec | Here | Why |
|---|---|---|---|
| Control-plane URL and auth | Implied `iav.localhost` (lab URLs `*.iav.localhost`); session cookies | `http://127.0.0.1:8470` (configurable, never 80); bearer token, no cookies | Same-site with labs otherwise (T-1.3), and lab ports on `127.0.0.1` would receive any cookie (D0-4, decided) |
| TCP ports | Only for `expose: tcp` services | For every service, HTTP included | Windows resolver can't resolve `*.localhost` for host tools (spike e) (D0-3) |
| Who publishes TCP ports | "the sidecar publishes `127.0.0.1:<port>`" | **Traefik** publishes every host port; sidecars publish nothing; `iav-edge` is `internal` | A sidecar that publishes needs a non-internal network, and on Docker Desktop that network has egress even without NAT (b-8, c-i5, c-i6); v2 removes it (v-6…v-13) (D0-3) |
| Traefik's networks | "attached to `iav-edge` only" (but routes to `iav-api`) | `iav-front` + `iav-edge`, entrypoints on the front address | Traefik must reach the API; binding to the front address keeps sidecars from reaching Traefik at all (v-10, v-11) |
| Traefik discovery | Not specified | File provider written by the API | Keeps "the API is the only socket client" literally true |
| Socket-proxy sections | "the API sections the spec lists" | Measured list in §3; `ALLOW_*` off; no buildx in the API image | The spec doesn't list them; d-5/g-0b showed buildx bypasses `BUILD=0` |
| Egress labs | Launch option "egress (off by default)" | Option hidden until Phase 5's allowlisting proxy | Plain bridge egress also reaches the LAN (T-5.5) (D0-11) |
| Phase order | 2 before 3 | 3 before 2 if IAV becomes the accuracy lab | Tooling's Phase 2 would otherwise build a duplicate scorer (D0-8) |
| Lab format | Draft | Extended (lab-format.md §12) | Variants, flag injection, CVE/rule keys, tolerate/allow |
| Policy proxy | Phase 5 | Phase 2, and no lab definition from outside the repo before it passes its tests | Spike d-5/d-8 (D0-15, decided) |

## 9. Authentication and browser isolation (D0-4, decided 2026-11-27)

Lab services on `127.0.0.1:<port>` share the UI's host. Cookies ignore ports, so any session cookie would be
sent to every lab, and `SameSite` doesn't help because they're the same site. Therefore:

| Concern | Design |
|---|---|
| Session | Random 256-bit token, stored hashed (SHA-256) server-side with idle and absolute expiry. The SPA keeps it in `sessionStorage` (per origin, so `127.0.0.1:<lab port>` can't read it) and sends `Authorization: Bearer`. **No cookies at all**, so there's nothing for a lab page or a cross-site request to ride on |
| First run | No default password: a one-time setup code is written to the API's volume (0600) and shown by `iav setup-code`; it is never logged (CLAUDE.md: never log secrets). Setting the password consumes it |
| Passwords | scrypt (stdlib `hashlib.scrypt`, n=2¹⁵, r=8, p=1), constant-time compare, login rate limit with backoff |
| Streams | The terminal WebSocket (Phase 3) and the SSE stream (1B) can't carry an `Authorization` header from the browser, so the SPA first `POST`s for a **ticket**: random, single-use, bound to the session and one resource, valid 30 s; the stream URL carries it and the server deletes it on use |
| Requests | `Host` allowlist (`127.0.0.1:<port>`, `localhost:<port>`; defeats DNS rebinding) on every request, in Traefik's UI router and again in the API; `Origin` must match on every state change; no CORS headers |
| Logs (1B) | The event-stream URL carries its ticket, so `/api/events` has its own Traefik router with `observability.accessLogs: false`, and the API's access log strips query strings (`/api/events?…`). Flags never reach a log: they're derived in memory, written only to the private override and normalised files (tmpfs, 0600, deleted right after `config` / `up`) |
| Headers | CSP (`default-src 'self'`, `frame-ancestors 'none'`), `Cross-Origin-Opener-Policy: same-origin`, `Cross-Origin-Resource-Policy: same-origin`, `Origin-Agent-Cluster: ?1` (asks for an origin-keyed process, since lab ports are same-site), `Referrer-Policy: no-referrer`, `nosniff` |
| UX cost | `sessionStorage` is per tab: a new tab asks for the password again. Accepted for Phase 1; revisit with the UX answers (D0-13) |
| Dev server (D1-5) | For fast UI work, a Vite dev server on a loopback port proxies `/api` to the stack. Its pages have their own origin, so the API accepts that origin only when it's listed in **`IAV_DEV_ORIGINS`**: off by default, loopback `http://` origins only, never set in the shipped image or the compose defaults (only `iav.local.env` or the shell sets it). While it's on, `/api/system` reports it, every UI page shows a warning banner, the API logs a warning at start and `iav up` prints one. It widens only the `Origin` check — the `Host` allowlist, bearer tokens and no-cookie rules are unchanged |

A separate loopback IP for lab ports (D0-4's option) wasn't spiked: with no cookies it adds little, and macOS
has only `127.0.0.1` without a manual alias (roadmap D1-4).
