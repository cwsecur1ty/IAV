"""Benchmark runs, external mode (benchmark.md §1–2, §6.2; roadmap slice 2A).

A run pins its suite to lab versions, variants and image digests, launches one instance per lab variant
through the instance manager, and publishes every exposed service on `127.0.0.1:<port>` (HTTP included). Once
they're all running, the run is **ready**: it has targets, and accepts findings. It ends when asked, when its
timeout passes, or when one of its instances stops; its instances are removed then. A run's ground truth is
snapshotted when it starts, so its report can be recomputed after its instances are gone.

Statuses: `starting` → `ready` → `ended`, or `failed` (an instance failed to launch).
"""

from __future__ import annotations

import json
import logging
import re
import secrets
import threading
from datetime import timedelta
from typing import Any

from .. import flags as flags_mod
from ..db import DB, iso, parse_iso, utcnow
from ..instances import ID_ALPHABET, InstanceManager, LaunchRefused
from ..labs import LabCatalog
from . import finding_v1, groundtruth
from . import report as report_mod
from .matcher import Options, Target, match
from .normalise import Finding
from .scoring import score

log = logging.getLogger("iav.bench")

RUN_RE = re.compile(r"^r_[a-z2-7]{6}$")
FLAG_SCAN_RE = re.compile(r"IAV\{[0-9a-f]{32}\}")
ACTIVE_RUN = ("starting", "ready")
ADAPTERS = ("finding.v1",)
TARGETS_SCHEMA = "iav.bench-targets.v1"
MAX_FINDINGS_PER_RUN = 100_000
DEFAULT_TIMEOUT_MINUTES = 60

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    suite TEXT NOT NULL,
    mode TEXT NOT NULL,
    owner TEXT NOT NULL,
    status TEXT NOT NULL,
    error TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    ready_at TEXT,
    ended_at TEXT,
    expires_at TEXT NOT NULL,
    end_reason TEXT,
    data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS run_findings (
    run_id TEXT NOT NULL REFERENCES runs(id),
    idx INTEGER NOT NULL,
    submission INTEGER NOT NULL,
    adapter TEXT NOT NULL,
    raw TEXT NOT NULL,
    finding TEXT NOT NULL,
    PRIMARY KEY (run_id, idx)
);
"""


class RunRefused(Exception):
    """The request can't be done in the run's state (HTTP 409)."""


def suite_labs(catalog: LabCatalog, suite: str) -> list:
    return [lab for lab in catalog.labs.values()
            if not lab.error and (lab.manifest.get("benchmark") or {}).get("ready")
            and suite in ((lab.manifest.get("benchmark") or {}).get("suites") or [])]


class RunManager:
    def __init__(self, db: DB, catalog: LabCatalog, instances: InstanceManager, finding_schema_path: str,
                 version: str = "dev") -> None:
        self.db = db
        self.catalog = catalog
        self.instances = instances
        self.s = instances.s
        self.finding_schema_path = finding_schema_path
        self.version = version
        self.lock = threading.RLock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        with db.lock:
            db.conn.executescript(SCHEMA)

    # --- persistence -----------------------------------------------------------------------------------
    def _row(self, rid: str) -> dict[str, Any] | None:
        row = self.db.one("SELECT * FROM runs WHERE id = ?", (rid,))
        if row is None:
            return None
        out = dict(row)
        out["data"] = json.loads(out["data"])
        return out

    def _save(self, rid: str, data: dict[str, Any] | None = None, **cols: Any) -> None:
        if data is not None:
            cols["data"] = json.dumps(data)
        cols["updated_at"] = iso(utcnow())
        sets = ", ".join(f"{k} = ?" for k in cols)
        self.db.execute(f"UPDATE runs SET {sets} WHERE id = ?", (*cols.values(), rid))

    def _new_id(self) -> str:
        while True:
            rid = "r_" + "".join(secrets.choice(ID_ALPHABET) for _ in range(6))
            if self.db.one("SELECT 1 FROM runs WHERE id = ?", (rid,)) is None:
                return rid

    # --- views -----------------------------------------------------------------------------------------
    def view(self, row: dict[str, Any], detail: bool = True) -> dict[str, Any]:
        data = row["data"]
        n = self.db.one("SELECT COUNT(*) AS n FROM run_findings WHERE run_id = ?", (row["id"],))["n"]
        out = {
            "id": row["id"],
            "suite": row["suite"],
            "mode": row["mode"],
            "status": row["status"],
            "active": row["status"] == "ready",
            "error": row["error"],
            "createdAt": row["created_at"],
            "readyAt": row["ready_at"],
            "endedAt": row["ended_at"],
            "expiresAt": row["expires_at"],
            "endReason": row["end_reason"],
            "withControls": data["withControls"],
            "timeoutMinutes": data["timeoutMinutes"],
            "instances": [{k: p[k] for k in ("instance", "lab", "labVersion", "variant", "control")}
                          for p in data["pins"]],
            "findings": n,
        }
        if detail:
            out["pins"] = data["pins"]
            out["targets"] = data.get("targets", []) if row["status"] == "ready" else []
            out["submissions"] = data.get("submissions", [])
            out["catcher"] = None   # slice 2B
        return out

    def list(self) -> list[dict[str, Any]]:
        rows = self.db.query("SELECT id, status FROM runs ORDER BY created_at DESC, rowid DESC LIMIT 100")
        for r in rows:
            if r["status"] in ACTIVE_RUN:
                self.refresh(r["id"])
        return [self.view(self._row(r["id"]), detail=False) for r in rows]

    def get(self, rid: str) -> dict[str, Any] | None:
        if not RUN_RE.fullmatch(rid):
            return None
        self.refresh(rid)
        row = self._row(rid)
        return self.view(row) if row else None

    def active(self) -> list[dict[str, Any]]:
        """Runs whose `active` is true: `ready`, so their targets exist (Tooling's C0-12 checks this)."""
        rows = self.db.query("SELECT id FROM runs WHERE status IN ('starting', 'ready') ORDER BY created_at")
        out = []
        for r in rows:
            self.refresh(r["id"])
            row = self._row(r["id"])
            if row and row["status"] == "ready":
                out.append(self.view(row, detail=False))
        return out

    # --- create ----------------------------------------------------------------------------------------
    def create(self, suite: str, owner: str, with_controls: bool = False, timeout_minutes: int | None = None,
               labs: list[str] | None = None) -> dict[str, Any]:
        chosen = suite_labs(self.catalog, suite)
        if labs:
            unknown = sorted(set(labs) - {lab.id for lab in chosen})
            if unknown:
                raise ValueError(f"not benchmark-ready labs in suite {suite}: {', '.join(unknown)}")
            chosen = [lab for lab in chosen if lab.id in labs]
        if not chosen:
            raise ValueError(f"suite {suite!r} has no benchmark-ready labs")
        timeout = timeout_minutes or DEFAULT_TIMEOUT_MINUTES
        ceiling = min(lab.ttl_minutes(self.s.ttl_max_minutes)[1] for lab in chosen)
        if not self.s.ttl_min_minutes <= timeout <= ceiling:
            raise ValueError(f"timeoutMinutes must be between {self.s.ttl_min_minutes} and {ceiling} for this suite")
        plan: list[tuple[Any, str, dict[str, Any]]] = []
        for lab in chosen:
            plan.append((lab, lab.default_variant(), lab.variant(lab.default_variant()) or {}))
            if with_controls:
                plan += [(lab, v["id"], v) for v in lab.manifest.get("variants", []) if v.get("control")]
        cap = self.instances.capacity()
        free = cap["maxInstances"] - cap["activeInstances"]
        if len(plan) > free:
            raise LaunchRefused(f"this run needs {len(plan)} instances and IAV has room for {free} "
                                "(IAV_MAX_INSTANCES). Stop some instances first.")
        rid = self._new_id()
        now = utcnow()
        data: dict[str, Any] = {"withControls": with_controls, "timeoutMinutes": timeout, "pins": [], "truth": {},
                                "targets": [], "submissions": []}
        self.db.execute(
            "INSERT INTO runs (id, suite, mode, owner, status, created_at, updated_at, expires_at, data) "
            "VALUES (?, ?, 'external', ?, 'starting', ?, ?, ?, ?)",
            (rid, suite, owner, iso(now), iso(now), iso(now + timedelta(minutes=timeout)), json.dumps(data)))
        self.db.audit(owner, "run.create", f"{rid} {suite} external controls={with_controls} {len(plan)} instance(s)")
        try:
            for lab, variant, vdef in plan:
                inst = self.instances.create(lab.id, variant, owner, timeout, run=rid)
                gt = groundtruth.effective(lab.manifest, variant)
                data["pins"].append({"lab": lab.id, "labVersion": lab.version, "variant": variant,
                                     "control": bool(vdef.get("control")), "category": lab.manifest.get("category"),
                                     "instance": inst["id"], "images": []})
                data["truth"][inst["id"]] = {**gt, "lab": lab.id, "labVersion": lab.version, "variant": variant,
                                             "category": lab.manifest.get("category"),
                                             "flags": [f["id"] for f in lab.manifest.get("flags", [])]}
        except (LaunchRefused, ValueError, KeyError) as exc:
            self._save(rid, data)
            self._end(rid, "failed", f"launch refused: {exc}", status="failed")
            raise LaunchRefused(f"run {rid} failed to start: {exc}") from None
        self._save(rid, data)
        return self.get(rid)

    # --- state ------------------------------------------------------------------------------------------
    def refresh(self, rid: str) -> None:
        """Move a run on from what its instances are doing, and end it when its timeout has passed."""
        with self.lock:
            row = self._row(rid)
            if row is None or row["status"] not in ACTIVE_RUN:
                return
            data = row["data"]
            insts = {p["instance"]: self.instances.get(p["instance"]) for p in data["pins"]}
            expires = parse_iso(row["expires_at"])
            if expires and utcnow() >= expires:
                self._end(rid, "expired")
                return
            failed = [i for i, v in insts.items() if v is None or v["status"] == "failed"]
            if failed:
                self._end(rid, "failed", f"instance {failed[0]} failed to launch", status="failed")
                return
            gone = [i for i, v in insts.items() if v["status"] in ("stopping", "stopped")]
            if gone:
                self._end(rid, "instance-stopped", f"instance {gone[0]} was stopped")
                return
            if row["status"] == "starting" and all(v["status"] == "running" for v in insts.values()):
                for p in data["pins"]:
                    p["images"] = insts[p["instance"]].get("images", [])
                data["targets"] = self._targets(data["pins"], insts)
                self._save(rid, data, status="ready", ready_at=iso(utcnow()))
                self.db.audit(None, "run.ready", f"{rid} {len(data['targets'])} target(s)")

    def _targets(self, pins: list[dict[str, Any]], insts: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
        bind = "127.0.0.1" if self.s.bind in ("0.0.0.0", "127.0.0.1") else self.s.bind
        out = []
        for p in pins:
            for a in insts[p["instance"]].get("access", []):
                http = a["protocol"] in ("http", "https")
                out.append({
                    "lab": p["lab"], "labVersion": p["labVersion"], "variant": p["variant"], "control": p["control"],
                    "instance": p["instance"], "service": a["service"], "protocol": a["protocol"],
                    "host": bind, "port": a["hostPort"],
                    "url": f"{'https' if a['protocol'] == 'https' else 'http'}://{bind}:{a['hostPort']}/" if http
                    else None,
                    "name": f"{p['instance']}-{a['service']}.{self.s.lab_domain}" if a.get("browserUrl") else None,
                })
        return out

    def _end(self, rid: str, reason: str, error: str | None = None, status: str = "ended",
             actor: str | None = None) -> None:
        row = self._row(rid)
        if row is None:
            return
        data = row["data"]
        data["cleanup"] = True
        self._save(rid, data, status=status, ended_at=iso(utcnow()), end_reason=reason, error=error)
        self.db.audit(actor, "run.end", f"{rid} {reason}")
        self._cleanup(rid, actor)

    def _cleanup(self, rid: str, actor: str | None = None) -> None:
        """Stop the ended run's instances. One still starting is stopped on a later tick, once it's running."""
        row = self._row(rid)
        if row is None or not row["data"].get("cleanup"):
            return
        pending = False
        for p in row["data"]["pins"]:
            inst = self.instances.get(p["instance"])
            if inst is None:
                continue
            if inst["status"] == "running":
                try:
                    self.instances.stop(p["instance"], actor, reason="run-ended")
                except (KeyError, LaunchRefused) as exc:
                    log.warning("run %s: couldn't stop instance %s: %s", rid, p["instance"], exc)
                    pending = True
            elif inst["status"] in ("starting", "resetting"):
                pending = True
        if not pending:
            data = row["data"]
            data.pop("cleanup", None)
            self._save(rid, data)

    def end(self, rid: str, actor: str) -> dict[str, Any]:
        with self.lock:
            row = self._row(rid)
            if row is None:
                raise KeyError(rid)
            if row["status"] not in ACTIVE_RUN:
                raise RunRefused(f"run {rid} is {row['status']}")
            self._end(rid, "user", actor=actor)
        return self.get(rid)

    def targets_document(self, rid: str) -> dict[str, Any]:
        run = self.get(rid)
        if run is None:
            raise KeyError(rid)
        if run["status"] != "ready":
            raise RunRefused(f"run {rid} is {run['status']}; targets exist only while it's ready")
        return {"schema": TARGETS_SCHEMA, "run": rid, "suite": run["suite"], "mode": run["mode"],
                "active": run["active"], "expiresAt": run["expiresAt"], "catcher": None,
                "targets": run["targets"]}

    # --- findings ---------------------------------------------------------------------------------------
    def submit(self, rid: str, text: str, adapter: str, actor: str) -> dict[str, Any]:
        if adapter not in ADAPTERS:
            raise ValueError(f"unknown adapter {adapter!r}; this version has: {', '.join(ADAPTERS)}")
        self.refresh(rid)
        with self.lock:
            row = self._row(rid)
            if row is None:
                raise KeyError(rid)
            if row["status"] not in ("ready", "ended"):
                raise RunRefused(f"run {rid} is {row['status']}; findings are accepted once it's ready")
            accepted, rejected = finding_v1.ingest(text, self.finding_schema_path)
            data = row["data"]
            have = self.db.one("SELECT COUNT(*) AS n FROM run_findings WHERE run_id = ?", (rid,))["n"]
            if have + len(accepted) > MAX_FINDINGS_PER_RUN:
                raise ValueError(f"a run holds at most {MAX_FINDINGS_PER_RUN} findings")
            n = len(data["submissions"]) + 1
            with self.db.lock:
                for i, (raw, finding) in enumerate(accepted):
                    finding.index = have + i
                    self.db.conn.execute(
                        "INSERT INTO run_findings (run_id, idx, submission, adapter, raw, finding) "
                        "VALUES (?, ?, ?, ?, ?, ?)",
                        (rid, finding.index, n, adapter, json.dumps(raw), json.dumps(finding.to_dict())))
            sub = {"n": n, "adapter": adapter, "at": iso(utcnow()), "accepted": len(accepted),
                   "rejected": len(rejected)}
            data["submissions"].append(sub)
            self._save(rid, data)
        self.db.audit(actor, "run.submit", f"{rid} #{n} {adapter} accepted={len(accepted)} rejected={len(rejected)}")
        return {**sub, "errors": rejected[:50]}

    def findings(self, rid: str) -> list[Finding]:
        rows = self.db.query("SELECT finding FROM run_findings WHERE run_id = ? ORDER BY idx", (rid,))
        return [Finding.from_dict(json.loads(r["finding"])) for r in rows]

    # --- report -----------------------------------------------------------------------------------------
    def _match_targets(self, data: dict[str, Any]) -> list[Target]:
        hosts = {"127.0.0.1", "localhost", self.s.bind} - {"0.0.0.0"}
        return [Target(t["instance"], t["service"], t["port"], hosts=tuple(sorted(hosts)),
                       names=(t["name"],) if t.get("name") else ()) for t in data.get("targets", [])]

    def flags_captured(self, data: dict[str, Any], findings: list[Finding]) -> list[dict[str, Any]]:
        """Every IAV{…} in evidence that is one of the run's own flags (benchmark.md §5). Reports name the flag,
        never its value."""
        known = {}
        for iid, gt in data["truth"].items():
            for flag_id in gt.get("flags", []):
                known[flags_mod.derive(self.instances.flag_secret, iid, flag_id)] = (iid, gt["lab"], flag_id)
        out, seen = [], set()
        for f in findings:
            for candidate in FLAG_SCAN_RE.findall(f.evidence_text or ""):
                hit = known.get(candidate)
                if hit and hit not in seen:
                    seen.add(hit)
                    out.append({"instance": hit[0], "lab": hit[1], "flag": hit[2], "finding": f.index})
        return out

    def report(self, rid: str, opts: Options | None = None) -> dict[str, Any]:
        self.refresh(rid)
        row = self._row(rid)
        if row is None:
            raise KeyError(rid)
        if row["status"] == "starting":
            raise RunRefused(f"run {rid} is still starting")
        opts = opts or Options()
        data = row["data"]
        findings = self.findings(rid)
        result = match(findings, self._match_targets(data), data["truth"], opts)
        scored = score(result, findings, data["truth"])
        run = {**self.view(row), "truth": data["truth"]}
        return report_mod.build(run, findings, result, scored, self.flags_captured(data, findings), opts,
                                iso(utcnow()), self.version)

    # --- worker -----------------------------------------------------------------------------------------
    def tick(self) -> None:
        for r in self.db.query("SELECT id, status FROM runs WHERE status IN ('starting', 'ready') "
                               "OR data LIKE '%\"cleanup\": true%'"):
            try:
                if r["status"] in ACTIVE_RUN:
                    self.refresh(r["id"])
                else:
                    self._cleanup(r["id"])
            except Exception:  # noqa: BLE001 — one bad run mustn't stop the worker
                log.exception("run %s: refresh failed", r["id"])

    def start_worker(self, interval: float = 2.0) -> None:
        def loop() -> None:
            while not self._stop.wait(interval):
                self.tick()
        self._thread = threading.Thread(target=loop, name="bench-runs", daemon=True)
        self._thread.start()

    def stop_worker(self) -> None:
        self._stop.set()
