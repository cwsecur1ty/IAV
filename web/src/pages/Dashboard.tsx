// Dashboard (docs/wireframes/dashboard.html): running instances, system strip, quick launch.
import { useEffect } from "react";
import { api, errorMessage } from "../api";
import { Icon } from "../components/Icon";
import { portCount, Shell } from "../components/Shell";
import { CategoryChip, ErrorBanner, LaterNote, StatusLabel } from "../components/ui";
import { ago, defaultVariant, isLoopback, safeHttpUrl, stripScheme, variantLabel } from "../format";
import { usePolling, useTitle } from "../hooks";
import { useLaunch } from "../launch";
import { InlineMd } from "../markdown";
import { href } from "../router";
import { useSession } from "../session";
import type { Instance, LabSummary, SystemInfo } from "../types";

const ACTIVE = new Set(["starting", "running", "stopping"]);

function SystemStrip({ system, error }: { system: SystemInfo | undefined; error: unknown }) {
  if (!system) {
    return error ? (
      <ErrorBanner error={`System status unavailable: ${errorMessage(error)}`} />
    ) : (
      <p className="muted">Loading system status…</p>
    );
  }
  const loopback = isLoopback(system.bind);
  const ports = portCount(system.portRange);
  return (
    <section className="alerts" aria-label="System status">
      {system.docker?.reachable ? (
        <div className="alert-row ok">
          <i>
            <Icon name="check-circle" />
          </i>
          <span>
            <b>Docker reachable</b> through the socket proxy
            {system.docker.serverVersion ? (
              <>
                {" "}
                (Engine <span className="mono">{system.docker.serverVersion}</span>)
              </>
            ) : null}
          </span>
        </div>
      ) : (
        <div className="alert-row danger">
          <i>
            <Icon name="x-circle" />
          </i>
          <span>
            <b>Docker not reachable.</b> Launches will fail until Docker Desktop is running.
          </span>
        </div>
      )}
      {loopback ? (
        <div className="alert-row ok">
          <i>
            <Icon name="lock" />
          </i>
          <span>
            <b>Not exposed.</b> Control plane and labs bound to <span className="mono">{system.bind}</span>
          </span>
        </div>
      ) : (
        <div className="alert-row danger">
          <i>
            <Icon name="unlock" />
          </i>
          <span>
            <b>Exposed.</b> Bound to <span className="mono">{system.bind}</span>, reachable from your network
          </span>
        </div>
      )}
      <div className={`alert-row${ports && system.portsInUse >= ports ? " warn" : " ok"}`}>
        <i>
          <Icon name="network" />
        </i>
        <span>
          <b>
            {system.portsInUse} of {ports} lab ports
          </b>{" "}
          in use (<span className="mono">{system.portRange?.[0]}–{system.portRange?.[1]}</span>)
        </span>
      </div>
    </section>
  );
}

function AccessCell({ inst }: { inst: Instance }) {
  const access = inst.access ?? [];
  if (!access.length) return <span className="faint">{inst.status === "starting" ? "after start" : "—"}</span>;
  return (
    <>
      {access.map((a) => (
        <div key={a.service} className="mono access-cell">
          {a.browserUrl && safeHttpUrl(a.browserUrl) ? stripScheme(a.browserUrl) : null}
          {a.browserUrl && a.tcp ? <br /> : null}
          {a.tcp}
          {!a.browserUrl && !a.tcp ? <span className="faint">{a.service}: attack box only</span> : null}
        </div>
      ))}
    </>
  );
}

