import * as Tooltip from "@radix-ui/react-tooltip";
import { useEffect, useRef, useState, type CSSProperties, type ReactElement, type ReactNode } from "react";
import { announce } from "../hooks";
import { capitalise, categoryIcon, categoryLabel, DIFFICULTY_LEVEL } from "../format";
import { useTheme } from "../theme";
import type { InstanceStatus } from "../types";
import { Icon, type IconName } from "./Icon";

/** A CSS custom property as a React style (React applies `--*` keys with style.setProperty, so CSP-safe). */
export function cssVar(name: `--${string}`, value: string): CSSProperties {
  return { [name]: value } as CSSProperties;
}

/**
 * Radix Tooltip around one element (which must accept a ref: a DOM element or a forwardRef component).
 * Shows on hover and on keyboard focus; the App mounts the Tooltip.Provider.
 */
export function Tip({
  content,
  children,
  side = "top",
  align = "center",
}: {
  content: ReactNode;
  children: ReactElement;
  side?: "top" | "right" | "bottom" | "left";
  align?: "start" | "center" | "end";
}) {
  if (content === null || content === undefined || content === "") return children;
  return (
    <Tooltip.Root>
      <Tooltip.Trigger asChild>{children}</Tooltip.Trigger>
      <Tooltip.Portal>
        <Tooltip.Content className="rx-tip" side={side} align={align} sideOffset={6} collisionPadding={8}>
          {content}
        </Tooltip.Content>
      </Tooltip.Portal>
    </Tooltip.Root>
  );
}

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
  resetting: { cls: "starting", label: "Resetting" },
  stopping: { cls: "starting", label: "Stopping" },
  stopped: { cls: "stopped", label: "Stopped" },
  failed: { cls: "failed", label: "Failed" },
};

/**
 * Status is shape + word + colour (ux.md "Status semantics"). A running instance inside its warning window
 * shows the triangle and "Expires soon".
 */
export function StatusLabel({ status, expiring = false }: { status: InstanceStatus | string; expiring?: boolean }) {
  if (status === "running" && expiring) return <span className="status expiring">Expires soon</span>;
  const s = STATUS[status as InstanceStatus] ?? { cls: "stopped", label: capitalise(status) };
  return <span className={`status ${s.cls}`}>{s.label}</span>;
}

const HEALTH: Record<string, { cls: string; label: string }> = {
  healthy: { cls: "running", label: "Healthy" },
  starting: { cls: "starting", label: "Starting" },
  unhealthy: { cls: "failed", label: "Unhealthy" },
  exited: { cls: "failed", label: "Exited" },
  none: { cls: "none", label: "No healthcheck" },
};

/** A container's health from Instance.health, with the same shape + word + colour rule. */
export function HealthLabel({ state }: { state: string }) {
  const h = HEALTH[state] ?? { cls: "none", label: capitalise(state || "unknown") };
  return <span className={`status ${h.cls}`}>{h.label}</span>;
}

export function isBadHealth(state: string): boolean {
  return state === "unhealthy" || state === "exited";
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
    <Tip content={`Internal network ${network.name}, no route to the internet`}>
      <span className="contained">
        <Icon name="lock" />
        Contained, no egress
      </span>
    </Tip>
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
  const button = (
    <button
      className={iconOnly ? "btn btn-ghost btn-icon btn-sm" : "btn btn-sm"}
      type="button"
      onClick={onClick}
      aria-label={iconOnly || what ? aria : undefined}
    >
      <Icon name={state === "copied" ? "check" : state === "failed" ? "x" : "copy"} />
      {!iconOnly && <span>{shown}</span>}
    </button>
  );
  return iconOnly ? <Tip content={aria}>{button}</Tip> : button;
}

export function ThemeToggle() {
  const [theme, toggle] = useTheme();
  const label = theme === "dark" ? "Switch to light theme" : "Switch to dark theme";
  return (
    <Tip content={label} side="bottom">
      <button className="btn btn-ghost btn-icon" type="button" onClick={toggle} aria-label={label}>
        <Icon name={theme === "dark" ? "sun" : "moon"} />
      </button>
    </Tip>
  );
}

/** "Loopback only" safety chip, or the exposed state when bound elsewhere. */
export function SafetyChip({ bind, loopback }: { bind: string | null | undefined; loopback: boolean }) {
  if (bind === null || bind === undefined) return null;
  if (loopback) {
    return (
      <Tip content={`Control plane and all instances are bound to ${bind}`} side="bottom">
        <span className="safety">
          <Icon name="lock" />
          <span className="lbl">Loopback only</span>
        </span>
      </Tip>
    );
  }
  return (
    <Tip content={`IAV is bound to ${bind}, not loopback`} side="bottom">
      <span className="safety exposed">
        <Icon name="unlock" />
        <span className="lbl">Exposed on {bind}</span>
      </span>
    </Tip>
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
