// Boot and routing. On load: GET /api/setup; if setup is needed, show first run; else without a token,
// show Sign in; else the signed-in app. Any 401 forgets the token and returns to Sign in.
// Server state is TanStack Query (queries.ts); the signed-in app also opens the live event stream.
import * as Tooltip from "@radix-ui/react-tooltip";
import { QueryClientProvider, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState } from "react";
import { clearToken, currentToken, errorMessage, readToken, setUnauthorizedHandler, writeToken } from "./api";
import { Icon } from "./components/Icon";
import { Shell } from "./components/Shell";
import { LiveProvider } from "./events";
import { setAnnouncer, useTitle } from "./hooks";
import { CataloguePage } from "./pages/Catalogue";
import { DashboardPage } from "./pages/Dashboard";
import { InstancePage } from "./pages/Instance";
import { InstancesPage } from "./pages/Instances";
import { LoginPage } from "./pages/Login";
import { AuthTop, SetupPage } from "./pages/Setup";
import { makeQueryClient, qk, useLogout, useMe, useSetupInfo } from "./queries";
import { href, navigate, useRoute, type Route } from "./router";
import { SessionProvider } from "./session";
import type { AuthResult, SetupInfo, User } from "./types";

function Announcer() {
  const [msg, setMsg] = useState("");
  useEffect(() => {
    let t: number | undefined;
    setAnnouncer((m) => {
      setMsg("");
      window.clearTimeout(t);
      // Re-set after a tick so repeating the same message is announced again.
      t = window.setTimeout(() => setMsg(m), 30);
    });
    return () => {
      setAnnouncer(null);
      window.clearTimeout(t);
    };
  }, []);
  return (
    <div className="sr-only" role="status" aria-live="polite">
      {msg}
    </div>
  );
}

