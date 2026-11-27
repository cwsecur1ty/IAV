// Catalogue (docs/wireframes/catalogue.html). #/labs/:id opens the lab detail sheet over it, as in
// docs/wireframes/lab-detail.html. Search, filters and the table view arrive in Phase 3.
import { errorMessage } from "../api";
import { Icon } from "../components/Icon";
import { LaunchError } from "../components/LaunchError";
import { Shell } from "../components/Shell";
import { CategoryChip, Difficulty, ErrorBanner, Tip } from "../components/ui";
import { defaultVariant } from "../format";
import { useTitle } from "../hooks";
import { InlineMd } from "../markdown";
import { useLabs, useLaunch } from "../queries";
import { href } from "../router";
import type { LabSummary } from "../types";
import { LabSheet } from "./LabDetail";

function LabCard({
  lab,
  onLaunch,
  pending,
}: {
  lab: LabSummary;
  onLaunch: (lab: LabSummary) => void;
  pending: string | null;
}) {
  const services = lab.services ?? [];
  const cwe = lab.cwe ?? [];
  return (
    <article className="lab-card" data-lab={lab.id}>
      <div className="lc-top">
        <CategoryChip category={lab.category} />
        <Difficulty level={lab.difficulty} />
        <span className="spacer" />
        {lab.launchable ? (
          <Tip content="Its images are on this host">
            <span className="badge cached">
              <Icon name="check-circle" />
              <span>Ready</span>
            </span>
          </Tip>
        ) : (
          <Tip content="See the note below">
            <span className="badge not-ready">
              <Icon name="alert" />
              <span>Not ready</span>
            </span>
          </Tip>
        )}
      </div>
      <h3>
        <a href={href.lab(lab.id)} id={`lab-link-${lab.id}`}>
          {lab.name}
        </a>
      </h3>
      <p className="lc-sum">{lab.summary}</p>
      <div className="lc-meta">
        <span className="badge">
          <Icon name="clock" />
          {lab.estMinutes} min
        </span>
        <span className="badge">
          <Icon name="network" />
          {services.length} {services.length === 1 ? "service" : "services"}
        </span>
        {cwe.slice(0, 2).map((c) => (
          <span key={c} className="tag mono">
            {c}
          </span>
        ))}
        {cwe.length > 2 && <span className="tag">+{cwe.length - 2}</span>}
      </div>
      {!lab.launchable && lab.notLaunchableReason && (
        <p className="lc-reason">
          <Icon name="alert" size="sm" />
          <span>
            <InlineMd text={lab.notLaunchableReason} />
          </span>
        </p>
      )}
      <div className="lc-foot">
        <span className="mono faint">{lab.id}</span>
        {lab.benchmarkReady && (
          <Tip content="Has ground truth and a must-not-report list">
            <span className="badge">
              <Icon name="bench" />
              Bench-ready
            </span>
          </Tip>
        )}
        <span className="spacer" />
        <button
          className="btn btn-sm btn-launch"
          type="button"
          disabled={!lab.launchable || pending !== null}
          aria-label={lab.launchable ? `Launch ${lab.name}` : `Launch ${lab.name} (not launchable yet; see the note above)`}
          onClick={() => onLaunch(lab)}
        >
          <Icon name="play" />
          {pending === lab.id ? "Launching…" : "Launch"}
        </button>
      </div>
    </article>
  );
}

export function CataloguePage({ openLab }: { openLab?: string }) {
  const labs = useLabs();
  const { launch, pending, error, clearError } = useLaunch();
  const list = labs.data ?? [];
  const ready = list.filter((l) => l.launchable).length;
  const openName = openLab ? list.find((l) => l.id === openLab)?.name ?? openLab : undefined;
  useTitle(openName ?? "Catalogue");

  return (
    <Shell
      active="catalogue"
      crumbs={openName ? [{ label: "Catalogue", href: href.labs() }, { label: openName }] : [{ label: "Catalogue" }]}
    >
      <div className="page-head">
        <div>
          <h1>Catalogue</h1>
          <p>
            {labs.data
              ? `${list.length} built-in ${list.length === 1 ? "lab" : "labs"}; ${ready} ready to launch on this host.`
              : "Loading labs…"}
          </p>
        </div>
      </div>

      {!openLab && <LaunchError error={error} onDismiss={clearError} />}
      {!!labs.error && !labs.data && (
        <ErrorBanner>
          Labs unavailable: {errorMessage(labs.error)}{" "}
          <button className="btn btn-sm" type="button" onClick={() => void labs.refetch()}>
            Retry
          </button>
        </ErrorBanner>
      )}

      {labs.data && list.length === 0 && (
        <div className="panel panel-b empty">
          <Icon name="catalogue" size="lg" />
          <div>
            <b>No labs found.</b>
            <p className="muted">The API returned an empty catalogue.</p>
          </div>
        </div>
      )}

      {list.length > 0 && (
        <section aria-label="Labs">
          <div className="lab-grid">
            {list.map((l) => (
              <LabCard key={l.id} lab={l} pending={pending} onLaunch={(lab) => launch(lab.id, defaultVariant(lab))} />
            ))}
          </div>
        </section>
      )}

      {openLab && <LabSheet id={openLab} />}
    </Shell>
  );
}
