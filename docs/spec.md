# IAV spec (as given)

> Saved verbatim from the Phase 0 kickoff on 2026-11-26. This file is the baseline: it changes only when Cameron
> approves a specific edit, and each one is listed in `docs/roadmap.md` → Decision log (so far: 2026-11-27, the
> draft `lab.yaml`'s `name:` value quoted so the YAML parses). The other docs in `docs/` refine it, and any place
> where they disagree with it is called out in that doc and in the decision log. (The kickoff arrived in three
> pastes; they were joined at "**Navigation:**", where the second and third pastes overlapped.)

> **Frozen (Cameron, 2026-11-29):** this is the historical Phase 0 spec. Where it differs from
> `docs/roadmap.md` and its decision log, they supersede it. For example, the Phase 2 gate is now the first
> Nuclei and ZAP accuracy reports (the first Kanine and Sero runs are a separate milestone), and the suite
> `network-services` is now `services-core`. Otherwise its content stays as given.

---

### Principles (these become CLAUDE.md)

1. **Labs are contained by default.** Labs are vulnerable on purpose, but the host isn't.
   - **Linter:** rejects any lab that uses:
     - privileged mode
     - host network, PID, IPC or UTS namespaces
     - host bind mounts
     - `docker.sock`
     - devices
     - capabilities outside an allowlist
     - no resource limits
   - **Defaults:**
     - `cap_drop: [ALL]` and `no-new-privileges`
     - a read-only root filesystem where the lab allows it
     - CPU, memory and PID limits
     - an internal network with no egress
2. **Nothing is on the internet.**
   - The control plane and all instances bind to 127.0.0.1 by default.
   - Any other binding is an explicit admin setting, and it shows a persistent warning banner.
   - A login is required from Phase 1.
3. **Every lab has ground truth.**
   - Every built-in lab ships:
     - a solver that captures every flag
     - a list of expected findings
     - for benchmark-ready labs, a list of things a scanner must not report
   - CI runs every solver, and a lab whose solver fails counts as broken.
4. **Everything is fictional.**
   - Use invented brands and people, Faker data, RFC 2606 domains and RFC 5737 IPs.
   - No real company branding, credentials or PII, and no real malware.
   - No lookalikes of real login pages.
5. **Licences are respected.**
   - External vulnerable apps are pulled from their official images. They're only vendored if their licence allows it.
   - Each pack records its licence and attribution.
6. **Only IAV gets attacked.**
   - Solvers, scanners and the attack box target IAV instances only.
   - Labs and the attack box have no internet access by default.
7. **Everything is pinned and reproducible.**
   - Images are pinned by digest, and labs are versioned with semver.
   - Benchmark runs record lab versions and image digests, so scores can be compared across runs.

### Concepts

- **Lab:** a versioned template, made of `lab.yaml`, `compose.yaml`, source, a solver and a writeup.
- **Instance:** one running copy of a lab, with:
  - its own network
  - per-instance flags
  - a TTL and an owner
- **Range:** several labs on one network, for pivoting scenarios (Phase 5).
- **Suite:** a named set of benchmark-ready labs, for example `web-core` or `network-services`.
- **Run:** one benchmark execution: a suite, a scanner and a score.
- **Attack box:** a toolbox container on the instance network, used through a terminal in the browser.

### Lab format (draft; Phase 0 finalises it)

```yaml
# labs/acme-shop-sqli/lab.yaml
schema: iav.lab.v1
id: acme-shop-sqli
name: "Acme Shop: login bypass"
version: 1.0.0
summary: Fictional storefront whose login form concatenates SQL.
category: web            # web | api | database | service | infra-cve | cloud-mock | multi-host
difficulty: easy         # easy | medium | hard | insane
estMinutes: 15
tags: [owasp-a03, sqli, auth]
source: { type: builtin, licence: MIT }
services:
  - name: web
    port: 8080
    protocol: http
    expose: proxy        # proxy (subdomain) | tcp (127.0.0.1 port) | none (attack box only)
resources: { cpus: 0.5, memory: 256m, pids: 128 }
network: { egress: false }
flags:
  - { id: admin-panel, points: 100, location: "Shown on /admin when logged in as admin" }
hints:
  - { text: "What might the login query look like?", cost: 10 }
expected:                # ground truth for benchmark mode
  - id: sqli-login
    cwe: [CWE-89]
    service: web
    location: { method: POST, path: /login, param: username }
    severity: high
    detectableBy: [remote-check]    # authenticated | remote-check | banner (same values as finding.v1 `method`)
    proof: flag:admin-panel
mustNotReport:
  - { service: web, path: /search, cwe: [CWE-89], note: "Parameterised decoy" }
solver: solve/solve.py   # must capture every flag; CI runs it
```

### Starter catalogue directions (Phase 0 turns these into the list)

- **Web:**
  - SQL injection: auth bypass and UNION-based
  - stored and reflected XSS
  - command injection
  - path traversal and LFI
  - SSTI
  - XXE
  - file upload leading to RCE
  - open redirect
  - CORS misconfiguration
  - exposed `.git` or `.env` files
- **API:**
  - IDOR/BOLA
  - JWT with a weak secret or `alg: none`
  - mass assignment
  - GraphQL introspection plus IDOR
- **Databases and services:**
  - Redis without auth
  - MongoDB without auth
  - MySQL/Postgres with default credentials
  - an open Elasticsearch-style API
  - anonymous FTP
  - an SSH weak password (brute-force practice; rate-limited, internal only)
  - an SMB null session
  - a public MinIO bucket
- **Cloud mock:** SSRF to a mock instance metadata service on the internal network.
- **Infra and CVE:** pinned vulnerable versions of real software, via external packs such as vulhub (licence to be checked in Phase 0).
- **Built-in labs are small originals:**
  - minimal base images
  - fictional brands
  - every lab has a solver and a patched control variant

### Architecture (recommended; the Phase 0 spike confirms or challenges it)

```
Browser ─► 127.0.0.1 ─► iav-edge (Traefik) ─► iav-api (FastAPI + SPA) ─► iav-socket-proxy ─► Docker Engine
                          │                        ├─ SQLite: instances, runs, users, audit log
                          │ <inst>-<svc>.iav.localhost  └─ workers: reaper, Docker events, stats
                          ▼
              per-instance access sidecar  [iav-edge + instance network]
                          ▼
              lab containers  [instance network: internal, no egress]  ◄─ attack box (same network)
```

- **Stack:**
  - **API:** Python 3.12 with:
    - FastAPI, Pydantic, and SQLAlchemy plus Alembic
    - SQLite in WAL mode (Postgres later, if needed)
    - the Docker SDK for events, stats and exec
  - **Web:** React with TypeScript and Vite, plus:
    - Tailwind with Radix primitives (shadcn/ui)
    - TanStack Query and Router
    - xterm.js for the terminal
    - SSE for live status, and WebSocket for the terminal
  - **CLI:** `iav`, built with Typer on the same API.
  - **Tests:** pytest, Vitest and Playwright.
  - Python is recommended because it matches Kanine and the solvers. Phase 0 may argue for Go instead.
- **Orchestration:** each instance is a Compose project, `iav-<id>`.
  - **Override file:** the API generates one that sets:
    - the network
    - labels (`iav.instance`, `iav.lab`, `iav.owner`)
    - resource limits and security options
    - flag environment variables
  - **Launch:** the API runs `docker compose config` on the merged result and lints the normalised output. Only then does it run `up -d --wait`.
  - **Teardown:** `down -v --remove-orphans`.
- **Access:** published ports don't reach containers on internal-only networks (spike check a), so access goes through a sidecar.
  - **The sidecar:** each instance gets one forwarder, attached to its internal network and to the shared `iav-edge` network.
  - **HTTP services:** Traefik (attached to `iav-edge` only) routes `<inst>-<svc>.iav.localhost` to the sidecar, which forwards to the target.
  - **TCP services:** the sidecar publishes `127.0.0.1:<port from a configured range>` and forwards to the target.
  - **Isolation:** Traefik is never attached to an instance network. A compromised lab therefore can't send a forged Host header through it to reach another instance.
  - **Traffic tab (later):** needs an HTTP-aware sidecar that logs requests.
- **Attack box:**
  - A toolbox image attached to the instance network, with the tools baked in and no egress: nmap, curl, sqlmap, ffuf, redis-cli, mysql and psql clients, smbclient, python.
  - The browser terminal uses Docker exec over a WebSocket. Only the instance owner (or an admin) can open it.
- **Lifecycle:**
  - **Reaper:** runs every 30 s.
    - It expires TTLs, warning 5 minutes before.
    - It reconciles Docker labels against the database. Orphans are shown in the UI for review rather than deleted silently.
  - **Capacity guard:**
    - a maximum number of concurrent instances, plus a per-user quota
    - a launch is refused if free host memory is below the lab's requirement plus headroom
  - **Image cache:** the starter pack is pre-pulled, and the catalogue marks each lab as cached or shows its download size.
- **The Docker socket is the crown jewel.** The socket proxy narrows which API sections can be called, but anything that can create containers can escalate to root on the Docker host. The real controls are:
  - The API is the only client of the socket.
  - Every lab passes the linter before any container is created.
  - The socket never reaches a lab or a browser.
  - For anything beyond a single-user workstation, IAV runs in a dedicated VM.
  - Where `runsc` (gVisor) is available (usually Linux hosts, not Docker Desktop), admins can choose to run labs under it.

### UX

**Principles:**
1. **Fast launches.** One click, with sensible defaults. Cached labs are ready in seconds, and the UI shows whether a lab is cached before you launch it.
2. **Everything is live.** Status, TTL countdowns, logs and capacity update without a page refresh.
3. **Spoiler-aware.** In training, vulnerability details and logs stay hidden until the user reveals them. Benchmark and Lab Studio views always show the ground truth.
4. **Copy-paste ready.** Every target shows its URL or `host:port`, plus ready-made commands.
5. **Keyboard first.** `Ctrl+K` opens a command palette anywhere: launch a lab, jump to an instance, extend, stop all of mine. There are also shortcuts for common actions.
6. **Visibly safe by default.** Banners warn about non-loopback binding and labs that need egress, and every destructive action is explicit.
7. **An original look.** Don't imitate HTB or TryHackMe.
   - Dark theme by default, plus a light theme.
   - A neutral palette with one accent colour, and category colours always paired with icons.
   - Monospace for hosts, ports, flags and IDs.
   - Dense tables that still feel calm.
   - Motion only for state changes, and it respects reduced-motion settings.
   - Full keyboard support, visible focus, WCAG AA contrast, and colour never the only signal.

**Navigation:** Dashboard · Catalogue · Instances · Benchmarks · Progress · Lab Studio · Settings.

**Screens:**
- **First run:** a setup checklist:
  - Docker reachable
  - socket proxy OK
  - bound to loopback
  - admin account created
  - pre-pull the starter pack (total size shown)
  - launch your first lab
- **Dashboard:**
  - host capacity: CPU, memory, instances against the limit, image disk usage
  - *Running now*, with TTL countdowns and one-click open
  - recent and favourite labs
  - latest benchmark scores, with a trend
  - alerts: Docker unreachable, orphans, exposure
- **Catalogue:**
  - Grid and table views, with search.
  - Filters: category, difficulty, OWASP/CWE, source, benchmark-ready, has solver, cached.
  - **Each card shows:**
    - name and one-line summary
    - category, difficulty and estimated time
    - number of services
    - a *cached* badge or the download size
    - a split *Launch* button (*Launch with options…*)
  - Multi-select offers *Launch as range* and *Add to suite*.
- **Lab detail** (a side sheet over the catalogue):
  - briefing and objectives
  - a mini topology map
  - resources, source and licence, version history
  - **Launch options:**
    - TTL
    - access mode
    - attack box on or off
    - egress (off by default)
    - variant
  - Vulnerabilities and ground truth sit behind a *Show spoilers* toggle.
- **Launch progress:**
  - **Steps:** pull → network → start → healthy → ready, with a live log tail and the elapsed time.
  - **On failure:** the failing step, its last log lines, and *Retry* or *View compose*.
  - When the instance is ready, the user lands in its workspace.
- **Instance workspace** (the most important screen):
  - **Header:**
    - lab name and status
    - a TTL ring
    - *Extend*, *Reset* and *Stop*
    - an overflow menu: export logs, delete
  - **Left panel** (collapsible):
    - briefing and objective checklist
    - hints, with the cost shown before reveal
    - flag submission, with each flag's state
  - **Tabs:**
    - **Access:** for each service:
      - its URL or `127.0.0.1:port`, with *Copy* and *Open*
      - ready-made commands such as `redis-cli -h 127.0.0.1 -p 49213` and `nmap -sV -p 49213 127.0.0.1`
    - **Terminal:** the attack box.
    - **Topology.**
    - **Logs:** a stream per container, with filter and pause. Spoiler-guarded in training.
    - **Traffic** (later): HTTP requests seen at the sidecar, showing exactly what a scanner or trainee sent.
- **Instances:**
  - **Table columns:**
    - status, lab and owner
    - start time and TTL
    - live CPU and memory
    - access
  - Bulk extend and stop.
  - A banner for orphaned containers, with a reviewed clean-up.
- **Benchmarks:**
  - Suites, runs, and a *New run* wizard: suite → scanner adapter → containerised or external mode → options.
  - **Run detail:**
    - a score header: precision, recall, F1, flags captured, duration
    - a lab × vulnerability matrix, showing TP, FN and FP with icons as well as colour
    - breakdowns by category, CWE and detection method
    - triage for unmatched findings: mark as a false positive, or as valid (which proposes a ground-truth change)
    - a comparison with the previous run: newly missed, newly found
    - export as JSON or Markdown
- **Progress:** labs solved, time taken and hints used, for each user.
- **Lab Studio:**
  - each lab with validation badges: schema, lint, build, solver, control
  - a schema-aware YAML editor
  - *Test lab*, which runs the whole pipeline and shows the results
- **Settings:**
  - **Host:**
    - Docker status and runtimes
    - limits
    - bind address, port range, proxy domain
  - users and roles
  - API tokens
  - image cache
  - audit log

### Benchmark mode

- **Scanner adapters:**
  - `finding.v1` (Kanine and Sero)
  - SARIF 2.1.0
  - Nuclei JSONL
  - ZAP JSON report
  - a generic CSV mapping (later)
- **Execution modes:**
  - **Containerised:** IAV runs the scanner image on the suite network and passes it the targets.
  - **External:** targets are exposed on 127.0.0.1, and IAV waits for an upload or an API push.
- **Matching:** a reported finding matches an expected one when all three hold:
  - **Target:** the host or port maps to the same instance service.
  - **CWE:** it's in the expected entry's CWE list.
  - **Location:** it matches at the granularity the expected entry sets: service, path, or path plus parameter.

  Unmatched findings count as false positives until someone triages them. Accepting one as valid bumps the lab's version.
- **Scoring:**
  - TP, FP and FN, and precision, recall and F1, each broken down by category, CWE and detection method
  - flags captured, as proof of confirmed exploitation
  - time to first finding

  Runs pin lab versions and image digests.
- **CI:** for example, `iav bench run --suite web-core --scanner kanine --fail-under recall=0.8` exits non-zero when the score falls below the threshold.
- **Contract gap:** `finding.v1`, as drafted in the Tooling kickoff, has no CWE field. Matching needs one, so propose adding `cwe: []` to the contract (Cameron decides).

### Training mode

- **Dynamic flags:** each instance gets its own flags, in the form `IAV{…}` = HMAC(server secret, instance ID + flag ID).
  - They're injected at start, so they can't be shared.
  - Capturing one proves exploitation.
- **Hints:** each has a point cost.
- **Writeups:** unlock after a solve, or when an instructor releases them.
- **Roles:** admin, instructor and trainee.
- **Sessions** (Phase 4): an instructor assigns labs to a group for a set time window and watches a live scoreboard.

## Status

| Phase | State | Gate |
| --- | --- | --- |
| 0. Design and decisions | Not started | Cameron picks the stack, access model, catalogue and wireframe direction |
| 1. Walking skeleton | Not started | CI green, solvers pass, screenshots, a connection from another host is refused |
| 2. Catalogue and workspace | Not started | Screenshots in both themes (desktop and narrow), plus a Playwright walkthrough |
| 3. Benchmark mode | Not started | Cameron reviews the first accuracy reports for Kanine and Sero |
| 4. Training | Not started | Demo of a session with 3 trainees |
| 5. Ranges and depth | Not started | Cameron approves |
| 6. Release | Not started | Cameron approves |

### Phases

1. **Walking skeleton:**
   - **Compose stack:** edge, API with the SPA, socket proxy.
   - **Safety:** a login, and 127.0.0.1 binding.
   - **Three labs** (proposed: web SQL injection, Redis without auth, SSRF to the mock metadata service), each of which can be launched, stopped, reset and given a TTL.
   - **Live status**, and the Access tab.
   - **Lifecycle:** the reaper, the linter, and solvers running in GitHub Actions CI.
   - **Tests:** spike checks a–c become automated isolation tests.
2. **Catalogue and workspace:**
   - **Labs:** 12–15 of them.
   - **Screens:** catalogue, lab detail, launch progress, and the workspace (attack box terminal, logs, topology).
   - **Polish:** the command palette, the image cache, and both themes.
3. **Benchmark mode:**
   - **Benchmarking:** ground truth, suites, adapters, the matcher, scoring and run comparison.
   - **Tooling:** `iav bench` and CI usage.
   - **First runs:** Kanine and Sero.
4. **Training:**
   - **People:** users and roles.
   - **Labs:** dynamic flags, hints, progress tracking and writeups.
   - **Classes:** sessions and the scoreboard.
5. **Ranges and depth:**
   - **Ranges:** multi-lab ranges with pivoting.
   - **Visibility:** the Traffic tab.
   - **Content:** importing external packs, and Lab Studio.
   - **Hardening:** the gVisor option.
6. **Release:**
   - **Security:** the final threat model.
   - **Artefacts:** images on GHCR with digests, tagged releases and a CHANGELOG.
   - **Docs:** docs, a demo GIF and the README.

## Decision log

Newest first. Each entry is dated and says who decided.

- 2026-11-26 (Cameron): flesh out IAV into a Docker-based web platform that spins up isolated, intentionally vulnerable mini-environments for benchmarking and training. Examples: mini CTFs, fake web apps, databases. It needs a strong UI/UX, and a Claude Code agent builds it.
- 2026-04-05 (Cameron): created the repo, for purposefully vulnerable web apps hosted locally to test self-developed security tools. MIT licence.
