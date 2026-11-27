import { useCallback, useEffect, useRef, useState } from "react";
import { isAbort } from "./api";

export interface PollState<T> {
  data: T | undefined;
  error: unknown;
  loading: boolean;
  /** Fetch again now and restart the schedule. */
  refresh: () => void;
  /** Replace the data (e.g. with a POST response) and restart the schedule from it. */
  replace: (data: T) => void;
}

/**
 * Fetch, then schedule the next fetch with setTimeout (never overlapping). `nextDelay` decides the delay
 * from the latest data; return null to stop. Fetching pauses while the tab is hidden and resumes on focus.
 */
export function usePolling<T>(
  fetcher: (signal: AbortSignal) => Promise<T>,
  nextDelay: (data: T | undefined, error: unknown) => number | null,
  deps: readonly unknown[],
): PollState<T> {
  const [data, setData] = useState<T | undefined>(undefined);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  const [epoch, setEpoch] = useState(0);
  const seeded = useRef<{ value: T } | null>(null);
  const fetcherRef = useRef(fetcher);
  const delayRef = useRef(nextDelay);
  fetcherRef.current = fetcher;
  delayRef.current = nextDelay;

  useEffect(() => {
    let cancelled = false;
    let timer: number | undefined;
    let ac: AbortController | null = null;
    let last: T | undefined;

    const schedule = (ms: number | null) => {
      if (cancelled || ms === null) return;
      timer = window.setTimeout(tick, ms);
    };

    async function tick() {
      if (cancelled) return;
      if (document.visibilityState === "hidden") {
        schedule(1000);
        return;
      }
      ac = new AbortController();
      try {
        const d = await fetcherRef.current(ac.signal);
        if (cancelled) return;
        last = d;
        setData(d);
        setError(null);
        setLoading(false);
        schedule(delayRef.current(d, null));
      } catch (err) {
        if (cancelled || isAbort(err)) return;
        setError(err);
        setLoading(false);
        schedule(delayRef.current(last, err));
      }
    }

    if (seeded.current) {
      // A POST just returned fresh data: show it and wait the normal interval before polling.
      last = seeded.current.value;
      seeded.current = null;
      schedule(delayRef.current(last, null));
    } else {
      void tick();
    }
    return () => {
      cancelled = true;
      if (timer !== undefined) window.clearTimeout(timer);
      ac?.abort();
    };
    // `deps` is the caller's key list (e.g. an instance id); the fetcher itself is read through a ref.
  }, [...deps, epoch]);

  const refresh = useCallback(() => setEpoch((e) => e + 1), []);
  const replace = useCallback((d: T) => {
    seeded.current = { value: d };
    setData(d);
    setError(null);
    setEpoch((e) => e + 1);
  }, []);

  return { data, error, loading, refresh, replace };
}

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
