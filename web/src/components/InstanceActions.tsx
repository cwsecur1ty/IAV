// Instance lifecycle controls (docs/wireframes/workspace.html .ws-head): time left, Extend, Reset and Stop.
// Confirmations are Radix AlertDialogs and Extend is a Radix Popover; every destructive action says what
// goes and what stays (ux.md "Destructive actions").
import * as AlertDialog from "@radix-ui/react-alert-dialog";
import * as Popover from "@radix-ui/react-popover";
import { useRef, useState, type ReactElement, type ReactNode } from "react";
import { errorMessage } from "../api";
import {
  clock,
  DEFAULT_WARN_MINUTES,
  duration,
  formatMinutes,
  isExpiring,
  parseTime,
  secondsLeft,
  shortTime,
} from "../format";
import { announce, useNow } from "../hooks";
import { useExtend, useReset, useStop } from "../queries";
import { useSession } from "../session";
import type { Instance } from "../types";
import { Icon } from "./Icon";
import { Tip } from "./ui";

/** The host's expiry warning window in minutes (system.ttl.warnMinutes; 5 by contract). */
export function useWarnMinutes(): number {
  const { system } = useSession();
  const w = system?.ttl?.warnMinutes;
  return typeof w === "number" && w > 0 ? w : DEFAULT_WARN_MINUTES;
}

function ConfirmDialog({
  trigger,
  title,
  description,
  cancelLabel,
  confirmLabel,
  busyLabel,
  danger = false,
  onConfirm,
}: {
  trigger: ReactElement;
  title: string;
  description: ReactNode;
  cancelLabel: string;
  confirmLabel: string;
  busyLabel: string;
  danger?: boolean;
  onConfirm: () => Promise<unknown>;
}) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function confirm() {
    setBusy(true);
    setError(null);
    try {
      await onConfirm();
      setOpen(false);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AlertDialog.Root
      open={open}
      onOpenChange={(o) => {
        if (busy) return;
        setOpen(o);
        if (!o) setError(null);
      }}
    >
      <AlertDialog.Trigger asChild>{trigger}</AlertDialog.Trigger>
      <AlertDialog.Portal>
        <AlertDialog.Overlay className="rx-overlay" />
        <AlertDialog.Content className="rx-alert">
          <AlertDialog.Title className="rx-alert-title">{title}</AlertDialog.Title>
          <AlertDialog.Description className="muted">{description}</AlertDialog.Description>
          {error && (
            <p className="err" role="alert">
              {error}
            </p>
          )}
          <div className="rx-actions">
            <AlertDialog.Cancel asChild>
              <button className="btn" type="button" disabled={busy}>
                {cancelLabel}
              </button>
            </AlertDialog.Cancel>
            <button
              className={danger ? "btn btn-danger-solid" : "btn btn-primary"}
              type="button"
              onClick={confirm}
              disabled={busy}
            >
              {busy ? busyLabel : confirmLabel}
            </button>
          </div>
        </AlertDialog.Content>
      </AlertDialog.Portal>
    </AlertDialog.Root>
  );
}

export function StopControl({ inst, compact = false }: { inst: Instance; compact?: boolean }) {
  const stop = useStop();
  return (
    <ConfirmDialog
      trigger={
        <button
          className={compact ? "btn btn-sm btn-danger" : "btn btn-danger"}
          type="button"
          aria-label={compact ? `Stop ${inst.id}` : "Stop"}
        >
          <Icon name="stop" />
          <span className={compact ? undefined : "hide-narrow"}>Stop</span>
        </button>
      }
      title={`Stop and remove ${inst.id}?`}
      description="Its containers, network and volumes are deleted, and its addresses stop working. You can launch the lab again at any time."
      cancelLabel="Keep running"
      confirmLabel="Stop instance"
      busyLabel="Stopping…"
      danger
      onConfirm={() => stop.mutateAsync(inst.id)}
    />
  );
}

export function ResetControl({ inst }: { inst: Instance }) {
  const reset = useReset();
  return (
    <ConfirmDialog
      trigger={
        <button className="btn" type="button" aria-label="Reset">
          <Icon name="reset" />
          <span className="hide-narrow">Reset</span>
        </button>
      }
      title={`Reset ${inst.id}?`}
      description="Removes the containers and their data, then starts them again from the lab's images. The addresses and ports stay the same, and so do the flags, because they're tied to this instance."
      cancelLabel="Cancel"
      confirmLabel="Reset instance"
      busyLabel="Resetting…"
      onConfirm={() => reset.mutateAsync(inst.id)}
    />
  );
}

/**
 * Extend: a Popover showing the new expiry and the latest possible one. At `ttl.latestExpiry` the button is
 * disabled (aria-disabled, so it stays focusable) and a tooltip says why.
 */
