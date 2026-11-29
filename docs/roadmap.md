# Roadmap

Each phase ends at a **gate**. The build agent (`.claude/agents/iav-dev.md`) stops there with a handover, and
Cameron approves the gate before the next phase starts. Phases and gates come from [spec.md](spec.md);
acceptance criteria are added here. Phase order follows decision D0-8 (benchmark mode before the catalogue and
workspace polish).

## Status

| Phase | State | Gate | Evidence |
| --- | --- | --- | --- |
| 0. Design and decisions | **Done** — gate approved 2026-11-27 (decision log) | Cameron picks the stack, access model, catalogue and wireframe direction | `docs/*.md`, `schemas/lab.v1.json`, `docs/wireframes/`, `spikes/networking/` + `results/` |
| 1. Walking skeleton | Slice 1A **approved** 2026-11-27 and committed ([phase-1a-review.md](phase-1a-review.md)); slice 1B **approved** 2026-11-27 and committed ([phase-1b-review.md](phase-1b-review.md)); slice 1C **approved** 2026-11-27 and committed ([phase-1c-review.md](phase-1c-review.md)); **first push** 2026-11-28 to branch `phase-1` with a PR into `main` (first CI run: [phase-1c-review.md](phase-1c-review.md)); push-review fixes on `phase-1` 2026-11-29; F4 (labs reached host services through the gateway, found by CI) closed on `phase-1` 2026-11-29 | CI green, solvers pass, screenshots, a connection from another host is refused | — |
| 2. Benchmark mode | Not started | Cameron reviews the first accuracy reports for Kanine and Sero | — |
| 3. Catalogue and workspace | Not started | Screenshots in both themes (desktop and narrow), plus a Playwright walkthrough | — |
| 4. Training | Not started | Demo of a session with 3 trainees | — |
| 5. Ranges and depth | Not started | Cameron approves | — |
| 6. Release | Not started | Cameron approves | — |

## Phases and acceptance criteria

### 0. Design and decisions

- [x] `docs/spec.md` saved verbatim.
- [x] Environment recorded and spike checks a–e run with real evidence (`docs/environment.md` §2–3):
      a–e pass; b-8 disproved the "edge network without NAT" idea and d-5 showed buildx bypasses `BUILD=0`, so a
      follow-up spike tested the fixes (v2 edge design, raw-API deny checks, measured grants), which pass.
- [x] `docs/architecture.md` (updated with spike results), `docs/lab-format.md` + `schemas/lab.v1.json`,
      `docs/security-model.md`, `docs/catalogue.md`, `docs/benchmark.md`.
- [x] `docs/ux.md` + `docs/wireframes/` with screenshots in both themes (`docs/wireframes/screenshots/`, 26 PNGs).
- [x] `schemas/lab.v1.json` validated against both worked examples: PASS, plus 16 negative controls
      (`docs/environment.md` §4; jsonschema 4.26.0 + PyYAML 6.0.4 in a scratch venv, not in the repo).
- [x] `CLAUDE.md`, `.claude/agents/iav-dev.md`, this roadmap.
- [x] Cameron answers the decision list (2026-11-27; see the decision log). D0-13's UX questions are answered
      separately; Phase 1 builds on the current wireframe direction.

### 1. Walking skeleton

Scope: Compose stack (edge, API with the SPA, socket proxy); login and 127.0.0.1 binding; three labs that can
be launched, stopped, reset and given a TTL; live status and the Access tab; reaper, linter and solvers in
GitHub Actions; spike checks a–c and v as automated isolation tests. Built in three slices, each stopping for
Cameron's review.

**Slice 1A — stack, login, one lab end to end.** `acme-shop-sqli` launched, reached and stopped from the UI.

- [x] `.\iav.ps1 up` (host CLI → `docker compose -f deploy/compose.yaml up -d --build --wait`) starts
      `iav-edge`, `iav-api` (serving the SPA) and `iav-socket-proxy`. Only `iav-edge` publishes ports, every one
      on `127.0.0.1`, and it is the only container on a non-internal network (D0-3). Every control network has
      an explicit subnet from a configurable range, so the stack uses none of Docker's default pools.
- [x] UI on `http://127.0.0.1:<IAV_UI_PORT>` (default 8470, not 80; D0-4). Lab browser URLs
      `http://<inst>-<svc>.iav.localhost` on `IAV_LABS_HTTP_PORT` (default 80); every exposed service also gets
      `127.0.0.1:<port>` from `IAV_PORT_RANGE` (default 49200–49299).
- [x] Login (D0-4, D0-5): one-time setup code (written to the API's volume, shown by `.\iav.ps1 setup-code`,
      never logged); scrypt password hash; **no cookies** — the session token lives in `sessionStorage` and
      is sent as `Authorization: Bearer`; `Host` allowlist and `Origin` check on every state change; login rate
      limit; CSP, `frame-ancestors 'none'`, COOP/CORP same-origin, `Origin-Agent-Cluster`.
