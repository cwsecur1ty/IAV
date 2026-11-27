// Instance workspace (docs/wireframes/workspace.html) for a running instance: header with Stop, the
// mission panel (briefing, objectives, flags from the lab), and the Access tab (ux.md "Copy and access").
import { useEffect, useRef, useState } from "react";
import { api, errorMessage } from "../api";
import { Icon, type IconName } from "../components/Icon";
import { CopyButton, ErrorBanner, LaterNote } from "../components/ui";
import { isLoopback, safeHttpUrl } from "../format";
import { InlineMd, Markdown } from "../markdown";
import { useSession } from "../session";
import type { AccessEntry, Instance, LabDetail } from "../types";
import { InstanceHeader } from "../components/InstanceHeader";

function StopControl({ inst, onStopped }: { inst: Instance; onStopped: (i: Instance) => void }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const wrap = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const keep = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    keep.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpen(false);
        trigger.current?.focus();
      }
    };
    const onDown = (e: MouseEvent) => {
      if (wrap.current && !wrap.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("mousedown", onDown);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("mousedown", onDown);
    };
  }, [open]);

  async function confirmStop() {
    setBusy(true);
    setError(null);
    try {
      const next = await api.stop(inst.id);
      setOpen(false);
      onStopped(next);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="pop-anchor" ref={wrap}>
      <button
        ref={trigger}
        className="btn btn-danger"
        type="button"
        aria-expanded={open}
        aria-controls="c-stop"
        aria-label="Stop"
        onClick={() => setOpen((o) => !o)}
      >
        <Icon name="stop" />
        <span className="hide-narrow">Stop</span>
      </button>
      {open && (
        <div className="confirm" id="c-stop" role="dialog" aria-labelledby="c-stop-h" aria-describedby="c-stop-d">
          <b id="c-stop-h">Stop and remove {inst.id}?</b>
          <p className="muted" id="c-stop-d">
            Its containers, network and volumes are deleted, and its addresses stop working. You can launch the lab
            again at any time.
          </p>
          {error && (
            <p className="err" role="alert">
              {error}
            </p>
          )}
          <div className="row">
            <button ref={keep} className="btn" type="button" onClick={() => setOpen(false)} disabled={busy}>
              Keep running
            </button>
            <button className="btn btn-danger-solid" type="button" onClick={confirmStop} disabled={busy}>
              {busy ? "Stopping…" : "Stop instance"}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

function MissionPanel({
  lab,
  collapsed,
  onToggle,
}: {
  lab: LabDetail | null;
  collapsed: boolean;
  onToggle: () => void;
}) {
  const flags = lab?.flags ?? [];
  const points = flags.reduce((a, f) => a + (f.points || 0), 0);
  const objectives = lab?.objectives ?? [];
  const hints = lab?.hints ?? [];
  return (
    <aside className="ws-panel" aria-label="Mission">
      <div className="ws-panel-h">
        <h2>Mission</h2>
        {flags.length > 0 && <span className="faint ws-score">{points} pts available</span>}
        <button
          className="btn btn-ghost btn-icon btn-sm"
          type="button"
          aria-expanded={!collapsed}
          aria-controls="ws-panel-body"
          title={collapsed ? "Expand mission panel" : "Collapse mission panel"}
          onClick={onToggle}
        >
          <Icon name="sidebar" />
          <span className="sr-only">{collapsed ? "Expand mission panel" : "Collapse mission panel"}</span>
        </button>
      </div>
      <div className="ws-collapsed-strip" aria-hidden="true">
        <Icon name="info" />
        <Icon name="flag" />
        <span className="mono">{flags.length}</span>
      </div>
      <div className="ws-panel-b" id="ws-panel-body">
        {!lab ? (
          <section>
            <p className="muted">Loading the briefing…</p>
          </section>
        ) : (
          <>
            <section>
              <h3>Briefing</h3>
              {lab.briefing ? <Markdown source={lab.briefing} /> : <p>{lab.summary}</p>}
            </section>
            {objectives.length > 0 && (
              <section>
                <h3>Objectives</h3>
                <ul className="obj-list">
                  {objectives.map((o) => (
                    <li key={o.id}>
                      <Icon name="minus-circle" size="sm" />
                      <span>{o.text}</span>
                    </li>
                  ))}
                </ul>
              </section>
            )}
            <section aria-labelledby="flags-h">
              <div className="row">
                <h3 id="flags-h">Flags</h3>
                <span className="spacer" />
                <span className="faint xs">{flags.length} to find</span>
              </div>
              {flags.length === 0 ? (
                <p className="muted">This lab has no flags.</p>
              ) : (
                <ul className="flags">
                  {flags.map((f) => (
                    <li key={f.id}>
                      <i>
                        <Icon name="minus-circle" />
                      </i>
                      <div>
                        <b className="mono">{f.id}</b>
                      </div>
                      <span className="pts">{f.points} pts</span>
                    </li>
                  ))}
                </ul>
              )}
              <LaterNote>Flag submission and scoring arrive in Phase 4.</LaterNote>
            </section>
            {hints.length > 0 && (
              <section>
                <h3>Hints</h3>
                <LaterNote>
                  {hints.length} {hints.length === 1 ? "hint" : "hints"} ({hints.map((h) => h.cost).join(", ")} points).
                  Revealing hints arrives in Phase 4.
                </LaterNote>
              </section>
            )}
          </>
        )}
      </div>
    </aside>
  );
}

function svcIcon(a: AccessEntry): IconName {
  return a.protocol === "http" || a.protocol === "https" ? "web" : "service";
}

function hostPort(a: AccessEntry): { host: string; port: string } | null {
  if (a.tcp) {
    const i = a.tcp.lastIndexOf(":");
    if (i > 0) return { host: a.tcp.slice(0, i), port: a.tcp.slice(i + 1) };
  }
  if (a.hostPort) return { host: "127.0.0.1", port: String(a.hostPort) };
  return null;
}

function Cmd({ text, what }: { text: string; what: string }) {
  return (
    <div className="cmd">
      <span className="pfx" aria-hidden="true">
        $
      </span>
      <code>{text}</code>
      <CopyButton text={text} iconOnly what={what} />
    </div>
  );
}

function ServiceAccess({ a }: { a: AccessEntry }) {
  const browser = safeHttpUrl(a.browserUrl);
  const hp = hostPort(a);
  const isHttp = a.protocol === "http" || a.protocol === "https";
  const tool = safeHttpUrl(a.toolUrl);
  const cmds: string[] = [];
  if (isHttp && tool) cmds.push(`curl -i ${tool}`);
  else if (hp) cmds.push(`nc ${hp.host} ${hp.port}`);
  const exposeTag =
    a.expose === "proxy" ? "browser URL and 127.0.0.1 port" : a.expose === "tcp" ? "127.0.0.1 port" : a.expose === "none" ? "not published" : a.expose;

  return (
    <article className="svc">
      <header className="svc-h">
        <span className="svc-name">
          <Icon name={svcIcon(a)} />
          {a.service}
        </span>
        <span className="tag">{a.protocol.toUpperCase()}</span>
        <span className="tag">{exposeTag}</span>
      </header>
      {browser || a.tcp ? (
        <dl className="addrs">
          {browser && (
            <>
              <dt>In your browser</dt>
              <dd>
                <code>{a.browserUrl}</code>
                <CopyButton text={a.browserUrl ?? ""} what={`browser URL for ${a.service}`} />
                <a
                  className="btn btn-sm"
                  href={browser}
                  target="_blank"
                  rel="noopener noreferrer"
                  title="Opens in a new tab"
                >
                  <Icon name="external" />
                  Open
                </a>
              </dd>
            </>
          )}
          {a.tcp && (
            <>
              <dt>For tools</dt>
              <dd>
                <code>{a.tcp}</code>
                <CopyButton text={a.tcp} what={`tool address for ${a.service}`} />
              </dd>
            </>
          )}
        </dl>
      ) : (
        <p className="muted small-note">Not published to your machine.</p>
      )}
      {browser && hp && (
        <p className="addr-hint">
          <Icon name="info" size="sm" />
          <span>
            The subdomain is for browsers. Command-line tools on Windows can't resolve{" "}
            <span className="mono">*.localhost</span>, so use <span className="mono">{a.tcp}</span> with curl, sqlmap,
            ffuf or Python.
          </span>
        </p>
      )}
      {(cmds.length > 0 || a.inNetwork) && (
        <dl className="cmds">
          {cmds.length > 0 && (
            <>
              <dt>From your machine</dt>
              <dd>
                {cmds.map((c) => (
                  <Cmd key={c} text={c} what={`command for ${a.service}`} />
                ))}
              </dd>
            </>
          )}
          {a.inNetwork && (
            <>
              <dt>In-network address</dt>
              <dd>
                <div className="cmd">
                  <code>{a.inNetwork}</code>
                  <CopyButton text={a.inNetwork} iconOnly what={`in-network address for ${a.service}`} />
                </div>
                <span className="faint">
                  For containers on this instance's network. The attack box that uses it arrives in Phase 3.
                </span>
              </dd>
            </>
          )}
        </dl>
      )}
    </article>
  );
}

const LATER_TABS: { label: string; icon: IconName; when: string }[] = [
  { label: "Terminal", icon: "terminal", when: "Phase 3" },
  { label: "Topology", icon: "network", when: "Phase 3" },
  { label: "Logs", icon: "log", when: "Phase 3" },
  { label: "Traffic", icon: "layers", when: "Phase 5" },
];

export function Workspace({
  inst,
  lab,
  onChange,
  pollError,
}: {
  inst: Instance;
  lab: LabDetail | null;
  onChange: (i: Instance) => void;
  pollError: unknown;
}) {
  const { system } = useSession();
  const [collapsed, setCollapsed] = useState(false);
  const access = inst.access ?? [];
  const bind = system?.bind ?? "127.0.0.1";
  const loopback = isLoopback(bind);

  return (
    <>
      <InstanceHeader
        inst={inst}
        lab={lab}
        actions={
          <>
            <button className="btn" type="button" disabled title="Reset arrives in slice 1B" aria-label="Reset (arrives in slice 1B)">
              <Icon name="reset" />
              <span className="hide-narrow">Reset</span>
            </button>
            <StopControl inst={inst} onStopped={onChange} />
          </>
        }
      />
      {!!pollError && (
        <div className="ws-banner">
          <ErrorBanner error={`Lost contact with the API: ${errorMessage(pollError)}. Retrying…`} />
        </div>
      )}
      <div className={collapsed ? "ws is-collapsed" : "ws"} id="ws">
        <MissionPanel lab={lab} collapsed={collapsed} onToggle={() => setCollapsed((c) => !c)} />

        <section className="ws-tabs panel" aria-label="Instance tools">
          <div className="tabs" role="tablist" aria-label="Instance tools">
            <button role="tab" id="tab-access" aria-controls="p-access" aria-selected="true" type="button">
              <Icon name="external" />
              Access
            </button>
            {LATER_TABS.map((t) => (
              <button
                key={t.label}
                role="tab"
                type="button"
                aria-selected="false"
                aria-disabled="true"
                tabIndex={-1}
                title={`${t.label} arrives in ${t.when}`}
              >
                <Icon name={t.icon} />
                {t.label}
                <span className="later">{t.when}</span>
              </button>
            ))}
          </div>

          <div role="tabpanel" id="p-access" aria-labelledby="tab-access" className="tabpanel">
            <p className="muted access-note">
              <Icon name="lock" />
              {loopback ? (
                <span>
                  Everything below is bound to <span className="mono">{bind}</span> and reaches only this instance.
                  Point scanners at these addresses and nowhere else.
                </span>
              ) : (
                <span>
                  IAV is bound to <span className="mono">{bind}</span>, so these addresses may be reachable from your
                  network. Point scanners at these addresses and nowhere else.
                </span>
              )}
            </p>
            {access.length === 0 ? (
              <p className="muted">This instance publishes nothing to your machine.</p>
            ) : (
              access.map((a) => <ServiceAccess key={a.service} a={a} />)
            )}
            {inst.error && (
              <p className="muted small-note">
                <b>Note from the API:</b> <InlineMd text={inst.error} />
              </p>
            )}
          </div>
        </section>
      </div>
    </>
  );
}
