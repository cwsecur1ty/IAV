// #/instances/:id — launch or reset progress while starting or resetting (docs/wireframes/launch.html), the
// workspace once running (docs/wireframes/workspace.html), and clear stopping / stopped / failed states.
// Data: GET /api/instances/{id} through TanStack Query, kept current by the event stream (polling only
// while the stream is down).
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { ApiError, errorMessage } from "../api";
import { Icon } from "../components/Icon";
import { InstanceHeader } from "../components/InstanceHeader";
import { LaunchError } from "../components/LaunchError";
import { Shell } from "../components/Shell";
import { ErrorBanner } from "../components/ui";
import { duration, localTime, parseTime, variantLabel } from "../format";
import { useTitle } from "../hooks";
import { qk, useInstance, useLab, useLaunch } from "../queries";
import { href } from "../router";
import type { Instance, LabDetail } from "../types";
import { LaunchProgress } from "./LaunchProgress";
import { Workspace } from "./Workspace";

export function InstancePage({ id }: { id: string }) {
  const inst = useInstance(id);
  const d = inst.data;
  const notFound = inst.error instanceof ApiError && inst.error.status === 404;

  // Ports and the active count in the rail change with this instance's status.
  const qc = useQueryClient();
  const status = d?.status;
  useEffect(() => {
    if (status) void qc.invalidateQueries({ queryKey: qk.system });
  }, [status, qc]);

  // Lab detail for the briefing, objectives and variant labels (cached per lab).
  const lab = useLab(d?.lab);

  // starting → running: show the success banner, then the workspace after 2 s.
  // resetting → running: straight to the workspace with a short "reset complete" note.
  const prev = useRef<string | undefined>(undefined);
  const [justReady, setJustReady] = useState(false);
  const [justReset, setJustReset] = useState(false);
  useEffect(() => {
    const before = prev.current;
    prev.current = status;
    if (before === "starting" && status === "running") {
      setJustReady(true);
      const t = window.setTimeout(() => setJustReady(false), 2000);
      return () => window.clearTimeout(t);
    }
    if (before === "resetting" && status === "running") {
      setJustReset(true);
      const t = window.setTimeout(() => setJustReset(false), 8000);
      return () => window.clearTimeout(t);
    }
    return undefined;
  }, [status]);

  const title = d ? `${d.labName || d.lab} (${d.id})` : id;
  useTitle(title);
  const crumbs = [{ label: "Instances", href: href.instances() }, { label: d ? d.id : id }];
  // Background refetch errors while data is on screen ("lost contact"); only possible while polling.
  const pollError = d && inst.isError && !notFound ? inst.error : null;

  if (!d || notFound) {
    return (
      <Shell active="instances" crumbs={crumbs}>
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
                It may never have existed. The <a href={href.instances()}>instances</a> page lists what's running and
                what ran recently.
              </p>
            </div>
          </div>
        ) : inst.error ? (
          <ErrorBanner>
            {errorMessage(inst.error)}{" "}
            <button className="btn btn-sm" type="button" onClick={() => void inst.refetch()}>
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
      <Shell active="instances" crumbs={crumbs} mainClass="ws-main">
        <Workspace inst={d} lab={labDetail} pollError={pollError} justReset={justReset} />
      </Shell>
    );
  }

  if (d.status === "stopped") {
    return (
      <Shell active="instances" crumbs={crumbs} mainClass="ws-main">
        <StoppedView inst={d} lab={labDetail} />
      </Shell>
    );
  }

  return (
    <Shell active="instances" crumbs={crumbs}>
      <LaunchProgress
        inst={d}
        lab={labDetail}
        justReady={justReady}
        onOpenWorkspace={() => setJustReady(false)}
        pollError={pollError}
      />
    </Shell>
  );
}

function stoppedHeading(reason: string | null): string {
  switch (reason) {
    case "expired":
      return "Expired";
    case "user":
      return "Stopped by you";
    case "host-restart":
      return "Stopped by a host restart";
    case "failed":
      return "Stopped after a failure";
    default:
      return "Stopped";
  }
}

function StoppedView({ inst, lab }: { inst: Instance; lab: LabDetail | null }) {
  const { launch, pending, error, clearError } = useLaunch();
  const startedAt = parseTime(inst.readyAt ?? inst.createdAt);
  const stoppedAt = parseTime(inst.stoppedAt);
  const ran = startedAt !== null && stoppedAt !== null ? duration((stoppedAt - startedAt) / 1000) : null;
  const reason = inst.stopReason ?? null;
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
        <LaunchError error={error} onDismiss={clearError} />
        <section className="panel stopped-panel" aria-labelledby="stopped-h">
          <div className="panel-h">
            <h2 id="stopped-h">{stoppedHeading(reason)}</h2>
            {inst.stoppedAt && <span className="aside">{localTime(inst.stoppedAt)}</span>}
          </div>
          <div className="panel-b stack">
            {reason === "expired" && (
              <p>
                Its time to live ran out
                {inst.expiresAt ? ` at ${localTime(inst.expiresAt)}` : ""}, so IAV's reaper stopped it.
              </p>
            )}
            {reason === "host-restart" && (
              <p>IAV or the host restarted while this instance was running, so IAV stopped it.</p>
            )}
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
