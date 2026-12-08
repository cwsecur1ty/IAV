# Roadmap

Each phase ends at a **gate**. The build agent (`.claude/agents/iav-dev.md`) stops there with a handover, and
Cameron approves the gate before the next phase starts. Phases and gates come from [spec.md](spec.md);
acceptance criteria are added here. Phase order follows decision D0-8 (benchmark mode before the catalogue and
workspace polish).

## Status

| Phase | State | Gate | Evidence |
| --- | --- | --- | --- |
| 0. Design and decisions | **Done** — gate approved 2026-11-27 (decision log) | Cameron picks the stack, access model, catalogue and wireframe direction | `docs/*.md`, `schemas/lab.v1.json`, `docs/wireframes/`, `spikes/networking/` + `results/` |
| 1. Walking skeleton | **Done** — closed 2026-11-29: PR #1 merged into `main` with a merge commit (`cef8d6e`, Cameron), all three CI jobs green; `main` protected by a repository ruleset. Slice 1A **approved** 2026-11-27 and committed ([phase-1a-review.md](phase-1a-review.md)); slice 1B **approved** 2026-11-27 and committed ([phase-1b-review.md](phase-1b-review.md)); slice 1C **approved** 2026-11-27 and committed ([phase-1c-review.md](phase-1c-review.md)); **first push** 2026-11-28 to branch `phase-1` with a PR into `main` (first CI run: [phase-1c-review.md](phase-1c-review.md)); push-review fixes on `phase-1` 2026-11-29; F4 (labs reached host services through the gateway, found by CI) closed on `phase-1` 2026-11-29 | CI green, solvers pass, screenshots, a connection from another host is refused | — |
| 2. Benchmark mode | **Approved** 2026-11-29: the slice plan with Tooling's C0 inputs and Cameron's answers; 2A starts once PR #2 is merged. **Benchmark boxes** approved 2026-12-06 ([benchmark-boxes.md](benchmark-boxes.md)): slices B1, B2a and B2b slot in between the Phase 2 slices. **2A at its gate** ([phase-2a-review.md](phase-2a-review.md)) | Cameron reviews the first **Nuclei and ZAP** accuracy reports (changed and confirmed 2026-11-29). Kanine's first scored run is a milestone in 2B | — |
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
- [x] A connection to the UI and to a lab's TCP port **from another host is refused** (tested from a second
      device; result recorded with the WSL networking mode — NAT on this machine). *Same-host half automated
      (`test_exposure.py`); the second-device check is Cameron's (procedure in the 1C review).*
      **PASS, reported 2026-11-29:** from Cameron's phone on the same Wi-Fi, `:8470` (UI) and `:41200` (first
      TCP port) were both refused. WSL networking mode: NAT (no `.wslconfig`, so WSL's default).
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
- [x] F2 closed (2026-11-29): the secrets job reads Cameron's `IAV_PRIVATE_TERMS` Actions secret
      (`3 private term(s) added`, `no leaks found`; [phase-1c-review.md](phase-1c-review.md)).
- [x] **Phase 1 closed** (2026-11-29): PR #1 merged into `main` with a merge commit (`cef8d6e`), so the slice
      history survives. `main` is protected by a repository ruleset as Cameron specified: pull request required,
      the three CI checks required and up to date, no force pushes, no deletion, no bypass list.

### 2. Benchmark mode

Scope: benchmark runs end to end. That covers:

- suites pinned to lab versions and image digests;
- an out-of-band callback catcher per run;
- scanners outside IAV (external mode) or in containers (behind the policy proxy);
- adapters, with finding.v1 1.1 first, and the matcher with three outcomes;
- reports, comparison and triage, and `iav bench`;
- the first accuracy reports.

**Plan status.** Written on 2026-11-29 after reading Tooling's contracts read-only, and approved by Cameron
the same day. It was then revised with the inputs from Tooling's C0 design, and **approved again** the same day
with Cameron's answers and three changes (*Decided* below; decision log). 2A starts once PR #2 is merged.

**Order** (Tooling C0 inputs). `iav bench` with the finding.v1 adapter comes first, then web-core, so Kanine's
first scored run can happen as soon as its finding.v1 1.1 export lands. In Tooling's roadmap that export is
part of its slice 1C and gates IAV's first Kanine run. Sero gets no adapter: it is being ported into Kanine,
and the Kanine platform's services-core runs wait for that port (Tooling's C3b).

**Benchmark boxes** (Cameron, 2026-12-06; [benchmark-boxes.md](benchmark-boxes.md)). More benchmark labs, in
three slices that slot in between the Phase 2 slices, one at a time and never in parallel with one:

```
2A ─► B1 ─► 2B ─► B2a ─► B2b ─► 2C ─► 2D ─► 2E ─► 2F (Phase 2 gate)
```

