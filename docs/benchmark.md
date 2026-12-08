# Benchmark mode

Status: **Phase 2.** Slice 2A has been built and is waiting for its gate review (2026-12-07). It covers
external-mode runs, the finding.v1 1.1 adapter, matching (§4), scoring (§5), reports and the `iav bench` CLI
(§7). Containerised runs, the callback catcher, comparison and triage come in later slices. The slices are in
the [roadmap](roadmap.md); D0-8 swapped Phases 2 and 3. Ground-truth fields are defined in
[lab-format.md](lab-format.md) §7; this doc defines how findings are matched and scored, the scanner
adapters, the CLI/CI interface, and how IAV could become the accuracy lab for Kanine and Sero.

Inputs read for this design (read-only): `%USERPROFILE%\Tooling\docs\contracts\finding.v1.md`,
`finding.v1.schema.json`, `docs\lab.md` (Tooling's accuracy-lab design, approved as D-LAB-4/D-LAB-2 on
2026-11-26) and `docs\roadmap.md`.

---

## 1. Run lifecycle

```
New run ─► pin (suite → labs@version, image digests, variants) ─► launch instances (benchmark network)
        ─► targets file ─► scanner (containerised | external) ─► ingest via adapter ─► normalise
        ─► match ─► score ─► report ─► triage ─► (optional) re-score against a newer ground truth
```

- A **run** records: suite, scanner name + version, adapter, mode, IAV version, every lab's ID, version,
  variant and image digests, start/end times, and the ground-truth snapshot it was scored against
  (Principle 7).
- Suites launch the `vulnerable` variant of each lab by default; `--with-controls` also launches every
  `patched` control, which turns its `expected[]` into decoys (lab-format §5). Controls are where
  banner-only detection gets caught out.

**Run statuses** (2A). A run moves `starting` → `ready` → `ended`, or ends as `failed`.

- **starting:** its instances are launching.
- **ready:** every instance is running. The run has targets and accepts findings.
- **ended:** the run ended, with one of these end reasons:
  - `user`: someone ran `iav bench end` or `POST /api/runs/{id}/end`;
  - `expired`: its timeout passed;
  - `instance-stopped`: one of its instances stopped or was removed.
- **failed:** an instance failed to launch, or the launch was refused (for example, for capacity). Any
  instance already started is removed.

Each run has a timeout: `--timeout` minutes, 60 by default. It must lie between the minimum instance TTL and
the lowest maximum TTL among the run's labs. When a run ends, its instances are removed.

When a run starts, it snapshots each instance's effective ground truth: the lab version and variant, the
`expected`, `mustNotReport`, `tolerate` and `allow` entries, with a control's `expected` already turned into
decoys, and the flag ids. Reports are scored against that snapshot, so they can be recomputed after the
instances are gone.

Findings are accepted while a run is `ready`, and also after it has `ended`. They are never accepted while it
is `starting`, or once it has `failed`. A run holds at most 100,000 findings.

## 2. Targets and networks

| Mode | What the scanner sees | Target → service mapping |
|---|---|---|
| **Containerised** | IAV runs the scanner image on an internal **benchmark network** `iav-bench-<run>`. Every *exposed* lab service joins it with a static IP from `192.0.2.0/24` (RFC 5737) and the name `<lab>-<svc>.lab.example.com` (RFC 2606). Back-tier services (e.g. a database reachable only from the app) stay on their private instance networks | IP / name → (instance, service) from the run's address table |
| **External** | Every exposed service — **HTTP included** — is published on `127.0.0.1:<port>`, because host tools on Windows can't resolve `*.localhost` (spike e). IAV writes `targets.json` / `targets.txt` and waits for an upload or an API push | `127.0.0.1:<port>` → (instance, service); `<inst>-<svc>.iav.localhost` also accepted |

**The targets document** (2A, external mode) is `GET /api/runs/{id}/targets`, schema `iav.bench-targets.v1`.
It exists only while the run is `ready`. It carries:

- `run`, `suite`, `mode`, `active` and `expiresAt`;
- `catcher`: `null` until 2B's callback catcher exists;
- one target per exposed service, with `lab`, `labVersion`, `variant`, `control`, `instance`, `service`,
  `protocol`, `host`, `port` and `url`. `url` is `null` for TCP services;
