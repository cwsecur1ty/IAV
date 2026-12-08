"""Settings from the environment (set by deploy/compose.yaml; defaults match tools/iav)."""

from __future__ import annotations

import ipaddress
import os
from dataclasses import dataclass, field
from urllib.parse import urlsplit

VERSION = "0.1.0-dev"


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


def parse_duration_minutes(value: str | int | None, default: int) -> int:
    """'2h' / '90m' / '1h30m' / 120 → minutes."""
    if value is None or value == "":
        return default
    if isinstance(value, int):
        return value
    text = str(value).strip().lower()
    if text.isdigit():
        return int(text)
    total, num = 0, ""
    for ch in text:
        if ch.isdigit():
            num += ch
        elif ch in ("h", "m", "d") and num:
            total += int(num) * {"h": 60, "m": 1, "d": 1440}[ch]
            num = ""
        else:
            raise ValueError(f"bad duration {value!r}")
    if num:
        raise ValueError(f"bad duration {value!r} (missing unit)")
    return total


def parse_dev_origins(value: str) -> tuple[str, ...]:
    """IAV_DEV_ORIGINS: comma-separated loopback http:// origins (decision D1-5). Anything else is refused."""
    origins: list[str] = []
    for raw in (value or "").split(","):
        raw = raw.strip()
        if not raw:
            continue
        parts = urlsplit(raw)
        if (parts.scheme != "http" or parts.hostname not in ("127.0.0.1", "localhost") or not parts.port
                or parts.path not in ("", "/") or parts.query or parts.fragment or parts.username):
            raise ValueError(f"IAV_DEV_ORIGINS: {raw!r} isn't a loopback origin like http://127.0.0.1:5173")
        origins.append(f"http://{parts.hostname}:{parts.port}")
    return tuple(dict.fromkeys(origins))


@dataclass(frozen=True)
class Settings:
    data_dir: str = "/var/lib/iav"
    routes_dir: str = "/var/lib/iav-routes"
    work_dir: str = "/run/iav/work"
    home_dir: str = "/run/iav/home"
    labs_dir: str = "/opt/iav/labs"
    schema_path: str = "/opt/iav/schemas/lab.v1.json"
    finding_schema_path: str = "/opt/iav/schemas/vendor/finding.v1.schema.json"
    static_dir: str = "/opt/iav/web"
    bind: str = "127.0.0.1"
    ui_port: int = 8470
    labs_http_port: int = 80
    lab_domain: str = "iav.localhost"
    port_first: int = 41200
    port_last: int = 41299
    edge_subnet: str = "10.212.4.0/22"
    traefik_edge_ip: str = "10.212.4.2"
    sidecar_first_host: int = 16
    subnet_pool: str = "10.213.0.0/16"
    subnet_prefix: int = 24
    api_listen: str = "10.212.1.3"
    api_upstream: str = "http://10.212.1.3:8000"
    docker_host: str = "tcp://socket-proxy:2375"
    sidecar_image: str = "localhost/iav-sidecar:dev"
    traefik_api: str = "http://10.212.1.2:8081"
    edge_network: str = "iav-edge"
    stack_project: str = "iav"
    compose_timeout: int = 180
    health_timeout: int = 120
    # 1B: lifecycle and capacity
    max_instances: int = 6
    mem_headroom_mib: int = 512
    ttl_max_minutes: int = 480
    ttl_extend_minutes: int = 60
    ttl_warn_minutes: int = 5
    ttl_min_minutes: int = 15
    reaper_interval: int = 30
    meminfo_path: str = "/proc/meminfo"
    dev_origins: tuple[str, ...] = field(default_factory=tuple)
    version: str = VERSION
    extra_hosts: tuple[str, ...] = field(default_factory=tuple)

    @property
    def allowed_hosts(self) -> frozenset[str]:
        """`Host` header values the UI answers to (defeats DNS rebinding; architecture §9)."""
        names = {"127.0.0.1", "localhost", self.bind, *self.extra_hosts}
        return frozenset(f"{n}:{self.ui_port}" for n in names)

    @property
    def allowed_origins(self) -> frozenset[str]:
        """The UI's own origins, plus IAV_DEV_ORIGINS while the dev server is allowed (D1-5)."""
        return frozenset({f"http://{h}" for h in self.allowed_hosts} | set(self.dev_origins))


