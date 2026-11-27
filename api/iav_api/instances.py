"""Instance lifecycle: launch and stop, run in background threads; state lives in SQLite.

Launch (lab-format §3.2): normalise the lab → pin image digests → allocate subnets, a sidecar edge address
and host ports → generate the override → normalise lab + override → lint (stage N) → `up` **that exact
normalised document** → wait for healthchecks → write Traefik routes. Any failure tears the project down.
"""

from __future__ import annotations

import json
import logging
import os
import secrets
import shutil
import threading
import time
from dataclasses import asdict
from typing import Any

from . import linter
from .config import Settings
from .db import DB, iso, utcnow
from .dockercli import Docker, DockerError
from .labs import Lab, LabCatalog
from .netalloc import CapacityError, allocate_ip, allocate_ports, allocate_subnets
from .override import SIDECAR, Forward, build_override, dump, variant_env
from .traefik import Routes

log = logging.getLogger("iav.instances")

ACTIVE = ("starting", "running", "stopping")
ID_ALPHABET = "abcdefghijklmnopqrstuvwxyz234567"
LAUNCH_STEPS = [
    ("prepare", "Prepare"),
    ("lint", "Validate and lint"),
    ("start", "Start"),
    ("healthy", "Healthy"),
    ("ready", "Ready"),
]
SIDECAR_BASE_PORT = 9000


class LaunchError(Exception):
    pass


class LaunchRefused(Exception):
    """The launch can't even start (bad lab, image not built). Maps to HTTP 409."""


def _tail(text: str, lines: int = 6) -> str:
    return " | ".join(line.strip() for line in text.strip().splitlines()[-lines:] if line.strip())


def escape_dollars(value: Any) -> Any:
    """Compose re-interpolates the file `up` reads; `$$` keeps a literal `$` from the normalised output."""
    if isinstance(value, str):
        return value.replace("$", "$$")
    if isinstance(value, dict):
        return {k: escape_dollars(v) for k, v in value.items()}
    if isinstance(value, list):
        return [escape_dollars(v) for v in value]
    return value


def _health(container: dict[str, Any]) -> str:
    """'healthy' | 'starting' | 'unhealthy' | 'none' | 'exited' from `docker ps --format {{json .}}`."""
    state = str(container.get("State", "")).lower()
    status = str(container.get("Status", ""))
    if state in ("exited", "dead"):
        return "exited"
    if "(healthy)" in status:
        return "healthy"
    if "(unhealthy)" in status:
        return "unhealthy"
    if "health: starting" in status:
        return "starting"
    return "none" if state == "running" else "starting"


