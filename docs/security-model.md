# Security model (Phase 0 threat model)

Status: **Phase 0, updated with Cameron's gate decisions (2026-11-27)**; T-3.8 (push review F4, found by CI and
closed 2026-11-29) added. Phase 6 produces the final threat model. Spike evidence IDs (a-1, c-4, …) refer to [environment.md](environment.md) and
`spikes/networking/run-spike.ps1`.

## 1. Scope, assets, actors

**Deployment assumed for Phases 1–3:** one person's Windows 11 workstation, Docker Desktop (WSL2 backend),
everything bound to 127.0.0.1. Anything beyond that (LAN, several people) is "multi-user" (§3.6) and is only
supported in a dedicated VM.

| Asset | Why it matters |
|---|---|
| Docker engine (socket) | Root on the Docker host. On Docker Desktop the host is a VM that can reach the Windows user's files through Docker Desktop's file sharing |
| The workstation and its LAN | Labs are hostile by design; they must not reach either |
| Control plane: API, DB, secrets | Flag HMAC secret, session secret, users, audit log, ground truth |
| Integrity of scores | Benchmark results and training progress must be trustworthy |
| The user's browser session | Lab pages are attacker-controlled HTML rendered in the same browser |

| Actor | Capability |
|---|---|
| **Hostile lab** | Arbitrary code inside a lab container (expected: the user exploits it; or a malicious image) |
| **Hostile web page** | Any site the user visits can make the browser send requests to 127.0.0.1 / `*.localhost` |
| **Other local process / user** | Can connect to loopback ports. Seen during the spike: an unidentified local process requested a path on `127.0.0.1:80` within a minute of Traefik opening it (environment.md §3.3) |
| **Trainee** (multi-user) | Authenticated, low privilege, may try to cheat or interfere |
| **Upstream** | Image publishers, dependency maintainers, registries |

**Trust boundaries:** browser ↔ Traefik (`iav-front`, published on 127.0.0.1) · Traefik ↔ API (`iav-app`,
internal) · Traefik ↔ sidecars (`iav-edge`, internal) · sidecar ↔ lab network (per instance, internal) · API ↔
socket proxy (`iav-ctl`, internal) · socket proxy ↔ engine · engine VM ↔ Windows host.

## 2. Phase 1 blockers (summary)

| # | Blocker | Status |
|---|---|---|
| B1 | Spike checks a–d must pass on this machine before Phase 1 builds on internal networks + sidecars + Compose-via-proxy | **Cleared 2026-11-27**: a–d pass ([environment.md](environment.md) §3); Cameron accepted the v2 edge design (D0-3, with the sidecar hardening in T-4.4) and no buildx in the API image (D0-2); the policy proxy lands in Phase 2 (D0-15) |
| B2 | **Lab origins are same-site with the control plane** under the spec's naming (`iav.localhost` vs `<inst>-<svc>.iav.localhost`). Decide the URL scheme before Phase 1 (T-1.3) | **Cleared 2026-11-27** (D0-4): UI on `127.0.0.1:<IAV_UI_PORT>`, no cookie auth (T-1.3) |
| B3 | **Windows doesn't resolve `*.localhost` for non-browser tools** (spike e). Host-side tools and external-mode scanners need `127.0.0.1:port` for HTTP services too (T-5.6) | **Cleared 2026-11-27** (D0-3): every service gets a `127.0.0.1` port |

Not blockers but decided early: login + no-default-password bootstrap (Phase 1), labs with `egress: true`
disabled until Phase 5 (T-5.5, D0-11), no lab definition from outside the repo until the policy proxy passes
its tests (T-2.4, D0-15).

## 3. Threats

Each row: threat → mitigation → **phase** that delivers it → residual risk.

### 3.1 Control plane

