# Changelog — skyforge-ssrf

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
