"""Instance lifecycle: launch, reset, extend and stop run in background threads; state lives in SQLite.

Launch (lab-format §3.2): normalise the lab → pin image digests → capacity guard and allocation (subnets, a
sidecar edge address, host ports) → generate the override (with per-instance HMAC flags) → normalise lab +
variant + override → lint (stage N) → `up` **that exact normalised document** → wait for healthchecks →
write Traefik routes. Any failure tears the project down.

The reaper (every IAV_REAPER_INTERVAL s) stops expired instances, warns 5 minutes ahead, refreshes health and
builds the reconcile report — which is for review only: nothing it finds is ever deleted.
"""

from __future__ import annotations

import ipaddress
import json
import logging
import os
import secrets
import shutil
import threading
import time
from dataclasses import asdict
from datetime import timedelta
from typing import Any, Callable

from . import flags as flags_mod
from . import linter
from .config import Settings
from .db import DB, iso, parse_iso, utcnow
from .dockercli import Docker, DockerError
from .events import EventBus
from .labs import Lab, LabCatalog
from .netalloc import CapacityError, allocate_ip, allocate_ports, allocate_subnets
from .override import SIDECAR, Forward, build_override, dump, required_memory_mib, variant_env
from .traefik import Routes

log = logging.getLogger("iav.instances")

ACTIVE = ("starting", "running", "stopping", "resetting")
ID_ALPHABET = "abcdefghijklmnopqrstuvwxyz234567"
LAUNCH_STEPS = [
    ("prepare", "Prepare"),
    ("lint", "Validate and lint"),
    ("start", "Start"),
    ("healthy", "Healthy"),
    ("ready", "Ready"),
]
RESET_STEPS = [
    ("reset", "Reset"),
    ("lint", "Validate and lint"),
    ("start", "Start"),
    ("healthy", "Healthy"),
    ("ready", "Ready"),
]
SIDECAR_BASE_PORT = 9000


class LaunchError(Exception):
    pass


class LaunchRefused(Exception):
    """The request can't start (bad lab, image not built, capacity, wrong state). Maps to HTTP 409."""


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


def _service_of(container: dict[str, Any]) -> str:
    labels = container.get("LabelMap") or {}
    if labels.get("com.docker.compose.service"):
        return labels["com.docker.compose.service"]
    raw = str(container.get("Labels") or "")
    for part in raw.split(","):
        key, _, value = part.partition("=")
        if key == "com.docker.compose.service":
            return value
    return str(container.get("Names", "?"))


def read_mem_available_mib(path: str = "/proc/meminfo") -> int | None:
    """The engine's available memory. Inside iav-api this is the Docker VM's (Docker Desktop) or the host's
    kernel view — /proc/meminfo isn't namespaced — so no INFO grant is needed for the capacity guard."""
    try:
        with open(path, encoding="ascii") as fh:
            for line in fh:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) // 1024
    except (OSError, ValueError, IndexError):
        return None
    return None


def lab_raw_services(lab: Lab) -> dict[str, Any]:
    """The lab's own compose.yaml services (raw), for capacity estimates before `config` runs."""
    try:
        import yaml
        with open(lab.compose_path, encoding="utf-8") as fh:
            return (yaml.safe_load(fh) or {}).get("services") or {}
    except Exception:  # noqa: BLE001
        return {}


def lab_network_names(lab: Lab) -> list[str]:
    """Networks a lab will create, from its raw compose.yaml (for the capacity guard, before `config`)."""
    try:
        import yaml
        with open(lab.compose_path, encoding="utf-8") as fh:
            doc = yaml.safe_load(fh) or {}
    except Exception:  # noqa: BLE001
        return ["default"]
    names = list((doc.get("networks") or {}).keys())
    if any(not (svc or {}).get("networks") for svc in (doc.get("services") or {}).values()) and "default" not in names:
        names.append("default")
    return names or ["default"]