| ID | Threat | Mitigation | Phase | Residual |
|---|---|---|---|---|
| T-1.1 | Anyone who can reach the UI/API drives Docker | Login required from Phase 1; 127.0.0.1 binding; API tokens scoped and revocable | 1 | Local processes running as the user can still reach the login page |
| T-1.2 | Default/weak admin credentials | No default password: a one-time setup code written to the API's volume (0600) on first start and shown by `iav setup-code` — **not** printed to the log (CLAUDE.md: never log secrets); scrypt hashes; login rate limit | 1 | Anyone who can run `docker` on the host can read the code first — and could drive Docker directly anyway |
| T-1.3 | **Lab pages attack the control plane through the browser.** With the control plane on `iav.localhost` and labs on `*.iav.localhost`, both have registrable domain `iav.localhost` (`localhost` acts as the TLD), so they are **same-site**. And with every service also on `127.0.0.1:<port>` (D0-3), a lab on `127.0.0.1:49213` shares the **host** of a UI on `127.0.0.1`: cookies ignore ports, so the browser would send an IAV session cookie to every lab, and `SameSite` can't help | **Decided (D0-4):** UI on `http://127.0.0.1:<IAV_UI_PORT>` (default 8470, never 80); **no cookies** — the session token lives in per-origin `sessionStorage` and goes in `Authorization: Bearer`, so a lab page can neither read it nor make the browser attach it; streams use single-use tickets (T-1.5); `Origin` check on every state change, no CORS, strict CSP, `frame-ancestors 'none'`, COOP/CORP same-origin and `Origin-Agent-Cluster: ?1` (architecture §9) | 1 (**1C test built**: `tests/integration/test_browser.py` — a page on a lab port reads no token, can't read API responses, can't launch, can't frame the UI; D1-4) | Labs remain same-site with *each other* and with the UI (a renderer-level Spectre attack between same-site pages is mitigated only by the headers above); acceptable while each user only sees their own labs |
| T-1.4 | Hostile web page → CSRF or DNS rebinding against `127.0.0.1` | No ambient credentials (no cookies), so a forged request carries no session; `Host` allowlist in Traefik's UI router and in the API (defeats rebinding against the login and setup endpoints); `Origin` checks; Chrome's Private Network Access preflights are a bonus, not relied on | 1 | Login brute force from a hostile page is bounded by the rate limit |
| T-1.5 | Cross-site WebSocket hijacking of the terminal, or a stolen stream URL | The browser can't set `Authorization` on WebSocket/EventSource, so the SPA exchanges its bearer token for a **ticket**: random, single-use, bound to the session and one resource, 30 s lifetime; `Origin` checked on upgrade; instance ownership (owner or admin) | 1B (SSE: **built** — tickets in memory, 30 s, single-use, bound to session and purpose; the stream closes when the session ends; tickets kept out of both access logs) / 3 (terminal) | — |
| T-1.6 | Injection into generated compose/CLI calls (launch options, lab IDs, TTL) | Pydantic enums/patterns for every option; override generated with a YAML serializer, never string templates; `subprocess` with argv lists, never a shell | 1 | Generator bugs are caught by linting the normalised output (lab-format §4) |
| T-1.7 | Secret theft (flag HMAC key, session key) | Generated at first run into the API's own volume (0600); never in lab env; compose runs with a scrubbed environment (T-3.4) | 1 | API compromise exposes them (but API compromise = T-2.1 anyway) |
| T-1.8 | Audit log tampering/disablement | Append-only table; there is no setting to turn it off; hash-chained entries in Phase 4 | 1 / 4 | An admin with DB file access can still rewrite history |
| T-1.9 | The dev-server origin (D1-5) is left on, or widened to a lab's origin | `IAV_DEV_ORIGINS` is off by default and never set in the shipped image or the compose defaults; the API accepts only loopback `http://` origins on ports outside the lab ranges and refuses to start otherwise; while it's on, the UI shows a banner on every page, the API logs a warning at start and `iav up` prints one. It only widens the `Origin` check — no CORS, no cookies, `Host` allowlist unchanged | 1B | A page served from the listed dev port could make state-changing calls *if* it also had a token — the token is still per-origin `sessionStorage` |

### 3.2 Docker socket

