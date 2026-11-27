# IAV UX and wireframes (Phase 0)

Status: draft for the Phase 0 gate. Wireframes are static, clickable HTML in [`docs/wireframes/`](wireframes/index.html). Open [`wireframes/index.html`](wireframes/index.html) by double-clicking. There is no build step and no network access; it works from `file://`.

This doc covers the design direction, the tokens and their measured contrast, the component rules, and a per-screen map from each spec requirement to where it appears. It ends with open questions for Cameron.

## How to use the wireframes

| Action | How |
| --- | --- |
| Switch theme | Sun or moon button in the top bar (saved in `localStorage` when available), or add `?theme=light` / `?theme=dark` to any URL |
| Command palette | `Ctrl K` anywhere |
| See the exposure banner | Add `?exposed=1` to any page |
| See the launch failure | [`launch.html#failed`](wireframes/launch.html#failed) (add `?hold=1` to stop the redirect to the workspace on success) |
| Pre-select catalogue cards | `catalogue.html?select=acme-shop-sqli,cachecade-redis` |

Files:

```
docs/wireframes/
  index.html            hub with thumbnails
  first-run.html        dashboard.html      catalogue.html     lab-detail.html
  launch.html           workspace.html      benchmark-run.html settings-host.html
  stub.html             placeholder for nav items not drawn in Phase 0 (?p=instances|progress|studio|...)
  assets/wire.css       tokens (dark default, [data-theme="light"]) and all components
  assets/wire.js        theme, icon sprite, shell, palette, tabs, menus, spoilers, TTL, copy, shortcuts
  assets/fixtures.js    the 15 fictional labs
  assets/catalogue.js   catalogue grid/table, filters, multi-select, lab detail sheet
  screenshots/          PNGs, see the list at the end
```

All data is fixture data. Brands, people, flags and digests are invented. Domains are `*.localhost` or RFC 2606; the only external IP shown (`192.0.2.10`, in the exposure banner) is RFC 5737. Internal container addresses use a private range, as Docker would.

Lab data in `fixtures.js` matches [catalogue.md](catalogue.md) §1 and [lab-format.md](lab-format.md) §10–11:

- summaries, services and their expose modes
- CWEs, and OWASP ids qualified by edition (`A05:2025`)
- difficulty, flags (ids, names, points) and sizes
- suites: `web-core` is labs 1–8 plus Skyforge

Estimated times come from lab-format for Acme Shop (15 min) and CacheCade (20 min). The others are wireframe guesses, because the catalogue doesn't list times yet.

The wireframes follow two recommended decisions. Under **D0-3**, every service gets a `127.0.0.1` port, and HTTP services also get a browser subdomain. Under **D0-4**, the UI is served from `http://127.0.0.1` and labs from `*.iav.localhost`.

Cameron decided both on 2026-11-27 (roadmap decision log). D0-4 changed in two ways the wireframes don't show yet: the UI moves to a configurable non-default port (`http://127.0.0.1:8470` by default), and sign-in uses a per-tab bearer token instead of a cookie, so a new tab asks for the password again. The first-run screen also needs a field for the one-time setup code (`iav setup-code`). Phase 1 builds on the current direction (D0-13); the open questions below are answered separately.

## Design direction: a containment lab

IAV runs software that is dangerous on purpose, and its first promise is that the host is not. The visual language borrows from biosafety containment rather than from hacker aesthetics:

- **Boundaries are drawn, not implied.** Instance networks appear as dashed containment outlines (topology, the "Contained, no egress" chip). The access sidecar is the only node that straddles the boundary, because it is the only thing that does.
- **One accent: UV-lamp violet** (`#A091FF` dark, `#5B47D6` light), after the ultraviolet lamps in biosafety cabinets. It marks the primary action, the current selection and focus. It never means "good" or "bad"; semantic status has its own colours.
- **Hazard stripes are reserved for exposure.** The only diagonal-stripe element in the product is the persistent banner shown when IAV is bound to a non-loopback address. Nothing else may use it, so it keeps its meaning.
- **Instrument typography.** Headings, navigation and numbers use Bahnschrift (a DIN-style face that ships with Windows), which reads like equipment labelling. Body text stays in the system UI face. Monospace is only for hosts, ports, flags, IDs, CWE ids and commands, as the spec asks.

What it deliberately avoids: HackTheBox's neon green on navy and TryHackMe's red on navy. The neutrals here are graphite (no blue tint), and the accent is violet. It also avoids identical cards with uniform drop shadows; surfaces use borders, and shadows appear only on overlays (sheet, palette, menus, confirms).

## Tokens

### Colour and measured contrast

Ratios use the WCAG 2.x relative-luminance formula, computed with a script against each surface. AA needs 4.5:1 for normal text and 3:1 for UI component boundaries and large text.

**Dark (default)**

| Token | Hex | on `--bg` #15161A | on `--surface` #1C1D22 | on `--raised` #24262C |
| --- | --- | --- | --- | --- |
| `--text` | #E8E8EC | 14.79 | 13.77 | 12.38 |
| `--text-muted` | #A4A7B0 | 7.52 | 7.00 | 6.29 |
| `--text-faint` | #8A8D98 | 5.46 | 5.08 | 4.57 |
| `--accent` | #A091FF | 6.88 | 6.40 | 5.75 |
| `--ok` | #4CC38A | 8.16 | 7.60 | 6.83 |
| `--warn` | #E5B64A | 9.57 | 8.91 | 8.01 |
| `--danger` | #F2706B | 6.29 | 5.85 | 5.26 |
| `--info` | #5AA9F0 | 7.20 | 6.70 | 6.03 |
| `--line-ctl` (input and control borders) | #6B6F7A | 3.60 | 3.35 | n/a |

Text on the accent button (`--accent-ink` #15161A on #A091FF): 6.88. Accent text on `--accent-soft` (#25233A): 5.79. Terminal text #D6D8DE on #0F1013: 13.35. The terminal stays dark in both themes.

**Light**

| Token | Hex | on `--bg` #F4F4F6 | on `--surface` #FFFFFF | on `--raised` #EDEDF0 |
| --- | --- | --- | --- | --- |
| `--text` | #1A1B1F | 15.66 | 17.21 | 14.73 |
| `--text-muted` | #555863 | 6.45 | 7.09 | 6.07 |
| `--text-faint` | #666975 | 4.98 | 5.47 | 4.68 |
| `--accent` | #5B47D6 | 5.76 | 6.33 | 5.42 |
| `--ok` | #1A7046 | 5.54 | 6.09 | 5.21 |
| `--warn` | #8A5D06 | 5.24 | 5.75 | 4.93 |
| `--danger` | #C2352D | 4.98 | 5.47 | 4.68 |
| `--info` | #1F69B5 | 5.10 | 5.61 | 4.80 |
| `--line-ctl` | #8A8D97 | 3.02 | 3.31 | n/a |

White on the accent button: 6.33. White on the solid danger button: 5.47. Accent on `--accent-soft` (#E9E6FB): 5.18.

The first light-theme `--ok` (#1E7F4F) measured 4.28 on `--raised` and failed, so it was darkened to #1A7046. Decorative dividers (`--line`) are about 1.6:1 on purpose; anything a user must find to operate (inputs, selects, toggles, secondary buttons) uses `--line-ctl` at 3:1 or more.

Not measured exactly: text on the 14% colour-mix tints behind chips and status rows. Those always use `--text`, which stays above 11:1 on any of the tints.

### Category colour and icon

A category is always shown as icon + label + colour, never colour alone. Icons are hand-drawn 24-unit strokes in an inline SVG sprite (`wire.js`), so they render from `file://` without an icon font.

| Category | Icon | Dark | Light | Contrast on bg (dark / light) |
| --- | --- | --- | --- | --- |
| web | browser window | #62B6F0 | #1D6AA2 | 8.15 / 5.26 |
| api | braces | #E68AC8 | #A1387F | 7.61 / 5.64 |
| database | cylinder | #DDB45E | #835F10 | 9.27 / 5.30 |
| service | port socket | #78C79A | #2B744A | 8.98 / 5.17 |
| infra-cve | chip | #F0937C | #AD452C | 7.89 / 5.22 |
| cloud-mock | cloud | #5CCFD4 | #126F75 | 9.75 / 5.38 |
| multi-host | three linked nodes | #A7B2C6 | #4F5B72 | 8.46 / 6.22 |

Category hues overlap the semantic hues a little (database ochre and warning amber, for example). That is acceptable only because a category never appears without its icon and label.

### Status semantics

Status is shape + word + colour:

| State | Shape | Colour | Used for |
| --- | --- | --- | --- |
| Running / Healthy / Ready | filled circle | ok | instances, services |
| Starting / Needs triage | half-filled circle | info | launches, triage |
| Expires soon | triangle | warn | TTL under 5 minutes (the reaper's warning window) |
| Stopped / Not installed | square | faint | instances, runtimes |
| Failed / Must-not-report | × | danger | launch steps, decoy hits |

Benchmark cells use icons as well as colour: found = check in a circle (ok), missed = dashed circle with a minus (danger), false positive = warning triangle (warn). Cells that changed since the last run get a violet tint and the word "new".

### Type

| Role | Family | Size / weight |
| --- | --- | --- |
| Page title | Bahnschrift, falling back to DIN Alternate, then Segoe UI | 26 / 600 (34 on first run and the hub) |
| Section heading, nav, tabs, numbers | Bahnschrift | 14–16 / 500–600; big numbers 34 / 600 |
| Body, tables, forms | Segoe UI Variable Text, Segoe UI, system-ui | 14 / 400, tables 13 |
| Hosts, ports, flags, IDs, CWE, commands | ui-monospace, Cascadia Code, Consolas | 12.5–15 |

Scale: 12 · 13 · 14 · 16 · 20 · 26 · 34 px. Numbers use tabular figures throughout, so countdowns and scores don't jitter.

Bahnschrift exists only on Windows. It is fine for these wireframes, but the product will need a bundled font; see the open questions.

### Shape and depth

Radii follow hierarchy: chips 4 px, controls 6 px, panels 10 px. Panels have borders and no shadow. Only overlays (side sheet, palette, menus, confirms, toasts) have a shadow, so depth always means "this is on top of something".

## Interaction rules

### Keyboard

| Keys | Action |
| --- | --- |
| `Ctrl K` (or `⌘ K`) | Command palette: launch a lab, jump to an instance, extend, stop all of mine, switch theme |
| `/` | Focus the search on the current page |
| `g` then `d` / `c` / `i` / `b` / `s` | Go to Dashboard, Catalogue, Instances, Benchmarks, Settings |
| `1` to `5` | Workspace tabs (Traffic is skipped while disabled) |
| `[` | Collapse or expand the workspace mission panel |
| `e` | Extend the current instance by 30 minutes |
| `?` | Shortcut list |
| `Esc` | Close the palette, sheet, menu or confirm |

Shortcuts don't fire while typing in a field. Tabs follow the ARIA tabs pattern (arrow keys move between tabs). The palette is a combobox with `aria-activedescendant`. Every page has a skip link and a visible 2 px accent focus ring.

### Destructive actions

Every destructive action asks first and says what is kept: *Stop* says containers, network and volumes go and flags and progress stay; *Reset* says in-lab changes go and flags stay the same because they're tied to the instance id; *Delete* is in the overflow menu, in red, with an ellipsis. Hint reveals also confirm, because they spend points that can't be refunded.

### Spoilers

- In training, vulnerabilities, ground truth and logs are hidden by default.
- The lab detail sheet has a *Show spoilers* switch over the vulnerability table and must-not-report list.
- The workspace Logs tab is guarded. Revealing logs is free but recorded in progress (open question below).
- Hidden content uses the `hidden` attribute, not a blur, so screen readers don't leak it either.
- Benchmark run detail and Lab Studio always show ground truth; there is no guard there.

### Motion

Motion only answers a state change: the side sheet slides in, the palette and toasts pop in, capacity bars ease to new values, the TTL ring sweeps, and a row flashes once after triage or an extend. The only continuous motion is the active launch step's spinner. All of it sits inside `@media (prefers-reduced-motion: no-preference)`; with reduced motion the spinner becomes a static half circle and nothing animates. Screenshots were taken with reduced motion on.

### Copy and access

Every exposed service shows its `127.0.0.1:<port>` "for tools" with *Copy*. HTTP services also show the browser URL (`http://<id>-<svc>.iav.localhost`) with *Copy* and *Open*, plus a one-line hint: the subdomain is for browsers, because the Windows resolver can't resolve `*.localhost` (spike e).

Each service lists ready-made commands, split into "From your machine" and "From the attack box":

- **From your machine:** HTTP commands use `http://127.0.0.1:<port>/`, so curl, ffuf, sqlmap and Python all work.
- **From the attack box:** commands use in-network names (`http://web:8080/`, `redis-cli -h cache`).
- **Attack-box-only services** (`expose: none`, such as CacheCade's `metrics`) say they aren't published to your machine and list only the attack-box command.

Copy buttons confirm in place ("Copied") instead of using a toast.

### Responsive

- Above 1100 px is the full layout.
- From 760 to 1100 px, dashboard and launch columns stack, and workspace header actions wrap.
- Below 760 px:
  - the rail becomes a drawer behind a menu button
  - the palette button shrinks to an icon
  - the safety chip shows only its lock
  - the workspace mission panel stacks above the tabs
  - Reset and Stop become icon buttons with labels for assistive tech
  - command rows stack
- The page never scrolls sideways. Only the tab strip and wide tables scroll inside their own containers. See `workspace-dark-narrow.png` (390 × 844).

## Screens and spec coverage

### First run ([first-run.html](wireframes/first-run.html))

A real sequence, so it is numbered. The six checks from the spec appear in order. Docker reachable, the socket proxy, and loopback binding show as passed; the control plane is at `http://127.0.0.1`. Creating the admin account is the current step, with the reason sign-in matters on loopback. Pre-pulling the starter pack shows a size table: the three Phase 1 labs (4, 15 and 6 MB), the attack box (250 MB), and the shared base and sidecar (33 MB), totalling 308 MB compressed, about 0.3 GB. Launching the first lab suggests Acme Shop. There's no nav rail, because nothing else is usable yet. The footer points multi-user installs at a dedicated VM.

### Dashboard ([dashboard.html](wireframes/dashboard.html))

- **Alerts row:** all three spec alert types, with state. Docker reachable is OK, exposure is OK (it turns red with `?exposed=1`), and the orphans alert is a warning with *Review*. Orphans are never cleaned up silently.
- **Capacity:**
  - CPU against the vCPU given to Docker
  - memory, with the launch headroom
  - instances against the limit, and the user's quota
  - image disk
- **Running now:** status shape, lab, id, owner, a live TTL countdown that turns amber under 5 minutes, access address, *Extend* and *Open*.
- **Latest benchmark scores:** P, R and F1 per scanner and suite, with a delta and an inline SVG sparkline of the last six runs.
- **Recent and favourite labs:** each with a cached badge or download size, and one-click launch.

### Catalogue ([catalogue.html](wireframes/catalogue.html))

- **Search and views:** a grid/table toggle, and search with `/` across name, id, CWE and OWASP.
- **Filters:** category (with counts; the empty Infra CVE and Multi-host are disabled and explain why on hover), difficulty, OWASP/CWE (placeholder `CWE-89, A05:2025, API1:2023`), source (external packs listed as Phase 5), benchmark-ready, has solver, and cached.
- **Image cache:** six labs are cached. *Pull the rest* downloads the other nine (564 MB). All 15 come to about 0.9 GB compressed.
- **Each card shows:**
  - category chip and difficulty pips with the word
  - a cached badge or download size
  - name and one-line summary
  - estimated time and number of services
  - CWE tags
  - the lab id in mono and a *Bench-ready* marker
  - a split *Launch* button whose menu offers *Launch with options…*, *Launch patched control* and *Add to suite…*
- **Multi-select:** opens a bottom bar with the count, the combined memory estimate, *Launch as range* (Phase 5, so it only shows a toast here), *Add to suite* and *Clear*.

Card launch buttons are deliberately neutral, with only the play icon in violet. Fifteen filled violet buttons drowned out the page.

### Lab detail ([lab-detail.html](wireframes/lab-detail.html))

The catalogue with the side sheet open for Acme Shop. Any card opens it.

- **Briefing:** briefing text and an objectives list. Acme Shop follows lab-format §10: one objective, the `admin-panel` flag (100 points), and decoys on `/search` (CWE-89) and `/login` (CWE-352).
- **Mini topology:** an SVG drawn from the lab's services, showing the containment boundary, the sidecar on the edge, and attack-box-only services dashed.
- **Resources, source and licence:** limits, the pinned image and digest, download size and cached state, source and licence, flags with points, and a ground-truth summary with the lab's suite.
- **Version history.**
- **Launch options:**
  - TTL
  - variant: vulnerable, or the patched control
  - access from your machine: *Browser URLs and 127.0.0.1 ports* (the default) or *Attack box only*. With D0-3 every service gets a port, so the spec's three-way "access mode" collapses to whether anything is published to the host at all.
  - attack box switch
  - egress switch, off by default; turning it on shows a warning that the lab can reach the internet and that the instance will carry an egress badge
- **Spoilers:** *Show spoilers* reveals the vulnerability table and the must-not-report list.
- **Footer:** a plain summary of the choices and the memory they need against what's free, then *Launch*. See `lab-detail-dark-options.png` for the lower half.

### Launch progress ([launch.html](wireframes/launch.html))

- **Steps:** pull → network → start → healthy → ready, each with a sub-line. A live log tail is timestamped from launch start, and the elapsed time sits in the header.
- **Side panel:** what was asked for, and a note that the merged compose was linted before anything started.
- **On success:** a banner and an automatic move to the workspace after 2 s.
- **Failure state** (`#failed`):
  - the failing step marked with ×
  - a danger banner naming the service and the health check
  - the last log lines in error colour
  - *Retry* and *View compose*, which shows the generated override with `cap_drop: [ALL]`, `no-new-privileges`, `read_only`, limits, labels and the internal network
  - *Cancel* becomes *Stop and clean up*

### Instance workspace ([workspace.html](wireframes/workspace.html))

This is the most important screen, so it got the most care.

- **Header:**
  - category, status, instance id, variant, and a "Contained, no egress" chip
  - lab name and its origin (lab id and version)
  - a TTL ring with the countdown and "left of 2 h"; it turns amber and says "expiring" under 5 minutes
  - a split *Extend* (30 min, 1 h, 2 h, with the 8 h maximum noted)
  - *Reset* and *Stop*, each with an inline confirm
  - an overflow menu: export logs, view compose, copy id, and *Delete instance and record…*
- **Mission panel** (left, collapsible with `[` to a 48 px icon strip). The content follows lab-format §11:
  - the briefing
  - two objectives: read the cache secret, and become the dashboard administrator
  - flags with their state (captured, with a masked value and time, or not yet) and points: `cache-secret` "Cache secret" (50) captured, `admin-session` "Admin session" (150) not yet, for 50 of 200 points
  - flag submission; a wrong flag explains that flags are unique per instance
  - lab-format's two hints, costing 10 and 30 points. Each shows its cost before reveal, and the confirm says what the reveal does to the best score (190 down to 160).
- **Tabs:**
  - **Access** (D0-3):
    - a note that everything is bound to loopback and only this instance may be targeted
    - `web`:
      - the browser URL `http://k3f9q2-web.iav.localhost` (*Copy*, *Open*) and `127.0.0.1:49212` for tools (*Copy*)
      - a hint that the subdomain is for browsers
      - `curl` and `ffuf` against `http://127.0.0.1:49212/`
      - `curl http://web:8080/` from the attack box
    - `cache`:
      - `127.0.0.1:49213`
      - `redis-cli -h 127.0.0.1 -p 49213` and `nmap -sV -p 49213 127.0.0.1`
      - `redis-cli -h cache` from the attack box
    - `metrics`: attack box only, not published, with `redis-cli -h metrics`
    - an attack box card listing its tools
  - **Terminal:** a static xterm-style mock of an attack box session:
    - `nmap -sV web cache metrics`
    - `redis-cli -h cache ping` returns PONG
    - `redis-cli -h metrics ping` returns NOAUTH, the decoy
    - a failed `curl https://example.com`, showing there is no egress
  - **Topology:**
    - your machine → `iav-edge` (Traefik) → sidecar → `web` and `cache`, inside the dashed `iav-k3f9q2_default` boundary
    - labels under the edge node for both entry points on 127.0.0.1: the browser on `:80` and tools on
      `:49212`/`:49213`. Both go through `iav-edge`, which publishes every host port (architecture §4); the
      sidecar accepts connections only from it
    - `metrics` and the attack box on the same network, with `metrics` marked attack box only
    - an "internet" node with a crossed-out link
    - a legend, and the network name and subnet
  - **Logs:**
    - spoiler-guarded
    - after reveal, a per-container filter (All, web, cache, metrics, sidecar, attackbox), a text filter and *Pause*
    - while paused, the button counts new lines
  - **Traffic:** visible but disabled, marked "Later".

### Benchmark run detail ([benchmark-run.html](wireframes/benchmark-run.html))

- **Header:**
  - scanner, version and suite
  - run id, execution mode and adapter (`finding.v1`)
  - a link to the run it's compared with
  - export as JSON or Markdown, and *Run again*
- **Score header:**
  - precision, recall and F1, each with a delta; F1 is in the accent colour
  - flags captured ("proof of exploitation")
  - duration, and time to first finding
  - TP/FN/FP counts with their icons
  - a pinned-manifest note: suite version, lab versions and image digests
- **Lab × vulnerability matrix:**
  - rows are labs, with their version
  - columns are CWE ids
  - cells show one icon per expected entry
  - an unmatched-findings count, and flags captured per lab
  - a note restating the three-part matching rule
- **Breakdowns:** by category, by CWE (weakest first) and by detection method, with counts and a bar.
- **Unmatched findings (triage):**
  - one needs triage, with *Mark false positive* or *Mark valid…*
  - *Mark valid…* opens the ground-truth proposal: the version bump, a YAML entry, and *Open proposal in Lab Studio*
  - one is a must-not-report decoy, marked as a confirmed false positive
- **Comparison:** newly found and newly missed, with the note that the runs are comparable because the suite version and digests match.

The suite is `web-core` as catalogue.md §2 defines it: labs 1–8 plus `skyforge-ssrf`. That gives 16 expected entries across 13 CWE columns and 14 flags. The numbers are internally consistent: 12 TP, 4 FN and 2 FP give P 0.86, R 0.75 and F1 0.80.

### Settings → Host ([settings-host.html](wireframes/settings-host.html))

- **Sub-navigation:** Host, Users and roles, API tokens, Image cache, Audit log. Everything except Host is a stub.
- **Docker:**
  - engine and resources
  - API access through the socket proxy on the internal network
  - a runtimes table: `runc` is the default; `runsc` (gVisor) is not installed, with the reason that Docker Desktop doesn't support it
- **Limits:** concurrent instances, per-user quota, memory headroom, default and maximum TTL, and the expiry warning.
- **Network exposure:**
  - the bind address as two clear choices; choosing "Another address" reveals the address field and a warning
  - the port range (41200–41299 by default since D1-2, with how many are in use; every exposed service gets one, HTTP included) and the lab domain (`iav.localhost`, for browser URLs)
  - the read-only control plane URL `http://127.0.0.1`, kept on a different site from labs (T-1.3, D0-4)
  - a preview of the persistent hazard banner
- **Saving:** a save bar, and a note that changes are audited.

## What the wireframes do not show

- **Not drawn at all:** Instances, the Benchmarks list and *New run* wizard, Progress, Lab Studio, and the Settings sub-pages other than Host. Their nav items open `stub.html`, which lists what the spec asks for. The login screen isn't drawn either. It's required from Phase 1 but wasn't in the Phase 0 screen list.
- **Mocked instead of live:**
  - Live updates (SSE) are simulated with timers.
  - The terminal is static text, not xterm.js.
  - The palette's command list is fixed.
- **Toasts only:** *Launch as range*, *Add to suite*, *Export*, *Reset* and *Stop*.
- **Rough edges:**
  - Only Acme Shop and CacheCade have a full briefing and objectives (from lab-format). For the other labs, the sheet uses the summary as the briefing and builds objectives from the flags. Their ground truth does come from catalogue.md §1.2.
  - Estimated times other than Acme Shop and CacheCade are guesses.

## Screenshots

All are 1440 × 900 unless noted. First run, Benchmark run and Settings are full-page captures.

| Screen | Dark | Light |
| --- | --- | --- |
| First run | [first-run-dark.png](wireframes/screenshots/first-run-dark.png) | [first-run-light.png](wireframes/screenshots/first-run-light.png) |
| Dashboard | [dashboard-dark.png](wireframes/screenshots/dashboard-dark.png) | [dashboard-light.png](wireframes/screenshots/dashboard-light.png) |
| Catalogue | [catalogue-dark.png](wireframes/screenshots/catalogue-dark.png) | [catalogue-light.png](wireframes/screenshots/catalogue-light.png) |
| Lab detail | [lab-detail-dark.png](wireframes/screenshots/lab-detail-dark.png) | [lab-detail-light.png](wireframes/screenshots/lab-detail-light.png) |
| Launch progress | [launch-dark.png](wireframes/screenshots/launch-dark.png) | [launch-light.png](wireframes/screenshots/launch-light.png) |
| Instance workspace | [workspace-dark.png](wireframes/screenshots/workspace-dark.png) | [workspace-light.png](wireframes/screenshots/workspace-light.png) |
| Benchmark run detail | [benchmark-run-dark.png](wireframes/screenshots/benchmark-run-dark.png) | [benchmark-run-light.png](wireframes/screenshots/benchmark-run-light.png) |
| Settings → Host | [settings-host-dark.png](wireframes/screenshots/settings-host-dark.png) | [settings-host-light.png](wireframes/screenshots/settings-host-light.png) |

Extra states (all dark):

- [workspace-dark-narrow.png](wireframes/screenshots/workspace-dark-narrow.png): 390 × 844
- [workspace-dark-terminal.png](wireframes/screenshots/workspace-dark-terminal.png)
- [workspace-dark-topology.png](wireframes/screenshots/workspace-dark-topology.png)
- [workspace-dark-logs.png](wireframes/screenshots/workspace-dark-logs.png)
- [workspace-dark-stop-confirm.png](wireframes/screenshots/workspace-dark-stop-confirm.png)
- [lab-detail-dark-options.png](wireframes/screenshots/lab-detail-dark-options.png): launch options, egress warning and spoilers on
- [launch-failed-dark.png](wireframes/screenshots/launch-failed-dark.png)
- [dashboard-dark-exposed.png](wireframes/screenshots/dashboard-dark-exposed.png): `?exposed=1`
- [palette-dark.png](wireframes/screenshots/palette-dark.png)
- [index-dark.png](wireframes/screenshots/index-dark.png)

They were captured with Playwright (`playwright-core` driving the installed Chrome) with reduced motion on.
`workspace-dark-topology.png` was re-shot on 2026-11-27 with headless Chrome 158 (`--force-prefers-reduced-motion`,
1440 × 900, `workspace.html?theme=dark#topology`) after the spike moved every host port onto the edge proxy. A scripted smoke test also clicked through these interactions with no page errors:

- catalogue: table view, filters, search, sheet, egress warning, spoilers and `Esc`
- palette: filtering
- workspace: tab keys, log reveal, filter and pause, panel collapse, a wrong flag, the stop confirm and extend
- benchmark: the triage proposal, and marking a false positive
- settings: the bind-address warning
- stub pages

## Open UX questions for Cameron

1. **Accent colour.** UV violet is the single accent. Keep it, or pick another hue? It must stay clear of the semantic green, amber, red and blue.
2. **Product fonts.** Bahnschrift and Segoe are Windows-only. Since IAV must work offline, the product should bundle fonts locally rather than use a CDN. My proposal is OFL faces: Barlow Semi Condensed for display, Inter or IBM Plex Sans for body, and JetBrains Mono or IBM Plex Mono for code. Alternatively, accept the system fonts per OS.
3. **Theme default.** The spec says dark by default. Always dark on first visit, or follow the OS and fall back to dark?
4. **Revealing logs in training.** Free but recorded in progress (as drawn), a point cost like hints, or instructor-controlled?
5. **Hint confirmations.** Confirm every reveal (as drawn), or only above a cost threshold?
6. **Narrow screens.** The workspace works at 390 px, but a phone terminal is poor. Is narrow a real target for trainees, or only for checking status and extending?
7. **Benchmark matrix columns.** Columns by CWE (as drawn) stay compact but stack several entries in one cell. The alternative is one column per expected entry id, which is exact but very wide for large suites.
8. **Control plane address.** This is now decision **D0-4** in [roadmap.md](roadmap.md), with the reasoning in [security-model.md](security-model.md) T-1.3. The wireframes follow its recommendation: the UI on `http://127.0.0.1` and labs on `*.iav.localhost`.
9. **Captured flags.** Show them masked (as drawn), in full, or not at all once captured?
10. **"Stop all of mine".** Is a single confirm enough, or should you have to type the count?
