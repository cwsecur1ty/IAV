// Lab detail side sheet (docs/wireframes/lab-detail.html), from GET /api/labs/{id}. The sheet is a Radix
// Dialog (focus trap, Escape, outside click, aria-hidden on the page behind it); closing it navigates back to
// the catalogue.
import * as Dialog from "@radix-ui/react-dialog";
import { useRef, useState } from "react";
import { ApiError, errorMessage } from "../api";
import { Icon } from "../components/Icon";
import { LaunchError } from "../components/LaunchError";
import { CategoryChip, Difficulty, ErrorBanner, LaterNote } from "../components/ui";
import { defaultVariant, formatMinutes, formatResources, variantLabel } from "../format";
import { InlineMd, Markdown } from "../markdown";
import { useLab, useLaunch } from "../queries";
import { href, navigate } from "../router";
import type { LabDetail, LintFinding } from "../types";

function isLintError(f: LintFinding): boolean {
  const s = (f.severity ?? "").toLowerCase();
  return s === "error" || s === "err";
}

function exposeLabel(expose: string): string {
  if (expose === "proxy") return "Browser URL and 127.0.0.1 port";
  if (expose === "tcp") return "127.0.0.1 port";
  if (expose === "none") return "Not published (attack box only)";
  return expose;
}

function SheetBody({ lab }: { lab: LabDetail }) {
  const { launch, pending, error, clearError } = useLaunch();
  const variants = lab.variants ?? [];
  const lintFindings = lab.lintFindings ?? [];
  const lintErrors = lab.lint?.errors ?? lintFindings.filter(isLintError).length;
  const lintWarnings = lab.lint?.warnings ?? lintFindings.filter((f) => !isLintError(f)).length;
  const [variant, setVariant] = useState(() => defaultVariant(lab));
  const flags = lab.flags ?? [];
  const points = flags.reduce((a, f) => a + (f.points || 0), 0);
  const objectives = lab.objectives ?? [];
  const hints = lab.hints ?? [];
  const images = lab.images ?? [];

  return (
    <>
      <div className="sheet-b" id="sheet-body">
        {!lab.launchable && (
          <div className="banner warn" role="status">
            <Icon name="alert" />
            <div>
              <b>Not launchable yet.</b> <InlineMd text={lab.notLaunchableReason ?? "The API didn't say why."} />
            </div>
          </div>
        )}

        <section>
          <h3>Briefing</h3>
          {lab.briefing ? <Markdown source={lab.briefing} /> : <p className="muted">{lab.summary}</p>}
          {objectives.length > 0 && (
            <ol className="objectives">
              {objectives.map((o) => (
                <li key={o.id}>
                  {o.text}
                  {o.flag && (
                    <>
                      {" "}
                      <span className="faint obj-flag">
                        <Icon name="flag" size="sm" />
                        <span className="mono">{o.flag}</span>
                      </span>
                    </>
                  )}
                </li>
              ))}
            </ol>
          )}
        </section>

        <section>
          <h3>Services</h3>
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Service</th>
                  <th>Port</th>
                  <th>From your machine</th>
                </tr>
              </thead>
              <tbody>
                {(lab.services ?? []).map((s) => (
                  <tr key={s.name}>
                    <td>
                      <span className="mono">{s.name}</span>
                      {s.description && <div className="faint small-note">{s.description}</div>}
                    </td>
                    <td className="mono">
                      {s.protocol}:{s.port}
                    </td>
                    <td>{exposeLabel(s.expose)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <section>
          <h3>Resources, source and licence</h3>
          <dl className="kv">
            <dt>Limits</dt>
            <dd>{formatResources(lab.resources)}</dd>
            <dt>{images.length === 1 ? "Image" : "Images"}</dt>
            <dd>
              {images.length === 0 && <span className="faint">None listed</span>}
              {images.map((im) => (
                <div key={im.service} className="img-row">
                  <span className="mono">{im.ref}</span>
                  {im.digest ? (
                    <span className="mono faint digest">
                      {im.digest}
                    </span>
                  ) : (
                    <span className="not-built">not built on this host</span>
                  )}
                </div>
              ))}
            </dd>
            <dt>Source</dt>
            <dd>
              {lab.source?.type === "builtin" ? "Built-in" : lab.source?.type ?? "Unknown"},{" "}
              <span className="mono">{lab.source?.licence ?? "no licence recorded"}</span>
            </dd>
            <dt>Flags</dt>
            <dd>
              {flags.length === 0 ? (
                <span className="faint">None</span>
              ) : (
                <>
                  {flags.map((f, i) => (
                    <span key={f.id}>
                      {i > 0 && ", "}
                      <span className="mono">{f.id}</span> {f.points}
                    </span>
                  ))}{" "}
                  ({points} points)
                </>
              )}
            </dd>
            {(lab.cwe?.length || lab.owasp?.length) ? (
              <>
                <dt>Classification</dt>
                <dd className="row">
                  {(lab.cwe ?? []).map((c) => (
                    <span key={c} className="tag mono">
                      {c}
                    </span>
                  ))}
                  {(lab.owasp ?? []).map((o) => (
                    <span key={o} className="tag mono">
                      {o}
                    </span>
                  ))}
                </dd>
              </>
            ) : null}
            <dt>Benchmark</dt>
            <dd>{lab.benchmarkReady ? "Benchmark-ready (ground truth and decoys)" : "Not benchmark-ready"}</dd>
            {lab.ttl && (
              <>
                <dt>Time to live</dt>
                <dd>
                  {formatMinutes(lab.ttl.defaultMinutes)} by default, {formatMinutes(lab.ttl.maxMinutes)} at most
                  (with Extend)
                </dd>
              </>
            )}
            <dt>Linter</dt>
            <dd>
              {lintErrors} {lintErrors === 1 ? "error" : "errors"}, {lintWarnings}{" "}
              {lintWarnings === 1 ? "warning" : "warnings"}{" "}
              <span className="faint">(lab manifest and compose file; the merged config is linted again at launch)</span>
              {lintFindings.length > 0 && (
                <ul className="lint-list lab-lint">
                  {lintFindings.map((f, i) => (
                    <li key={`${f.rule}-${f.service ?? ""}-${i}`} className={isLintError(f) ? "is-error" : "is-warn"}>
                      <Icon name={isLintError(f) ? "x-circle" : "alert"} size="sm" />
                      <span className="mono lint-rule">{f.rule}</span>
                      <span>
                        {f.service && <span className="mono">{f.service}: </span>}
                        {f.message}
                        <span className="sr-only"> ({isLintError(f) ? "error" : "warning"})</span>
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </dd>
            {hints.length > 0 && (
              <>
                <dt>Hints</dt>
                <dd>
                  {hints.length} ({hints.map((h) => h.cost).join(", ")} points){" "}
                  <span className="faint">(revealing hints arrives in Phase 4)</span>
                </dd>
              </>
            )}
          </dl>
        </section>

        <section id="launch-options">
          <h3>Launch options</h3>
          <div className="opt-grid">
            <div className="field opt-full">
              <span className="label" id="lbl-variant">
                Variant
              </span>
              <div className="seg" role="group" aria-labelledby="lbl-variant">
                {variants.map((v) => (
                  <button
                    key={v.id}
                    type="button"
                    aria-pressed={variant === v.id}
                    onClick={() => setVariant(v.id)}
                  >
                    {v.control && <Icon name="shield" />}
                    {v.label || variantLabel(v.id)}
                  </button>
                ))}
              </div>
              <span className="help">
                {variants.find((v) => v.id === variant)?.control
                  ? "The patched control has the same services with the vulnerability fixed. Use it to check a scanner doesn't report what isn't there."
                  : "The vulnerable variant is the lab as briefed."}
              </span>
            </div>
          </div>
          <LaterNote>
            {lab.ttl
              ? `An instance lives for ${formatMinutes(lab.ttl.defaultMinutes)}; Extend in its workspace adds time, up to ${formatMinutes(lab.ttl.maxMinutes)}. `
              : ""}
            Attack box and access options arrive in later slices.
          </LaterNote>
        </section>
      </div>
      {!!error && (
        // Next to the Launch button, outside the scrolling body, so a refusal is always in view.
        <div className="sheet-err">
          <LaunchError error={error} onDismiss={clearError} />
        </div>
      )}
      <div className="sheet-f">
        <span className="muted sheet-sum">
          {variantLabel(variant, variants)}. {formatResources(lab.resources)}.
        </span>
        <span className="spacer" />
        <Dialog.Close asChild>
          <button className="btn" type="button">
            Cancel
          </button>
        </Dialog.Close>
        <button
          className="btn btn-primary"
          type="button"
          disabled={!lab.launchable || pending !== null}
          onClick={() => launch(lab.id, variant)}
        >
          <Icon name="play" />
          {pending ? "Launching…" : "Launch"}
        </button>
      </div>
    </>
  );
}

function closeSheet() {
  navigate(href.labs());
}

export function LabSheet({ id }: { id: string }) {
  const lab = useLab(id);
  const title = useRef<HTMLHeadingElement>(null);
  const d = lab.data;
  const notFound = lab.error instanceof ApiError && lab.error.status === 404;

  return (
    <Dialog.Root
      open
      onOpenChange={(open) => {
        if (!open) closeSheet();
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="scrim" />
        <Dialog.Content
          className="sheet"
          data-anim=""
          onOpenAutoFocus={(e) => {
            // Start at the title, so a screen reader reads the lab name first.
            e.preventDefault();
            title.current?.focus();
          }}
          onCloseAutoFocus={(e) => {
            // Return focus to the card that opened the sheet, once the catalogue has re-rendered.
            e.preventDefault();
            window.setTimeout(() => document.getElementById(`lab-link-${id}`)?.focus(), 0);
          }}
        >
          <div className="sheet-h">
            <div className="row">
              {d && <CategoryChip category={d.category} />}
              {d && <Difficulty level={d.difficulty} />}
              {d && (
                <span className="badge">
                  <Icon name="clock" />
                  {d.estMinutes} min
                </span>
              )}
              {d && <span className="tag mono">v{d.version}</span>}
              <span className="spacer" />
              <Dialog.Close asChild>
                <button className="btn btn-ghost btn-icon" type="button" aria-label="Close lab detail">
                  <Icon name="x" />
                </button>
              </Dialog.Close>
            </div>
            <Dialog.Title asChild>
              <h2 tabIndex={-1} ref={title} className="sheet-title">
                {d ? d.name : notFound ? "Lab not found" : "Loading…"}
              </h2>
            </Dialog.Title>
            <Dialog.Description className="muted">
              {d ? d.summary : notFound ? `There is no lab with the id ${id}.` : "Loading the lab's details."}
            </Dialog.Description>
            {d && (
              <div className="row">
                <span className="mono faint">{d.id}</span>
                {d.benchmarkReady && (
                  <span className="badge">
                    <Icon name="bench" />
                    Bench-ready
                  </span>
                )}
              </div>
            )}
          </div>
          {d ? (
            <SheetBody lab={d} />
          ) : (
            <div className="sheet-b">
              {notFound ? (
                <p className="muted">
                  Go back to the <a href={href.labs()}>catalogue</a> to pick a lab.
                </p>
              ) : lab.error ? (
                <ErrorBanner>
                  {errorMessage(lab.error)}{" "}
                  <button className="btn btn-sm" type="button" onClick={() => void lab.refetch()}>
                    Retry
                  </button>
                </ErrorBanner>
              ) : (
                <p className="muted">Loading lab…</p>
              )}
            </div>
          )}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
