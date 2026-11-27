// #/instances/:id — launch progress while starting (docs/wireframes/launch.html), the workspace once
// running (docs/wireframes/workspace.html), and clear stopping / stopped / failed states.
// Polls GET /api/instances/{id} every 1 s while starting or stopping, every 5 s otherwise.
import { useEffect, useRef, useState } from "react";
import { api, ApiError, errorMessage } from "../api";
import { Icon } from "../components/Icon";
import { Shell } from "../components/Shell";
import { InstanceHeader } from "../components/InstanceHeader";
import { ErrorBanner } from "../components/ui";
import { duration, localTime, parseTime, variantLabel } from "../format";
import { usePolling, useTitle } from "../hooks";
import { useLaunch } from "../launch";
import { InlineMd } from "../markdown";
import { href } from "../router";
import { useSession } from "../session";
import type { Instance, LabDetail } from "../types";
import { LaunchProgress } from "./LaunchProgress";
import { Workspace } from "./Workspace";

function nextDelay(data: Instance | undefined, err: unknown): number | null {
  if (err instanceof ApiError && err.status === 404) return null;
  if (!data) return 3000;
  return data.status === "starting" || data.status === "stopping" ? 1000 : 5000;
}

export function InstancePage({ id }: { id: string }) {
  const inst = usePolling((signal) => api.instance(id, signal), nextDelay, [id]);
  const d = inst.data;

  // Ports and the active count in the rail change with this instance's status.
  const { refreshSystem } = useSession();
  useEffect(() => {
    if (d?.status) refreshSystem();
  }, [d?.status, refreshSystem]);

  // Lab detail for the briefing, objectives and variant labels (fetched once per lab).
  const labId = d?.lab;
  const lab = usePolling<LabDetail | null>(
    (signal) => (labId ? api.lab(labId, signal) : Promise.resolve(null)),
    () => null,
    [labId],
  );

  // starting → running in this view: show the success banner, then switch to the workspace after 2 s.
  const prev = useRef<string | undefined>(undefined);
  const [justReady, setJustReady] = useState(false);
  useEffect(() => {
    const before = prev.current;
    prev.current = d?.status;
    if (before === "starting" && d?.status === "running") {
      setJustReady(true);
      const t = window.setTimeout(() => setJustReady(false), 2000);
      return () => window.clearTimeout(t);
    }
    return undefined;
  }, [d?.status]);

  // Reset when navigating between instances.
  useEffect(() => {
    prev.current = undefined;
    setJustReady(false);
  }, [id]);

  const title = d ? `${d.labName || d.lab} (${d.id})` : id;
  useTitle(title);
  const crumbs = [{ label: "Dashboard", href: href.dashboard() }, { label: d ? d.id : id }];

  if (!d) {
    const notFound = inst.error instanceof ApiError && inst.error.status === 404;
    return (
      <Shell crumbs={crumbs}>
        <div className="page-head">
          <div>
            <h1>{notFound ? "Instance not found" : "Instance"}</h1>
            <p>
              <span className="mono">{id}</span>
            </p>
          </div>
        </div>
        {notFound ? (
          <div className="panel panel-b empty">
            <Icon name="instances" size="lg" />
            <div>
              <b>There is no instance with this id.</b>
              <p className="muted">
                It may never have existed. Go to the <a href={href.dashboard()}>dashboard</a> to see what's running.
              </p>
            </div>
          </div>
        ) : inst.error ? (
          <ErrorBanner>
            {errorMessage(inst.error)}{" "}
            <button className="btn btn-sm" type="button" onClick={inst.refresh}>
              Retry
            </button>
          </ErrorBanner>
        ) : (
          <p className="muted">Loading instance…</p>
        )}
      </Shell>
    );
  }

  const labDetail = lab.data ?? null;

  if (d.status === "running" && !justReady) {
    return (
      <Shell crumbs={crumbs} mainClass="ws-main">
        <Workspace inst={d} lab={labDetail} onChange={inst.replace} pollError={inst.error} />
      </Shell>
    );
  }

  if (d.status === "stopped") {
    return (
      <Shell crumbs={crumbs} mainClass="ws-main">
        <StoppedView inst={d} lab={labDetail} />
      </Shell>
    );
  }

  return (
    <Shell crumbs={crumbs}>
      <LaunchProgress inst={d} lab={labDetail} justReady={justReady} onOpenWorkspace={() => setJustReady(false)} pollError={inst.error} />
    </Shell>
  );
}

function StoppedView({ inst, lab }: { inst: Instance; lab: LabDetail | null }) {
  const { launch, pending, error } = useLaunch();
  const startedAt = parseTime(inst.readyAt ?? inst.createdAt);
  const stoppedAt = parseTime(inst.stoppedAt);
  const ran = startedAt !== null && stoppedAt !== null ? duration((stoppedAt - startedAt) / 1000) : null;
  return (
    <>
      <InstanceHeader
        inst={inst}
        lab={lab}
        actions={
          <>
            <a className="btn" href={href.lab(inst.lab)}>
              View lab
            </a>
            <button
              className="btn btn-primary"
              type="button"
              disabled={pending !== null}
              onClick={() => launch(inst.lab, inst.variant)}
            >
              <Icon name="play" />
              {pending ? "Launching…" : "Launch again"}
            </button>
          </>
        }
      />
      <div className="ws-single">
        {error && <ErrorBanner error={<InlineMd text={error} />} />}
        <section className="panel stopped-panel" aria-labelledby="stopped-h">
          <div className="panel-h">
            <h2 id="stopped-h">Stopped</h2>
            {inst.stoppedAt && <span className="aside">{localTime(inst.stoppedAt)}</span>}
          </div>
          <div className="panel-b stack">
            <p>
              <span className="status stopped">Removed.</span> This instance's containers, network and volumes were
              deleted{ran ? `, after running for ${ran}` : ""}. Its addresses no longer reach anything.
            </p>
            {inst.error && (
              <p className="muted">
                <b>Note from the API:</b> {inst.error}
              </p>
            )}
            <p className="muted">
              <b>Launch again</b> starts a fresh instance of{" "}
              <span className="mono">
                {inst.lab} v{inst.labVersion}
              </span>{" "}
              ({variantLabel(inst.variant, lab?.variants).toLowerCase()}) with a new id and new addresses.
            </p>
          </div>
        </section>
      </div>
    </>
  );
}
