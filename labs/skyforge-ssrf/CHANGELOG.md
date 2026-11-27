# Changelog — skyforge-ssrf

## 1.0.1 — 2026-11-27

- Docs only, no ground-truth change (decision D1-8: the metadata service stays on
  `metadata.skyforge.internal`):
  - `expected[].notes` say what a scanner needs. The SSRF is in-band, provable with any internal URL it can
    name; payloads aimed at `169.254.169.254` get a connection error; blind/out-of-band detection waits for
    the Phase 2 callback catcher. `metadata` and `storage` findings are reachable only by chaining the SSRF
    with the hostnames from `/help` and user-data.
  - The writeup gains a "For scanner benchmarks" section saying the same.
- `storage.py`: `raise SystemExit(...) from exc` (ruff B904). No behaviour change; images rebuilt as 1.0.1.

## 1.0.0 — 2026-11-27

- First version (IAV Phase 1, slice 1B), per docs/catalogue.md §1.2 #15, with these choices:
  - The metadata mock answers on the hostname `metadata.skyforge.internal` (a network alias on the `cloud`
    network), the catalogue's documented fallback: a link-local `169.254.169.254` lab network works on
    Docker Desktop for only one instance per engine (slice 1B spike). The help page names the hostname.
  - The object store answers on `storage.skyforge.internal`; private requests use presigned-URL-style query
    signing (HMAC-SHA256), so the GET-only preview can still use the stolen credentials.
  - Flags are injected as env (`IAV_FLAG_METADATA` on `metadata`, `IAV_FLAG_PRIVATE_OBJECT` and
    `IAV_FLAG_PUBLIC_BUCKET` on `storage`) with consume-and-scrub.
  - Extra decoy beyond the catalogue: CWE-284/CWE-732 on the private `skyforge-backups` bucket.
  - `attackBox.networks: [default]`, so the attack box can't reach metadata/storage directly.
