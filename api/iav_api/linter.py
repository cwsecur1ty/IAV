"""Launch linter — stage N of lab-format §4, run on the **normalised** `docker compose config --format json`
output of lab + variant + generated override, before any container exists (CLAUDE.md). Slice 1B adds stages R
and M and a passing/failing fixture per rule; the N rules are here from 1A because nothing may start unlinted.

Messages never include environment values (the normalised output carries flags).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

CAP_ALLOWLIST = {"CHOWN", "DAC_OVERRIDE", "FOWNER", "SETUID", "SETGID", "NET_BIND_SERVICE", "KILL"}
UNCONFINED = ("seccomp=unconfined", "seccomp:unconfined", "apparmor=unconfined", "apparmor:unconfined",
              "label=disable", "label:disable", "systempaths=unconfined", "systempaths:unconfined")
HOST_NS_KEYS = ("pid", "ipc", "uts", "userns_mode", "cgroup")
DIGEST_RE = re.compile(r"@sha256:[0-9a-f]{64}$")
SIDECAR = "iav-sidecar"
MAX_SHM = 256 * 1024 * 1024
SIZE_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*([kmgt]?)i?b?\s*$", re.I)
DURATION_RE = re.compile(r"(\d+(?:\.\d+)?)(ms|s|m|h)")


@dataclass(frozen=True)
class Finding:
    rule: str
    severity: str  # "error" | "warn"
    service: str | None
    message: str

    def as_dict(self) -> dict[str, Any]:
        return {"rule": self.rule, "severity": self.severity, "service": self.service, "message": self.message}


def _bytes(value: Any) -> int | None:
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, str):
        m = SIZE_RE.match(value)
        if m:
            mult = {"": 1, "k": 1024, "m": 1024**2, "g": 1024**3, "t": 1024**4}[m.group(2).lower()]
            return int(float(m.group(1)) * mult)
    return None


def _seconds(value: Any) -> float | None:
    if isinstance(value, (int, float)):
        return float(value) / 1e9 if value > 1e6 else float(value)  # compose may emit nanoseconds
    if isinstance(value, str):
        parts = DURATION_RE.findall(value)
        if parts:
            unit = {"ms": 0.001, "s": 1, "m": 60, "h": 3600}
            return sum(float(n) * unit[u] for n, u in parts)
    return None


def _limits(svc: dict[str, Any]) -> tuple[Any, Any, Any]:
    deploy_limits = ((svc.get("deploy") or {}).get("resources") or {}).get("limits") or {}
    cpus = svc.get("cpus") or deploy_limits.get("cpus")
    mem = svc.get("mem_limit") or deploy_limits.get("memory")
    pids = svc.get("pids_limit") or deploy_limits.get("pids")
    return cpus, mem, pids


def _mentions_socket(value: Any) -> bool:
    if isinstance(value, str):
        return "docker.sock" in value or "DOCKER_HOST" in value
    if isinstance(value, dict):
        return any(_mentions_socket(k) or _mentions_socket(v) for k, v in value.items())
    if isinstance(value, list):
        return any(_mentions_socket(v) for v in value)
    return False


def lint_lab_labels(lab_config: dict[str, Any]) -> list[Finding]:
    """L-N16 on the lab's own config (before the override adds IAV's labels)."""
    out = []
    for name, svc in (lab_config.get("services") or {}).items():
        for key in (svc.get("labels") or {}):
            if str(key).startswith("iav."):
                out.append(Finding("L-N16", "error", name, f"label {key!r} uses the reserved 'iav.' prefix"))
    for net_name, net in (lab_config.get("networks") or {}).items():
        for key in ((net or {}).get("labels") or {}):
            if str(key).startswith("iav."):
                out.append(Finding("L-N16", "error", None, f"network {net_name}: reserved label {key!r}"))
    return out


def lint_normalised(cfg: dict[str, Any], *, edge_network: str, release_mode: bool = True) -> list[Finding]:
    out: list[Finding] = []

    def err(rule: str, service: str | None, msg: str) -> None:
        out.append(Finding(rule, "error", service, msg))

    def warn(rule: str, service: str | None, msg: str) -> None:
        out.append(Finding(rule, "warn", service, msg))

    networks: dict[str, Any] = cfg.get("networks") or {}
    services: dict[str, Any] = cfg.get("services") or {}
    if not services:
        err("L-N00", None, "no services")

    for name, svc in services.items():
        svc = svc or {}
        # L-N01 privileged
        if svc.get("privileged"):
            err("L-N01", name, "privileged: true")
        # L-N02 host namespaces
        mode = str(svc.get("network_mode") or "")
        if mode == "host" or mode.startswith("container:"):
            err("L-N02", name, f"network_mode {mode}")
        for key in HOST_NS_KEYS:
            if str(svc.get(key) or "") == "host":
                err("L-N02", name, f"{key}: host")
        # L-N03 mounts and the Docker socket
        for vol in svc.get("volumes") or []:
            vtype = vol.get("type") if isinstance(vol, dict) else "bind"
            if vtype not in ("volume", "tmpfs"):
                err("L-N03", name, f"volume of type {vtype}")
            elif vtype == "volume":
                src = vol.get("source")
                top = (cfg.get("volumes") or {}).get(src) or {}
                if not src or top.get("external"):
                    err("L-N03", name, f"volume {src or '(anonymous)'} is external or unnamed")
        if _mentions_socket(svc.get("volumes")) or any(
                str(k) == "DOCKER_HOST" for k in (svc.get("environment") or {})):
            err("L-N03", name, "references docker.sock or DOCKER_HOST")
        # L-N04 devices
        reservations = ((svc.get("deploy") or {}).get("resources") or {}).get("reservations") or {}
        if svc.get("devices") or svc.get("device_cgroup_rules") or svc.get("gpus") or reservations.get("devices"):
            err("L-N04", name, "devices, device cgroup rules or GPUs requested")
        # L-N05 capabilities
        if "ALL" not in [str(c).upper() for c in svc.get("cap_drop") or []]:
            err("L-N05", name, "cap_drop lacks ALL")
        extra_caps = sorted({str(c).upper().removeprefix("CAP_") for c in svc.get("cap_add") or []} - CAP_ALLOWLIST)
        if extra_caps:
            err("L-N05", name, f"cap_add outside the allowlist: {', '.join(extra_caps)}")
        # L-N06 security options
        opts = [str(o).replace(" ", "") for o in svc.get("security_opt") or []]
        if not any(o in ("no-new-privileges:true", "no-new-privileges=true", "no-new-privileges") for o in opts):
            err("L-N06", name, "security_opt lacks no-new-privileges:true")
        bad = [o for o in opts if o.lower() in UNCONFINED]
        if bad:
            err("L-N06", name, f"security_opt disables confinement: {', '.join(bad)}")
        # L-N07 limits
        cpus, mem, pids = _limits(svc)
        if not cpus or float(cpus) <= 0:
            err("L-N07", name, "no CPU limit")
        if not mem or (_bytes(mem) or 0) <= 0:
            err("L-N07", name, "no memory limit")
        if not pids or int(pids) <= 0:
            err("L-N07", name, "no PID limit")
        if svc.get("oom_kill_disable"):
            err("L-N07", name, "oom_kill_disable")
        if int(svc.get("oom_score_adj") or 0) < 0:
            err("L-N07", name, "negative oom_score_adj")
        # L-N08 published ports — only iav-edge publishes
        if svc.get("ports"):
            err("L-N08", name, "publishes ports (only iav-edge may publish host ports)")
        # L-N09 networks
        for net in (svc.get("networks") or {}):
            top = networks.get(net) or {}
            if top.get("external") and name != SIDECAR:
                err("L-N09", name, f"joins external network {top.get('name', net)}")
        # L-N10 DNS and host tricks
        if svc.get("sysctls"):
            err("L-N10", name, "sysctls")
        hosts = svc.get("extra_hosts") or []
        host_values = hosts.values() if isinstance(hosts, dict) else hosts
        if any("host-gateway" in str(h) for h in host_values):
            err("L-N10", name, "extra_hosts uses host-gateway")
        for key in ("dns", "dns_search", "dns_opt"):
            if svc.get(key):
                err("L-N10", name, f"custom {key}")
        # L-N11 naming, scale, sharing
        if svc.get("container_name"):
            err("L-N11", name, "container_name")
        replicas = (svc.get("deploy") or {}).get("replicas")
        if (svc.get("scale") or 1) > 1 or (replicas or 1) > 1:
            err("L-N11", name, "more than one replica")
        if svc.get("cgroup_parent"):
            err("L-N11", name, "cgroup_parent")
        if svc.get("volumes_from") or svc.get("external_links"):
            err("L-N11", name, "volumes_from or external_links")
        # L-N12 images
        if svc.get("build"):
            err("L-N12", name, "build: at launch (labs ship prebuilt images)")
        image = str(svc.get("image") or "")
        if not DIGEST_RE.search(image):
            (err if release_mode else warn)("L-N12", name, f"image not pinned by digest: {image or '(none)'}")
        if svc.get("pull_policy") == "always":
            err("L-N12", name, "pull_policy: always")
        # L-N13 healthcheck
        hc = svc.get("healthcheck") or {}
        if not hc or hc.get("disable") or hc.get("test") in (["NONE"], "NONE"):
            err("L-N13", name, "no healthcheck")
        # L-N14 logging
        driver = (svc.get("logging") or {}).get("driver")
        if driver not in ("local", "json-file"):
            err("L-N14", name, f"logging driver {driver or '(daemon default)'}")
        # L-N17 lifecycle and runtime
        if str(svc.get("restart") or "no") != "no":
            err("L-N17", name, f"restart: {svc.get('restart')}")
        if svc.get("runtime"):
            err("L-N17", name, f"runtime: {svc.get('runtime')} (admin-selected only)")
        # L-N18…N20 warnings
        user = str(svc.get("user") or "")
        if not user or user.split(":")[0] in ("0", "root"):
            warn("L-N18", name, "runs as root")
        if svc.get("read_only") is not True:
            warn("L-N19", name, "root filesystem is writable")
        ulimits = svc.get("ulimits") or {}
        if any(k not in ("nofile", "nproc") for k in ulimits):
            warn("L-N20", name, "ulimits other than nofile/nproc")
        if svc.get("shm_size") and (_bytes(svc["shm_size"]) or 0) > MAX_SHM:
            warn("L-N20", name, "shm_size above 256m")
        grace = _seconds(svc.get("stop_grace_period"))
        if grace and grace > 30:
            warn("L-N20", name, "stop_grace_period above 30s")

    # L-N09 top-level networks
    for net_name, net in networks.items():
        net = net or {}
        if net.get("external"):
            if net.get("name", net_name) != edge_network:
                err("L-N09", None, f"external network {net.get('name', net_name)} (only {edge_network})")
            continue
        if net.get("internal") is not True:
            err("L-N09", None, f"network {net_name} isn't internal")
        if (net.get("driver") or "bridge") != "bridge":
            err("L-N09", None, f"network {net_name} uses driver {net.get('driver')}")
    # L-N15 file-based configs/secrets
    for section in ("configs", "secrets"):
        for item_name, item in (cfg.get(section) or {}).items():
            if (item or {}).get("file"):
                err("L-N15", None, f"{section}.{item_name} reads a host file")
    return out


def errors(findings: list[Finding]) -> list[Finding]:
    return [f for f in findings if f.severity == "error"]