class InstanceManager:
    def __init__(self, settings: Settings, db: DB, docker: Docker, catalog: LabCatalog, routes: Routes) -> None:
        self.s = settings
        self.db = db
        self.docker = docker
        self.catalog = catalog
        self.routes = routes
        self.alloc_lock = threading.Lock()

    # --- persistence -----------------------------------------------------------------------------------
    def _row(self, iid: str) -> dict[str, Any] | None:
        row = self.db.one("SELECT * FROM instances WHERE id = ?", (iid,))
        if row is None:
            return None
        out = dict(row)
        out["data"] = json.loads(out["data"])
        return out

    def _update(self, iid: str, mutate=None, **cols: Any) -> None:
        with self.db.lock:
            row = self._row(iid)
            if row is None:
                return
            data = row["data"]
            if mutate:
                mutate(data)
            cols["data"] = json.dumps(data)
            cols["updated_at"] = iso(utcnow())
            sets = ", ".join(f"{k} = ?" for k in cols)
            self.db.execute(f"UPDATE instances SET {sets} WHERE id = ?", (*cols.values(), iid))

    def _log(self, iid: str, msg: str, level: str = "info") -> None:
        def m(data: dict[str, Any]) -> None:
            data["log"].append({"t": round(time.time() - data["t0"], 2), "level": level, "msg": msg})
            del data["log"][:-200]
        self._update(iid, m)

    def _step(self, iid: str, step_id: str, state: str, detail: str | None = None) -> None:
        def m(data: dict[str, Any]) -> None:
            for step in data["steps"]:
                if step["id"] == step_id:
                    step["state"] = state
                    if detail is not None:
                        step["detail"] = detail
        self._update(iid, m)

    def _active_allocations(self, exclude: str | None = None) -> list[dict[str, Any]]:
        rows = self.db.query(
            f"SELECT id, data FROM instances WHERE status IN ({','.join('?' * len(ACTIVE))})", ACTIVE)
        return [json.loads(r["data"]).get("alloc") or {} for r in rows if r["id"] != exclude]

    # --- views -----------------------------------------------------------------------------------------
    def view(self, row: dict[str, Any]) -> dict[str, Any]:
        data = row["data"]
        lab = self.catalog.get(row["lab"])
        return {
            "id": row["id"],
            "lab": row["lab"],
            "labName": lab.manifest.get("name", row["lab"]) if lab else row["lab"],
            "labVersion": row["lab_version"],
            "category": lab.manifest.get("category") if lab else None,
            "variant": row["variant"],
            "status": row["status"],
            "steps": data["steps"],
            "log": data["log"],
            "error": row["error"],
            "createdAt": row["created_at"],
            "readyAt": row["ready_at"],
            "stoppedAt": row["stopped_at"],
            "network": data.get("network"),
            "access": data.get("access", []) if row["status"] == "running" else [],
            "images": data.get("images", []),
            "lint": data.get("lint", []),
        }

    def list(self) -> list[dict[str, Any]]:
        rows = self.db.query("SELECT id FROM instances ORDER BY created_at DESC, rowid DESC LIMIT 100")
        return [self.view(self._row(r["id"])) for r in rows]

    def get(self, iid: str) -> dict[str, Any] | None:
        row = self._row(iid)
        return self.view(row) if row else None

    def active_count(self) -> int:
        return len(self._active_allocations())

    def ports_in_use(self) -> int:
        return sum(len(a.get("ports", {})) for a in self._active_allocations())

    # --- launch ----------------------------------------------------------------------------------------
    def _new_id(self) -> str:
        while True:
            iid = "".join(secrets.choice(ID_ALPHABET) for _ in range(6))
            if iid[0].isalpha() and self.db.one("SELECT 1 FROM instances WHERE id = ?", (iid,)) is None:
                return iid

    def create(self, lab_id: str, variant: str | None, owner: str) -> dict[str, Any]:
        lab = self.catalog.get(lab_id)
        if lab is None:
            raise KeyError(lab_id)
        if lab.error:
            raise LaunchRefused(lab.error)
        variant = variant or lab.default_variant()
        if lab.variant(variant) is None:
            raise LaunchRefused(f"{lab_id} has no variant {variant!r}")
        for _svc, ref in lab.images:
            if not self.docker.image_digest(ref):
                raise LaunchRefused(f"image {ref} isn't built — run .\\iav.ps1 labs build {lab_id}")
        if not self.docker.image_digest(self.s.sidecar_image):
            raise LaunchRefused(f"sidecar image {self.s.sidecar_image} isn't built — run .\\iav.ps1 up")
        iid = self._new_id()
        now = iso(utcnow())
        data = {
            "t0": time.time(),
            "steps": [{"id": sid, "label": label, "state": "pending", "detail": ""} for sid, label in LAUNCH_STEPS],
            "log": [],
            "alloc": {},
            "access": [],
            "images": [],
        }
        self.db.execute(
            "INSERT INTO instances (id, lab, lab_version, variant, owner, status, created_at, updated_at, data) "
            "VALUES (?, ?, ?, ?, ?, 'starting', ?, ?, ?)",
            (iid, lab.id, lab.version, variant, owner, now, now, json.dumps(data)))
        self.db.audit(owner, "instance.launch", f"{iid} {lab.id}@{lab.version} {variant}")
        threading.Thread(target=self._launch, args=(iid, lab, variant, owner), name=f"launch-{iid}",
                         daemon=True).start()
        return self.get(iid)

    def _launch(self, iid: str, lab: Lab, variant: str, owner: str) -> None:
        project = f"iav-{iid}"
        work = os.path.join(self.s.work_dir, iid)
        current = "prepare"
        interp_env = {k: v for k, v in variant_env(lab, variant, iid).items() if k.startswith("IAV_")}
        try:
            os.makedirs(work, mode=0o700, exist_ok=True)
            self._step(iid, "prepare", "active", "Reading the lab and pinning images")
            self._log(iid, f"lab.yaml valid against iav.lab.v1 ({lab.id} {lab.version}, variant {variant})")
            r = self.docker.compose(project, ["config", "--format", "json"], files=[lab.compose_path],
                                    project_dir=lab.dir, extra_env=interp_env)
            if r.code != 0:
                raise LaunchError(f"docker compose config failed: {_tail(r.stderr)}")
            lab_cfg = json.loads(r.stdout)
            label_errors = linter.errors(linter.lint_lab_labels(lab_cfg))
            if label_errors:
                raise LaunchError("; ".join(f"{f.rule} {f.service or ''}: {f.message}" for f in label_errors))

            digests: dict[str, str] = {}
            for name, svc in (lab_cfg.get("services") or {}).items():
                ref = svc.get("image")
                digest = self.docker.image_digest(ref, max_age=0) if ref else None
                if not digest:
                    raise LaunchError(f"service {name}: image {ref or '(none)'} isn't built — "
                                      f"run .\\iav.ps1 labs build {lab.id}")
                digests[name] = digest
            sidecar_ref = self.docker.image_digest(self.s.sidecar_image, max_age=0)
            images = [{"service": n, "ref": d} for n, d in digests.items()]
            self._log(iid, f"{len(digests)} image(s) resolved to local digests; no pulls")

            exposed = [s for s in lab.manifest.get("services", [])
                       if s.get("expose") in ("proxy", "tcp") and s.get("name") in digests]
            if exposed and not sidecar_ref:
                raise LaunchError(f"sidecar image {self.s.sidecar_image} isn't built — run .\\iav.ps1 up")
            if exposed:
                images.append({"service": SIDECAR, "ref": sidecar_ref})
            lab_networks = list((lab_cfg.get("networks") or {}).keys())

            with self.alloc_lock:
                others = self._active_allocations(exclude=iid)
                taken_subnets = self.docker.network_subnets() + [s for a in others for s in a.get("subnets", {}).values()]
                chosen = allocate_subnets(self.s.subnet_pool, self.s.subnet_prefix, taken_subnets, len(lab_networks))
                subnets = dict(zip(lab_networks, chosen))
                sidecar_ip = None
                if exposed:
                    taken_ips = (self.docker.network_ips(self.s.edge_network) + [self.s.traefik_edge_ip]
                                 + [a["edge_ip"] for a in others if a.get("edge_ip")])
                    sidecar_ip = allocate_ip(self.s.edge_subnet, taken_ips, self.s.sidecar_first_host)
                taken_ports = [p for a in others for p in a.get("ports", {}).values()]
                ports = allocate_ports(self.s.port_first, self.s.port_last, taken_ports, len(exposed))
                alloc = {"subnets": subnets, "edge_ip": sidecar_ip,
                         "ports": {s["name"]: p for s, p in zip(exposed, ports)}}
                net_name = f"{project}_{lab_networks[0]}" if lab_networks else None
                network = {"name": net_name, "subnet": chosen[0] if chosen else None, "internal": True}

                def m(data: dict[str, Any]) -> None:
                    data["alloc"] = alloc
                    data["images"] = images
                    data["network"] = network
                self._update(iid, m)

            forwards = [
                Forward(SIDECAR_BASE_PORT + i, s["name"], int(s["port"]), ports[i], s.get("protocol", "tcp"),
                        s.get("expose", "tcp"))
                for i, s in enumerate(exposed)
            ]
            self._update(iid, lambda d: d.__setitem__("forwards", [asdict(f) for f in forwards]))
            detail = ", ".join(f"{n} {sn}" for n, sn in subnets.items())
            if sidecar_ip:
                detail += f"; sidecar {sidecar_ip}; port{'s' if len(ports) > 1 else ''} {', '.join(map(str, ports))}"
            self._log(iid, f"allocated {detail}")
            self._step(iid, "prepare", "done", f"{len(digests)} image(s) pinned; {detail}")

            current = "lint"
            self._step(iid, "lint", "active", "Linting the normalised compose output")
            doc = build_override(instance_id=iid, lab=lab, lab_config=lab_cfg, variant=variant, owner=owner,
                                 subnets=subnets, digests=digests, sidecar_ip=sidecar_ip,
                                 sidecar_ref=sidecar_ref, forwards=forwards, settings=self.s)
            override_path = os.path.join(work, "override.yaml")
            _write_private(override_path, dump(doc))
            r = self.docker.compose(project, ["config", "--format", "json"],
                                    files=[lab.compose_path, override_path], project_dir=lab.dir,
                                    extra_env=interp_env)
            if r.code != 0:
                raise LaunchError(f"docker compose config (with override) failed: {_tail(r.stderr)}")
            merged = json.loads(r.stdout)
            findings = linter.lint_normalised(merged, edge_network=self.s.edge_network)
            errs = linter.errors(findings)
            warns = [f for f in findings if f.severity == "warn"]
            self._update(iid, lambda d: d.__setitem__("lint", [f.as_dict() for f in findings]))
            for f in findings:
                self._log(iid, f"lint {f.severity} {f.rule} {f.service or '-'}: {f.message}",
                          "error" if f.severity == "error" else "info")
            if errs:
                raise LaunchError(f"linter found {len(errs)} error(s): "
                                  + "; ".join(f"{f.rule} {f.service or '-'}: {f.message}" for f in errs[:4]))
            self._step(iid, "lint", "done", f"0 errors, {len(warns)} warning(s) on the normalised output")

            current = "start"
            normalised_path = os.path.join(work, "compose.json")
            _write_private(normalised_path, json.dumps(escape_dollars(merged)))
            self._step(iid, "start", "active", "docker compose up -d (the linted document)")
            r = self.docker.compose(project, ["up", "-d", "--no-build", "--pull", "never", "--remove-orphans"],
                                    files=[normalised_path], project_dir=work)
            for path in (override_path, normalised_path):   # they will carry flags from 1B on
                os.remove(path)
            if r.code != 0:
                raise LaunchError(f"docker compose up failed: {_tail(r.stderr)}")
            count = len(merged.get("services") or {})
            self._log(iid, f"{count} container(s) created on {network['name']} (internal)")
            self._step(iid, "start", "done", f"{count} container(s) started")

            current = "healthy"
            self._step(iid, "healthy", "active", "Waiting for healthchecks")
            self._wait_healthy(iid, project, count)
            self._step(iid, "healthy", "done", "All healthchecks pass")

            current = "ready"
            self._step(iid, "ready", "active", "Writing routes")
            if sidecar_ip:
                self.routes.write_instance(iid, sidecar_ip, forwards)
                try:
                    self.routes.wait_loaded(iid, forwards)
                except TimeoutError as exc:
                    raise LaunchError(str(exc)) from None
                self._log(iid, f"Traefik loaded {len(self.routes.router_names(iid, forwards))} route(s)")
            access = self._access(iid, forwards)
            self._update(iid, lambda d: d.__setitem__("access", access), status="running",
                         ready_at=iso(utcnow()))
            self._step(iid, "ready", "done", "Traefik routes loaded; reachable on 127.0.0.1")
            self._log(iid, "ready")
        except (LaunchError, DockerError, CapacityError, ValueError) as exc:
            self._fail(iid, project, current, str(exc))
        except Exception as exc:  # noqa: BLE001 — never leave a half-started project behind
            log.exception("launch %s crashed", iid)
            self._fail(iid, project, current, f"unexpected error ({type(exc).__name__}); see the API log")
        finally:
            shutil.rmtree(work, ignore_errors=True)

    def _wait_healthy(self, iid: str, project: str, expected: int) -> None:
        deadline = time.monotonic() + self.s.health_timeout
        last: dict[str, str] = {}
        while True:
            containers = self.docker.project_containers(project)
            states = {c.get("Names", "?"): _health(c) for c in containers}
            for name, state in states.items():
                if last.get(name) != state:
                    self._log(iid, f"{name}: {state}")
            last = states
            bad = {n: s for n, s in states.items() if s in ("exited", "unhealthy")}
            if bad:
                raise LaunchError("; ".join(f"{n} is {s}" for n, s in bad.items()))
            if len(states) >= expected and all(s in ("healthy", "none") for s in states.values()):
                return
            if time.monotonic() > deadline:
                waiting = ", ".join(n for n, s in states.items() if s != "healthy") or "containers"
                raise LaunchError(f"timed out after {self.s.health_timeout}s waiting for {waiting}")
            time.sleep(1)

    def _access(self, iid: str, forwards: list[Forward]) -> list[dict[str, Any]]:
        bind = self.s.bind
        out = []
        for f in forwards:
            http = f.protocol == "http"
            browser = None
            if http and f.expose == "proxy":
                port = "" if self.s.labs_http_port == 80 else f":{self.s.labs_http_port}"
                browser = f"http://{iid}-{f.service}.{self.s.lab_domain}{port}/"
            out.append({
                "service": f.service,
                "protocol": f.protocol,
                "expose": f.expose,
                "hostPort": f.host_port,
                "tcp": f"{bind}:{f.host_port}",
                "toolUrl": f"http://{bind}:{f.host_port}/" if http else None,
                "browserUrl": browser,
                "inNetwork": f"http://{f.service}:{f.port}/" if http else f"{f.service}:{f.port}",
            })
        return out

    def _fail(self, iid: str, project: str, step: str, message: str) -> None:
        self._log(iid, message, "error")
        self._step(iid, step, "failed")
        self.routes.remove_instance(iid)
        try:
            r = self.docker.compose(project, ["down", "-v", "--remove-orphans", "--timeout", "5"])
            self._log(iid, "cleaned up (docker compose down -v)" if r.code == 0
                      else f"cleanup failed: {_tail(r.stderr)}", "info" if r.code == 0 else "error")
        except DockerError as exc:
            self._log(iid, f"cleanup failed: {exc}", "error")
        self._update(iid, status="failed", error=message, stopped_at=iso(utcnow()))
        self.db.audit(None, "instance.failed", f"{iid}: {message[:200]}")

    # --- stop ------------------------------------------------------------------------------------------
    def stop(self, iid: str, actor: str) -> dict[str, Any]:
        with self.db.lock:
            row = self._row(iid)
            if row is None:
                raise KeyError(iid)
            if row["status"] not in ("running", "stopping"):
                raise LaunchRefused(f"instance {iid} is {row['status']}; only running instances can be stopped")

            def m(data: dict[str, Any]) -> None:
                if not any(s["id"] == "stop" for s in data["steps"]):
                    data["steps"].append({"id": "stop", "label": "Stop and clean up", "state": "active",
                                          "detail": "docker compose down -v"})
            self._update(iid, m, status="stopping", error=None)
        self.db.audit(actor, "instance.stop", iid)
        threading.Thread(target=self._stop, args=(iid,), name=f"stop-{iid}", daemon=True).start()
        return self.get(iid)

    def _stop(self, iid: str) -> None:
        project = f"iav-{iid}"
        self.routes.remove_instance(iid)
        self._log(iid, "routes removed")
        try:
            r = self.docker.compose(project, ["down", "-v", "--remove-orphans", "--timeout", "5"])
        except DockerError as exc:
            r = None
            err = str(exc)
        else:
            err = _tail(r.stderr) if r.code != 0 else ""
        if r is not None and r.code == 0:
            self._log(iid, "containers, network and volumes removed")
            self._step(iid, "stop", "done", "Containers, network and volumes removed")
            self._update(iid, status="stopped", stopped_at=iso(utcnow()))
        else:
            self._log(iid, f"stop failed: {err}", "error")
            self._step(iid, "stop", "failed", err)
            self._update(iid, error=f"stop failed: {err}")  # stays 'stopping'; Stop can be retried

    # --- startup ---------------------------------------------------------------------------------------
    def startup_reconcile(self) -> None:
        """Minimal reconciliation at API start (the reaper and orphan review arrive in 1B)."""
        for row in self.db.query("SELECT id, status FROM instances WHERE status IN ('starting', 'stopping', 'running')"):
            iid, status = row["id"], row["status"]
            project = f"iav-{iid}"
            try:
                if status == "starting":
                    self._fail(iid, project, "start", "the API restarted during the launch")
                elif status == "stopping":
                    self._stop(iid)
                else:
                    containers = self.docker.project_containers(project)
                    if not containers or any(_health(c) == "exited" for c in containers):
                        self.routes.remove_instance(iid)
                        self.docker.compose(project, ["down", "-v", "--remove-orphans", "--timeout", "5"])
                        self._log(iid, "containers were gone or stopped when the API started (Docker restart?)",
                                  "error")
                        self._update(iid, status="stopped", stopped_at=iso(utcnow()),
                                     error="stopped outside IAV (host or Docker restart)")
                    else:
                        data = self._row(iid)["data"]
                        alloc = data.get("alloc") or {}
                        forwards = [Forward(**f) for f in data.get("forwards", [])]
                        if alloc.get("edge_ip") and forwards:
                            self.routes.write_instance(iid, alloc["edge_ip"], forwards)
            except DockerError as exc:
                log.warning("reconcile %s: %s", iid, exc)


def _write_private(path: str, text: str) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