class InstanceManager:
    def __init__(self, settings: Settings, db: DB, docker: Docker, catalog: LabCatalog, routes: Routes,
                 bus: EventBus | None = None, flag_secret: bytes = b"") -> None:
        self.s = settings
        self.db = db
        self.docker = docker
        self.catalog = catalog
        self.routes = routes
        self.bus = bus or EventBus()
        self.flag_secret = flag_secret
        self.alloc_lock = threading.Lock()
        self.reconcile_report: dict[str, Any] = {"checkedAt": None, "items": []}
        self.reaper_last_run: str | None = None
        self.system_view: Callable[[], dict[str, Any]] | None = None
        self._stop_event = threading.Event()
        self._threads: list[threading.Thread] = []
        self._image_volumes: dict[str, dict[str, list[str]]] = {}

    # --- persistence -----------------------------------------------------------------------------------
    def _row(self, iid: str) -> dict[str, Any] | None:
        row = self.db.one("SELECT * FROM instances WHERE id = ?", (iid,))
        if row is None:
            return None
        out = dict(row)
        out["data"] = json.loads(out["data"])
        return out

    def _update(self, iid: str, mutate=None, publish: bool = True, **cols: Any) -> None:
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
        if publish:
            self._publish(iid)

    def _publish(self, iid: str) -> None:
        if self.bus.subscribers:
            view = self.get(iid)
            if view is not None:
                self.bus.publish("instance", view)

    def _publish_system(self) -> None:
        if self.bus.subscribers and self.system_view is not None:
            try:
                self.bus.publish("system", self.system_view())
            except Exception:  # noqa: BLE001 — Docker unreachable etc.
                pass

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
        ttl = data.get("ttl") or {}
        expires = parse_iso(row.get("expires_at"))
        expiring = bool(row["status"] == "running" and expires
                        and expires - utcnow() <= timedelta(minutes=self.s.ttl_warn_minutes))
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
            "expiresAt": row.get("expires_at"),
            "ttl": {
                "defaultMinutes": ttl.get("default"),
                "maxMinutes": ttl.get("max"),
                "extendMinutes": self.s.ttl_extend_minutes,
                "latestExpiry": ttl.get("latest"),
            },
            "expiring": expiring,
            "stopReason": row.get("stop_reason"),
            "resets": data.get("resets", 0),
            "health": data.get("health", {}) if row["status"] in ("running", "resetting", "starting") else {},
            "flags": [{k: f.get(k) for k in ("id", "points", "location")}
                      for f in (lab.manifest.get("flags", []) if lab else [])],
            "network": data.get("network"),
            "access": data.get("access", []) if row["status"] == "running" else [],
            "images": data.get("images", []),
            "lint": data.get("lint", []),
            "run": data.get("run"),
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

    # --- capacity --------------------------------------------------------------------------------------
    def capacity(self, docker_subnets: list[str] | None = None, edge_ips: list[str] | None = None) -> dict[str, Any]:
        allocs = self._active_allocations()
        try:
            if docker_subnets is None:
                docker_subnets = self.docker.network_subnets()
            if edge_ips is None:
                edge_ips = self.docker.network_ips(self.s.edge_network)
        except DockerError:
            docker_subnets, edge_ips = docker_subnets or [], edge_ips or []
        taken = [ipaddress.IPv4Network(t, strict=False)
                 for t in docker_subnets + [s for a in allocs for s in a.get("subnets", {}).values()]]
        pool = ipaddress.IPv4Network(self.s.subnet_pool)
        free_subnets = sum(1 for cand in pool.subnets(new_prefix=self.s.subnet_prefix)
                           if not any(cand.overlaps(t) for t in taken))
        edge = ipaddress.IPv4Network(self.s.edge_subnet)
        busy_ips = set(edge_ips) | {self.s.traefik_edge_ip} | {a["edge_ip"] for a in allocs if a.get("edge_ip")}
        free_edge = sum(1 for off in range(self.s.sidecar_first_host, edge.num_addresses - 1)
                        if str(ipaddress.IPv4Address(int(edge.network_address) + off)) not in busy_ips)
        used_ports = {p for a in allocs for p in a.get("ports", {}).values()}
        free_ports = sum(1 for p in range(self.s.port_first, self.s.port_last + 1) if p not in used_ports)
        return {
            "maxInstances": self.s.max_instances,
            "activeInstances": len(allocs),
            "freeSubnets": free_subnets,
            "freeEdgeAddresses": free_edge,
            "freePorts": free_ports,
            "memAvailableMiB": read_mem_available_mib(self.s.meminfo_path),
            "memHeadroomMiB": self.s.mem_headroom_mib,
        }

    def check_capacity(self, lab: Lab) -> None:
        """Refuse a launch up front, with a message naming the limit (roadmap 1B: capacity guard)."""
        cap = self.capacity()
        if cap["activeInstances"] >= cap["maxInstances"]:
            plural = "" if cap["maxInstances"] == 1 else "s"
            raise LaunchRefused(f"IAV is at its limit of {cap['maxInstances']} running instance{plural} "
                                "(IAV_MAX_INSTANCES). Stop an instance first.")
        exposed = [s for s in lab.manifest.get("services", []) if s.get("expose") in ("proxy", "tcp")]
        networks = lab_network_names(lab)
        if cap["freeSubnets"] < len(networks):
            raise LaunchRefused(f"No free /{self.s.subnet_prefix} left in {self.s.subnet_pool} (IAV_SUBNET_POOL) "
                                f"for this lab's {len(networks)} network(s). Stop an instance first.")
        if exposed and cap["freeEdgeAddresses"] < 1:
            raise LaunchRefused(f"No free sidecar address left on {self.s.edge_network} ({self.s.edge_subnet}). "
                                "Stop an instance first.")
        if cap["freePorts"] < len(exposed):
            raise LaunchRefused(f"Not enough free ports in {self.s.port_first}-{self.s.port_last} for this lab's "
                                f"{len(exposed)} exposed service(s). Stop an instance first.")
        raw_services = lab_raw_services(lab)
        image_volumes: dict[str, list[str]] = {}
        for svc_name, ref in lab.images:
            try:
                image_volumes[svc_name] = self.docker.image_volumes(ref)
            except DockerError:
                image_volumes[svc_name] = []
        limits, tmpfs = required_memory_mib(lab, [n for n, _ in lab.images], bool(exposed), raw_services,
                                            image_volumes)
        need = limits + tmpfs
        avail = cap["memAvailableMiB"]
        if avail is not None and avail < need + self.s.mem_headroom_mib:
            raise LaunchRefused(f"Not enough free memory: this lab needs {limits} MiB of container limits plus {tmpfs} "
                                f"MiB of tmpfs, plus {self.s.mem_headroom_mib} MiB headroom (IAV_MEM_HEADROOM_MIB), "
                                f"and {avail} MiB is available. Stop an instance or give Docker more memory.")

    # --- launch ----------------------------------------------------------------------------------------
    def _new_id(self) -> str:
        while True:
            iid = "".join(secrets.choice(ID_ALPHABET) for _ in range(6))
            if iid[0].isalpha() and self.db.one("SELECT 1 FROM instances WHERE id = ?", (iid,)) is None:
                return iid

    def create(self, lab_id: str, variant: str | None, owner: str, ttl_minutes: int | None = None,
               run: str | None = None) -> dict[str, Any]:
        lab = self.catalog.get(lab_id)
        if lab is None:
            raise KeyError(lab_id)
        if lab.error:
            raise LaunchRefused(lab.error)
        variant = variant or lab.default_variant()
        if lab.variant(variant) is None:
            raise LaunchRefused(f"{lab_id} has no variant {variant!r}")
        ttl_default, ttl_max = lab.ttl_minutes(self.s.ttl_max_minutes)
        ttl = ttl_minutes if ttl_minutes is not None else ttl_default
        if not self.s.ttl_min_minutes <= ttl <= ttl_max:
            raise ValueError(f"ttlMinutes must be between {self.s.ttl_min_minutes} and {ttl_max} for this lab")
        for _svc, ref in lab.images:
            if not self.docker.image_digest(ref):
                raise LaunchRefused(f"image {ref} isn't built — run .\\iav.ps1 labs build {lab_id}")
        if not self.docker.image_digest(self.s.sidecar_image):
            raise LaunchRefused(f"sidecar image {self.s.sidecar_image} isn't built — run .\\iav.ps1 up")
        self.check_capacity(lab)
        iid = self._new_id()
        now = iso(utcnow())
        data = {
            "t0": time.time(),
            "steps": [{"id": sid, "label": label, "state": "pending", "detail": ""} for sid, label in LAUNCH_STEPS],
            "log": [],
            "alloc": {},
            "access": [],
            "images": [],
            "health": {},
            "resets": 0,
            "ttl": {"default": ttl_default, "max": ttl_max, "requested": ttl, "latest": None},
            "run": run,
        }
        self.db.execute(
            "INSERT INTO instances (id, lab, lab_version, variant, owner, status, created_at, updated_at, data) "
            "VALUES (?, ?, ?, ?, ?, 'starting', ?, ?, ?)",
            (iid, lab.id, lab.version, variant, owner, now, now, json.dumps(data)))
        self.db.audit(owner, "instance.launch", f"{iid} {lab.id}@{lab.version} {variant} ttl={ttl}m")
        self._publish(iid)
        self._publish_system()
        threading.Thread(target=self._launch, args=(iid, lab, variant, owner), name=f"launch-{iid}",
                         daemon=True).start()
        return self.get(iid)

    def _resolve(self, iid: str, lab: Lab, variant: str, project: str,
                 interp_env: dict[str, str]) -> tuple[dict[str, Any], dict[str, str], str | None, list, list]:
        """Normalise the lab (+ variant file), check its labels and pin every image to a local digest."""
        r = self.docker.compose(project, ["config", "--format", "json"], files=lab.compose_files(variant),
                                project_dir=lab.dir, extra_env=interp_env)
        if r.code != 0:
            raise LaunchError(f"docker compose config failed: {_tail(r.stderr)}")
        lab_cfg = json.loads(r.stdout)
        label_errors = linter.errors(linter.lint_lab_labels(lab_cfg))
        if label_errors:
            raise LaunchError("; ".join(f"{f.rule} {f.service or ''}: {f.message}" for f in label_errors))
        digests: dict[str, str] = {}
        image_volumes: dict[str, list[str]] = {}
        for name, svc in (lab_cfg.get("services") or {}).items():
            ref = svc.get("image")
            digest = self.docker.image_digest(ref, max_age=0) if ref else None
            if not digest:
                raise LaunchError(f"service {name}: image {ref or '(none)'} isn't built — "
                                  f"run .\\iav.ps1 labs build {lab.id}")
            digests[name] = digest
            image_volumes[name] = self.docker.image_volumes(digest)
        self._image_volumes[iid] = image_volumes
        sidecar_ref = self.docker.image_digest(self.s.sidecar_image, max_age=0)
        images = [{"service": n, "ref": d} for n, d in digests.items()]
        exposed = [s for s in lab.manifest.get("services", [])
                   if s.get("expose") in ("proxy", "tcp") and s.get("name") in digests]
        if exposed and not sidecar_ref:
            raise LaunchError(f"sidecar image {self.s.sidecar_image} isn't built — run .\\iav.ps1 up")
        if exposed:
            images.append({"service": SIDECAR, "ref": sidecar_ref})
        self._log(iid, f"{len(digests)} image(s) resolved to local digests; no pulls")
        return lab_cfg, digests, sidecar_ref, exposed, images

    def _launch(self, iid: str, lab: Lab, variant: str, owner: str) -> None:
        project = f"iav-{iid}"
        work = os.path.join(self.s.work_dir, iid)
        current = "prepare"
        interp_env = {k: v for k, v in variant_env(lab, variant, iid).items() if k.startswith("IAV_")}
        try:
            os.makedirs(work, mode=0o700, exist_ok=True)
            self._step(iid, "prepare", "active", "Reading the lab and pinning images")
            self._log(iid, f"lab.yaml valid against iav.lab.v1; linter stages R and M passed ({lab.id} "
                           f"{lab.version}, variant {variant})")
            lab_cfg, digests, sidecar_ref, exposed, images = self._resolve(iid, lab, variant, project, interp_env)
            lab_networks = list((lab_cfg.get("networks") or {}).keys())

            with self.alloc_lock:
                others = self._active_allocations(exclude=iid)
                if len(others) >= self.s.max_instances:
                    raise CapacityError(f"IAV is at its limit of {self.s.max_instances} running instances "
                                        "(IAV_MAX_INSTANCES)")
                taken_subnets = self.docker.network_subnets() + [
                    s for a in others for s in a.get("subnets", {}).values()]
                chosen = allocate_subnets(self.s.subnet_pool, self.s.subnet_prefix, taken_subnets, len(lab_networks))
                subnets = dict(zip(lab_networks, chosen, strict=True))
                sidecar_ip = None
                if exposed:
                    taken_ips = (self.docker.network_ips(self.s.edge_network) + [self.s.traefik_edge_ip]
                                 + [a["edge_ip"] for a in others if a.get("edge_ip")])
                    sidecar_ip = allocate_ip(self.s.edge_subnet, taken_ips, self.s.sidecar_first_host)
                taken_ports = [p for a in others for p in a.get("ports", {}).values()]
                ports = allocate_ports(self.s.port_first, self.s.port_last, taken_ports, len(exposed))
                alloc = {"subnets": subnets, "edge_ip": sidecar_ip,
                         "ports": {s["name"]: p for s, p in zip(exposed, ports, strict=True)}}
                first_net = "default" if "default" in lab_networks else (lab_networks[0] if lab_networks else None)
                network = {"name": f"{project}_{first_net}" if first_net else None,
                           "subnet": subnets.get(first_net) if first_net else None, "internal": True}
                forwards = [
                    Forward(SIDECAR_BASE_PORT + i, s["name"], int(s["port"]), ports[i], s.get("protocol", "tcp"),
                            s.get("expose", "tcp"))
                    for i, s in enumerate(exposed)
                ]

                def m(data: dict[str, Any]) -> None:
                    data["alloc"] = alloc
                    data["images"] = images
                    data["network"] = network
                    data["forwards"] = [asdict(f) for f in forwards]
                self._update(iid, m)
            self._publish_system()
            detail = ", ".join(f"{n} {sn}" for n, sn in subnets.items())
            if sidecar_ip:
                detail += f"; sidecar {sidecar_ip}; port{'s' if len(ports) > 1 else ''} {', '.join(map(str, ports))}"
            self._log(iid, f"allocated {detail}")
            self._step(iid, "prepare", "done", f"{len(digests)} image(s) pinned; {detail}")
            self._bring_up(iid, lab, variant, owner, project, work, interp_env, lab_cfg, digests, sidecar_ref,
                           subnets, sidecar_ip, forwards, network)
        except _StepFailed as exc:
            self._fail(iid, project, exc.step, exc.message)
        except (LaunchError, DockerError, CapacityError, ValueError) as exc:
            self._fail(iid, project, current, str(exc))
        except Exception as exc:  # noqa: BLE001 — never leave a half-started project behind
            log.exception("launch %s crashed", iid)
            self._fail(iid, project, current, f"unexpected error ({type(exc).__name__}); see the API log")
        finally:
            shutil.rmtree(work, ignore_errors=True)

    def _bring_up(self, iid: str, lab: Lab, variant: str, owner: str, project: str, work: str,
                  interp_env: dict[str, str], lab_cfg: dict[str, Any], digests: dict[str, str],
                  sidecar_ref: str | None, subnets: dict[str, str], sidecar_ip: str | None,
                  forwards: list[Forward], network: dict[str, Any]) -> None:
        """lint → start → healthy → ready. Shared by launch and reset. Raises _StepFailed."""
        current = "lint"
        try:
            self._step(iid, "lint", "active", "Linting the normalised compose output")
            flag_values = {f["id"]: flags_mod.derive(self.flag_secret, iid, f["id"])
                           for f in lab.manifest.get("flags", [])}
            doc = build_override(instance_id=iid, lab=lab, lab_config=lab_cfg, variant=variant, owner=owner,
                                 subnets=subnets, digests=digests, sidecar_ip=sidecar_ip,
                                 sidecar_ref=sidecar_ref, forwards=forwards, settings=self.s, flags=flag_values,
                                 image_volumes=self._image_volumes.pop(iid, {}))
            del flag_values
            override_path = os.path.join(work, "override.yaml")
            _write_private(override_path, dump(doc))
            r = self.docker.compose(project, ["config", "--format", "json"],
                                    files=[*lab.compose_files(variant), override_path], project_dir=lab.dir,
                                    extra_env=interp_env)
            os.remove(override_path)  # it carries the flags
            if r.code != 0:
                raise LaunchError(f"docker compose config (with override) failed: {_tail(r.stderr)}")
            merged = json.loads(r.stdout)
            # Release mode for L-N12: the override pins every image (lab and sidecar) to its local digest.
            findings = linter.lint_normalised(merged, edge_network=self.s.edge_network,
                                              declared=lab.declared_security())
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
            del merged
            self._step(iid, "start", "active", "docker compose up -d (the linted document)")
            r = self.docker.compose(project, ["up", "-d", "--no-build", "--pull", "never", "--remove-orphans"],
                                    files=[normalised_path], project_dir=work)
            os.remove(normalised_path)  # it carries the flags
            if r.code != 0:
                raise LaunchError(f"docker compose up failed: {_tail(r.stderr)}")
            count = len(lab_cfg.get("services") or {}) + (1 if forwards else 0)
            self._log(iid, f"{count} container(s) created on {network.get('name')} (internal)")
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
            row = self._row(iid)
            now = utcnow()
            cols: dict[str, Any] = {"status": "running"}
            ttl = (row or {}).get("data", {}).get("ttl") or {}
            if not (row or {}).get("expires_at"):   # first start (a reset keeps the expiry)
                cols.update(ready_at=iso(now),
                            expires_at=iso(now + timedelta(minutes=int(ttl.get("requested") or 120))),
                            warned=0)

                def set_latest(d: dict[str, Any]) -> None:
                    d["access"] = access
                    d["ttl"]["latest"] = iso(now + timedelta(minutes=int(d["ttl"].get("max") or 480)))
                self._update(iid, set_latest, **cols)
            else:
                self._update(iid, lambda d: d.__setitem__("access", access), **cols)
            self._step(iid, "ready", "done", "Traefik routes loaded; reachable on 127.0.0.1")
            self._log(iid, "ready")
        except (LaunchError, DockerError, CapacityError, ValueError) as exc:
            raise _StepFailed(current, str(exc)) from None

    def _wait_healthy(self, iid: str, project: str, expected: int) -> None:
        deadline = time.monotonic() + self.s.health_timeout
        last: dict[str, str] = {}
        while True:
            containers = self.docker.project_containers(project)
            states = {_service_of(c): _health(c) for c in containers}
            for name, state in states.items():
                if last.get(name) != state:
                    self._log(iid, f"{name}: {state}")
            if states != last:
                self._update(iid, lambda d, h=states: d.__setitem__("health", dict(h)))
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
        self._update(iid, status="failed", error=message, stopped_at=iso(utcnow()), stop_reason="failed")
        self.db.audit(None, "instance.failed", f"{iid}: {message[:200]}")
        self._publish_system()

    # --- reset -----------------------------------------------------------------------------------------
    def reset(self, iid: str, actor: str) -> dict[str, Any]:
        with self.db.lock:
            row = self._row(iid)
            if row is None:
                raise KeyError(iid)
            if row["status"] != "running":
                raise LaunchRefused(f"instance {iid} is {row['status']}; only running instances can be reset")
            lab = self.catalog.get(row["lab"])
            if lab is None or lab.error:
                raise LaunchRefused(f"lab {row['lab']} can't be launched now: "
                                    f"{lab.error if lab else 'it is no longer in the catalogue'}")

            def m(data: dict[str, Any]) -> None:
                data["steps"] = [{"id": sid, "label": label, "state": "pending", "detail": ""}
                                 for sid, label in RESET_STEPS]
                data["resets"] = data.get("resets", 0) + 1
                data["health"] = {}
                data["access"] = []
            self._update(iid, m, publish=False, status="resetting", error=None)
        self.db.audit(actor, "instance.reset", iid)
        self._publish(iid)
        threading.Thread(target=self._reset, args=(iid, lab, row["variant"], row["owner"]), name=f"reset-{iid}",
                         daemon=True).start()
        return self.get(iid)

    def _reset(self, iid: str, lab: Lab, variant: str, owner: str) -> None:
        project = f"iav-{iid}"
        work = os.path.join(self.s.work_dir, iid)
        interp_env = {k: v for k, v in variant_env(lab, variant, iid).items() if k.startswith("IAV_")}
        current = "reset"
        try:
            os.makedirs(work, mode=0o700, exist_ok=True)
            self._step(iid, "reset", "active", "docker compose down -v (addresses and ports are kept)")
            self.routes.remove_instance(iid)
            r = self.docker.compose(project, ["down", "-v", "--remove-orphans", "--timeout", "5"])
            if r.code != 0:
                raise LaunchError(f"docker compose down failed: {_tail(r.stderr)}")
            self._log(iid, "reset: containers and volumes removed; addresses and ports kept")
            data = self._row(iid)["data"]
            alloc = data.get("alloc") or {}
            forwards = [Forward(**f) for f in data.get("forwards", [])]
            lab_cfg, digests, sidecar_ref, exposed, images = self._resolve(iid, lab, variant, project, interp_env)
            if [s["name"] for s in exposed] != [f.service for f in forwards] or \
                    set((lab_cfg.get("networks") or {}).keys()) != set((alloc.get("subnets") or {}).keys()):
                raise LaunchError("the lab's services or networks changed since launch; stop it and launch again")
            self._update(iid, lambda d: d.__setitem__("images", images))
            self._step(iid, "reset", "done", "Containers and volumes removed; addresses and ports kept")
            self._bring_up(iid, lab, variant, owner, project, work, interp_env, lab_cfg, digests, sidecar_ref,
                           alloc.get("subnets") or {}, alloc.get("edge_ip"), forwards, data.get("network") or {})
        except _StepFailed as exc:
            self._fail(iid, project, exc.step, exc.message)
        except (LaunchError, DockerError, CapacityError, ValueError) as exc:
            self._fail(iid, project, current, str(exc))
        except Exception as exc:  # noqa: BLE001
            log.exception("reset %s crashed", iid)
            self._fail(iid, project, current, f"unexpected error ({type(exc).__name__}); see the API log")
        finally:
            shutil.rmtree(work, ignore_errors=True)

    # --- extend ----------------------------------------------------------------------------------------
    def extend(self, iid: str, actor: str, minutes: int | None = None) -> dict[str, Any]:
        minutes = minutes or self.s.ttl_extend_minutes
        if not 1 <= minutes <= self.s.ttl_max_minutes:
            raise ValueError(f"minutes must be between 1 and {self.s.ttl_max_minutes}")
        with self.db.lock:
            row = self._row(iid)
            if row is None:
                raise KeyError(iid)
            if row["status"] != "running" or not row.get("expires_at"):
                raise LaunchRefused(f"instance {iid} is {row['status']}; only running instances can be extended")
            expires = parse_iso(row["expires_at"])
            latest = parse_iso((row["data"].get("ttl") or {}).get("latest")) or expires
            if expires >= latest:
                raise LaunchRefused("This instance is already at its lab's maximum lifetime "
                                    f"({(row['data'].get('ttl') or {}).get('max')} minutes from ready).")
            new = min(expires + timedelta(minutes=minutes), latest)
            warned = 1 if new - utcnow() <= timedelta(minutes=self.s.ttl_warn_minutes) else 0
            self._update(iid, publish=False, expires_at=iso(new), warned=warned)
        self.db.audit(actor, "instance.extend", f"{iid} -> {iso(new)}")
        self._log(iid, f"extended until {iso(new)}")
        return self.get(iid)

    # --- stop ------------------------------------------------------------------------------------------
    def stop(self, iid: str, actor: str | None, reason: str = "user") -> dict[str, Any]:
        with self.db.lock:
            row = self._row(iid)
            if row is None:
                raise KeyError(iid)
            if row["status"] not in ("running", "stopping"):
                raise LaunchRefused(f"instance {iid} is {row['status']}; only running instances can be stopped")

            def m(data: dict[str, Any]) -> None:
                if not any(s["id"] == "stop" for s in data["steps"]):
                    label = "Expired: stop and clean up" if reason == "expired" else "Stop and clean up"
                    data["steps"].append({"id": "stop", "label": label, "state": "active",
                                          "detail": "docker compose down -v"})
            self._update(iid, m, publish=False, status="stopping", error=None, stop_reason=reason)
        self.db.audit(actor, "instance.expired" if reason == "expired" else "instance.stop", iid)
        self._publish(iid)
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
            self._publish_system()
        else:
            self._log(iid, f"stop failed: {err}", "error")
            self._step(iid, "stop", "failed", err)
            self._update(iid, error=f"stop failed: {err}")  # stays 'stopping'; Stop can be retried

    # --- live health from Docker events -----------------------------------------------------------------
    def on_docker_event(self, ev: dict[str, Any]) -> None:
        attrs = (ev.get("Actor") or {}).get("Attributes") or {}
        iid = attrs.get("iav.instance")
        service = attrs.get("com.docker.compose.service")
        action = str(ev.get("Action") or ev.get("status") or "")
        if not iid or not service:
            return
        row = self._row(iid)
        if row is None or row["status"] not in ("running", "resetting", "starting"):
            return
        if action.startswith("health_status:"):
            state = action.split(":", 1)[1].strip()
        elif action == "die" and row["status"] == "running":
            state = "exited"
        elif action == "start":
            state = "starting"
        else:
            return
        if row["data"].get("health", {}).get(service) == state:
            return

        def m(data: dict[str, Any]) -> None:
            data.setdefault("health", {})[service] = state
        self._update(iid, m)
        if state == "exited" and row["status"] == "running":
            self._log(iid, f"{service} exited (code {attrs.get('exitCode', '?')}) — reset or stop the instance",
                      "error")

    # --- reaper and reconciler -------------------------------------------------------------------------
    def reap_once(self) -> None:
        now = utcnow()
        for row in self.db.query("SELECT id, expires_at, warned FROM instances WHERE status = 'running' "
                                 "AND expires_at IS NOT NULL"):
            expires = parse_iso(row["expires_at"])
            if expires <= now:
                try:
                    self._log(row["id"], "time to live reached: stopping")
                    self.stop(row["id"], None, reason="expired")
                except (KeyError, LaunchRefused):
                    pass
            elif not row["warned"] and expires - now <= timedelta(minutes=self.s.ttl_warn_minutes):
                self._update(row["id"], publish=False, warned=1)
                mins = max(1, int((expires - now).total_seconds() // 60))
                self._log(row["id"], f"expires in about {mins} minute(s) — extend it to keep it")
                self.bus.publish("expiring", {"id": row["id"], "expiresAt": row["expires_at"]})
        try:
            containers = self.docker.all_containers()
            labelled_networks = self._labelled_networks()
        except DockerError as exc:
            log.warning("reaper: %s", exc)
            return
        self._refresh_health(containers)
        report = self.build_reconcile(containers, labelled_networks)
        changed = report["items"] != self.reconcile_report["items"]
        self.reconcile_report = report
        self.reaper_last_run = report["checkedAt"]
        if changed:
            self.bus.publish("reconcile", report)

    def _labelled_networks(self) -> list[dict[str, Any]]:
        r = self.docker.run(["network", "ls", "--filter", "label=iav.instance", "--format", "{{json .}}"],
                            timeout=15)
        if r.code != 0:
            raise DockerError(f"can't list networks: {r.stderr.strip()}")
        out = []
        for line in r.stdout.splitlines():
            if line.strip():
                n = json.loads(line)
                labels = dict(p.partition("=")[::2] for p in str(n.get("Labels") or "").split(",") if "=" in p)
                n["LabelMap"] = labels
                out.append(n)
        return out

    def _refresh_health(self, containers: list[dict[str, Any]]) -> None:
        by_instance: dict[str, dict[str, str]] = {}
        for c in containers:
            iid = (c.get("LabelMap") or {}).get("iav.instance")
            if iid:
                by_instance.setdefault(iid, {})[_service_of(c)] = _health(c)
        for row in self.db.query("SELECT id, data FROM instances WHERE status = 'running'"):
            current = by_instance.get(row["id"], {})
            if current and json.loads(row["data"]).get("health") != current:
                self._update(row["id"], lambda d, h=current: d.__setitem__("health", dict(h)))

    def build_reconcile(self, containers: list[dict[str, Any]],
                        labelled_networks: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        rows = {r["id"]: r["status"] for r in self.db.query("SELECT id, status FROM instances")}
        items: list[dict[str, Any]] = []
        by_instance: dict[str, list[str]] = {}
        unexplained: list[str] = []
        for c in containers:
            labels = c.get("LabelMap") or {}
            name = str(c.get("Names", "?"))
            iid = labels.get("iav.instance")
            if iid:
                by_instance.setdefault(iid, []).append(name)
            elif labels.get("com.docker.compose.project") != self.s.stack_project:
                unexplained.append(name)
        for iid, names in sorted(by_instance.items()):
            status = rows.get(iid)
            if status is None or status in ("stopped", "failed"):
                why = ("no such instance in the database" if status is None
                       else f"the instance is {status} in the database")
                items.append({"kind": "containers-without-instance", "project": f"iav-{iid}",
                              "names": sorted(names), "detail": f"labelled iav.instance={iid}, but {why}"})
        for iid, status in sorted(rows.items()):
            if status == "running" and iid not in by_instance:
                items.append({"kind": "instance-without-containers", "instance": iid,
                              "detail": "running in the database, but Docker has no containers for it"})
        for net in labelled_networks or []:
            iid = (net.get("LabelMap") or {}).get("iav.instance")
            if iid and rows.get(iid) in (None, "stopped", "failed") and iid not in by_instance:
                items.append({"kind": "network-without-instance", "names": [net.get("Name", "?")],
                              "detail": f"labelled iav.instance={iid}, but that instance isn't active"})
        if unexplained:
            items.append({"kind": "unexplained-container", "names": sorted(unexplained),
                          "detail": "no IAV label explains these containers (not the IAV stack, not an instance)"})
        return {"checkedAt": iso(utcnow()), "items": items}

    def start_workers(self) -> None:
        def reaper() -> None:
            while not self._stop_event.wait(self.s.reaper_interval):
                try:
                    self.reap_once()
                except Exception:  # noqa: BLE001 — the reaper must survive anything
                    log.exception("reaper pass failed")

        def first_pass() -> None:
            try:
                self.reap_once()
            except Exception:  # noqa: BLE001
                log.exception("reaper pass failed")

        for target, name in ((reaper, "reaper"), (first_pass, "reaper-first"),
                             (lambda: self.docker.watch_events(self.on_docker_event, self._stop_event), "events")):
            t = threading.Thread(target=target, name=name, daemon=True)
            t.start()
            self._threads.append(t)

    def stop_workers(self) -> None:
        self._stop_event.set()
        self.docker.stop_watching()

    # --- startup ---------------------------------------------------------------------------------------
    def startup_reconcile(self) -> None:
        """At API start: finish or fail what was in flight, keep running instances, rewrite their routes."""
        for row in self.db.query("SELECT id, status FROM instances WHERE status IN "
                                 "('starting', 'stopping', 'running', 'resetting')"):
            iid, status = row["id"], row["status"]
            project = f"iav-{iid}"
            try:
                if status in ("starting", "resetting"):
                    self._fail(iid, project, "start" if status == "starting" else "reset",
                               f"the API restarted during the {'launch' if status == 'starting' else 'reset'}")
                elif status == "stopping":
                    self._stop(iid)
                else:
                    containers = self.docker.project_containers(project)
                    if not containers or any(_health(c) == "exited" for c in containers):
                        self.routes.remove_instance(iid)
                        self.docker.compose(project, ["down", "-v", "--remove-orphans", "--timeout", "5"])
                        self._log(iid, "containers were gone or stopped when the API started (Docker restart?)",
                                  "error")
                        self._update(iid, status="stopped", stopped_at=iso(utcnow()), stop_reason="host-restart",
                                     error="stopped outside IAV (host or Docker restart)")
                    else:
                        data = self._row(iid)["data"]
                        alloc = data.get("alloc") or {}
                        forwards = [Forward(**f) for f in data.get("forwards", [])]
                        if alloc.get("edge_ip") and forwards:
                            self.routes.write_instance(iid, alloc["edge_ip"], forwards)
            except DockerError as exc:
                log.warning("reconcile %s: %s", iid, exc)


class _StepFailed(Exception):
    def __init__(self, step: str, message: str) -> None:
        super().__init__(message)
        self.step = step
        self.message = message


def _write_private(path: str, text: str) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