export function ExtendControl({ inst, compact = false }: { inst: Instance; compact?: boolean }) {
  const { system } = useSession();
  const now = useNow(1000);
  const extend = useExtend();
  const [open, setOpen] = useState(false);
  const primary = useRef<HTMLButtonElement>(null);

  const exp = parseTime(inst.expiresAt);
  if (inst.status !== "running" || exp === null) return null;

  const latest = parseTime(inst.ttl?.latestExpiry);
  const stepMin = inst.ttl?.extendMinutes ?? system?.ttl?.extendMinutes ?? 60;
  const maxMin = inst.ttl?.maxMinutes ?? system?.ttl?.maxMinutes ?? null;
  const wanted = exp + stepMin * 60_000;
  const next = latest !== null ? Math.min(wanted, latest) : wanted;
  const addedMin = Math.max(0, Math.round((next - exp) / 60_000));
  const atMax = latest !== null && addedMin < 1;
  const capped = latest !== null && wanted > latest;
  const cls = compact ? "btn btn-sm" : "btn";
  const label = compact ? `Extend ${inst.id}` : "Extend";

  if (atMax) {
    const why = `${inst.id} is at its maximum lifetime${maxMin ? ` (${formatMinutes(maxMin)})` : ""} and stops at ${shortTime(exp, now)}.`;
    return (
      <Tip content={why}>
        <button className={cls} type="button" aria-disabled="true" aria-label={`${label}: unavailable. ${why}`}>
          <Icon name="clock" />
          <span>Extend</span>
        </button>
      </Tip>
    );
  }

  const left = secondsLeft(inst, now) ?? 0;
  return (
    <Popover.Root
      open={open}
      onOpenChange={(o) => {
        setOpen(o);
        if (!o) extend.reset();
      }}
    >
      <Popover.Trigger asChild>
        <button className={cls} type="button" aria-label={label}>
          <Icon name="clock" />
          <span>Extend</span>
        </button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          className="rx-pop"
          align="end"
          sideOffset={6}
          collisionPadding={12}
          aria-label={`Extend ${inst.id}`}
          onOpenAutoFocus={(e) => {
            e.preventDefault();
            primary.current?.focus();
          }}
        >
          <b className="rx-pop-title">Extend {inst.id}</b>
          <dl className="kv">
            <dt>Stops at</dt>
            <dd>
              {shortTime(exp, now)} <span className="faint">({clock(left)} left)</span>
            </dd>
            <dt>After extending</dt>
            <dd>
              <b>{shortTime(next, now)}</b> <span className="faint">(+{formatMinutes(addedMin)})</span>
            </dd>
            <dt>Latest possible</dt>
            <dd>
              {latest !== null ? shortTime(latest, now) : "not set"}
              {maxMin ? <span className="faint"> ({formatMinutes(maxMin)} after it was ready)</span> : null}
            </dd>
          </dl>
          {capped && (
            <p className="muted small-note">This takes it to its maximum lifetime, so it can't be extended again.</p>
          )}
          {extend.error ? (
            <p className="err small-note" role="alert">
              {errorMessage(extend.error)}
            </p>
          ) : null}
          <div className="rx-actions">
            <Popover.Close asChild>
              <button className="btn" type="button">
                Cancel
              </button>
            </Popover.Close>
            <button
              ref={primary}
              className="btn btn-primary"
              type="button"
              disabled={extend.isPending}
              onClick={() =>
                extend.mutate(inst.id, {
                  onSuccess: (updated) => {
                    setOpen(false);
                    const until = parseTime(updated?.expiresAt);
                    announce(`Extended ${inst.id}${until !== null ? ` until ${shortTime(until)}` : ""}.`);
                  },
                })
              }
            >
              {extend.isPending ? "Extending…" : `Extend by ${formatMinutes(addedMin)}`}
            </button>
          </div>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

/** The header's TTL ring (wire.css .ws-ttl): countdown to expiresAt, amber in the warning window. */
export function TtlRing({ inst }: { inst: Instance }) {
  const warn = useWarnMinutes();
  const now = useNow(1000);
  const left = secondsLeft(inst, now);
  const exp = parseTime(inst.expiresAt);
  if (inst.status !== "running" || left === null || exp === null) return null;
  const ready = parseTime(inst.readyAt);
  const total = ready !== null && exp > ready ? (exp - ready) / 1000 : Math.max(left, 1);
  const frac = Math.min(1, Math.max(0, left / total));
  const r = 18;
  const c = 2 * Math.PI * r;
  const expiring = isExpiring(inst, now, warn);
  return (
    <div
      className={expiring ? "ws-ttl is-expiring" : "ws-ttl"}
      role="timer"
      aria-label={`Time left before this instance is stopped: ${duration(left)}${expiring ? ", expiring soon" : ""}`}
    >
      <svg className="ttl-ring" viewBox="0 0 44 44" aria-hidden="true">
        <circle className="bg" cx="22" cy="22" r={r} />
        <circle className="fg" cx="22" cy="22" r={r} strokeDasharray={c} strokeDashoffset={c * (1 - frac)} />
      </svg>
      <div aria-hidden="true">
        <b>{clock(left)}</b>
        <span className="muted">
          left of {duration(total)} · stops {shortTime(exp, now)}
        </span>
      </div>
    </div>
  );
}

/** Time left for tables and lists; amber in the warning window. */
export function TimeLeft({ inst, now, warnMinutes }: { inst: Instance; now: number; warnMinutes: number }) {
  const left = secondsLeft(inst, now);
  if (inst.status !== "running" || left === null) return <span className="faint">—</span>;
  const expiring = isExpiring(inst, now, warnMinutes);
  return (
    <span className={expiring ? "mono ttl-cell is-expiring" : "mono ttl-cell"}>
      {clock(left)}
      {expiring && <span className="sr-only"> (expiring soon)</span>}
    </span>
  );
}
