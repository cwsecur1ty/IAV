// Instance header shared by the workspace and the stopped view (docs/wireframes/workspace.html .ws-head).
import type { ReactNode } from "react";
import { ago, variantLabel } from "../format";
import { useNow } from "../hooks";
import type { Instance, LabDetail } from "../types";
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
  const now = useNow(30_000);
  const started = inst.readyAt ?? inst.createdAt;
  return (
    <section className="ws-head" aria-labelledby="ws-title">
      <div className="ws-id">
        <div className="row">
          {inst.category && <CategoryChip category={inst.category} />}
          <StatusLabel status={inst.status} />
          <span className="tag mono" title="Instance id">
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
        </p>
      </div>
      {actions && <div className="ws-actions">{actions}</div>}
    </section>
  );
}

