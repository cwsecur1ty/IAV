# IAV web UI

React + TypeScript + Vite, with Radix primitives for dialogs, menus, tabs, popovers and tooltips, and
TanStack Query for server state. The styles are the wireframe CSS (`src/styles/wire.css`, a copy of
`docs/wireframes/assets/wire.css`) plus `src/styles/app.css`. The API image builds this SPA and serves it at
`http://127.0.0.1:8470` under a strict CSP. The HTTP contract is [docs/api.md](../docs/api.md).

## Typecheck and build

Smart App Control may block Node binaries on Windows, so the checks run in a container. From the repo root in
PowerShell:

```powershell
docker run --rm -v "${PWD}\web:/w" -v iav-web-node-modules:/w/node_modules -w /w node:24-alpine@sha256:116b800c3754b440ee0aa3ed2f20f5bf3d99a554bfd9adeea09ea8017f6e85f5 sh -c "npm ci && npm run typecheck && npm run build"
```

`web/dist` is git-ignored; the API image builds its own copy.

## Dev server (decision D1-5)

For fast UI work, a Vite dev server on `http://127.0.0.1:5173` serves the UI and proxies `/api` to the
running stack on `127.0.0.1:8470`. Pages from the dev server have their own origin, so the API accepts
their requests only while `IAV_DEV_ORIGINS` lists that origin. **This is for development only. Never set
`IAV_DEV_ORIGINS` outside development.**

1. In `iav.local.env` at the repo root (git-ignored), add:

   ```
   IAV_DEV_ORIGINS=http://127.0.0.1:5173
   ```

2. Restart the stack so the API reads it. `iav up` prints a warning while it's set:

   ```powershell
   .\iav.ps1 up
   ```

3. Start the dev server and open `http://127.0.0.1:5173`:

   ```powershell
   cd web
   npm.cmd ci
   npm.cmd run dev
   ```

   The dev server has its own origin and therefore its own `sessionStorage`, so sign in again there. Every
   signed-in page shows a **Development mode** banner while the API allows a dev origin.

4. When you're done, remove the `IAV_DEV_ORIGINS` line from `iav.local.env` and run `.\iav.ps1 up` again. The
   banner disappears once the API no longer reports any dev origins.

What it changes: the API also accepts the `Origin` `http://127.0.0.1:5173` on state-changing requests. The
proxy rewrites only the `Host` header (to `127.0.0.1:8470`, so the Host allowlist still applies); bearer
tokens, the no-cookie rule and the CSP of the served app are unchanged. The dev server listens on
`127.0.0.1:5173` only and exits if the port is taken (`strictPort`). The live event stream (`/api/events`)
goes through the same proxy.

The dev server needs Node.js `^20.19.0 || >=22.12.0` on Windows. If Smart App Control blocks it, iterate with
the container build and the stack instead.

## Layout

| Path | What |
|---|---|
| `src/api.ts` | Fetch helpers: bearer token from `sessionStorage`, JSON bodies, 401 → Sign in |
| `src/queries.ts` | TanStack Query keys, queries (poll only while the event stream is down) and mutations |
| `src/events.tsx`, `src/live.ts` | The SSE stream: ticket, reconnect with backoff, cache updates, connection state |
| `src/csp/style-singleton.ts` | CSP-safe stand-in for `react-style-singleton` (aliased in `vite.config.ts`) |
| `src/components/` | Shell (rail, header, banners), instance controls (Extend, Reset, Stop), shared bits |
| `src/pages/` | Sign in, first run, Dashboard, Catalogue + lab sheet, Instances, launch progress, workspace |
