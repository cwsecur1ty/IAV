// Dashboard (docs/wireframes/dashboard.html): alerts (Docker, exposure, review), capacity, running
// instances with time left, recently finished, quick launch.
import { errorMessage } from "../api";
import { Icon, type IconName } from "../components/Icon";
import { ExtendControl, TimeLeft, useWarnMinutes } from "../components/InstanceActions";
import { LaunchError } from "../components/LaunchError";
import { pct, portCount, Shell } from "../components/Shell";
import { CategoryChip, cssVar, ErrorBanner, StatusLabel } from "../components/ui";
import {
  ago,
  defaultVariant,
  formatMiB,
  formatMinutes,
  isExpiring,
  isLoopback,
  safeHttpUrl,
  stopReasonLabel,
  stripScheme,
  variantLabel,
} from "../format";
import { useNow, useTitle } from "../hooks";
import { InlineMd } from "../markdown";
import { TRANSITIONAL, useInstances, useLabs, useLaunch, useReconcile } from "../queries";
import { href } from "../router";
import { useSession } from "../session";
import type { Instance, LabSummary, ReconcileReport, SystemInfo } from "../types";

const ACTIVE = new Set(["starting", "running", "resetting", "stopping"]);

function Alerts({
  system,
  error,
  reconcile,
}: {
  system: SystemInfo | undefined;
  error: unknown;
  reconcile: ReconcileReport | undefined;
}) {
  if (!system) {
    return error ? (
      <ErrorBanner error={`System status unavailable: ${errorMessage(error)}`} />
    ) : (
      <p className="muted">Loading system status…</p>
    );
  }
  const loopback = isLoopback(system.bind);
  const items = reconcile?.items ?? [];
  return (
    <section className="alerts" aria-label="Alerts">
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
      {!reconcile ? (
        <div className="alert-row">
          <i>
            <Icon name="instances" />
          </i>
          <span className="muted">Checking containers against instances…</span>
        </div>
      ) : items.length === 0 ? (
        <div className="alert-row ok">
          <i>
            <Icon name="check-circle" />
          </i>
          <span>
            <b>Nothing to review.</b> Every container is explained by IAV
          </span>
        </div>
      ) : (
        <div className="alert-row warn">
          <i>
            <Icon name="alert" />
          </i>
          <span>
            <b>
              {items.length} {items.length === 1 ? "item" : "items"} to review:
            </b>{" "}
            containers or instances that don't match. IAV deletes nothing.
          </span>
          <a className="btn btn-sm" href={href.instances()}>
            Review
          </a>
        </div>
      )}
    </section>
  );
}

function Meter({
  icon,
  label,
  value,
  of,
  bar,
  barClass,
  foot,
}: {
  icon: IconName;
  label: string;
  value: string;
  of?: string;
  bar?: number;
  barClass?: string;
  foot: string;
}) {
  return (
    <div className="meter">
      <div className="top">
        <Icon name={icon} />
        <span className="label">{label}</span>
        <span className="val">
          {value}
          {of && <small>{of}</small>}
        </span>
      </div>
      {bar !== undefined ? (
        <div className={`bar ${barClass ?? "ok"}`} role="presentation">
          <span style={cssVar("--v", `${bar}%`)} />
        </div>
      ) : (
        <div className="bar bar-none" aria-hidden="true" />
      )}
      <div className="foot">{foot}</div>
    </div>
  );
}

function subnetCount(pool: string | null | undefined): number | null {
  const m = /\/(\d{1,2})$/.exec(pool ?? "");
  if (!m) return null;
  const prefix = Number(m[1]);
  return prefix <= 24 ? 2 ** (24 - prefix) : null;
}

