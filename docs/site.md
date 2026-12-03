# Public website — iamvulnerable.dev

IAV's public landing page: one static page that says what IAV is and sends people to the repo and the quick
start. It lives in [`site/`](../site/) and is built with Astro (static output, TypeScript, no UI framework).
It is **not deployed yet**: deployment is written up below for Cameron to do; nothing here touches
Cloudflare, DNS or any registry.

The site is separate from the product. It never talks to an IAV instance, makes no third-party requests and
holds no secrets.

## 1. What the page shows, and where each part comes from

Everything that can be computed is read from the checkout **at build time** (`site/src/lib/repo.ts`), so the
page can't drift from the repo:

| On the page | Source |
| --- | --- |
| Quick-start commands (hero and closing call to action) | The ```` ```powershell ```` block under README.md's "Run it locally" heading, verbatim |
| Stats: labs built, benchmark suites, licence, labs with internet egress | `labs/*/lab.yaml` (count; `benchmark.suites` of bench-ready labs; `network.egress`) and the first line of `LICENSE` |
| Lab cards | `labs/*/lab.yaml` of every **built** lab (a directory with `lab.yaml`, `compose.yaml` and the solver it names) |
| Screenshots | `docs/screenshots/` (see §4), copied and cropped at build time by `site/scripts/prepare-shots.mjs` |
| Docs links | GitHub URLs into this repo on `main`; the link check verifies each path and heading exists in the checkout |

**Lab cards show only catalogue fields:** name, summary, category, difficulty, estimated time, CWE ids, OWASP
tags, version, and whether the lab has a patched control and is bench-ready. They never show flags, hints,
objectives, briefings, writeups, solver paths or any ground-truth list (`expected`, `mustNotReport`,
`tolerate`, `allow`). The only value taken from `expected[]` is its CWE ids, which `schemas/lab.v1.json`
names as the lab's CWE classification. `check:dist` (§3) fails the build if any lab's hint, flag location,
ground-truth title or note, solver path or writeup line, or anything shaped like a flag, appears in a page.

**Status badges** use the roadmap: *Available* (Phase 1, done), *In development · Phase 2* (benchmark mode, the
policy proxy) and *Planned · Phase 4* (training). The benchmark section has no product screenshot because
the product screen doesn't exist yet: it shows an HTML **design preview** labelled "Design preview" and
"Sample data", with a fictional scanner (Examplescan, the name the wireframes already use) and invented
findings that are not taken from any lab's ground truth.

## 2. Run it locally

Windows, PowerShell 5.1, Node 24 (Astro 7 needs Node 22.23.4 or later). From the repo root:

```powershell
Set-Location site
npm.cmd ci                       # exact versions from package-lock.json
npx.cmd astro telemetry disable  # once per machine: Astro's anonymous telemetry is on by default
npm.cmd run dev                  # http://localhost:4321, reloads on save
```

| Command | What it does |
| --- | --- |
| `npm.cmd run dev` | Dev server on localhost only |
| `npm.cmd run check` | `astro check`: TypeScript and template checks (0 errors expected) |
| `npm.cmd run build` | Static build into `site/dist/` |
| `npm.cmd run check:dist` | Link check and spoiler guard over `dist/` (§3); add `-- --external` to also fetch every GitHub link |
| `npm.cmd run preview` | Serves `dist/` on `http://127.0.0.1:4321` **with `public/_headers` applied**, the way Cloudflare Pages applies it, so the CSP can be tested before deploying |
| `npm.cmd run og` | Re-renders the Open Graph image (§3) |

`dev`, `check` and `build` first run `prepare:shots`, which writes the screenshot copies into
`site/src/assets/shots/` (git-ignored).

## 3. How it's built

- **Astro 7, static output**, TypeScript `strictest`, no UI framework. `build.inlineStylesheets: 'never'` and
  `vite.build.assetsInlineLimit: 0`, so the HTML contains no `<style>`, no `style=""` and no inline
  `<script>`: everything is an external same-origin file, which is what lets the CSP drop `unsafe-inline`.
- **JavaScript** (two files, 2.4 KB raw, 1.2 KB gzipped; budget 20 KB): `public/theme.js` (a tiny blocking
  script in `<head>` that applies a saved theme before first paint and wires up the toggle) and the copy
  button's module script, bundled by Astro. Without JavaScript the page works: the theme follows the system and
  the commands stay selectable; the toggle and copy buttons stay hidden.
