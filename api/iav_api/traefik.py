"""Traefik dynamic configuration, written as files into the shared routes volume (file provider; the API stays
the only Docker client). Writes are atomic: a dot-prefixed temp file Traefik ignores, then rename.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Any

import yaml

from .config import Settings
from .override import Forward


class Routes:
    def __init__(self, settings: Settings) -> None:
        self.s = settings
        self.dir = settings.routes_dir

    def _write(self, name: str, doc: dict[str, Any]) -> None:
        os.makedirs(self.dir, exist_ok=True)
        path = os.path.join(self.dir, name)
        tmp = os.path.join(self.dir, f".{name}.tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            yaml.safe_dump(doc, fh, sort_keys=False)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)

    def write_ui(self) -> None:
        # The Host rule is the first DNS-rebinding check; the API checks Host again (security.py).
        self._write("_ui.yml", {
            "http": {
                "routers": {
                    "iav-ui": {
                        "entryPoints": ["ui"],
                        "rule": "Host(`127.0.0.1`) || Host(`localhost`)",
                        "service": "iav-ui",
                    },
                    # The event stream's URL carries a single-use ticket: never in Traefik's access log
                    # (CLAUDE.md: never log tickets). The API's own access log strips query strings.
                    "iav-ui-events": {
                        "entryPoints": ["ui"],
                        "rule": "(Host(`127.0.0.1`) || Host(`localhost`)) && Path(`/api/events`)",
                        "priority": 1000,
                        "service": "iav-ui",
                        "observability": {"accessLogs": False},
                    },
                },
                "services": {"iav-ui": {"loadBalancer": {"servers": [{"url": self.s.api_upstream}]}}},
            }
        })

    def instance_file(self, instance_id: str) -> str:
        return f"i-{instance_id}.yml"

    def write_instance(self, instance_id: str, sidecar_ip: str, forwards: list[Forward]) -> None:
        http_routers: dict[str, Any] = {}
        http_services: dict[str, Any] = {}
        tcp_routers: dict[str, Any] = {}
        tcp_services: dict[str, Any] = {}
        for fwd in forwards:
            key = f"i-{instance_id}-{fwd.service}"
            if fwd.protocol == "http" and fwd.expose == "proxy":
                http_routers[key] = {
                    "entryPoints": ["labs"],
                    "rule": f"Host(`{instance_id}-{fwd.service}.{self.s.lab_domain}`)",
                    "service": key,
                }
                http_services[key] = {"loadBalancer": {"servers": [{"url": f"http://{sidecar_ip}:{fwd.listen_port}"}]}}
            tcp_routers[key] = {"entryPoints": [f"p{fwd.host_port}"], "rule": "HostSNI(`*`)", "service": key}
            tcp_services[key] = {"loadBalancer": {"servers": [{"address": f"{sidecar_ip}:{fwd.listen_port}"}]}}
        doc: dict[str, Any] = {}
        if http_routers:
            doc["http"] = {"routers": http_routers, "services": http_services}
        if tcp_routers:
            doc["tcp"] = {"routers": tcp_routers, "services": tcp_services}
        if doc:
            self._write(self.instance_file(instance_id), doc)

    def router_names(self, instance_id: str, forwards: list[Forward]) -> list[tuple[str, str]]:
        names = []
        for fwd in forwards:
            key = f"i-{instance_id}-{fwd.service}"
            if fwd.protocol == "http" and fwd.expose == "proxy":
                names.append(("http", key))
            names.append(("tcp", key))
        return names

    def wait_loaded(self, instance_id: str, forwards: list[Forward], timeout: float = 15.0) -> None:
        """Block until Traefik's read-only API (iav-app only) reports every router of the instance enabled."""
        pending = set(self.router_names(instance_id, forwards))
        deadline = time.monotonic() + timeout
        while pending:
            for kind, name in sorted(pending):
                url = f"{self.s.traefik_api}/api/{kind}/routers/{name}@file"
                try:
                    with urllib.request.urlopen(url, timeout=2) as resp:  # noqa: S310 — fixed internal URL
                        if json.load(resp).get("status") == "enabled":
                            pending.discard((kind, name))
                except (urllib.error.URLError, OSError, ValueError):
                    pass
            if not pending:
                return
            if time.monotonic() > deadline:
                raise TimeoutError(f"Traefik didn't load routes {sorted(n for _, n in pending)} within {timeout:.0f}s")
            time.sleep(0.25)

    def remove_instance(self, instance_id: str) -> None:
        try:
            os.remove(os.path.join(self.dir, self.instance_file(instance_id)))
        except FileNotFoundError:
            pass
