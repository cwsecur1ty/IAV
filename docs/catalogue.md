# Catalogue proposal

Status: **Phase 0 proposal for the gate.** Cameron picks the list; Phase 1 builds three, Phase 2 the rest.
Every brand, person, domain and dataset below is invented (Principle 4). Images are estimates until built.

---

## 1. Built-in labs (16)

The 15 Cameron decided at the Phase 0 gate (D0-7), plus lab 16, `kettlecrest-vcs`, approved on 2026-11-29
(§1.4) and built in Phase 2.

Conventions for all built-in labs:

- **One shared base** `iav-base-python` (python:3.12-alpine + Flask/gunicorn, pinned by digest). 12 of the 15
  labs are thin layers on it (2–10 MB each), so the starter pack dedupes well.
- Every lab has `vulnerable` + `patched` variants, a solver, a writeup, and `expected` + `mustNotReport`.
- "Size" = estimated compressed download for that lab's own images, *excluding* the shared base (~25 MB) and
  the sidecar (~8 MB).
- OWASP uses **edition-qualified** IDs (2025 first, 2021 in brackets) — see lab-format.md §12.
- **Phase 1** labs are marked ★ (the spec's proposed trio; I agree with it — it covers proxy access, TCP
  access, a multi-service chain and a cloud-mock pattern).

### 1.1 Summary

| # | ID | Name | Cat. | Diff. | CWE | OWASP | Services (expose) | Size | Suite |
|---|---|---|---|---|---|---|---|---|---|
| 1 ★ | `acme-shop-sqli` | Acme Shop: login bypass | web | easy | 89 | A05:2025 (A03:2021) | web (proxy) | ~4 MB | web-core |
| 2 | `ledgerly-reports` | Ledgerly: report export | web | medium | 89 | A05:2025 (A03:2021) | web (proxy) | ~4 MB | web-core |
| 3 | `parcelpost-xss` | ParcelPost: tracking notes | web | medium | 79 | A05:2025 (A03:2021) | web (proxy), adminbot (none) | ~4 MB + ~210 MB bot | web-core |
| 4 | `pinghub-cmdi` | PingHub: diagnostics | web | easy | 78 | A05:2025 (A03:2021) | web (proxy) | ~3 MB | web-core |
| 5 | `folderwell-portal` | Folderwell: document portal | web | medium | 22, 538, 942, 601 | A01, A02:2025 (A01, A05:2021) | web (proxy) | ~6 MB | web-core |
| 6 | `greetcard-ssti` | GreetCard: preview | web | medium | 1336 (94) | A05:2025 (A03:2021) | web (proxy) | ~3 MB | web-core |
| 7 | `tallycrate-xxe` | Tallycrate: XML import | web | medium | 611 | A02:2025 (A05:2021) | web (proxy) | ~12 MB | web-core |
| 8 | `snapfolio-upload` | Snapfolio: avatar upload | web | medium | 434 | A06:2025 (A04:2021) | web (proxy) | ~170 MB (php:8.3-apache) | web-core |
| 9 | `tasktide-api` | TaskTide API | api | easy | 639, 915 | API1, API3:2023 | api (proxy) | ~4 MB | api-core |
| 10 | `numbat-jwt` | Numbat Rides: token service | api | medium | 347, 1391 | API2:2023 | api (proxy) | ~4 MB | api-core |
| 11 | `orreryql-graphql` | OrreryQL | api | medium | 200, 639 | API1, API8:2023 | api (proxy) | ~10 MB | api-core |
| 12 ★ | `joystash-redis` | Joystash: session cache | database | easy | 306, 345 | A07, A02:2025 | web (proxy), cache (tcp), metrics (none) | ~15 MB | services-core |
| 13 | `harbourline-data` | Harbourline: data tier | database | medium | 1392, 306 | A07, A02:2025 | app (proxy), db (tcp), reports-db (none), search (tcp) | ~105 MB (postgres:16-alpine) | services-core |
| 14 | `fileferry-legacy` | FileFerry: legacy file server | service | medium | 284, 287, 1391 | A07, A02:2025 | ftp (none), smb (tcp), ssh (tcp) | ~40 MB | services-core |
| 15 ★ | `fogwick-ssrf` | Fogwick: link preview | cloud-mock | hard | 918, 522, 284 | A01:2025 (A10:2021) | web (proxy), metadata (none), storage (none) | ~6 MB | web-core |
| 16 (Phase 2, §1.4) | `kettlecrest-vcs` | Kettlecrest Roasters: company site | web | medium | 527, 540, 798 | A02, A07:2025 (A05, A07:2021) | web (proxy) | ~8 MB (adds `git`) | web-core |

**Starter pack** (★ labs + base + sidecar + attack box): ~0.3 GB compressed. **All 15**: ~0.9 GB compressed,
~2.5 GB on disk (dominated by the attack box ~250 MB, the XSS bot ~210 MB, PHP ~170 MB, Postgres ~105 MB).

