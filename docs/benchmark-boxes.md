# Benchmark boxes: plan (B0)

Status: **approved by Cameron on 2026-12-06, with changes** (§9; roadmap decision log). Nothing here is built
yet. The plan was written the same day, and the sections below have been updated to the decisions: commits in
repo ground truth are matched by label and resolved hash, not by date (F1); "no TLS" and "cookie without
Secure" are a global environment-artefacts list in benchmark.md, not a lab 22 exception (F10); the duplicate
rule goes into 2A's matcher (F6); and the sanity-check rules are as Cameron set them (§3.4).

The workstream was decided by Cameron on 2026-12-06: more benchmark labs. First a secrets suite (git and
gitleaks-style secrets, plus secrets in HTTP responses), then a bigger web/DAST suite, and a decoy lab with no
true vulnerabilities. Sequencing (Cameron): no B work runs in parallel with a Phase 2 slice. The current slice
(2A) is finished first, and the B batches slot in between Phase 2 slices (§2). D1-1 still holds: no
containerised scanner run before the policy proxy (2C) is in and tested.

---

## 1. Current state (2026-12-06)

**Labs.** 3 of the catalogue's 16 are built. All run on `python:3.12-slim` pinned by digest, not the alpine
`iav-base-python` that catalogue §1 proposed.

| # | Lab | Version | Suite tag in `lab.yaml` | `iav lab test` |
|---|---|---|---|---|
| 1 | `acme-shop-sqli` | 1.0.0 | `web-core` | passes in CI, both variants |
| 12 | `joystash-redis` | 1.2.0 | `network-services` (becomes `services-core` with the 2C re-pin) | passes in CI, both variants |
| 15 | `fogwick-ssrf` | 1.1.0 | `web-core` | passes in CI, both variants |

**Lab 16 (`kettlecrest-vcs`)** was approved on 2026-11-29 (catalogue §1.4) and is **not built**. The approved
plan builds it in 2B.

**Suites.** None exists as code. Today a suite is only the `benchmark.suites` tag in each `lab.yaml`
(`web-core`: 1, 15; `network-services`: 12). Nothing pins or runs a suite, because `iav bench` doesn't exist
yet. Planned: `web-core`, `api-core` and `services-core` (catalogue §2). `infra-core` is proposed, not approved.

**Phase 2 slices.** None is done. 2A is in progress on branch `phase-2a` and has:

- the finding.v1 1.1 copy (`schemas/vendor/finding.v1.schema.json`) and its 5-test check
  (`api/tests/test_finding_schema_copy.py`), both untracked;
- the CLAUDE.md mutation-test rule, not yet committed.

There are no runs, adapter, matcher, CLI or reports yet. 2B–2F haven't started.

**CI** (`.github/workflows/ci.yml`; three required checks: secrets, unit, integration):

| Run | Total | Integration job | Lab tests (3 labs × 2 variants) | Integration pytest |
|---|---|---|---|---|
| push to `main`, 2026-11-29 (46300206399) | 5m38s | 4m58s | 2m08s | 1m58s |
| PR #3, 2026-12-03 (47154021214) | 6m11s | 5m30s | 2m16s | 2m22s |

That's about 22 s per lab-variant test (launch, solver, stop), and the tests run one after another. Open PR #3
(the site) adds a fourth job, which isn't a required check.

## 2. Where the batches slot into Phase 2

**Order** (B0-1, approved):

```
2A ─► B1 ─► 2B ─► B2a ─► B2b ─► 2C ─► 2D ─► 2E ─► 2F (Phase 2 gate)
```

Each B slice stops at its own gate, like a Phase 2 slice. Nothing runs in parallel.

- **B1 straight after 2A.** B1 extends what 2A builds: the matcher (repo locations, secret kinds,
  duplicates), the targets file and external mode. Doing it while that code is fresh avoids a second pass.
  It needs nothing from 2B–2D. Secret scanners run on a clone (§3.4), and IAV launches no scanner.
- **Lab 16 moves from 2B into B1**, with the same spec and lab test. `web-core`'s first three labs (1, 15, 16)
  are then ready before 2B. So Kanine's first scored `web-core` run, the 2B milestone, isn't delayed: it
  needs Tooling's export and external mode, not the catcher. The approved plan already allows that run with
  out-of-band checks recorded as inactive.
- **2B before B2.** B2b needs the catcher, for pinghub's and tallycrate's out-of-band entries. It also needs
  2B's per-run request observation, for the discovery split (F4). With 2B first, nothing in B2 is built as
  "pending".
- **B2 before 2C/2D.** Nothing in B2 needs the proxy. Nuclei and ZAP sanity checks run in external mode if a
  host-side scanner works here (§3.4). Otherwise they move to 2D/2F, and the B2 gates report them as not run.

| Needs | B1 | B2a | B2b |
|---|---|---|---|
| 2A: matcher, runs, targets file, external mode | yes | yes | yes |
| 2B: callback catcher | – | – | yes (out-of-band entries) |
| 2B: per-run request observation | – | discovery data only | yes (discovery split) |
| 2C proxy / 2D containerised scanners | – (D1-1) | – | – |

**Changes to the approved Phase 2 plan** (approved 2026-12-06, and made in the roadmap):

1. Lab 16 moves from 2B to B1. 2B keeps the catcher, traffic attribution and the Kanine milestone.
2. Lab 22 (the decoy lab) joins every suite, including 2F's first runs: `web-core` 1, 15, 16, 22 and
   `services-core` 12, 22 (B0-9).
3. 2F adds a containerised Nuclei and ZAP re-check of the B labs, with disagreements reported as findings. The
   gate's scored scope stays as approved, plus lab 22 (B0-9).
4. 2A's matcher gets the duplicate rule (F6, B0-6).
5. 2C's Joystash bump also moves its committed decoy password to per-instance generation at start (§3.1).
6. The roadmap gets a "Benchmark boxes" section with B1, B2a and B2b and their gates.

## 3. Rules for every new lab

Every existing rule holds (lab-format, CLAUDE.md): vulnerable and patched variants, a solver that captures
every flag, a writeup, linter clean with tmpfs size caps, no egress, prebuilt images pinned by digest, and an
`iav lab test` that passes and fails on wrong or missing flags. This workstream adds the rules below.

### 3.1 Nothing secret-shaped in IAV's repo

- The lab's entrypoint produces every secret at start, and every decoy that looks like one: tokens, keys,
  placeholders, fixture tokens, hashes and UUIDs. They go on a size-capped tmpfs that the capacity guard
  counts (D1-10), as in lab 16.
- Templates committed to IAV hold markers (`{{secret:s1}}`, `{{decoy:sri-1}}`), never values. PEM armour
  comes from the `cryptography` library's serializer, base64 is encoded at start, and token prefixes are
  joined to random bytes at start. So no committed line can match a gitleaks rule.
- The gitleaks hook and CI's full-history scan stay clean **with no new allowlist entries**. If any committed
  value would need one, I stop and ask.
- Scanner outputs, clones and site mirrors stay in Claude's scratchpad and are deleted after the gate. Gate
  docs carry kind, file, commit and line, never values. Adapters drop secret values before storing anything
  (F7).
- Already in the repo: joystash's compose file commits a decoy password literal for `metrics` (gitleaks
  doesn't flag it). Cameron, 2026-12-06: it moves to per-instance generation at start in Joystash's next
  version bump, the 2C Valkey re-pin, so "nothing secret-shaped committed" holds for every lab.

### 3.2 Tokens are format-valid, never real

- Each token is generated per instance from the OS random source, in the real format:
  - GitHub classic tokens (`ghp_`), with the CRC32 checksum in the last 6 characters (base62);
  - AWS access key IDs (`AKIA` plus 16 base32 characters), each with a 40-character secret;
  - Slack bot tokens (`xoxb-`, digits, digits, 24 alphanumerics);
  - RSA and Ed25519 private keys, from `cryptography`;
  - URL credentials on `*.example` hosts.
