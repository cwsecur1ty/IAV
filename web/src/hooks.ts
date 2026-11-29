// Small React helpers. Server state lives in TanStack Query (queries.ts), not here.
import { useEffect, useState } from "react";

/** Current time, re-rendered every `ms` while `active`. */
export function useNow(ms: number, active = true): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return;
    setNow(Date.now());
    const id = window.setInterval(() => setNow(Date.now()), ms);
    return () => window.clearInterval(id);
  }, [ms, active]);
  return now;
}

/** Set document.title for a page. */
export function useTitle(title: string): void {
  useEffect(() => {
    document.title = title ? `${title} · IAV` : "IAV";
  }, [title]);
}

// A single polite live region (rendered by App) for short confirmations like "Copied".
let announcer: ((msg: string) => void) | null = null;
export function setAnnouncer(fn: ((msg: string) => void) | null): void {
  announcer = fn;
}
export function announce(msg: string): void {
  announcer?.(msg);
}
