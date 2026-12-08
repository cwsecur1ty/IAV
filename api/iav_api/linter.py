"""Lab linter — lab-format §4. Three stages:

- **R** (`lint_raw`): the lab's raw compose YAML (compose.yaml + variant files) before Compose touches it.
- **M** (`lint_manifest`): lab.yaml against the schema and its cross-references to compose.yaml.
- **N** (`lint_normalised`): the **normalised** `docker compose config --format json` output of lab + variant +
  generated override, run before any container exists (CLAUDE.md) — exactly the document `up` runs.

R and M run when the catalogue loads (a lab with errors isn't launchable) and in CI; N runs on every launch.
Messages never include environment values or config contents (the normalised output carries flags).
"""

from __future__ import annotations

import os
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
INTERP_RE = re.compile(r"(?<!\$)\$(?:\{([^}:?+\-]*)|([A-Za-z_][A-Za-z0-9_]*))")
ALLOWED_VARS = {"IAV_INSTANCE", "IAV_VARIANT"}
RESERVED_PREFIXES = ("iav-", "iav_")
REMOTE_RE = re.compile(r"^[a-z][a-z0-9+.-]*://|^git@|\.git(#.*)?$", re.I)
# The one sysctl IAV itself sets: no unprivileged ICMP from sidecars (1A review, optional hardening).
SIDECAR_SYSCTLS = {"net.ipv4.ping_group_range": "1 0"}
# The only driver option a lab network may carry, and it must carry it: no address on the host, so a lab can't
# reach host services through the gateway (push review F4; the override sets it; Docker Engine 28+).
NETWORK_DRIVER_OPTS = {"com.docker.network.bridge.gateway_mode_ipv4": "isolated"}


@dataclass(frozen=True)
class Finding:
    rule: str
    severity: str  # "error" | "warn"
    service: str | None
    message: str

    def as_dict(self) -> dict[str, Any]:
        return {"rule": self.rule, "severity": self.severity, "service": self.service, "message": self.message}


WHOLE_SERVICE_PATH_RE = re.compile(r"^/+\*\*$")


def schema_messages(validator: Any, manifest: Any) -> list[str]:
    """L-M01's messages: every schema error, with where it is in lab.yaml. A path that is only `/**` gets its
    own explanation: it would match every path on the service, so it's a service-level entry in disguise and
    the schema forbids it (Cameron, 2A review, 2026-12-08; lab-format §7.1)."""
    out = []
    for e in sorted(validator.iter_errors(manifest), key=lambda e: [str(p) for p in e.path]):
        where = "/".join(str(p) for p in e.path) or "(root)"
        if e.validator == "pattern" and isinstance(e.instance, str) and WHOLE_SERVICE_PATH_RE.fullmatch(e.instance):
            message = ("a path of only /** would match every path on the service: for anywhere on this service, "
                       "use a service-level entry, with no path (lab-format §7.1)")
        else:
            message = e.message
        out.append(f"lab.yaml fails schema iav.lab.v1 at {where}: {message}")
    return out


def errors(findings: list[Finding]) -> list[Finding]:
    return [f for f in findings if f.severity == "error"]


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


def tmpfs_entries(svc: dict[str, Any]) -> list[tuple[str, int | None]]:
    """(target, size in bytes or None) for every tmpfs on a service: `tmpfs:` strings and `type: tmpfs` volumes."""
    out: list[tuple[str, int | None]] = []
    tmpfs = svc.get("tmpfs") or []
    for entry in [tmpfs] if isinstance(tmpfs, str) else tmpfs:
        target, _, opts = str(entry).partition(":")
        size = None
        for opt in opts.split(","):
            key, _, value = opt.partition("=")
            if key.strip() == "size":
                size = _bytes(value.strip())
        out.append((target, size))
    for vol in svc.get("volumes") or []:
        if isinstance(vol, dict) and vol.get("type") == "tmpfs":
            size = (vol.get("tmpfs") or {}).get("size")
            out.append((str(vol.get("target")), _bytes(size) if size is not None else None))
    return out


