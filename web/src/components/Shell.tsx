import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { Fragment, useEffect, useState, type ReactNode } from "react";
import { clock, initials, isExpiring, isLoopback, secondsLeft } from "../format";
import { announce, useNow } from "../hooks";
import { useLiveValue } from "../live";
import { useInstances } from "../queries";
import { href } from "../router";
import { useSession } from "../session";
import type { Instance } from "../types";
import { Icon, type IconName } from "./Icon";
import { ExtendControl, useWarnMinutes } from "./InstanceActions";
import { Brand, cssVar, SafetyChip, SkipLink, ThemeToggle, Tip } from "./ui";

export interface Crumb {
  label: string;
  href?: string;
}

type NavKey = "dashboard" | "catalogue" | "instances";

interface NavItem {
  label: string;
  icon: IconName;
  key?: NavKey;
  href?: string;
  later?: string; // shown instead of a link while the feature isn't built
}

// Rail as in the wireframes. Phase labels on disabled items follow decision D1-6.
const NAV: NavItem[] = [
  { key: "dashboard", label: "Dashboard", icon: "dashboard", href: href.dashboard() },
  { key: "catalogue", label: "Catalogue", icon: "catalogue", href: href.labs() },
  { key: "instances", label: "Instances", icon: "instances", href: href.instances() },
  { label: "Benchmarks", icon: "bench", later: "Phase 2" },
  { label: "Progress", icon: "progress", later: "Phase 4" },
  { label: "Lab Studio", icon: "studio", later: "Phase 5" },
  { label: "Settings", icon: "settings", later: "Phase 3" },
];

function UserMenu() {
  const { user, signOut } = useSession();
  const name = user?.username ?? "";
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger asChild>
        <button className="avatar avatar-btn" type="button" aria-label={name ? `Account: ${name}` : "Account"}>
          {initials(name)}
        </button>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content className="rx-menu" align="end" sideOffset={6} collisionPadding={8}>
          <DropdownMenu.Label className="rx-menu-hint">
            Signed in as <b>{name || "unknown"}</b>. This sign-in lasts for this tab only.
          </DropdownMenu.Label>
          <DropdownMenu.Separator className="rx-menu-sep" />
          <DropdownMenu.Item className="rx-menu-item" onSelect={signOut}>
            <Icon name="logout" />
            Sign out
          </DropdownMenu.Item>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}

/** The event stream's state as a small dot (shape + colour), explained by a tooltip. */
function LiveDot() {
  const { state, retryAt, reconnect } = useLiveValue();
  const now = useNow(1000, state === "offline" && retryAt !== null);
  let label: string;
  if (state === "live") label = "Live updates: connected.";
  else if (state === "connecting") label = "Live updates: connecting…";
  else {
    const wait = retryAt !== null ? Math.max(0, Math.ceil((retryAt - now) / 1000)) : null;
    label = `Live updates: disconnected. Checking every few seconds instead${
      wait !== null ? `; reconnecting in ${wait} s` : ""
    }. Select to reconnect now.`;
  }
  return (
    <Tip content={label} side="bottom">
      <button
        type="button"
        className={`live-dot is-${state}`}
        aria-label={label}
        aria-disabled={state !== "offline"}
        onClick={state === "offline" ? reconnect : undefined}
      >
        <span aria-hidden="true" />
      </button>
    </Tip>
  );
}

function expiryKey(i: Instance): string {
  return `${i.id}@${i.expiresAt ?? ""}`;
}

/**
 * One warning per instance per expiry window: shown when the API flags `expiring` (event or poll) or the
 * local countdown enters the last `warnMinutes`, until it's extended, stops, or is dismissed.
 */
function ExpiryBanners() {
  const { data } = useInstances();
  const { dismissed, dismiss, announced } = useLiveValue();
  const warn = useWarnMinutes();
  const now = useNow(1000);
  const shown = (data ?? []).filter((i) => isExpiring(i, now, warn) && !dismissed.has(expiryKey(i)));
  const keys = shown.map(expiryKey).join(",");

  useEffect(() => {
    for (const i of shown) {
      const k = expiryKey(i);
      if (announced.has(k)) continue;
      announced.add(k);
      announce(`${i.labName || i.lab} (${i.id}) stops in less than ${warn} minutes.`);
    }
    // `keys` stands in for `shown`, which is a new array every second.
  }, [keys, warn, announced]);

  if (!shown.length) return null;
  return (
    <div className="expiry-region" role="region" aria-label="Expiry warnings">
      {shown.map((i) => (
        <div key={i.id} className="banner warn expiry-banner">
          <Icon name="clock" />
          <div>
            <b>
              {i.labName || i.lab} <span className="mono">({i.id})</span> stops in{" "}
              <span className="mono">{clock(secondsLeft(i, now) ?? 0)}</span>.
            </b>{" "}
            When it expires, its containers and their data are removed.
          </div>
          <div className="actions">
            <ExtendControl inst={i} compact />
            <a className="btn btn-sm" href={href.instance(i.id)}>
              Open
            </a>
            <Tip content="Dismiss this warning">
              <button
                className="btn btn-ghost btn-icon btn-sm"
                type="button"
                aria-label={`Dismiss the warning for ${i.id}`}
                onClick={() => dismiss(expiryKey(i))}
              >
                <Icon name="x" />
              </button>
            </Tip>
          </div>
        </div>
      ))}
    </div>
  );
}