function BootScreen({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  useTitle(error ? "Can't reach IAV" : "Loading");
  return (
    <>
      <AuthTop bind={null} />
      <main id="main" className="setup" tabIndex={-1}>
        {error ? (
          <div className="setup-intro">
            <h1>Can't reach the IAV API</h1>
            <div className="banner danger" role="alert">
              <Icon name="x-circle" />
              <div>{errorMessage(error)}</div>
            </div>
            <p className="muted">
              Check that the stack is up (<span className="mono">.\iav.ps1 up</span>) and that you opened the address
              it printed.
            </p>
            <div>
              <button className="btn btn-primary" type="button" onClick={onRetry}>
                <Icon name="reset" />
                Try again
              </button>
            </div>
          </div>
        ) : (
          <p className="muted" role="status">
            Loading…
          </p>
        )}
      </main>
    </>
  );
}

function NotFound({ path }: { path: string }) {
  useTitle("Not found");
  return (
    <Shell crumbs={[{ label: "Not found" }]}>
      <div className="page-head">
        <div>
          <h1>Page not found</h1>
          <p>
            Nothing lives at <span className="mono">#{path}</span>.
          </p>
        </div>
      </div>
      <p>
        <a className="btn" href={href.dashboard()}>
          Go to the dashboard
        </a>
      </p>
    </Shell>
  );
}

function SignedIn({ route }: { route: Route }) {
  switch (route.name) {
    case "dashboard":
      return <DashboardPage />;
    case "labs":
      return <CataloguePage />;
    case "lab":
      return <CataloguePage openLab={route.id} />;
    case "instances":
      return <InstancesPage />;
    case "instance":
      return <InstancePage key={route.id} id={route.id} />;
    case "notfound":
      return <NotFound path={route.path} />;
    default:
      return <DashboardPage />;
  }
}

function AppRoutes() {
  const qc = useQueryClient();
  const { route, hash } = useRoute();
  const setup = useSetupInfo();
  const [token, setToken] = useState<string | null>(() => readToken());
  const [loginUser, setLoginUser] = useState<User | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const returnTo = useRef<string | null>(null);
  const logout = useLogout();
  const me = useMe(!!token);
  const user = me.data ?? loginUser;

  // Any 401 on an authenticated call: forget the token (api.ts already cleared storage) and sign in again.
  useEffect(() => {
    setUnauthorizedHandler(() => {
      setToken(null);
      setLoginUser(null);
      setNotice("Your session ended. Sign in again.");
    });
    return () => setUnauthorizedHandler(null);
  }, []);

  // Signed out: once the signed-in pages have unmounted, drop everything cached for that session.
  useEffect(() => {
    if (token) return;
    // Keep the setup query: the boot screen and Sign in depend on it.
    const sessionOnly = { predicate: (q: { queryKey: readonly unknown[] }) => q.queryKey[0] !== qk.setup[0] };
    void qc.cancelQueries(sessionOnly);
    qc.removeQueries(sessionOnly);
  }, [token, qc]);

  const onAuthenticated = useCallback(
    (auth: AuthResult) => {
      writeToken(auth.token);
      setToken(auth.token);
      setLoginUser(auth.user ?? null);
      if (auth.user) qc.setQueryData(qk.me, auth.user);
      setNotice(null);
      // After first run the API no longer needs setup; don't bounce back to #/setup.
      qc.setQueryData<SetupInfo>(qk.setup, (info) => (info && info.needed ? { ...info, needed: false } : info));
      const next = returnTo.current;
      returnTo.current = null;
      navigate(next && next !== href.login() && next !== href.setup() ? next : href.dashboard(), { replace: true });
    },
    [qc],
  );

  const signOut = useCallback(() => {
    // Best effort: revoke server-side, then forget locally whatever the answer.
    const t = currentToken();
    if (t) logout.mutate(t);
    clearToken();
    setToken(null);
    setLoginUser(null);
    setNotice("Signed out.");
    navigate(href.login(), { replace: true });
  }, [logout]);

  const info = setup.data;
  const ready = info !== undefined;
  const setupNeeded = ready && info.needed;

  // Route guards.
  useEffect(() => {
    if (!ready) return;
    if (setupNeeded) {
      if (route.name !== "setup") navigate(href.setup(), { replace: true });
      return;
    }
    if (!token) {
      if (route.name !== "login") {
        if (route.name !== "setup") returnTo.current = hash || href.dashboard();
        navigate(href.login(), { replace: true });
      }
      return;
    }
    if (route.name === "login" || route.name === "setup") navigate(href.dashboard(), { replace: true });
  }, [ready, setupNeeded, token, route.name, hash]);

  // Move focus to the page on navigation (not on first load), so screen readers follow route changes.
  const firstRoute = useRef(true);
  useEffect(() => {
    if (firstRoute.current) {
      firstRoute.current = false;
      return;
    }
    if (route.name === "lab") return; // the lab sheet manages its own focus
    window.scrollTo(0, 0);
    document.getElementById("main")?.focus({ preventScroll: true });
  }, [hash, route.name]);

  if (!info) {
    return <BootScreen error={setup.isFetching ? null : setup.error} onRetry={() => void setup.refetch()} />;
  }
  if (setupNeeded) {
    return (
      <SetupPage
        info={info}
        onRecheck={() => void setup.refetch()}
        onCreated={onAuthenticated}
        onAlreadySetUp={() => {
          setNotice("IAV is already set up. Sign in with the admin account.");
          void setup.refetch();
        }}
      />
    );
  }
  if (!token) {
    return <LoginPage bind={info.checks?.bind} notice={notice} onSignedIn={onAuthenticated} />;
  }
  if (route.name === "login" || route.name === "setup") return null; // redirecting
  return (
    <LiveProvider>
      <SessionProvider user={user} signOut={signOut}>
        <SignedIn route={route} />
      </SessionProvider>
    </LiveProvider>
  );
}

export function App() {
  const [queryClient] = useState(makeQueryClient);
  return (
    <QueryClientProvider client={queryClient}>
      <Tooltip.Provider delayDuration={300} skipDelayDuration={200}>
        <AppRoutes />
        <Announcer />
      </Tooltip.Provider>
    </QueryClientProvider>
  );
}