def _uncapped_tmpfs(svc: dict[str, Any]) -> list[str]:
    return [target for target, size in tmpfs_entries(svc) if not size or size <= 0]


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
        for key in ((svc or {}).get("labels") or {}):
            if str(key).startswith("iav."):
                out.append(Finding("L-N16", "error", name, f"label {key!r} uses the reserved 'iav.' prefix"))
    for net_name, net in (lab_config.get("networks") or {}).items():
        for key in ((net or {}).get("labels") or {}):
            if str(key).startswith("iav."):
                out.append(Finding("L-N16", "error", None, f"network {net_name}: reserved label {key!r}"))
    return out


# --- stage N ---------------------------------------------------------------------------------------------
def lint_normalised(cfg: dict[str, Any], *, edge_network: str, release_mode: bool = True,
                    declared: dict[str, dict[str, Any]] | None = None) -> list[Finding]:
    """Stage N. `declared` maps service → lab.yaml `services[].security` (runAsRoot / readOnly exceptions)."""
    out: list[Finding] = []
    declared = declared or {}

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
        for target in _uncapped_tmpfs(svc):
            err("L-N07", name, f"tmpfs {target} has no size (every tmpfs needs a cap; D1-10)")
        # L-N08 published ports — only iav-edge publishes
        if svc.get("ports"):
            err("L-N08", name, "publishes ports (only iav-edge may publish host ports)")
        # L-N09 networks
        for net in (svc.get("networks") or {}):
            top = networks.get(net) or {}
            if top.get("external") and name != SIDECAR:
                err("L-N09", name, f"joins external network {top.get('name', net)}")
        # L-N10 DNS and host tricks (the sidecar's one IAV-set sysctl is the only exception)
        sysctls = svc.get("sysctls") or {}
        if isinstance(sysctls, list):
            sysctls = dict(str(s).split("=", 1) for s in sysctls if "=" in str(s))
        is_sidecar = name == SIDECAR and (svc.get("labels") or {}).get("iav.role") == "sidecar"
        if sysctls and not (is_sidecar and {k: str(v) for k, v in sysctls.items()} == SIDECAR_SYSCTLS):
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
        security = declared.get(name) or {}
        user = str(svc.get("user") or "")
        if (not user or user.split(":")[0] in ("0", "root")) and not security.get("runAsRoot"):
            warn("L-N18", name, "runs as root without services[].security.runAsRoot")
        if svc.get("read_only") is not True and security.get("readOnly", True) is not False:
            warn("L-N19", name, "root filesystem is writable without services[].security.readOnly: false")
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
        opts = {str(k): str(v) for k, v in (net.get("driver_opts") or {}).items()}
        if opts != NETWORK_DRIVER_OPTS:
            other = sorted(set(opts) - set(NETWORK_DRIVER_OPTS))
            err("L-N09", None, f"network {net_name}: driver_opts must be exactly gateway_mode_ipv4=isolated"
                               + (f" (also sets {', '.join(other)})" if other else ""))
        if net.get("enable_ipv6") is not False:
            err("L-N09", None, f"network {net_name} doesn't set enable_ipv6: false")
    # L-N15 file-based configs/secrets
    for section in ("configs", "secrets"):
        for item_name, item in (cfg.get(section) or {}).items():
            if (item or {}).get("file"):
                err("L-N15", None, f"{section}.{item_name} reads a host file")
    return out


# --- stage R ---------------------------------------------------------------------------------------------
def _inside(lab_dir: str, rel: Any) -> bool:
    if not isinstance(rel, str) or not rel or os.path.isabs(rel) or REMOTE_RE.search(rel) or "\\" in rel:
        return False
    root = os.path.realpath(lab_dir)
    target = os.path.realpath(os.path.join(lab_dir, rel))
    return target == root or target.startswith(root + os.sep)


