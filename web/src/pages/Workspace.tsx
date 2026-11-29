// Instance workspace (docs/wireframes/workspace.html) for a running instance: header with the TTL ring,
// Extend, Reset and Stop; the mission panel (briefing, objectives, flags without values); per-service health;
// and the Access tab (ux.md "Copy and access"). Tabs are Radix Tabs; later tabs are shown disabled.
import * as Tabs from "@radix-ui/react-tabs";
import { useState } from "react";
import { errorMessage } from "../api";
import { Icon, type IconName } from "../components/Icon";
import { ExtendControl, ResetControl, StopControl } from "../components/InstanceActions";
import { InstanceHeader } from "../components/InstanceHeader";
import { CopyButton, ErrorBanner, HealthLabel, isBadHealth, LaterNote, Tip } from "../components/ui";
import { isLoopback, safeHttpUrl } from "../format";
import { InlineMd, Markdown } from "../markdown";
import { useSession } from "../session";
import type { AccessEntry, Instance, InstanceFlag, LabDetail } from "../types";

function MissionPanel({
  inst,
  lab,
  collapsed,
  onToggle,
}: {
  inst: Instance;
  lab: LabDetail | null;
  collapsed: boolean;
  onToggle: () => void;
}) {
  // The instance lists its flags with where to find them (1B); fall back to the lab's ids and points.
  const instFlags = Array.isArray(inst.flags) ? inst.flags : [];
  const flags: InstanceFlag[] = instFlags.length
    ? instFlags
    : (lab?.flags ?? []).map((f) => ({ id: f.id, points: f.points, location: "" }));
  const points = flags.reduce((a, f) => a + (f.points || 0), 0);
  const objectives = lab?.objectives ?? [];
  const hints = lab?.hints ?? [];
  return (
    <aside className="ws-panel" aria-label="Mission">
      <div className="ws-panel-h">
        <h2>Mission</h2>
        {flags.length > 0 && <span className="faint ws-score">{points} pts available</span>}
        <Tip content={collapsed ? "Expand mission panel" : "Collapse mission panel"}>
          <button
            className="btn btn-ghost btn-icon btn-sm"
            type="button"
            aria-expanded={!collapsed}
            aria-controls="ws-panel-body"
            aria-label={collapsed ? "Expand mission panel" : "Collapse mission panel"}
            onClick={onToggle}
          >
            <Icon name="sidebar" />
          </button>
        </Tip>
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
                        {f.location && <span className="faint">{f.location}</span>}
                      </div>
                      <span className="pts">{f.points} pts</span>
                    </li>
                  ))}
                </ul>
              )}
              <LaterNote>
                Each flag is unique to this instance. Submitting flags and scoring arrive in Phase 4; until then IAV
                doesn't ask for or show flag values.
              </LaterNote>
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

