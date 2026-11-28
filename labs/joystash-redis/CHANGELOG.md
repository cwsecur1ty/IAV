# Changelog — joystash-redis

## 1.2.0 — 2026-11-28

- **Renamed from `cachecade-redis` / CacheCade** (S3, decided at the first-push go): "CacheCade" is also the
  name of an LSI/Broadcom MegaRAID SSD-caching product. New lab ID `joystash-redis`; the brand is Joystash, a
  fictional arcade chain (joystick + stash). Image names are now `iav-lab-joystash-redis-*`. The session
  cookie `cc_session` → `joy_session`, the env vars `CC_*` → `JOY_*` and `CACHECADE_ROLE` → `JOYSTASH_ROLE`,
  and the cache keys `cachecade:*` → `joystash:*`, plus page text and the writeup.
- Services, ports, flags, variants, the solver's steps and the ground-truth entries are otherwise unchanged.
  MINOR (lab-format §9) because served names and text change. Entries below this one were written under the
  old name and were renamed with the rest of the lab.

## 1.1.0 — 2026-11-27

- **The cache is Valkey now** (decision D1-9): `cache` and `metrics` run
  `valkey/valkey:9.1.3-alpine@sha256:bf09d58e96d6b4524a15396b65b242bbe18beebbcc15a04d8ee75ddac62fae0b`
  (Valkey 9.1.3, BSD-3-Clause per `COPYING` at the 9.1.3 tag; Alpine 3.24.3) instead of Redis 7.2.17.
  9.1.3 is the newest stable release at least two weeks old (released 2026-10-26; digest pushed 2026-10-27).
  The lab ID, service names, flags, ports, variants and solver are unchanged; Redis tools and redis-py work.
- **Ground truth (MINOR)**:
  - Valkey's INFO reports `redis_version:7.2.4` (a constant in `src/version.h`) beside `server_name:valkey`
    and `valkey_version:9.1.3`. Version-only Redis checks therefore see "Redis 7.2.4". Nuclei v3.11.1's
    `CVE-2025-49844/46817/46818/46819` templates (they only test `redis_version < 8.2.2` and that Lua runs)
    matched the vulnerable cache in testing; they matched the old Redis 7.2.17 build too.
  - The CVE-2025-49844 banner decoy became: a `mustNotReport` entry (remote-check/authenticated) and a
    `tolerate` entry (banner, up to `possible`) for CVE-2025-49844/46817/46818/46819, CVE-2025-21605 and
    CVE-2024-31449/31227/31228, with Nuclei rule-ID aliases as a matching fallback (these four templates have no
    `classification` block, so their JSONL carries no `cve-id`; their template ID is the CVE — D1-16). The four
    2025 Lua fixes were checked in Valkey 9.1.3's source; the others are from Valkey's advisories (patched
    in 8.0.x/8.1.x, before 9.0 branched).
  - CVE-2026-130822 is recorded as **incidental** (an `allow` entry: any method and confidence, neither scored
    nor a false positive; D1-14): 9.1.3 is affected (fixed in 9.1.4, released 2026-11-18, too new to pin until
    2026-12-02). It needs `maxmemory-clients`, which the open cache lets anyone set.
  - `redis-noauth` gains the Nuclei rule-ID aliases `nuclei:exposed-redis` and `nuclei:redis-default-logins`
    (both fired on the open cache; the latter carries no CWE).
  - Notes and titles say Valkey; `allow` describes the INFO identity fields.
- The `/data` tmpfs is gone: the Valkey image declares no `VOLUME`. Snapshot directory is `/tmp/valkey`.
- Health checks and the seed step use `valkey-cli`, with `VALKEYCLI_AUTH` for the password-protected roles.

## 1.0.0 — 2026-11-27

- First version (IAV Phase 1, slice 1B), per docs/lab-format.md §11, with these differences:
  - `cache-secret` is injected as `env: IAV_FLAG_CACHE_SECRET` (not a file): Compose `configs.content`
    needs a writable root through IAV's socket proxy (slice 1B spike), and IAV keeps roots read-only.
  - The `cache`/`metrics` image is built from the official `redis:7.2.17-alpine` image
    (`sha256:2f66de68111e64c3927859f158f8e666066dae2b97d9f82770a6f37a5aa1c335`, Redis 7.2.17,
    BSD-3-Clause). It stays on 7.2 because Redis 7.4+ is RSALv2/SSPLv1 and 8.x adds AGPLv3 (open licence
    decision). 7.2.17 includes the CVE-2025-49844 fix (7.2.11+), so the banner decoy holds.
  - The solver signs in as the guest and rewrites its own session instead of writing a new key.
  - The scanner rule aliases in §11 (`sero:redis-noauth`, `sero:service-detected`) were illustrative and are
    left out until the real rule IDs are known.