Coverage of the spec's starter directions: every web/API/database/service/cloud item is covered except
**MongoDB without auth** and **MySQL default credentials** (both moved to the backlog — a `mongo` image alone
is ~250 MB, and Postgres covers default credentials), and the **public MinIO bucket**, which becomes a mock
object store inside `fogwick-ssrf` (MinIO's server is AGPL-3.0 and its community distribution has changed;
a 200-line mock is lighter and has no licence question).

### 1.2 Per-lab ground truth sketch

Each row: **flags** · **scanner should find** (expected, with location granularity and `detectableBy`) ·
**must not report** (decoys). Phase 1/2 turns these into `lab.yaml`.

**1. `acme-shop-sqli` ★** — worked example A in [lab-format.md](lab-format.md#10-worked-example-a--web-acme-shop-sqli).
- Flags: `admin-panel` (100).
- Find: CWE-89 · `POST /login` param `username`|`password` · remote-check · proof flag.
- Must not: CWE-89 on `/search` (bound parameters); CWE-352 on `/login` (valid CSRF token).

**2. `ledgerly-reports`** — Fictional bookkeeping app; the year filter on report export is concatenated into a
numeric SQL context; errors are suppressed, so only UNION/boolean techniques work.
- Flags: `vault-entry` (150) — row in a table not referenced by the UI.
- Find: CWE-89 · `GET /reports` param `year` (query) · remote-check · proof flag.
- Must not: CWE-89 on `/reports/export?format=` (allow-listed enum); CWE-89 on `GET /api/accounts/{id}`
  (parameterised); CWE-209 (no SQL errors are ever returned).

**3. `parcelpost-xss`** — Parcel tracker with support notes; a headless "support agent" bot (Chromium,
no egress) reviews new notes and reported links.
- Flags: `support-session` (150) — stored XSS steals the agent's session; `link-report` (100) — reflected XSS
  in a URL the agent opens.
- Find: CWE-79 · `POST /parcels/{id}/notes` param `note` · remote-check · proof flag; CWE-79 · `GET /track`
  param `q` · remote-check · proof flag.
- Must not: CWE-79 on `/track` param `carrier` (escaped); DOM sink on `/help` (uses `textContent`); CWE-1004
  on the agent cookie *after* patch (patched variant sets HttpOnly).

**4. `pinghub-cmdi`** — "Network diagnostics" page that shells out to `nslookup` (no `ping`, which would
need `NET_RAW`).
- Flags: `host-file` (100) — `/opt/pinghub/flag`.
- Find: CWE-78 · `POST /tools/lookup` param `host` · remote-check · proof flag.
- Must not: CWE-78 on `/tools/whois` param `domain` (regex-validated, argv list, no shell).

**5. `folderwell-portal`** — Document portal with four classic misconfigurations; the benchmark-heavy lab.
- Flags: `traversal` (100) — `/etc/folderwell/flag` via download; `env-key` (100) — the key in `.env` unlocks
  `/api/internal`.
- Find: CWE-22 · `GET /download` param `file`; CWE-538/CWE-200 · path `/.env`; CWE-942 · `GET /api/me`
  (reflects any Origin with credentials) · proof `solver:cors-reflects-origin`; CWE-601 · `GET /logout` param
  `next` · proof `solver:open-redirect`.
- Must not: CWE-22 on `/preview?file=` (canonicalised + jailed); CWE-601 on `/login?next=` (relative paths
  only); CWE-942 on `/api/public` (`*` without credentials, intended).
- *Moved to lab 16 (Cameron, 2026-11-29):* the exposed `.git`, its `git-history` flag, its CWE-538 finding and
  the `/static/.gitkeep` decoy (§1.4).

**6. `greetcard-ssti`** — E-card designer whose preview renders the user's message *as a template*.
- Flags: `render-rce` (150) — `/flag` read via template evaluation.
- Find: CWE-1336 (CWE-94 accepted) · `POST /preview` param `message` · remote-check · proof flag.
- Must not: CWE-1336 on `/cards/{id}` `title` (passed as a variable, autoescaped); CWE-79 on `/preview`
  (output is escaped — the flaw is server-side).

**7. `tallycrate-xxe`** — Invoice importer using an entity-resolving XML parser; in-band only (no egress means
no out-of-band XXE — scanners that need OAST must say so in `limitations`).
- Flags: `xxe-file` (150) — `/etc/tallycrate/flag` echoed back in the parsed invoice.
- Find: CWE-611 · `POST /import` (XML body) · remote-check · proof flag.
- Must not: CWE-611 on `/api/import-v2` (defusedxml); CWE-776 (entity expansion limits are set).

**8. `snapfolio-upload`** — Portfolio site; avatar upload checks only the client-side MIME type and stores
files in an executable path. Uploads live on a tmpfs, so a reset wipes web shells.
- Flags: `webshell` (150) — `/var/www/flag` read through an uploaded script.
- Find: CWE-434 · `POST /account/avatar` param `avatar` · remote-check · proof flag.
- Must not: CWE-434 on `/account/banner` (extension + magic check, random name, served from a
  non-executing path).
- Note: needs `security.readOnly: true` + tmpfs for `uploads/` and Apache run dirs; runs on 8080 as www-data.

**9. `tasktide-api`** — Multi-tenant task API with an OpenAPI document at `/openapi.json`.
- Flags: `other-tenant` (100) — another tenant's project; `self-promotion` (150) — `/api/v1/admin/flag`
  after mass-assigning `role`.
- Find: CWE-639 · `GET /api/v1/projects/{id}` param `id` (path) · authenticated-session remote-check · proof
  flag; CWE-915 · `PATCH /api/v1/users/me` param `role` (body) · proof flag.
- Must not: CWE-639 on `GET /api/v1/invoices/{id}` (owner check); CWE-915 on `PATCH /api/v1/users/me`
  `email` (allow-listed field).
- Patched control maps naturally (owner checks + field allow-list).

**10. `numbat-jwt`** — Ride-share token service with three API generations.
- Flags: `payouts` (150) — v2 accepts `alg: none`; `fleet-key` (150) — v1's HS256 secret is in the 200-word
  wordlist shipped with the lab.
- Find: CWE-347 · `GET /api/v2/payouts` (header `Authorization`) · proof flag; CWE-1391 (CWE-521 accepted) ·
  service-level on `/api/v1/` · proof flag.
- Must not: CWE-347 / CWE-1391 on `/api/v3/*` (RS256, algorithm pinned, key not guessable).

**11. `orreryql-graphql`** — GraphQL API for a fictional space-logistics firm.
- Flags: `hidden-mission` (150) — another crew's private mission via `node(id:)`.
- Find: CWE-200 · `POST /graphql` introspection enabled · proof `solver:introspection-enabled`; CWE-639 ·
  `POST /graphql` param `node.id` (graphql) · proof flag.
- Must not: CWE-639 on `mission(id:)` (owner check); CWE-400 "batching/alias DoS" (query cost limit set).

**12. `joystash-redis` ★** — worked example B in [lab-format.md](lab-format.md#11-worked-example-b--database-joystash-redis).
- Flags: `cache-secret` (50), `admin-session` (150).
- Find: CWE-306 · service `cache` · remote-check; CWE-345 · `/admin` (session forgery).
- Must not: CWE-306 on `metrics` (requirepass set, same banner); a fixed Redis CVE by banner.
- **As built (1.1.0, D1-9): Valkey 9.1.3** (BSD-3-Clause), not Redis. Valkey answers `INFO` with a constant
  `redis_version:7.2.4` next to `server_name:valkey` / `valkey_version:9.1.3`, so banner-only checks map old Redis
  CVEs onto it (measured: Nuclei's CVE-2025-49844/46817/46818/46819 templates fire; they also fired on the
  fixed Redis 7.2.17 build). Those CVEs are `mustNotReport` above `possible` confidence and `tolerate`d at
  `possible` by banner (D1-15); CVE-2026-130822 (real in 9.1.3, fixed in 9.1.4) is recorded as incidental — an
  `allow` entry, never a false positive — until the re-pin to 9.1.4 on or after 2026-12-02 (D1-14).
- **Scanner identification check (1C, recorded for D1-9)** — does it still look like Redis protocol?

  | Scanner | Redis 7.2.17 vuln / patched | Valkey 9.1.3 vuln / patched | How |
  |---|---|---|---|
  | Nuclei v3.11.1, nuclei-templates v10.5.3 (12 Redis-protocol templates) | yes (`exposed-redis`, `redis-default-logins`, `redis-info`, 4 CVE templates) / yes (`redis-detect`) | **yes — the same 12 matches** / yes (`redis-detect`) | run, on the internal lab network |
  | Kanine `service_fingerprint` | yes, "Exposed Redis Service", version 7.2.17 / yes | **yes**, product Redis, version 7.2.4 (banner shows `server_name:valkey`) / yes | run (Kanine's code from a read-only copy) |
  | Kanine CVE mapping, Nuclei integration | no Redis CVEs (library stops at 7.2.3; network templates excluded by default) | same | static |
  | Sero | no native Redis check (6379 not in its port list; its regex misses `redis_version:`); covered through its Nuclei route | same, by inference | static |

  Benchmark notes: Kanine reports "Exposed Redis Service" (high) on `metrics` and on the patched `cache` from
  the port alone — a decoy hit if its adapter maps it to CWE-306/287. Nuclei's JavaScript templates varied
  between runs once (2 of 12 matches on the first Redis run, 12 on every later run).
- Real Redis versions are only for infra-suite labs that test version detection, decided per lab (D1-9).

**13. `harbourline-data`** — Shipping company's data tier: Postgres with the default superuser password,
and an Elasticsearch-*style* search API (our own mock, honest `harbourline-search` banner — real
Elasticsearch/OpenSearch needs 400–800 MB and ≥ 512 MB heap, and would bring Elastic branding).
- Flags: `pg-loot` (100) — table `manifests_private`; `search-loot` (100) — index `customs-holds`.
- Find: CWE-1392 (CWE-521 accepted) · service `db` · remote-check · proof flag; CWE-306 · service `search` ·
  remote-check · proof flag.
- Must not: CWE-1392 on `reports-db` (same Postgres banner, strong password); CVEs for the pinned Postgres
  minor by banner (tolerate at `possible` only).

**14. `fileferry-legacy`** — "Legacy file server" box: anonymous FTP, an SMB share open to null sessions, and
SSH with a weak password for brute-force practice (OpenSSH `MaxAuthTries 3` + `PerSourcePenalties`, internal
only, 200-word wordlist shipped).
- Flags: `ftp-drop` (50), `smb-share` (100), `ssh-user` (150).
- Find: CWE-284 · service `ftp` (anonymous login); CWE-287 · service `smb` (null session); CWE-1391 · service
  `ssh` · all remote-check · proof flags.
- Must not: CWE-1391 for `root` (root login disabled); CVE-2024-6387 by banner (pinned OpenSSH is a fixed
  release — re-verify at pin time); SMBv1 (disabled).
- Access: FTP is attack-box-only (`expose: none`) because passive-mode data ports don't survive a TCP
  forwarder; SMB and SSH are `tcp`. `attackBox: required`.

**15. `fogwick-ssrf` ★** — "Fogwick Cloud" (fictional) link-preview service. SSRF reaches a mock instance
metadata service, whose temporary credentials open a mock object store; one bucket is also public.
- Flags: `metadata` (100) — in the mock user-data; `private-object` (150) — read with stolen credentials;
  `public-bucket` (50) — listable without credentials.
- Find: CWE-918 · `POST /preview` param `url` · remote-check · proof flag; CWE-522 · service `metadata`
  (credentials served unauthenticated) · proof flag; CWE-284 (CWE-732 accepted) · service `storage` path
  `/public-assets` · proof flag.
- Must not: CWE-918 on `/api/webhook-test` (scheme + host allow-list, resolved-IP check).
- As built (1.0.1, D1-8): the metadata service stays on `metadata.fogwick.internal`; the ground truth doesn't
  assume a scanner probes `169.254.169.254` (such payloads get a connection error), and `expected[].notes` say
  the SSRF is provable in-band (loopback, `http://web:8080/`, or the hostname from `/help`) while blind/OOB
  detection waits for Phase 2's callback catcher.
- Spike 1B-b (environment.md §7): link-local works on Docker Desktop, but only one network per engine can hold
  `169.254.169.0/24`, so only one instance at a time; 1B builds the fallback hostname (roadmap D1-8).
- Open: whether the metadata mock gets a link-local address (`169.254.169.254`) on a dedicated internal
  network so generic SSRF payloads work; Docker accepting that subnet on Docker Desktop is a Phase 1 spike
  item. Fallback: hostname `metadata.fogwick.internal`.

### 1.3 Backlog (not in the first 15)

MongoDB without auth (harbourline 1.1) · MySQL default credentials · NoSQL injection · insecure
deserialisation (pickle) · LDAP anonymous bind/injection · SNMP `public` (UDP: attack-box only) · TLS weak
configuration (overlaps Tooling's `tls-weak` host) · CSRF · clickjacking headers · HTTP request smuggling
(needs a proxy chain) · race condition / business logic · OAuth misconfiguration mock · prototype pollution
(Node) · a Kubernetes-API mock · **a self-hosted Gitea** (later candidate, noted 2026-11-29): an anonymously
readable repository whose history leaks a deploy token that works against the instance. Gitea is MIT
(`go-gitea/gitea`, checked 2026-11-29; re-check at pin time) and would run from its official image as an
external app, like the packs in §3, not vendored.

### 1.4 Lab 16: `kettlecrest-vcs` (approved 2026-11-29, built in Phase 2)

Requested by Cameron as a dedicated git-exposure lab for the **first Phase 2 benchmark runs**, and approved on
2026-11-29 with the answers under *Decided* below. Before it, the catalogue only folded `.git` into Folderwell
(lab 5), which now hands its `.git` flag and finding to this lab. Built in Phase 2, slice 2B (roadmap).

**16. `kettlecrest-vcs`**: Kettlecrest Roasters, a fictional coffee roaster's shop and wholesale site
(`kettlecrest.example`). It deploys by pulling into the web root, so the static handler serves `/.git/`, but
with no directory listing. The attacker has to fetch the known files (`HEAD`, `config`, `index`, `refs/…`,
`logs/HEAD`, `packed-refs`, `objects/info/packs`) and walk the objects from `HEAD` to rebuild the repository.

- **Flags:**
  - `source` (100): a constant in `app/wholesale_pricing.py`, a module that is in `HEAD`'s tree but never
    served (only rendered pages and `/static/` are). Needs the tree, from the index or `HEAD`'s tree object.
  - `history-env` (150): a `.env` added in an old commit ("add local config") and deleted two commits later
    ("remove secrets from repo"). It's in neither `HEAD`'s tree nor the index, only in the history, so it needs
    the parent commits. Its `ADMIN_API_KEY` value is the flag.
  - `admin-api` (100): `GET /api/admin/orders/export` with `Authorization: Bearer <ADMIN_API_KEY>` returns it.
    The credential leaked in the history still works against the live app.
- **Per-instance history.** At start, the entrypoint builds the repository on a size-capped tmpfs (about
  `size=8m`, counted by the capacity guard, D1-10) with the real `git` binary. It runs a fixed script of about
  six commits by fixed fictional authors at `example.com`, with fixed dates (`GIT_AUTHOR_DATE`,
  `GIT_COMMITTER_DATE`), and keeps loose objects (no `gc` or pack) with `index` and `logs/HEAD` present.
  Only the flag values differ per instance: they arrive as `IAV_FLAG_*` and are scrubbed after use, as in the
  other labs. So commit hashes differ per instance while the structure stays the same. **Nothing secret-shaped
  is committed to IAV's repo:** the templates hold placeholders, not key-looking literals, so the gitleaks
  guard stays clean without allowlist entries (to be confirmed by the pre-commit hook when it's built).
- **Find** (`expected[]`):
  - `vcs-exposed`: CWE-527, also accepting CWE-538 and CWE-200. Real scanners key this check differently: ZAP's
    alert 200004 is tagged CWE-527, its hidden-file alert CWE-538, and Nuclei's `git-config` template
    CWE-200 (checked 2026-11-29). Path `/.git/**` (lab-format §7.1: `/.git` and everything below it) ·
    remote-check · proof `flag:source`. CWE-200 is broad, so it counts **only under that path**: a CWE-200
    elsewhere on the service, or with no path, isn't a match for this entry (benchmark §4, step 3).
  - `secret-in-history`: CWE-540, CWE-798 · service level · remote-check · proof `flag:history-env`.
  - `admin-api` is an **objective only**, not a scored finding: a scanner that finds the secret isn't
    penalised for not trying it against the API.
- **Must not** (`mustNotReport[]`):
  - **Patched control:** `/.git/*` returns a **soft 404**, status 200 with the site's "Page not found" page.
    With `--with-controls` the expected entries become decoys, so a `.git` report based on the status code
    alone is a confirmed FP, the classic false positive for this check.
  - **Both variants:** `/.svn/**`, `/.hg/**` and `/.bzr/**` (e.g. `/.svn/entries`, `/.hg/requires`,
    `/.bzr/README`) hit the same soft-404 catch-all. CWE-527, CWE-538 or CWE-200 there is a decoy
    (status-only checks for other version-control systems).
  - **Both variants:** `.git` reported on `/static/.gitkeep` (moved from Folderwell): an empty placeholder
    file, not a repository.
- **Allowed, not scored** (`allow[]`): `/.gitignore` is served in both variants. It goes in `allow[]` rather
  than `tolerate[]`, because the file really is public, so a confident report shouldn't turn into an FP. It
  isn't under `/.git/**`, because the prefix form matches whole path segments.
- **Solver:** a dependency-free Python walk (fetch `HEAD` and refs, inflate loose objects with `zlib`, walk
  commit → tree → blobs and the parent commits), so the lab's proof doesn't depend on a third-party dumper.
  On the patched control it captures nothing.
- **Attack box** (built in Phase 3): add `git` and **git-dumper** (MIT, on PyPI so it can be hash-pinned;
  checked 2026-11-29, re-check at pin time). Also MIT: GitTools (shell) and goop (Go). Not dvcs-ripper
  (GPL-2.0): pulling it wouldn't be vendoring, but nothing needs it.
- **Licences:** the lab is original (MIT). `git` in the image is the distribution package (GPL-2.0),
  installed, not vendored, like any base-image package.
- **Name:** web-checked 2026-11-29. "Kettlecrest" turned up no product, company or game. "Tidewell" was
  rejected (a tide-times iPhone app); "Quillmere" was also clear, as a fallback. The id avoids "git" too.

**Decided** (Cameron, 2026-11-29, approving the proposal):

1. **Folderwell:** its `.git` flag and finding move into this lab (§1.2 #5). Folderwell keeps traversal,
   `.env`, CORS and the open redirect (two flags; CWEs 22, 538, 942, 601).
2. **Numbering:** this lab is #16, and the proposed `infra-core` labs (§2.1, not yet approved) are 17–19.
3. **Phase:** built in Phase 2. The first benchmark runs are `web-core` with labs 1, 15 and 16, plus a small
   `services-core` suite with `joystash-redis` (12): Joystash is the lab with the tolerated
   compatibility-banner rule (D1-15), so without it the three-outcome scoring would ship untested (§2).
4. **Matcher:** a path may end in `/**`, an additive change to `iav.lab.v1` recorded in the lab-format
   changelog (lab-format §14). Broad CWEs such as CWE-200 count only when the finding's location falls under
   the expected path, so a generic CWE-200 elsewhere on the service can't become a TP for `.git` exposure. A
   unit test covers it (roadmap, slice 2A).

## 2. Proposed suites

| Suite | Labs | Purpose |
|---|---|---|
| `web-core` | 1–8, 15, 16, 21, 22 (Phase 2's first runs: 1, 15, 16, 22) | Kanine web checks: injection, XSS, traversal, misconfig, SSRF, exposed version control, client-side secrets |
| `api-core` | 9–11, 22 | Kanine API engine: BOLA, mass assignment, JWT, GraphQL |
| `secrets-core` (2026-12-06) | 16, 20, 21, 22 | Secrets in git history and in HTTP responses: gitleaks- and trufflehog-style detection, with decoys that look like secrets ([benchmark-boxes.md](benchmark-boxes.md)) |
| `services-core` (was `network-services`; renamed 2026-11-29) | 12–14, 22 (Phase 2's first runs: 12, 22) | Sero: unauthenticated services, default/weak credentials, banner-vs-fix traps. Joystash's compatibility-banner trap exercises the tolerated outcome (D1-15) |
| `tooling-accuracy` (proposed) | Tooling's approved host list (`deb10-legacy`, `deb10-backported`, `ubu1804-legacy`, `alpine312-legacy`, `rocky84-legacy`, `tls-weak`, `ssh-legacy` + patched controls, Juice Shop, VAmPI) ported to `infra-cve` labs | IAV is the accuracy lab (D0-9, decided); `infra-core` below is the first concrete part of it |
| `infra-core` (proposed, §2.1) | 17–19 + their patched controls | Sero: authenticated package checks, banner-vs-fix traps, weak TLS |

**Phase 2's first runs** (Cameron, 2026-11-29; lab 22 added 2026-12-06): `web-core` with the labs built by
then (1, 15, 16 and 22), and `services-core` with Joystash (12) and lab 22. `services-core` is `network-services` renamed (Cameron, 2026-11-29): one
suite that grows to 12–14 as Phase 3 builds labs 13 and 14, named like `web-core`, `api-core` and
`infra-core`. (`docs/spec.md` keeps the old name in its example, verbatim.)

### 2.1 Proposed `infra-core` suite for Sero (D0-7 follow-up, for Cameron to approve)

Three new built-in `infra-cve` labs, each with a **fully patched control variant** (same services, same
ports, everything updated), so any finding on a control is a confirmed false positive. All fictional
(hostnames under `*.example`, Faker users), no egress, and the packages are frozen at build time — the image
is the pinned artefact, so a rebuild never silently patches a lab.

| # | Proposed id | What it is | Ground truth (sketch) |
|---|---|---|---|
| 17 | `oldtown-distro` | An outdated-distro host (Debian 10 base with packages frozen at a dated snapshot) running OpenSSH, with a low-privilege `auditor` account whose credentials are given to the scanner for **authenticated package checks** (`dpkg -l` / OS release). A second service on the same base has Debian **backported fixes** applied while keeping old-looking version strings | `expected[]`: a curated set of CVEs whose fixed version is above the installed package (10–20, CVE-keyed, `detectableBy: [authenticated]`, proof `solver:<check>` that reads the package version). `mustNotReport[]`: CVEs the backports fix even though the upstream version looks vulnerable — the classic "version-only" false positive |
| 18 | `bannerbay-services` | Old **OpenSSH and nginx banners**: one host really runs old builds; a twin host shows the same banners on patched distro packages | Real-old host: CVEs by banner, `tolerate` at `possible` for `banner` method (version-only), confirmed only by `remote-check` where a safe check exists. Twin host: the same CVEs are `mustNotReport` above `possible` confidence |
| 19 | `weakcipher-tls` | A **weak TLS endpoint**: TLS 1.0/1.1 enabled, 3DES (SWEET32), 1024-bit DH (Logjam), an expired self-signed certificate, no HSTS | CWE-326/327/295/319-keyed entries with `solver:<check>` proofs (the solver does the handshakes). Control: TLS 1.2+ only, modern suites, a valid certificate from the lab's own fictional CA |

Things to decide or verify before building (Phase 3, with the rest of the catalogue):

- **`SYS_CHROOT` for sshd.** OpenSSH's privilege separation chroots, so `sshd` fails with `cap_drop: [ALL]` plus
  the L-N05 allowlist; `fileferry-legacy` has the same need. Options: add `SYS_CHROOT` to the allowlist for
  services declaring `security.capabilities` with a reason (Docker grants it by default), or ship sshd
  builds patched not to chroot (not recommended: then it isn't the real package). **Decision for Cameron
  (lab security policy).**
- **Scan credentials in `lab.yaml`.** Authenticated checks need a schema field, e.g.
  `scanCredentials: [{service, kind: ssh-password|ssh-key, username, secretRef}]`, with the secret derived
  per instance like flags. A lab-format change → lands with benchmark mode (Phase 2).
- **Licences.** Debian packages are redistributable (DFSG); the images are built from official Debian
  archives at a pinned snapshot date (`snapshot.debian.org`), never from third-party "vulnerable distro"
  images.
- **Windows/WinRM targets stay outside IAV** (decided): Windows containers can't run on the Linux engine IAV
  drives, and WinRM/patch-level checks need real Windows installs, so Sero's Windows checks run against
  separate VMs that IAV doesn't manage. benchmark.md's external mode can still score such a run if its findings are submitted with
  a hand-written ground-truth file — out of scope until asked for.

## 3. External packs

Checked 2026-11-26. SPDX IDs from the GitHub licence API; image facts from the Docker Hub API and GHCR.
"Official" = the project's README documents the image (none is a Docker Verified Publisher; vulhub carries
Docker's Sponsored-OSS badge). Quotes are limited to licence titles/grant phrases; follow the links for full
texts. **Rule for all packs: pull the official image by digest and write our own compose; never mirror or
re-host images, never vendor GPL/AGPL source into this MIT repo.** Our compose files that merely name an
image are our own MIT code. (Assessment, not legal advice.)

| Pack | Licence (quoted) | Link | Official image | Pull / vendor / neither | Notes | Recommendation |
|---|---|---|---|---|---|---|
| **vulhub** | MIT — "Permission is hereby granted, free of charge…" — **covers vulhub's compose/Dockerfiles only**; each image bundles upstream software under *its* licence | [LICENSE](https://github.com/vulhub/vulhub/blob/master/LICENSE) | `vulhub/<app>:<ver>` (189 repos) | **Pull** by digest, per env | 334 envs, 88 multi-service, 25 need `build:` (egress at build). None bind 127.0.0.1. Some upstreams are proprietary (Oracle WebLogic/DB, Adobe ColdFusion, Atlassian, JetBrains TeamCity). Two envs need `privileged`. | **Yes, Phase 5**, curated allowlist of open-source upstreams only; exclude proprietary and privileged envs. Ground truth = CVE-keyed `expected[]`. Best source for `infra-cve` + banner-trap labs. |
| **OWASP Juice Shop** | MIT — "under the terms of the MIT license" (code); the companion guide is CC BY-NC-ND 4.0 | [LICENSE](https://github.com/juice-shop/juice-shop/blob/master/LICENSE) | `bkimminich/juice-shop` | **Pull** | 1 container, ~119 MB, amd64+arm64, current (v20.4.0, 2026-11). Web3 (Sepolia), Google OAuth and font challenges need internet → unavailable offline. | **Yes, first external pack.** Don't copy guide text (NC-ND) into hints/writeups; derive ground truth from its MIT challenge metadata. |
| **VAmPI** | MIT — "Permission is hereby granted, free of charge…" | [LICENSE](https://github.com/erev0s/VAmPI/blob/master/LICENSE) | `erev0s/vampi` | **Pull** | 1 container, 43 MB, amd64+arm64. `vulnerable=0` mode = a ready-made **patched control**. README uses all-interface `-p 5000:5000` → rewrite. | **Yes.** Already in Tooling's approved lab host list. |
| **DVGA** | MIT — "Permission is hereby granted, free of charge…" | [LICENSE.md](https://github.com/dolevf/Damn-Vulnerable-GraphQL-Application/blob/master/LICENSE.md) | `dolevf/dvga` | **Pull** | 1 container, 419 MB, **amd64 only**, last release 2025-05. Assets bundled, no egress needed. | **Yes**, optional (arm64 hosts can't run it). |
| **DVWA** | GPL-3.0 — "GNU General Public License… version 3" | [COPYING.txt](https://github.com/digininja/DVWA/blob/master/COPYING.txt) | `ghcr.io/digininja/dvwa` (not the stale `vulnerables/web-dvwa`) | **Pull** — **do not vendor** (GPL) | 2 containers (+ `mariadb`), ~213 MB, amd64+arm64, current. reCAPTCHA module needs internet. Security level `impossible` = a patched control. | **Yes**, training pack; overlaps Juice Shop for benchmarks. |
| **OWASP WebGoat** | GPL-2.0-or-later (SPDX tag in LICENSE.txt; GitHub shows NOASSERTION) | [LICENSE.txt](https://github.com/WebGoat/WebGoat/blob/main/LICENSE.txt) | `webgoat/webgoat` | **Pull** — **do not vendor** | 1 container (WebGoat + WebWolf, 2 ports), ~303 MB, amd64+arm64, current. README itself advises disconnecting from the internet. | **Yes**, training-only (lesson-driven, poor fit for scanner scoring). |
| **OWASP crAPI** | Apache-2.0 — "perpetual, worldwide, non-exclusive, no-charge… copyright license" | [LICENSE.md](https://github.com/OWASP/crAPI/blob/develop/LICENSE.md) | `crapi/crapi-*`, `crapi/mailhog`, `crapi/gateway-service` | **Pull** every image by digest | **10 containers**, ~1.1 GB + Postgres/Mongo/Chroma; `chromadb/chroma:latest` unpinned upstream → we pin. Chatbot needs an external LLM API → disable. Compose defaults to 127.0.0.1. | **Optional "large" pack**, not in CI. |
| **OWASP Mutillidae II** | GPL-3.0 — "GNU General Public License Version 3" | [LICENSE](https://github.com/webpwnized/mutillidae/blob/main/LICENSE) | `webpwnized/mutillidae:{www,database,ldap,…}` | **Pull**; write our own compose (theirs is GPL) | 5 containers, **amd64 only**, current (2.12.7). | **Optional**, training pack. |
| **OWASP WrongSecrets** | **AGPL-3.0** — "GNU Affero General Public License Version 3" | [LICENSE](https://github.com/OWASP/wrongsecrets/blob/master/LICENSE) | `jeroenwillemsen/wrongsecrets:latest-no-vault` | **Pull** — **never vendor** | 1 container, ~548 MB; Docker mode covers a subset of challenges; egress needs UNVERIFIED. | **Optional**, training-only (secrets hygiene, not scanner accuracy). |
| OWASP NodeGoat | Apache-2.0 | [LICENSE](https://github.com/OWASP/NodeGoat/blob/master/LICENSE) | none (`build: .`) | **Neither** | No image; last push 2024-06. | No (revisit if an official image appears). |
| DVWS-node | GPL-3.0 | [LICENSE](https://github.com/snoopysecurity/dvws-node/blob/master/LICENSE) | none | **Neither** | No published image; compose binds `0.0.0.0:80`. | No for now. |
| Damn Vulnerable RESTaurant | GPL-3.0 | [LICENSE](https://github.com/theowni/Damn-Vulnerable-RESTaurant-API-Game/blob/main/LICENSE) | none | **Neither** | Compose needs `privileged: true` + `SYS_ADMIN` → fails L-N01/L-N05 by design. | No. |
| vAPI | GPL-3.0 | [LICENSE](https://github.com/roottusk/vapi/blob/master/LICENSE) | `roottusk/vapi` (2021, amd64) | **Neither** | Abandoned image; exposes MySQL on all interfaces. | No. |

**Scanners used as benchmark subjects** (2026-12-06). These aren't packs: IAV runs them against its labs and
scores what they report. Same rule as the AGPL packs: pull the official image by digest; never vendor it,
modify it or bundle it into an IAV image. IAV's adapters only parse their output. Nuclei, ZAP, Trivy and Grype
are re-checked at pin time (roadmap, Phase 2).

| Scanner | Licence (SPDX, GitHub licence API) | Link | Official image | Use in IAV |
|---|---|---|---|---|
| **gitleaks** | MIT | [LICENSE](https://github.com/gitleaks/gitleaks/blob/master/LICENSE) | `zricethezav/gitleaks` (v8.30.1 already pinned by digest for IAV's own secret scan) | Benchmark subject for `secrets-core` (JSON and SARIF adapters); also IAV's pre-commit and CI secret scan |
| **trufflehog** | **AGPL-3.0** | [LICENSE](https://github.com/trufflesecurity/trufflehog/blob/main/LICENSE) | `trufflesecurity/trufflehog` (pinned by digest at first use, B1) | Benchmark subject for `secrets-core`, always with `--no-verification`. **Never vendored, modified or bundled into an IAV image**; the adapter only parses its JSON output (Cameron, 2026-12-06) |

**OWASP marks.** Juice Shop, WebGoat, crAPI, Mutillidae, WrongSecrets and NodeGoat are OWASP projects. Per
OWASP's [mark usage guidelines](https://github.com/OWASP/www-policy/blob/master/operational/mark-usage-guidelines.md):
name them only to identify them, ship no OWASP logos, and add "IAV is not affiliated with or endorsed by the
OWASP Foundation" to the pack pages and README.

**Things still UNVERIFIED:** per-environment egress for vulhub; WebGoat and Mutillidae runtime egress; whether
crAPI's chatbot can point at a local LLM endpoint; redistribution terms of vulhub's proprietary-software
images (moot if we never re-host and exclude them).

## 4. Decisions

Decided by Cameron on 2026-11-27 (roadmap decision log):

1. **All 15 built-in labs**, including `fileferry-legacy` (the only network-service lab) — D0-7.
2. Phase 1 trio: `acme-shop-sqli`, `joystash-redis`, `fogwick-ssrf` — D0-6.
3. External packs order for Phase 5: Juice Shop → VAmPI → curated vulhub → DVWA → DVGA → WebGoat; crAPI,
   Mutillidae and WrongSecrets optional; the four "neither" rows rejected — D0-14. No pack import until the
   policy proxy is in place and tested (D0-15).

Decided by Cameron on 2026-11-29: lab 16 `kettlecrest-vcs`, built in Phase 2, with Folderwell's `.git` moved
into it and the proposed `infra-core` labs renumbered 17–19 (§1.4).

Decided by Cameron on 2026-12-06 (roadmap decision log): the benchmark boxes. New labs 20 `quillmere-repo`,
21 `pennyloft-spa` and 22 `hushmoor-decoy`; the `secrets-core` suite; lab 22 in every suite; lab 16 built in
slice B1; trufflehog as a benchmark subject under the AGPL rule above (§3). Specs are in
[benchmark-boxes.md](benchmark-boxes.md) §4. Labs 3–7 and 9 gain safe twins when they're built (B2a, B2b).

Still open: the `infra-core` suite (§2.1), including the `SYS_CHROOT` question it shares with
`fileferry-legacy`.
