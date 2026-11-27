// Sign in (not drawn in the wireframes; uses the first-run layout). POST /api/login.
import { useEffect, useState, type FormEvent } from "react";
import { api, ApiError, errorMessage } from "../api";
import { Icon } from "../components/Icon";
import { SkipLink } from "../components/ui";
import { useNow, useTitle } from "../hooks";
import type { AuthResult } from "../types";
import { AuthTop } from "./Setup";

export function LoginPage({
  bind,
  notice,
  onSignedIn,
}: {
  bind: string | null | undefined;
  notice: string | null;
  onSignedIn: (auth: AuthResult) => void;
}) {
  useTitle("Sign in");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [retryUntil, setRetryUntil] = useState<number | null>(null);
  const now = useNow(1000, retryUntil !== null);
  const waitLeft = retryUntil ? Math.max(0, Math.ceil((retryUntil - now) / 1000)) : 0;

  useEffect(() => {
    if (retryUntil !== null && waitLeft === 0) setRetryUntil(null);
  }, [retryUntil, waitLeft]);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!username.trim() || !password) {
      setError("Enter your username and password.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const auth = await api.login(username.trim(), password);
      onSignedIn(auth);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setError("Wrong username or password.");
        setPassword("");
        document.getElementById("li-pw")?.focus();
      } else if (err instanceof ApiError && err.status === 429) {
        const secs = err.retryAfter && err.retryAfter > 0 ? Math.ceil(err.retryAfter) : 60;
        setRetryUntil(Date.now() + secs * 1000);
        setError(err.message || "Too many sign-in attempts.");
      } else {
        setError(errorMessage(err));
      }
    } finally {
      setBusy(false);
    }
  }

  const blocked = waitLeft > 0;

  return (
    <>
      <SkipLink />
      <AuthTop bind={bind} />
      <main id="main" className="setup login" tabIndex={-1}>
        <div className="setup-intro">
          <h1>Sign in</h1>
          <p className="muted">
            Sign-in lasts for this browser tab only. A new tab, or closing this one, asks for the password again.
          </p>
        </div>

        {notice && !error && (
          <div className="banner info" role="status">
            <Icon name="info" />
            <div>{notice}</div>
          </div>
        )}
        {error && (
          <div className="banner danger" role="alert">
            <Icon name="x-circle" />
            <div>
              {error}
              {blocked && (
                <>
                  {" "}
                  Try again in <b>{waitLeft} s</b>.
                </>
              )}
            </div>
          </div>
        )}

        <form className="panel panel-b login-form" onSubmit={onSubmit} noValidate>
          <div className="field">
            <label htmlFor="li-name">Username</label>
            <input
              id="li-name"
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              autoComplete="username"
              spellCheck={false}
              autoCapitalize="off"
              autoFocus
              required
            />
          </div>
          <div className="field">
            <label htmlFor="li-pw">Password</label>
            <input
              id="li-pw"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete="current-password"
              required
            />
          </div>
          <div>
            <button className="btn btn-primary" type="submit" disabled={busy || blocked}>
              {busy ? "Signing in…" : blocked ? `Wait ${waitLeft} s` : "Sign in"}
            </button>
          </div>
        </form>
      </main>
    </>
  );
}
