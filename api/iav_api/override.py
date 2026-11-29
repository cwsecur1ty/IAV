"""The generated per-instance override (lab-format §3.2). Built as data and serialised with PyYAML — never
string templates (security-model T-1.6). Its output is merged with the lab's compose.yaml by `docker compose
config`, and the merged, normalised document is what the linter checks and what `up` runs.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import yaml

from .config import Settings
from .labs import Lab
from .linter import NETWORK_DRIVER_OPTS

SIDECAR = "iav-sidecar"
SIDECAR_UID = "99:99"
LOGGING = {"driver": "local", "options": {"max-size": "5m", "max-file": "2"}}
SIDECAR_LIMITS = {"cpus": 0.25, "mem_limit": "64m", "memswap_limit": "64m", "pids_limit": 64}
SIDECAR_MEM_MIB = 64
# No unprivileged ICMP from sidecars (1A review, optional hardening; the linter allows exactly this one).
SIDECAR_SYSCTLS = {"net.ipv4.ping_group_range": "1 0"}
IMAGE_VOLUME_TMPFS = "size=64m"   # = IMAGE_VOLUME_TMPFS_MIB


def mounted_paths(service_config: dict[str, Any]) -> set[str]:
    """Container paths a lab service already mounts something on (volumes or tmpfs), from compose config."""
    paths = set()
    for vol in service_config.get("volumes") or []:
        target = vol.get("target") if isinstance(vol, dict) else str(vol).split(":")[-1]
        if target:
            paths.add(str(target).rstrip("/") or "/")
    tmpfs = service_config.get("tmpfs") or []
    for entry in [tmpfs] if isinstance(tmpfs, str) else tmpfs:
        paths.add(str(entry).split(":", 1)[0].rstrip("/") or "/")
    return paths


@dataclass(frozen=True)
class Forward:
    listen_port: int   # sidecar listener on its edge address
    service: str
    port: int          # service port inside the lab network
    host_port: int     # 127.0.0.1:<host_port>, published by iav-edge
    protocol: str
    expose: str


def labels(instance_id: str, lab: Lab, variant: str, owner: str) -> dict[str, str]:
    return {
        "iav.instance": instance_id,
        "iav.lab": lab.id,
        "iav.lab.version": lab.version,
        "iav.variant": variant,
        "iav.owner": owner,
    }


def variant_env(lab: Lab, variant: str, instance_id: str) -> dict[str, str]:
    env = {"IAV_INSTANCE": instance_id, "IAV_VARIANT": variant}
    spec = lab.variant(variant) or {}
    env.update({str(k): str(v) for k, v in (spec.get("env") or {}).items()})
    return env


def service_limits(lab: Lab, service: str) -> dict[str, Any]:
    res = dict(lab.manifest.get("resources") or {})
    declared = lab.service(service) or {}
    res.update(declared.get("resources") or {})
    mem = str(res.get("memory", "256m"))
    return {"cpus": float(res.get("cpus", 0.5)), "mem_limit": mem, "memswap_limit": mem,
            "pids_limit": int(res.get("pids", 128))}


def memory_mib(value: Any) -> int:
    text = str(value).strip().lower()
    units = {"k": 1 / 1024, "m": 1, "g": 1024}
    if text and text[-1] in units:
        return int(float(text[:-1]) * units[text[-1]])
    return int(int(text) / (1024 * 1024))


IAV_TMP_MIB = 16
SIDECAR_TMPFS_MIB = 1
IMAGE_VOLUME_TMPFS_MIB = 64


def required_memory_mib(lab: Lab, service_names: list[str], with_sidecar: bool,
                        lab_services: dict[str, Any] | None = None,
                        image_volumes: dict[str, list[str]] | None = None) -> tuple[int, int]:
    """(memory limits, tmpfs) in MiB, which the capacity guard adds up (D1-10). Counting tmpfs on top of the
    limits is conservative: tmpfs pages are also charged to the container's own memory limit."""
    from .linter import tmpfs_entries  # local import: linter has no dependency on override
    limits = sum(memory_mib(service_limits(lab, name)["mem_limit"]) for name in service_names)
    tmpfs = 0
    for name in service_names:
        declared = lab.service(name) or {}
        read_only = ((declared.get("security") or {}).get("readOnly", True)) is not False
        cfg = (lab_services or {}).get(name) or {}
        own = {target.rstrip("/"): size for target, size in tmpfs_entries(cfg)}
        tmpfs += sum((size or 0) for size in own.values()) // (1024 * 1024)
        if read_only and "/tmp" not in own:
            tmpfs += IAV_TMP_MIB
        for path in (image_volumes or {}).get(name, []):
            if path.rstrip("/") not in own and not (read_only and path.rstrip("/") == "/tmp"):
                tmpfs += IMAGE_VOLUME_TMPFS_MIB
    if with_sidecar:
        limits += SIDECAR_MEM_MIB
        tmpfs += SIDECAR_TMPFS_MIB
    return limits, tmpfs


def sidecar_networks(lab_services: dict[str, Any], forwards: list[Forward]) -> list[str]:
    """One network per forwarded service: `default` if the service is on it, else its first network. The
    sidecar never joins a lab's back-end networks it doesn't need (e.g. fogwick's `cloud`)."""
    chosen: list[str] = []
    for fwd in forwards:
        nets = list((lab_services.get(fwd.service, {}) or {}).get("networks") or {"default": None})
        net = "default" if "default" in nets else nets[0]
        if net not in chosen:
            chosen.append(net)
    return chosen