- [x] Launch: the lab comes from the repo (baked into the API image; D0-15 rule), `lab.yaml` validates against
      `schemas/lab.v1.json`, the override is generated with a YAML serializer, compose runs with a scrubbed
      env, and `up` runs **the exact normalised document the launch linter passed**. Images are local
      prebuilt images resolved to a digest at launch and recorded on the instance (no `build:`, no pulls).
- [x] Launch linter: the containment rules (L-N01…N11, N14, N16, N17) run on every launch from day one,
      because CLAUDE.md forbids starting containers unlinted; 1B completes the rule set and its fixtures.
- [x] Instance networking: each lab network gets an explicit `/24` from `IAV_SUBNET_POOL` (default
      `10.213.0.0/16`), checked against existing Docker networks; the sidecar gets a static `iav-edge` address.
- [x] Sidecar (D0-3 as amended): HAProxy listeners bound to the sidecar's own edge address only; connections
      accepted only from Traefik's static edge address; `cap_drop: [ALL]`, read-only root, non-root,
      `no-new-privileges`; publishes nothing.
- [x] Stop: `down -v --remove-orphans`, route file removed, port and subnets released.
- [x] UI on the current wireframe direction: First run, Sign in, Dashboard (running instances), Catalogue,
      Lab detail with *Launch*, Launch progress, Workspace with the Access tab and *Stop*.
- [x] `iav labs build` (host CLI, uses the local Docker) builds lab images; nothing is pushed.
- [x] `acme-shop-sqli` per lab-format §10 (flags are injected from 1B; its solver is written now and run
      from 1C).
- [x] Unit tests (pytest) for auth, the override generator, the launch linter and the allocators.
- [x] Review: screenshots of First run, Sign in, Dashboard, Launch, Workspace → Access, the lab through its
      subdomain and its `127.0.0.1` port, and after Stop; listener and container evidence.

**Slice 1B — three labs, lifecycle, full linter, flags.**

- [x] `joystash-redis` and `fogwick-ssrf` (built as `cachecade-redis` and `skyforge-ssrf`; renamed at the
      first push, S3), including the two spike items they carry: the link-local
      metadata subnet (catalogue §1.2 #15) and file-based flag injection via `configs.content` (lab-format §5).
- [x] TTL (default/max, *Extend*), 5-minute warning, *Reset*; reaper every 30 s; reconciler shows orphans
      (labels without a row and vice versa) and containers no IAV label explains — for review, never deleted.
- [x] Full linter: every rule in lab-format §4 (stages R, M, N), each with a passing and a failing fixture.
- [x] Per-instance HMAC flags (D0-10): derivation, injection, consume-and-scrub in the labs.
- [x] Capacity guard: max concurrent instances, free memory, and **network capacity** (free `/24`s in the
      pool and free sidecar addresses on `iav-edge`), each refusing a launch with a clear message.
- [x] Address-range check: the control and instance ranges are compared with host routes and VPN routes
      (`Get-NetRoute` on Windows, `ip route` on Linux) by `iav doctor` and before `iav up`; overlap refuses
      to start with a message naming the route.
- [x] Port range (D1-2): the default moves to **41200–41299**, chosen from `netsh interface ipv4 show
      excludedportrange protocol=tcp` on the workstation (every excluded block starts at 49869 or above; the
      dynamic range starts at 49152; nothing listens in 41200–41299). `iav up` runs a preflight that refuses
      to start and **names the conflicting range** when the UI port, the lab HTTP port or the TCP range
      overlaps a Windows excluded block or a port something else already listens on; `iav doctor` runs the
      same checks.
- [x] Live status over SSE, opened with a short-lived single-use ticket (D0-4); `EVENTS` grant added.
- [x] `iav` CLI: launch, stop, reset, extend and status through the API with a token.
- [x] Vite dev server (D1-5): a dev-only allowed-origin list `IAV_DEV_ORIGINS` (off by default, never set in
      the shipped image); while it's on, the UI shows a warning banner and `iav up` prints a warning.
- [x] UI (decided at the 1A review): keep the wireframe CSS; **no hand-rolled interactive components** —
      Radix primitives for dialogs, menus, tabs and popovers (and the command palette when it lands), TanStack
      Query for server state. The Instances page lands (nav label "1B" until then; Settings says "Phase 3";
      D1-6).
- [x] Optional sidecar hardening: `net.ipv4.ping_group_range="1 0"` on sidecars (no unprivileged ICMP), if it
      breaks nothing.
- [x] Redaction scan of the local Phase 0 and 1A commits for machine details (user path, LAN subnet,
      hostnames, process names, the `/owa` probe logs, credential files): a proposal for Cameron. Fixes amend
      those commits rather than adding fix commits. Nothing is pushed.

**Slice 1C — CI.** (Not run on GitHub yet: nothing is pushed. Every job's commands ran locally — see
[phase-1c-review.md](phase-1c-review.md). On the first GitHub run, failures are reported as findings, not
retried as flakes.)

- [x] GitHub Actions on `ubuntu-latest` (`.github/workflows/ci.yml`, actionlint-clean): ruff, `tsc`, pytest
      (unit + the schema check that replaces environment.md §4's scratch script, with `jsonschema` and `PyYAML`
      as pinned dependencies).
- [x] CI builds the lab images and the control-plane images (no registry push until Cameron says) and asserts
      the API image has **no buildx** plugin.
- [x] `iav lab test` (solver, vulnerable + patched control) for all three labs, in the `iav-solver` image on
      the instance network — never from the host.
- [x] Isolation tests a–c + v (labs and sidecars: no egress by IP, DNS or Docker Desktop's HTTP proxy; no host
      route; no Traefik listener reachable from the edge network) and the **sidecar test** (D0-3): a sidecar
      can't connect to another sidecar's listener, can't add an address or open a raw socket, so it can't
      pose as Traefik.
- [x] Socket-proxy deny tests that send **raw HTTP and assert 403** (BUILD, SESSION, GRPC, SYSTEM, PLUGINS,
      SWARM, SECRETS…), never CLI exit codes (spike d-5, m-5).
- [ ] A connection to the UI and to a lab's TCP port **from another host is refused** (tested from a second
      device; result recorded with the WSL networking mode — NAT on this machine). *Same-host half automated
      (`test_exposure.py`); the second-device check is Cameron's (procedure in the 1C review).*