function RunningTable({ instances }: { instances: Instance[] }) {
  if (!instances.length) {
    return (
      <div className="panel-b empty">
        <Icon name="instances" size="lg" />
        <div>
          <b>Nothing running.</b>
          <p className="muted">
            Launch a lab from the <a href={href.labs()}>catalogue</a> or the list on the right.
          </p>
        </div>
      </div>
    );
  }
  return (
    <div className="panel-b flush table-wrap">
      <table className="table">
        <thead>
          <tr>
            <th>Status</th>
            <th>Lab</th>
            <th className="hide-narrow">Variant</th>
            <th>Access</th>
            <th>
              <span className="sr-only">Actions</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {instances.map((i) => (
            <tr key={i.id}>
              <td>
                <StatusLabel status={i.status} />
              </td>
              <td>
                <a href={href.instance(i.id)}>{i.labName || i.lab}</a>
                <div className="mono faint small-id">{i.id}</div>
              </td>
              <td className="hide-narrow">{variantLabel(i.variant)}</td>
              <td className="access-col">
                <AccessCell inst={i} />
              </td>
              <td>
                <div className="td-actions">
                  <a className="btn btn-sm" href={href.instance(i.id)}>
                    Open
                  </a>
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function RecentList({ instances }: { instances: Instance[] }) {
  if (!instances.length) return null;
  return (
    <section className="panel" aria-labelledby="recent-h">
      <div className="panel-h">
        <h2 id="recent-h">Recently finished</h2>
        <span className="aside">last {instances.length}</span>
      </div>
      <ul className="recent-list">
        {instances.map((i) => (
          <li key={i.id}>
            <StatusLabel status={i.status} />
            <a href={href.instance(i.id)}>{i.labName || i.lab}</a>
            <span className="mono faint">{i.id}</span>
            <span className="faint">{ago(i.stoppedAt ?? i.createdAt)}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

function QuickLaunch({ labs, error }: { labs: LabSummary[] | undefined; error: unknown }) {
  const { launch, pending, error: launchError } = useLaunch();
  const ready = (labs ?? []).filter((l) => l.launchable);
  const notReady = (labs ?? []).filter((l) => !l.launchable);
  return (
    <section className="panel" aria-labelledby="ql-h">
      <div className="panel-h">
        <h2 id="ql-h">Quick launch</h2>
        <span className="aside">
          <a href={href.labs()}>Catalogue</a>
        </span>
      </div>
      {launchError && (
        <div className="panel-b">
          <ErrorBanner error={<InlineMd text={launchError} />} />
        </div>
      )}
      {!labs && !error && <p className="panel-b muted">Loading labs…</p>}
      {!!error && !labs && (
        <div className="panel-b">
          <ErrorBanner error={`Labs unavailable: ${errorMessage(error)}`} />
        </div>
      )}
      {labs && !ready.length && (
        <div className="panel-b stack">
          <p className="muted">No lab is ready to launch yet.</p>
          {notReady[0]?.notLaunchableReason && (
            <p className="lc-reason">
              <Icon name="alert" size="sm" />
              <span>
                <b>{notReady[0].name}:</b> <InlineMd text={notReady[0].notLaunchableReason} />
              </span>
            </p>
          )}
        </div>
      )}
      {ready.length > 0 && (
        <ul className="lab-list">
          {ready.map((l) => (
            <li key={l.id}>
              <CategoryChip category={l.category} />
              <a href={href.lab(l.id)}>{l.name}</a>
              <span className="badge">
                <Icon name="clock" />
                {l.estMinutes} min · {variantLabel(defaultVariant(l), l.variants)}
              </span>
              <button
                className="btn btn-sm btn-launch"
                type="button"
                disabled={pending !== null}
                onClick={() => launch(l.id, defaultVariant(l))}
                aria-label={`Launch ${l.name}`}
              >
                <Icon name="play" />
                {pending === l.id ? "Launching…" : "Launch"}
              </button>
            </li>
          ))}
        </ul>
      )}
      {labs && notReady.length > 0 && ready.length > 0 && (
        <p className="panel-b faint small-note">
          {notReady.length} more {notReady.length === 1 ? "lab isn't" : "labs aren't"} ready to launch; the catalogue
          says why.
        </p>
      )}
    </section>
  );
}

function SystemPanel({ system }: { system: SystemInfo | undefined }) {
  if (!system) return null;
  return (
    <section className="panel" aria-labelledby="sys-h">
      <div className="panel-h">
        <h2 id="sys-h">This host</h2>
        <span className="aside mono">v{system.version}</span>
      </div>
      <div className="panel-b">
        <dl className="kv">
          <dt>Control plane</dt>
          <dd className="mono">
            {system.bind}:{system.uiPort}
          </dd>
          <dt>Lab browser URLs</dt>
          <dd className="mono">
            *.{system.labDomain}
            {system.labsHttpPort !== 80 ? `:${system.labsHttpPort}` : ""}
          </dd>
          <dt>Lab tool ports</dt>
          <dd className="mono">
            {system.bind}:{system.portRange?.[0]}–{system.portRange?.[1]}
          </dd>
          <dt>Instance subnets</dt>
          <dd className="mono">{system.subnetPool}</dd>
          <dt>Active instances</dt>
          <dd>{system.instances?.active ?? 0}</dd>
        </dl>
      </div>
    </section>
  );
}

export function DashboardPage() {
  useTitle("Dashboard");
  const { system, systemError, refreshSystem } = useSession();
  const inst = usePolling(
    (signal) => api.instances(signal),
    (data) => ((data ?? []).some((i) => i.status === "starting" || i.status === "stopping") ? 2000 : 5000),
    [],
  );
  const labs = usePolling((signal) => api.labs(signal), (_d, err) => (err ? 10_000 : null), []);

  const all = inst.data ?? [];
  const active = all.filter((i) => ACTIVE.has(i.status));
  const finished = all.filter((i) => !ACTIVE.has(i.status)).slice(0, 5);
  const running = active.filter((i) => i.status === "running").length;
  const activeKey = active.map((i) => `${i.id}:${i.status}`).join(",");
  // Refresh the system strip (ports, active count) when the active instances or their states change.
  const loaded = inst.data !== undefined;
  useEffect(() => {
    if (loaded) refreshSystem();
  }, [loaded, activeKey, refreshSystem]);

  const summary = !inst.data
    ? "Loading instances…"
    : active.length === 0
      ? "Nothing is running."
      : `${running} running${active.length > running ? `, ${active.length - running} changing state` : ""}.`;

  return (
    <Shell active="dashboard" crumbs={[{ label: "Dashboard" }]}>
      <div className="page-head">
        <div>
          <h1>Dashboard</h1>
          <p>{summary}</p>
        </div>
        <div className="actions">
          <a className="btn" href={href.labs()}>
            <Icon name="catalogue" />
            Browse catalogue
          </a>
        </div>
      </div>

      <SystemStrip system={system} error={systemError} />
      {!!inst.error && (
        <ErrorBanner>
          Instances unavailable: {errorMessage(inst.error)}{" "}
          <button
            className="btn btn-sm"
            type="button"
            onClick={() => {
              inst.refresh();
              refreshSystem();
            }}
          >
            Retry
          </button>
        </ErrorBanner>
      )}

      <div className="dash-grid">
        <div className="stack gap-16">
          <section className="panel" aria-labelledby="run-h">
            <div className="panel-h">
              <h2 id="run-h">Running now</h2>
            </div>
            {inst.data ? <RunningTable instances={active} /> : <p className="panel-b muted">Loading…</p>}
          </section>
          <LaterNote>Time left, Extend and the orphan check arrive in slice 1B.</LaterNote>
          <RecentList instances={finished} />
        </div>
        <div className="stack gap-16">
          <QuickLaunch labs={labs.data} error={labs.error} />
          <SystemPanel system={system} />
        </div>
      </div>
    </Shell>
  );
}