def load_settings() -> Settings:
    s = Settings(
        data_dir=_env("IAV_DATA_DIR", Settings.data_dir),
        routes_dir=_env("IAV_ROUTES_DIR", Settings.routes_dir),
        work_dir=_env("IAV_WORK_DIR", Settings.work_dir),
        home_dir=_env("IAV_HOME_DIR", Settings.home_dir),
        labs_dir=_env("IAV_LABS_DIR", Settings.labs_dir),
        schema_path=_env("IAV_SCHEMA_PATH", Settings.schema_path),
        finding_schema_path=_env("IAV_FINDING_SCHEMA_PATH", Settings.finding_schema_path),
        static_dir=_env("IAV_STATIC_DIR", Settings.static_dir),
        bind=_env("IAV_BIND", Settings.bind),
        ui_port=int(_env("IAV_UI_PORT", str(Settings.ui_port))),
        labs_http_port=int(_env("IAV_LABS_HTTP_PORT", str(Settings.labs_http_port))),
        lab_domain=_env("IAV_LAB_DOMAIN", Settings.lab_domain),
        port_first=int(_env("IAV_PORT_FIRST", str(Settings.port_first))),
        port_last=int(_env("IAV_PORT_LAST", str(Settings.port_last))),
        edge_subnet=_env("IAV_EDGE_SUBNET", Settings.edge_subnet),
        traefik_edge_ip=_env("IAV_TRAEFIK_EDGE_IP", Settings.traefik_edge_ip),
        subnet_pool=_env("IAV_SUBNET_POOL", Settings.subnet_pool),
        subnet_prefix=int(_env("IAV_SUBNET_PREFIX", str(Settings.subnet_prefix))),
        api_listen=_env("IAV_API_LISTEN", Settings.api_listen),
        api_upstream=_env("IAV_API_UPSTREAM", Settings.api_upstream),
        docker_host=_env("IAV_DOCKER_HOST", Settings.docker_host),
        sidecar_image=_env("IAV_SIDECAR_IMAGE", Settings.sidecar_image),
        traefik_api=_env("IAV_TRAEFIK_API", Settings.traefik_api),
        max_instances=int(_env("IAV_MAX_INSTANCES", str(Settings.max_instances))),
        mem_headroom_mib=int(_env("IAV_MEM_HEADROOM_MIB", str(Settings.mem_headroom_mib))),
        ttl_max_minutes=parse_duration_minutes(_env("IAV_TTL_MAX", ""), Settings.ttl_max_minutes),
        ttl_extend_minutes=parse_duration_minutes(_env("IAV_TTL_EXTEND", ""), Settings.ttl_extend_minutes),
        reaper_interval=int(_env("IAV_REAPER_INTERVAL", str(Settings.reaper_interval))),
        dev_origins=parse_dev_origins(_env("IAV_DEV_ORIGINS", "")),
    )
    validate(s)
    return s


def validate(s: Settings) -> None:
    ipaddress.IPv4Address(s.bind)
    edge = ipaddress.IPv4Network(s.edge_subnet)
    if ipaddress.IPv4Address(s.traefik_edge_ip) not in edge:
        raise ValueError("IAV_TRAEFIK_EDGE_IP is outside IAV_EDGE_SUBNET")
    pool = ipaddress.IPv4Network(s.subnet_pool)
    if not pool.prefixlen < s.subnet_prefix <= 29:
        raise ValueError("IAV_SUBNET_PREFIX must be longer than the pool prefix and at most 29")
    if pool.overlaps(edge):
        raise ValueError("IAV_SUBNET_POOL overlaps IAV_EDGE_SUBNET")
    if not (1024 <= s.port_first <= s.port_last <= 65535):
        raise ValueError("bad port range")
    if s.ui_port == 80:
        raise ValueError("IAV_UI_PORT must not be 80 (D0-4)")
    if s.max_instances < 1 or s.reaper_interval < 5 or s.mem_headroom_mib < 0:
        raise ValueError("IAV_MAX_INSTANCES must be >= 1, IAV_REAPER_INTERVAL >= 5, IAV_MEM_HEADROOM_MIB >= 0")
    if not (s.ttl_min_minutes <= s.ttl_extend_minutes <= s.ttl_max_minutes):
        raise ValueError("IAV_TTL_EXTEND must lie between 15 minutes and IAV_TTL_MAX")
    lab_ports = {s.ui_port, s.labs_http_port, *range(s.port_first, s.port_last + 1)}
    for origin in s.dev_origins:
        port = int(origin.rsplit(":", 1)[1])
        if port in lab_ports:
            raise ValueError(f"IAV_DEV_ORIGINS: {origin} uses a port IAV serves the UI or labs on")