- [x] Labs and sidecars **can't reach Traefik's read-only API** (`iav-app` address, port 8081) or any other
      Traefik address (decided at the 1A review).
- [x] A page served from a lab port (`127.0.0.1:<port>`, same site as the UI) **can't obtain or use the
      session or call the API**: no cookie to ride on, no access to the UI's `sessionStorage`, and its API
      calls fail the `Host`/`Origin` checks (D1-4).
- [x] Phase 1 gate screenshots: login, Dashboard, a launch and the Access tab (CI artifacts;
      `docs/screenshots/phase-1c/`).
- [x] gitleaks in CI on the full history and as a pre-commit hook (1B review).
- [x] Follow-ups from the 1B review: joystash (then cachecade) on Valkey (D1-9) with the scanner identification
      check recorded; fogwick's (then skyforge's) ground truth checked for `169.254.169.254` assumptions (D1-8); tmpfs size caps counted in the
      capacity guard (D1-10).
- [x] Before the first push (1C review): every screenshot under `docs/` reviewed for machine details (gitleaks
      doesn't read images); the workflow hardened — triggers `pull_request`, `push` to `main` and
      `workflow_dispatch` (never `pull_request_target`), read-only token, actions pinned to full commit SHAs,
      Dependabot for GitHub Actions (`.github/dependabot.yml`); actionlint and zizmor clean.
- [x] At the go (2026-11-28): unpushed commits re-authored to the GitHub noreply address (local git config
      set to match); the dashboard wireframe's real scanner replaced by a fictional one (S2).
- [x] S3 (after the PR was opened): CacheCade → **Joystash** (`joystash-redis` 1.2.0) and Skyforge →
      **Fogwick** (`fogwick-ssrf` 1.1.0), names web-checked and picked by the agent at Cameron's request
      (review them in the PR); all 15 lab names web-checked, proposals for four more in the 1C review.
      The decision tables and log below keep the names as decided; D1-14's Valkey 9.1.4 re-pin now applies
      to `joystash-redis`.
- [x] Push review (2026-11-29): the preflight's port check tells in use / permission denied but free /
      rootless Docker apart on Linux (F1, unit-tested; CI stays on port 80); `IAV_LABS_HTTP_PORT` documented
      for hosts where 80 is taken and checked end to end on 8081; CI's gitleaks says when the private terms
      are missing (F2); the four other renames — Numbat Rides (`numbat-jwt`), Tallycrate (`tallycrate-xxe`),
      OrreryQL (`orreryql-graphql`), Folderwell (`folderwell-portal`) — in the catalogue and wireframes.
- [x] F4 (2026-11-29, found by CI after the push review): every internal IAV network sets
      `gateway_mode_ipv4: isolated` and every IAV network `enable_ipv6: false` (L-N09 enforces both on lab
      networks); `iav up`/`doctor` refuse Docker Engine below 28 and `up` recreates older networks; the
      isolation test uses its own host canary with positive controls (security-model T-3.8).

### 2. Benchmark mode

- [ ] **First item — body-inspecting policy proxy** in front of the socket proxy (D0-15; security-model
      T-2.4), with a deny test per rule (privileged create, host bind, host namespace, cap outside the
      allowlist, published port outside `iav-edge`, privileged exec). It must be in and tested **before any
      containerised scanner run**, because launching a scanner image is a container definition from outside
      the repo (D1-1). Until it passes, no lab definition may come from outside the repo.
- [ ] **Out-of-band callback catcher** on the suite network (e.g. a self-hosted interactsh server — MIT per its
      README; re-check at pin time), reachable by labs and by containerised and external scanners, with no
      egress. Without it blind SSRF, blind XXE and Log4Shell-style checks can't fire and would score as false
      negatives caused by the lab (D1-8).
- [ ] **Image CVE baseline** (1C review): CI runs Trivy or Grype (both Apache-2.0; re-check at pin time) on every
      lab image at its pinned digest and records the results as **incidental** ground truth. Base images carry
      real package CVEs that authenticated checks (Sero) will report, and hand-written ground truth can't keep up.
- [ ] Suites; adapters for finding.v1, SARIF 2.1.0, Nuclei JSONL and ZAP JSON, each with golden tests.
- [ ] Matcher and scoring exactly as `docs/benchmark.md` §4–5, with unit tests for every classification
      (TP, coarse TP, duplicate, FP decoy, FP untriaged, tolerated, allowed/incidental, out-of-scope, FN).
      Three outcomes per finding — matched, false positive, tolerated/incidental (D1-15); keys matched on
      normalised CVE/CWE first, the per-scanner rule-ID mapping only as a fallback (D1-16).
- [ ] Run metadata records each scanner's rule/template release next to its image digest — for Nuclei, the
      nuclei-templates release (D1-17).
- [ ] Containerised and external modes; Run detail screen; comparison with the previous run; triage that
      proposes a lab version bump; JSON and Markdown export.
- [ ] `iav bench run|submit|compare|report` with the documented exit codes; a sample GitHub Actions workflow.
- [ ] First runs of Kanine and Sero; Cameron reviews the reports.

### 3. Catalogue and workspace

- [ ] All 15 built-in labs (D0-7), each passing its solver and its control in CI.
- [ ] Catalogue (grid/table, search, filters), Lab detail sheet, Launch progress (incl. failure state),
      Instance workspace (attack-box terminal over WebSocket exec, opened with a single-use ticket; logs;
      topology).
- [ ] Command palette (`Ctrl+K`) and documented shortcuts; image cache (pre-pull, cached badge, download size).
- [ ] Both themes; automated axe checks report no WCAG AA violations on the main screens.
- [ ] Screenshots in both themes, desktop and narrow; a Playwright walkthrough (launch → solve → stop) runs
      in CI.

### 4. Training

- [ ] Users and roles (admin, instructor, trainee) enforced in the API; spoilers and writeups enforced per role.
- [ ] Flag submission against HMAC-derived per-instance flags; hints with point costs; progress per user;
      writeups unlock after a solve or on instructor release.
- [ ] Sessions: an instructor assigns labs to a group for a time window and sees a live scoreboard.
- [ ] Lab access gate for multi-user use (security-model T-6.1).
- [ ] Flags no longer travel in environment variables (D1-11: `docker inspect` exposes them) — a precondition
      for any hosted or multi-user mode.
- [ ] Demo of a session with 3 trainees.

### 5. Ranges and depth

- [ ] Multi-lab ranges with pivoting; Traffic tab (HTTP-aware sidecar logging).
- [ ] External-pack importer; first packs per catalogue §4; Lab Studio (validation badges, schema-aware
      editor, *Test lab*) — only once the Phase 2 policy proxy is in place and tested (D0-15 rule).
- [ ] Hardening: gVisor option where `runsc` exists; allowlisting egress proxy if egress labs are approved
      (T-5.5).

### 6. Release

- [ ] Final threat model.
- [ ] Images on a registry with digests (and signatures) — only once Cameron says to push; tagged releases
      and a CHANGELOG.
- [ ] Docs, a demo GIF and the README (with the OWASP non-affiliation line if packs ship).

## Phase 0 decisions (decided 2026-11-27)

| ID | Question | Decision |
|---|---|---|
| D0-1 | Stack | FastAPI / Python 3.12 (as recommended) |
| D0-2 | Orchestration | Compose CLI + generated override through the socket proxy, measured grants, **no buildx** in the API image (as recommended) |
| D0-3 | Access model | v2 as recommended, **plus**: each sidecar's HAProxy listener bound to its own edge-network IP; connections only from Traefik's static edge IP; sidecars `cap_drop: ALL` + read-only root so a compromised sidecar can't pose as Traefik; an isolation test for it |
| D0-4 | Control-plane origin and auth | **Changed:** lab ports on `127.0.0.1:492xx` share the UI's host, and cookies ignore ports, so **no cookie auth**: per-origin session token (memory or `sessionStorage`) in an `Authorization` header; short-lived single-use tickets for the terminal WebSocket and the SSE stream; UI on a configurable non-default port, not 80. A separate loopback IP for lab ports only if a spike shows it's better |
| D0-5 | Phase 1 users | Single user with a login (as recommended) |
| D0-6 | Phase 1 labs | `acme-shop-sqli`, `cachecade-redis`, `skyforge-ssrf` (as recommended) |
| D0-7 | Built-in catalogue | **All 15**, including `fileferry-legacy` (the only network-service lab). Propose an infra suite for Sero (catalogue.md §2.1); Windows/WinRM targets stay outside IAV as VMs |
| D0-8 | Phase order | Swap Phases 2 and 3 (as recommended) |
| D0-9 | Tooling | Yes: IAV becomes the accuracy-lab runtime; propose `cwe: []` and a parameter field for `finding.v1` (as recommended) |
| D0-10 | HMAC flags in Phase 1 | Yes (as recommended) |
| D0-11 | Labs needing egress | Disabled until Phase 5 (as recommended) |
| D0-12 | OWASP tags | Edition-qualified (as recommended) |
| D0-13 | Wireframe direction | Cameron reviews the wireframes and answers ux.md's questions separately; Phase 1 builds on the current direction |
| D0-14 | External packs | Order per catalogue.md §4; reject NodeGoat, DVWS-node, RESTaurant, vAPI (as recommended) |
| D0-15 | Body-inspecting policy proxy | Phase 2, **plus a hard rule**: no lab definition from outside the repo (Lab Studio, pack import, uploads) until the proxy is in place and tested |

## Phase 1 decisions (1A review, 2026-11-27)

| ID | Question | Decision |
|---|---|---|
| D1-1 | D0-15's "Phase 2" after the D0-8 swap | New Phase 2, **on condition** that the policy proxy is Phase 2's first item and is in and tested before containerised scanner runs (a scanner image is a container definition from outside the repo) |
| D1-2 | Lab TCP range inside Windows' dynamic range | Move it: chosen from `netsh … excludedportrange` and clear of every excluded block (→ 41200–41299); an `iav up` preflight names any conflicting range |
| D1-3 | Local image names | `localhost/iav-lab-<lab>-<svc>:<version>` and `localhost/iav-<component>:dev` (as recommended) |
| D1-4 | Separate loopback IP for lab ports | Not now, because sessions aren't cookies. Confirm login sets no cookie; a 1C test shows a page on a lab port can't obtain or use the session or call the API |
| D1-5 | UI dev server | **Changed:** allow a Vite dev server through a dev-only allowed-origin list — an env var, off by default, never set in the shipped image, with a warning banner while it's on (fast UI iteration for the UX work) |
| D1-6 | Phase labels on disabled nav items | Instances → 1B, Settings → Phase 3 (as recommended) |
| D1-7 | Commit 1A | One local commit after the review; no push |

## Phase 1 decisions (1B review, 2026-11-27)

| ID | Question | Decision |
|---|---|---|
| D1-8 | Skyforge metadata address | Keep the hostname `metadata.skyforge.internal`; skyforge's ground truth must not assume a scanner probes `169.254.169.254`. Phase 2 adds an out-of-band callback catcher on the suite network |
| D1-9 | Redis for `cachecade-redis` | **Valkey now** (BSD-3-Clause), not 7.2-then-Valkey; check that Nuclei and the Kanine/Sero checks still identify it as Redis-protocol and record the result. Real Redis versions only for infra-suite labs that test version detection, decided per lab |
| D1-10 | tmpfs over image-declared volumes | Confirmed; **every tmpfs gets a size cap and counts in the memory capacity check** |
| D1-11 | Flags in environment variables | Accepted for Phase 1. **Before any hosted or multi-user mode, flags must not travel in environment variables** (`docker inspect` exposes them) — CLAUDE.md |
| D1-12 | CSP-safe Radix scroll lock | Confirmed |
| D1-13 | Commit 1B | One local commit; no push |

## Phase 1 decisions (1C review, 2026-11-27)

| ID | Question | Decision |
|---|---|---|
| D1-14 | Valkey 9.1.3 carries CVE-2026-130822 (fixed in 9.1.4, released 2026-11-18) | Move cachecade to **Valkey 9.1.4 on or after 2026-12-02**. Until then the CVE is **incidental** ground truth (an `allow` entry), so a scanner reporting it isn't counted as a false positive |
| D1-15 | Scoring the Valkey banner trap | Agreed. Phase 2 gives every finding **three outcomes: matched, false positive, tolerated/incidental**. Banner-only findings at `possible` on a known compatibility banner are tolerated; the same claim at `probable` or `confirmed` is a false positive |
| D1-16 | Matching keys | **Normalised CVE/CWE first; a per-scanner rule-ID → expected-finding mapping only as a fallback** (rule-ID-only matching ties ground truth to every scanner's rule names and versions). Checked first: Nuclei CVE templates use the CVE as template ID (4,877 / 4,879 in v10.5.3) and most carry `classification.cve-id`/`cwe-id`; the four Redis Lua CVE templates have no `classification`, so the adapter also reads a CVE-shaped template ID |
| D1-17 | Nuclei templates volume | Agreed: kept local until Phase 2 decides how containerised scanners get templates; **each run's metadata records the nuclei-templates release** |
| D1-18 | First push | Agreed (branch `phase-1`, PR into `main`, merge only when all three jobs are green), after: a review of every screenshot under `docs/` for machine details; workflow hardening (`permissions: contents: read`, actions pinned to full SHAs, `pull_request` only, Dependabot for Actions); and the first Linux-runner failures reported as findings, not retried as flakes. Cameron adds the `IAV_PRIVATE_TERMS` secret and read-only Actions first, then gives the go |
| D1-19 | Commit 1C | One local commit; no push |

## Decision log

Newest first. Each entry is dated and says who decided.

- 2026-11-29 (Cameron, F4 from the CI run after the push review): go with
  `com.docker.network.bridge.gateway_mode_ipv4: isolated` on every IAV internal network (each lab network,
  `iav-app`, `iav-ctl`, `iav-edge`). Also: `enable_ipv6: false` explicitly on all IAV networks; `doctor` and
  `up` refuse to start on Docker Engine below 28 with a clear message; the test is deterministic — it starts
  its own canary listener on the host on all addresses, asserts that labs and sidecars can't reach it on any
  port and that the host itself can (positive control), and doesn't rely on what the runner has listening;
  F4 goes into security-model.md as a found-and-closed threat, and F4 and F2 into the review doc in the same
  commit; `iav lab test` and the full integration suite run locally before pushing. F2: Cameron added
  `IAV_PRIVATE_TERMS` with `gh secret set`; OK to rerun only the secrets job to confirm it's non-empty
  without printing it. Stop when all three jobs are green; Cameron merges, then the agent sets `main`'s
  branch protection with `gh` and shows the rules.
- 2026-11-29 (Cameron, push review): the noreply address stays. F1 go: the preflight tells apart (a) something
  listens on the port — FAIL, naming the process where possible; (b) permission denied but nothing listens —
  PASS, noting that Docker publishes the port as root; (c) rootless Docker (from `docker info`) — FAIL with an
  explanation, since it can't publish ports below 1024 by default; each case unit-tested, CI stays on port 80.
  The lab subdomain HTTP port is configurable (default 80) and the UI's lab URLs follow it. F2: Cameron added
  the `IAV_PRIVATE_TERMS` secret; the next run confirms it reaches the job without printing it. F3 fine.
  Joystash and Fogwick accepted, and all four proposals: Quokka Rides → **Numbat Rides**, Invoicer →
  **Tallycrate**, OrbitQL → **OrreryQL**, DocuVault → **Folderwell** (catalogue, wireframe data, ground-truth
  drafts). New CLAUDE.md rule: after any scripted doc edit, check `git diff --stat` for unexpected deletions
  before committing. Update the PR description, push to `phase-1`, report the CI run and stop when all three
  jobs are green; Cameron merges, then the agent sets `main`'s branch protection with `gh` and shows the rules.
- 2026-11-28 (Cameron, first-push go): go for D1-18 with three changes first — (1) rewrite the four unpushed
  commits (Phase 0, 1A, 1B, 1C) so author and committer are Cameron's GitHub noreply address, keeping dates and
  messages, leaving the two commits already on origin alone, and set the same address in the repo's local git
  config; rerun the full-history gitleaks scan; (2) restore `push: branches: [main]` and `workflow_dispatch`
  with the same read-only permissions, so `main` gets a CI result after every merge (README badge); (3) S2: no
  real product names next to invented scores in wireframe fixture data — a fictional scanner instead. Then push
  `main` to a new `phase-1` branch, open the PR into `main` and report the first CI run as findings. After the
  PR: S3 — rename CacheCade and Skyforge, web-check all 15 lab names for collisions with notable tech products
  or games and propose renames for other hits; commit the renames to `phase-1` before the merge and rerun
  `iav lab test`. S1 later, as proposed; S4 left as is. `IAV_PRIVATE_TERMS` secret added and Actions set to
  read-only by Cameron.

- 2026-11-27 (Cameron, 1C review): outside IAV, every git command uses `git --no-optional-locks`, so it never
  writes `.git/index` (CLAUDE.md).
- 2026-11-27 (Cameron, 1C review): first push (D1-18) agreed with additions — review every screenshot under
  `docs/` for the username, user paths, LAN addresses or hostnames and propose fixes (gitleaks doesn't scan
  images); harden the workflow (top-level `permissions: contents: read`, actions pinned to full commit SHAs,
  `pull_request` only — never `pull_request_target` — and Dependabot for GitHub Actions); expect the Linux
  runner to differ from Docker Desktop and report its first failures as findings rather than retrying them as
  flakes. Then commit 1C (D1-19), rerun the full-history gitleaks scan and stop; Cameron adds the
  `IAV_PRIVATE_TERMS` secret and sets Actions to read-only, then gives the go for the `phase-1` branch and PR.
- 2026-11-27 (Cameron, 1C review): D1-14 move to Valkey 9.1.4 on or after 2026-12-02 and record the CVE as
  incidental until then. D1-15 agreed, with three outcomes per finding in Phase 2 (matched, false positive,
  tolerated/incidental). Phase 2 adds Trivy or Grype on every lab image at its pinned digest in CI, recorded as
  incidental ground truth. D1-16 check before deciding: match on normalised CWE/CVE first, a per-scanner
  rule-ID mapping only as a fallback (checked: see the D1-16 row). D1-17 agreed, with the nuclei-templates
  release in each run's metadata. D1-19 commit 1C.

- 2026-11-27 (Cameron, 1B review): plan and build 1C (CI with solvers, the isolation and deny tests, the
  schema pytest) and stop at its review, with a recommendation for the first push to GitHub (what goes up,
  which branch, what CI must show green first). Don't push.
- 2026-11-27 (Cameron, 1B review): redactions — replace the Windows username in paths (`%USERPROFILE%` or
  `<user>`), replace the Wi-Fi LAN and WSL subnets with placeholders, remove the two `/owa` lines; keep the CPU
  and RAM details; amend the two local commits as proposed. Guard against recurrence: a pre-commit hook and a CI
  step run gitleaks and fail on the Windows username or on private-LAN subnet patterns outside the IAV ranges
  (10.212/16, 10.213/16).
- 2026-11-27 (Cameron, 1B review): D1-8 keep the hostname, ground truth mustn't assume `169.254.169.254`
  probing, and Phase 2 gets an out-of-band callback catcher (e.g. self-hosted interactsh — MIT per its README)
  reachable by labs and scanners on the suite network, because without it blind SSRF, blind XXE and
  Log4Shell-style checks can't fire and would count as false negatives caused by the lab. D1-9 move cachecade to
  Valkey now and record whether Nuclei and Kanine/Sero still see Redis-protocol; real Redis versions only for
  infra-suite labs testing version detection, per lab. D1-10 confirmed, plus a size cap on every tmpfs counted
  in the memory check. D1-11 accepted for Phase 1, with the rule that flags leave environment variables before
  any hosted or multi-user mode. D1-12 confirmed. D1-13 commit 1B as one local commit.
- 2026-11-27 (Cameron, 1A review): before anything is ever pushed, scan the Phase 0 and 1A commits for machine
  details (user path, LAN subnet, hostnames, process names, the `/owa` probe logs, credential files) and
  propose redactions; both are local commits, so fixes **amend** them rather than adding fix commits. Don't
  push.
- 2026-11-27 (Cameron, 1A review): optional hardening — set `net.ipv4.ping_group_range="1 0"` on sidecars to
  disable unprivileged ICMP, if it doesn't break anything. 1C adds isolation tests that labs and sidecars
  can't reach Traefik's API.
- 2026-11-27 (Cameron, 1A review): UI stack — keeping the wireframe CSS instead of Tailwind is fine, but no
  hand-rolled interactive components: from 1B, Radix primitives for dialogs, menus, tabs, popovers and the
  command palette, and TanStack Query for server state.
- 2026-11-27 (Cameron, 1A review): D1-1 agreed with a condition (policy proxy first in Phase 2, before
  containerised scanner runs); D1-2 agreed (new range from `netsh … excludedportrange`, clear of every
  excluded block, plus an `iav up` preflight that names a conflicting range); D1-3 agreed; D1-4 agreed (confirm
  login sets no cookie; 1C test that a lab-port page can't obtain or use the session or call the API); D1-5
  **not agreed** — allow a Vite dev server through a dev-only allowed-origin list (env var, off by default,
  never in the shipped image, warning banner while on); D1-6 agreed. Commit 1A as one local commit, then plan
  and build 1B and stop at its review with screenshots.
- 2026-11-27 (Cameron): Phase 1 is built in three slices — 1A stack + login + `acme-shop-sqli` end to end
  from the UI; 1B the other two labs, TTLs, reaper, linter, HMAC flags; 1C GitHub Actions CI (solvers,
  isolation and socket-proxy deny tests, the schema-check pytest). Stop for review after 1A with screenshots.
- 2026-11-27 (Cameron): labs ship as prebuilt images pinned by digest (the API can't build). Add a host-side
  dev command (`iav labs build`) that uses the local Docker, and a CI job that builds the lab images. **Don't
  push to any registry until Cameron says.**
- 2026-11-27 (Cameron): Docker's default address pools cap user networks (verified: 29 on this machine,
  environment.md §6). Allocate an explicit subnet per instance from a configurable private range, check the
  range against host routes and VPNs, and make the capacity guard count networks (Phase 1).
- 2026-11-27 (Cameron): D0-15 — the body-inspecting policy proxy lands in Phase 2. Hard rule (CLAUDE.md): no
  lab definition may come from outside the repo (Lab Studio, pack import, uploads) until the proxy is in place
  and tested.
- 2026-11-27 (Cameron): D0-13 — Cameron reviews the wireframes and answers ux.md's open questions separately;
  Phase 1 builds on the current direction.
- 2026-11-27 (Cameron): D0-7 — keep all 15 labs, including `fileferry-legacy` (the only network-service
  lab). Propose an infra suite for Sero: an outdated-distro host with SSH credentials for authenticated
  package checks, old OpenSSH and nginx banners, a weak TLS endpoint, and fully patched control hosts.
  Windows/WinRM targets stay outside IAV as VMs.
- 2026-11-27 (Cameron): D0-4 — no cookie auth: cookies ignore ports, so with lab HTTP on `127.0.0.1:492xx`
  the browser would send an IAV session cookie to every lab, and SameSite doesn't help (same site). The
  session token stays per-origin (memory or `sessionStorage`) and goes in an `Authorization` header;
  short-lived single-use tickets for the terminal WebSocket and the SSE stream; the UI on a configurable
  non-default port, not 80. A separate loopback IP for lab ports only after a spike shows it's better.
- 2026-11-27 (Cameron): D0-3 — v2 access model accepted, plus: bind each sidecar's HAProxy listener to its
  edge-network IP only, accept connections only from Traefik's static edge IP, and run sidecars with
  `cap_drop: ALL` and a read-only root filesystem so a compromised sidecar can't spoof Traefik's IP; add an
  isolation test for this. CLAUDE.md gains the invariants "only `iav-edge` publishes ports" and "the API image
  has no buildx".
- 2026-11-27 (Cameron): accepted as recommended — D0-1 (FastAPI/Python 3.12), D0-2 (Compose CLI + generated
  override via the socket proxy, measured grants, no buildx), D0-5 (single user with a login), D0-6
  (`acme-shop-sqli`, `cachecade-redis`, `skyforge-ssrf`), D0-8 (swap Phases 2 and 3), D0-9 (IAV becomes the
  accuracy-lab runtime; propose `cwe` and a parameter field for `finding.v1`), D0-10 (HMAC flags in Phase 1),
  D0-11 (egress labs disabled until Phase 5), D0-12 (edition-qualified OWASP tags), D0-14 (packs order; reject
  the four "neither" packs).
- 2026-11-27 (Cameron): Phase 1 turns the Phase 0 schema check into a pytest that CI runs (Phase 1 criteria).
- 2026-11-27 (Cameron): edit `docs/spec.md` to quote the draft `lab.yaml`'s `name:` value
  (`"Acme Shop: login bypass"`), which wasn't valid YAML unquoted. First approved change to the spec; the
  spec header and CLAUDE.md now say the spec changes only through approved, logged edits.
- 2026-11-27 (Cameron): install `jsonschema` and `PyYAML` into a throwaway venv in Claude's scratch folder
  for the Phase 0 schema check, and record their versions; don't add them to the repo yet.
- 2026-11-26 (Cameron): install Docker Desktop (WSL2 backend) on the workstation now; the Phase 0 docs
  continue meanwhile and the networking spike runs once `docker info` works.
- 2026-11-26 (Cameron): clone `cwsecur1ty/IAV` into `%USERPROFILE%\IAV`; no push, no remote changes.
- 2026-11-26 (Cameron): flesh out IAV into a Docker-based web platform that spins up isolated, intentionally
  vulnerable mini-environments for benchmarking and training. Examples: mini CTFs, fake web apps, databases.
  It needs a strong UI/UX, and a Claude Code agent builds it.
- 2026-04-05 (Cameron): created the repo, for purposefully vulnerable web apps hosted locally to test
  self-developed security tools. MIT licence.
