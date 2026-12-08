# Lab format — `iav.lab.v1`

Status: **Phase 0 draft for the gate.** This finalises the draft in [spec.md](spec.md) → *Lab format*.
Machine-readable schema: [`schemas/lab.v1.json`](../schemas/lab.v1.json) (JSON Schema 2020-12).
Places where this doc differs from the spec draft are listed in §12 and in the roadmap decision list.

---

## 1. Lab directory

```
labs/<id>/
  lab.yaml               # the manifest (this doc)
  compose.yaml           # services, written like ordinary Compose, with the restrictions in §3
  variants/patched.yaml  # optional extra override for the patched control (or use variant env)
  src/<service>/         # Dockerfile + app source for built-in images
  solve/solve.py         # solver (§6)
  writeup.md             # unlocked after a solve or by an instructor
  CHANGELOG.md           # one entry per version (§9)
```

Rules:

- **All lab content is baked into images.** compose.yaml never references files on the host: no bind mounts, no
  file-based `configs`/`secrets`, no `env_file` outside the lab directory. Reasons: Principle 1 (no host
  mounts), Principle 7 (reproducible), and because the API runs `docker compose` *inside a container* against
  a remote engine (via the socket proxy), so host paths wouldn't resolve anyway.
- Built-in images are **prebuilt** (the API can't build — no buildx) and referenced **by digest** at launch.
  Until Cameron approves publishing to a registry (decided 2026-11-27: no push until then), `iav labs build`
  builds them with the local Docker as `localhost/iav-lab-<id>-<service>:<version>`, CI builds them without
  pushing, and the API resolves each tag to its local digest at launch and records it (architecture §5.2).
  Once publishing is approved, `iav lab pin` writes registry digests into compose.yaml and release mode
  requires them (L-N12).

## 2. `lab.yaml` reference

| Field | Req. | Notes |
|---|---|---|
| `schema` | ✓ | `iav.lab.v1` |
| `id` | ✓ | kebab-case, 3–40 chars, = directory name, never reused |
| `name`, `summary` | ✓ | Spoiler-free. `summary` ≤ 160 chars (catalogue card) |
| `briefing`, `objectives[]` | | Markdown briefing; objectives can be tied to a flag so they tick on capture |
| `version` | ✓ | semver; rules in §9 |
| `category` | ✓ | `web` · `api` · `database` · `service` · `infra-cve` · `cloud-mock` · `multi-host` |
| `difficulty`, `estMinutes` | ✓ | `easy` · `medium` · `hard` · `insane` |
| `tags[]` | | Free-form search words only (`sqli`, `redis`) |
| `classification` | | `owasp: ["A05:2025", "A03:2021"]`, `owaspApi: ["API1:2023"]` — **edition-qualified** (§12) |
| `source` | ✓ | `{type: builtin\|external, licence: <SPDX>}`; external also needs `pack`, `upstream`, `attribution` |
| `services[]` | ✓ | `{name, port, protocol: http\|https\|tcp, expose: proxy\|tcp\|none}`, optional `resources`, `security` exceptions |
| `resources` | ✓ | `{cpus, memory, pids}` — default limits for **every** container; `services[].resources` overrides |
| `network` | ✓ | `{egress: false}`; `egress: true` needs `egressReason`, an admin opt-in at launch, and shows a banner |
| `attackBox` | | `mode: optional\|recommended\|required\|none`, `networks` (default: networks of exposed services) |
| `ttl` | | `{default: 2h, max: 8h}`; host settings cap both |
| `variants[]` | builtin ✓ | `vulnerable` (default) + `patched` (`control: true`) at least; see §5 |
| `flags[]` | ✓ | `{id, points, location, inject: {service, env\|file}}`; may be empty for external packs |
| `hints[]` | | `{text, cost}` |
| `expected[]` | ✓ | Ground truth (§7). May be empty only for un-curated external packs |
| `mustNotReport[]`, `tolerate[]`, `allow[]` | | Decoys, honest-label tolerances, informational (§7) |
| `benchmark` | | `{ready, suites[]}`; `ready: true` has extra requirements (§7.5) |
| `solver`, `writeup` | builtin ✓ | Paths inside the lab dir |
| `minIav` | | Minimum IAV version that understands this lab |

## 3. Compose conventions

### 3.1 What lab authors write

Ordinary Compose for the services only, plus:

- **No** top-level `name:` — the API sets the project name `iav-<instance>`.
- **No** `ports:` — access is declared in `lab.yaml services[]` and provided by the sidecar.
- **No** `container_name`, `network_mode: host`, `privileged`, host namespaces, devices, bind mounts,
  `docker.sock`, external networks/volumes, `extra_hosts: host-gateway`, custom `dns`, non-local logging
  drivers, `include`/`extends` of anything outside the lab directory. (Full list: §4.)
- **Every service has a `healthcheck`** — `up --wait` and the Launch progress screen depend on it.
- Multi-tier labs may declare several networks (e.g. `front`, `back`); all of them are forced `internal`.
- Interpolation (`${VAR}`) may only use `IAV_*` variables the API provides (`IAV_INSTANCE`, `IAV_VARIANT`).
  Compose interpolates from the CLI's environment, i.e. the API container's; the API also runs compose with
  a scrubbed environment so nothing else could leak (security-model T-3.4).

### 3.2 What the generated override adds

The API writes `override.yaml` per instance (to a private tmpfs, deleted after `up`, because it contains the
flags), merges `compose.yaml` + `variants/<v>.yaml` + `override.yaml`, runs `docker compose config --format
json`, lints the **normalised** result (§4 stage N), and only then runs `up -d --wait`. Teardown is
`down -v --remove-orphans`. For every lab service the override sets:

| Setting | Value |
|---|---|
| labels | `iav.instance`, `iav.lab`, `iav.lab.version`, `iav.variant`, `iav.owner` (the `iav.` prefix is reserved) |
| security | `cap_drop: [ALL]` (+ the compose file's allow-listed `cap_add`), `security_opt: [no-new-privileges:true]` |
| root fs | `read_only: true` + `tmpfs: /tmp` unless `services[].security.readOnly: false` (with reason) |
| limits | `cpus`, `mem_limit` = `memswap_limit`, `pids_limit` from `resources` |
| lifecycle | `restart: "no"` (the reaper owns lifecycle), `logging: {driver: local, max-size: 5m, max-file: 2}` |
| networks | every lab network `internal: true` (unless an approved egress lab), `enable_ipv6: false` and `driver_opts: {com.docker.network.bridge.gateway_mode_ipv4: isolated}` (the host gets no address on it, so a lab can't reach host services through a gateway; push review F4, Docker Engine 28+), labelled with the instance |
| runtime | `runtime: runsc` when the admin enables gVisor and the host has it |
| image volumes | a 64 MB tmpfs over every `VOLUME` the image declares that the lab doesn't mount itself (1B, roadmap D1-10): otherwise Docker adds a writable anonymous volume the normalised output doesn't show |
| flags | `IAV_FLAG_*` env or file per `flags[].inject` (§5) |

…and adds two services:

- **`iav-sidecar`** — the access forwarder (one per instance). On the lab networks of exposed services and
  on `iav-edge` (internal; alias `<inst>.sidecar`). Listens on one port per exposed service (`proxy` and
  `tcp`) and **publishes nothing**: the API writes Traefik routes for the instance — an HTTP router per
  `proxy` service (`<inst>-<svc>.iav.localhost`) and a TCP router per exposed service on the
  `127.0.0.1:<port from range>` Traefik publishes (architecture §4, spike v; D0-3, decided). Binds its
  listeners to its own static edge address and accepts connections only from Traefik's static edge
  address. Our image, pinned by digest, non-root, read-only, `cap_drop: [ALL]`, `no-new-privileges`.
- **`iav-attackbox`** — only when the launch option is on. On `attackBox.networks`, no egress.

## 4. Linter policy

The linter runs in **CI** (every lab, every PR), at **launch** (on the merged, normalised output — defence
in depth against both bad labs and generator bugs), in **Lab Studio**, and on **external-pack imports**
(after the importer's rewrite). An `error` blocks; a `warn` is shown on the lab's badges and in Lab detail.

Stages: **R** = raw compose YAML before Compose touches it · **M** = lab.yaml + cross-references ·
**N** = normalised `docker compose config --format json` of lab + variant + override.

| ID | Stage | Rule | Level |
|---|---|---|---|
| L-R01 | R | `include`/`extends` only of files inside the lab dir; no remote (git/oci/http) sources | error |
| L-R02 | R | no top-level `name:`; no `${VAR}` except allow-listed `IAV_*`; `env_file` only inside the lab dir | error |
| L-R03 | R | service, network, volume, config or secret names starting with `iav-`/`iav_` (reserved for what IAV generates, e.g. `iav-sidecar`) | error |
| L-M01 | M | lab.yaml validates against `schemas/lab.v1.json` | error |
| L-M02 | M | IDs unique (flags, expected, hints, objectives, variants); every reference resolves (`proof: flag:x`, `objectives[].flag`, `flags[].inject.service`, `expected[].service`, `variants[].keep`) | error |
| L-M03 | M | every `services[].name` exists in compose; `expose: proxy` only for http/https | error |
| L-M04 | M | builtin: `solver`, `writeup`, a `control: true` variant; `benchmark.ready` requirements (§7.5) | error |
| L-M05 | M | `network.egress: true` | warn (+ admin opt-in at launch) |
| L-M06 | M | `flags[].inject.file` on a service whose root filesystem is read-only (no `services[].security.readOnly: false`): Compose can't inject a content config into a read-only container (spike 1B-a, §5) | error |
| L-N01 | N | `privileged: true` | error |
| L-N02 | N | `network_mode` `host` or `container:*`; `pid`/`ipc`/`uts`/`userns_mode`/`cgroup` = `host` | error |
| L-N03 | N | volume of type `bind`/`npipe`/`cluster`; external or out-of-project named volumes; anything mentioning `docker.sock` or `DOCKER_HOST` | error |
| L-N04 | N | `devices`, `device_cgroup_rules`, `gpus`, device reservations | error |
| L-N05 | N | `cap_drop` lacks `ALL`; `cap_add` outside {`CHOWN`, `DAC_OVERRIDE`, `FOWNER`, `SETUID`, `SETGID`, `NET_BIND_SERVICE`, `KILL`} | error |
| L-N06 | N | `security_opt` lacks `no-new-privileges:true` or contains `seccomp=unconfined`, `apparmor=unconfined`, `label=disable`, `systempaths=unconfined` | error |
| L-N07 | N | any container without `cpus`, memory and `pids_limit`, or above the host's per-container maximum; `oom_kill_disable`; negative `oom_score_adj`; a tmpfs without a `size` (every tmpfs is capped and counted by the capacity guard; D1-10) | error |
| L-N08 | N | `ports` (or `expose` to the host) on any service in a lab project, the sidecar included — only `iav-edge` (Traefik) publishes host ports | error |
| L-N09 | N | a lab network not `internal` (unless approved egress); non-`bridge` driver; `driver_opts` other than exactly `com.docker.network.bridge.gateway_mode_ipv4: isolated`, or `enable_ipv6` not `false` (the override sets both; push review F4); external networks except `iav-edge` on the sidecar | error |
| L-N10 | N | `sysctls` (one exception: IAV's own `iav-sidecar` with exactly `net.ipv4.ping_group_range: "1 0"`, which turns off unprivileged ICMP); `extra_hosts` with `host-gateway` or addresses outside the instance subnet; `dns`, `dns_search`, `dns_opt` | error |
| L-N11 | N | `container_name`; `scale`/`deploy.replicas` > 1; `cgroup_parent`; `volumes_from`/`external_links` outside the project | error |
| L-N12 | N | image not pinned by digest (release mode) or from a registry outside the allowlist; `build:` at launch; `pull_policy: always` | error (warn in dev mode) |
| L-N13 | N | service without a healthcheck, or `healthcheck.disable` | error |
| L-N14 | N | `logging.driver` other than `local`/`json-file` (syslog/gelf/fluentd ship logs from the *daemon*, around network isolation) | error |
| L-N15 | N | `configs`/`secrets` with a `file:` source | error |
| L-N16 | N | labels with the reserved `iav.` prefix set by the lab | error |
| L-N17 | N | `restart` other than `"no"`; `runtime` other than the admin-selected one | error |
| L-N18 | N | runs as root (no `user`, or uid 0) without `security.runAsRoot` | warn |
| L-N19 | N | `read_only: false` without `security.readOnly: false` | warn |
| L-N20 | N | `ulimits` other than `nofile`/`nproc`; `shm_size` > 256m; `stop_grace_period` > 30s | warn |

The linter never prints environment values (the normalised output contains the flags). Every rule has a
passing and a failing fixture in `api/tests/fixtures/linter/` (slice 1B); a test fails if this table and the
fixtures disagree.

## 5. Flags and variants

**Derivation.** `IAV{<32 hex>}` where the hex is the first 128 bits of
`HMAC-SHA256(server_secret, "iav.flag.v1" ‖ 0x00 ‖ instance_id ‖ 0x00 ‖ flag_id)`. The spec's "instance ID +
flag ID" is kept, with a separator so `ab`+`c` and `a`+`bc` can't collide. Flags are derived, not stored, so
submission is a constant-time compare and a DB leak doesn't leak flags.

**Injection.** `inject.env: IAV_FLAG_<NAME>` (default) or `inject.file: /run/iav/flags/<id>`. Labs follow
**consume-and-scrub**: the entrypoint reads the flag, puts it where the lab needs it (a DB row, a file only
the intended vuln can reach), then `exec env -u IAV_FLAG_… <app>`. Otherwise any RCE or LFI on that service
could read it from `/proc/1/environ` and short-circuit the intended path. Note that `unset` in a shell doesn't
change `/proc/1/environ`; PID 1 has to be `exec`'d with a filtered environment, and any helper that seeds the
flag must exit afterwards. A service's healthcheck passes only once its flag is in place.

`inject.file` uses a Compose content config (`configs: {iav-flag-<id>: {content: …}}`, target the file, mode
0400, owned by the service's user). **Spike 1B-a** (environment.md §7): through IAV's socket proxy this works
only for services with a **writable** root — for a read-only service Compose refuses with "`file` is the sole
supported option", even with a tmpfs at the target directory. So `inject.file` needs
`services[].security.readOnly: false` with a reason (L-M06), and the built-in labs use `inject.env`.

**Variants.** `vulnerable` (default) and `patched` (`control: true`). A variant is an env switch (same image,
`IAV_VARIANT=patched`) or an extra override file. For a control variant the effective ground truth is
computed: every `expected[]` entry not listed in `keep` becomes a `mustNotReport` entry, and the solver must
capture **no** flags. That gives Lab Studio's *control* badge and gives benchmarks free false-positive traps
with identical banners.

## 6. Solver contract

| Aspect | Contract |
|---|---|
| Where it runs | In the `iav-solver` image (Python 3.12 + pinned client libs: requests, redis, psycopg, pymongo, paramiko, PyJWT, lxml, smbprotocol), attached to the instance network like the attack box. **Never from the host** (Principle 6). No egress. |
| Inputs (env) | `IAV_TARGETS` — JSON, in-network addresses: `{"web": {"host": "web", "port": 8080, "url": "http://web:8080"}}` · `IAV_INSTANCE` · `IAV_VARIANT` · `IAV_DEADLINE` (unix seconds) |
| Output | Logs to stderr; **last line of stdout** is JSON: `{"schema": "iav.solve.v1", "flags": {"<flag-id>": "IAV{…}"}, "checks": {"<check-id>": true}, "notes": []}` |
| Exit codes | `0` all flags captured and all checks true · `1` partial · `2` solver/infra error · `3` deadline hit |
| Rules | No hard-coded flags; only hosts in `IAV_TARGETS`; idempotent (re-runnable after *Reset*); default budget 120 s; bounded brute force using the wordlist shipped in the lab dir; seeded randomness |
| CI verdict (vulnerable) | PASS iff captured flags equal the HMAC-derived flags exactly **and** every `proof: solver:<id>` check is true |
| CI verdict (control) | PASS iff no flags captured and every check backing a non-`keep` entry is false |

`iav lab test <id>` runs both verdicts and is what CI and Lab Studio's *Test lab* call. As built in slice 1C it is a
host-CLI command: it launches each variant through the API, runs `solve.py` in `localhost/iav-solver:dev`
(`deploy/solver/`, hash-pinned client libraries) attached only to the instance's `attackBox.networks` (default:
the exposed services' networks) — read-only, `cap_drop: ALL`, no egress — and checks each captured value with
`iav-api`'s `python -m iav_api.flags verify`, which answers only match / no match. A control also fails if its
solver exits 2 or 3 (a crashed solver captures nothing and must not count as a pass). A lab whose
solver fails is **broken** (Principle 3): it's hidden from the catalogue's default view and from every suite.

## 7. Ground truth

### 7.1 `expected[]` — what the lab really contains

```yaml
- id: sqli-login
  title: SQL injection in the login form
  cwe: [CWE-89]                       # any of these matches; specific first, acceptable parents after
  service: web
  location: { method: POST, path: /login, param: [username, password], paramIn: body }
  severity: high
  detectableBy: [remote-check]        # authenticated | remote-check | banner (finding.v1 `method` minus imported)
  proof: flag:admin-panel             # flag:<id> | solver:<check-id> | none
  cves: []                            # infra-cve labs: CVE IDs also match
  ruleIds: { kanine: [kanine:sqli-error] }   # optional aliases; illustrative
```

- **Granularity** is whatever `location` specifies: nothing → service level; `path` → that path (templates
  like `/api/v1/projects/{id}` allowed); `param` → path + parameter. `param` may list several names when one
  flaw is reachable through any of them; several reports of the same entry count as **one** TP.
- **Prefix paths** (added 2026-11-29, §14): a `path` may end in `/**`, which matches that path and every path
  below it, whole segments only. `/.git/**` matches `/.git`, `/.git/config` and `/.git/refs/heads/main`, but
  not `/.gitignore`. `**` is allowed only as the whole last segment and never together with `param`. A path
  of only `/**` is rejected (L-M01): it would match every path on the service, so it's a service-level entry
  in disguise. To say "anywhere on this service", leave out the path (Cameron, 2A review, 2026-12-08). A
  single `*` is a literal character. The form works the same in `mustNotReport[]`, `tolerate[]` and `allow[]`.
- **`location.method` is the HTTP method** (`GET`, `POST`, …, or `ANY`), not finding.v1's detection `method`.
  From Phase 2, when it is set and isn't `ANY`, the matcher compares it with the finding's HTTP method
  (finding.v1 1.1 `asset.httpMethod`), so the location is method + path + parameter (benchmark.md §4, step 3;
  §14).
- **A path-level entry needs the path**, whatever the key. A finding with no path, or with a path outside the
  entry's, doesn't match it. So a broad CWE that an entry accepts only because some scanners tag the check
  that way (CWE-200 on lab 16's `vcs-exposed`) counts only under that path (benchmark.md §4, step 3).
- **`proof`** makes every entry CI-verified: either a flag the solver captures through that flaw, or a named
  solver check (e.g. `solver:cors-reflects-origin`). `none` is allowed but disqualifies `benchmark.ready`.

### 7.2 `mustNotReport[]` — decoys

Things that look vulnerable but aren't: a parameterised twin endpoint, a patched banner, a Redis that does
require a password. A finding matching a decoy is a **confirmed FP** (cannot be triaged as valid). Each
decoy has a `note`; ones added after a real scanner FP carry `regression: <repo>#<commit>`. Entries are
never deleted, only versioned (as in Tooling's lab.md "regression-only growth").

### 7.3 `tolerate[]` — honest labels

Adopted from Tooling's accuracy-lab design: a finding allowed only at or below `maxConfidence` for the listed
`methods` (e.g. a version-only match reported as `possible`). The same finding reported more confidently is
an FP. In particular (D1-15): a banner-only finding at `possible` on a known compatibility banner (Valkey's
constant `redis_version:7.2.4`) is tolerated; the same claim at `probable` or `confirmed` is a false positive.

### 7.4 `allow[]` — informational

Neither scored nor penalised (e.g. "Redis service detected"). Findings with severity `info` are excluded from
scoring by default.

Until Phase 2 adds image-scan baselines, `allow[]` also records **incidental** vulnerabilities — real but
unintended, such as a CVE in a pinned image (joystash's CVE-2026-130822 until it moves to Valkey 9.1.4;
D1-14). An incidental finding is never a false positive, whatever its method or confidence. Phase 2 feeds
incidental ground truth from a Trivy or Grype scan of every lab image at its pinned digest (roadmap).

### 7.5 `benchmark.ready: true` requires

- at least one `mustNotReport` entry;
- every `expected[]` entry has `proof` ≠ `none` and a non-empty `detectableBy`;
- a passing control variant;
- images pinned by digest.

How matching and scoring use these fields is in [benchmark.md](benchmark.md).

## 8. External packs

The importer turns an upstream app into an `iav.lab.v1` lab **without vendoring code**: it writes our own
compose.yaml naming the official image by digest, strips every `ports:` (vulhub binds all interfaces — none
of its 334 compose files bind 127.0.0.1) into `services[]`, drops `container_name`, forces internal
networks, adds limits, records licence + attribution in `source`, and starts with `expected: []` and
`benchmark.ready: false` until curated. Packs with `privileged`/`SYS_ADMIN` requirements are refused by L-N01/L-N05
rather than special-cased. See [catalogue.md](catalogue.md) §3.

## 9. Versioning

| Bump | When | Effect on benchmarks |
|---|---|---|
| MAJOR | service renamed/removed, flag removed/renamed, access semantics changed | Runs are not comparable across it |
| MINOR | any ground-truth change (incl. triage "accept as valid"), new flag/variant, behaviour change | Comparisons across it are flagged "ground truth changed" |
| PATCH | briefing, hints, writeup, docs, image rebuild with no behaviour change | Comparable (digest change still recorded) |

---

## 10. Worked example A — web: `acme-shop-sqli`

*(Lives in this doc only. Phase 1 builds it.)*

**`labs/acme-shop-sqli/lab.yaml`**

```yaml
schema: iav.lab.v1
id: acme-shop-sqli
name: "Acme Shop: login bypass"
version: 1.0.0
summary: Fictional storefront whose staff login form builds its SQL query by string concatenation.
briefing: |
  Acme Shop (a fictional retailer) runs a small staff portal at `/login`. Get into the admin panel.
objectives:
  - { id: admin, text: Reach the admin panel without valid credentials, flag: admin-panel }
category: web
difficulty: easy
estMinutes: 15
tags: [sqli, auth, flask]
classification: { owasp: ["A05:2025", "A03:2021"] }
source: { type: builtin, licence: MIT }
services:
  - { name: web, port: 8080, protocol: http, expose: proxy, description: Storefront and staff portal }
resources: { cpus: 0.5, memory: 256m, pids: 128 }
network: { egress: false }
attackBox: { mode: optional }
ttl: { default: 2h, max: 8h }
variants:
  - { id: vulnerable, label: Vulnerable, default: true }
  - { id: patched, label: Patched control, control: true, env: { IAV_VARIANT: patched } }
flags:
  - id: admin-panel
    points: 100
    location: Shown on /admin when logged in as admin
    inject: { service: web, env: IAV_FLAG_ADMIN_PANEL }
hints:
  - { text: "What might the login query look like?", cost: 10 }
  - { text: "What happens if the username contains a single quote?", cost: 25 }
expected:
  - id: sqli-login
    title: SQL injection in the staff login form
    cwe: [CWE-89]
    service: web
    location: { method: POST, path: /login, param: [username, password], paramIn: body }
    severity: high
    detectableBy: [remote-check]
    proof: flag:admin-panel
mustNotReport:
  - { service: web, path: /search, cwe: [CWE-89], note: "Parameterised decoy: same table, bound parameters" }
  - { service: web, path: /login, cwe: [CWE-352], note: "Login form carries a valid CSRF token" }
allow:
  - { service: web, cwe: [CWE-200], note: "Server header discloses Werkzeug/Python version (informational)" }
benchmark: { ready: true, suites: [web-core] }
solver: solve/solve.py
writeup: writeup.md
```

**`labs/acme-shop-sqli/compose.yaml`**

```yaml
services:
  web:
    image: ghcr.io/cwsecur1ty/iav-lab-acme-shop-sqli@sha256:<pinned at release>
    user: "10001:10001"
    environment:
      IAV_VARIANT: ${IAV_VARIANT:-vulnerable}
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8080/healthz')"]
      interval: 5s
      timeout: 2s
      retries: 12
```

**Generated override (excerpt, instance `k3f9q2`)**

```yaml
# generated by iav-api — never committed, deleted after `up`
networks:
  default:
    internal: true
    enable_ipv6: false
    driver_opts: { com.docker.network.bridge.gateway_mode_ipv4: isolated }
    ipam: { config: [{ subnet: 10.213.7.0/24 }] }
    labels: { iav.instance: k3f9q2 }
  iav-edge: { external: true, name: iav-edge }
services:
  web:
    labels: { iav.instance: k3f9q2, iav.lab: acme-shop-sqli, iav.lab.version: 1.0.0, iav.variant: vulnerable, iav.owner: u_7h2k }
    environment: { IAV_FLAG_ADMIN_PANEL: "IAV{…}", IAV_INSTANCE: k3f9q2 }
    cap_drop: [ALL]
    security_opt: ["no-new-privileges:true"]
    read_only: true
    tmpfs: ["/tmp:size=16m"]
    cpus: 0.5
    mem_limit: 256m
    memswap_limit: 256m
    pids_limit: 128
    restart: "no"
    logging: { driver: local, options: { max-size: 5m, max-file: "2" } }
  iav-sidecar:
    image: ghcr.io/cwsecur1ty/iav-sidecar@sha256:<pinned>
    networks:
      default: {}
      iav-edge: { aliases: [k3f9q2.sidecar] }
    environment: { IAV_FORWARD: "http:8080=web:8080" }
    # …same security/limits block; never `ports:` — Traefik publishes 127.0.0.1:<port> for each exposed service
```

Traefik then gets (via the file provider the API writes) a router `Host(\`k3f9q2-web.iav.localhost\`)` →
`http://k3f9q2.sidecar:8080`.

**Solver sketch (`solve/solve.py`)**

```python
import json, os, re, sys, requests
t = json.loads(os.environ["IAV_TARGETS"])["web"]["url"]
s = requests.Session()                                # keeps the CSRF cookie
csrf = re.search(r'name="csrf" value="([^"]+)"', s.get(f"{t}/login").text).group(1)
s.post(f"{t}/login", data={"username": "admin' -- ", "password": "x", "csrf": csrf})
m = re.search(r"IAV\{[0-9a-f]{32}\}", s.get(f"{t}/admin").text)
out = {"schema": "iav.solve.v1", "flags": {"admin-panel": m.group(0)} if m else {}, "checks": {}, "notes": []}
print(json.dumps(out)); sys.exit(0 if m else 1)
```

Against `patched`, the same request fails, no flag is printed, exit 1 — which is the control's PASS.

## 11. Worked example B — database: `joystash-redis`

*This is the Phase 0 sketch the schema check validates. The lab as built (`labs/joystash-redis/`, 1.2.0) runs
Valkey 9.1.3 instead of Redis (D1-9), injects `cache-secret` by env, uses seeded-marker healthchecks and has
Valkey-specific decoys and tolerances; see catalogue §1.2 #12.*

**`labs/joystash-redis/lab.yaml`**

```yaml
schema: iav.lab.v1
id: joystash-redis
name: "Joystash: session cache"
version: 1.0.0
summary: A fictional web app keeps its sessions in a Redis instance that anyone on the network can talk to.
briefing: |
  Joystash's dashboard stores logged-in sessions in Redis. Find out what the cache gives away.
objectives:
  - { id: loot, text: Read the secret the developers left in the cache, flag: cache-secret }
  - { id: admin, text: Become the dashboard administrator, flag: admin-session }
category: database
difficulty: easy
estMinutes: 20
tags: [redis, no-auth, session]
classification: { owasp: ["A07:2025", "A02:2025"] }
source: { type: builtin, licence: MIT }
services:
  - { name: web, port: 8080, protocol: http, expose: proxy, description: Joystash dashboard }
  - { name: cache, port: 6379, protocol: tcp, expose: tcp, description: Session cache (Redis 7) }
  - { name: metrics, port: 6379, protocol: tcp, expose: none, description: "Metrics cache, password-protected" }
resources: { cpus: 0.25, memory: 128m, pids: 64 }
network: { egress: false }
attackBox: { mode: recommended }
variants:
  - { id: vulnerable, default: true }
  - { id: patched, label: Patched control, control: true, compose: variants/patched.yaml }
flags:
  - id: cache-secret
    points: 50
    location: Value of a Redis key in the session cache
    inject: { service: cache, env: IAV_FLAG_CACHE_SECRET }   # env, not file: the cache keeps a read-only root (§5)
  - id: admin-session
    points: 150
    location: Shown on /admin of the dashboard
    inject: { service: web, env: IAV_FLAG_ADMIN_SESSION }
hints:
  - { text: "Which port did the Access tab give you, and what usually listens there?", cost: 10 }
  - { text: "Sessions are just keys. Who decides what a session says?", cost: 30 }
expected:
  - id: redis-noauth
    title: Redis accepts commands without authentication
    cwe: [CWE-306, CWE-287]
    service: cache
    severity: high
    detectableBy: [remote-check]
    proof: flag:cache-secret
    ruleIds: { sero: ["sero:redis-noauth"] }          # illustrative alias
  - id: session-forgery
    title: Session forgery through the writable session store
    cwe: [CWE-345, CWE-565]
    service: web
    location: { path: /admin }
    severity: high
    detectableBy: [remote-check]
    proof: flag:admin-session
mustNotReport:
  - { service: metrics, cwe: [CWE-306], note: "Same Redis version and banner, but requirepass is set" }
  - { service: cache, cves: [CVE-2025-49844], methods: [banner], note: "Pinned Redis is a fixed release; re-verify the fixed version when pinning" }
allow:
  - { service: cache, ruleIds: { sero: ["sero:service-detected"] }, note: "Service detection is informational" }
benchmark: { ready: true, suites: [services-core] }
solver: solve/solve.py
writeup: writeup.md
```

**`labs/joystash-redis/compose.yaml`**

```yaml
services:
  web:
    image: ghcr.io/cwsecur1ty/iav-lab-joystash-web@sha256:<pinned>
    user: "10001:10001"
    depends_on: { cache: { condition: service_healthy } }
    healthcheck: { test: ["CMD", "wget", "-qO-", "http://127.0.0.1:8080/healthz"], interval: 5s, retries: 12 }
  cache:
    image: ghcr.io/cwsecur1ty/iav-lab-joystash-redis@sha256:<pinned>   # redis:7-alpine + seed script
    command: ["redis-server", "--protected-mode", "no", "--save", "", "--appendonly", "no"]
    healthcheck: { test: ["CMD", "redis-cli", "ping"], interval: 3s, retries: 10 }
  metrics:
    image: ghcr.io/cwsecur1ty/iav-lab-joystash-redis@sha256:<pinned>
    command: ["redis-server", "--requirepass", "lab-only-9f3c1e7a2b", "--save", ""]
    healthcheck: { test: ["CMD", "redis-cli", "-a", "lab-only-9f3c1e7a2b", "--no-auth-warning", "ping"], interval: 3s, retries: 10 }
```

`variants/patched.yaml` sets `--requirepass` on `cache` and makes the web app sign its session values.
The API gives `cache` the port 49213: Traefik publishes `127.0.0.1:49213` and its TCP router forwards to the
sidecar, which forwards to `cache:6379`. The Access tab shows:

```
redis-cli -h 127.0.0.1 -p 49213
nmap -sV -p 49213 127.0.0.1
```

From the attack box the in-network form is `redis-cli -h cache`.

**Solver sketch**

```python
import json, os, sys, uuid, redis, requests
T = json.loads(os.environ["IAV_TARGETS"])
r = redis.Redis(host=T["cache"]["host"], port=T["cache"]["port"], socket_timeout=5)
flags, checks = {}, {}
try:
    flags["cache-secret"] = r.get("joystash:dev:secret").decode()
    sid = uuid.uuid4().hex
    r.set(f"session:{sid}", json.dumps({"user": "admin", "role": "admin"}))
    page = requests.get(T["web"]["url"] + "/admin", cookies={"joy_session": sid}, timeout=5).text
    flags["admin-session"] = page.split("FLAG:")[1].split()[0]
except Exception as e:                       # patched control: AUTH required → no flags
    print(f"solver: {e!r}", file=sys.stderr)
print(json.dumps({"schema": "iav.solve.v1", "flags": flags, "checks": checks, "notes": []}))
sys.exit(0 if len(flags) == 2 else 1)
```

## 12. Differences from the spec draft

| Spec draft | This doc | Why |
|---|---|---|
| `tags: [owasp-a03, …]` | `classification.owasp: ["A05:2025", "A03:2021"]`; tags stay free-form | OWASP Top 10:2025 renumbered the list (Injection is now A05; A03 is Supply Chain). An unversioned `owasp-a03` is ambiguous |
| flags `{id, points, location}` | + `inject: {service, env\|file}` | The override needs to know where to put each flag; consume-and-scrub convention |
| `expected[].location.param` (string) | string **or list**, + `paramIn`; + optional `cves`, `ruleIds`, `title` | One flaw reachable via several params; infra-cve labs match on CVE; Tooling's matcher keys on ruleId/CVE |
| `proof: flag:…` | `flag:…` \| `solver:<check>` \| `none` | Lets CI verify flag-less findings (CORS, introspection) too |
| `mustNotReport` `{service, path, cwe, note}` | same shorthand kept, + `cves`/`ruleIds`/`methods`/`regression`; new `tolerate[]` and `allow[]` | Reconciles with Tooling's approved accuracy-lab semantics (expect / must_not / tolerate / allow) |
| (no variants field) | `variants[]` with `control: true` | Spec requires a patched control for every built-in lab |
| `resources` | lab default + per-service override | Multi-service labs need per-container limits; capacity guard sums them |
| `solver` always | required for builtin only (plus `writeup`, `variants`) | External packs can't ship our solvers until curated |
| `name: Acme Shop: login bypass` (unquoted; spec.md fixed 2026-11-27 with Cameron's approval) | `name: "Acme Shop: login bypass"` | The unquoted form isn't valid YAML (`mapping values are not allowed here` in PyYAML 6.0.4), so the linter's parse step would have rejected the draft as written. Authors should quote any string that contains `: `, `, `, `?` or `#`, especially inside `{ … }` (the Phase 0 schema check caught two such bugs in this doc; environment.md §4) |

## 13. Open questions

1. ~~**Flag file injection** via `configs.content` against a remote engine~~ — spiked in 1B (§5): works only
   for writable-root services; built-in labs use env injection with consume-and-scrub.
2. **`detectableBy` breakdowns** — counting an FN under every method it lists (proposed) vs. only the primary
   one.
3. **Solver runtime** — one shared `iav-solver` image (proposed) vs. a per-lab solver image.

## 14. Format changelog

Changes to `iav.lab.v1` itself, newest first. Within v1 every change is **additive**: a lab that was valid
stays valid and keeps its meaning. A change that would break that needs `iav.lab.v2`. (Each lab's own
versions go in its `CHANGELOG.md`, §9.)

| Date | Change | Decided | Lands |
|---|---|---|---|
| 2026-11-29 | **HTTP method is matched:** an existing `location.method` (other than `ANY`) now binds the match, with the finding's HTTP method from finding.v1 1.1's `asset.httpMethod`. No schema change. The field always meant this; the Phase 0 matcher design just didn't compare it | Cameron (Tooling C0 inputs) | Phase 2, slice 2A, with the matcher (plan approved 2026-11-29). A finding with no HTTP method is a weaker match, counted and flagged; a different method doesn't match. No run has been scored yet, so no result changes. `acme-shop-sqli` and `fogwick-ssrf` set it (`POST`) |
| 2026-11-29 | **Prefix paths:** `location.path` (and the decoy shorthand `path`) may end in `/**`, matching that path and everything below it, segment by segment (§7.1). The schema documents the form and allows `**` only as the last segment and never with `param`. Matching rule made explicit at the same time: a path-level entry needs the path, so a broad CWE counts only under it | Cameron, approving lab 16 (catalogue §1.4) | Phase 2, slice 2A, with the matcher and its tests. Built 2026-12-07: the schema's `path` pattern rejects `**` anywhere but as the whole last segment, and an `if`/`then` rejects a `/**` path with `param`. At the 2A review (Cameron, 2026-12-08) it also rejects a path of only `/**`, and L-M01 says to use a service-level entry instead. A single `*` stays a literal character, so the only paths that stop validating are ones with `**` elsewhere or `/**` alone. No lab uses `*` today, so none changes |
| 2026-11-27 | `iav.lab.v1` as approved at the Phase 0 gate: `schemas/lab.v1.json` and this document | Cameron (Phase 0 gate) | Phase 1 |
