// A launch that the API refused (409: not launchable, or the capacity guard, whose `detail` says which
// limit and what to do) or that failed to start.
import { ApiError, errorMessage } from "../api";
import { InlineMd } from "../markdown";
import { Icon } from "./Icon";

export function LaunchError({ error, onDismiss }: { error: unknown; onDismiss?: () => void }) {
  if (!error) return null;
  const refused = error instanceof ApiError && error.status === 409;
  const badTtl = error instanceof ApiError && error.status === 422;
  return (
    <div className={refused ? "banner warn" : "banner danger"} role="alert">
      <Icon name={refused ? "alert" : "x-circle"} />
      <div>
        <b>{refused ? "Can't launch right now." : badTtl ? "The launch was rejected." : "The launch didn't start."}</b>{" "}
        <InlineMd text={errorMessage(error)} />
      </div>
      {onDismiss && (
        <div className="actions">
          <button className="btn btn-ghost btn-icon btn-sm" type="button" aria-label="Dismiss" onClick={onDismiss}>
            <Icon name="x" />
          </button>
        </div>
      )}
    </div>
  );
}