function ServiceAccess({ a, health }: { a: AccessEntry; health: string | undefined }) {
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
        {health && (
          <span className="svc-health">
            <HealthLabel state={health} />
          </span>
        )}
      </header>
      {browser || a.tcp ? (
        <dl className="addrs">
          {browser && (
            <>
              <dt>In your browser</dt>
              <dd>
                <code>{a.browserUrl}</code>
                <CopyButton text={a.browserUrl ?? ""} what={`browser URL for ${a.service}`} />
                <Tip content="Opens in a new tab">
                  <a className="btn btn-sm" href={browser} target="_blank" rel="noopener noreferrer">
                    <Icon name="external" />
                    Open
                    <span className="sr-only"> (opens in a new tab)</span>
                  </a>
                </Tip>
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

const LATER_TABS: { id: string; label: string; icon: IconName; when: string }[] = [
  { id: "terminal", label: "Terminal", icon: "terminal", when: "Phase 3" },
  { id: "topology", label: "Topology", icon: "network", when: "Phase 3" },
  { id: "logs", label: "Logs", icon: "log", when: "Phase 3" },
  { id: "traffic", label: "Traffic", icon: "layers", when: "Phase 5" },
];

/** Every container's health (Instance.health), including the access sidecar. */
function HealthStrip({ inst }: { inst: Instance }) {
  const entries = Object.entries(inst.health ?? {}).map(([svc, state]) => [svc, String(state)] as const);
  if (!entries.length) return null;
  const bad = entries.filter(([, v]) => isBadHealth(v));
  return (
    <section className="health" aria-labelledby="health-h">
      <h3 id="health-h" className="health-h">
        Containers
      </h3>
      <ul className="health-list">
        {entries.map(([svc, state]) => (
          <li key={svc}>
            <span className="mono">{svc}</span>
            <HealthLabel state={state} />
          </li>
        ))}
      </ul>
      {bad.length > 0 && (
        <div className="banner warn" role="status">
          <Icon name="alert" />
          <div>
            <b>
              {bad.map(([svc]) => svc).join(", ")} {bad.length === 1 ? "is" : "are"}{" "}
              {bad.every(([, v]) => v === "exited") ? "not running" : "unhealthy"}.
            </b>{" "}
            The instance stays up until you reset it, stop it, or it expires. <b>Reset</b> starts its containers again
            with the same addresses.
          </div>
        </div>
      )}
    </section>
  );
}

export function Workspace({
  inst,
  lab,
  pollError,
  justReset,
}: {
  inst: Instance;
  lab: LabDetail | null;
  pollError: unknown;
  justReset: boolean;
}) {
  const { system } = useSession();
  const [collapsed, setCollapsed] = useState(false);
  const [tab, setTab] = useState("access");
  const access = inst.access ?? [];
  const bind = system?.bind ?? "127.0.0.1";
  const loopback = isLoopback(bind);
  const health: Record<string, string> = inst.health ?? {};

  return (
    <>
      <InstanceHeader
        inst={inst}
        lab={lab}
        actions={
          <>
            <ExtendControl inst={inst} />
            <ResetControl inst={inst} />
            <StopControl inst={inst} />
          </>
        }
      />
      {!!pollError && (
        <div className="ws-banner">
          <ErrorBanner error={`Lost contact with the API: ${errorMessage(pollError)}. Retrying…`} />
        </div>
      )}
      {justReset && (
        <div className="ws-banner">
          <div className="banner info" role="status">
            <Icon name="check-circle" />
            <div>
              <b>Reset complete.</b> Fresh containers, with the same addresses, ports and flags.
            </div>
          </div>
        </div>
      )}
      <div className={collapsed ? "ws is-collapsed" : "ws"} id="ws">
        <MissionPanel inst={inst} lab={lab} collapsed={collapsed} onToggle={() => setCollapsed((c) => !c)} />

        <Tabs.Root className="ws-tabs panel" value={tab} onValueChange={setTab}>
          <Tabs.List className="tabs" aria-label="Instance tools">
            <Tabs.Trigger value="access">
              <Icon name="external" />
              Access
            </Tabs.Trigger>
            {LATER_TABS.map((t) => (
              <Tabs.Trigger key={t.id} value={t.id} disabled aria-label={`${t.label}, arrives in ${t.when}`}>
                <Icon name={t.icon} />
                {t.label}
                <span className="later">{t.when}</span>
              </Tabs.Trigger>
            ))}
          </Tabs.List>

          <Tabs.Content value="access" className="tabpanel">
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
            <HealthStrip inst={inst} />
            {access.length === 0 ? (
              <p className="muted">This instance publishes nothing to your machine.</p>
            ) : (
              access.map((a) => <ServiceAccess key={a.service} a={a} health={health[a.service]} />)
            )}
            {inst.error && (
              <p className="muted small-note">
                <b>Note from the API:</b> <InlineMd text={inst.error} />
              </p>
            )}
          </Tabs.Content>
        </Tabs.Root>
      </div>
    </>
  );
}
