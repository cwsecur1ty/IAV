"""Integration tests against a running IAV stack (roadmap slice 1C). They run on the host — Windows with Docker
Desktop, or the Linux CI runner — and reach labs only through `docker exec` and their 127.0.0.1 ports.

Credentials: IAV_TEST_USERNAME / IAV_TEST_PASSWORD (CI creates the account with `iav setup`), or the token that
`iav login` saved. Without either, every test here is skipped. Values are never printed.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

BASE = os.environ.get("IAV_URL", "http://127.0.0.1:8470")
REPO = Path(__file__).resolve().parents[2]
ARTIFACTS = Path(os.environ.get("IAV_ARTIFACTS", REPO / "artifacts"))
# Addresses from tools/iav DEFAULTS (control range 10.212.0.0/16); CI uses the defaults.
TRAEFIK_FRONT, TRAEFIK_APP, TRAEFIK_EDGE = "10.212.0.2", "10.212.1.2", "10.212.4.2"
API_APP, PROXY_CTL = "10.212.1.3", "10.212.2.4"


def docker_exe() -> str:
    exe = shutil.which("docker")
    if exe:
        return exe
    candidate = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Docker/Docker/resources/bin/docker.exe"
    return str(candidate)


def docker(*args: str, input: str | None = None, timeout: int = 60) -> subprocess.CompletedProcess:
    env = {**os.environ, "MSYS_NO_PATHCONV": "1"}
    return subprocess.run([docker_exe(), *args], input=input, capture_output=True, text=True, timeout=timeout,
                          env=env)


def api(method: str, path: str, body: dict | None = None, token: str | None = None,
        origin: str | None = BASE) -> tuple[int, object]:
    headers = {"Accept": "application/json"}
    data = None
    if method != "GET":
        headers["Content-Type"] = "application/json"
        if origin:
            headers["Origin"] = origin
        data = json.dumps(body or {}).encode()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310 — our own loopback URL
            raw = resp.read()
            return resp.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            return exc.code, json.loads(raw)
        except ValueError:
            return exc.code, raw.decode(errors="replace")


def wait(token: str, iid: str, until: tuple[str, ...], timeout: float = 180) -> dict:
    deadline = time.monotonic() + timeout
    while True:
        _, inst = api("GET", f"/api/instances/{iid}", token=token)
        if inst["status"] in until or time.monotonic() > deadline:
            return inst
        time.sleep(0.5)


@pytest.fixture(scope="session")
def token() -> str:
    user, password = os.environ.get("IAV_TEST_USERNAME"), os.environ.get("IAV_TEST_PASSWORD")
    if user and password:
        status, body = api("POST", "/api/login", {"username": user, "password": password})
        assert status == 200, f"login failed: HTTP {status}"
        return body["token"]
    saved = Path.home() / ".iav" / "token"
    if saved.exists():
        tok = saved.read_text(encoding="utf-8").strip()
        if api("GET", "/api/me", token=tok)[0] == 200:
            return tok
    pytest.skip("no IAV credentials: set IAV_TEST_USERNAME/IAV_TEST_PASSWORD or run `iav login`")
    raise AssertionError


def launch(token: str, lab: str = "acme-shop-sqli", variant: str | None = None) -> dict:
    body = {"lab": lab, **({"variant": variant} if variant else {})}
    status, inst = api("POST", "/api/instances", body, token=token)
    assert status == 202, f"launch {lab}: HTTP {status} {inst}"
    inst = wait(token, inst["id"], ("running", "failed"))
    assert inst["status"] == "running", f"launch {lab}: {inst['status']} {inst.get('error')}"
    return inst


def stop(token: str, iid: str) -> None:
    api("POST", f"/api/instances/{iid}/stop", {}, token=token)
    wait(token, iid, ("stopped", "failed"))


@pytest.fixture(scope="session")
def pair(token):
    """Two running acme-shop-sqli instances (A and B) for the isolation tests; stopped afterwards."""
    a = launch(token)
    b = launch(token)
    yield a, b
    stop(token, a["id"])
    stop(token, b["id"])


def container(iid: str, service: str) -> str:
    label = "iav.role=sidecar" if service == "iav-sidecar" else f"com.docker.compose.service={service}"
    out = docker("ps", "-q", "--filter", f"label=iav.instance={iid}", "--filter", f"label={label}").stdout.split()
    assert len(out) == 1, f"expected one {service} container for {iid}, found {len(out)}"
    return out[0]


def ip_on(cid: str, network_suffix: str) -> str:
    nets = json.loads(docker("inspect", "--format", "{{json .NetworkSettings.Networks}}", cid).stdout)
    for name, net in nets.items():
        if name.endswith(network_suffix):
            return net["IPAddress"]
    raise AssertionError(f"{cid} isn't on a network ending in {network_suffix}")


PROBE = r"""
import socket, sys
host, port = sys.argv[1], int(sys.argv[2])
try:
    ip = socket.gethostbyname(host)
except OSError:
    print("dns-fail"); sys.exit()
s = socket.socket(); s.settimeout(3)
try:
    s.connect((ip, port)); print("open")
except ConnectionRefusedError:
    print("refused")
except socket.timeout:
    print("timeout")
except OSError as e:
    print("unreachable")
"""


def probe_from_lab(cid: str, host: str, port: int) -> str:
    """TCP connect from inside a lab container (python is in the lab images)."""
    return docker("exec", cid, "python", "-c", PROBE, host, str(port), timeout=30).stdout.strip()


def probe_from_sidecar(cid: str, host: str, port: int) -> str:
    """TCP connect from the sidecar (busybox nc; no python there)."""
    r = docker("exec", cid, "nc", "-z", "-w", "3", host, str(port), timeout=30)
    return "open" if r.returncode == 0 else "blocked"


def bytes_from_sidecar(cid: str, host: str, port: int) -> int:
    """Bytes a raw HTTP request gets back (HAProxy accepts, then drops sources other than Traefik)."""
    r = docker("exec", cid, "sh", "-c",
               f"printf 'GET / HTTP/1.0\\r\\n\\r\\n' | nc -w 3 {host} {port} | wc -c", timeout=30)
    return int((r.stdout.strip() or "0").split()[0])