- **Theme**: dark by default, light when `prefers-color-scheme: light`, and a toggle that remembers the choice
  in `localStorage` on that device only.
- **Images**: `astro:assets` `<Picture>` makes AVIF and WebP at 360–1440 px wide with a PNG fallback; the hero
  screenshot loads eagerly with `fetchpriority="high"`, the rest lazily. Each screenshot links to a full-size
  WebP for reading its text.
- **Design tokens**: `site/src/styles/tokens.css`, copied from the app's `web/src/styles/wire.css` (colours for
  both themes, type scale, radii, easing), with a header comment naming that file. Site-only additions
  (display sizes, spacing, widths) are marked. One accent: the app's UV-lamp violet (`#A091FF` dark,
  `#5B47D6` light).
- **Fonts**, self-hosted from npm (`@fontsource/*` 5.3.0), Latin subset, five WOFF2 files (105 KiB):

  | Family | Use | Weights | Licence |
  | --- | --- | --- | --- |
  | Barlow | Headings, wordmark | 600, 700 | SIL OFL 1.1 (The Barlow Project Authors) |
  | IBM Plex Sans | Body | 400, 600 | SIL OFL 1.1 (IBM Corp.) |
  | IBM Plex Mono | Commands, tags | 400 | SIL OFL 1.1 (IBM Corp.) |

  The OFL allows bundling and serving the fonts with the site; each package ships its licence
  (`site/node_modules/@fontsource/*/LICENSE`). The app's system fonts (Segoe UI, Bahnschrift) stay as
  fallbacks.
- **`check:dist`** (`site/scripts/check-dist.mjs`, no dependencies, no network unless `--external`): every
  `href`, `src`, `srcset`, CSS `url()` and the Open Graph image must resolve to a file in `dist/` (and a
  `#fragment` to an id on that page); every link into this repo on GitHub must name a path that exists in the
  checkout (and a `#fragment` on a Markdown file must match one of its headings); any other external URL
  fails. Then the spoiler guard from §1. CI runs it on every pull request.