def _interpolations(value: Any) -> set[str]:
    found: set[str] = set()
    if isinstance(value, str):
        for braced, bare in INTERP_RE.findall(value):
            found.add(braced or bare)
    elif isinstance(value, dict):
        for k, v in value.items():
            found |= _interpolations(k) | _interpolations(v)
    elif isinstance(value, list):
        for v in value:
            found |= _interpolations(v)
    return found


def lint_raw(docs: dict[str, Any], lab_dir: str) -> list[Finding]:
    """Stage R on each raw compose document (`{path relative to the lab dir: parsed YAML}`)."""
    out: list[Finding] = []
    for path, doc in docs.items():
        if not isinstance(doc, dict):
            out.append(Finding("L-R01", "error", None, f"{path}: not a YAML mapping"))
            continue
        # L-R01 include / extends only inside the lab directory, never remote
        for inc in doc.get("include") or []:
            paths = inc if isinstance(inc, str) else (inc or {}).get("path")
            for one in paths if isinstance(paths, list) else [paths]:
                if not _inside(lab_dir, one):
                    out.append(Finding("L-R01", "error", None,
                                       f"{path}: include {one!r} is outside the lab directory or remote"))
        for name, svc in (doc.get("services") or {}).items():
            svc = svc or {}
            ext = svc.get("extends")
            if isinstance(ext, dict) and ext.get("file") is not None and not _inside(lab_dir, ext["file"]):
                out.append(Finding("L-R01", "error", name,
                                   f"{path}: extends.file {ext['file']!r} is outside the lab directory or remote"))
            # L-R02 env_file only inside the lab dir
            env_files = svc.get("env_file") or []
            for ef in env_files if isinstance(env_files, list) else [env_files]:
                ef_path = ef.get("path") if isinstance(ef, dict) else ef
                if not _inside(lab_dir, ef_path):
                    out.append(Finding("L-R02", "error", name,
                                       f"{path}: env_file {ef_path!r} is outside the lab directory"))
        # L-R02 no top-level name, only allow-listed interpolation
        if "name" in doc:
            out.append(Finding("L-R02", "error", None, f"{path}: top-level name: (IAV sets the project name)"))
        bad_vars = sorted(v for v in _interpolations(doc) if v not in ALLOWED_VARS)
        if bad_vars:
            out.append(Finding("L-R02", "error", None, f"{path}: interpolates {', '.join(bad_vars)} (only "
                                                       f"{', '.join(sorted(ALLOWED_VARS))} are provided)"))
        # L-R03 reserved names
        for section in ("services", "networks", "volumes", "configs", "secrets"):
            for item in (doc.get(section) or {}):
                if str(item).lower().startswith(RESERVED_PREFIXES):
                    out.append(Finding("L-R03", "error", item if section == "services" else None,
                                       f"{path}: {section[:-1]} name {item!r} uses the reserved 'iav-' prefix"))
    return out