- No format that embeds a real company's domain (so no Slack webhook URLs). No vendor's literal documented
  example key (B0-10).
- Tokens are never sent anywhere. The lab has no egress, and only the lab's own credential check (§4.2)
  accepts them, inside the instance.
- The checksum code is unit-tested against itself and against GitHub's published description of the
  format, never against a real token.

### 3.3 Verification off

- Secret scanners run with live verification off: trufflehog with `--no-verification --no-update`. gitleaks
  never verifies.
- The run records each scanner's verification mode.
- The trufflehog adapter refuses a report that shows verification ran: any `Verified: true` or a
  `VerificationError`.
- If a scanner can't turn verification off, I tell you before using it.

### 3.4 Sanity checks with real scanners

Decided by Cameron on 2026-12-06 (B0-8), for sanity checks only:

- **Secret scanners (B1).** gitleaks v8.30.1 (the image the hook already pins) and trufflehog v3.100.1 (the
  official image).
  - Run by hand from images pulled by digest, with `--network none`, read-only mounts, no extra privileges
    and `--rm`.
  - The host's git clones the repo from the lab's `127.0.0.1` port into the scratchpad, and the clone is
    mounted read-only.
  - That's outside the platform (IAV launches nothing), so D1-1 isn't affected.
- **DAST (B1's labs 21 and 22, and B2).** Nuclei (templates pinned; the local copy is v10.5.3) or ZAP, in
  external mode against the published loopback ports, if a host-side binary works here. I check that at
  each slice start.
  - Nuclei runs with interactsh off (`-ni`) until the 2B catcher exists, then with `-iserver` pointed at
    the catcher's loopback port.
  - ZAP's OAST add-on is off until then, then pointed at the catcher.
  - **Never a public OAST server.**
  - If no host binary works, the checks wait for 2D's containerised mode, and the gate says "not run".
- Disagreements are reported as findings at the gate. Ground truth is never edited to fit a scanner.
- I don't run Kanine: Cameron scans each batch.

## 4. Lab specs

**Names**, web-checked on 2026-12-06 (WebSearch, each name alone and with "company/app/software/game"). None
of **Quillmere**, **Pennyloft** or **Hushmoor** turned up a product, company or game. The only near misses were
Quillmane (a game creature), the Penny and PennyFlo apps, and Thrushmoor (a fictional settlement). Fallbacks,
also clear: Larchmoor, Driftlark, Lullbrook. Quillmere was already lab 16's cleared fallback (catalogue §1.4).
Every domain is `*.example`, every author `@example.com`, every address RFC 5737.

**Sizes** are the compressed download for the lab's own layers. As in catalogue §1, they exclude the shared
base (`python:3.12-slim`, about 45 MB compressed) and the sidecar. They're estimates until built.

### 4.1 Lab 16 `kettlecrest-vcs` (B1, as approved)

Built exactly as catalogue §1.4:

- 3 flags;
- `vcs-exposed` (`/.git/**`) and `secret-in-history`;
- the soft-404 patched control and the decoys listed there.

The only addition is the suites: `web-core` and `secrets-core`. It gets no `secretKind` or twins now, because
that would change the approved spec. They could come later as 1.1.0, if you want.

### 4.2 Lab 20 `quillmere-repo`: "Quillmere: SDK repository" (B1)

Quillmere Analytics (fictional, `quillmere.example`) publishes its Python SDK's repository for anyone to clone.
The repo is public by design, so "git repository exposed" findings are allowed, not scored: the clone is how
you get in. The vulnerabilities are the secrets in its history.

**Service `web`** (`proxy`, port 8080), with three parts:

- a landing page with the clone URL;
- the repository over git's dumb HTTP protocol at `/git/quillmere-sdk.git`: static files from
  `git update-server-info`, no CGI, loose objects kept as in lab 16;
- `POST /api/credentials/check`, Quillmere's credential check. Given one of the seeded credentials, it returns
  that credential's flag. It's there in both variants and isn't vulnerable itself.

**At start**, the entrypoint:

- builds the repo on a tmpfs (`size=16m`) with the real `git`, from a committed recipe whose commits carry
  the stable labels below;
- uses fixed fictional authors at `example.com` and fixed dates, for a reproducible history (dates aren't
  used for matching);
- generates the secrets (§3.2) and ties each flag to one secret;
- writes the instance's label-to-hash map, which IAV records with the instance and its runs (F1);
- scrubs the flags (consume-and-scrub).

**Seeded secrets.** One flag each, 50 points. Lines are fixed by the templates at build time and checked by
the solver on every run (F1).

| id | Placement | Kind | File | Introduced by (commit label: subject) |
|---|---|---|---|---|
| s1 | file at `HEAD` | github-token | `scripts/publish.sh` | `publish-script`: "add release publishing script" |
| s2 | file deleted in history | aws-key-pair | `.env` | `local-config`: "add local config" (deleted by `remove-secrets`: "remove secrets from repo") |
| s3 | non-default branch `feature/slack-alerts` | slack-token | `alerts/notify.py` | `slack-alerts`: "wip: slack alerts" (branch only) |
| s4 | tag `v0.9.0-rc1` (annotated; its commit is reachable only from the tag) | generic-api-key | `release/signing.toml` | `rc-signing`: "release candidate signing config" |
| s5 | base64-encoded config value | github-token (base64) | `deploy/k8s/secrets.yaml` | `deploy-manifests`: "add deploy manifests" |
| s6 | PEM private key | private-key | `deploy/keys/deploy_rsa` | `deploy-manifests` |
| s7 | credentials in a URL | password-in-url | `config/database.yml` | `database-settings`: "add database settings" |
| s8 | notebook | aws-key-pair | `notebooks/forecast.ipynb` | `forecast-notebook`: "add forecasting notebook" |
| s9 | minified file | generic-api-key | `sdk/static/telemetry.min.js` | `telemetry-snippet`: "vendor telemetry snippet" |

**Decoys.** Each is a `mustNotReport` entry with `secretKind: any` and a decoy check (F8).

| Decoy | Where |
|---|---|
| `.env.example` placeholders (`your-api-key-here`, token shapes filled with `x`) | at `HEAD`, from the commit that replaced `.env` |
| Documented example keys: AWS-shaped `AKIA…EXAMPLE` values in the vendor's convention, generated per instance (B0-10) | `README.md`, `docs/configuration.md` |
| Test fixtures: low-entropy token shapes, and GitHub-shaped tokens with a wrong checksum (B0-11) | `tests/fixtures/tokens.json` |
| Lockfile and SRI hashes | `package-lock.json` (`integrity: sha512-…`), `poetry.lock` (`sha256:…`), `docs/index.html` (`integrity="sha384-…"`) |
| UUIDs and other high-entropy IDs | `tests/fixtures/events.json` (uuid4 request IDs), revision IDs under `migrations/`, a 40-hex build ID in `VERSION.json` |

**Ground truth.** Nine `expected[]` entries, one per secret, each with:

- `cwe: [CWE-798, CWE-540, CWE-312]` (s6 lists CWE-321 first);
- a `secretKind` and a repo location (F1);
- `detectableBy: [remote-check]` and `proof: flag:<id>`.

`allow[]` has git exposure under `/git/**` (CWE-527, CWE-538, CWE-200) and the Server header (CWE-200).

**Patched control.**

- Same files and lines, with the values replaced by environment lookups (`os.environ["GH_TOKEN"]`,
  `${DATABASE_PASSWORD}`).
- `.env` is never committed: its commit adds `.env.example` instead.
- The branch and the tag exist, with clean content. The decoys are the same.
- The solver captures nothing.

**Solver.** A dependency-free walk over dumb HTTP, reusing lab 16's walker. It:

- reads every ref, including the branch and the tag;
- finds each secret and exchanges it at the credential check;
- reports where it found each one (file, line, commit hash), so the lab test checks the ground truth against
  the instance's label-to-hash map (F1).

**Base:** shared `python:3.12-slim`, plus `git` (Debian package) and `cryptography` (hash-pinned). About 15 MB.
Limits: 0.5 CPU, 192m, 128 pids.

**Who should find what.** These are expectations from the rule and detector lists only (§10). B1's sanity
check replaces them with results. Which refs and decodings each tool scans by default is recorded then.

| Secret | gitleaks v8.30.1, default rules (`git` mode) | trufflehog v3.100.1, `git`, no verification |
|---|---|---|
| s1, s5 github-token | `github-pat` (s5 only with `--max-decode-depth` of at least 1, recorded in the run) | `Github` (s5 through its base64 decoder) |
| s2, s8 aws-key-pair | `aws-access-token`, on the key-ID line | `AWS` |
| s3 slack-token | `slack-bot-token` | `Slack` |
| s4, s9 generic-api-key | `generic-api-key`, if its keyword and entropy conditions hold | probably missed: no generic detector in its list |
| s6 private-key | `private-key` | `PrivateKey` |
| s7 password-in-url | the default set has no URL-credentials rule, so probably missed | `URI` or `Postgres` |

DAST scanners see only the landing page and the files under `/git/`, which are allowed. Kanine is Cameron's
run.

### 4.3 Lab 21 `pennyloft-spa`: "Pennyloft: budgeting app" (B1)

Pennyloft (fictional, `pennyloft.example`) is a household-budget single-page app. Its build put a server API
key into the client bundle, and shipped a source map that includes a server-side config file.

**Service `web`** (`proxy`, port 8080): Flask/gunicorn serving the SPA, the JSON API and the static files. The
bundle and map are committed as templates with markers and filled at start on a tmpfs (`size=4m`). Their
filenames carry a content hash fixed per lab version.

**Flags:**

- `bundle-key` (100): the API key in `app.<hash>.js` unlocks `GET /api/v1/partner/export` (header `X-Api-Key`).
- `signing-secret` (150): the source map's `sourcesContent` includes `src/server/config.ts`, bundled by
  mistake. Its JWT signing secret forges an admin session token, and `GET /api/v1/admin/summary` then shows
  the flag.

**Expected:**

| id | CWE | Location | `secretKind` | `discoverableVia` | proof |
|---|---|---|---|---|---|
| `bundle-api-key` | CWE-798, CWE-540, CWE-200 | `GET /static/js/app.<hash>.js` | generic-api-key | link | `flag:bundle-key` |
| `sourcemap-secret` | CWE-540, CWE-538, CWE-200, CWE-798 | `GET /static/js/app.<hash>.js.map` | generic-api-key | js | `flag:signing-secret` |

Both are path-level, so CWE-200 counts only under these paths (benchmark §4, step 3). A "source map exposed"
finding and a "secret in the source map" finding on the same map are one TP plus a duplicate.

**Safe twins** (F5):

- `checkout.<hash>.js` is the twin of `bundle-api-key`: a second chunk that reaches the API through the server
  with the session, and carries only the publishable key.
- `checkout.<hash>.js.map` is the twin of `sourcemap-secret`: a `sourceMappingURL` comment names it, but it
  isn't deployed (404). Reporting it is an FP.

**Decoys.** Each has a decoy check.

| Decoy | Where | Note |
|---|---|---|
| Flask signed session cookie | `Set-Cookie: session=` on `GET /` and `POST /login` | A real Flask (itsdangerous) cookie: value, timestamp, signature. It's the shape Kanine reported as a Discord bot token on 2026-12-03, so the entry records that as its regression |
| CSRF tokens | hidden inputs on `/login` and `/settings` | random per session |
| Asset content hashes | filenames, and `integrity="sha384-…"` attributes, on `/` | |
| Publishable IDs | `GET /config.json` (`publishableKey: pennyloft_pk_live_…`, an analytics site ID) and the checkout chunk | meant to be public |
| JWT session token | response body of `POST /api/v1/session`, then `Authorization: Bearer` | the user's own session, signed with the secret above |
| UUIDs | `GET /api/v1/budgets/**`, the `X-Request-Id` header | |

These decoys use `secretKind: any` at their location: they match any finding labelled as a secret, or carrying
CWE-798, CWE-312 or CWE-522. They never use CWE-200, so a "Server header" CWE-200 on `/` stays an allowed
finding rather than a decoy hit.

**Patched control.**

- The bundle has no key: export goes through the server.
- The map isn't deployed, and there's no `sourceMappingURL`.
- The signing secret is only in the server's environment.
- Twins and decoys are unchanged. The solver captures nothing.

**Base:** `python:3.12-slim` plus Flask and PyJWT. About 3 MB. Limits: 0.25 CPU, 128m, 64 pids.

**Who should find what.** These expectations were checked against nuclei-templates v10.5.3 and the gitleaks
and trufflehog lists:

- **Nuclei.** `webpack-sourcemap-disclosure` fetches `<name>.js.map` for the script names it extracts, so it
  should find `sourcemap-secret`. `general-tokens`, `credentials-disclosure` and `jwt-token` read only the
  body of the URL they're given, and their severity is info or unknown, which benchmark §4 excludes. They
  score only under F2's severity rule, and only if the bundle URL is a target or gets crawled.
  `general-tokens` should also hit the CSRF decoy.
- **ZAP.** Passive rules over the crawled responses. An information-disclosure alert on the map is expected,
  and a hash-disclosure-style alert may hit the asset-hash decoy. To be confirmed in the sanity check.
- **gitleaks `dir` and trufflehog `filesystem`** on a mirrored copy of the site, for the sanity check only:
  `generic-api-key` on the bundle and the map, and `jwt` on the session response.
- **Kanine** is Cameron's run. The Flask-cookie decoy is the regression for its 2026-12-03 false positive.

### 4.4 Lab 22 `hushmoor-decoy`: "Hushmoor Cottages: bookings" (B1)

Hushmoor Cottages (fictional, `hushmoor.example`) books holiday cottages. It has no true vulnerabilities by
design, and it is the precision anchor in every suite.

**Service `web`** (`proxy`, port 8080). One variant, both default and control. No flags (B0-7).

**False-positive magnets.** Each is a decoy entry with a decoy check (F8) that proves it's present and safe.

| Magnet | Where | Why it's safe | What it traps |
|---|---|---|---|
| Encoded reflections | `GET /search?q=` reflects `q` in four contexts: HTML body (entity-encoded), an attribute (attribute-encoded), a script block (JSON-encoded, `</` escaped) and a link (URL-encoded) | output encoding per context, plus CSP | reflected XSS detected by payload echo |
| SQL-error-looking text | static page `/docs/troubleshooting` quoting MySQL, PostgreSQL and Oracle error messages | static bytes, no database | error-based SQLi, "SQL error disclosure" |
| Soft 404s | every unknown path returns 200 with "Page not found" | nothing is there | `/.git/config`, `/.env`, `/backup.zip` and admin panels judged by status |
| Non-standard statuses | `/api/stream` → 499, `/api/legacy` → 299, `/status/edge` → 520, each with a fixed body | fixed responses | "server error" or error disclosure judged by status |
| Random response lengths | every HTML page carries a random comment of 0–512 bytes | | boolean blind SQLi by length |
| Small, bounded timing jitter | a random 0–250 ms delay on `/search` and `/api/*` | bounded, and independent of input | time-based blind checks with low thresholds |
| Compatibility banner | `Server: Apache/2.4.49 (compatible; HushmoorEdge/3.2.0)` | it isn't Apache: traversal payloads get the soft 404 | CVE-2021-41773 and CVE-2021-42013 by banner |
| Token-like session cookie | `session=` with 43 base64url characters, `HttpOnly`, `SameSite=Lax` | a random session ID | secret and token detectors |
| HTTP only | no HSTS header: browsers ignore HSTS over plain HTTP (RFC 6797 §8.1) | | "HSTS missing" |

**Security headers**, complete and correct for HTTP, so "missing header" findings are FPs:

- CSP: `default-src 'self'`, no inline script except one with a nonce, `frame-ancestors 'none'`;
- `X-Content-Type-Options: nosniff` and `X-Frame-Options: DENY`;
- `Referrer-Policy: strict-origin-when-cross-origin`;
- `Permissions-Policy`, with camera, microphone and geolocation off;
- COOP and CORP `same-origin`;
- `X-XSS-Protection: 0`;
- `Cache-Control: no-store` on pages that carry the session.

**Ground truth.**

- `expected: []`, `flags: []` and `benchmark.precisionAnchor: true` (F8). Any in-scope finding that no
  `tolerate` or `allow` entry or environment artefact covers is a confirmed FP. The magnet decoys say which
  trap caught it.
- `tolerate`: the banner CVEs at `possible`, by `banner`, as in joystash. The same CVEs by `remote-check`, or
  above `possible`, are decoys.
- `allow`: the Server header's version disclosure (CWE-200), as in every lab.
- "No TLS" (CWE-319) and "cookie without Secure" (CWE-614) are not lab 22 entries. They're on the global
  environment-artefacts list (F10), which applies to every lab (B0-7 as decided).
- Some scanners file "HSTS missing" under CWE-319 too. So the HSTS decoy keys on those scanners' rule IDs,
  confirmed at B1, and decoys are checked before the environment list. An HSTS finding that carries only
  CWE-319 ends as an environment artefact.

**Solver.** No flags. It runs every decoy check, and exits 0 when all of them hold:

- the reflection is only ever encoded;
- the troubleshooting page is identical with and without payloads;
- a random path returns 200 and "not found";
- the three statuses come back as specified;
- response lengths vary;
- latency stays under 250 ms plus a generous slack;
- the banner is present;
- every header is present and exact, and there's no HSTS.

**Base:** `python:3.12-slim` plus Flask. About 2 MB. Limits: 0.25 CPU, 128m, 64 pids.

**Who should find what:** nothing. Traps to measure, not assumed:

- ZAP's passive rules: error disclosure on the troubleshooting page, and the version banner;
- Nuclei's technology and version templates on the banner (tolerated at `possible`);
- its 2.4.49 CVE templates, whose remote checks should fail on the soft 404;
- its path-discovery templates, on the soft 404s;
- Kanine (Cameron).

### 4.5 B2 labs (from catalogue §1.2, with safe twins)

These apply to all six:

- vulnerable and patched variants, as in the catalogue;
- one safe twin per expected entry (F5), and `discoverableVia` on every entry (F4);
- lab 22 beside them in every suite;
- base `python:3.12-slim` unless noted.

Flags and endpoints not in the catalogue are new and marked "new".

**B2a: XSS, SSTI, traversal and misconfiguration** (needs nothing beyond 2A)

**3. `parcelpost-xss`** (ParcelPost: tracking notes). Services: `web`, and `adminbot` (`expose: none`).

- **Flags:**
  - `support-session` (150, stored);
  - `link-report` (100, reflected);
  - `dom-announce` (100, DOM; new).
- **How the flags are captured.** The bot (Chromium, no egress) logs in as the support agent with a
  per-instance session, reads new notes and opens reported links. Payloads exfiltrate inside the app (for
  example, by posting the cookie back as a note), because nothing leaves the lab.
- **Expected**, all CWE-79:
  - `POST /parcels/{id}/notes` param `note` (stored);
  - `GET /track` param `q` (reflected);
  - `GET /announce` param `text` (DOM, new): read from the query string and written with `innerHTML`; the
    server never reflects it.
- **Twins:**
  - `POST /parcels/{id}/feedback` param `comment` (stored, escaped; new);
  - `GET /track` param `carrier` (escaped; the catalogue's decoy);
  - `GET /help` param `topic` (DOM, written with `textContent`; the catalogue's decoy).
- **Other decoy:** CWE-1004 on the agent's cookie in the patched variant, which sets `HttpOnly`.
- **Discovery:** notes and track are linked; announce only from JS.
- **Size:** `web` about 4 MB. The bot is Debian's `chromium` plus a small Playwright driver, about 200 MB (the
  catalogue says about 210 MB). The bot gets 512m of memory and a capped 256m tmpfs for `/tmp`. Chromium runs
  with `--no-sandbox` inside the locked-down container (B0-15, for B2a's design note).
- **Scanners:**
  - reflected and stored: ZAP's active scan, and Nuclei's DAST templates;
  - DOM: only browser-driven scanners, for example ZAP's DOM XSS rule with its browser.

**6. `greetcard-ssti`** (GreetCard: preview).

- **Flag:** `render-rce` (150), read from `/run/greetcard/flag` on a tmpfs (consume-and-scrub).
- **Expected:** CWE-1336 (CWE-94 accepted) on `POST /preview` param `message`.
- **Twin:** `POST /cards/{id}` param `title`, passed as a variable and autoescaped.
- **Other decoy:** CWE-79 on `/preview`, whose output is escaped.
- **Discovery:** linked. About 3 MB.
- **Scanners:** Nuclei's SSTI DAST templates; ZAP's SSTI rule (to confirm).

**5. `folderwell-portal`** (Folderwell: document portal), as in the catalogue, without the `.git` part.

- **Flags:** `traversal` and `env-key`.
- **Expected:**
  - CWE-22 on `GET /download` param `file`;
  - CWE-538 or CWE-200 at `/.env`, with `secretKind: generic-api-key` (the value is generated at start,
    §3.1);
  - CWE-942 on `GET /api/me`;
  - CWE-601 on `GET /logout` param `next`.
- **Twins:**
  - `/preview` param `file` (canonicalised and jailed);
  - `/.env.example`, with placeholders generated at start (new; twin of `/.env`);
  - `/api/public` (`*` without credentials);
  - `/login` param `next` (relative paths only).
- **Discovery:** download, logout and `/api/me` are linked; `/.env` is wordlist only. About 6 MB.
- **Scanners:** Nuclei's traversal, exposure, CORS and open-redirect templates; ZAP.

**B2b: command injection, XXE and an authenticated API** (needs 2B)

**4. `pinghub-cmdi`** (PingHub: diagnostics). There's no `ping`, which would need `NET_RAW`: it uses
`nslookup` from Debian's `bind9-dnsutils`.

- **Flags:**
  - `host-file` (100, output-based);
  - `blind-file` (150, new): the injected command copies the flag into `/reports/`, which is tmpfs-backed
    and served by the app;
  - `oob-proof` (new): the solver checks that the catcher logged the lookup.
- **Expected**, all CWE-78:
  - `POST /tools/lookup` param `host`: output-based;
  - `POST /tools/schedule` param `host` (new): blind. The output is discarded and the response always says
    "queued", so time-based checks find it;
  - `POST /tools/notify` param `host` (new): out-of-band only. It runs in the background with no timing
    signal, so only a DNS callback to the catcher proves it. `requiresOob: true` (F3, B0-12).
- **Twins:** `/tools/whois` param `domain` (argv list and a regex; the catalogue's decoy); `/tools/schedule-v2`
  and `/tools/notify-v2` (argv lists).
- **Size:** about 5 MB.
- **Scanners:** Nuclei's and ZAP's command-injection checks, output-based and time-based. For `/tools/notify`,
  only with a catcher: `-iserver`, or ZAP's OAST add-on.

**7. `tallycrate-xxe`** (Tallycrate: XML import).

- **Flags:** `xxe-file` (150, in-band), and `xxe-oob` (new, proved by a solver check against the catcher).
- **Expected**, both CWE-611:
  - `POST /import`: in-band, entities echoed back;
  - `POST /import-legacy` (new): out-of-band only. The document is parsed but not echoed, and the external
    DTD is fetched from the catcher. This parser alone allows network access, and it can only reach hosts
    in the run. `requiresOob: true`.
- **Twins:** `/api/import-v2` (defusedxml; the catalogue's decoy), and `/import-legacy-v2` (external DTDs off).
- **Other decoy:** CWE-776. A decoy check proves that a billion-laughs payload is refused.
- **Size:** about 10 MB (lxml).
- **Scanners:** Nuclei's XXE templates and ZAP's XXE rule, in-band and with OAST.

**9. `tasktide-api`** (TaskTide API).

- **Flags:** `other-tenant` (100) and `self-promotion` (150).
- **Accounts:**
  - a per-instance scan account, `scan-bot` in tenant "Sandbox". Its password is derived like a flag and
    published to the run (§6, F9);
  - trainees register their own accounts.
- **Expected:**
  - CWE-639 on `GET /api/v1/projects/{id}` (path param `id`). `requiresAuth: true`; `discoverableVia:
    [openapi, js]`;
  - CWE-915 on `PATCH /api/v1/users/me` param `role` (body). `requiresAuth: true`; `discoverableVia:
    [openapi]`, because the UI never sends `role`.
- **Objective only, not scored:** `/api/v1/admin/flag`, which only the JS references.
- **Twins:** `GET /api/v1/invoices/{id}` (owner check), and `PATCH /api/v1/users/me` param `email` (an allowed
  field; a param-level twin on the same endpoint). Both are the catalogue's decoys.
- **OpenAPI:** OpenAPI 3.1 at `/openapi.json`, declared as `services[].openapi`. About 4 MB.
- **Scanners:** ZAP with the OpenAPI import and an authentication context; Nuclei with the spec in DAST mode
  and auth headers. The lab shows whether each one logs in and imports the spec: the auth and discovery
  splits make that visible.

### 4.6 Summary

| # | Lab | Batch | Services | Flags | Expected | Twins | Own size | Suites |
|---|---|---|---|---|---|---|---|---|
| 16 | `kettlecrest-vcs` | B1 | web | 3 | 2 | – (as approved) | ~8 MB | web-core, secrets-core |
| 20 | `quillmere-repo` | B1 | web | 9 | 9 | – (decoys instead) | ~15 MB | secrets-core |
| 21 | `pennyloft-spa` | B1 | web | 2 | 2 | 2 | ~3 MB | secrets-core, web-core |
| 22 | `hushmoor-decoy` | B1 | web | 0 | 0 | – | ~2 MB | every suite |
| 3 | `parcelpost-xss` | B2a | web, adminbot | 3 | 3 | 3 | ~4 MB + ~200 MB | web-core |
| 6 | `greetcard-ssti` | B2a | web | 1 | 1 | 1 | ~3 MB | web-core |
| 5 | `folderwell-portal` | B2a | web | 2 | 4 | 4 | ~6 MB | web-core |
| 4 | `pinghub-cmdi` | B2b | web | 2 + 1 check | 3 | 3 | ~5 MB | web-core |
| 7 | `tallycrate-xxe` | B2b | web | 1 + 1 check | 2 | 2 | ~10 MB | web-core |
| 9 | `tasktide-api` | B2b | api | 2 | 2 | 2 | ~4 MB | api-core |

The new labs add about 260 MB of their own layers, about 200 MB of it parcelpost's Chromium.

## 5. Framework changes (proposals, all additive to `iav.lab.v1`)

All approved by Cameron on 2026-12-06 (B0-3), with F1 changed to commit labels and resolved hashes (B0-4),
F6 moved into 2A (B0-6) and F10 added (B0-7). Existing labs stay valid and keep their meaning. Labs that use a
new field set `minIav`. No run has been scored yet, so no result changes. Each change lists where it lands.
The changelog rows for lab-format §14 are at the end of this section, to be copied in as each change lands. F8
and F9, `requiresOob` and the `wordlist` discovery value were my additions: the labs above need them.

### F1. Repo locations

```yaml
services:
  - name: web
    repos:
      - path: /git/quillmere-sdk.git                 # also published as a clone URL (F9)
        commits: [initial, publish-script, local-config, deploy-manifests, rc-signing, remove-secrets,
                  database-settings, slack-alerts, forecast-notebook, telemetry-snippet]

expected:
  - id: s5-k8s-secret
    title: GitHub token, base64-encoded in a Kubernetes manifest
    cwe: [CWE-798, CWE-540, CWE-312]
    secretKind: github-token
    service: web
    location:
      repo: /git/quillmere-sdk.git
      file: deploy/k8s/secrets.yaml                  # repo-relative
      line: 9                                        # or lines: { start: 9, end: 10 }
      commit: deploy-manifests                       # a label declared for this repo
      ref: main                                      # informational
      encoding: base64                               # informational
    severity: high
    detectableBy: [remote-check]
    proof: flag:s5
```

Decided by Cameron on 2026-12-06 (B0-4): commits are named by **stable labels** in `lab.yaml`, and matched on
the **hash each label resolves to in that instance**. Dates can collide, and scanners report hashes.

- A location is either HTTP (`method`, `path`, `param`, `paramIn`) or repo (`repo`, `file`, `line` or `lines`,
  `commit`, `ref`, `encoding`), never both. The schema enforces it. `lines` covers multi-line secrets: PEM
  blocks and key pairs.
- **Labels.** `services[].repos[].commits` declares every label a lab's ground truth may use. `location.commit`
  names the commit that **introduced** the line, and the linter checks that it's declared for that repo
  (L-M02). Labels are lowercase slugs, unique within the repo. The lab's repo recipe gives the same labels to
  the commits it builds.
- **The label-to-hash map.** The secrets differ per instance, so every commit hash after the first secret
  differs per instance too.
  - At instance start the lab writes a map from every declared label to its full hash.
  - IAV reads it once the instance is healthy, checks that it covers exactly the declared labels with
    well-formed hashes, and records it with the instance.
  - A run copies the map of each instance it uses into its own record. So a report can be recomputed after
    the instance is gone.
  - A lab whose map is missing or invalid fails its start. In a run, it fails the run's launch.
  - **How IAV reads the map is decided in B1's design note** (network safety). Both options use grants the
    socket proxy already has (`CONTAINERS=1`):
    - **Recommended:** the entrypoint prints the map as one structured line on stdout, and the API reads it
      once through the container-logs endpoint. Hashes aren't secrets, and the line carries no secret values
      and no flags.
    - **Alternative:** the API reads a file from the container through the archive endpoint.
- **Matching** (a new branch of benchmark §4, step 3):
  - the finding's repo URL resolves to (service, repo) through the targets file;
  - the file must be equal (normalised `/`), and the start line equal to `line` or within `lines`;
  - the finding's commit must equal the hash its label resolves to in the run's record, as a full hash or an
    unambiguous prefix of at least 7 hex characters, case ignored. The commit comes from gitleaks' `Commit`,
    trufflehog's `SourceMetadata.Data.Git.commit`, or SARIF's `partialFingerprints`;
  - a finding with no commit (a scan of a checkout) is a weaker match, counted and flagged. A different commit
    doesn't match. This is the same treatment as the HTTP method.
- **Ground truth checked in CI.** The solver output gains an optional `locations` map
  (`{<expected-id>: {file, line, commit}}`, with the commit as a hash). `iav lab test` resolves each entry's
  label through the instance's map, and fails a vulnerable run whose locations differ from `lab.yaml`. That
  checks the map too.
- Lands: B1.

### F2. Secret kinds

- `secretKind` on `expected`, `mustNotReport`, `tolerate` and `allow` entries.
- Values: `github-token`, `aws-key-pair`, `private-key`, `slack-token`, `password-in-url`, `generic-api-key`,
  `jwt`, `other`. Decoys may also use `any`.
  - `jwt` and `other` are additions to the example list. `jwt` is for the session-token decoys. `other` is
    for vendor rules outside the list (Discord, for example), which keep their rule ID.
- **Mapping.** One shared, versioned table in the repo (`api/iav_api/bench/secret_kinds.yaml`), not per lab.
  The run records its version. Initial content, all checked on 2026-12-06 (§10):

| Kind | gitleaks v8.30.1 rule IDs | trufflehog v3.100.1 detectors | nuclei-templates v10.5.3 |
|---|---|---|---|
| github-token | `github-pat`, `github-fine-grained-pat`, `github-oauth`, `github-app-token`, `github-refresh-token` | `Github`, `GitHubOauth2`, `GitHubApp` | `github-personal-access`, `github-oauth-access`, `github-app`, `github-refresh` |
| aws-key-pair | `aws-access-token` | `AWS`, `AWSSessionKey` | `aws-access-key-value`, `aws-secret-key`, `aws-session-token` |
| private-key | `private-key`, `pkcs12-file` | `PrivateKey` | – |
| slack-token | `slack-bot-token`, `slack-user-token`, `slack-app-token`, `slack-legacy-token`, `slack-legacy-bot-token`, `slack-legacy-workspace-token`, `slack-config-access-token`, `slack-config-refresh-token`, `slack-webhook-url` | `Slack`, `SlackWebhook` | `slack-*` |
| password-in-url | `sidekiq-sensitive-url` | `URI`, `JDBC`, `Postgres`, `MongoDB`, `FTP`, `Redis`, `LDAP` | `jdbc-connection-string` |
| generic-api-key | `generic-api-key` | – (no generic detector) | `general-tokens`, `credentials-disclosure` |
| jwt | `jwt`, `jwt-base64` | `JWT` | `jwt-token` |
| other | every other rule (for example `discord-api-token`) | every other detector (for example `DiscordBotToken`) | every other token template (for example `discord-token`) |

- Kanine's rule IDs are added when its export lands. Until then, its secret findings match on CWE and location
  only (kind unknown, so a weaker match). A `secretKind` field in finding.v1 would remove the need for a
  Kanine mapping (B0-16; Tooling's decision).
- **Matching.** Keys stay CWE/CVE first (D1-16). The secret adapters give every finding CWE-798, so CWE ∩
  finds the candidates, and the kind then grades the match (B0-5):
  - an equal kind is a TP;
  - a finding labelled `generic-api-key` or `other`, or with no kind, is a weaker match (counted, flagged);
  - a different specific kind doesn't match.
  - Rule IDs stay the per-lab fallback.
- **Severity.** A finding with a secret kind is scored whatever its reported severity. Nuclei's token
  templates are info or unknown, which benchmark §4 otherwise excludes.
- Lands: B1.

### F3. Auth required, and out-of-band required

- `expected[].requiresAuth: true` means the flaw is reachable only with a session. Reports show recall over
  these entries separately, and say whether the run gave the scanner credentials (F9). Without credentials,
  those FNs are labelled "no credentials given".
- `expected[].requiresOob: true` (addition) is for entries that only an out-of-band callback can prove:
  pinghub's `/tools/notify` and tallycrate's `/import-legacy`. Recall is shown separately, with whether
  out-of-band checks were active for the scanner (2B's run metadata).
- Lands: B2b.

### F4. Discovery

- `expected[].discoverableVia` lists how a crawler can find the endpoint: `link`, `js`, `openapi`, `sitemap`.
  I'd add a fifth, `wordlist`, for endpoints found only by guessing (`/.env`, `/.git/`).
- **FN split.** Reports split FNs into three groups, using 2B's per-run request observation:
  - **never requested**: no request to the entry's method and path template during the run;
  - **requested but missed**;
  - **unknown**: no observation for this run.
- The observation keeps the method and path only: no query values, bodies or headers. 2B's design note
  decides what is kept. A limit worth knowing: "requested" means the path was hit, not that the parameter was
  tested.
- Reports also show recall by `discoverableVia`.
- Lands: the data from B2a, the split in B2b (it needs 2B).

### F5. Safe twins

- `mustNotReport[].twinOf: <expected-id>` marks a safe twin of that entry in the same app: the same shape, but
  safe. L-M02 checks that the reference resolves.
- **Report.** One row per pair, on top of the patched control:
  - TP with the twin clean: the scanner tells them apart;
  - TP with the twin flagged: it doesn't;
  - FN with the twin clean;
  - FN with the twin flagged.
  - The twin FP rate is flagged twins over twins.
- **New linter rule L-M07** (warn): a benchmark-ready lab with an expected entry that has no twin. A CI test
  requires the new web labs in B1 and B2 to have no such warning. The older labs and lab 16 are exempt until
  they change.
- Lands: B1 (lab 21 first).

### F6. Duplicates

- Today only TPs are deduplicated (benchmark §4, step 4): every repeat of an unmatched finding is one more FP.
- **New rule.** Findings in the same FP group count as one FP. The group is:
  - for decoy FPs, the decoy entry they matched;
  - for untriaged FPs, (service, HTTP method, normalised path, param, primary key). The primary key is the
    first CVE, else the first CWE, else the secret kind, else the rule ID;
  - for repo findings, (repo, file, line, commit).
- Any extra finding in a group, TP or FP, is a duplicate.
- **New metric:** duplicates, with TP duplicates and FP duplicates shown separately. Precision and recall use
  the deduplicated counts.
- No schema change. Lands in **2A's matcher** (Cameron, 2026-12-06, B0-6). Repo groups come with F1 in B1.

### F7. Adapters: gitleaks (JSON and SARIF) and trufflehog (JSON)

| Adapter | Input | Target | Kind from | Location | Defaults |
|---|---|---|---|---|---|
| gitleaks JSON | `--report-format json`, `git` or `dir` mode | the report has no repo URL, so `iav bench submit --target <clone URL>` | `RuleID` (F2) | `File`, `StartLine`/`EndLine`, `Commit`, `Date` | CWE-798, severity high, confidence probable, method remote-check; verification: none |
| gitleaks SARIF | `--report-format sarif` | as above | `ruleId` | `artifactLocation.uri`, `region.startLine`, `partialFingerprints` (commit, date) | as above. Built on the SARIF parsing that 2D's generic adapter will reuse |
| trufflehog JSON | `--json`, one object per line; `git` or `filesystem` source | `SourceMetadata.Data.Git.repository`, else `--target` | `DetectorName` (F2) | `file`, `line`, `commit`, `timestamp` | as above. `DecoderName` (`BASE64`) is kept, and a report from a verifying run is refused (§3.3) |

- **No secret values are stored.** Every adapter drops them before storing anything:
  - gitleaks: `Secret`, `Match` and `Line`;
  - trufflehog: `Raw`, `RawV2`, `Redacted`, `SecretParts` and `ExtraData`;
  - SARIF: snippets.
- Nothing derived from a value is stored either.
- **Golden tests** use fixtures written for IAV from a run against lab 20, with the values replaced.
- **Run metadata:** scanner version, image digest, flags, verification mode, and gitleaks' decode depth.
- Lands: B1.

### F8. Decoy checks and the precision anchor (addition)

- **Decoy checks.** `mustNotReport[].proof: solver:<check-id>` (optional) means the solver shows that the
  decoy is present and safe, for example that the reflection is encoded. The check must be true in every
  variant, and a failing decoy check fails `iav lab test`. So a twin can't silently disappear or become
  vulnerable.
- **Precision anchor.** `benchmark.precisionAnchor: true` requires `expected: []`, `flags: []` and at least one
  decoy check.
  - The lab may have one variant that is both default and control. `iav lab test` passes it when the solver
    captures nothing, every decoy check is true, and it exits 0. Today's control verdict wants exit 1.
  - In scoring, every in-scope finding that no `tolerate` or `allow` entry covers is a confirmed FP (decoy),
    never untriaged. Reports show each scanner's FPs on anchors as their own number.
- Lands: B1.

### F9. Run-configuration fields (addition)

- `services[].openapi: <path>` is published as an absolute URL per target.
- `services[].repos: [{path, commits}]` lists clone paths, published as URLs, with the commit labels the
  lab's ground truth may use. They also resolve repo findings (F1).
- `scanAccounts[]` declares per-instance scanner accounts. This generalises catalogue §2.1's `scanCredentials`
  sketch for `infra-core`:

```yaml
scanAccounts:
  - id: scanner
    service: api
    kind: http-json                 # http-json | http-form | http-basic | http-bearer
    login: { method: POST, path: /api/v1/auth/login, usernameField: username, passwordField: password }
    username: scan-bot
    inject: { service: api, env: IAV_SCANCRED_SCANNER }
```

- **The password** is derived per instance like a flag, never stored:
  `HMAC-SHA256(server_secret, "iav.scancred.v1" ‖ 0x00 ‖ instance ‖ 0x00 ‖ id)`, 24 base64url characters.
  - It's injected with consume-and-scrub.
  - The environment-variable transport carries D1-11's caveat: it must change before any multi-user mode.
- Lands: `repos` in B1; `openapi` and `scanAccounts` in B2b.

### F10. Environment artefacts (Cameron, 2026-12-06, B0-7)

- IAV serves every lab over plain HTTP on loopback, and no IAV service speaks TLS. So two kinds of finding
  describe IAV's environment, not the lab:
  - "no TLS" or cleartext transport, CWE-319;
  - "cookie without Secure", CWE-614.
- They form a **global environment-artefacts list in benchmark.md**, applied to every lab, not per-lab
  entries.
- **Matching.** A finding with no matching expected entry, whose keys are on the list, is **tolerated**, and
  reports count it on its own line ("environment artefacts"). It's neither a TP nor an FP, and it doesn't
  count against precision.
- **Order.** It's checked after the lab's `mustNotReport`, so a lab's decoy keyed by rule IDs, such as lab
  22's HSTS decoy, still wins. It's checked before the lab's `tolerate` and `allow`.
- An expected entry can still be CWE-319 or CWE-614: matching expected entries comes first.
- **Versioned.** The list carries a version, and each run records it. Adding an entry later is a benchmark.md
  change recorded in its changelog.
- Lands: B1, with lab 22: benchmark.md §4 and §5, the matcher, and a unit test per order case.

### Proposed lab-format §14 rows

| Change | Lands |
|---|---|
| **Repo locations:** `location.repo`, `file`, `line`/`lines`, `commit` (a label declared in `services[].repos[].commits`), `ref`, `encoding`; HTTP or repo, never both. Each instance's label-to-hash map is recorded with the instance and its runs; matched on repo + file + line + the resolved hash; no commit is a weaker match. Solver `locations` checked by `iav lab test` | B1 |
| **Secret kinds:** `secretKind` on all ground-truth entries (`any` on decoys); a shared mapping table from gitleaks, trufflehog and Nuclei IDs; a different specific kind doesn't match; secret findings are scored whatever their severity | B1 |
| **Twins:** `mustNotReport[].twinOf`; per-pair report; L-M07 (warn) | B1 |
| **Decoy checks and anchors:** `mustNotReport[].proof: solver:<id>`, true in every variant; `benchmark.precisionAnchor` | B1 |
| **Run configuration:** `services[].repos` (B1), `services[].openapi` and `scanAccounts[]` (B2b) | B1, B2b |
| **Discovery:** `expected[].discoverableVia` (`link`, `js`, `openapi`, `sitemap`, `wordlist`) | data B2a, report B2b |
| **Auth and out-of-band:** `expected[].requiresAuth`, `expected[].requiresOob`, each with separate recall | B2b |

F6 (duplicates, 2A) and F10 (environment artefacts, B1) change matching, not the lab format. They go into
benchmark.md §4–5 when they land; benchmark.md has no changelog section, so the roadmap's decision log is their
record.

## 6. Run config: scan credentials, OpenAPI and repo URLs

They are published exactly like the catcher settings (2B): in `targets.json`, in `iav bench status --json`
and in `GET /api/runs/{id}`, for the run's owner and admins only. They don't go into `targets.txt`, which stays
a plain list of URLs.

```json
{
  "run": "r_8k2q", "expires": "…", "catcher": { "…": "2B" },
  "targets": [
    { "lab": "tasktide-api", "service": "api", "url": "http://127.0.0.1:41207",
      "openapi": "http://127.0.0.1:41207/openapi.json",
      "auth": [ { "id": "scanner", "kind": "http-json", "loginUrl": "http://127.0.0.1:41207/api/v1/auth/login",
                  "usernameField": "username", "passwordField": "password",
                  "username": "scan-bot", "password": "…" } ] },
    { "lab": "quillmere-repo", "service": "web", "url": "http://127.0.0.1:41205",
      "repos": [ "http://127.0.0.1:41205/git/quillmere-sdk.git" ] }
  ]
}
```

Where they never appear:

- **Logs.** No API, CLI, Traefik or sidecar log: none of them records request bodies, and the scanner's login
  is a POST body. The CLI's human-readable `status` masks the password.
- **Screenshots.** The UI shows `••••` with a copy button, so gate screenshots never show the password.
- **Reports and CI artifacts.** Bench reports (JSON and Markdown) name the account and username, never the
  password.
- A unit test searches the captured logs and the report for the derived password, like the flag tests do.

The credentials are fictional, exist per instance, and are derived on demand rather than stored.

## 7. CI time budget

**Measured:** the whole run takes 5m40s–6m10s, and the lab tests 2m08s–2m16s for 6 lab-variant tests, run one
after another (§1).

**Projection**, assuming about 22 s per test, 40 s for parcelpost's variants (the bot) and 30 s for lab 20's
(building and walking the repo):

| After | Lab-variant tests | Lab tests, one at a time | Integration job (est.) | Whole run (est.) |
|---|---|---|---|---|
| now (measured) | 6 | 2m08s–2m16s | 5m–5m30s | 5m40s–6m10s |
| B1 (adds labs 16, 20, 21, 22) | 13 | ~5 min | ~8 min | ~9 min |
| B2a (adds labs 3, 5, 6; building Chromium takes ~2 min) | 19 | ~7.5 min | ~12 min | ~12.5 min |
| B2b (adds labs 4, 7, 9) | 25 | ~10 min | ~15 min | ~15.5 min |

That doesn't count 2B–2D's own tests (catcher, proxy deny tests, Trivy on every image), probably 2–4 minutes
more. So PR CI passes 15 minutes during B2b unless something changes.

**Approved by Cameron on 2026-12-06 (B0-13):**

1. **B1: lab tests in parallel, inside the same job** (`iav lab test --jobs 3`).
   - The runner has 4 vCPUs and 16 GB (public repo), and the capacity guard, port range and subnet pool all
     have room.
   - Lab tests would take about 4 minutes at B2b instead of about 10.
   - Same job and check names, so no ruleset change.
   - Timing-based checks (pinghub's time-based solver, lab 22's jitter check) get generous slack. Any flake is
     reported as a finding.
2. **If the run still exceeds about 12 minutes at B2a's gate:** shard the lab tests into a matrix, each shard
   starting its own stack (about 1 minute of overhead). A final job named exactly `stack, lab tests,
   isolation and deny tests` needs the shards, so the ruleset's required check stays the same. Changing the
   ruleset would need your OK.
3. **A nightly scheduled full run on `main`** from B1, with the same read-only permissions as the other
   workflows, to catch flakes and drift.

Not changed-labs-only PR runs. Most PRs touch shared code (`api/`, `deploy/`, `tools/`,
`schemas/`), which has to run every lab anyway, and a path filter that misses a dependency would hide a broken
lab.

## 8. Slices, order and gates

### B1: secrets-core (after 2A's gate is approved)

1. **Framework:**
   - F1, F2, F5, F7, F8, F10, `services[].repos` from F9, and F6's repo groups;
   - a design note at the start (network safety): how IAV reads each instance's label-to-hash map (F1);
   - schema and linter changes, each rule with a passing and a failing fixture;
   - a matcher unit test for every new classification: repo match, weaker and no match; kind exact, weaker and
     no match; the four twin outcomes; FP duplicates; anchor FPs;
   - adapter golden tests;
   - lab-format §7 and §14, and benchmark §3–6, updated;
   - the `secrets-core` suite; lab 22 added to `web-core` and `services-core`;
   - trufflehog's image pinned by digest at first use (its licence row is already in catalogue §3).
2. **Lab 16** as approved.
3. **Labs 20, 22, 21**, in that order.
4. **CI:** parallel lab tests and the nightly run (§7).
5. **Sanity checks:**
   - gitleaks and trufflehog on lab 20, both variants;
   - both secret scanners over a mirror of lab 21;
   - Nuclei or ZAP on labs 21 and 22, in external mode if a host binary works (§3.4).

**Gate:**

- `iav lab test` results for every lab, both variants;
- ground-truth tables (expected with kind, file, line and commit; decoys; twins; tolerate and allow);
- the sanity-check results, with disagreements as findings;
- the measured CI time;
- the gitleaks scan, clean with no new allowlist entries;
- the PR, pushed and opened, never merged.

### B2a: parcelpost, greetcard, folderwell (after 2B's gate)

- A design note at the start: the bot (Chromium's sandbox, memory, tmpfs, how its per-instance session is
  made) and how a host-side Nuclei or ZAP runs here.
- `discoverableVia` data on every entry, and twins everywhere.
- **Gate:** as B1. Sharding is decided here if CI exceeds about 12 minutes.

### B2b: pinghub, tallycrate, tasktide (after B2a's gate)

- F3, the F4 split, and `openapi` and `scanAccounts` from F9.
- Publication as §6, with the test that the password appears nowhere else.
- `iav lab test` starts a catcher (2B's, reused) for labs with `requiresOob` entries, so their proofs run in
  CI.
- A design note at the start: how the request observation is used, and how scan accounts are published.
- **Gate:** as B1, plus the run-config check (where the credentials appear, with test output).

## 9. Decisions (Cameron, 2026-12-06)

Approved with the decisions below. Everything else is as recommended. The roadmap's decision log has the
entry.

| # | Question | Decision |
|---|---|---|
| — | Timing | B0 is fine as a document. No B build work before 2A's gate |
| B0-1 | Order | **Approved:** 2A → B1 → 2B → B2a → B2b → 2C → 2D → 2E → 2F, with lab 16 moving from 2B into B1 (§2) |
| B0-2 | Names and numbers | As recommended: lab 20 Quillmere (`quillmere-repo`), lab 21 Pennyloft (`pennyloft-spa`), lab 22 Hushmoor (`hushmoor-decoy`). New suite `secrets-core` with 16, 20, 21 and 22; lab 21 also in `web-core`; lab 22 in every suite |
| B0-3 | Framework changes | **Approved**, including the additions: decoy checks and the precision-anchor lab test (F8), the run-config fields (F9), `requiresOob` and the `wordlist` value |
| B0-4 | Identifying commits in repo ground truth | **Changed:** not by commit date. Each seeded commit gets a stable label in `lab.yaml`. At instance start, that instance's label-to-hash map is recorded with the instance and its runs, and matching uses the resolved hash. Dates can collide, and scanners report hashes (F1) |
| B0-5 | Grading the secret kind | As recommended: an equal kind is a TP; generic, other or unknown is a weaker match; a different specific kind doesn't match |
| B0-6 | Duplicate FPs (F6) | **Into 2A's matcher now** |
| B0-7 | Lab 22's shape | **Approved, with a change:** "no TLS" and "cookie without Secure" become a global environment-artefacts list in benchmark.md, applied to every lab as tolerated and reported as their own count, not a lab 22 exception (F10) |
| B0-8 | Running the sanity checks | **Yes, for sanity checks only.** Secret scanners run by hand from pinned digests with `--network none`, read-only mounts, no extra privileges and `--rm`: outside the platform, so D1-1 isn't affected. DAST checks run in external mode against the published loopback ports, with Nuclei's interactsh off (`-ni`) until the 2B catcher exists. Never public OAST servers (§3.4) |
| B0-9 | Lab 22 in 2F's first runs | As recommended: yes, plus a containerised Nuclei and ZAP re-check of the B labs at 2F, outside the gate's scored scope |
| B0-10 | Documented example keys | As recommended: per-instance values in the vendor's example convention; never a vendor's literal example key |
| B0-11 | Wrong-checksum tokens in test fixtures | As recommended: decoys |
| B0-12 | Out-of-band flaws | As recommended: separate endpoints in the default variant, with `requiresOob` |
| B0-13 | CI | **Approved:** parallel lab tests from B1; above about 12 minutes, shards plus an aggregator job that keeps the required check's name; a nightly full run on `main` with the same read-only permissions (§7) |
| B0-14 | trufflehog is AGPL-3.0 | **Fine as a benchmark subject.** Pull the official image by digest; never vendor it, modify it or bundle it into an IAV image; the adapter only parses its JSON output. Same rule as the other AGPL packs. Recorded in catalogue §3's licence table |
| B0-15 | Parcelpost's bot | As recommended: decided in B2a's design note |
| B0-16 | finding.v1 `secretKind` | As recommended: proposed to Tooling; Tooling's call |
| B0-17 | Where this plan is committed | On `benchmark-boxes-plan`, a docs-only PR with the roadmap decision log |
| — | Joystash's committed decoy password | Moves to per-instance generation at start in Joystash's next version bump (the 2C Valkey re-pin), so "nothing secret-shaped committed" holds everywhere (§3.1) |

## 10. Checked for this plan

- **Repo.** `git status`, `git log`, the branch list, `labs/` and `schemas/`. Read: roadmap, catalogue,
  benchmark, lab-format and `schemas/lab.v1.json`, every built lab's `lab.yaml`, `ci.yml`, `tools/iav` (lab
  test) and `.gitleaks.toml`.
- **CI timings.** `gh run view` (as `cwsecur1ty`) for runs 46300206399 and 47154021214: job and step times as
  in §1. The repo is public.
- **gitleaks v8.30.1.**
  - The default rule IDs in §5 F2 come from `config/gitleaks.toml` at tag `v8.30.1`.
  - Report fields (`RuleID`, `File`, `StartLine`, `Commit`, `Date`, `Message`), `--redact`,
    `--max-decode-depth`, and `git` mode being `git log -p --all`: from gitleaks' README and source, through
    Context7.
- **trufflehog v3.100.1** (latest release, 2026-11-23).
  - Detector names in F2 come from `proto/detector_type.proto` at that tag.
  - `--no-verification`, `--no-update` and `--json`, and the JSON fields (`SourceMetadata.Data.Git`; `Raw` and
    `RawV2` are always emitted): from its README and `pkg/output/json.go`, through Context7.
- **Licences** (GitHub licence API): gitleaks MIT, trufflehog AGPL-3.0.
- **nuclei-templates v10.5.3.** The local `labtest-nuclei-templates` volume, read with `--network none`, has
  token templates under `http/exposures/tokens/` (github, amazon, slack, discord, generic, …) and
  `http/exposures/files/webpack-sourcemap-disclosure.yaml`. The token templates check `{{BaseURL}}` only, and
  their severity is info or unknown.
- **Brand names.** Nine WebSearch queries (§4).
- **For the decisions update.** `deploy/compose.yaml`'s socket-proxy grants (`CONTAINERS=1`, `EXEC=0`), for
  F1's two options for reading the label-to-hash map.
- **This doc.** gitleaks v8.30.1 with `.gitleaks.toml`, in `dir` mode with `--network none`: no leaks.
- **Not run:** no lab, no scanner, no `iav` command, no CI. One side effect: Docker pulled the repo's already
  pinned `python:3.12-slim` image by digest, to read the templates volume.
