# Changelog — cachecade-redis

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