| ID | Threat | Mitigation | Phase | Residual |
|---|---|---|---|---|
| T-2.1 | **Anything that can create containers is root on the Docker host.** The socket proxy filters URL *paths*, not request *bodies*: `POST /containers/create` with `Privileged: true` and a `/:/host` bind passes (spike d-8). The stock Docker CLI even does it unprompted: with `BUILD=0`, `docker build` made buildx's default `docker-container` driver create and start a **privileged** BuildKit container on the default bridge (d-5, g-0b) | API is the only socket client; the proxy sits on an internal network only the API joins; every lab passes the linter before any create; the socket never reaches labs, the attack box, Traefik or the browser; Traefik uses the **file provider**, not the Docker provider; **the API image ships the docker CLI + compose plugin only, no buildx** (CI-checked); the reconciler flags containers no IAV label explains | 1 | **API compromise = Docker VM root = read/write access to Windows files Docker Desktop shares.** Accepted for a single-user workstation; anything more → dedicated VM (spec). Narrowed by T-2.4 |
| T-2.2 | Over-broad proxy grants | Measured minimum (architecture §3): `CONTAINERS`, `NETWORKS`, `VOLUMES`, `IMAGES`, `POST` for compose (m-1, m-8, d-min) + `EXEC`, `EVENTS`, `INFO` for the terminal, live status and host screen (m-4…m-6) + `PING`/`VERSION`; `ALLOW_START/STOP/RESTARTS` off (they only add access, m-7). CI deny tests send **raw HTTP and assert 403** for BUILD, SESSION, GRPC, SYSTEM, PLUGINS, SWARM, SECRETS… — not CLI exit codes, which misled twice (d-5, m-5) | 1 | — |
| T-2.3 | Path-matching bypass in the proxy | Pin the proxy image by digest; CI test with encoded/odd paths; watch upstream advisories | 1 | Proxy bugs |
| T-2.4 | Body-level abuse even through legitimate grants | **A policy proxy** in front of the socket proxy that re-applies the lab-format §4 N-rules to `/containers/create`, `/networks/create` and `/volumes/create` JSON (no privileged, no binds, caps allowlist, no host namespaces, `internal` networks, no published ports except on `iav-edge`) and rejects `Privileged: true` on `/containers/{id}/exec`. This makes the linter an enforced gate even if the API is compromised. **Decided (D0-15): Phase 2**, and until it is in place and tested **no lab definition may come from outside the repo** (no Lab Studio, pack import or uploads) — so until then every compose file the API can run was reviewed in git (CLAUDE.md hard rule) | 2 | Until then, T-2.1's residual stands, limited to repo-reviewed lab definitions |

### 3.3 Lab escape

| ID | Threat | Mitigation | Phase | Residual |
|---|---|---|---|---|
| T-3.1 | Breakout via privileged mode, capabilities, host namespaces, devices, mounts | Linter L-N01…N06 (error) + generated defaults (`cap_drop: ALL`, `no-new-privileges`, read-only root, no mounts) | 1 | Misconfigurations the rules don't anticipate |
| T-3.2 | Kernel exploit from inside a container | The Docker Desktop VM is a boundary between containers and Windows; gVisor (`runsc`) option on Linux hosts | 5 (gVisor) | A kernel 0-day reaches the VM, and through file sharing the Windows user's files. Docker Desktop's Enhanced Container Isolation is a paid-tier feature |
| T-3.3 | Resource exhaustion (fork bomb, memory, disk, logs) | CPU/memory/PID limits (L-N07); capacity guard and per-user quotas; tmpfs size caps; `local` log driver with rotation | 1 | No per-container disk quota on Docker Desktop's storage (`overlayfs`, containerd snapshotter — `docker info`): a lab with `readOnly: false` can fill the VM disk |
| T-3.4 | A lab *definition* reads control-plane secrets via Compose interpolation (`${…}` resolves from the API container's env), `env_file`, or `include` | L-R01/L-R02 reject non-`IAV_*` interpolation, outside paths and remote includes; `docker compose` runs with a scrubbed env (`PATH`, `DOCKER_HOST`, generated `IAV_*` only) | 1 | — |
| T-3.5 | Egress for exfiltration or C2 (malicious image, or a trainee pivoting outwards), including DNS tunnelling via the embedded resolver and **Docker Desktop's built-in HTTP proxy** (`http.docker.internal:3128`) | All lab networks `internal`: no egress by IP, DNS (embedded resolver answers SERVFAIL) or the Desktop proxy (a-2…a-5, a-7, b-6, b-7, c-14). The edge network is `internal` too, so sidecars have none either (v-6…v-8). Disabling masquerade on a normal bridge does **not** work on Docker Desktop (b-8, c-i5) | 1 | None measured for labs and sidecars. Only Traefik (alone on `iav-front`) has egress — a trusted, pinned component; the API sits on internal networks only (architecture §5) |
| T-3.6 | Reaching the host or VM services: `host.docker.internal`, the network gateway, published ports via the gateway | Internal networks: `host.docker.internal` doesn't resolve and its IP isn't routable; published ports unreachable (a-6, a-8, c-7…c-13, v-9). **Correction (F4):** the spike also found the gateway unreachable, but only because nothing on Docker Desktop's VM listened there: a service listening on all host addresses *was* reachable through it, see T-3.8 | 1 | Closed by T-3.8 |
| T-3.7 | Daemon-side side channels: logging drivers (gelf/syslog/fluentd) that ship logs over the network from the *daemon* | L-N14 (local/json-file only) | 1 | — |
| T-3.8 | **Found and closed (push review F4, 2026-11-29).** A lab or sidecar reaches **any host service listening on all addresses** through its network's gateway. `internal: true` stops forwarding *through* the host, but Docker still gives the host the gateway address on an internal bridge, and traffic *to* that address is accepted. CI on Linux caught it: a lab connected to the runner's SSH server at its network's gateway (`10.213.0.1:22`). On Docker Desktop the same path reaches services in the VM (reproduced with a listener in the VM's host network) | Every internal IAV network (each lab network, `iav-app`, `iav-ctl`, `iav-edge`) sets `com.docker.network.bridge.gateway_mode_ipv4: isolated`: the host takes no address on it and containers get no gateway. Every IAV network sets `enable_ipv6: false`. L-N09 requires both on every lab network in the normalised document; `iav up` and `iav doctor` refuse Docker Engine below 28; `iav up` recreates stack networks created before the fix. **Integration test:** a canary listens on all addresses of the Docker host; labs and sidecars reach none of its ports on any host address or on the host side of their own networks, the host itself reaches all of them (positive control), and a plain internal network still does (sensitivity control) | 1 | Traefik, alone on the non-internal `iav-front`, can still reach the host: a trusted, pinned component (as in T-3.5) |