def build_override(*, instance_id: str, lab: Lab, lab_config: dict[str, Any], variant: str, owner: str,
                   subnets: dict[str, str], digests: dict[str, str], sidecar_ip: str | None,
                   sidecar_ref: str | None, forwards: list[Forward], settings: Settings,
                   flags: dict[str, str] | None = None,
                   image_volumes: dict[str, list[str]] | None = None) -> dict[str, Any]:
    """`flags` maps flag id → value (derived per instance). They go where lab.yaml `flags[].inject` says: an
    `IAV_FLAG_*` variable (the lab consumes and scrubs it) or a file via a Compose content config."""
    lbl = labels(instance_id, lab, variant, owner)
    env = variant_env(lab, variant, instance_id)
    services: dict[str, Any] = {}
    lab_services: dict[str, Any] = lab_config.get("services") or {}
    flag_env: dict[str, dict[str, str]] = {}
    flag_files: dict[str, list[dict[str, Any]]] = {}
    configs: dict[str, Any] = {}
    for spec in lab.manifest.get("flags", []):
        value = (flags or {}).get(spec["id"])
        if value is None:
            continue
        inject = spec["inject"]
        if "env" in inject:
            flag_env.setdefault(inject["service"], {})[inject["env"]] = value
        else:
            config_name = f"iav-flag-{spec['id']}"
            configs[config_name] = {"content": value}
            flag_files.setdefault(inject["service"], []).append(
                {"source": config_name, "target": inject["file"], "mode": 0o400})

    for name in lab_services:
        declared = lab.service(name) or {}
        security = declared.get("security") or {}
        read_only = security.get("readOnly", True) is not False
        svc: dict[str, Any] = {
            "image": digests[name],
            "pull_policy": "never",
            "labels": dict(lbl),
            "environment": {**env, **flag_env.get(name, {})},
            "cap_drop": ["ALL"],
            "security_opt": ["no-new-privileges:true"],
            "read_only": read_only,
            "restart": "no",
            "logging": LOGGING,
            **service_limits(lab, name),
        }
        tmpfs = ["/tmp:size=16m"] if read_only else []
        # VOLUME paths declared by the image would become writable anonymous volumes the linter can't see:
        # cover each one the lab doesn't already mount with a small tmpfs (1B; found by the joystash build).
        already = mounted_paths(lab_services.get(name) or {})
        for path in (image_volumes or {}).get(name, []):
            if path.rstrip("/") not in already and not (read_only and path.rstrip("/") == "/tmp"):
                tmpfs.append(f"{path}:{IMAGE_VOLUME_TMPFS}")
        if tmpfs:
            svc["tmpfs"] = tmpfs
        if name in flag_files:
            user = str((lab_services.get(name) or {}).get("user") or "0:0").split(":")
            for item in flag_files[name]:
                item.update({"uid": user[0], "gid": user[1] if len(user) > 1 else user[0]})
            svc["configs"] = flag_files[name]
        services[name] = svc

    networks: dict[str, Any] = {}
    for net in lab_config.get("networks") or {}:
        networks[net] = {
            "internal": True,
            "driver": "bridge",
            # Internal, IPv4-only and no address on the host (push review F4): without the isolated gateway
            # mode an internal bridge still gives the host an address on it, and a lab reaches any host service
            # listening on all addresses through it. Docker Engine 28+ (`iav up` checks); L-N09 requires it.
            "driver_opts": dict(NETWORK_DRIVER_OPTS),
            "enable_ipv6": False,
            "ipam": {"config": [{"subnet": subnets[net]}]},
            "labels": {"iav.instance": instance_id},
        }

    if forwards:
        if not sidecar_ip or not sidecar_ref:
            raise ValueError("forwards need a sidecar address and image")
        sidecar_nets: dict[str, Any] = {net: None for net in sidecar_networks(lab_services, forwards)}
        sidecar_nets["iav-edge"] = {"ipv4_address": sidecar_ip}
        services[SIDECAR] = {
            "image": sidecar_ref,
            "pull_policy": "never",
            "user": SIDECAR_UID,
            "labels": {**lbl, "iav.role": "sidecar"},
            "environment": {
                "IAV_EDGE_IP": sidecar_ip,
                "IAV_TRAEFIK_IP": settings.traefik_edge_ip,
                "IAV_FORWARD": " ".join(f"{f.listen_port}={f.service}:{f.port}" for f in forwards),
            },
            "networks": sidecar_nets,
            "cap_drop": ["ALL"],
            "security_opt": ["no-new-privileges:true"],
            "read_only": True,
            "tmpfs": ["/run/iav-sidecar:size=1m,uid=99,gid=99,mode=0700"],
            "sysctls": dict(SIDECAR_SYSCTLS),
            "restart": "no",
            "logging": LOGGING,
            "healthcheck": {
                "test": ["CMD", "nc", "-z", sidecar_ip, str(forwards[0].listen_port)],
                "interval": "2s", "timeout": "2s", "retries": 30,
            },
            **SIDECAR_LIMITS,
        }
        networks["iav-edge"] = {"external": True, "name": settings.edge_network}

    doc: dict[str, Any] = {"services": services, "networks": networks}
    if configs:
        doc["configs"] = configs
    return doc


def dump(doc: dict[str, Any]) -> str:
    return "# generated by iav-api — never committed, deleted after `up`\n" + yaml.safe_dump(
        doc, sort_keys=False, default_flow_style=False)