/** What the capacity guard checks before every launch (system.capacity). */
function CapacityPanel({ system }: { system: SystemInfo | undefined }) {
  const cap = system?.capacity;
  if (!system || !cap) return null;
  const max = cap.maxInstances;
  const active = cap.activeInstances;
  const instFull = max > 0 && active >= max;
  const subnets = subnetCount(system.subnetPool);
  const ports = portCount(system.portRange);
  const usedPorts = Math.max(0, ports - cap.freePorts);
  const usedSubnets = subnets !== null ? Math.max(0, subnets - cap.freeSubnets) : null;
  const memLow = cap.memAvailableMiB <= cap.memHeadroomMiB;
  return (
    <section className="panel cap" aria-labelledby="cap-h">
      <h2 id="cap-h" className="sr-only">
        Launch capacity
      </h2>
      <Meter
        icon="instances"
        label="Instances"
        value={String(active)}
        of={`of ${max}`}
        bar={pct(active, max)}
        barClass={instFull ? "warn" : "accent"}
        foot={instFull ? "At the limit: stop one to launch another" : `${max - active} more can start`}
      />
      <Meter
        icon="memory"
        label="Memory"
        value={formatMiB(cap.memAvailableMiB)}
        of="free"
        foot={
          memLow
            ? `Below the ${formatMiB(cap.memHeadroomMiB)} launch headroom: launches are refused`
            : `Engine memory; ${formatMiB(cap.memHeadroomMiB)} kept free as launch headroom`
        }
      />
      <Meter
        icon="network"
        label="Subnets"
        value={String(cap.freeSubnets)}
        of={subnets !== null ? `of ${subnets} free` : "free"}
        bar={usedSubnets !== null && subnets ? pct(usedSubnets, subnets) : undefined}
        barClass={cap.freeSubnets < 1 ? "warn" : "ok"}
        foot={`/24s in ${system.subnetPool}; ${cap.freeEdgeAddresses} sidecar addresses free`}
      />
      <Meter
        icon="service"
        label="Lab ports"
        value={String(cap.freePorts)}
        of={`of ${ports} free`}
        bar={pct(usedPorts, ports)}
        barClass={cap.freePorts < 1 ? "warn" : "ok"}
        foot={`${system.bind}:${system.portRange?.[0]}–${system.portRange?.[1]}`}
      />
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
  const warn = useWarnMinutes();
  const now = useNow(1000, instances.some((i) => i.status === "running"));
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
            <th>Time left</th>
            <th className="hide-narrow">Access</th>
            <th>
              <span className="sr-only">Actions</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {instances.map((i) => {
            const expiring = isExpiring(i, now, warn);
            return (
              <tr key={i.id}>
                <td>
                  <StatusLabel status={i.status} expiring={expiring} />
                </td>
                <td>
                  <a href={href.instance(i.id)}>{i.labName || i.lab}</a>
                  <div className="mono faint small-id">
                    {i.id} · {variantLabel(i.variant)}
                  </div>
                </td>
                <td>
                  <TimeLeft inst={i} now={now} warnMinutes={warn} />
                </td>
                <td className="access-col hide-narrow">
                  <AccessCell inst={i} />
                </td>
                <td>
                  <div className="td-actions">
                    {expiring && <ExtendControl inst={i} compact />}
                    <a className="btn btn-sm" href={href.instance(i.id)} aria-label={`Open ${i.id}`}>
                      Open
                    </a>
                  </div>
                </td>
              </tr>
            );
          })}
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
        <span className="aside">
          <a href={href.instances()}>All instances</a>
        </span>
      </div>
      <ul className="recent-list">
        {instances.map((i) => (
          <li key={i.id}>
            <StatusLabel status={i.status} />
            <a href={href.instance(i.id)}>{i.labName || i.lab}</a>
            <span className="mono faint">{i.id}</span>
            <span className="faint">
              {i.status === "stopped" && stopReasonLabel(i.stopReason) ? `${stopReasonLabel(i.stopReason)}, ` : ""}
              {ago(i.stoppedAt ?? i.createdAt)}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

function QuickLaunch({ labs, error }: { labs: LabSummary[] | undefined; error: unknown }) {
  const { launch, pending, error: launchError, clearError } = useLaunch();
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
      {!!launchError && (
        <div className="panel-b">
          <LaunchError error={launchError} onDismiss={clearError} />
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
          {system.ttl && (
            <>
              <dt>Time to live</dt>
              <dd>
                at most {formatMinutes(system.ttl.maxMinutes)}; Extend adds {formatMinutes(system.ttl.extendMinutes)};
                warning {formatMinutes(system.ttl.warnMinutes)} before expiry
              </dd>
            </>
          )}
          {system.reaper && (
            <>
              <dt>Reaper</dt>
              <dd>
                every {system.reaper.intervalSeconds} s
                {system.reaper.lastRunAt ? `, last ran ${ago(system.reaper.lastRunAt)}` : ""}
              </dd>
            </>
          )}
        </dl>
      </div>
    </section>
  );
}

export function DashboardPage() {
  useTitle("Dashboard");
  const { system, systemError } = useSession();
  const inst = useInstances();
  const labs = useLabs();
  const reconcile = useReconcile();

  const all = inst.data ?? [];
  const active = all.filter((i) => ACTIVE.has(i.status));
  const finished = all.filter((i) => !ACTIVE.has(i.status)).slice(0, 5);
  const running = active.filter((i) => i.status === "running").length;
  const changing = active.filter((i) => TRANSITIONAL.has(i.status)).length;

  const summary = !inst.data
    ? "Loading instances…"
    : active.length === 0
      ? "Nothing is running."
      : `${running} running${changing ? `, ${changing} changing state` : ""}.`;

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

      <Alerts system={system} error={systemError} reconcile={reconcile.data} />
      <CapacityPanel system={system} />
      {!!inst.error && !inst.data && (
        <ErrorBanner>
          Instances unavailable: {errorMessage(inst.error)}{" "}
          <button className="btn btn-sm" type="button" onClick={() => void inst.refetch()}>
            Retry
          </button>
        </ErrorBanner>
      )}

      <div className="dash-grid">
        <div className="stack gap-16">
          <section className="panel" aria-labelledby="run-h">
            <div className="panel-h">
              <h2 id="run-h">Running now</h2>
              <span className="aside">
                <a href={href.instances()}>All instances</a>
              </span>
            </div>
            {inst.data ? <RunningTable instances={active} /> : <p className="panel-b muted">Loading…</p>}
          </section>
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
