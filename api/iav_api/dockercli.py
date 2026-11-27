"""The API's only path to Docker: the docker CLI (+ compose plugin, no buildx) against the socket proxy.

Subprocesses always get an argv list (never a shell) and a scrubbed environment: PATH, HOME, DOCKER_HOST,
DOCKER_CONFIG and explicitly passed IAV_* variables only (security-model T-3.4).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import threading
import time
from dataclasses import dataclass

from .config import Settings

IAV_VAR_RE = re.compile(r"^IAV_[A-Z0-9_]+$")


class DockerError(Exception):
    pass


@dataclass
class Result:
    code: int
    stdout: str
    stderr: str


class Docker:
    def __init__(self, settings: Settings) -> None:
        self.s = settings
        self._digest_cache: dict[str, tuple[float, str | None]] = {}
        self._cache_lock = threading.Lock()

    def env(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        env = {
            "PATH": "/usr/local/bin:/usr/bin:/bin",
            "HOME": self.s.home_dir,
            "DOCKER_HOST": self.s.docker_host,
            "DOCKER_CONFIG": os.path.join(self.s.home_dir, ".docker"),
            "COMPOSE_ANSI": "never",
            "COMPOSE_STATUS_STDOUT": "1",
        }
        for key, value in (extra or {}).items():
            if not IAV_VAR_RE.fullmatch(key):
                raise ValueError(f"refusing to pass non-IAV variable {key!r} to docker")
            env[key] = value
        return env

    def run(self, args: list[str], timeout: int = 60, extra_env: dict[str, str] | None = None,
            cwd: str | None = None) -> Result:
        os.makedirs(self.s.home_dir, mode=0o700, exist_ok=True)
        try:
            proc = subprocess.run(["docker", *args], env=self.env(extra_env), cwd=cwd or self.s.home_dir,
                                  capture_output=True, text=True, timeout=timeout, check=False)
        except subprocess.TimeoutExpired as exc:
            raise DockerError(f"docker {args[0]} timed out after {timeout}s") from exc
        except OSError as exc:
            raise DockerError(f"can't run docker: {exc}") from exc
        return Result(proc.returncode, proc.stdout, proc.stderr)

    def compose(self, project: str, args: list[str], files: list[str] | None = None,
                project_dir: str | None = None, extra_env: dict[str, str] | None = None,
                timeout: int | None = None) -> Result:
        argv = ["compose", "--project-name", project]
        if project_dir:
            argv += ["--project-directory", project_dir]
        for f in files or []:
            argv += ["-f", f]
        return self.run(argv + args, timeout=timeout or self.s.compose_timeout, extra_env=extra_env)

    # --- queries ---------------------------------------------------------------------------------------
    def server_version(self) -> str | None:
        try:
            r = self.run(["version", "--format", "{{.Server.Version}}"], timeout=10)
        except DockerError:
            return None
        if r.code != 0:
            return None
        return r.stdout.strip() or None

    def image_digest(self, ref: str, max_age: float = 5.0) -> str | None:
        """`repo@sha256:…` for a local image, or None if it isn't there. Cached briefly."""
        now = time.monotonic()
        with self._cache_lock:
            hit = self._digest_cache.get(ref)
            if hit and now - hit[0] < max_age:
                return hit[1]
        try:
            r = self.run(["image", "inspect", "--format", "{{json .RepoDigests}}", ref], timeout=15)
        except DockerError:
            return None
        digest = None
        if r.code == 0:
            repo = ref.split("@")[0]
            if ":" in repo.rsplit("/", 1)[-1]:
                repo = repo.rsplit(":", 1)[0]
            try:
                digests = json.loads(r.stdout.strip() or "[]") or []
            except ValueError:
                digests = []
            digest = next((d for d in digests if d.startswith(repo + "@sha256:")), None)
        with self._cache_lock:
            self._digest_cache[ref] = (now, digest)
        return digest

    def network_subnets(self) -> list[str]:
        ids = self.run(["network", "ls", "-q"], timeout=15)
        if ids.code != 0:
            raise DockerError(f"can't list networks: {ids.stderr.strip()}")
        net_ids = ids.stdout.split()
        if not net_ids:
            return []
        r = self.run(["network", "inspect", "--format", "{{json .IPAM.Config}}", *net_ids], timeout=15)
        if r.code != 0:
            raise DockerError(f"can't inspect networks: {r.stderr.strip()}")
        subnets: list[str] = []
        for line in r.stdout.splitlines():
            for cfg in json.loads(line or "null") or []:
                if cfg.get("Subnet") and ":" not in cfg["Subnet"]:
                    subnets.append(cfg["Subnet"])
        return subnets

    def network_ips(self, network: str) -> list[str]:
        r = self.run(["network", "inspect", "--format", "{{json .Containers}}", network], timeout=15)
        if r.code != 0:
            raise DockerError(f"can't inspect {network}: {r.stderr.strip()}")
        containers = json.loads(r.stdout.strip() or "{}") or {}
        return [c["IPv4Address"].split("/")[0] for c in containers.values() if c.get("IPv4Address")]

    def project_containers(self, project: str) -> list[dict]:
        r = self.run(["ps", "-a", "--filter", f"label=com.docker.compose.project={project}",
                      "--format", "{{json .}}"], timeout=15)
        if r.code != 0:
            raise DockerError(f"can't list containers: {r.stderr.strip()}")
        return [json.loads(line) for line in r.stdout.splitlines() if line.strip()]
