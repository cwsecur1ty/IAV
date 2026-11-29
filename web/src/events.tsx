// Live status over Server-Sent Events (docs/api.md "Event stream"). EventSource can't send Authorization,
// so each connection first POSTs for a single-use ticket (valid 30 s) and opens /api/events?ticket=….
// Events are written into the TanStack Query cache. On any error the stream is closed (a ticket can't be
// reused, so EventSource's own retry would only get 401s), and we fetch a new ticket and reconnect with
// backoff; queries poll while the stream isn't live (queries.ts).
import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { api, ApiError, isAbort } from "./api";
import { LiveContext, type LiveState, type LiveValue } from "./live";
import { markExpiring, putInstance, putInstanceList, qk } from "./queries";
import type { EventPayloads, ReconcileReport, SystemInfo } from "./types";

const MAX_BACKOFF_MS = 30_000;

function backoff(attempt: number): number {
  const base = Math.min(MAX_BACKOFF_MS, 1000 * 2 ** Math.min(attempt, 5));
  return Math.round(base * (0.75 + Math.random() * 0.5)); // jitter, so tabs don't reconnect in lockstep
}

function isObject(v: unknown): v is Record<string, unknown> {
  return typeof v === "object" && v !== null && !Array.isArray(v);
}

export function LiveProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const [state, setState] = useState<LiveState>("connecting");
  const [retryAt, setRetryAt] = useState<number | null>(null);
  const [dismissed, setDismissed] = useState<ReadonlySet<string>>(() => new Set());
  const announced = useRef(new Set<string>()).current;
  const kick = useRef<() => void>(() => undefined);

  useEffect(() => {
    let disposed = false;
    let source: EventSource | null = null;
    let timer: number | undefined;
    let attempt = 0;
    let ac: AbortController | null = null;

    const close = () => {
      source?.close();
      source = null;
    };

    const scheduleRetry = () => {
      if (disposed) return;
      const delay = backoff(attempt++);
      setRetryAt(Date.now() + delay);
      window.clearTimeout(timer);
      timer = window.setTimeout(() => void connect(), delay);
    };

    const fail = () => {
      close();
      if (disposed) return;
      setState("offline");
      scheduleRetry();
    };

    async function connect() {
      window.clearTimeout(timer);
      if (disposed) return;
      close();
      ac?.abort();
      const myAc = new AbortController();
      ac = myAc;
      setRetryAt(null);

      let ticket: string;
      try {
        const t = await api.ticket("events", myAc.signal);
        ticket = typeof t?.ticket === "string" ? t.ticket : "";
        if (!ticket) throw new ApiError(0, "The API returned no ticket.");
      } catch (err) {
        if (disposed || isAbort(err) || myAc.signal.aborted) return;
        // 401: the session ended; api.ts already sent the app back to Sign in, which unmounts us.
        if (err instanceof ApiError && err.status === 401) return;
        fail();
        return;
      }
      if (disposed || myAc.signal.aborted) return;

      // Same origin, no credentials: the ticket in the URL is the only authentication.
      const es = new EventSource(`/api/events?ticket=${encodeURIComponent(ticket)}`);
      source = es;

      const on = <K extends keyof EventPayloads>(name: K, apply: (data: EventPayloads[K]) => void) => {
        es.addEventListener(name, (ev) => {
          if (source !== es) return;
          let data: unknown;
          try {
            data = JSON.parse(String((ev as MessageEvent).data));
          } catch {
            return; // ignore a malformed message rather than drop the stream
          }
          if (!isObject(data)) return;
          apply(data as unknown as EventPayloads[K]);
        });
      };

      on("hello", (d) => {
        attempt = 0;
        setState("live");
        setRetryAt(null);
        putInstanceList(qc, Array.isArray(d.instances) ? d.instances : []);
        // What isn't in hello may have changed while we were disconnected.
        void qc.invalidateQueries({ queryKey: qk.system });
        void qc.invalidateQueries({ queryKey: qk.reconcile });
      });
      on("instance", (d) => putInstance(qc, d));
      on("system", (d) => qc.setQueryData<SystemInfo>(qk.system, d));
      on("reconcile", (d) =>
        qc.setQueryData<ReconcileReport>(qk.reconcile, { ...d, items: Array.isArray(d.items) ? d.items : [] }),
      );
      on("expiring", (d) => {
        if (typeof d.id === "string") markExpiring(qc, d.id, typeof d.expiresAt === "string" ? d.expiresAt : "");
      });
      es.onerror = () => {
        if (source === es) fail();
      };
    }

    kick.current = () => {
      attempt = 0;
      setState("connecting");
      void connect();
    };

    const onOnline = () => {
      if (!source || source.readyState === EventSource.CLOSED) kick.current();
    };
    window.addEventListener("online", onOnline);
    void connect();

    return () => {
      disposed = true;
      window.clearTimeout(timer);
      ac?.abort();
      close();
      window.removeEventListener("online", onOnline);
      kick.current = () => undefined;
    };
  }, [qc]);

  const reconnect = useCallback(() => kick.current(), []);
  const dismiss = useCallback((key: string) => {
    setDismissed((prev) => new Set(prev).add(key));
  }, []);

  const value = useMemo<LiveValue>(
    () => ({ state, retryAt, reconnect, dismissed, dismiss, announced }),
    [state, retryAt, reconnect, dismissed, dismiss, announced],
  );
  return <LiveContext.Provider value={value}>{children}</LiveContext.Provider>;
}
