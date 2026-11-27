// Signed-in context: the user, sign-out, and the system status that the rail, the dashboard and the
// exposure banner all read (GET /api/system, polled every 10 s).
import { createContext, useContext, type ReactNode } from "react";
import { api } from "./api";
import { usePolling } from "./hooks";
import type { SystemInfo, User } from "./types";

interface SessionValue {
  user: User | null;
  signOut: () => void;
  system: SystemInfo | undefined;
  systemError: unknown;
  refreshSystem: () => void;
}

const SessionContext = createContext<SessionValue | null>(null);

export function SessionProvider({
  user,
  signOut,
  children,
}: {
  user: User | null;
  signOut: () => void;
  children: ReactNode;
}) {
  const sys = usePolling((signal) => api.system(signal), () => 10_000, []);
  return (
    <SessionContext.Provider
      value={{ user, signOut, system: sys.data, systemError: sys.error, refreshSystem: sys.refresh }}
    >
      {children}
    </SessionContext.Provider>
  );
}

export function useSession(): SessionValue {
  const v = useContext(SessionContext);
  if (!v) throw new Error("useSession outside SessionProvider");
  return v;
}
