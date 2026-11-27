// Connection state of the live event stream (GET /api/events), shared by the header dot and by the
// queries, which poll only while the stream is not live. The stream itself is in events.tsx.
import { createContext, useContext } from "react";

export type LiveState = "connecting" | "live" | "offline";

export interface LiveValue {
  state: LiveState;
  /** When the next reconnect attempt is due (ms since epoch), while offline. */
  retryAt: number | null;
  /** Get a fresh ticket and reconnect now. */
  reconnect: () => void;
  /** Expiry warnings the user dismissed, keyed `${id}@${expiresAt}` (one warning per expiry window). */
  dismissed: ReadonlySet<string>;
  dismiss: (key: string) => void;
  /** Keys already announced to screen readers, so each warning is announced once. */
  announced: Set<string>;
}

const noop = () => undefined;

export const LiveContext = createContext<LiveValue>({
  state: "offline",
  retryAt: null,
  reconnect: noop,
  dismissed: new Set(),
  dismiss: noop,
  announced: new Set(),
});

export function useLiveValue(): LiveValue {
  return useContext(LiveContext);
}

/** True while the event stream is connected and has said hello; queries stop polling then. */
export function useLive(): boolean {
  return useContext(LiveContext).state === "live";
}
