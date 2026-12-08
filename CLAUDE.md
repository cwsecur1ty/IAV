# IAV (IAmVulnerable) — agent instructions

IAV is a local, Docker-based platform that launches isolated, intentionally vulnerable labs for **training**
and for **benchmarking security scanners** (Kanine and Sero first). The spec is [docs/spec.md](docs/spec.md);
the other docs in `docs/` refine it, and [docs/roadmap.md](docs/roadmap.md) holds the phase status and the
decision log.

## Principles (non-negotiable)

1. **Labs are contained by default.** Labs are vulnerable on purpose; the host is not.
   - The linter rejects any lab using: privileged mode; host network, PID, IPC or UTS namespaces; host bind
     mounts; `docker.sock`; devices; capabilities outside the allowlist; missing resource limits.
     The full rule list is [docs/lab-format.md](docs/lab-format.md) §4 — keep code and doc in step.
   - Defaults: `cap_drop: [ALL]`, `no-new-privileges`, read-only root filesystem where the lab allows it,
     CPU/memory/PID limits, an internal network with no egress.
2. **Nothing is on the internet.** Control plane and instances bind to 127.0.0.1 by default. Any other
   binding is an explicit admin setting with a persistent warning banner. A login is required from Phase 1.
3. **Every lab has ground truth.** Every built-in lab ships a solver that captures every flag, a list of
   expected findings, and (if benchmark-ready) a list of things a scanner must not report. CI runs every
   solver; a lab whose solver fails is broken.
4. **Everything is fictional.** Invented brands and people, Faker data, RFC 2606 domains, RFC 5737 IPs. No
   real company branding, credentials or PII, no real malware, no lookalikes of real login pages.
5. **Licences are respected.** External vulnerable apps are pulled from their official images and only
   vendored if their licence allows it. Never copy GPL/AGPL source into this MIT repo. Each pack records its
   licence and attribution ([docs/catalogue.md](docs/catalogue.md) §3).
6. **Only IAV gets attacked.** Solvers, scanners and the attack box target IAV instances only. Labs and the
   attack box have no internet access by default.
7. **Everything is pinned and reproducible.** Images pinned by digest; labs versioned with semver; benchmark
   runs record lab versions and image digests.

## Security invariants for code

- The API is the **only** client of the Docker socket (through the socket proxy). The socket never reaches a
  lab, the attack box, Traefik or the browser. Traefik uses the file provider, not the Docker provider.
- **Only `iav-edge` (Traefik) publishes host ports**, always on the configured bind address (127.0.0.1 by
  default), and it is the only container on a non-internal network. Labs, sidecars, the API and the socket
  proxy publish nothing; the edge network is `internal` (D0-3).
- **The API image has no buildx** — docker CLI + compose plugin only (spike d-5: buildx bypasses `BUILD=0` by
  creating a privileged builder). The API never builds images; labs ship as prebuilt images.
- **Hard rule (D0-15): no lab definition may come from outside the repo** — no Lab Studio, pack import or
  uploads — until the body-inspecting policy proxy is in place and tested.
- Sidecars bind their listeners to their own edge-network address, accept connections only from Traefik's
  static edge address, and run with `cap_drop: [ALL]`, `no-new-privileges` and a read-only root (D0-3).
- No IAV network uses Docker's default address pools: every network gets an explicit subnet from the
  configured ranges ([docs/architecture.md](docs/architecture.md) §5.1).
- Every IAV network sets `enable_ipv6: false`, and every internal one also sets
  `com.docker.network.bridge.gateway_mode_ipv4: isolated`, so the host has no address on it (push review F4:
  `internal` alone still lets a lab reach host services through the gateway). Docker Engine 28+; L-N09 enforces it
  on lab networks.
- Lint the **normalised** `docker compose config` output of lab + variant + generated override before any
  container is created, and run exactly that document. Never skip the linter, including in tests and dev mode
  (dev mode only relaxes digest pinning and `build:`).