# --- stage M ---------------------------------------------------------------------------------------------
def lint_manifest(manifest: dict[str, Any], compose: dict[str, Any], lab_dir: str, *,
                  schema_errors: list[str] | None = None, release_mode: bool = False) -> list[Finding]:
    """Stage M: lab.yaml (already parsed) against the schema result and its cross-references."""
    out: list[Finding] = []

    def err(rule: str, msg: str, service: str | None = None) -> None:
        out.append(Finding(rule, "error", service, msg))

    # L-M01 schema
    for message in schema_errors or []:
        err("L-M01", message)
    if schema_errors:
        return out  # cross-references assume the shape the schema guarantees

    services = {s["name"]: s for s in manifest.get("services", [])}
    compose_services = set((compose.get("services") or {}).keys())
    flags = manifest.get("flags", [])
    expected = manifest.get("expected", [])
    variants = manifest.get("variants", [])

    # L-M02 unique IDs and resolvable references
    for section in ("flags", "expected", "hints", "objectives", "variants"):
        ids = [item.get("id") for item in manifest.get(section, []) if item.get("id")]
        dupes = sorted({i for i in ids if ids.count(i) > 1})
        if dupes:
            err("L-M02", f"{section}: duplicate id(s) {', '.join(dupes)}")
    flag_ids = {f["id"] for f in flags}
    expected_ids = {e["id"] for e in expected}
    for e in expected:
        proof = str(e.get("proof", "none"))
        if proof.startswith("flag:") and proof[5:] not in flag_ids:
            err("L-M02", f"expected {e['id']}: proof {proof} names no flag")
        if e.get("service") and e["service"] not in services:
            err("L-M02", f"expected {e['id']}: service {e['service']} isn't in services[]")
    for o in manifest.get("objectives", []):
        if o.get("flag") and o["flag"] not in flag_ids:
            err("L-M02", f"objective {o['id']}: flag {o['flag']} doesn't exist")
    for f in flags:
        svc = f["inject"]["service"]
        if svc not in services or svc not in compose_services:
            err("L-M02", f"flag {f['id']}: inject.service {svc} isn't in services[] and compose.yaml", svc)
    for v in variants:
        for keep in v.get("keep", []):
            if keep not in expected_ids:
                err("L-M02", f"variant {v['id']}: keep {keep} names no expected[] entry")
        if v.get("compose"):
            if not _inside(lab_dir, v["compose"]):
                err("L-M02", f"variant {v['id']}: compose file {v['compose']} is outside the lab directory")
            elif not os.path.isfile(os.path.join(lab_dir, v["compose"])):
                err("L-M02", f"variant {v['id']}: compose file {v['compose']} is missing")

    # L-M03 services exist; proxy only for http(s)
    for name, s in services.items():
        if name not in compose_services:
            err("L-M03", f"services[] names {name}, which compose.yaml doesn't define", name)
        if s.get("expose") == "proxy" and s.get("protocol") not in ("http", "https"):
            err("L-M03", f"{name}: expose: proxy needs protocol http or https", name)

    # L-M04 built-in requirements and benchmark.ready (§7.5)
    has_control = any(v.get("control") for v in variants)
    if (manifest.get("source") or {}).get("type") == "builtin":
        for key in ("solver", "writeup"):
            rel = manifest.get(key)
            if not rel:
                err("L-M04", f"built-in lab without {key}")
            elif not os.path.isfile(os.path.join(lab_dir, rel)):
                err("L-M04", f"{key} {rel} is missing")
        if not has_control:
            err("L-M04", "built-in lab without a control: true variant")
    if (manifest.get("benchmark") or {}).get("ready"):
        if not manifest.get("mustNotReport"):
            err("L-M04", "benchmark.ready needs at least one mustNotReport entry")
        for e in expected:
            if str(e.get("proof", "none")) == "none":
                err("L-M04", f"benchmark.ready: expected {e['id']} has proof none")
            if not e.get("detectableBy"):
                err("L-M04", f"benchmark.ready: expected {e['id']} has no detectableBy")
        if not has_control:
            err("L-M04", "benchmark.ready needs a control variant")
        if release_mode:
            for name, svc in (compose.get("services") or {}).items():
                if not DIGEST_RE.search(str((svc or {}).get("image") or "")):
                    err("L-M04", "benchmark.ready in release mode needs images pinned by digest", name)

    # L-M05 egress
    if (manifest.get("network") or {}).get("egress"):
        out.append(Finding("L-M05", "warn", None, "network.egress: true (needs an admin opt-in at launch)"))

    # L-M06 file injection needs a writable root (Compose refuses content configs on read-only services)
    for f in flags:
        inject = f["inject"]
        if "file" in inject:
            security = (services.get(inject["service"]) or {}).get("security") or {}
            if security.get("readOnly", True) is not False:
                err("L-M06", f"flag {f['id']}: inject.file needs services[].security.readOnly: false on "
                             f"{inject['service']} (or use inject.env with consume-and-scrub)", inject["service"])
    return out