- **SEO**: title, description and canonical (`https://iamvulnerable.dev/`) on each page; `sitemap.xml` from
  `src/pages/sitemap.xml.ts`; `public/robots.txt`; an original Open Graph image, `public/og.png` (1200 × 630),
  rendered from `site/og/og.html` (not deployed). After changing `og.html`, run `npm.cmd run og` from
  `site/`: `scripts/render-og.mjs` screenshots it with the installed Chrome (headless, nothing downloaded;
  set `CHROME` if it isn't at the default path) and compresses it with sharp into `public/og.png`.

## 4. Screenshots used, and the machine-detail check

Gitleaks doesn't read images, so every screenshot the site uses was opened and checked for the Windows
username, computer name, user paths, LAN addresses, hostnames, browser or desktop chrome, flags, setup
codes and tokens (as in [phase-1c-review.md](phase-1c-review.md), "Screenshots under `docs/`"). None found.
What they do show: `127.0.0.1` ports, IAV's own `10.212.x`/`10.213.x` ranges, image digests, Docker Engine
29.9.3 (S5, kept), the signed-in account's initials "AD", and acme-shop-sqli's flag **id** and where the UI
says it appears (never a flag value). sharp writes the copies without metadata.

| Site file | Source | Crop |
| --- | --- | --- |
| `workspace-access.png` (hero) | `phase-1c/gate-04-access-tab.png` | none |
| `launch.png` (01 Launch) | `phase-1c/gate-03-launch.png` | none |
| `lab-storefront.png` (02 Attack) | `phase-1a/08-lab-via-subdomain.png` | empty space below the page |
| `dashboard-status.png` (04 Contain) | `phase-1c/gate-02-dashboard.png` | status and capacity panels only: the lab list below shows lab names from before the S3 renames |
| `mission-panel.png` (05 Train) | `phase-1c/gate-04-access-tab.png` | the Mission panel |

The phase-1b screenshots aren't used: the phase-1c gate set is newer. Wireframes aren't used either; the
benchmark wireframe puts a real scanner's name (Kanine) next to invented scores.

## 5. Security headers

`site/public/_headers` (Cloudflare Pages format) sets, on every path:

| Header | Value and why |
| --- | --- |
| `Content-Security-Policy` | `default-src 'none'`; `script-src`, `style-src`, `img-src`, `font-src`, `connect-src`, `manifest-src` all `'self'`; `base-uri 'none'`; `form-action 'none'`; `frame-ancestors 'none'`; `object-src 'none'`; `require-trusted-types-for 'script'` with `trusted-types 'none'`. No `unsafe-inline`, no `unsafe-eval`, no hashes. `connect-src` is `'self'` rather than `'none'` only because Lighthouse fetches `robots.txt` from inside the page; the page itself fetches nothing |
| `X-Content-Type-Options` | `nosniff` |
| `Referrer-Policy` | `strict-origin-when-cross-origin` |
| `Permissions-Policy` | every listed feature off (`=()`), except `clipboard-write=(self)` for the copy button. Only features Chrome recognises, so it logs no warnings |
| `X-Frame-Options` | `DENY` (older browsers; `frame-ancestors` covers current ones) |
| `Cross-Origin-Opener-Policy`, `Cross-Origin-Resource-Policy` | `same-origin` |

`/_astro/*` (fingerprinted files) also gets `Cache-Control: public, max-age=31536000, immutable`, and every
`*.pages.dev` preview URL gets `X-Robots-Tag: noindex`. No HSTS header: `.dev` is on the browsers' HSTS
preload list as a whole, so HTTPS is already enforced.

## 6. Cloudflare Pages (Git integration) — Cameron's settings

Create the project from the dashboard: **Workers & Pages → Create → Pages → Connect to Git →
`cwsecur1ty/IAV`**. Then:

| Setting | Value |
| --- | --- |
| Project name | `iamvulnerable` (gives `iamvulnerable.pages.dev`) |
| Production branch | `main` |
| Framework preset | Astro (or None; the values below override it) |
| Root directory | `site` |
| Build command | `npm ci && npm run build` |
| Build output directory | `dist` (relative to the root directory, so `site/dist`) |
| Environment variables (production and preview) | `NODE_VERSION` = `24.16.0`; `SKIP_DEPENDENCY_INSTALL` = `1` (so the build command's `npm ci` is the only install, exactly from the lockfile); `ASTRO_TELEMETRY_DISABLED` = `1` |
| Build system | v3 |
| Build watch paths, include | `site/*`, `labs/*`, `README.md`, `LICENSE`, `docs/screenshots/*` (everything the build reads) |
| Preview deployments | Your call: on for PRs gives a `*.pages.dev` preview per branch, kept out of search by `_headers` |

`site/.node-version` (`24.16.0`) pins the same Node version for tools that read it; the `NODE_VERSION`
variable is the one to rely on. The root directory only sets where the build runs: Pages clones the whole
repository, which the build needs, because it reads `../labs`, `../README.md`, `../LICENSE` and
`../docs/screenshots`.

## 7. Custom domain: iamvulnerable.dev

1. **Zone on Cloudflare.** An apex domain on Pages needs the domain's zone on Cloudflare: in the dashboard,
   **Add a domain → `iamvulnerable.dev`**, then at the registrar replace the nameservers with the two
   Cloudflare gives you. Wait until the zone shows **Active**.
2. **Attach it.** Pages project → **Custom domains → Set up a custom domain → `iamvulnerable.dev`**. With
   the zone on Cloudflare, Pages creates the DNS record itself (a proxied CNAME at the apex, flattened).
   Approve it.
3. **`www`.** Add `www.iamvulnerable.dev` as a second custom domain, then redirect it to the apex with a
   **Redirect Rule** (or Bulk Redirect) on the zone: `https://www.iamvulnerable.dev/*` →
   `https://iamvulnerable.dev/${1}`, 301, query string kept. The canonical URL is the apex.
4. **Certificate.** Wait until both custom domains show **Active** with an issued certificate before sharing
   the link: `.dev` is HTTPS-only in every browser, so the site can't be visited until the certificate is up.
5. **Leave the `pages.dev` URL** as it is: `_headers` marks it `noindex`, and the canonical tag points search
   engines at the apex.

## 8. Headers check after deploying

From PowerShell (`curl.exe`, not PowerShell's `curl` alias):

```powershell
curl.exe -sSI https://iamvulnerable.dev/
```

The response must show `HTTP/2 200` and include these headers with the values from `site/public/_headers`
(Cloudflare adds a few of its own, such as `server` and `cf-ray`):
`content-security-policy`, `x-content-type-options: nosniff`,
`referrer-policy: strict-origin-when-cross-origin`, `permissions-policy`, `x-frame-options: DENY`,
`cross-origin-opener-policy: same-origin`, `cross-origin-resource-policy: same-origin`. To check that a
fingerprinted file is cached for a year, take any `/_astro/…` URL from the page source:

```powershell
$asset = ((curl.exe -sS https://iamvulnerable.dev/) | Select-String -Pattern '/_astro/[^"]+\.css' -AllMatches).Matches[0].Value
curl.exe -sSI "https://iamvulnerable.dev$asset" | Select-String -Pattern "cache-control"
curl.exe -sSI https://iamvulnerable.pages.dev/ | Select-String -Pattern "x-robots-tag"
```

Expect `cache-control: public, max-age=31536000, immutable` and `x-robots-tag: noindex`. Then open
`https://iamvulnerable.dev/` in Chrome with DevTools → Console: there must be **no** messages (a CSP
violation shows as "Refused to …"); click *Copy* and the theme toggle once each. Run Lighthouse (DevTools →
Lighthouse, mobile and desktop) and compare with §9.

## 9. Checks recorded for v1 (2026-12-03, local)

Run on Windows 11 against `npm run preview` (the built site with `_headers` applied, no compression), Chrome
158, Lighthouse 13.7.0 (CLI, headless), three runs each; every run scored the same:

| Run | Performance | Accessibility | Best practices | SEO | FCP | LCP | TBT | CLS | Weight |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Mobile, dark | 100 | 100 | 100 | 100 | 1.2 s | 1.2 s | 0 ms | 0 | 228 KiB |
| Mobile, light | 100 | 100 | 100 | 100 | 1.2 s | 1.2 s | 0 ms | 0 | 228 KiB |
| Desktop, dark | 100 | 100 | 100 | 100 | 0.3 s | 0.5 s | 0 ms | ≤ 0.016 | 267 KiB |
| Desktop, light | 100 | 100 | 100 | 100 | 0.3 s | 0.5 s | 0 ms | ≤ 0.016 | 267 KiB |

- **CSP**: Chrome 158 through Playwright at 360, 390, 820, 1440 and 1920 px, both themes: 0 CSP violations,
  0 console messages, 0 third-party requests, 0 failed requests, no horizontal overflow; the copy button
  and the theme toggle both worked under the CSP.
- **Accessibility**: axe-core 4.14.1 (WCAG 2.0/2.1/2.2 A and AA plus best practices) at 1440 and 390 px in
  both themes and after toggling: 0 violations. axe leaves 29 contrast items for manual review (it can't
  resolve their background), so contrast was also measured directly: every visible text element (281 at
  1440 px, 279 at 390 px) against its nearest solid background, both themes: none below AA, lowest 4.53:1
  (light) and 5.08:1 (dark). Keyboard: 37 tab stops, each with a visible focus ring; a skip link comes first.
- **Weight**: HTML 55.7 KB (11.5 KB gzipped), CSS 22.1 KB (5.5 KB), JS 2.4 KB (1.2 KB), fonts 105 KiB,
  images by viewport (about 76 KiB at 390 px; 102–120 KiB at 1440 px once every lazy image has loaded).
- **Links**: `check:dist`: 150 links, 0 broken, 124 spoiler strings guarded; with `--external`, all 14
  GitHub URLs answered 200.

Cloudflare compresses HTML, CSS and JS, so the deployed page should be lighter than the table; re-run
Lighthouse after deploying (§8).

## 10. Not done here (outside the site's scope)

- `SECURITY.md` doesn't exist. The footer links to GitHub's security-policy page for the repo, which shows
  the file once it is added.
- Dependabot covers GitHub Actions only; adding the `npm` ecosystem for `/site` would keep the site's
  pinned packages moving.
- No analytics, by decision: none until Cameron decides otherwise.
