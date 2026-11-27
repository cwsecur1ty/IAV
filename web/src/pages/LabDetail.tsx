// Lab detail side sheet (docs/wireframes/lab-detail.html), from GET /api/labs/{id}.
import { useEffect, useRef, useState, type KeyboardEvent as ReactKeyboardEvent } from "react";
import { api, ApiError, errorMessage } from "../api";
import { Icon } from "../components/Icon";
import { CategoryChip, Difficulty, ErrorBanner, LaterNote } from "../components/ui";
import { defaultVariant, formatResources, formatTtl, variantLabel } from "../format";
import { usePolling } from "../hooks";
import { useLaunch } from "../launch";
import { InlineMd, Markdown } from "../markdown";
import { href, navigate } from "../router";
import type { LabDetail } from "../types";

const FOCUSABLE =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

function exposeLabel(expose: string): string {
  if (expose === "proxy") return "Browser URL and 127.0.0.1 port";
  if (expose === "tcp") return "127.0.0.1 port";
  if (expose === "none") return "Not published (attack box only)";
  return expose;
}

function SheetBody({ lab }: { lab: LabDetail }) {
  const { launch, pending, error } = useLaunch();
  const variants = lab.variants ?? [];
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
                    <span className="mono faint digest" title={im.digest}>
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
                  {formatTtl(lab.ttl.default)} by default, {formatTtl(lab.ttl.max)} at most{" "}
                  <span className="faint">(enforced from slice 1B)</span>
                </dd>
              </>
            )}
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
          <LaterNote>Time to live, attack box and access options arrive in later slices.</LaterNote>
        </section>
        {error && <ErrorBanner error={<InlineMd text={error} />} />}
      </div>
      <div className="sheet-f">
        <span className="muted sheet-sum">
          {variantLabel(variant, variants)}. {formatResources(lab.resources)}.
        </span>
        <span className="spacer" />
        <button className="btn" type="button" data-close-sheet onClick={() => closeSheet(lab.id)}>
          Cancel
        </button>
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

function closeSheet(id: string) {
  navigate(href.labs());
  // Return focus to the card that opened the sheet, once the catalogue has re-rendered.
  window.setTimeout(() => document.getElementById(`lab-link-${id}`)?.focus(), 0);
}

export function LabSheet({ id }: { id: string }) {
  const lab = usePolling((signal) => api.lab(id, signal), () => null, [id]);
  const sheet = useRef<HTMLElement>(null);
  const title = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    title.current?.focus();
  }, [id, lab.data]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") closeSheet(id);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [id]);

  // Keep Tab inside the dialog (aria-modal).
  const onKeyDown = (e: ReactKeyboardEvent) => {
    if (e.key !== "Tab" || !sheet.current) return;
    const items = Array.from(sheet.current.querySelectorAll<HTMLElement>(FOCUSABLE)).filter(
      (el) => el.offsetParent !== null,
    );
    if (!items.length) return;
    const first = items[0]!;
    const last = items[items.length - 1]!;
    if (e.shiftKey && (document.activeElement === first || document.activeElement === title.current)) {
      last.focus();
      e.preventDefault();
    } else if (!e.shiftKey && document.activeElement === last) {
      first.focus();
      e.preventDefault();
    }
  };

  const d = lab.data;
  const notFound = lab.error instanceof ApiError && lab.error.status === 404;

  return (
    <>
      <div className="scrim" onClick={() => closeSheet(id)} />
      <aside
        className="sheet"
        role="dialog"
        aria-modal="true"
        aria-labelledby="sheet-title"
        data-anim=""
        ref={sheet}
        onKeyDown={onKeyDown}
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
            <button
              className="btn btn-ghost btn-icon"
              type="button"
              aria-label="Close lab detail"
              onClick={() => closeSheet(id)}
            >
              <Icon name="x" />
            </button>
          </div>
          <h2 id="sheet-title" tabIndex={-1} ref={title} className="sheet-title">
            {d ? d.name : notFound ? "Lab not found" : "Loading…"}
          </h2>
          {d && <p className="muted">{d.summary}</p>}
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
                There is no lab with the id <span className="mono">{id}</span>.
              </p>
            ) : lab.error ? (
              <ErrorBanner>
                {errorMessage(lab.error)}{" "}
                <button className="btn btn-sm" type="button" onClick={lab.refresh}>
                  Retry
                </button>
              </ErrorBanner>
            ) : (
              <p className="muted">Loading lab…</p>
            )}
          </div>
        )}
      </aside>
    </>
  );
}