- B1 (secrets-core): lab 16 (moved here from 2B), plus labs 20 `quillmere-repo`, 21 `pennyloft-spa` and 22
  `hushmoor-decoy`.
- B2a: labs 3 `parcelpost-xss`, 6 `greetcard-ssti` and 5 `folderwell-portal`.
- B2b: labs 4 `pinghub-cmdi`, 7 `tallycrate-xxe` and 9 `tasktide-api`.
- Each slice stops at its own gate.
- Lab specs, framework changes (benchmark-boxes §5, F1–F10) and gates are in the plan.

**First runs** (Cameron, 2026-11-29; lab 22 added 2026-12-06): `web-core` with labs 1, 15, 16 and 22, plus
`services-core` (renamed from `network-services`) with `joystash-redis` (12), the only one of its labs built by
then, and lab 22. Joystash's compatibility-banner rule (D1-15) is what exercises the tolerated outcome. Lab 22,
the decoy lab with no true vulnerabilities, is the precision anchor in every suite.

**Slice 2A — `iav bench` and the finding.v1 adapter.** Built 2026-12-07, at its gate: [phase-2a-review.md](phase-2a-review.md).

- [x] **Runs, external mode** (benchmark §1–2, §6.2).
      - A run pins its suite to lab versions, variants and image digests, and launches the instances.
      - Every exposed service, HTTP included, is published on `127.0.0.1:<port>`.
      - IAV writes `targets.json` and `targets.txt` with the run's id, and accepts findings by `iav bench
        submit` or `POST /api/runs/{id}/findings`.
      - A run has a timeout, and its instances are removed when it ends.
- [x] **Tooling's C0-12.** Tooling allows IAV's external-mode targets (`127.0.0.1:41200-41299`,
      `*.iav.localhost`) as development targets only while an IAV run is active. IAV shows whether a run is
      active, through `iav bench status` and the run id and expiry in the targets file, so Tooling can check.
      The rule itself is Tooling's.
- [x] **finding.v1 1.1 adapter**, the only contract for Kanine and, later, the consolidated platform. There are
      no native Kanine or Sero adapters.
      - It routes on `schema: finding.v1`, reads `schemaVersion` (absent means 1.0) and validates against the
        newest 1.x schema, IAV's copy below.
      - It maps `cwe`, `cves`, `ruleId`, `asset.host`/`port`/`url`, `asset.httpMethod`, `asset.parameter`, the
        detection `method`, `confidence`, `evidence` and `tool.runToken`.
      - 1.0 records still work: they match on CVE, then on rule ID, and their param-level matches are coarse.
      - `method: imported` gets its own breakdown row. IAV's ground truth never lists it in `detectableBy`.
      - Golden tests run on fixtures written for IAV.
- [x] **The finding.v1 1.1 schema, copied into IAV** (Cameron, 2026-11-29).
      - Reviewed first for real examples, hostnames or internal names.
      - A header records the source repo, commit and version, and states that Tooling owns the schema.
        `docs/benchmark.md` records the same.
      - A test fails if the copy and its declared version disagree.
- [x] **Normalised finding, matcher and scoring**, as benchmark §3–5.
      - Keys: CVE/CWE first, rule IDs as a fallback (D1-16).
      - Three outcomes per finding (D1-15).
      - Assignment in two passes: exact matches first, then weaker matches only for entries still unmatched
        (Cameron, 2A review, 2026-12-08; benchmark §4 step 4).
      - A unit test for every classification: TP, coarse TP, duplicate, FP decoy, FP untriaged, tolerated,
        allowed/incidental, out-of-scope and FN.
- [x] **Duplicates** (Cameron, 2026-12-06; benchmark-boxes F6). Findings in the same FP group count as one FP:
      the decoy entry they matched, or for untriaged FPs (service, HTTP method, normalised path, param, primary
      key). Any extra finding in a TP or FP group is a duplicate, and reports show TP and FP duplicates as their
      own metric. Precision and recall use the deduplicated counts. Benchmark §4–5 updated, with tests.
- [x] **HTTP method** (Tooling C0 input). When an expected entry's `location.method` is set, and isn't `ANY`, the
      matcher matches on method + path + parameter, taking the finding's HTTP method from `asset.httpMethod`.
      - finding.v1's top-level `method` is the **detection** method. It is never compared with the HTTP
        method; IAV's normalised finding calls the HTTP one `httpMethod`.
      - A finding with no HTTP method is a **weaker match**: counted, but flagged, and reports show the count
        of weaker matches separately. A finding with a different method doesn't match (Cameron, 2026-11-29).
        This is the same treatment as a finding with no parameter (benchmark §4).
      - Tests on `acme-shop-sqli`'s `POST /login` entry, all with CWE-89 and `username`:
        - `POST /login` is a TP;
        - with no HTTP method, it's a TP counted as a weaker match;
        - `GET /login` doesn't match.
- [x] **`/**` paths and broad CWEs** (Cameron, 2026-11-29; lab-format §14).
      - `location.path` may end in `/**`. The schema documents it and allows `**` only as the last segment and
        never with `param`. A path of only `/**` is rejected: L-M01 says to use a service-level entry, with no
        path (Cameron, 2A review, 2026-12-08).
      - `/.git/**` matches `/.git`, `/.git/` (normalised), `/.git/config` and `/.git/refs/heads/main`. It
        doesn't match `/.gitignore` or `/static/.git/config`.
      - A test on lab 16's ground truth covers each case:
        - CWE-200 at `/.git/config` is a TP for `vcs-exposed`.
        - CWE-200 at `/about`, and a path-less CWE-200 on the same service, end as FP (untriaged).
        - CWE-527 at `/.gitignore` is allowed.
        - CWE-538 at `/.svn/entries` is an FP (decoy).
        - With `--with-controls`, CWE-527 at `/.git/config` on the patched control is an FP (decoy).
- [x] **CLI and reports.** `iav bench run --external`, `submit`, `status` and `report`, with the documented exit
      codes (benchmark §7), and `iav.bench-report.v1` JSON and Markdown.
- This slice launches no scanner container, so it doesn't need the policy proxy (D1-1 as amended 2026-11-29:
  in and tested before any containerised scanner run).

**Slice B1 — secrets-core** (benchmark boxes; after 2A's gate; benchmark-boxes §8).

- [ ] **Framework:** repo locations with commit labels and each instance's label-to-hash map (F1), secret
      kinds (F2), safe twins (F5), the gitleaks and trufflehog adapters (F7), decoy checks and the precision
      anchor (F8), `services[].repos` (F9) and the environment-artefacts list (F10). Each has schema, linter and
      matcher tests.
- [ ] **Design note for Cameron at the slice start** (network safety): how IAV reads each instance's
      label-to-hash map.
- [ ] **`kettlecrest-vcs` 1.0.0**, per catalogue §1.4 (moved here from 2B, 2026-12-06).
      - The per-instance git history is built at start on a size-capped tmpfs (counted by the capacity guard,
        D1-10), with fixed fictional authors and dates.
      - Only placeholders go into IAV's repo, so the gitleaks hook stays clean with no allowlist entry.
      - Two variants: vulnerable, and the soft-404 patched control.
      - The dependency-free solver, ground truth using `/.git/**`, and `iav lab test` 8/8 in CI.
- [ ] **Labs 20 `quillmere-repo`, 22 `hushmoor-decoy` and 21 `pennyloft-spa`**, per benchmark-boxes §4.
- [ ] **Suites:** lab 16 joins `web-core`, beside labs 1 and 15; new `secrets-core` (16, 20, 21, 22); lab 21
      joins `web-core`; lab 22 joins every suite. (`joystash-redis` moves to `services-core` in 2C, with its
      re-pin.)
- [ ] **CI:** lab tests in parallel in the same job, and a nightly full run on `main` with the same read-only
      permissions (benchmark-boxes §7).
- [ ] **Sanity checks**, gitleaks and trufflehog (verification off) on labs 20 and 21, and Nuclei or ZAP on
      labs 21 and 22 in external mode, as benchmark-boxes §3.4. Disagreements are reported as findings, and
      ground truth is never edited to fit a scanner.
- [ ] **Gate:** `iav lab test` results for both variants, ground-truth tables, sanity-check results, CI time,
      and the PR (pushed and opened, never merged). Cameron scans the batch with Kanine.

**Slice 2B — web-core and its callback catcher.**

- [ ] **`kettlecrest-vcs`** moved to B1 (2026-12-06), so `web-core`'s first three labs are ready before 2B.
- [ ] **Callback catcher, per run** (D1-8; Tooling C0 input). An out-of-band server for blind checks, started
      for each benchmark run on IAV's internal network and removed with it. Without it, blind SSRF, blind XXE
      and Log4Shell-style checks can't fire, and would score as false negatives caused by the lab.
      - A self-hosted interactsh server (MIT per its README; re-check at pin time), with no egress and its own
        zone. Proposed: `oast.lab.example.com`, the name Tooling's engine-protocol example already uses.
        Nothing goes to a public interactsh server.
      - **D1-1's condition** (Cameron, 2026-11-29). The catcher runs before the policy proxy exists (2C), so:
        - its definition lives in the repo;
        - its image is pinned by digest;
        - it passes the linter like any lab.
      - **DNS: decided, at Cameron's request.** DNS-based callbacks only work if lab containers use the
        catcher as their DNS server. HTTP callbacks to the catcher's address work without it.
        - **Decided:** in a run, lab containers use the catcher as their DNS server. The generated override
          sets `dns:`, and the linter accepts that only from the override, pointing at the run's catcher.
        - Docker's embedded DNS still answers container names, and the catcher answers only its own zone. So
          every other name still fails, and nothing leaves the run.
        - Interactsh-style payloads (a random subdomain under the zone) then work for both kinds of callback.
      - **Settings for Kanine, without Kanine credentials** (Cameron, 2026-11-29). The catcher never holds Kanine
        admin credentials.
        - **Chosen: IAV publishes the run's catcher settings and Kanine consumes them.** The settings are the
          server address and zone, in the targets file, `iav bench status --json` and the run's API. IAV
          writes nothing to Kanine.
        - Kanine picks its OAST server per run from an admin-managed list, so the address is stable: the zone
          for containerised scanners, and a fixed loopback port on `iav-edge` for external ones. The Kanine
          admin adds it to the list once.
        - Only if Kanine can't consume published settings would IAV write to it, with a token scoped to OAST
          settings only, and that choice would be recorded here. Tooling's run records the server, never its
          token.
      - **Every scanner points at it**, set per scanner and recorded in the run metadata. Nuclei uses
        `-iserver` (never its default public servers), ZAP its OAST add-on (Interactsh service,
        `setInteractshOptions`), and Kanine its per-run OAST setting.
      - It sits here because Fogwick's SSRF (`POST /preview`) is often detected out of band, and without a
        catcher that FN would be the lab's. If Kanine's export lands before the catcher, its first run still
        goes ahead with out-of-band checks recorded as inactive, and the report says so.
- [ ] **Traffic attribution** (Cameron, 2026-11-29). Where a tool sends wire identity's per-run token, the run
      records it and attributes traffic to the run: callbacks at the catcher, and requests IAV sees. Kanine
      sends it in its announced User-Agent, and in quiet mode as markers and probe header names. Traffic
      without the token shows as unattributed.
- [ ] **Design note for Cameron at the slice start** (network safety):
      - how the linter checks the override's `dns:` and the catcher's own definition;
      - where the catcher sits: in external mode it joins the run's instance networks, and on 2D's run network
        it is one more member;
      - the loopback port, and whether the catcher needs a token of its own;
      - where IAV observes requests for attribution, and what those logs keep. They never keep flag values or
        other secrets.
- [ ] **Tests, for both kinds of callback** (Cameron, 2026-11-29).
      - **DNS:** a lab resolves a name under the zone and makes no request. The catcher records a DNS
        interaction against the run.
      - **HTTP:** Fogwick's link preview, pointed at a catcher URL. The catcher records an HTTP interaction
        against the run.
      - A name outside the zone still fails to resolve from a lab.
      - The catcher reaches nothing outside the run: the F4 canary and the egress tests also run from it.
      - Whether Fogwick gains an expected entry that only the catcher can prove is proposed at the slice
        review.
- [ ] **Milestone: Kanine's first scored web-core run**, in external mode, as soon as Tooling's 1C finding.v1
      export lands. Cameron reviews the report, and Tooling's roadmap makes each suite's first report the
      floor. It is not part of IAV's gate.

**Slice B2a — parcelpost, greetcard, folderwell** (benchmark boxes; after 2B's gate; benchmark-boxes §8).

- [ ] Labs 3 `parcelpost-xss`, 6 `greetcard-ssti` and 5 `folderwell-portal`, with a safe twin per expected entry
      and `discoverableVia` on every entry. A design note at the slice start (the XSS bot and its Chromium
      sandbox; how a host-side Nuclei or ZAP runs here).
- [ ] **Gate:** as B1. Sharding the lab tests, with an aggregator job that keeps the required check's name, if
      CI passes about 12 minutes.

**Slice B2b — pinghub, tallycrate, tasktide** (benchmark boxes; after B2a's gate; benchmark-boxes §8).

- [ ] Labs 4 `pinghub-cmdi`, 7 `tallycrate-xxe` and 9 `tasktide-api`; `requiresAuth` and `requiresOob` with
      separate recall (F3); the discovery split from 2B's request observation (F4); `services[].openapi` and
      per-instance `scanAccounts` (F9), published like the catcher settings and never in logs, reports or
      screenshots. A design note at the slice start.
- [ ] **Gate:** as B1, plus the run-config check.

**Slice 2C — policy proxy and the Valkey re-pin** (D0-15; D1-1 as amended 2026-11-29: in and tested before any
containerised scanner run).

- [ ] **Body-inspecting policy proxy** in front of the socket proxy (security-model T-2.4).
      - The API's Docker endpoint becomes the policy proxy. It reads each request body and applies its rules
        before forwarding to the socket proxy, whose grants still apply.
      - Rules: deny a privileged create, host bind mounts (`docker.sock` included), host network/PID/IPC/UTS
        namespaces, capabilities outside the allowlist, devices, published ports on any container but
        `iav-edge`, and a privileged exec.
      - Each rule gets a deny test that sends raw HTTP and asserts 403 (spike d-5).
- [ ] **Positive controls.** Every earlier path still works through the proxy: `iav lab test`, the integration
      suite, the reaper, the reconciler and external-mode runs.
- [ ] **Design note for Cameron at the slice start** (network safety): where the proxy sits (`iav-ctl`), its
      image and language, and what it does with what it can't judge. Proposed: deny on a parse error, an
      oversized body, or an endpoint it doesn't know that carries a body.
- [ ] **D0-15's hard rule** stays until Cameron has reviewed this slice: no lab definition from outside the
      repo.
- [ ] **Valkey re-pin** (D1-14), on or after 2026-12-02. 2C goes to review only once it's in.
      - `joystash-redis` 1.3.0 (a MINOR bump, because ground truth changes) on Valkey 9.1.4, after checking
        the advisories again for anything newer.
      - It moves from `network-services` to `services-core` in the same bump.
      - Its committed decoy password moves to per-instance generation at start (Cameron, 2026-12-06), so
        "nothing secret-shaped committed" holds for every lab.
      - CVE-2026-130822's `allow` entry goes. Proposed: it becomes a decoy for a fixed release, like
        lab-format §11's fixed Redis CVE; Cameron decides at 2C's review.
      - The scanner identification check (catalogue §1.2 #12) and `iav lab test` run again.

**Slice 2D — containerised mode.**

- [ ] **Run network.** Each exposed service joins a run-private internal network, `iav-bench-<run>`.
      - Each service gets a static address from `192.0.2.0/24` and the name `<lab>-<svc>.lab.example.com`
        (benchmark §2). Back-tier services stay on their instance networks.
      - The network follows every IAV network rule: an explicit subnet, `internal`, `gateway_mode_ipv4:
        isolated` and IPv6 off. The address-range check and the capacity guard count it.
      - One run at a time, because there is one `192.0.2.0/24`.
      - Exposed services of different labs can reach each other there. Proposed: accept that for runs
        (security-model §3.4); Cameron decides in this slice's design note.
- [ ] **Scanner definitions** `scanners/<name>.yaml`, launched through 2C's proxy (benchmark §6.2).
      - Each is linted like a lab but allowed `NET_RAW`, with the image pinned by digest.
      - Per-container networks, read-only data volumes from pinned images, and a run-scoped token for pushing
        results.
      - No egress and no host mounts. Each definition carries its catcher setting, with a test that an
        out-of-band check fires at the catcher.
- [ ] **Adapters** for Nuclei JSONL, ZAP JSON and SARIF 2.1.0 (benchmark §6.1), with golden tests. They map
      the HTTP method too.
- [ ] **Run metadata** records each scanner's rule or template release next to its image digest. For Nuclei,
      that's the nuclei-templates release (D1-17), and this slice decides how containerised scanners get
      templates.
- [ ] **Image CVE baseline** (1C review, D1-14).
      - Trivy or Grype runs on every lab image (both Apache-2.0; re-check at pin time; the choice is made at
        the slice start).
      - The results are recorded as incidental ground truth for the digest that actually runs. CI scans the
        images it builds, and a host command does the same locally.
      - The matcher reads the baseline, so a base-image CVE is never a false positive.
      - The scanner DB's date goes into the run metadata.

**Slice 2E — reports, comparison and triage.**

- [ ] **UI.** The Run detail screen, comparison with the previous run, and triage that proposes a lab version
      bump.
- [ ] **CI.** A sample GitHub Actions workflow, and the budget: a suite stays under 4 GB of RAM and 15 minutes on
      `ubuntu-latest` (benchmark §7), at Tooling's default rate limits (wire identity v1 §5).

**Slice 2F — first Nuclei and ZAP runs (the gate).**

- [ ] First runs of **Nuclei** and **ZAP** (MIT and Apache-2.0; both re-checked at pin time) on `web-core`
      (labs 1, 15, 16 and 22) and `services-core` (12 and 22), on the vulnerable variants and with
      `--with-controls`.
      - Both run containerised, pinned by digest, and pointed at the catcher.
      - ZAP covers the web services only. Nuclei's `services-core` run is the one that exercises the tolerated
        compatibility-banner outcome (D1-15): its four Redis CVE templates fire on Valkey's banner (catalogue
        §1.2 #12).
      - The run records the nuclei-templates release (D1-17).
- [ ] A containerised Nuclei and ZAP re-check of the benchmark-box labs, outside the gate's scored scope, with
      disagreements reported as findings (2026-12-06).
- [ ] Cameron reviews the first Nuclei and ZAP accuracy reports. That is Phase 2's gate (changed 2026-11-29;
      open point 2).

**Later, in Tooling's order:** the Kanine platform's services-core runs, once Sero's port into Kanine lands
(Tooling's C3b). Each later Tooling gate re-runs the affected suites.

**Decided** (Cameron, 2026-11-29):

- **First version of the plan.**
  - Nuclei and ZAP prove the pipeline.
  - IAV writes no native Kanine or Sero adapters: finding.v1 stays the only contract.
  - Tooling's own `lab/` and `score.py` are Cameron's to resolve on the Tooling side (Tooling has since
    dropped them), and IAV stays the accuracy lab (D0-9).
  - `network-services` is renamed `services-core` (catalogue §2).
- **Tooling's C0 inputs** (decision log).
  - `iav bench` with the finding.v1 1.1 adapter comes first, then web-core.
  - Kanine's first scored run comes as soon as its export lands.
  - Sero gets no adapter.
  - Method + path + parameter matching.
  - A per-run catcher that Kanine can use.
  - Tooling's C0-12.
- **The revised plan, approved, with these answers:**
  1. **D1-1** is reworded to "in and tested before any containerised scanner run". The condition: the callback
     catcher's definition lives in the repo, its image is pinned by digest, and it passes the linter like any
     lab (2B).
  2. **The gate** stays Cameron's review of the first Nuclei and ZAP reports. Kanine's first scored run stays
     a milestone in 2B.
  3. **services-core:** the Kanine platform's services-core run waits for Sero's port. Nuclei's services-core
     run stays in 2F.
  4. **The finding.v1 1.1 schema is copied into IAV,** after a review for real examples, hostnames or internal
     names. A header and `docs/benchmark.md` record the source repo, commit and version, and that Tooling
     owns it. A test checks that the copy and its declared version agree (2A).
  5. **A finding with no HTTP method,** against an entry that sets one, is a weaker match: counted, but
     flagged, with the count shown separately in reports. A different method doesn't match (2A).
- **Plan changes.**
  - The catcher holds no Kanine admin credentials. IAV publishes the run's catcher settings for Kanine to
    consume, and that is the option chosen (2B).
  - DNS versus HTTP callbacks is decided: lab containers in a run use the catcher as their DNS server, and
    both kinds are tested (2B).
  - The Valkey re-pin is back in a slice (2C).

### 3. Catalogue and workspace

- [ ] All 16 built-in labs (D0-7's 15, plus lab 16 from Phase 2), each passing its solver and its control in
      CI. Folderwell (lab 5) without its `.git` part, which moved to lab 16.
- [ ] Catalogue (grid/table, search, filters), Lab detail sheet, Launch progress (incl. failure state),
      Instance workspace (attack-box terminal over WebSocket exec, opened with a single-use ticket; logs;
      topology). The attack box adds `git` and git-dumper (MIT; re-check at pin time) for lab 16 (catalogue
      §1.4).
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
| D1-1 | D0-15's "Phase 2" after the D0-8 swap | New Phase 2, **on condition** that the policy proxy is Phase 2's first item and is in and tested before containerised scanner runs (a scanner image is a container definition from outside the repo). **Amended 2026-11-29:** "in and tested before any containerised scanner run", on condition that the callback catcher's definition lives in the repo, its image is pinned by digest, and it passes the linter like any lab |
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

- 2026-12-08 (Cameron, 2A review): (1) **Exact matches win.** The matcher assigns in two passes: exact matches
  across all findings first, then weaker matches only for expected entries still unmatched, deterministically.
  A weak match must never take an entry away from a finding that matches another entry exactly. Benchmark §4
  and its tests updated. (2) The environment-artefacts list lands in B1 with lab 22, as planned. (3) The
  finding.v1 schema copy's header keeps the private repo's name out: "Tooling's private repo" plus the path and
  commit is enough. (4) **`/**` on its own is forbidden**: it's a service-level entry in disguise. The linter
  rejects it with a message pointing to a service-level entry (no path), the explicit way to say "anywhere on
  this service". (5) The end-to-end benchmark test must run locally on a throwaway data volume and a throwaway
  account, as CI does, so it never depends on Cameron's account; run it locally before pushing. Order from
  here: CI green on PR #5 → Cameron merges #4 → #5's branch is updated from `main` if the ruleset asks →
  Cameron merges #5 → B1 starts.
- 2026-12-06 (Cameron, benchmark boxes B0 review): plan approved ([benchmark-boxes.md](benchmark-boxes.md));
  everything in its §9 as recommended, except as follows. B0 is fine as a document, with no B build work before
  2A's gate. (B0-1) Order approved: 2A → B1 → 2B → B2a → B2b → 2C → 2D → 2E → 2F, with lab 16 moving into B1.
  (B0-3) Framework changes approved, including the agent's additions: the decoy checks and the
  precision-anchor lab test, the run-config fields, `requiresOob` and the `wordlist` value. (B0-4) Don't match
  repo commits on dates: give each seeded commit a stable label in `lab.yaml`, record each instance's
  label-to-hash map at start with the instance and its runs, and match on the resolved hash; dates can collide,
  and scanners report hashes. (B0-6) The duplicate rule goes into 2A's matcher now. (B0-7) Lab 22 approved, but
  "no TLS" and "cookie without Secure" become a global environment-artefacts list in `docs/benchmark.md`,
  applied to every lab as tolerated and reported as their own count, not a lab 22 exception. (B0-8) For
  sanity checks only: secret scanners run by hand from pinned digests with `--network none`, read-only mounts,
  no extra privileges and `--rm`; that's outside the platform, so D1-1 isn't affected. DAST sanity checks run
  in external mode against the published loopback ports, with Nuclei's interactsh off (`-ni`) until the 2B
  catcher exists; never public OAST servers. (B0-14) trufflehog is fine as a benchmark subject: pull the
  official image by digest; never vendor it, modify it or bundle it into an IAV image; the adapter only parses
  its JSON output; the same rule as the other AGPL packs, recorded in the catalogue's licence table.
  Joystash's committed decoy password moves to per-instance generation at start in its next version bump (the
  2C Valkey re-pin). CI approved: parallel lab tests from B1; if CI passes about 12 minutes, shards plus an
  aggregator job that keeps the required check's name; a nightly full run on `main` with the same read-only
  permissions. Open a docs-only PR with `benchmark-boxes.md` and these decisions, then carry on with 2A.

- 2026-11-29 (Cameron, Phase 2 plan approved with the C0 inputs): (1) D1-1 reworded to "in and tested before
  any containerised scanner run", on condition that the callback catcher's definition lives in the repo, its
  image is pinned by digest, and it passes the linter like any lab. (2) The gate stays Cameron's review of
  the first Nuclei and ZAP reports; Kanine's first scored run stays a milestone in 2B. (3) The services-core
  reading is right; Nuclei's services-core run stays in 2F. (4) Copy the finding.v1 1.1 schema into IAV:
  first review it for real examples, hostnames or internal names; record the source repo, commit and
  version in a header and in `docs/benchmark.md`; state that Tooling owns it; add a test that fails if the
  copy and its declared version disagree. (5) A finding without an HTTP method, against an entry that sets
  one, is a weaker match, counted but flagged, with the count of weaker matches shown separately in reports;
  a different method doesn't match. Plan changes: the catcher must not hold Kanine admin credentials; IAV
  publishing the run's catcher settings for Kanine to consume is preferred, and a token scoped to OAST
  settings only if IAV must write to Kanine, recording which was chosen (the agent chose publishing). 2B
  design: DNS-based callbacks only work if lab containers use the catcher as their DNS server, while HTTP
  callbacks work without it; decide it and test both kinds (the agent decided that lab containers use the
  catcher as DNS). The Valkey 9.1.4 re-pin (on or after 2026-12-02) goes back into a slice (2C). Record it
  all on PR #2; when CI is green Cameron merges it, then the agent starts 2A and stops at its review.
- 2026-11-29 (Cameron, inputs from Tooling's C0 design): fold these into the Phase 2 slice plan, and don't
  build until the plan is approved. (1) The adapter is finding.v1 1.1, which adds `cwe`, `asset.parameter`,
  `asset.httpMethod` and `schemaVersion` (schema and changelog in Tooling's `docs/contracts/`, read-only
  from IAV). (2) Matching: when an expected finding's location sets an HTTP method, match on method + path +
  parameter, using `asset.httpMethod`; finding.v1's own `method` field is the detection method, not the
  HTTP method. (3) Callback catcher: an out-of-band server for blind checks, run per benchmark run on
  IAV's internal network; Kanine picks its OAST server per run from an admin-managed list, so IAV's catcher
  registers there; nothing goes to a public interactsh server. (4) Priority: `iav bench` with the
  finding.v1 adapter first, then web-core, so Kanine's first scored run can happen as soon as its 1C export
  lands; Sero gets no adapter, because it's being ported into Kanine, and services-core waits for that.
  (5) Targets: Tooling allows IAV's external-mode targets (`127.0.0.1:41200-41299`, `*.iav.localhost`) as
  development targets only while an IAV run is active (Tooling's C0-12). The revised plan and its open
  points are in Phase 2 above.
- 2026-11-29 (Cameron, after the PR #1 merge): freeze `docs/spec.md` as the historical Phase 0 spec, with one
  header note saying that `docs/roadmap.md` and this decision log supersede it where they differ (e.g. the
  Phase 2 gate and suite names); otherwise its content stays as is. The wireframe screenshots that still show
  `network-services` are re-rendered whenever the wireframes are next touched.
- 2026-11-29 (Cameron, Phase 2 plan): plan approved, with answers to its open points. (1) Prove the
  pipeline with Nuclei and ZAP first. The Phase 2 gate becomes "Cameron reviews the first Nuclei and ZAP
  accuracy reports". The first Kanine and Sero runs are a separate milestone that starts when Tooling's
  finding.v1 export lands. No native Kanine or Sero adapters in IAV: finding.v1 stays the only contract.
  (2) Cameron resolves Tooling's own `lab/` and `score.py` on the Tooling side; IAV stays the accuracy
  lab. (3) Rename `network-services` to `services-core`. For 2B: Tooling's wire identity v1 sends
  out-of-band payloads only to each tool's configured server, so every scanner must be pointable at the
  callback catcher: Nuclei's interactsh server option, ZAP's OAST add-on, and the Kanine and Sero
  settings. Each run sets this per scanner and records it in the run metadata. Where a tool sends wire
  identity's per-run token, it is used to attribute traffic to the run. (`docs/spec.md` keeps its original
  gate and suite names verbatim; the roadmap and catalogue carry the decisions.)
- 2026-11-29 (Cameron, lab 16 and the ruleset): lab 16 `kettlecrest-vcs` approved, with these answers.
  (1) Folderwell's `.git` flag and finding move into lab 16. (2) The `infra-core` proposals are renumbered
  17–19. (3) Lab 16 is built in Phase 2. The first benchmark runs are `web-core` (labs 1, 15 and 16) plus a
  small `services-core` suite with `joystash-redis` (12): Joystash exercises the tolerated
  compatibility-banner rule (D1-15), and without it the three-outcome scoring ships untested. (4) `/**`
  path matching is approved as an additive change to `iav.lab.v1`, recorded in the lab-format changelog.
  Broad CWEs such as CWE-200 count as a match only when the finding's location falls under the expected
  path, so a generic CWE-200 elsewhere on the service can't become a TP for `.git` exposure, with a test.
  Ruleset: when showing the rules, confirm that the required check names match the workflow's job names
  exactly, and that all three checks show as Required on the follow-up PR, because a mismatch would block
  every PR. Then open the follow-up PR (the Phase 1 close, the day's decisions, lab 16 and the Phase 2
  slice plan) and stop for review.
- 2026-11-29 (Cameron, before the PR #1 merge): standing permission for IAV — the agent may push new branches
  and open PRs into `main` whenever work is ready; never merge, never force-push, and never change repo
  settings, rulesets or secrets without asking, except `main`'s ruleset already approved for after the merge.
  The agent's CLAUDE.md Git-rule rewrite reflecting this is accepted. `gh`: only ever act as `cwsecur1ty`;
  never `gh auth switch`, never the `ChairAppOfficial` account, in any repo (CLAUDE.md). F2: Cameron added
  `IAV_PRIVATE_TERMS` as an Actions repository secret (web UI), then replaced a mistaken term that matched
  111 times in the scanned history; the secrets job then showed 3 private terms and no leaks. Lab 16 requested as a
  proposal only (catalogue §1.4; nothing built before PR #1 merges), plus a later Gitea candidate.
- 2026-11-29 (Cameron, after the F4 run): the agent's four extras are accepted — L-N09 requiring the network
  settings, the network-upgrade fix in `iav up`, the sensitivity control test and the CLAUDE.md invariant.
  Second-device check: PASS (UI `:8470` and TCP `:41200` refused from a phone on the same Wi-Fi). Merge PR #1
  with a **merge commit**, not squash, so the slice history survives. Then protect `main` with a **repository
  ruleset**, not classic branch protection: require a pull request; require the secrets, unit and
  integration checks to pass and be up to date; block force pushes and branch deletion; no bypass list. Then
  close Phase 1 and plan Phase 2's slices: start with the policy proxy and the callback catcher, and fold in
  three-outcome scoring, Trivy/Grype incidental ground truth and the Valkey 9.1.4 re-pin (on or after
  2026-12-02). Read Tooling's current Kanine/Sero contracts (read-only, `git --no-optional-locks`) before
  planning the scanner adapters, because Tooling is consolidating them.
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
