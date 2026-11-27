"""Settings from the environment (set by deploy/compose.yaml; defaults match tools/iav)."""

from __future__ import annotations

import ipaddress
import os
from dataclasses import dataclass, field

VERSION = "0.1.0-dev"


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


@dataclass(frozen=True)
class Settings:
    data_dir: str = "/var/lib/iav"
    routes_dir: str = "/var/lib/iav-routes"
    work_dir: str = "/run/iav/work"
    home_dir: str = "/run/iav/home"
    labs_dir: str = "/opt/iav/labs"
    schema_path: str = "/opt/iav/schemas/lab.v1.json"
    static_dir: str = "/opt/iav/web"
    bind: str = "127.0.0.1"
    ui_port: int = 8470
    labs_http_port: int = 80
    lab_domain: str = "iav.localhost"
    port_first: int = 49200
    port_last: int = 49299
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
    compose_timeout: int = 180
    health_timeout: int = 120
    version: str = VERSION
    extra_hosts: tuple[str, ...] = field(default_factory=tuple)

    @property
    def allowed_hosts(self) -> frozenset[str]:
        """`Host` header values the UI answers to (defeats DNS rebinding; architecture §9)."""
        names = {"127.0.0.1", "localhost", self.bind, *self.extra_hosts}
        return frozenset(f"{n}:{self.ui_port}" for n in names)

    @property
    def allowed_origins(self) -> frozenset[str]:
        return frozenset(f"http://{h}" for h in self.allowed_hosts)


def load_settings() -> Settings:
    s = Settings(
        data_dir=_env("IAV_DATA_DIR", Settings.data_dir),
        routes_dir=_env("IAV_ROUTES_DIR", Settings.routes_dir),
        work_dir=_env("IAV_WORK_DIR", Settings.work_dir),
        home_dir=_env("IAV_HOME_DIR", Settings.home_dir),
        labs_dir=_env("IAV_LABS_DIR", Settings.labs_dir),
        schema_path=_env("IAV_SCHEMA_PATH", Settings.schema_path),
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