### 3.4 Cross-instance access

| ID | Threat | Mitigation | Phase | Residual |
|---|---|---|---|---|
| T-4.1 | Lab A reaches lab B directly | One internal network per instance (spike c-1, c-2, c-dns, v-18) | 1 | — |
| T-4.2 | Lab A reaches B through Traefik with a forged `Host` header | Traefik is never on an instance network (c-4, c-5, v-16, v-17) | 1 | — |
| T-4.3 | Lab A reaches published ports of B via its gateway | 127.0.0.1-only publishing; internal networks have no gateway route (c-7, c-8, c-13) | 1 | — |
| T-4.4 | **A compromised sidecar is on `iav-edge`.** In the first design it reached Traefik (so any lab by `Host` header, and the API's login page), other sidecars, the internet and the host (c-i1, c-i2, c-i4, b-8, c-i5, c-i6) | v2: `iav-edge` is `internal` and Traefik's entrypoints listen only on its `iav-front` address, so a sidecar reaches no Traefik listener, no API, no host, no internet (v-6…v-13). Left: other sidecars at L3 (v-14). **Decided (D0-3):** each sidecar's HAProxy listeners bind to its **own edge address** only and accept connections only from Traefik's static edge address; sidecars run with `cap_drop: ALL` (no `NET_ADMIN` to add Traefik's address, no `NET_RAW` to forge packets), `no-new-privileges`, non-root and a read-only root, so a compromised sidecar can't pose as Traefik. Sidecar is TCP forwarding (minimal parsing), pinned. Phase 5 option: one edge network per instance | 1 / 5 | Low: needs an exploit in the forwarder, and then reaches only other sidecars' listeners, which reject its source address. **Isolation test (slice 1C):** from a sidecar, connecting to another sidecar's listener is refused, `ip addr add` fails and a raw socket can't be opened |
| T-4.5 | User A opens B's terminal or controls B's instance (IDOR in IAV's own API) | Owner-or-admin authorisation on every instance-scoped endpoint, with tests for each | 1 / 4 | — |

### 3.5 Accidental exposure

| ID | Threat | Mitigation | Phase | Residual |
|---|---|---|---|---|
| T-5.1 | Something binds `0.0.0.0` or `[::]` by mistake | Only `iav-edge` publishes ports, each with an explicit `host_ip` = the configured bind address (L-N08 rejects `ports` anywhere in a lab project); startup self-check lists actual listeners and raises a Dashboard alert; any non-loopback bind is an admin setting with a persistent banner. Spike: all Windows listeners `127.0.0.1` (b-5, v-5) | 1 | — |
| T-5.2 | Docker Desktop / WSL networking modes (mirrored mode, Hyper-V firewall) expose loopback binds to the LAN | Phase 1 gate test: a connection from another host is refused (spec); WSL networking mode recorded in environment.md §6 (NAT: no `.wslconfig`) | 1 | Untested until Phase 1's LAN test (slice 1C) |
| T-5.3 | External packs publish on all interfaces (vulhub: none of 334 bind 127.0.0.1) | Importer strips every `ports:`; L-N08 | 5 | — |
| T-5.4 | Instances left running | TTL with 5-minute warning; reaper every 30 s; `restart: "no"`; orphans surfaced for reviewed clean-up | 1 | Docker Desktop restarts stop instances silently (shown as "stopped (host restart)") |
| T-5.5 | **Labs that need egress** reach the internet *and the LAN* (Docker can't allowlist destinations on a plain bridge) | **Recommend `network.egress: true` stays disabled until Phase 5**, then only via an allowlisting egress proxy (lab network stays internal; a CONNECT proxy sidecar allows listed domains). None of the 15 proposed labs needs egress | 5 | — |
| T-5.6 | Users point host tools at the wrong thing because `*.iav.localhost` doesn't resolve outside browsers (spike e), e.g. falling back to a real hostname | Access tab shows `127.0.0.1:<port>` commands for host tools and subdomain URLs for browsers; external benchmark mode uses `127.0.0.1:<port>` targets | 1 (B3) | — |
| T-5.8 | IAV networks collide with host, LAN or VPN routes — traffic for a real network is captured by a lab bridge (on Linux hosts) or launches fail. Docker's default pools overlap this machine's Wi-Fi LAN (`192.168.0.0/20` vs `<wifi-lan-subnet>`) and allow only 29 networks (environment.md §6) | No IAV network uses the default pools: explicit subnets from `IAV_SUBNET_CONTROL` / `IAV_SUBNET_POOL` (architecture §5.1), skipping subnets existing Docker networks use; 1B checks both ranges against host and VPN routes before start and counts free subnets in the capacity guard | 1 | A VPN that connects after IAV starts isn't re-checked until the next launch |
| T-5.7 | Scanners/attack box aimed at real targets (Principle 6) | Attack box and containerised scanners have no egress; external-mode runs only list 127.0.0.1 targets | 3 | IAV can't constrain scanners running on the host; Kanine's scope rule must add IAV targets if adopted (Tooling change, not here) |

### 3.6 Multi-user access

Phase 1 is **single-user with a login** (recommended). Multi-user arrives in Phase 4.

| ID | Threat | Mitigation | Phase | Residual |
|---|---|---|---|---|
| T-6.1 | **Lab URLs are unauthenticated**: anyone who can reach Traefik and guesses `<inst>-<svc>` can use another trainee's lab | Phase 4 *lab access gate*: Traefik ForwardAuth on lab subdomain routers checks a per-instance signed credential, obtained by a redirect handshake from the control plane (design to respect D0-4: never a cookie the UI's host would also receive). Instance IDs random (30 bits) | 4 | Raw TCP ports can't be gated: in multi-user mode, TCP access is via the attack box only |
| T-6.2 | Privilege confusion (trainee sees spoilers or ground truth) | Spoilers and writeups enforced by the API per role, not just hidden in the UI | 4 | — |
| T-6.3 | Score cheating (sharing flags) | Per-instance HMAC flags; submission only to your own instance; rate limits | 4 | Collusion (sharing techniques) is out of scope |
| T-6.4 | One user starves others | Per-user quota + capacity guard (spec) | 1 / 4 | — |
| T-6.5 | Shared-host exposure (non-loopback bind for a class) | Only in a dedicated VM; banner; gate T-6.1; LAN test | 4 | — |

### 3.7 Image supply chain

| ID | Threat | Mitigation | Phase | Residual |
|---|---|---|---|---|
| T-7.1 | Malicious or compromised upstream image (packs, base images, Traefik, proxy) | Digest pinning (L-N12); registry allowlist; contained by lint + no egress, so a miner can't phone home; update PRs reviewed by a human | 1 | A malicious image still runs locally (contained) |
| T-7.2 | Tag mutation (`latest` repointed; crAPI's `chroma:latest`) | Digests only; we pin what upstream doesn't | 1 / 5 | — |
| T-7.3 | Our GHCR images or account compromised | 2FA; images built only by CI; cosign keyless signatures and verification before pull; SBOM per image | 6 (signing) | Until Phase 6, integrity rests on digests in reviewed git |
| T-7.4 | Control-plane dependency compromise (PyPI/npm) | Lockfiles with hashes (`uv`/`pip --require-hashes`, `npm ci`), Dependabot, minimal deps, CI audit | 1 | — |
| T-7.5 | Real malware or real exploit kits slipping in (Principle 4) | Built-in labs are originals; packs are pulled, not vendored; CI scans built images for known malware signatures (not for CVEs — they're vulnerable on purpose) | 2 | — |
| T-7.6 | Licence/branding violations | catalogue.md §3 rules: pull-only for GPL/AGPL, attribution in `source`, no OWASP logos, non-affiliation line | 5 | — |

## 4. Residual-risk statement

On a **single-user Windows workstation**, with the Phase 1 mitigations above, the main remaining risks are:
(1) a compromise of the IAV API or a kernel 0-day in a lab reaches the Docker Desktop VM and through it the
Windows user's shared files; (2) the browser renders attacker-controlled lab content, contained by the
origin separation in T-1.3. Both are acceptable for the stated use. **Multi-user or LAN use is supported only
in a dedicated VM**, with the Phase 4 access gate and the Phase 5 policy proxy.