- `name`, the `<inst>-<svc>.iav.localhost` browser name, for HTTP services.

`iav bench run` writes the targets document as `targets.json`, plus a `targets.txt` with one line per target:
the URL, or `host:port`. Both go to `~/.iav/runs/<run>/`, or to `--out`.

A run's id and expiry in the targets file, together with `iav bench status`, are how Tooling checks that a run
is active (its C0-12). The rule itself is Tooling's. `iav bench status --json` prints
`{"active": true|false, "runs": [...]}`: the starting and ready runs, with `active` true while one is `ready`. `GET /api/runs?active=true` lists only `ready` runs.

The address and name conventions are chosen to match **Tooling's existing scope rules** (Kanine's proposed
CLAUDE.md allows `*.lab.example.com` and `192.0.2.0/24`), so containerised Kanine runs need no Tooling change.
Labs must not depend on the `Host` header, because external mode reaches them as `127.0.0.1:<port>`.

## 3. Normalised finding

Every adapter produces this internal shape (a subset of `finding.v1` plus what matching needs):

| Field | Source | Used for |
|---|---|---|
| `target` {host, port, url} | finding.v1 `asset` | target → service |
| `cwe[]` | finding.v1 1.1 `cwe` (absent in 1.0 records; see §6.3) | key match |
| `cves[]`, `ruleId` | finding.v1 `cves`, `ruleId` | alternative keys |
| `location` {httpMethod, path, param} | path parsed from `asset.url`; `httpMethod` from `asset.httpMethod` and `param` from `asset.parameter` (finding.v1 1.1) | location match |
| `method`, `confidence`, `severity` | finding.v1. `method` is the **detection** method (`authenticated`, `remote-check`, `banner`, `imported`), never the HTTP method | breakdowns, tolerate rules, calibration |
| `evidenceText` | `evidence[].summary` + `content` | flag detection |
| `firstSeen` | finding.v1 `firstSeen` | time to first finding |
| `raw` | the original record | triage view |

## 4. Matching

The spec's rule, made precise. For each normalised finding `f` (findings with severity `info` are excluded by
default):

1. **Target.** Resolve `f.target` to (lab, service). If it resolves to nothing, `f` is **out-of-scope**
   (reported separately, never an FP — e.g. a scanner poking Traefik itself).
2. **Key** (decided at the 1C review, D1-16). Candidates are the lab's `expected[]` entries `E` for that
   service whose **normalised** keys meet the finding's: `f.cves ∩ E.cves ≠ ∅` or `f.cwe ∩ E.cwe ≠ ∅` (the
   spec's CWE rule, plus CVEs because infra findings are CVE-keyed). CVE ids are upper-cased; CWE ids become
   `CWE-<n>`. Only when that gives no candidate is the **per-scanner rule-ID mapping** tried, as a fallback:
   `f.ruleId ∈ E.ruleIds[tool]`. Matching on rule IDs alone would tie ground truth to every scanner's rule names
   and versions, so `ruleIds` are aliases for findings that carry neither a CVE nor a CWE (e.g. Nuclei's
   `redis-default-logins`). `--strict-cwe` restores the spec's CWE-only rule.
