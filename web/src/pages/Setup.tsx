// First run (docs/wireframes/first-run.html), backed by GET/POST /api/setup.
import { useState, type FormEvent, type ReactNode } from "react";
import { api, ApiError, errorMessage } from "../api";
import { Icon } from "../components/Icon";
import { Brand, cssVar, SafetyChip, SkipLink, ThemeToggle } from "../components/ui";
import { isLoopback } from "../format";
import { useTitle } from "../hooks";
import type { AuthResult, SetupInfo } from "../types";

const MIN_PASSWORD = 12;

export function AuthTop({ bind }: { bind: string | null | undefined }) {
  return (
    <header className="setup-top">
      <Brand />
      <span className="spacer" />
      <SafetyChip bind={bind} loopback={isLoopback(bind)} />
      <ThemeToggle />
    </header>
  );
}

type StepState = "done" | "current" | "todo" | "failed" | "warn";

function Step({
  state,
  n,
  title,
  status,
  children,
}: {
  state: StepState;
  n: number;
  title: string;
  status: string;
  children: ReactNode;
}) {
  const marker =
    state === "done" ? <Icon name="check" /> : state === "failed" ? <Icon name="x" /> : state === "warn" ? "!" : n;
  return (
    <li className={state} aria-current={state === "current" ? "step" : undefined}>
      <span className="marker" aria-hidden="true">
        {marker}
      </span>
      <div className="stack">
        <h2>{title}</h2>
        {children}
      </div>
      <span className={`st${state === "done" ? " ok" : state === "failed" ? " bad" : state === "warn" ? " warnc" : ""}`}>
        {status}
      </span>
    </li>
  );
}

