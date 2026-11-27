// Boot and routing. On load: GET /api/setup; if setup is needed, show first run; else without a token,
// show Sign in; else the signed-in app. Any 401 forgets the token and returns to Sign in.
import { useCallback, useEffect, useRef, useState } from "react";
import { api, clearToken, errorMessage, readToken, setUnauthorizedHandler, writeToken } from "./api";
import { Icon } from "./components/Icon";
import { Shell } from "./components/Shell";
import { setAnnouncer, useTitle } from "./hooks";
import { CataloguePage } from "./pages/Catalogue";
import { DashboardPage } from "./pages/Dashboard";
import { InstancePage } from "./pages/Instance";
import { LoginPage } from "./pages/Login";
import { AuthTop, SetupPage } from "./pages/Setup";
import { href, navigate, useRoute, type Route } from "./router";
import { SessionProvider } from "./session";
import type { AuthResult, SetupInfo, User } from "./types";

type Boot = { state: "loading" } | { state: "error"; message: string } | { state: "ready"; info: SetupInfo };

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

function BootScreen({ boot, onRetry }: { boot: Boot; onRetry: () => void }) {
  useTitle(boot.state === "error" ? "Can't reach IAV" : "Loading");
  return (
    <>
      <AuthTop bind={null} />
      <main id="main" className="setup" tabIndex={-1}>
        {boot.state === "error" ? (
          <div className="setup-intro">
            <h1>Can't reach the IAV API</h1>
            <div className="banner danger" role="alert">
              <Icon name="x-circle" />
              <div>{boot.message}</div>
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
    case "instance":
      return <InstancePage key={route.id} id={route.id} />;
    case "notfound":
      return <NotFound path={route.path} />;
    default:
      return <DashboardPage />;
  }
}

export function App() {
  const { route, hash } = useRoute();
  const [boot, setBoot] = useState<Boot>({ state: "loading" });
  const [token, setToken] = useState<string | null>(() => readToken());
  const [user, setUser] = useState<User | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const returnTo = useRef<string | null>(null);

  const loadSetup = useCallback(async () => {
    setBoot({ state: "loading" });
    try {
      const info = await api.setup();
      setBoot({ state: "ready", info });
    } catch (err) {
      setBoot({ state: "error", message: errorMessage(err) });
    }
  }, []);

  useEffect(() => {
    void loadSetup();
  }, [loadSetup]);

  // Any 401 on an authenticated call: forget the token (api.ts already cleared storage) and sign in again.
  useEffect(() => {
    setUnauthorizedHandler(() => {
      setToken(null);
      setUser(null);
      setNotice("Your session ended. Sign in again.");
    });
    return () => setUnauthorizedHandler(null);
  }, []);

  // Who am I? Also validates a token restored from sessionStorage.
  useEffect(() => {
    if (!token) return;
    const ac = new AbortController();
    api.me(ac.signal).then(setUser, () => {
      /* 401 is handled globally; other errors leave the name blank */
    });
    return () => ac.abort();
  }, [token]);

  const onAuthenticated = useCallback((auth: AuthResult) => {
    writeToken(auth.token);
    setToken(auth.token);
    setUser(auth.user ?? null);
    setNotice(null);
    // After first run the API no longer needs setup; don't bounce back to #/setup.
    setBoot((b) => (b.state === "ready" && b.info.needed ? { state: "ready", info: { ...b.info, needed: false } } : b));
    const next = returnTo.current;
    returnTo.current = null;
    navigate(next && next !== href.login() && next !== href.setup() ? next : href.dashboard(), { replace: true });
  }, []);

  const signOut = useCallback(() => {
    // Best effort: revoke server-side, then forget locally whatever the answer.
    api.logout().catch(() => undefined);
    clearToken();
    setToken(null);
    setUser(null);
    setNotice("Signed out.");
    navigate(href.login(), { replace: true });
  }, []);

  const setupNeeded = boot.state === "ready" && boot.info.needed;

  // Route guards.
  useEffect(() => {
    if (boot.state !== "ready") return;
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
  }, [boot.state, setupNeeded, token, route.name, hash]);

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

  let content;
  if (boot.state !== "ready") {
    content = <BootScreen boot={boot} onRetry={loadSetup} />;
  } else if (setupNeeded) {
    content = (
      <SetupPage
        info={boot.info}
        onRecheck={loadSetup}
        onCreated={onAuthenticated}
        onAlreadySetUp={() => {
          setNotice("IAV is already set up. Sign in with the admin account.");
          void loadSetup();
        }}
      />
    );
  } else if (!token) {
    content = <LoginPage bind={boot.info.checks?.bind} notice={notice} onSignedIn={onAuthenticated} />;
  } else if (route.name === "login" || route.name === "setup") {
    content = null; // redirecting
  } else {
    content = (
      <SessionProvider user={user} signOut={signOut}>
        <SignedIn route={route} />
      </SessionProvider>
    );
  }

  return (
    <>
      {content}
      <Announcer />
    </>
  );
}