3. **Location**, at the granularity `E` sets:
   - service-level → always true;
   - path-level → normalised `f` path (query stripped, percent-decoded, duplicate and trailing slashes
     removed) equals `E.path`, where `{name}` in `E.path` matches exactly one segment, and a trailing `/**`
     matches the path before it and everything below it, whole segments only (`/.git/**` matches `/.git` and
     `/.git/refs/heads/main`, not `/.gitignore`; lab-format §7.1, added 2026-11-29). There is no coarse match
     at path level: a finding with no path, or a path outside `E.path`, doesn't match, whatever its key. So a
     broad CWE that `E` accepts only because some scanners tag the check that way counts only under `E.path`.
     A generic CWE-200 elsewhere on lab 16's web service is never a TP for `vcs-exposed`; it goes to step 5
     (Cameron, 2026-11-29; unit-tested with the matcher);
   - param-level → path matches **and** `f.param ∈ E.param`. If `f` carries no parameter at all, it's a
     **coarse (weaker) match**: counted as a TP but flagged and counted separately (`--strict-location` makes
     it a non-match). A finding naming a *different* parameter is not a match.
   - **HTTP method** (Tooling C0 input, Cameron 2026-11-29). When `E.location.method` is set and isn't
     `ANY`, `f.httpMethod` must equal it too, so a location is method + path + parameter. For finding.v1,
     `f.httpMethod` comes from `asset.httpMethod`; its top-level `method` is the detection method and is never
     compared here. A finding with **no** HTTP method is a weaker match, as for a missing parameter: counted,
     but flagged, and reports show the count of weaker matches separately. A finding with a **different**
     method doesn't match (Cameron, 2026-11-29). Example: on `acme-shop-sqli`, CWE-89 on `GET /login` with
     `username` doesn't match the `POST /login` entry.
4. **Assignment**, in two passes. **Exact matches win** (Cameron, 2A review, 2026-12-08):
   1. **Exact matches first.** Every finding that matches at least one entry exactly is assigned to the most
      specific of those entries (param > path > service), then the earliest in `expected[]`. Its weaker
      matches are ignored.
   2. **Then weaker matches, only for entries still unmatched.** A finding with only weaker matches is
      assigned to the most specific, then earliest, of its entries that no finding matched exactly in pass 1.
      If pass 1 matched all of them, it's a duplicate of the most specific one (below).

   So a weaker match never takes an entry from a finding that matches another entry exactly. For example, a
   finding on `/p` with no parameter is a weaker match for a param-level entry on `/p` but an exact one for a
   path-level entry on `/p`: it goes to the path-level entry, and the param-level entry is an FN unless
   another finding matches it. Pass 2 looks only at what pass 1 matched, so the entry a weaker finding goes to
   doesn't depend on the other weaker findings or on the order they were submitted in.

   One finding stands for each matched `E`: an exact match if there is one, otherwise the earliest one
   submitted. Every other finding assigned to `E` is a **TP duplicate**, neither a TP nor an FP.
