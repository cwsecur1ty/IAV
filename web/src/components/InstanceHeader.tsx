// Instance header shared by the workspace and the stopped view (docs/wireframes/workspace.html .ws-head):
// identity, the TTL ring while running, and the actions.
import type { ReactNode } from "react";
import { ago, isExpiring, stopReasonLabel, variantLabel } from "../format";
import { useNow } from "../hooks";
import type { Instance, LabDetail } from "../types";
import { TtlRing, useWarnMinutes } from "./InstanceActions";
import { CategoryChip, ContainedChip, StatusLabel } from "./ui";

export function InstanceHeader({
  inst,
  lab,
  actions,
}: {
  inst: Instance;
  lab: LabDetail | null;
  actions?: ReactNode;
}) {
  const now = useNow(5_000);
  const warn = useWarnMinutes();
  const started = inst.readyAt ?? inst.createdAt;
  const reason = inst.status === "stopped" ? stopReasonLabel(inst.stopReason) : null;
  return (
    <section className="ws-head" aria-labelledby="ws-title">
      <div className="ws-id">
        <div className="row">
          {inst.category && <CategoryChip category={inst.category} />}
          <StatusLabel status={inst.status} expiring={isExpiring(inst, now, warn)} />
          {reason && <span className="tag">{reason}</span>}
          <span className="tag mono">
            <span className="sr-only">Instance id </span>
            {inst.id}
          </span>
          <span className="tag">
            {variantLabel(inst.variant, lab?.variants)}
            {inst.variant === "vulnerable" ? " variant" : ""}
          </span>
          {inst.status !== "stopped" && <ContainedChip network={inst.network} />}
        </div>
        <h1 id="ws-title">{inst.labName || inst.lab}</h1>
        <p className="muted ws-sub">
          {inst.status === "stopped" ? (
            <>Stopped {ago(inst.stoppedAt, now)}. Launched </>
          ) : (
            <>Started {ago(started, now)} </>
          )}
          from <span className="mono">{inst.lab}</span> <span className="mono">v{inst.labVersion}</span>
          {inst.resets > 0 && (
            <>
              {" "}
              · reset {inst.resets} {inst.resets === 1 ? "time" : "times"}
            </>
          )}
        </p>
      </div>
      <TtlRing inst={inst} />
      {actions && <div className="ws-actions">{actions}</div>}
    </section>
  );
}
