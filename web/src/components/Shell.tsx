import { Fragment, useEffect, useRef, useState, type ReactNode } from "react";
import { href } from "../router";
import { initials, isLoopback } from "../format";
import { useSession } from "../session";
import { Icon, type IconName } from "./Icon";
import { Brand, cssVar, SafetyChip, SkipLink, ThemeToggle } from "./ui";

export interface Crumb {
  label: string;
  href?: string;
}

type NavKey = "dashboard" | "catalogue";

interface NavItem {
  label: string;
  icon: IconName;
  key?: NavKey;
  href?: string;
  later?: string; // shown instead of a link while the feature isn't built
}

// Rail as in the wireframes. Only Dashboard and Catalogue exist in slice 1A.
const NAV: NavItem[] = [
  { key: "dashboard", label: "Dashboard", icon: "dashboard", href: href.dashboard() },
  { key: "catalogue", label: "Catalogue", icon: "catalogue", href: href.labs() },
  { label: "Instances", icon: "instances", later: "Later" },
  { label: "Benchmarks", icon: "bench", later: "Phase 2" },
  { label: "Progress", icon: "progress", later: "Phase 4" },
  { label: "Lab Studio", icon: "studio", later: "Phase 5" },
  { label: "Settings", icon: "settings", later: "Later" },
];

function UserMenu() {
  const { user, signOut } = useSession();
  const [open, setOpen] = useState(false);
  const wrap = useRef<HTMLDivElement>(null);
  const btn = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (wrap.current && !wrap.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpen(false);
        btn.current?.focus();
      }
    };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const name = user?.username ?? "";
  return (
    <div className="pop-anchor" ref={wrap}>
      <button
        ref={btn}
        className="avatar avatar-btn"
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls="user-menu"
        aria-label={name ? `Account: ${name}` : "Account"}
        title={name || "Account"}
        onClick={() => setOpen((o) => !o)}
      >
        {initials(name)}
      </button>
      {open && (
        <div className="menu user-menu" id="user-menu" role="menu">
          <div className="hint">
            Signed in as <b>{name || "unknown"}</b>. This sign-in lasts for this tab only.
          </div>
          <hr />
          <button role="menuitem" type="button" autoFocus onClick={signOut}>
            <Icon name="logout" />
            Sign out
          </button>
        </div>
      )}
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
              <span className="nav-off" title={`${n.label} arrives ${n.later === "Later" ? "later" : `in ${n.later}`}`}>
                <Icon name={n.icon} />
                <span>{n.label}</span>
                <span className="stub-mark">{n.later}</span>
              </span>
            )}
          </li>
        ))}
      </ul>
      <div className="rail-foot">
        {system ? (
          <>
            <div className="row">
              <span>Instances</span>
              <span>{system.instances?.active ?? 0} active</span>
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
            <SafetyChip bind={system?.bind} loopback={!exposed} />
            <ThemeToggle />
            <UserMenu />
          </header>
          <main id="main" className={mainClass} tabIndex={-1}>
            {children}
          </main>
        </div>
      </div>
    </>
  );
}