- Generate compose overrides with a YAML serializer, call subprocesses with argv lists (never a shell), and
  run `docker compose` with a scrubbed environment.
- Never log flags, secrets (setup code, tokens, tickets) or the normalised compose output's environment values.
- **Flags in environment variables are a Phase 1 compromise only** (D1-11): `docker inspect` shows them to
  anyone with Docker access, and healthcheck/`exec` processes inherit them. Before any hosted or multi-user mode,
  flags must not travel in environment variables.
- Every tmpfs IAV mounts or a lab declares has a size cap, and the capacity guard counts it (D1-10).
- Treat lab pages as hostile ([docs/security-model.md](docs/security-model.md) T-1.3, D0-4): **no cookie
  auth** — lab ports share the UI's host and cookies ignore ports. The session token stays per-origin
  (`sessionStorage`) and travels in `Authorization: Bearer`; WebSocket and SSE use short-lived single-use
  tickets; `Host` allowlist on every request and `Origin` check on every state change; no CORS.
- The only extra allowed origins come from `IAV_DEV_ORIGINS` (the Vite dev server, D1-5): off by default,
  **never set in the shipped image** or in `deploy/compose.yaml` defaults, loopback origins only, and the UI
  shows a warning banner while it's on.
- Never push images to any registry until Cameron says so.

## How to work

- **One phase at a time.** Work only on the current phase in [docs/roadmap.md](docs/roadmap.md). Stop at its
  gate with a handover (what changed, which checks you actually ran with their real results, open decisions).
- **Never decide** scope, licensing, network-safety or naming questions yourself: write them up with a
  recommendation and stop. Record decisions in the roadmap's decision log only after Cameron makes them.
- **Report honestly.** Say which commands you ran and paste their real output. "Not run" is a valid result;
  a guessed result is not.
