// Launch progress (docs/wireframes/launch.html): steps and log from GET /api/instances/{id}.
// Also used for the resetting, stopping and failed states, which carry steps and log the same way (a reset
// replaces the steps with reset, lint, start, healthy, ready; labels and details come from the API).
import { useEffect, useRef } from "react";
import { errorMessage } from "../api";
import { Icon } from "../components/Icon";
import { LaunchError } from "../components/LaunchError";
import { ContainedChip, cssVar, ErrorBanner } from "../components/ui";
import { categoryLabel, clock, parseTime, variantLabel } from "../format";
import { useNow } from "../hooks";
import { InlineMd } from "../markdown";
import { useLaunch } from "../queries";
import { href } from "../router";
import type { Instance, InstanceStep, LabDetail, LintFinding, LogLine } from "../types";

function isError(f: LintFinding): boolean {
  const s = (f.severity ?? "").toLowerCase();
  return s === "error" || s === "err";
}

/** The launch linter's findings for the merged config (Instance.lint), once the lint step has run. */
function LintPanel({ inst }: { inst: Instance }) {
  const findings = inst.lint ?? [];
  const step = (inst.steps ?? []).find((s) => s.id === "lint");
  const ran = step ? step.state === "done" || step.state === "failed" : findings.length > 0;
  const errors = findings.filter(isError);
  const warnings = findings.filter((f) => !isError(f));
  return (
    <section className="panel" aria-labelledby="lint-h">
      <div className="panel-h">
        <h2 id="lint-h">Launch linter</h2>
        {ran && (
          <span className={`aside${errors.length ? " err" : ""}`}>
            {errors.length} {errors.length === 1 ? "error" : "errors"}, {warnings.length}{" "}
            {warnings.length === 1 ? "warning" : "warnings"}
          </span>
        )}
      </div>
      <div className="panel-b stack small-note">
        {!ran ? (
          <p className="muted">
            Nothing starts until the merged lab and IAV override pass the linter: no privileged mode, no host mounts,
            capabilities dropped, limits set.
          </p>
        ) : (
          <p>
            <b>Linted before anything started:</b> {errors.length} {errors.length === 1 ? "error" : "errors"},{" "}
            {warnings.length} {warnings.length === 1 ? "warning" : "warnings"}.
            {errors.length > 0 && " Errors block the launch."}
          </p>
        )}
        {findings.length > 0 && (
          <ul className="lint-list">
            {findings.map((f, i) => (
              <li key={`${f.rule}-${f.service ?? ""}-${i}`} className={isError(f) ? "is-error" : "is-warn"}>
                <Icon name={isError(f) ? "x-circle" : "alert"} size="sm" />
                <span className="mono lint-rule">{f.rule}</span>
                <span>
                  {f.service && <span className="mono">{f.service}: </span>}
                  {f.message}
                  <span className="sr-only"> ({isError(f) ? "error" : "warning"})</span>
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}

function levelClass(level: string): string {
  const l = level.toLowerCase();
  if (l === "warn" || l === "warning") return "lvl-warn";
  if (l === "error" || l === "err" || l === "fatal" || l === "critical") return "lvl-err";
  return "";
}

function Stepper({ steps, label }: { steps: InstanceStep[]; label: string }) {
  if (!steps.length) return null;
  return (
    <ol
      className="stepper"
      aria-label={label}
      style={cssVar("--steps", String(steps.length))}
    >
      {steps.map((s) => (
        <li key={s.id} className={s.state} aria-current={s.state === "active" ? "step" : undefined}>
          <span className="dot" aria-hidden="true" />
          <b>{s.label}</b>
          <span className="sub">{s.detail || " "}</span>
          <span className="sr-only">{s.state === "active" ? "in progress" : s.state}</span>
        </li>
      ))}
    </ol>
  );
}

function LiveLog({ lines, aside, label }: { lines: LogLine[]; aside: string; label: string }) {
  const box = useRef<HTMLDivElement>(null);
  const stick = useRef(true);
  useEffect(() => {
    const el = box.current;
    if (el && stick.current) el.scrollTop = el.scrollHeight;
  }, [lines.length]);
  return (
    <section className="panel" aria-labelledby="log-h">
      <div className="panel-h">
        <h2 id="log-h">Live log</h2>
        <span className="aside">{aside}</span>
      </div>
      <div
        className="log launch-log"
        role="log"
        aria-live="polite"
        tabIndex={0}
        aria-label={label}
        ref={box}
        onScroll={(e) => {
          const el = e.currentTarget;
          stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 40;
        }}
      >
        {lines.length === 0 && (
          <div>
            <span className="t" />
            <span className="src" />
            <span className="faint">Waiting for the first log line…</span>
          </div>
        )}
        {lines.map((l, i) => (
          <div key={i}>
            <span className="t">+{Number.isFinite(l.t) ? l.t.toFixed(1) : "?"}s</span>
            <span className="src">{l.level}</span>
            <span className={levelClass(l.level)}>{l.msg}</span>
          </div>
        ))}
      </div>
    </section>
  );
}

export function LaunchProgress({
  inst,
  lab,
  justReady,
  onOpenWorkspace,
  pollError,
}: {
  inst: Instance;
  lab: LabDetail | null;
  justReady: boolean;
  onOpenWorkspace: () => void;
  pollError: unknown;
}) {
  const { launch, pending, error: launchError, clearError } = useLaunch();
  const starting = inst.status === "starting";
  const steps = inst.steps ?? [];
  // A reset replaces the steps, starting with `reset`.
  const isReset = steps.some((s) => s.id === "reset");
  const what = isReset ? "reset" : "launch";
  const now = useNow(1000, starting);
  const created = parseTime(inst.createdAt);
  const ready = parseTime(inst.readyAt);
  const log = inst.log ?? [];
  const name = inst.labName || inst.lab;
  const lastT = log.length ? log[log.length - 1]!.t : null;

  let heading: string;
  let timing: string | null = null;
  if (inst.status === "failed") {
    heading = isReset ? `Reset failed: ${name}` : `Launch failed: ${name}`;
    if (!isReset && lastT !== null && Number.isFinite(lastT)) timing = `Failed after ${clock(lastT)}`;
  } else if (inst.status === "resetting") {
    heading = `Resetting ${name}`;
  } else if (inst.status === "stopping") {
    heading = `Stopping ${name}`;
  } else if (inst.status === "running") {
    heading = `Ready: ${name}`;
    if (created !== null && ready !== null) timing = `Ready in ${clock((ready - created) / 1000)}`;
  } else {
    heading = `Launching ${name}`;
    if (created !== null) timing = `Elapsed ${clock((now - created) / 1000)}`;
  }

  const logAside =
    inst.status === "failed"
      ? "last lines before the failure"
      : inst.status === "stopping"
        ? "following docker compose down"
        : inst.status === "resetting"
          ? "following the reset"
          : "following the launch";

  return (
    <>
      <div className="page-head">
        <div>
          <h1>{heading}</h1>
          <p>
            Instance <span className="mono">{inst.id}</span>
            {timing && (
              <>
                {" · "}
                <b className="mono">{timing}</b>
              </>
            )}
          </p>
        </div>
        <div className="actions">
          {inst.status === "failed" && (
            <>
              <a className="btn" href={href.lab(inst.lab)}>
                Back to the lab
              </a>
              <button
                className="btn btn-primary"
                type="button"
                disabled={pending !== null}
                onClick={() => launch(inst.lab, inst.variant)}
              >
                <Icon name="reset" />
                {pending ? "Launching…" : "Launch again"}
              </button>
            </>
          )}
        </div>
      </div>

      <Stepper steps={steps} label={isReset ? "Reset steps" : "Launch steps"} />

      {inst.status === "failed" && (
        <div className="banner danger" role="alert">
          <Icon name="x-circle" />
          <div>
            <b>The {what} failed.</b> {inst.error ? <InlineMd text={inst.error} /> : "The API gave no reason."} IAV
            cleaned up after it: nothing from this instance is left running.
          </div>
        </div>
      )}
      {inst.status === "resetting" && (
        <div className="banner info" role="status">
          <Icon name="reset" />
          <div>
            <b>Resetting.</b> Removing the containers and their data, then starting them again. The addresses,
            ports and flags stay the same.
          </div>
        </div>
      )}
      {inst.status === "running" && justReady && (
        <div className="banner info" role="status">
          <Icon name="check-circle" />
          <div>
            <b>All services healthy.</b> Opening the workspace in 2 seconds.
          </div>
          <div className="actions">
            <button className="btn btn-primary" type="button" onClick={onOpenWorkspace}>
              Open workspace
            </button>
          </div>
        </div>
      )}
      {inst.status === "stopping" && (
        <div className="banner info" role="status">
          <Icon name="stop" />
          <div>
            <b>Stopping.</b> Removing this instance's containers, network and volumes.
          </div>
        </div>
      )}
      <LaunchError error={launchError} onDismiss={clearError} />
      {!!pollError && (
        <ErrorBanner error={`Lost contact with the API: ${errorMessage(pollError)}. Retrying…`} />
      )}

      <div className="launch-grid">
        <LiveLog lines={log} aside={logAside} label={isReset ? "Reset log" : "Launch log"} />
        <aside className="stack gap-16">
          <section className="panel" aria-labelledby="asked-h">
            <div className="panel-h">
              <h2 id="asked-h">What you asked for</h2>
            </div>
            <div className="panel-b">
              <dl className="kv">
                <dt>Lab</dt>
                <dd>
                  {name} <span className="mono faint">v{inst.labVersion}</span>
                </dd>
                <dt>Category</dt>
                <dd>{categoryLabel(inst.category)}</dd>
                <dt>Variant</dt>
                <dd>{variantLabel(inst.variant, lab?.variants)}</dd>
                {inst.network && (
                  <>
                    <dt>Network</dt>
                    <dd>
                      <span className="mono">{inst.network.name}</span>{" "}
                      <span className="mono faint">{inst.network.subnet}</span>
                      <div>
                        {inst.network.internal ? (
                          <ContainedChip network={inst.network} />
                        ) : (
                          <span className="faint">not marked internal</span>
                        )}
                      </div>
                    </dd>
                  </>
                )}
                {(inst.images ?? []).length > 0 && (
                  <>
                    <dt>{inst.images.length === 1 ? "Image" : "Images"}</dt>
                    <dd>
                      {inst.images.map((im) => (
                        <div key={im.service} className="mono img-ref">
                          {im.service}: {im.ref}
                        </div>
                      ))}
                    </dd>
                  </>
                )}
              </dl>
            </div>
          </section>
          <LintPanel inst={inst} />
          {starting && <p className="muted small-note">When every service is healthy you land in the workspace.</p>}
          {inst.status === "resetting" && (
            <p className="muted small-note">When every service is healthy again you're back in the workspace.</p>
          )}
        </aside>
      </div>
    </>
  );
}
