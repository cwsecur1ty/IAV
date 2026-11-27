import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";

/** A CSS custom property as a React style (React applies `--*` keys with style.setProperty, so CSP-safe). */
export function cssVar(name: `--${string}`, value: string): CSSProperties {
  return { [name]: value } as CSSProperties;
}
import { announce } from "../hooks";
import { capitalise, categoryIcon, categoryLabel, DIFFICULTY_LEVEL } from "../format";
import { useTheme } from "../theme";
import type { InstanceStatus } from "../types";
import { Icon, type IconName } from "./Icon";

export function CategoryChip({ category }: { category: string }) {
  // Always icon + label + colour, never colour alone (ux.md).
  return (
    <span className={`chip cat-${category}`}>
      <Icon name={categoryIcon(category)} />
      {categoryLabel(category)}
    </span>
  );
}

export function Difficulty({ level }: { level: string }) {
  return (
    <span className="diff" data-level={DIFFICULTY_LEVEL[level] ?? 0}>
      <i aria-hidden="true">
        <b />
        <b />
        <b />
        <b />
      </i>
      {capitalise(level)}
    </span>
  );
}

const STATUS: Record<InstanceStatus, { cls: string; label: string }> = {
  starting: { cls: "starting", label: "Starting" },
  running: { cls: "running", label: "Running" },
  stopping: { cls: "starting", label: "Stopping" },
  stopped: { cls: "stopped", label: "Stopped" },
  failed: { cls: "failed", label: "Failed" },
};

/** Status is shape + word + colour (ux.md "Status semantics"). */
export function StatusLabel({ status }: { status: InstanceStatus | string }) {
  const s = STATUS[status as InstanceStatus] ?? { cls: "stopped", label: capitalise(status) };
  return <span className={`status ${s.cls}`}>{s.label}</span>;
}

/** Short note for a feature that is not in this slice. Never a fake control. */
export function LaterNote({ children, icon = "info" }: { children: ReactNode; icon?: IconName }) {
  return (
    <p className="later-note">
      <Icon name={icon} size="sm" />
      <span>{children}</span>
    </p>
  );
}

export function ContainedChip({ network }: { network: { name: string; internal: boolean } | null | undefined }) {
  if (!network?.internal) return null;
  return (
    <span className="contained" title={`Internal network ${network.name}, no route to the internet`}>
      <Icon name="lock" />
      Contained, no egress
    </span>
  );
}

async function writeClipboard(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    /* fall through to the legacy path */
  }
  try {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.className = "copy-scratch";
    document.body.appendChild(ta);
    ta.select();
    const ok = document.execCommand("copy");
    ta.remove();
    return ok;
  } catch {
    return false;
  }
}

/** Copy confirms in place ("Copied") instead of a toast (ux.md "Copy and access"). */
export function CopyButton({
  text,
  label = "Copy",
  what,
  iconOnly = false,
}: {
  text: string;
  label?: string;
  what?: string;
  iconOnly?: boolean;
}) {
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");
  const timer = useRef<number | undefined>(undefined);
  useEffect(() => () => window.clearTimeout(timer.current), []);
  const onClick = async () => {
    const ok = await writeClipboard(text);
    setState(ok ? "copied" : "failed");
    announce(ok ? "Copied" : "Copy failed. Select the text and copy it by hand.");
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setState("idle"), 1400);
  };
  const shown = state === "copied" ? "Copied" : state === "failed" ? "Copy failed" : label;
  const aria = what ? `${shown}: ${what}` : shown;
  return (
    <button
      className={iconOnly ? "btn btn-ghost btn-icon btn-sm" : "btn btn-sm"}
      type="button"
      onClick={onClick}
      aria-label={iconOnly || what ? aria : undefined}
      title={iconOnly ? aria : undefined}
    >
      <Icon name={state === "copied" ? "check" : state === "failed" ? "x" : "copy"} />
      {!iconOnly && <span>{shown}</span>}
    </button>
  );
}

export function ThemeToggle() {
  const [theme, toggle] = useTheme();
  const label = theme === "dark" ? "Switch to light theme" : "Switch to dark theme";
  return (
    <button className="btn btn-ghost btn-icon" type="button" onClick={toggle} aria-label={label} title={label}>
      <Icon name={theme === "dark" ? "sun" : "moon"} />
    </button>
  );
}

/** "Loopback only" safety chip, or the exposed state when bound elsewhere. */
export function SafetyChip({ bind, loopback }: { bind: string | null | undefined; loopback: boolean }) {
  if (bind === null || bind === undefined) return null;
  if (loopback) {
    return (
      <span className="safety" title={`Control plane and all instances are bound to ${bind}`}>
        <Icon name="lock" />
        <span className="lbl">Loopback only</span>
      </span>
    );
  }
  return (
    <span className="safety exposed" title={`IAV is bound to ${bind}, not loopback`}>
      <Icon name="unlock" />
      <span className="lbl">Exposed on {bind}</span>
    </span>
  );
}

export function Brand({ href }: { href?: string }) {
  const inner = (
    <>
      <Icon name="mark" />
      <span>
        <b>IAV</b>
        <small>IAmVulnerable</small>
      </span>
    </>
  );
  return href ? (
    <a className="brand" href={href} aria-label="IAV dashboard">
      {inner}
    </a>
  ) : (
    <span className="brand">{inner}</span>
  );
}

/** Skip link that moves focus without touching the hash (the hash is the router). */
export function SkipLink() {
  return (
    <a
      className="skip"
      href="#main"
      onClick={(e) => {
        e.preventDefault();
        document.getElementById("main")?.focus();
      }}
    >
      Skip to content
    </a>
  );
}

export function ErrorBanner({ error, children }: { error?: ReactNode; children?: ReactNode }) {
  if (!error && !children) return null;
  return (
    <div className="banner danger" role="alert">
      <Icon name="x-circle" />
      <div>{error ?? children}</div>
    </div>
  );
}