function Rail({ active }: { active?: NavKey }) {
  const { system } = useSession();
  return (
    <nav className="rail" aria-label="Primary">
      <Brand href={href.dashboard()} />
      <ul className="nav">
        {NAV.map((n) => (
          <li key={n.label}>
            {n.href ? (
              <a href={n.href} aria-current={n.key === active ? "page" : undefined}>
                <Icon name={n.icon} />
                <span>{n.label}</span>
              </a>
            ) : (
              <Tip content={`${n.label} arrives in ${n.later}`} side="right">
                <span className="nav-off" aria-disabled="true">
                  <Icon name={n.icon} />
                  <span>{n.label}</span>
                  <span className="stub-mark">{n.later}</span>
                </span>
              </Tip>
            )}
          </li>
        ))}
      </ul>
      <div className="rail-foot">
        {system ? (
          <>
            <div className="row">
              <span>Instances</span>
              <span>
                {system.capacity?.activeInstances ?? system.instances?.active ?? 0}
                {system.capacity?.maxInstances ? ` of ${system.capacity.maxInstances}` : " active"}
              </span>
            </div>
            <div className="row">
              <span>Lab ports</span>
              <span>
                {system.portsInUse} of {portCount(system.portRange)}
              </span>
            </div>
            <div className="bar">
              <span style={cssVar("--v", `${pct(system.portsInUse, portCount(system.portRange))}%`)} />
            </div>
            <div className="row">
              <span className="mono">v{system.version}</span>
            </div>
          </>
        ) : (
          <div className="row">
            <span className="faint">Loading system status…</span>
          </div>
        )}
      </div>
    </nav>
  );
}

export function portCount(range: [number, number] | null | undefined): number {
  if (!range || range.length < 2) return 0;
  return Math.max(0, range[1] - range[0] + 1);
}

export function pct(n: number, of: number): number {
  if (!of) return 0;
  return Math.min(100, Math.max(0, (n / of) * 100));
}

export function Shell({
  active,
  crumbs,
  mainClass = "content",
  children,
}: {
  active?: NavKey;
  crumbs: Crumb[];
  mainClass?: string;
  children: ReactNode;
}) {
  const { system } = useSession();
  const [railOpen, setRailOpen] = useState(false);

  useEffect(() => {
    document.body.classList.toggle("rail-open", railOpen);
    if (!railOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setRailOpen(false);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [railOpen]);

  useEffect(() => {
    const close = () => setRailOpen(false);
    window.addEventListener("hashchange", close);
    return () => {
      window.removeEventListener("hashchange", close);
      document.body.classList.remove("rail-open");
    };
  }, []);

  const exposed = system ? !isLoopback(system.bind) : false;
  const devOrigins = (system?.devOrigins ?? []).filter((o) => typeof o === "string" && o);

  return (
    <>
      <SkipLink />
      <div className="app">
        <Rail active={active} />
        {railOpen && <button type="button" className="rail-scrim" aria-label="Close navigation" onClick={() => setRailOpen(false)} />}
        <div className="main">
          {exposed && system && (
            // The persistent exposure banner (CLAUDE.md principle 2). Hazard stripes mean exposure only.
            <div className="hazard" role="alert">
              <Icon name="alert" />
              <span>
                <b>IAV is reachable from your network</b> on <span className="mono">{system.bind}</span>. Labs are
                intentionally vulnerable. Bind it to <span className="mono">127.0.0.1</span> unless you mean this.
              </span>
            </div>
          )}
          {devOrigins.length > 0 && (
            // Decision D1-5: shown on every signed-in page while IAV_DEV_ORIGINS is set. Not dismissable.
            <div className="dev-banner" role="region" aria-label="Development mode">
              <Icon name="code" />
              <span>
                <b>Development mode:</b> the API also accepts requests from{" "}
                <span className="mono">{devOrigins.join(", ")}</span>. Never run this way outside development.
              </span>
            </div>
          )}
          <header className="topbar">
            <button
              className="btn btn-ghost btn-icon menu-btn"
              type="button"
              aria-label="Open navigation"
              aria-expanded={railOpen}
              onClick={() => setRailOpen((o) => !o)}
            >
              <Icon name="menu" />
            </button>
            <nav className="crumbs" aria-label="Breadcrumb">
              {crumbs.map((c, i) => (
                <Fragment key={`${c.label}-${i}`}>
                  {i > 0 && <Icon name="chev-right" />}
                  {i === crumbs.length - 1 || !c.href ? (
                    <span aria-current={i === crumbs.length - 1 ? "page" : undefined}>{c.label}</span>
                  ) : (
                    <a href={c.href}>{c.label}</a>
                  )}
                </Fragment>
              ))}
            </nav>
            <span className="spacer" />
            <LiveDot />
            <SafetyChip bind={system?.bind} loopback={!exposed} />
            <ThemeToggle />
            <UserMenu />
          </header>
          <ExpiryBanners />
          <main id="main" className={mainClass} tabIndex={-1}>
            {children}
          </main>
        </div>
      </div>
    </>
  );
}
