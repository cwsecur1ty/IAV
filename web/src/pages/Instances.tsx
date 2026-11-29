// #/instances: every instance the API remembers (active and finished, newest first, last 100) and the
// reconciler's review list (GET /api/reconcile), which is read-only: IAV never deletes what it lists.
import { useState } from "react";
import { errorMessage } from "../api";
import { Icon } from "../components/Icon";
import { ExtendControl, StopControl, TimeLeft, useWarnMinutes } from "../components/InstanceActions";
import { Shell } from "../components/Shell";
import { ErrorBanner, StatusLabel } from "../components/ui";
import { ago, isExpiring, stopReasonLabel, variantLabel } from "../format";
import { useNow, useTitle } from "../hooks";
import { useInstances, useReconcile } from "../queries";
import { href } from "../router";
import { useSession } from "../session";
import type { Instance, ReconcileItem, ReconcileReport } from "../types";

const ACTIVE = new Set(["starting", "running", "resetting", "stopping"]);

type Filter = "active" | "all";

function EndedCell({ inst, now, warn }: { inst: Instance; now: number; warn: number }) {
  if (inst.status === "running") return <TimeLeft inst={inst} now={now} warnMinutes={warn} />;
  if (inst.status === "stopped") {
    const reason = stopReasonLabel(inst.stopReason);
    return (
      <span className="faint">
        {reason ? `${reason}, ` : "Stopped "}
        {ago(inst.stoppedAt ?? inst.createdAt, now)}
      </span>
    );
  }
  if (inst.status === "failed") return <span className="faint">{ago(inst.stoppedAt ?? inst.createdAt, now)}</span>;
  return <span className="faint">—</span>;
}

function InstanceTable({ rows, filter }: { rows: Instance[]; filter: Filter }) {
  const warn = useWarnMinutes();
  const now = useNow(1000, rows.some((i) => i.status === "running"));
  if (!rows.length) {
    return (
      <div className="panel-b empty">
        <Icon name="instances" size="lg" />
        <div>
          <b>{filter === "active" ? "Nothing is running." : "No instances yet."}</b>
          <p className="muted">
            Launch a lab from the <a href={href.labs()}>catalogue</a>.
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
            <th className="hide-narrow">Started</th>
            <th>Time left or ended</th>
            <th>
              <span className="sr-only">Actions</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((i) => (
            <tr key={i.id}>
              <td>
                <StatusLabel status={i.status} expiring={isExpiring(i, now, warn)} />
              </td>
              <td>
                <a href={href.instance(i.id)}>{i.labName || i.lab}</a>
                <div className="mono faint small-id">
                  {i.id} · {variantLabel(i.variant)}
                </div>
              </td>
              <td className="hide-narrow faint">{ago(i.readyAt ?? i.createdAt, now)}</td>
              <td>
                <EndedCell inst={i} now={now} warn={warn} />
              </td>
              <td>
                <div className="td-actions">
                  {i.status === "running" && <ExtendControl inst={i} compact />}
                  {i.status === "running" && <StopControl inst={i} compact />}
                  <a className="btn btn-sm" href={href.instance(i.id)} aria-label={`Open ${i.id}`}>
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

const KIND_LABEL: Record<string, string> = {
  "containers-without-instance": "Containers without an instance",
  "instance-without-containers": "Instance without containers",
  "unexplained-container": "Not from IAV",
};

function ReviewItem({ item }: { item: ReconcileItem }) {
  const names = Array.isArray(item.names) ? item.names : [];
  return (
    <li className="review-item">
      <span className="tag">{KIND_LABEL[item.kind] ?? item.kind}</span>
      <div className="review-body">
        <div className="row">
          {item.instance && (
            <a className="mono" href={href.instance(item.instance)}>
              {item.instance}
            </a>
          )}
          {item.project && <span className="mono">{item.project}</span>}
          {names.map((n) => (
            <span key={n} className="mono review-name">
              {n}
            </span>
          ))}
        </div>
        {item.detail && <p className="muted small-note">{item.detail}</p>}
      </div>
    </li>
  );
}

function ReviewSection({ report, error }: { report: ReconcileReport | undefined; error: unknown }) {
  const { system } = useSession();
  const items = report?.items ?? [];
  const every = system?.reaper?.intervalSeconds;
  return (
    <section className="panel" aria-labelledby="review-h" id="review">
      <div className="panel-h">
        <h2 id="review-h">Review</h2>
        <span className="aside">{report?.checkedAt ? `Checked ${ago(report.checkedAt)}` : ""}</span>
      </div>
      <div className="panel-b stack">
        <p className="muted small-note">
          IAV compares the containers on the Docker engine with its instances
          {every ? ` every ${every} s` : ""}. Anything that doesn't match is listed here for you to look at.{" "}
          <b>IAV never deletes anything it finds here</b>, and the list includes containers that have nothing to do
          with IAV.
        </p>
        {!report && !error && <p className="muted">Loading the review list…</p>}
        {!!error && !report && <ErrorBanner error={`Review list unavailable: ${errorMessage(error)}`} />}
        {report && items.length === 0 && (
          <p className="review-ok">
            <span className="status running">Nothing to review.</span> Every container is explained by IAV, and every
            running instance has its containers.
          </p>
        )}
        {items.length > 0 && (
          <ul className="review-list">
            {items.map((it, n) => (
              <ReviewItem key={`${it.kind}-${it.instance ?? it.project ?? ""}-${n}`} item={it} />
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}

export function InstancesPage() {
  useTitle("Instances");
  const inst = useInstances();
  const reconcile = useReconcile();
  const [filter, setFilter] = useState<Filter>("active");
  const all = inst.data ?? [];
  const active = all.filter((i) => ACTIVE.has(i.status));
  const rows = filter === "active" ? active : all;

  return (
    <Shell active="instances" crumbs={[{ label: "Instances" }]}>
      <div className="page-head">
        <div>
          <h1>Instances</h1>
          <p>
            {inst.data
              ? `${active.length} active, ${all.length - active.length} finished. IAV keeps the last 100.`
              : "Loading instances…"}
          </p>
        </div>
        <div className="actions">
          <a className="btn" href={href.labs()}>
            <Icon name="catalogue" />
            Browse catalogue
          </a>
        </div>
      </div>

      {!!inst.error && !inst.data && (
        <ErrorBanner>
          Instances unavailable: {errorMessage(inst.error)}{" "}
          <button className="btn btn-sm" type="button" onClick={() => void inst.refetch()}>
            Retry
          </button>
        </ErrorBanner>
      )}

      <section className="panel" aria-labelledby="inst-h">
        <div className="panel-h">
          <h2 id="inst-h">{filter === "active" ? "Active" : "All instances"}</h2>
          <div className="aside">
            <div className="seg" role="group" aria-label="Show">
              <button type="button" aria-pressed={filter === "active"} onClick={() => setFilter("active")}>
                Active ({active.length})
              </button>
              <button type="button" aria-pressed={filter === "all"} onClick={() => setFilter("all")}>
                All ({all.length})
              </button>
            </div>
          </div>
        </div>
        {inst.data ? <InstanceTable rows={rows} filter={filter} /> : <p className="panel-b muted">Loading…</p>}
      </section>

      <ReviewSection report={reconcile.data} error={reconcile.error} />
    </Shell>
  );
}