export function SetupPage({
  info,
  onRecheck,
  onCreated,
  onAlreadySetUp,
}: {
  info: SetupInfo;
  onRecheck: () => void;
  onCreated: (auth: AuthResult) => void;
  onAlreadySetUp: () => void;
}) {
  useTitle("First run");
  const [code, setCode] = useState("");
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<{ code?: string; username?: string; password?: string; confirm?: string }>({});
  const [formError, setFormError] = useState<ReactNode>(null);

  const docker = info.checks?.docker === true;
  const bind = info.checks?.bind ?? "";
  const loopback = isLoopback(bind);
  const origin = window.location.origin;
  const doneCount = (docker ? 1 : 0) + (loopback ? 1 : 0);
  const total = 5;

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    const errs: typeof errors = {};
    if (!code.trim()) errs.code = "Enter the setup code.";
    if (!username.trim()) errs.username = "Choose a username.";
    if (password.length < MIN_PASSWORD) errs.password = `Use at least ${MIN_PASSWORD} characters.`;
    if (confirm !== password) errs.confirm = "The passwords don't match.";
    setErrors(errs);
    setFormError(null);
    if (Object.keys(errs).length) {
      const first = errs.code ? "su-code" : errs.username ? "su-name" : errs.password ? "su-pw" : "su-pw2";
      document.getElementById(first)?.focus();
      return;
    }
    setBusy(true);
    try {
      const auth = await api.createAdmin(code.trim(), username.trim(), password);
      onCreated(auth);
    } catch (err) {
      if (err instanceof ApiError && err.status === 403) {
        setErrors({ code: "That setup code isn't right. Show it again with the command below." });
        document.getElementById("su-code")?.focus();
      } else if (err instanceof ApiError && err.status === 422) {
        setErrors({ password: err.message || `Use at least ${MIN_PASSWORD} characters.` });
        document.getElementById("su-pw")?.focus();
      } else if (err instanceof ApiError && err.status === 409) {
        setFormError(
          <>
            <b>IAV is already set up.</b> Sign in with the admin account instead.{" "}
            <button className="btn btn-sm" type="button" onClick={onAlreadySetUp}>
              Go to sign in
            </button>
          </>,
        );
      } else {
        setFormError(errorMessage(err));
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <SkipLink />
      <AuthTop bind={bind} />
      <main id="main" className="setup" tabIndex={-1}>
        <div className="setup-intro">
          <h1>Set up this host</h1>
          <p className="muted">
            IAV runs intentionally vulnerable software. These checks make sure it stays on this machine before
            anything starts.
          </p>
          <div className="setup-progress" aria-hidden="true">
            <span style={cssVar("--v", `${(doneCount / total) * 100}%`)} />
          </div>
          <p className="faint setup-count">
            {doneCount} of {total} done
          </p>
        </div>

        <ol className="setup-steps">
          <Step
            state={docker ? "done" : "failed"}
            n={1}
            title="Docker is reachable"
            status={docker ? "Passed" : "Not reachable"}
          >
            {docker ? (
              <p className="muted">The API reached the Docker Engine through its socket proxy.</p>
            ) : (
              <>
                <p className="muted">
                  The API couldn't reach the Docker Engine. Start Docker Desktop, wait until it says it's running,
                  then check again. You can still create the admin account now.
                </p>
                <div>
                  <button className="btn btn-sm" type="button" onClick={onRecheck}>
                    <Icon name="reset" />
                    Check again
                  </button>
                </div>
              </>
            )}
          </Step>

          <Step
            state={loopback ? "done" : "warn"}
            n={2}
            title="Bound to loopback"
            status={loopback ? "Passed" : "Exposed"}
          >
            {loopback ? (
              <p className="muted">
                The control plane is at <span className="mono">{origin}</span> and bound to{" "}
                <span className="mono">{bind}</span>. Other machines on your network can't connect.
              </p>
            ) : (
              <p className="muted">
                IAV is bound to <span className="mono">{bind || "an unknown address"}</span>, so other machines may be
                able to connect. Labs are intentionally vulnerable; bind to <span className="mono">127.0.0.1</span>{" "}
                unless you mean this.
              </p>
            )}
          </Step>

          <Step state="current" n={3} title="Create the admin account" status="In progress">
            <p className="muted">
              Sign-in is required even on loopback, so another local user or a malicious web page can't drive IAV.
            </p>
            {formError && (
              <div className="banner danger" role="alert">
                <Icon name="x-circle" />
                <div>{formError}</div>
              </div>
            )}
            <form className="setup-form" onSubmit={onSubmit} noValidate>
              <div className="field field-code">
                <label htmlFor="su-code">Setup code</label>
                <input
                  id="su-code"
                  type="text"
                  className="mono"
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                  autoComplete="one-time-code"
                  spellCheck={false}
                  autoCapitalize="off"
                  aria-invalid={errors.code ? true : undefined}
                  aria-describedby="su-code-help"
                  required
                />
                <span className="help" id="su-code-help">
                  {errors.code && (
                    <span className="err" role="alert">
                      {errors.code}{" "}
                    </span>
                  )}
                  Run <span className="mono">.\iav.ps1 setup-code</span> in the repo to show it. The code is never
                  logged.
                </span>
              </div>
              <div className="field full">
                <label htmlFor="su-name">Username</label>
                <input
                  id="su-name"
                  type="text"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  autoComplete="username"
                  spellCheck={false}
                  autoCapitalize="off"
                  aria-invalid={errors.username ? true : undefined}
                  aria-describedby={errors.username ? "su-name-err" : undefined}
                  required
                />
                {errors.username && (
                  <span className="help err" id="su-name-err" role="alert">
                    {errors.username}
                  </span>
                )}
              </div>
              <div className="field">
                <label htmlFor="su-pw">Password</label>
                <input
                  id="su-pw"
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  autoComplete="new-password"
                  minLength={MIN_PASSWORD}
                  aria-invalid={errors.password ? true : undefined}
                  aria-describedby="su-pw-help"
                  required
                />
                <span className="help" id="su-pw-help">
                  {errors.password ? (
                    <span className="err" role="alert">
                      {errors.password}
                    </span>
                  ) : (
                    `At least ${MIN_PASSWORD} characters.`
                  )}
                </span>
              </div>
              <div className="field">
                <label htmlFor="su-pw2">Confirm password</label>
                <input
                  id="su-pw2"
                  type="password"
                  value={confirm}
                  onChange={(e) => setConfirm(e.target.value)}
                  autoComplete="new-password"
                  aria-invalid={errors.confirm ? true : undefined}
                  aria-describedby={errors.confirm ? "su-pw2-err" : undefined}
                  required
                />
                {errors.confirm && (
                  <span className="help err" id="su-pw2-err" role="alert">
                    {errors.confirm}
                  </span>
                )}
              </div>
              <div>
                <button className="btn btn-primary" type="submit" disabled={busy}>
                  {busy ? "Creating…" : "Create admin account"}
                </button>
              </div>
            </form>
          </Step>

          <Step state="todo" n={4} title="Pre-pull the starter pack" status="Phase 3">
            <p className="muted">
              Image pre-pull arrives in Phase 3. In this build, lab images are built locally with{" "}
              <span className="mono">.\iav.ps1 labs build &lt;lab&gt;</span>; the catalogue says when one is
              missing.
            </p>
          </Step>

          <Step state="todo" n={5} title="Launch your first lab" status="Waiting">
            <p className="muted">After the account is created you land on the dashboard. Pick a lab from the catalogue.</p>
          </Step>
        </ol>

        <p className="setup-foot faint">
          <Icon name="info" size="sm" /> Single-user workstation setup. For a shared or classroom install, run IAV in
          a dedicated VM; see the security model.
        </p>
      </main>
    </>
  );
}