- **Git:** you may push new branches and open PRs into `main` whenever work is ready (Cameron's standing
  permission, 2026-11-29). **Never merge, never force anything, never change remotes**, and never change repo settings,
  rulesets or secrets without asking (one exception, already approved: `main`'s ruleset after PR #1 is merged).
  Commit only when asked. Before anything
  is ever pushed, the local commits get a redaction scan for machine details (Cameron approves the fixes,
  which amend the local commits rather than adding fix commits). The pre-commit hook
  (`git config core.hooksPath tools/git-hooks`) and CI run gitleaks with `.gitleaks.toml`: no Windows user
  paths (write `%USERPROFILE%` or `<user>`), no private-LAN addresses outside the IAV ranges, no secrets.
- **GitHub CLI accounts:** only ever act as `cwsecur1ty`. Never run `gh auth switch`, and never use the
  `ChairAppOfficial` account, in any repo (2026-11-29).
- **Scripted doc edits:** after any scripted edit to docs (a regex, a script, a bulk rename), run
  `git diff --stat` and check for unexpected deletions before committing — a deletion count far above the
  insertions means the script dropped text (push review, after a script truncated `phase-1c-review.md`).
- **Mutation tests:** never mutate a real file in place, not even with a backup. Copy what the test needs into a
  fresh temp directory **outside the repo** (Claude's scratchpad), mutate the copies there, and delete the
  directory afterwards. The repo's files are only read, so a crash can't leave the repo dirty (2026-11-29, after
  a crash during the finding.v1 schema-copy mutation test).
- **Git outside IAV** (e.g. `%USERPROFILE%\Tooling`, which we may read but never modify): every git command
  uses `git --no-optional-locks …` (also `status`, `log`, `diff`), so it never writes `.git/index` (1C review).
- **UI:** the wireframe CSS (`web/src/styles/wire.css`) instead of Tailwind; **no hand-rolled interactive
  components** — Radix primitives for dialogs, menus, tabs, popovers and the command palette, TanStack Query
  for server state (decided at the 1A review).
- **Disagreeing with the spec** is fine — say so in the relevant doc and at the gate; don't quietly change it.
  `docs/spec.md` changes only for a specific edit Cameron approves, recorded in the decision log.

## Environment

- Cameron works on **Windows 11 + PowerShell 5.1 + Docker Desktop (WSL2 backend)**. Give commands in
  PowerShell syntax with `npm.cmd`, `npx.cmd` and `.\` paths. Chain with `;` / `if ($?) { … }`, not `&&`.
- **CI runs on Linux** (GitHub Actions, `ubuntu-latest`): scripts that CI runs must be portable (Python or
  POSIX sh), and paths must not assume Windows.
- `*.iav.localhost` resolves to loopback in browsers and `curl.exe`, but **not** through the Windows resolver
  (PowerShell, Python, sqlmap…) — host-side tools use `127.0.0.1:<port>` ([docs/environment.md](docs/environment.md)).
- The UI is at `http://127.0.0.1:8470` by default (`IAV_UI_PORT`); lab browser URLs use `IAV_LABS_HTTP_PORT`
  (default 80) and tool ports come from `IAV_PORT_FIRST`–`IAV_PORT_LAST` (default 41200–41299, below Windows'
  dynamic range and clear of its excluded blocks; D1-2).
- Shells started before Docker Desktop was installed lack it on `PATH`:
  `$env:Path = "$env:ProgramFiles\Docker\Docker\resources\bin;$env:Path"`.
- Smart App Control may block some locally built binaries; run those builds/tests inside WSL2 or a container
  and say which environment a result came from.

## Map

| Path | What |
|---|---|
| `docs/spec.md` | The original spec, verbatim |
| `docs/architecture.md` | Stack and orchestration decisions |
| `docs/lab-format.md`, `schemas/lab.v1.json` | Lab manifest, compose conventions, linter, solver contract, ground truth |
| `schemas/vendor/` | Copies of schemas others own, never edited here: finding.v1 (Tooling's; benchmark §6.1) |
| `docs/security-model.md` | Threat model with phase per mitigation |
| `docs/catalogue.md` | Built-in labs and external packs (with licences) |
| `docs/benchmark.md` | Matching, scoring, adapters, CLI/CI |
| `docs/ux.md`, `docs/wireframes/` | UX rationale and static wireframes |
| `docs/environment.md` | Recorded environment and spike results |
| `docs/api.md` | HTTP API contract (SPA and CLI) |
| `api/` | FastAPI control plane (`iav_api/`; benchmark runs, the finding.v1 adapter, matcher and scoring in `iav_api/bench/`), its Dockerfile and pytest suite |
| `web/` | React + TypeScript SPA (built into the API image) |
| `deploy/` | The Compose stack (`compose.yaml`), the edge (Traefik) and sidecar (HAProxy) images |
| `labs/<id>/` | Built-in labs: `lab.yaml`, `compose.yaml`, `src/<service>/`, solver, writeup |
| `tools/iav/`, `iav.ps1` | Host CLI: `up`, `down`, `status`, `doctor`, `setup`, `setup-code`, `login`, `labs build`, `lab test`, instance commands, `logs`, `bench` (run, submit, status, report, end) |
| `deploy/solver/` | The `iav-solver` image lab solvers run in (lab-format §6) |
| `tests/integration/` | Integration tests against a live stack: isolation, socket-proxy deny, browser isolation, exposure, gate screenshots |
| `.github/workflows/ci.yml`, `tools/ci/` | CI: gitleaks, ruff + pytest + tsc, image builds, `iav lab test`, integration tests; `tools/ci/integration_local.py` runs them locally on a throwaway data volume and account |
| `.gitleaks.toml`, `tools/git-hooks/` | Secret and machine-detail scanning (pre-commit hook and CI) |
| `spikes/` | Throwaway experiments — never imported by product code |