5. **Unmatched findings** are checked in order, with the same key order as step 2:
   `mustNotReport` (incl. control-variant decoys) → **FP (decoy)**, confirmed, can't be triaged as valid ·
   `tolerate` with method listed and confidence ≤ `maxConfidence` → **tolerated** (not scored); above it →
   **FP (decoy)** · `allow` → **allowed / incidental** (not scored) · otherwise → **FP (untriaged)**.

   Every in-scope finding therefore ends in one of **three outcomes** (D1-15): **matched** (TP, coarse TP or
   duplicate), **false positive** (decoy or untriaged), or **tolerated / incidental** (not scored either way).
   A banner-only finding at `possible` on a known compatibility banner (Valkey's `redis_version:7.2.4`) is
   tolerated; the same claim at `probable` or `confirmed` is a false positive. *Incidental* means real but
   unintended — e.g. a CVE in a pinned base image: today an `allow` entry (joystash's CVE-2026-130822), from
   Phase 2 also a Trivy or Grype scan of every lab image at its pinned digest, run in CI and recorded as
   incidental ground truth, because authenticated checks (Sero) report real package CVEs that hand-written
   ground truth can't keep up with.

   **FP groups** (F6; Cameron, 2026-12-06; [benchmark-boxes.md](benchmark-boxes.md)). Each FP group counts as
   one FP:
   - findings that hit the same `mustNotReport` entry form one group;
   - so do findings that hit the same `tolerate` entry above its `maxConfidence`;
   - untriaged FPs group by (instance, service, HTTP method, normalised path, param, primary key). The
     primary key is the finding's first CVE, or else its first CWE, or else its rule ID.

   The first finding in a group is the FP. The rest are **FP duplicates**.
6. **FN** = every `E` with no assigned finding.

## 5. Scoring

| Metric | Definition |
|---|---|
| TP / FN | Matched / unmatched `expected[]` entries (unique) |
| Weaker matches | TPs whose finding lacked the parameter or the HTTP method the entry sets (step 3). They count as TPs, and every report also shows how many there are, separately (Cameron, 2026-11-29) |
| FP | FP (decoy) + FP (untriaged), one per FP group (§4 step 5). Reports also show precision on decoys only, so untriaged noise is visible separately |
| Duplicates | Every finding after the first in a TP or FP group (§4 steps 4–5; F6). Duplicates count as neither TP nor FP, so precision and recall use the deduplicated counts. Reports show the total, split into TP and FP duplicates |
| Precision, recall, F1 | Usual definitions over TP/FP/FN |
| Breakdowns | By **lab category**, by **CWE** (TP/FN by the entry's first CWE, FP by the reported CWE), by **detection method** (TP/FP by the finding's `method`; FN counted under every method in `E.detectableBy`), by lab, by severity, and a **(tool × method)** table matching Tooling's lab report |
| Confidence calibration | Precision per reported confidence (`confirmed` should be ~1.0). Every matched or FP finding counts here, duplicates included, because calibration is about each label the scanner gave. This is how the lab rewards honest labels |
| Flags captured | Every `IAV{[0-9a-f]{32}}` in `evidenceText`, checked against the HMAC-derived flags of the run's instances. Proof of confirmed exploitation, needing no contract change |
| Time to first finding | First TP's `firstSeen` minus scanner start; plus duration and findings/minute. 2A reports `readyAt` and the first finding's and the first TP's `firstSeen`. The scanner's start time comes with containerised runs (2D) |
| Comparison (2E) | vs the previous run of the same suite + scanner: newly found (FN→TP), newly missed (TP→FN), new FPs, resolved FPs. Labs whose version changed are marked "ground truth changed" and excluded from the deltas unless re-scored |

**Triage.** An FP (untriaged) can be marked *false positive* (stays FP; optionally proposed as a new decoy with
`regression:`), or *valid*, which proposes an `expected[]` entry and a **MINOR** version bump of the lab
(spec). The run keeps its original score and can be re-scored against the new version, shown as
"re-scored against acme-shop-sqli@1.1.0".

## 6. Scanner adapters

### 6.1 Mapping table

| Adapter | Target | CWE | CVE / rule | Location | Severity / confidence / method | Evidence |
|---|---|---|---|---|---|---|
| **finding.v1 1.1** (Kanine; the only adapter for it, no native ones) | `asset.host/port/url` (`port` always set from 1.1) | `cwe` (1.1); a 1.0 record has none, so it matches on CVE, then rule ID | `cves`, `ruleId` | path from `asset.url`, `asset.httpMethod`, `asset.parameter` (1.1); a 1.0 record's param-level matches are coarse | as-is (`method` = detection method) | `evidence[]` |
| **SARIF 2.1.0** | `locations[].physicalLocation.artifactLocation.uri` or `webRequest.target` | rule `relationships` to a CWE taxonomy, or tags like `external/cwe/cwe-89` | `ruleId` | `webRequest` {method, target, parameters} | `properties.security-severity` → bands, else `level` (error/warning/note → high/medium/low); method from adapter option (default `remote-check`) | `message`, `webResponse` |
| **Nuclei JSONL** | `host`, `port`, `matched-at` | `info.classification.cwe-id` | `info.classification.cve-id`, else the `template-id` when it is a CVE id (see below); `nuclei:<template-id>` as the rule-ID fallback | from `matched-at`; fuzzing templates give the param | `info.severity`; method `banner` for tech/version-detect templates, else `remote-check` (mirrors Tooling finding.v1 §5) | `extracted-results`, `request`, `response` |
| **ZAP JSON** (traditional-json) | `site[].@name`/`@port` | `cweid` | `zap:<pluginid>` | each `instances[]` {uri, method, param} → one finding | `riskcode` 0–3 → info…high; `confidence` 1/2/3/4 → possible/probable/confirmed/confirmed | `instances[].evidence`, `otherinfo` |
| **CSV** (later) | user-defined column map | column | column | columns | columns | column |

Each adapter ships with recorded fixtures and golden tests; adapters never execute anything from the report.

**The finding.v1 adapter** (2A). It is the only adapter in 2A.

- A submission is a JSON array of records, `{"findings": [...]}`, a single record, or JSON Lines. It may be
  up to 32 MiB and 50,000 records.
- Each record is validated against IAV's copy of the schema (below). A record that fails is rejected and
  reported by its index, with at most 10 errors. Errors name the failing field and rule but never quote the
  record's values, because those can include evidence. The other records are accepted.
- A record whose `schemaVersion` is newer than 1.1 is rejected.
- Golden tests run on fixtures written for IAV, in `api/tests/fixtures/bench/`.

**IAV's copy of the schema** (Cameron, 2026-11-29) is `schemas/vendor/finding.v1.schema.json`. The API image
carries it at `/opt/iav/schemas/vendor/finding.v1.schema.json`, or at `IAV_FINDING_SCHEMA_PATH` if set.

- Source: Tooling's private repo, `docs/contracts/finding.v1.schema.json` at commit
  `91b8a510b18708907beb442fdc2736929cbeadd1`, finding.v1 version 1.1.
- **Tooling owns it.** IAV never edits the copy. A newer 1.x replaces it whole.
- Its only added line is a `$comment` header with the source, commit, version and the SHA-256 of the
  copied file.
- `api/tests/test_finding_schema_copy.py` fails in any of these cases:
  - the copy was edited;
  - the header's version disagrees with the schema's own;
  - a version's fields are missing;
  - the version is one the test doesn't know yet.
- The copy was reviewed for real examples, hostnames and internal names before it was committed.

**Nuclei CVE ids (checked for D1-16, nuclei-templates v10.5.3):** 4,877 of the 4,879 templates under
`*/cves/` use the CVE as their template ID; 4,658 carry `info.classification.cve-id` and 4,483 `cwe-id`. The
rest have no `classification` block — among them the four Redis Lua templates (CVE-2025-49844/46817/46818/
46819) that fire on joystash — so the adapter also takes a CVE-shaped `template-id` as the finding's CVE.

### 6.2 Execution modes

- **Containerised.** A scanner definition (`scanners/<name>.yaml`, linted like a lab but allowed `NET_RAW`)
  declares: image by digest, command template (`{targets}`, `{out}`), the networks each container joins (so
  Sero's *server* can sit on a run-private control network while only its *agent* joins the benchmark
  network — Tooling lab.md §2), read-only data volumes populated from pinned images (Tooling's **frozen feed
  fixtures**, so no scanner needs the internet), limits, and a run-scoped token for pushing results to the
  API. No egress, no host mounts. Each run's metadata records the scanner's rule or template release
  alongside its image digest — for Nuclei, the nuclei-templates release tag (D1-17).
- **External** (2A). `iav bench run --external` launches the suite on `127.0.0.1` ports and waits until the run
  is ready. It then writes `targets.json` and `targets.txt` (§2) and prints their paths. Findings come in by
  `iav bench submit` or `POST /api/runs/{id}/findings`, until the run's timeout. In 2A they are sent with the
  user's own session token. Run-scoped tokens come with containerised runs (2D).

### 6.3 Contract gaps in `finding.v1`

1. **`cwe: []`** — the spec's proposal. Without it the spec's matching rule can't apply to Kanine or Sero,
   and IAV has to maintain rule→CWE maps for them. *Recommend adding* (Cameron decides, in Tooling).
2. **A parameter (and HTTP method) field**, e.g. `location: {method, path, parameter}` or just
   `parameter`. Without it, every param-level ground-truth entry matches only coarsely. Kanine already has
   the parameter (it's an `fp2`/`fp3` input), so it's cheap to emit. *Recommend adding.*
3. **Redaction must not strip `IAV{…}`.** finding.v1 redacts secrets in evidence before export; if flags are
   treated as secrets, the *flags captured* metric is lost. Note for Tooling, no schema change.

**Resolved in finding.v1 1.1** (2026-11-29, decided by Cameron for IAV's matcher; Tooling's
`docs/contracts/CHANGELOG.md`, read-only): gap 1 by `cwe` (a list of `CWE-<n>`, the first one primary), gap 2
by `asset.parameter` and `asset.httpMethod`, plus `schemaVersion` (`"1.1"`; a record without it is 1.0).
`asset.port` should always be set. A 1.0 record validates against the 1.1 schema, but not the reverse, so
consumers validate with the newest 1.x schema. Gap 3 is on Tooling's list for the export (Tooling's 1C).

**Re-read 2026-11-29**, before 1.1 (read-only, Tooling at `8ce69b4`, for planning Phase 2's adapters): gaps 1
and 2 were still open. New since this section was written:
`tool.runToken` (one letter and 8 hex characters per run) and `tool.signatureMode` (`announced`/`quiet`),
from Tooling's **wire identity v1** (approved 2026-11-29). The announced User-Agent carries the same run
token, so a run can tie findings to traffic. That contract also says out-of-band payloads go only to the
tool's own configured OAST server, never a public one, and it sets default rate limits (10 req/s, burst 20,
and 4 connections per host) that Tooling's Phase 2 tunes against the lab. Since then (Tooling at `353c6be`):
the OAST server is a per-run setting, chosen from a list an admin manages, so a run can point at IAV's
catcher; and Kanine's finding.v1 1.1 export is part of Tooling's slice 1C.

## 7. CLI and CI

**Built in 2A** (external mode):

```powershell
iav bench run --suite web-core --external --with-controls --timeout 60   # writes ~/.iav/runs/<run>/targets.*
iav bench status                      # active runs; --run R for one run; --all; --json for scripts
iav bench submit --run r_k2q7ma .\kanine-findings.jsonl                  # --adapter finding.v1 (the default)
iav bench report r_k2q7ma --format md --out report.md --fail-under "precision=0.95,recall=0.8" --max-fp-decoy 0
iav bench end r_k2q7ma                # ends the run and removes its instances
```

- `--fail-under` takes `precision`, `recall`, `f1` and `precisionDecoysOnly`, each optionally per detection
  method, for example `recall[method=authenticated]=0.9`.
- A metric with no data, such as precision with no findings, fails its threshold.
- `--strict-cwe`, `--strict-location` and `--include-info` set the §4 options for that report.
- `iav bench submit` exits `1` if any record was rejected.

**Planned** (containerised runs in 2D; other adapters, `compare` and `--baseline` in later slices):

```powershell
# containerised, fail the build under thresholds (spec example)
iav bench run --suite web-core --scanner kanine --fail-under recall=0.8 --out report.json

# finer thresholds and controls
iav bench run --suite services-core --scanner sero --with-controls `
  --fail-under "precision=0.95,recall[method=authenticated]=0.9" --max-fp-decoy 0

# external mode: launch, then submit from any tool
iav bench submit --run r_k2q7ma --adapter sarif .\scan.sarif

iav bench compare r_k2q7m4 r_k2q7ma
```

Exit codes: `0` thresholds met · `1` a threshold failed · `2` infrastructure error (launch, scanner crash,
timeout) · `3` ground truth changed against the baseline run (only when `--baseline` is given). In 2A, `2` also
covers a bad argument, an API or connection error and a run that failed or wasn't ready in time.

**GitHub Actions** (Linux): the workflow starts IAV from a pinned release compose file, `iav login
--token $IAV_TOKEN`, runs `iav bench run …` with the scanner image built in the same job, and uploads
`report.json` + `report.md` as artifacts. Budget target, inherited from Tooling lab.md §5: a suite under
4 GB RAM and 15 minutes on `ubuntu-latest`.

**Report formats:** `iav.bench-report.v1` JSON (run metadata, pins — image digests and rule/template
releases such as the nuclei-templates tag (D1-17) — metrics, breakdowns, every finding with its outcome) and Markdown (score header, tables, FP/FN lists) — the same content as the Run detail
screen ([wireframe](wireframes/benchmark-run.html)).

The 2A report (`GET /api/runs/{id}/report`, `?format=md` for Markdown) has these parts:

- `run`, `pins` and `options`;
- `scanners`: each tool with its versions, run tokens and adapters;
- `submissions`;
- `metrics`, `breakdowns`, `calibration`, `flagsCaptured` and `timing`;
- `findings`: one row per finding, with its outcome, matched entry, weaker-match reasons and duplicate links;
- `falseNegatives`.

Reports never carry evidence or flag values. `flagsCaptured` names the flag, never its value. Scanner text in
the Markdown report is escaped: `|`, `<`, `>`, backticks and newlines, with each cell capped at 200
characters.

## 8. IAV as the accuracy lab for Kanine and Sero

Tooling's `docs/lab.md` designs a bespoke accuracy lab (a compose file, `expected-findings.yaml`,
`score.py`), and Cameron approved its host list. IAV would replace the *machinery*, not the *content*:

| Tooling lab.md | In IAV |
|---|---|
| `lab/compose.yaml`, internal `lab-targets`, `192.0.2.0/24`, `*.lab.example.com` | Benchmark network, same subnet and naming (§2) |
| Hosts (`deb10-legacy`, `deb10-backported` trap, `ubu1804-legacy`, `alpine312-legacy`, `rocky84-legacy`, `tls-weak`, `ssh-legacy`, Juice Shop, VAmPI) | One `infra-cve`/web lab each, in suite `tooling-accuracy` |
| Patched controls (`deb12-patched`, …, `vampi-secure`) | Labs with `expected: []` and `mustNotReport: [{anyCve: true, methods: [authenticated]}]`, or `control: true` variants (`vampi` with `vulnerable=0`) |
| `expect` / `must_not` / `tolerate` / `allow` | `expected` / `mustNotReport` / `tolerate` / `allow` — same semantics, and `regression:` kept |
| Matching on `(host, port, ruleId or CVE)` | §4 step 2 extension (CVE/ruleId keys) |
| Frozen feed fixtures mounted read-only | Scanner data volumes from pinned images (§6.2) |
| Sero server off the target network, agent on it | Per-container networks in the scanner definition (§6.2) |
| `score.py` → `lab-report.json/md`, (tool × method) table | `iav bench report` (§5, §7) |
| Windows/WinRM via synthetic fixtures (D-LAB-2) | Unchanged — stays in Tooling; IAV doesn't run Windows |
| D-LAB-1 (where the lab and its CI live) — open | **Proposal:** labs + platform in the public IAV repo; the scanner CI stays in the private Tooling workspace repo, pins an IAV release and calls `iav bench run`, so no private-repo tokens enter the public repo |

What IAV would still need for Tooling's suite:

- **Authenticated scanning** (Sero dpkg/rpm/apk over SSH) needs scan credentials handed to *scanners* but
  never to trainees: proposed `services[].scanCredentials` in `iav.lab.v1.1`, generated per run.
- **Legacy-image pinning** (snapshot.debian.org, vault mirrors) stays Tooling's job (D-LAB-3); IAV only
  consumes the digests.

**Recommendation:** yes — make IAV the accuracy lab runtime, port Tooling's approved host list into a
`tooling-accuracy` suite in Phase 3, and add `cwe` (and a parameter field) to `finding.v1`. This is
Cameron's decision and touches an approved Tooling decision, so nothing in Tooling changes from here.

**Confirmed 2026-11-29** (Cameron, approving the Phase 2 plan): IAV stays the accuracy lab, and Cameron
resolves Tooling's own `lab/` and `score.py` on the Tooling side (Tooling has since dropped that plan).
finding.v1 is the only contract, and IAV writes no native adapters. With the Tooling C0 inputs (same day),
Kanine's first scored web-core run comes as soon as its finding.v1 1.1 export lands. Sero gets no adapter:
it is being ported into Kanine, and the platform's services-core runs wait for that port. Phase 2's gate
stays the Nuclei and ZAP reports for now (roadmap, open point 2).

## 9. Open questions

1. Lenient (proposed) vs strict default for CWE-only matching and param-level coarse matches.
2. Should FP (untriaged) count in the headline precision (proposed: yes, with decoy-only precision shown next
   to it)?
3. Benchmark network subnet: reuse Tooling's `192.0.2.0/24` (proposed) or make it per-run configurable.
4. ~~Who maintains the interim rule→CWE maps for Kanine/Sero until `finding.v1` carries `cwe`.~~ Moot:
   finding.v1 1.1 carries `cwe`, and Kanine's 1C export maps its checks to CWEs (Tooling's roadmap).
