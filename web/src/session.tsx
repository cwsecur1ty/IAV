// Signed-in context: the user and sign-out, plus the system status that the rail, the dashboard and the
// banners all read (GET /api/system through TanStack Query; kept current by the event stream).
import { createContext, useContext, type ReactNode } from "react";
import { useSystem } from "./queries";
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
  const sys = useSystem();
  const value: SessionValue = {
    user,
    signOut,
    system: sys.data,
    systemError: sys.error,
    refreshSystem: () => void sys.refetch(),
  };
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionValue {
  const v = useContext(SessionContext);
  if (!v) throw new Error("useSession outside SessionProvider");
  return v;
}
