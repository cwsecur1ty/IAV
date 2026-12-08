"""iav — host-side commands for running IAV locally (stdlib only; Python 3.10+).

Stack:
    python tools/iav up [--no-build]     preflight, build the control-plane images and start the stack
    python tools/iav down [--stop-instances]
    python tools/iav status               stack containers, plus instances when you're signed in
    python tools/iav doctor               every preflight check, with PASS / WARN / FAIL
    python tools/iav setup-code           show the one-time first-run code (never logged by the API)
    python tools/iav labs build [ID…]     build lab images with the local Docker (nothing is pushed)
    python tools/iav logs [SERVICE]

Instances (through the API with a token, like the UI):
    python tools/iav login | logout
    python tools/iav instances [--all]
    python tools/iav launch LAB [--variant V] [--ttl MINUTES]
    python tools/iav stop|reset|extend ID [--minutes N]

On Windows use the wrapper: .\\iav.ps1 <command>. Settings come from the defaults below, overridden by
KEY=VALUE lines in `iav.local.env` at the repo root (git-ignored) or by the environment. The token is saved in
~/.iav/token, or in the file IAV_TOKEN_FILE names.
"""

from __future__ import annotations

import argparse
import codecs
import errno
import getpass
import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Sequence
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
COMPOSE_FILE = REPO / "deploy" / "compose.yaml"
LABS_DIR = REPO / "labs"
# IAV_TOKEN_FILE keeps a token somewhere else: tools/ci/integration_local.py's throwaway stack uses it, so a test
# run never reads or replaces the token saved for your own account.
TOKEN_FILE = Path(os.environ.get("IAV_TOKEN_FILE") or Path.home() / ".iav" / "token")

DEFAULTS = {
    "IAV_BIND": "127.0.0.1",
    "IAV_UI_PORT": "8470",
    "IAV_LABS_HTTP_PORT": "80",
    # Below Windows' dynamic range (49152-65535), where Hyper-V reserves blocks at boot (decision D1-2).
    "IAV_PORT_FIRST": "41200",
    "IAV_PORT_LAST": "41299",
    "IAV_LAB_DOMAIN": "iav.localhost",
    "IAV_SUBNET_CONTROL": "10.212.0.0/16",
    "IAV_SUBNET_POOL": "10.213.0.0/16",
    "IAV_SUBNET_PREFIX": "24",
    "IAV_MAX_INSTANCES": "6",
    "IAV_MEM_HEADROOM_MIB": "512",
    "IAV_TTL_MAX": "8h",
    "IAV_TTL_EXTEND": "1h",
    "IAV_DATA_VOLUME": "iav-data",
    # Dev only (D1-5): extra allowed origins for the Vite dev server. Never set by default.
    "IAV_DEV_ORIGINS": "",
}
LAB_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,38}[a-z0-9]$")
INSTANCE_RE = re.compile(r"^[a-z2-7]{6}$")
RUN_RE = re.compile(r"^r_[a-z2-7]{6}$")
RUNS_DIR = Path.home() / ".iav" / "runs"
# Exit code for API and connection errors. Benchmark commands use 2 (an infrastructure error, benchmark.md §7)
# so a CI job can tell a broken run from a threshold that failed (1).
API_FAIL_CODE = 1


def fail(msg: str, code: int = 1) -> None:
    print(f"iav: {msg}", file=sys.stderr)
    sys.exit(code)


def docker_exe() -> str:
    exe = shutil.which("docker")
    if exe:
        return exe
    if os.name == "nt":  # shells started before Docker Desktop was installed lack it on PATH
        candidate = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Docker/Docker/resources/bin/docker.exe"
        if candidate.exists():
            return str(candidate)
    fail("docker not found on PATH (is Docker Desktop installed and running?)")
    raise AssertionError


def read_local_env() -> dict[str, str]:
    path = REPO / "iav.local.env"
    values: dict[str, str] = {}
    if path.exists():
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            key, sep, value = line.partition("=")
            if not sep or not re.fullmatch(r"IAV_[A-Z0-9_]+", key.strip()):
                fail(f"iav.local.env line {n}: expected IAV_NAME=value")
            values[key.strip()] = value.strip()
    return values


def settings(quiet: bool = False) -> dict[str, str]:
    s = dict(DEFAULTS)
    s.update(read_local_env())
    s.update({k: v for k, v in os.environ.items() if k in DEFAULTS})
    try:
        ipaddress.IPv4Address(s["IAV_BIND"])
        control = ipaddress.IPv4Network(s["IAV_SUBNET_CONTROL"])
        pool = ipaddress.IPv4Network(s["IAV_SUBNET_POOL"])
        first, last = int(s["IAV_PORT_FIRST"]), int(s["IAV_PORT_LAST"])
        ui, labs = int(s["IAV_UI_PORT"]), int(s["IAV_LABS_HTTP_PORT"])
        prefix = int(s["IAV_SUBNET_PREFIX"])
        int(s["IAV_MAX_INSTANCES"]), int(s["IAV_MEM_HEADROOM_MIB"])
    except ValueError as exc:
        fail(f"bad setting: {exc}")
        raise AssertionError from exc
    if control.prefixlen > 21:
        fail("IAV_SUBNET_CONTROL must be /21 or larger (it holds four networks)")
    if control.overlaps(pool):
        fail("IAV_SUBNET_CONTROL and IAV_SUBNET_POOL overlap")
    if not (1024 <= first <= last <= 65535) or last - first >= 1000:
        fail("IAV_PORT_FIRST..IAV_PORT_LAST must be within 1024-65535 and span fewer than 1000 ports")
    if ui in range(first, last + 1) or labs in range(first, last + 1) or ui == labs:
        fail("IAV_UI_PORT and IAV_LABS_HTTP_PORT must differ and lie outside the TCP port range")
    if ui == 80:
        fail("IAV_UI_PORT must not be 80 (decision D0-4)")
    if not pool.prefixlen < prefix <= 29:
        fail("IAV_SUBNET_PREFIX must be longer than the pool's prefix and at most 29")
    if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{0,62}", s["IAV_DATA_VOLUME"]):
        fail("IAV_DATA_VOLUME must be a plain Docker volume name")
    if not quiet and s["IAV_BIND"] != "127.0.0.1":
        print("iav: WARNING: IAV_BIND is not 127.0.0.1 — IAV and every lab will be reachable from other hosts.",
              file=sys.stderr)
    base = int(control.network_address)
    addr = lambda off: str(ipaddress.IPv4Address(base + off))  # noqa: E731
    s.update({
        "IAV_NET_FRONT": f"{addr(0)}/24",
        "IAV_NET_APP": f"{addr(256)}/24",
        "IAV_NET_CTL": f"{addr(512)}/24",
        "IAV_NET_EDGE": f"{addr(1024)}/22",
        "IAV_IP_EDGE_FRONT": addr(2),
        "IAV_IP_EDGE_APP": addr(256 + 2),
        "IAV_IP_API_APP": addr(256 + 3),
        "IAV_IP_API_CTL": addr(512 + 3),
        "IAV_IP_PROXY_CTL": addr(512 + 4),
        "IAV_IP_EDGE_EDGE": addr(1024 + 2),
    })
    return s


def run(argv: list[str], env: dict[str, str] | None = None, check: bool = True,
        capture: bool = False, timeout: int | None = None) -> subprocess.CompletedProcess:
    full_env = dict(os.environ)
    if env:
        full_env.update(env)
    proc = subprocess.run(argv, env=full_env, text=True, capture_output=capture, timeout=timeout)
    if check and proc.returncode != 0:
        if capture and proc.stderr:
            print(proc.stderr, file=sys.stderr, end="")
        fail(f"command failed ({proc.returncode}): {' '.join(argv[:4])} …", proc.returncode)
    return proc


def compose(*args: str, capture: bool = False, check: bool = True) -> subprocess.CompletedProcess:
    # No default attestations: an unchanged control-plane image keeps its digest across `iav up` runs.
    env = {**settings(quiet=True), "BUILDX_NO_DEFAULT_ATTESTATIONS": "1"}
    return run([docker_exe(), "compose", "-f", str(COMPOSE_FILE), *args], env=env, capture=capture, check=check)


def instance_projects() -> list[str]:
    out = run([docker_exe(), "ps", "-a", "--filter", "label=iav.instance",
               "--format", '{{.Label "com.docker.compose.project"}}'], capture=True).stdout
    return sorted({p for p in out.split() if p})


# --- preflight (D1-2 port check, 1B address-range check) -----------------------------------------------
def powershell_json(command: str) -> list[dict]:
    proc = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                           f"{command} | ConvertTo-Json -Compress"], capture_output=True, text=True, timeout=60)
    if proc.returncode != 0 or not proc.stdout.strip():
        return []
    data = json.loads(proc.stdout)
    return data if isinstance(data, list) else [data]


def windows_excluded_ranges() -> list[tuple[int, int, bool]]:
    """(start, end, administered) from `netsh interface ipv4 show excludedportrange protocol=tcp`."""
    proc = subprocess.run(["netsh", "interface", "ipv4", "show", "excludedportrange", "protocol=tcp"],
                          capture_output=True, text=True, timeout=30)
    return parse_excluded_ranges(proc.stdout)


def parse_excluded_ranges(text: str) -> list[tuple[int, int, bool]]:
    out = []
    for line in text.splitlines():
        m = re.match(r"^\s*(\d+)\s+(\d+)\s*(\*)?\s*$", line)
        if m:
            out.append((int(m.group(1)), int(m.group(2)), bool(m.group(3))))
    return out


def iav_published_ports() -> set[int]:
    """Host ports the running iav-edge already publishes (re-running `iav up` must not flag them)."""
    proc = subprocess.run([docker_exe(), "port", "iav-edge"], capture_output=True, text=True, timeout=30)
    ports = set()
    for line in proc.stdout.splitlines():
        m = re.search(r":(\d+)\s*$", line)
        if m:
            ports.add(int(m.group(1)))
    return ports


def listening_ports() -> dict[int, str]:
    """port → who listens, for every TCP listener on the host."""
    if os.name == "nt":
        rows = powershell_json("Get-NetTCPConnection -State Listen | Select-Object LocalAddress,LocalPort,"
                               "@{n='Process';e={(Get-Process -Id $_.OwningProcess "
                               "-ErrorAction SilentlyContinue).ProcessName}}")
        return {int(r["LocalPort"]): f"{r.get('Process') or 'unknown process'} on {r['LocalAddress']}" for r in rows}
    return {}


# Port check on Linux and macOS (push review, F1). A test bind that fails doesn't always mean "in use": a
# non-root user may not bind privileged ports (below 1024 by default, EACCES), yet Docker publishes them as
# root. The check tells three cases apart and names the one it hit:
#   (a) something listens on the port                    → FAIL, naming the process when the OS shows it
#   (b) permission denied, nothing listens               → PASS, with a note that Docker publishes it as root
#   (c) permission denied and Docker runs rootless       → FAIL: rootless Docker can't publish them by default
DENIED = (errno.EACCES, errno.EPERM)


def bind_errno(bind: str, port: int) -> int | None:
    """None if this user could bind (bind, port) right now, else the errno."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind((bind, port))
        except OSError as exc:
            return exc.errno or errno.EINVAL
    return None


def parse_ss_listeners(text: str) -> list[tuple[str, int, str]]:
    """(address, port, who) from `ss -ltnpH`. `who` is empty when ss can't show the process (another user's)."""
    out = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 5 or ":" not in parts[3]:
            continue
        addr, _, port = parts[3].rpartition(":")
        if not port.isdigit():
            continue
        m = re.search(r'\("([^"]+)",pid=(\d+)', line)
        out.append((addr.strip("[]").split("%")[0], int(port), f"{m.group(1)} (pid {m.group(2)})" if m else ""))
    return out


def parse_proc_net_tcp(text: str) -> list[tuple[str, int, str]]:
    """(address, port, who) for the LISTEN rows of /proc/net/tcp or /proc/net/tcp6 (no process names there)."""
    out = []
    for line in text.splitlines()[1:]:
        f = line.split()
        if len(f) < 8 or f[3] != "0A":   # 0A = TCP_LISTEN
            continue
        hex_addr, _, hex_port = f[1].partition(":")
        raw = bytes.fromhex(hex_addr)
        if sys.byteorder == "little":     # the kernel prints each 32-bit word in host byte order
            raw = b"".join(raw[i:i + 4][::-1] for i in range(0, len(raw), 4))
        who = "a root process" if f[7] == "0" else f"a process of uid {f[7]}"
        out.append((str(ipaddress.ip_address(raw)), int(hex_port, 16), who))
    return out


def posix_listeners() -> list[tuple[str, int, str]] | None:
    """Every listening TCP socket (`ss`, else /proc/net/tcp*), or None when this host offers neither."""
    if shutil.which("ss"):
        proc = subprocess.run(["ss", "-ltnpH"], capture_output=True, text=True, timeout=30)
        if proc.returncode == 0:
            return parse_ss_listeners(proc.stdout)
    rows: list[tuple[str, int, str]] | None = None
    for name in ("/proc/net/tcp", "/proc/net/tcp6"):
        try:
            rows = (rows or []) + parse_proc_net_tcp(Path(name).read_text(encoding="ascii"))
        except OSError:
            pass
    return rows


def listener_on(listeners: list[tuple[str, int, str]], bind: str, port: int) -> str | None:
    """Who listens on `port` at an address that collides with IAV's bind address, or None."""
    for addr, p, who in listeners:
        if p == port and (bind == "0.0.0.0" or addr in (bind, "0.0.0.0", "::", "*")):
            return f"{who or 'a process this user cannot see'} on {addr}"
    return None


def docker_rootless() -> bool:
    """True when the Docker engine runs rootless (`docker info` lists name=rootless in SecurityOptions)."""
    proc = subprocess.run([docker_exe(), "info", "--format", "{{json .SecurityOptions}}"],
                          capture_output=True, text=True, timeout=30)
    return proc.returncode == 0 and "name=rootless" in proc.stdout


def check_ports_posix(bind: str, names: dict[int, str], probe=bind_errno, list_listeners=posix_listeners,
                      rootless=docker_rootless) -> list[tuple[str, str, str]]:
    busy: dict[int, str] = {}
    errors: dict[int, str] = {}
    denied_free: list[int] = []      # case (b)
    denied_rootless: list[int] = []  # case (c)
    denied_unknown: list[int] = []   # (b) or (a), but this host can't list listeners
    listeners: list[tuple[str, int, str]] | None = None
    listed = False
    is_rootless: bool | None = None
    for port in sorted(names):
        err = probe(bind, port)
        if err is None:
            continue
        if err != errno.EADDRINUSE and err not in DENIED:
            errors[port] = os.strerror(err)
            continue
        if not listed:
            listeners, listed = list_listeners(), True
        who = listener_on(listeners or [], bind, port)
        if err == errno.EADDRINUSE or who:
            busy[port] = who or ("another process (`sudo ss -ltnp` on Linux or `sudo lsof -nP -iTCP -sTCP:LISTEN` "
                                    "on macOS shows which)")
        if err in DENIED:
            if is_rootless is None:
                is_rootless = rootless()
            if is_rootless:
                denied_rootless.append(port)
            elif not who:
                (denied_unknown if listeners is None else denied_free).append(port)
    return port_results(names, bind, busy, errors, denied_free, denied_rootless, denied_unknown)


def port_results(names: dict[int, str], bind: str, busy: dict[int, str], errors: dict[int, str] | None = None,
                 denied_free: Sequence[int] = (), denied_rootless: Sequence[int] = (),
                 denied_unknown: Sequence[int] = ()) -> list[tuple[str, str, str]]:
    def some(ports) -> str:
        ports = sorted(ports)
        more = f" and {len(ports) - 5} more" if len(ports) > 5 else ""
        return ", ".join(f"{p} ({names[p]})" for p in ports[:5]) + more

    def each(items: dict[int, str], verb: str) -> str:
        rows = sorted(items.items())
        more = f" and {len(rows) - 5} more" if len(rows) > 5 else ""
        return "; ".join(f"{p} ({names[p]}) {verb} {what}" for p, what in rows[:5]) + more

    results = []
    if busy:
        results.append(("FAIL", "listeners", f"in use: {each(busy, 'is used by')}. Stop that program or move "
                        "IAV's ports in iav.local.env (for example IAV_LABS_HTTP_PORT=8080)."))
    if errors:
        results.append(("FAIL", "listeners", f"test bind failed: {each(errors, 'gave')}. Is IAV_BIND={bind} an "
                        "address of this host?"))
    if not busy and not errors:
        results.append(("PASS", "listeners", "nothing else listens on IAV's ports"))
    if denied_rootless:
        results.append(("FAIL", "low-ports", f"rootless Docker: {some(denied_rootless)} is a privileged port "
                        "(below 1024 by default), and rootless Docker can't publish those unless the host "
                        "allows it. Move it in iav.local.env (for example IAV_LABS_HTTP_PORT=8080; lab URLs "
                        "then end in :8080), or allow it as Docker's rootless docs describe "
                        "(net.ipv4.ip_unprivileged_port_start, or CAP_NET_BIND_SERVICE on rootlesskit)."))
    if denied_free:
        results.append(("PASS", "low-ports", f"permission denied, nothing listening: this user may not bind "
                        f"{some(denied_free)}, a privileged port, but nothing listens there. That's fine: "
                        "Docker publishes the port as root."))
    if denied_unknown:
        results.append(("WARN", "low-ports", f"permission denied, not checked: this user may not bind "
                        f"{some(denied_unknown)}, and this host has neither `ss` nor /proc/net/tcp to show "
                        "what listens there. Docker publishes the port as root; if something holds it, "
                        "starting the stack fails."))
    return results


def host_routes() -> list[tuple[str, str]]:
    """(prefix, where) for every IPv4 route on the host."""
    if os.name == "nt":
        rows = powershell_json("Get-NetRoute -AddressFamily IPv4 | "
                               "Select-Object DestinationPrefix,InterfaceAlias,NextHop")
        return [(r["DestinationPrefix"], f"interface {r.get('InterfaceAlias')!r} via {r.get('NextHop')}") for r in rows]
    if shutil.which("ip"):
        proc = subprocess.run(["ip", "-4", "route", "show", "table", "all"], capture_output=True, text=True, timeout=30)
        out = []
        for line in proc.stdout.splitlines():
            parts = line.split()
            if not parts or parts[0] in ("broadcast", "local", "unreachable", "prohibit", "blackhole"):
                continue
            prefix = "0.0.0.0/0" if parts[0] == "default" else parts[0]
            dev = parts[parts.index("dev") + 1] if "dev" in parts else "?"
            out.append((prefix, f"device {dev}"))
        return out
    return []


def docker_subnets() -> set[str]:
    proc = subprocess.run([docker_exe(), "network", "ls", "-q"], capture_output=True, text=True, timeout=30)
    ids = proc.stdout.split()
    if not ids:
        return set()
    proc = subprocess.run([docker_exe(), "network", "inspect", "--format", "{{json .IPAM.Config}}", *ids],
                          capture_output=True, text=True, timeout=30)
    subnets = set()
    for line in proc.stdout.splitlines():
        for cfg in json.loads(line or "null") or []:
            if cfg.get("Subnet"):
                subnets.add(cfg["Subnet"])
    return subnets


def route_conflicts(routes: list[tuple[str, str]], ranges: dict[str, str], ignore: set[str]) -> list[str]:
    problems = []
    for prefix, where in routes:
        try:
            net = ipaddress.IPv4Network(prefix, strict=False)
        except ValueError:
            continue
        if net.prefixlen == 0 or net.is_loopback or net.is_multicast or str(net) in ignore \
                or net == ipaddress.IPv4Network("255.255.255.255/32"):
            continue
        for setting, value in ranges.items():
            if net.overlaps(ipaddress.IPv4Network(value)):
                problems.append(f"host route {net} ({where}) overlaps {setting}={value}")
    return problems


MIN_ENGINE = 28   # gateway_mode_ipv4=isolated on IAV's internal networks (push review F4)


def engine_version() -> str | None:
    """The Docker engine's version (`docker version`), or None when the engine can't be reached."""
    try:
        proc = subprocess.run([docker_exe(), "version", "--format", "{{.Server.Version}}"], capture_output=True,
                              text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return proc.stdout.strip() if proc.returncode == 0 and proc.stdout.strip() else None


def engine_check(version: str | None) -> tuple[str, str, str]:
    """IAV refuses engines older than MIN_ENGINE: every internal IAV network sets gateway_mode_ipv4=isolated, so
    the host has no address on it and labs can't reach host services through the gateway."""
    if version is None:
        return ("FAIL", "docker", "can't reach the Docker engine — is Docker Desktop running?")
    match = re.match(r"\s*v?(\d+)\.", version)
    if not match:
        return ("FAIL", "docker", f"engine {version!r}: can't read the version; IAV needs Docker Engine "
                                  f"{MIN_ENGINE} or later")
    if int(match.group(1)) < MIN_ENGINE:
        return ("FAIL", "docker", f"engine {version} is too old: IAV needs Docker Engine {MIN_ENGINE} or later. "
                                  "IAV's internal networks use gateway_mode_ipv4=isolated, which gives the host no "
                                  "address on them, so labs can't reach services on the host; older engines don't "
                                  "support it. Update Docker Desktop (or Docker Engine on Linux).")
    return ("PASS", "docker", f"engine {version} (IAV needs {MIN_ENGINE} or later)")


# IAV's own networks: name -> internal. Instance networks (label iav.instance) are internal too.
STACK_NETWORKS = {"iav-front": False, "iav-app": True, "iav-ctl": True, "iav-edge": True}
ISOLATED_OPT = "com.docker.network.bridge.gateway_mode_ipv4"


def network_problems(info: dict, internal: bool) -> list[str]:
    """What's wrong with one network (`docker network inspect` JSON) against the F4 settings."""
    problems = []
    if info.get("EnableIPv6"):
        problems.append("IPv6 on")
    if internal and (info.get("Options") or {}).get(ISOLATED_OPT) != "isolated":
        problems.append("host address on the network (no gateway_mode_ipv4=isolated)")
    return problems


def stale_networks() -> dict[str, list[str]]:
    """Existing IAV networks created before the F4 settings: {name: problems}. Missing networks aren't stale."""
    proc = subprocess.run([docker_exe(), "network", "ls", "-q", "--filter", "label=iav.instance"],
                          capture_output=True, text=True, timeout=30)
    names = {n: True for n in proc.stdout.split()} if proc.returncode == 0 else {}
    stale: dict[str, list[str]] = {}
    for name, internal in {**STACK_NETWORKS, **names}.items():
        proc = subprocess.run([docker_exe(), "network", "inspect", "--format", "{{json .}}", name],
                              capture_output=True, text=True, timeout=30)
        if proc.returncode != 0:
            continue
        info = json.loads(proc.stdout)
        problems = network_problems(info, internal)
        if problems:
            stale[info.get("Name") or name] = problems
    return stale


def networks_check(stale: dict[str, list[str]]) -> tuple[str, str, str]:
    if not stale:
        return ("PASS", "networks", "IAV's networks are IPv4-only and the internal ones have no host address "
                                    "(or don't exist yet)")
    listed = "; ".join(f"{name}: {', '.join(problems)}" for name, problems in sorted(stale.items()))
    return ("WARN", "networks", f"created before the isolated-gateway setting (push review F4): {listed}. "
                                "`iav up` recreates the stack's networks (stop lab instances first).")


def preflight(s: dict[str, str]) -> list[tuple[str, str, str]]:
    """[(status, check, message)] with status PASS / WARN / FAIL."""
    results: list[tuple[str, str, str]] = [engine_check(engine_version())]   # 0. Docker Engine 28+
    first, last = int(s["IAV_PORT_FIRST"]), int(s["IAV_PORT_LAST"])
    ui, labs = int(s["IAV_UI_PORT"]), int(s["IAV_LABS_HTTP_PORT"])
    wanted = {ui: "IAV_UI_PORT", labs: "IAV_LABS_HTTP_PORT",
              **{p: f"IAV_PORT_FIRST..IAV_PORT_LAST ({first}-{last})" for p in range(first, last + 1)}}

    # 1. Windows excluded port ranges (Hyper-V / WinNAT reservations; D1-2)
    if os.name == "nt":
        bad = []
        for start, end, admin in windows_excluded_ranges():
            hit = sorted({name for p, name in wanted.items() if start <= p <= end})
            if hit:
                admin_note = " (administered)" if admin else ""
                bad.append(f"excluded range {start}-{end}{admin_note} overlaps {', '.join(hit)}")
        if bad:
            results.append(("FAIL", "ports", "; ".join(bad) + ". Windows won't let anything bind there "
                            "(netsh interface ipv4 show excludedportrange protocol=tcp). Move the range in "
                            "iav.local.env, e.g. IAV_PORT_FIRST/IAV_PORT_LAST."))
        else:
            results.append(("PASS", "ports", "no Windows excluded port range overlaps the UI, lab HTTP or TCP ports"))

    # 2. Ports something else already listens on (ports the running iav-edge publishes are ours)
    ours = iav_published_ports()
    todo = {p: name for p, name in wanted.items() if p not in ours}
    if os.name == "nt":
        busy = {p: who for p, who in listening_ports().items() if p in todo}
        results.extend(port_results(todo, s["IAV_BIND"], busy))
    else:
        results.extend(check_ports_posix(s["IAV_BIND"], todo))

    # 3. Host and VPN routes vs the control and instance ranges
    routes = host_routes()
    if not routes:
        results.append(("WARN", "routes", "couldn't read the host's routes (Get-NetRoute / ip route); not checked"))
    else:
        problems = route_conflicts(routes, {"IAV_SUBNET_CONTROL": s["IAV_SUBNET_CONTROL"],
                                            "IAV_SUBNET_POOL": s["IAV_SUBNET_POOL"]}, ignore=docker_subnets())
        if problems:
            results.append(("FAIL", "routes", "; ".join(problems[:5]) + ". Traffic to those addresses would "
                            "go to IAV instead (or the reverse). Choose other ranges in iav.local.env "
                            "(IAV_SUBNET_CONTROL, IAV_SUBNET_POOL)."))
        else:
            results.append(("PASS", "routes", f"no host or VPN route overlaps {s['IAV_SUBNET_CONTROL']} or "
                                              f"{s['IAV_SUBNET_POOL']} ({len(routes)} routes checked)"))

    # 4. IAV networks created before F4 (an upgraded install)
    results.append(networks_check(stale_networks()))

    # 5. Dev origins (D1-5)
    if s["IAV_DEV_ORIGINS"].strip():
        results.append(("WARN", "dev-origins", f"IAV_DEV_ORIGINS={s['IAV_DEV_ORIGINS']} — the API also accepts "
                                               "requests from the Vite dev server. Development only."))
    return results


def print_results(results: list[tuple[str, str, str]]) -> None:
    for status, name, msg in results:
        print(f"  {status:<4}  {name:<12} {msg}")


# --- stack commands ------------------------------------------------------------------------------------
def cmd_up(args: argparse.Namespace) -> None:
    s = settings()
    print("preflight:")
    results = preflight(s)
    print_results(results)
    if any(status == "FAIL" for status, _, _ in results):
        fail("preflight failed; nothing was started")
    if s["IAV_DEV_ORIGINS"].strip():
        print(f"\niav: WARNING: development mode — IAV_DEV_ORIGINS={s['IAV_DEV_ORIGINS']}. Never run this way "
              "outside development.", file=sys.stderr)
    if not args.no_build:
        compose("--profile", "images", "build")
    recreate_stale_networks()
    compose("up", "-d", "--wait", "--remove-orphans")
    host = "127.0.0.1" if s["IAV_BIND"] == "127.0.0.1" else s["IAV_BIND"]
    print(f"\nIAV is up: http://{host}:{s['IAV_UI_PORT']}")
    print("First run? Show the one-time setup code with:  .\\iav.ps1 setup-code")


def recreate_stale_networks() -> None:
    """Networks from before F4 must be recreated with the containers on them: Compose would recreate a changed
    network in place but reconnect a running container without its static addresses (seen on Traefik)."""
    stale = sorted(name for name in stale_networks() if name in STACK_NETWORKS)
    if not stale:
        return
    projects = instance_projects()
    if projects:
        fail(f"IAV's networks ({', '.join(stale)}) predate the isolated-gateway setting (push review F4) and must "
             f"be recreated, but {len(projects)} lab instance(s) still use them ({', '.join(projects)}). Stop them "
             "in the UI, or run `iav down --stop-instances`, then `iav up` again.")
    print(f"recreating IAV's networks ({', '.join(stale)}): they predate the isolated-gateway setting "
          "(push review F4); the stack restarts, data is kept")
    compose("down", "--remove-orphans")


def cmd_down(args: argparse.Namespace) -> None:
    projects = instance_projects()
    if projects and not args.stop_instances:
        fail(f"{len(projects)} lab instance(s) still exist ({', '.join(projects)}). Stop them in the UI first, "
             "or pass --stop-instances to remove them now.")
    for project in projects:
        print(f"removing lab instance {project}")
        run([docker_exe(), "compose", "-p", project, "down", "-v", "--remove-orphans", "--timeout", "5"])
    compose("down", "--remove-orphans")


def cmd_status(_args: argparse.Namespace) -> None:
    compose("ps")
    projects = instance_projects()
    print(f"\nlab instance projects in Docker: {', '.join(projects) if projects else 'none'}")
    token = read_token()
    if token:
        try:
            show_instances(api("GET", "/api/instances", token=token), active_only=True)
        except SystemExit:
            print("(signed-in view unavailable — run `iav login` again)")


def cmd_doctor(_args: argparse.Namespace) -> None:
    s = settings()
    results = preflight(s)
    for image in ("localhost/iav-edge:dev", "localhost/iav-api:dev", "localhost/iav-sidecar:dev",
                  "localhost/iav-solver:dev"):
        ok = subprocess.run([docker_exe(), "image", "inspect", image], capture_output=True, timeout=30).returncode == 0
        results.append(("PASS", "image", f"{image} is built") if ok
                       else ("WARN", "image", f"{image} isn't built yet — `iav up` builds it"))
    for lab_dir in sorted(p for p in LABS_DIR.iterdir() if (p / "lab.yaml").exists()):
        lab_id, version = lab_meta(lab_dir)
        for service in lab_services(lab_dir):
            tag = f"localhost/iav-lab-{lab_id}-{service}:{version}"
            ok = subprocess.run([docker_exe(), "image", "inspect", tag], capture_output=True,
                                timeout=30).returncode == 0
            results.append(("PASS", "lab image", f"{tag} is built") if ok
                           else ("WARN", "lab image", f"{tag} isn't built — run `iav labs build {lab_id}`"))
    running = subprocess.run([docker_exe(), "ps", "--filter", "name=^iav-(edge|api|socket-proxy)$", "--format",
                              "{{.Names}} {{.Status}}"], capture_output=True, text=True, timeout=30).stdout.split("\n")
    running = [r for r in running if r.strip()]
    results.append(("PASS", "stack", "; ".join(running)) if len(running) == 3
                   else ("WARN", "stack", f"{len(running)}/3 control-plane containers running — `iav up` starts them"))
    print_results(results)
    if any(status == "FAIL" for status, _, _ in results):
        sys.exit(1)


def cmd_setup_code(_args: argparse.Namespace) -> None:
    proc = run([docker_exe(), "exec", "iav-api", "cat", "/var/lib/iav/setup-code"], capture=True, check=False)
    if proc.returncode != 0:
        if "No such container" in proc.stderr or "is not running" in proc.stderr:
            fail("iav-api isn't running — start IAV with .\\iav.ps1 up")
        fail("no setup code: IAV is already set up (sign in with your account)")
    print(proc.stdout.strip())


def lab_meta(lab_dir: Path) -> tuple[str, str]:
    text = (lab_dir / "lab.yaml").read_text(encoding="utf-8")
    lab_id = re.search(r"^id:\s*([a-z0-9-]+)\s*$", text, re.M)
    version = re.search(r"^version:\s*([0-9]+\.[0-9]+\.[0-9]+)\s*$", text, re.M)
    if not lab_id or not version:
        fail(f"{lab_dir.name}/lab.yaml: can't read id/version")
    return lab_id.group(1), version.group(1)


def lab_services(lab_dir: Path) -> list[str]:
    src = lab_dir / "src"
    return sorted(p.name for p in src.iterdir() if (p / "Dockerfile").exists()) if src.exists() else []


def cmd_labs_build(args: argparse.Namespace) -> None:
    wanted = args.ids or sorted(p.name for p in LABS_DIR.iterdir() if (p / "lab.yaml").exists())
    for lab_name in wanted:
        if not LAB_ID_RE.fullmatch(lab_name):
            fail(f"bad lab id: {lab_name}")
        lab_dir = LABS_DIR / lab_name
        if not (lab_dir / "lab.yaml").exists():
            fail(f"no such lab: {lab_name}")
        lab_id, version = lab_meta(lab_dir)
        services = lab_services(lab_dir)
        if not services:
            print(f"{lab_id}: no src/<service>/Dockerfile — nothing to build")
            continue
        for service in services:
            tag = f"localhost/iav-lab-{lab_id}-{service}:{version}"
            print(f"building {tag}")
            # --provenance=false: without it every build gets a new index digest even when nothing changed.
            run([docker_exe(), "build", "--pull=false", "--provenance=false", "-t", tag,
                 "--label", f"org.opencontainers.image.title=iav-lab-{lab_id}-{service}",
                 "--label", f"org.opencontainers.image.version={version}",
                 str(lab_dir / "src" / service)])
            digest = run([docker_exe(), "image", "inspect", "--format", "{{.Id}}", tag], capture=True).stdout.strip()
            print(f"  {tag}  {digest}")
    print("\nNothing was pushed. The API pins each image's digest when it launches an instance.")


def cmd_logs(args: argparse.Namespace) -> None:
    compose("logs", "--tail", str(args.tail), *([args.service] if args.service else []))


# --- API client (the CLI is a client like the UI: bearer token, no cookies) ------------------------------
def base_url() -> str:
    s = settings(quiet=True)
    host = "127.0.0.1" if s["IAV_BIND"] in ("127.0.0.1", "0.0.0.0") else s["IAV_BIND"]
    return f"http://{host}:{s['IAV_UI_PORT']}"


def read_token() -> str | None:
    try:
        return TOKEN_FILE.read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def write_token(token: str) -> None:
    TOKEN_FILE.parent.mkdir(mode=0o700, exist_ok=True)
    fd = os.open(TOKEN_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(token + "\n")


def api(method: str, path: str, body: dict | None = None, token: str | None = None, raw: bytes | None = None,
        text: bool = False, timeout: int = 30) -> dict | list | str | None:
    """Call IAV's API. `raw` sends bytes as the JSON body unchanged (finding submissions: a JSON document or
    JSON Lines); `text` returns the response body as text (Markdown reports)."""
    url = base_url()
    headers = {"Accept": "text/markdown" if text else "application/json"}
    data = None
    if method != "GET":
        headers["Content-Type"] = "application/json"
        headers["Origin"] = url  # the API checks Origin on every state change
        data = raw if raw is not None else json.dumps(body or {}).encode()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 — our own loopback URL
            payload = resp.read()
            if text:
                return payload.decode("utf-8")
            return json.loads(payload) if payload else None
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read()).get("detail", exc.reason)
        except ValueError:
            detail = exc.reason
        if exc.code == 401 and token:
            fail(f"{detail} Your token is missing or expired: run `iav login`.", API_FAIL_CODE)
        fail(f"{method} {path.split('?')[0]}: HTTP {exc.code}: {detail}", API_FAIL_CODE)
    except urllib.error.URLError as exc:
        fail(f"can't reach IAV at {url} ({exc.reason}) — is it up? (`iav up`)", API_FAIL_CODE)
    raise AssertionError


def need_token() -> str:
    token = read_token()
    if not token:
        fail("not signed in — run `iav login` first", API_FAIL_CODE)
    return token


def strip_bom(text: str) -> str:
    """Windows PowerShell 5.1 starts input it pipes to a program with a UTF-8 byte-order mark
    (`$pw | .\\iav.ps1 setup --password-stdin`). It isn't data: without this, the account's password would
    silently start with U+FEFF and signing in to the UI with the real password would fail."""
    for bom in (codecs.BOM_UTF8.decode("utf-8"), codecs.BOM_UTF8.decode("latin-1")):  # read as UTF-8 or ANSI
        if text.startswith(bom):
            return text[len(bom):]
    return text


def read_password_stdin() -> str:
    return strip_bom(sys.stdin.readline().rstrip("\r\n"))


def cmd_login(args: argparse.Namespace) -> None:
    username = args.username or strip_bom(input("Username: ")).strip()
    password = read_password_stdin() if args.password_stdin else getpass.getpass("Password: ")
    result = api("POST", "/api/login", {"username": username, "password": password})
    write_token(result["token"])
    print(f"Signed in as {result['user']['username']}. Token saved to {TOKEN_FILE} (expires after 8 h idle).")


def cmd_logout(_args: argparse.Namespace) -> None:
    token = read_token()
    if token:
        try:
            api("POST", "/api/logout", {}, token=token)
        except SystemExit:
            pass
        TOKEN_FILE.unlink(missing_ok=True)
    print("Signed out.")


def fmt_left(expires: str | None) -> str:
    if not expires:
        return "-"
    secs = int(time.mktime(time.strptime(expires, "%Y-%m-%dT%H:%M:%SZ")) - time.mktime(time.gmtime()))
    if secs <= 0:
        return "expired"
    return f"{secs // 3600}h{(secs % 3600) // 60:02d}m"


def show_instances(items, active_only: bool) -> None:
    rows = [i for i in items if not active_only or i["status"] in ("starting", "running", "resetting", "stopping")]
    if not rows:
        print("no instances" + (" running" if active_only else ""))
        return
    print(f"{'ID':<8} {'STATUS':<10} {'LAB':<20} {'VARIANT':<11} {'LEFT':<8} ACCESS")
    for i in rows:
        access = ", ".join(a["tcp"] + f" ({a['service']})" for a in i.get("access", [])) or "-"
        left = fmt_left(i.get("expiresAt")) if i["status"] in ("running", "resetting") else "-"
        print(f"{i['id']:<8} {i['status']:<10} {i['lab']:<20} {i['variant']:<11} {left:<8} {access}")


def cmd_instances(args: argparse.Namespace) -> None:
    show_instances(api("GET", "/api/instances", token=need_token()), active_only=not args.all)


def wait_for(token: str, iid: str, until: tuple[str, ...], timeout: int = 300, start: dict | None = None,
             quiet: bool = False) -> dict:
    """Poll until the instance reaches a status in `until`, printing each step as it finishes (steps already
    finished in `start`, e.g. the launch steps before a stop, aren't printed again)."""
    deadline = time.monotonic() + timeout
    shown: set[str] = {f"{s['id']}:{s['state']}" for s in (start or {}).get("steps", [])
                       if s["state"] in ("done", "failed")}
    while True:
        inst = api("GET", f"/api/instances/{iid}", token=token)
        for step in inst.get("steps", []):
            key = f"{step['id']}:{step['state']}"
            if step["state"] in ("done", "failed") and key not in shown:
                shown.add(key)
                if not quiet:
                        print(f"  {step['state']:<6} {step['label']}: {step.get('detail') or ''}")
        if inst["status"] in until or time.monotonic() > deadline:
            return inst
        time.sleep(1)


def cmd_launch(args: argparse.Namespace) -> None:
    if not LAB_ID_RE.fullmatch(args.lab):
        fail(f"bad lab id: {args.lab}")
    token = need_token()
    body = {"lab": args.lab, **({"variant": args.variant} if args.variant else {}),
            **({"ttlMinutes": args.ttl} if args.ttl else {})}
    inst = api("POST", "/api/instances", body, token=token)
    print(f"launching {inst['id']} ({inst['lab']}, {inst['variant']})")
    inst = wait_for(token, inst["id"], ("running", "failed"))
    if inst["status"] != "running":
        fail(f"{inst['id']} {inst['status']}: {inst.get('error')}")
    show_instances([inst], active_only=False)


def instance_cmd(action: str):
    def handler(args: argparse.Namespace) -> None:
        if not INSTANCE_RE.fullmatch(args.id):
            fail(f"bad instance id: {args.id}")
        token = need_token()
        body = {"minutes": args.minutes} if action == "extend" and args.minutes else {}
        inst = api("POST", f"/api/instances/{args.id}/{action}", body, token=token)
        if action == "stop":
            inst = wait_for(token, args.id, ("stopped", "failed"), start=inst)
        elif action == "reset":
            inst = wait_for(token, args.id, ("running", "failed"), start=inst)
        expiry = ""
        if inst.get("expiresAt") and inst["status"] == "running":
            expiry = f", expires {inst['expiresAt']} ({fmt_left(inst['expiresAt'])} left)"
        print(f"{inst['id']}: {inst['status']}{expiry}")
    return handler



# --- benchmark runs (slice 2A; benchmark.md §6.2, §7) --------------------------------------------------
# Exit codes: 0 done (thresholds met), 1 a threshold failed or records were rejected, 2 infrastructure error.
THRESHOLD_RE = re.compile(r"^(precision|recall|f1|precisionDecoysOnly)(?:\[method=([a-z-]+)\])?=([0-9.]+)$")


def bench_mode() -> None:
    global API_FAIL_CODE
    API_FAIL_CODE = 2


def check_run(run_id: str) -> None:
    if not RUN_RE.fullmatch(run_id):
        fail(f"bad run id: {run_id} (expected r_ and 6 letters or digits)", 2)


def write_targets(doc: dict, out: Path) -> tuple[Path, Path]:
    """targets.json (the run's targets document) and targets.txt (one URL, or host:port, per line)."""
    out.mkdir(parents=True, exist_ok=True)
    js, txt = out / "targets.json", out / "targets.txt"
    js.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    txt.write_text("".join((t["url"] or f"{t['host']}:{t['port']}") + "\n" for t in doc["targets"]),
                   encoding="utf-8")
    return js, txt


def show_runs(runs: list) -> None:
    if not runs:
        print("no runs")
        return
    print(f"{'RUN':<9} {'STATUS':<8} {'SUITE':<14} {'LEFT':<8} {'FINDINGS':<9} INSTANCES")
    for r in runs:
        left = fmt_left(r.get("expiresAt")) if r["status"] in ("starting", "ready") else "-"
        insts = ", ".join(f"{i['instance']} {i['lab']}" + (" (control)" if i["control"] else "")
                          for i in r["instances"])
        print(f"{r['id']:<9} {r['status']:<8} {r['suite']:<14} {left:<8} {r['findings']:<9} {insts}")


def cmd_bench_run(args: argparse.Namespace) -> None:
    bench_mode()
    if not args.external:
        fail("containerised runs come with slice 2D; use --external", 2)
    if not LAB_ID_RE.fullmatch(args.suite):
        fail(f"bad suite name: {args.suite}", 2)
    token = need_token()
    body = {"suite": args.suite, "mode": "external", "withControls": args.with_controls,
            **({"timeoutMinutes": args.timeout} if args.timeout else {}),
            **({"labs": args.labs.split(",")} if args.labs else {})}
    run = api("POST", "/api/runs", body, token=token, timeout=120)
    print(f"run {run['id']}: {run['suite']}, external, {len(run['instances'])} instance(s), "
          f"expires {run['expiresAt']}")
    for i in run["instances"]:
        print(f"  {i['instance']}  {i['lab']} {i['labVersion']} ({i['variant']})")
    if args.no_wait:
        return
    deadline = time.monotonic() + args.wait_timeout
    while run["status"] == "starting" and time.monotonic() < deadline:
        time.sleep(2)
        run = api("GET", f"/api/runs/{run['id']}", token=token)
    if run["status"] != "ready":
        fail(f"run {run['id']} is {run['status']}: {run.get('error') or 'not ready in time'}", 2)
    doc = api("GET", f"/api/runs/{run['id']}/targets", token=token)
    js, txt = write_targets(doc, Path(args.out) if args.out else RUNS_DIR / run["id"])
    print(f"ready: {len(doc['targets'])} target(s), active until {doc['expiresAt']}")
    for t in doc["targets"]:
        print(f"  {t['url'] or t['host'] + ':' + str(t['port'])}  {t['lab']}/{t['service']}"
              + (" (control)" if t["control"] else ""))
    print(f"targets: {js}\n         {txt}")
    print(f"next: scan the targets, then `iav bench submit --run {run['id']} <findings file>`, "
          f"`iav bench report {run['id']}` and `iav bench end {run['id']}`")


def cmd_bench_submit(args: argparse.Namespace) -> None:
    bench_mode()
    check_run(args.run)
    token = need_token()
    rejected_any = False
    for name in args.files:
        try:
            data = Path(name).read_bytes()
        except OSError as exc:
            fail(f"can't read {name}: {exc.strerror}", 2)
        res = api("POST", f"/api/runs/{args.run}/findings?adapter={args.adapter}", token=token, raw=data,
                  timeout=300)
        print(f"{name}: submission {res['n']}: {res['accepted']} accepted, {res['rejected']} rejected")
        for err in res.get("errors", [])[:10]:
            print(f"  record {err['record']}: {'; '.join(err['errors'])}")
        rejected_any = rejected_any or res["rejected"] > 0
    if rejected_any:
        sys.exit(1)


def cmd_bench_status(args: argparse.Namespace) -> None:
    """Starting and ready runs (--all: every run), or one run with --run. With --json, `active` is true while a
    run is ready: Tooling's C0-12 counts a run's targets as development targets only then."""
    bench_mode()
    token = need_token()
    if args.run:
        check_run(args.run)
        run = api("GET", f"/api/runs/{args.run}", token=token)
        if args.json:
            print(json.dumps(run, indent=2))
        else:
            show_runs([run])
        return
    runs = api("GET", "/api/runs", token=token)
    if not args.all:
        runs = [r for r in runs if r["status"] in ("starting", "ready")]
    if args.json:
        print(json.dumps({"active": any(r["active"] for r in runs), "runs": runs}, indent=2))
    else:
        show_runs(runs)


def parse_thresholds(spec: str) -> list[tuple[str, str | None, float]]:
    out = []
    for part in filter(None, (p.strip() for p in spec.split(","))):
        m = THRESHOLD_RE.fullmatch(part)
        if not m:
            fail(f"bad threshold {part!r}: use e.g. recall=0.8 or recall[method=authenticated]=0.9", 2)
        out.append((m[1], m[2], float(m[3])))
    return out


def check_thresholds(report: dict, thresholds: list[tuple[str, str | None, float]],
                     max_fp_decoy: int | None) -> list[str]:
    """The thresholds the report misses (an empty list means all met). A metric with no data misses."""
    failed = []
    for metric, method, minimum in thresholds:
        if method:
            value = (report["breakdowns"]["byMethod"].get(method) or {}).get(metric)
            label = f"{metric}[method={method}]"
        else:
            value, label = report["metrics"].get(metric), metric
        if value is None or value < minimum:
            failed.append(f"{label} {'(no data)' if value is None else value} < {minimum}")
    if max_fp_decoy is not None and report["metrics"]["fpDecoy"] > max_fp_decoy:
        failed.append(f"fpDecoy {report['metrics']['fpDecoy']} > {max_fp_decoy}")
    return failed


def cmd_bench_report(args: argparse.Namespace) -> None:
    bench_mode()
    check_run(args.run)
    thresholds = parse_thresholds(args.fail_under or "")
    token = need_token()
    flags = "&".join(f"{k}=true" for k, v in (("strictCwe", args.strict_cwe), ("strictLocation", args.strict_location),
                                              ("includeInfo", args.include_info)) if v)
    query = f"?{flags}" if flags else ""
    report = api("GET", f"/api/runs/{args.run}/report{query}", token=token, timeout=120)
    if args.format == "md":
        sep = "&" if query else "?"
        text = api("GET", f"/api/runs/{args.run}/report{query}{sep}format=md", token=token, text=True, timeout=120)
    else:
        text = json.dumps(report, indent=2) + "\n"
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        m = report["metrics"]
        print(f"{args.out}: precision {m['precision']}, recall {m['recall']}, F1 {m['f1']} "
              f"(TP {m['tp']}, FP {m['fp']}, FN {m['fn']})")
    else:
        sys.stdout.write(text)
    failed = check_thresholds(report, thresholds, args.max_fp_decoy)
    for line in failed:
        print(f"iav: threshold failed: {line}", file=sys.stderr)
    if failed:
        sys.exit(1)


def cmd_bench_end(args: argparse.Namespace) -> None:
    bench_mode()
    check_run(args.run)
    run = api("POST", f"/api/runs/{args.run}/end", {}, token=need_token())
    print(f"run {run['id']}: {run['status']} ({run['endReason']}); its instances are being removed")


# --- first run and lab tests (slice 1C) ----------------------------------------------------------------
def read_setup_code() -> str:
    proc = run([docker_exe(), "exec", "iav-api", "cat", "/var/lib/iav/setup-code"], capture=True, check=False)
    if proc.returncode != 0:
        fail("no setup code: IAV is already set up, or iav-api isn't running")
    return proc.stdout.strip()


def cmd_setup(args: argparse.Namespace) -> None:
    """Complete the first run from the terminal (scripts and CI): setup code + a new account."""
    password = read_password_stdin() if args.password_stdin else getpass.getpass("New password: ")
    result = api("POST", "/api/setup", {"code": read_setup_code(), "username": args.username, "password": password})
    write_token(result["token"])
    print(f"IAV is set up: account {result['user']['username']} created, signed in (token in {TOKEN_FILE}).")


SOLVER_IMAGE = "localhost/iav-solver:dev"
SOLVER_BUDGET = 120
FLAG_RE = re.compile(r"^IAV\{[0-9a-f]{32}\}$")


def verify_flag(iid: str, flag_id: str, candidate: str) -> bool:
    """Ask iav-api whether a captured value is this instance's flag. It answers only match / no match."""
    proc = subprocess.run([docker_exe(), "exec", "-i", "iav-api", "python", "-m", "iav_api.flags", "verify", iid,
                           flag_id], input=candidate, capture_output=True, text=True, timeout=60)
    return proc.returncode == 0 and proc.stdout.strip() == "match"


def run_solver(lab_dir: Path, detail: dict, iid: str, variant: str) -> tuple[int, dict, str, float]:
    """Run the lab's solver in the iav-solver image on the instance's attack networks (never from the host;
    Principle 6) and return (exit code, iav.solve.v1 result, stderr tail, seconds)."""
    targets = {}
    for svc in detail["services"]:
        if svc["expose"] == "none":
            continue
        entry = {"host": svc["name"], "port": svc["port"]}
        if svc["protocol"] in ("http", "https"):
            entry["url"] = f"{svc['protocol']}://{svc['name']}:{svc['port']}"
        targets[svc["name"]] = entry
    networks = [f"iav-{iid}_{n}" for n in (detail.get("attackBox") or {}).get("networks", ["default"])]
    name = f"iav-{iid}-solver"
    docker = docker_exe()
    subprocess.run([docker, "rm", "-f", name], capture_output=True)
    create = [docker, "create", "--name", name, "-i", "--label", f"iav.instance={iid}", "--label", "iav.role=solver",
              "--network", networks[0], "--read-only", "--tmpfs", "/tmp:size=16m", "--cap-drop", "ALL",
              "--security-opt", "no-new-privileges:true", "--user", "10001:10001", "--memory", "256m",
              "--pids-limit", "128", "--cpus", "0.5",
              "-e", "IAV_TARGETS=" + json.dumps(targets), "-e", f"IAV_INSTANCE={iid}", "-e", f"IAV_VARIANT={variant}",
              "-e", f"IAV_DEADLINE={int(time.time()) + SOLVER_BUDGET}", SOLVER_IMAGE, "-"]
    run(create, capture=True)
    try:
        for net in networks[1:]:
            run([docker, "network", "connect", net, name], capture=True)
        code = (lab_dir / detail.get("solver", "solve/solve.py")).read_bytes() if detail.get("solver") else \
            (lab_dir / "solve" / "solve.py").read_bytes()
        started = time.monotonic()
        try:
            proc = subprocess.run([docker, "start", "-a", "-i", name], input=code, capture_output=True,
                                  timeout=SOLVER_BUDGET + 30)
            exit_code = proc.returncode
            stdout, stderr = proc.stdout.decode("utf-8", "replace"), proc.stderr.decode("utf-8", "replace")
        except subprocess.TimeoutExpired:
            exit_code, stdout, stderr = 3, "", "solver exceeded its budget"
        elapsed = time.monotonic() - started
    finally:
        subprocess.run([docker, "rm", "-f", name], capture_output=True)
    result: dict = {}
    lines = [line for line in stdout.strip().splitlines() if line.strip()]
    if lines:
        try:
            result = json.loads(lines[-1])
        except ValueError:
            result = {}
    if result.get("schema") != "iav.solve.v1":
        result = {}
        exit_code = 2 if exit_code in (0, 1) else exit_code
    tail = " | ".join(FLAG_LIKE.sub("IAV{…}", line) for line in stderr.strip().splitlines()[-3:])
    return exit_code, result, tail, elapsed


FLAG_LIKE = re.compile(r"IAV\{[0-9a-f]{32}\}")


def lab_test_one(token: str, detail: dict, variant: str) -> dict:
    lab_id = detail["id"]
    spec = next((v for v in detail["variants"] if v["id"] == variant), {})
    control = bool(spec.get("control"))
    record = {"lab": lab_id, "version": detail["version"], "variant": variant, "control": control,
              "instance": None, "verdict": "FAIL", "solverExit": None, "flags": {}, "checks": {}, "notes": []}
    inst = api("POST", "/api/instances", {"lab": lab_id, "variant": variant}, token=token)
    iid = record["instance"] = inst["id"]
    try:
        inst = wait_for(token, iid, ("running", "failed"), quiet=True)
        if inst["status"] != "running":
            record["notes"].append(f"launch {inst['status']}: {inst.get('error')}")
            return record
        exit_code, result, tail, elapsed = run_solver(LABS_DIR / lab_id, detail, iid, variant)
        record["solverExit"], record["seconds"] = exit_code, round(elapsed, 1)
        captured = result.get("flags") or {}
        checks = result.get("checks") or {}
        record["checks"] = checks
        if tail:
            record["notes"].append(f"solver stderr: {tail}")
        lab_flags = [f["id"] for f in detail["flags"]]
        for fid in lab_flags:
            value = captured.get(fid)
            if value is None:
                record["flags"][fid] = "not captured"
            elif not FLAG_RE.fullmatch(str(value)):
                record["flags"][fid] = "malformed"
            else:
                record["flags"][fid] = "match" if verify_flag(iid, fid, str(value)) else "no match"
        extra = sorted(set(captured) - set(lab_flags))
        if extra:
            record["notes"].append(f"solver reported unknown flag ids: {', '.join(extra)}")
        solver_checks = detail.get("solverChecks") or []
        if control:
            keep = set(spec.get("keep") or [])
            bad_checks = [c["check"] for c in solver_checks if c["expected"] not in keep and checks.get(c["check"])]
            ok = exit_code == 1 and not captured and not bad_checks
            if bad_checks:
                record["notes"].append(f"control: checks still true: {', '.join(bad_checks)}")
        else:
            missing_checks = [c["check"] for c in solver_checks if not checks.get(c["check"])]
            ok = (exit_code == 0 and not extra and not missing_checks
                  and all(state == "match" for state in record["flags"].values()))
            if missing_checks:
                record["notes"].append(f"checks not true: {', '.join(missing_checks)}")
        record["verdict"] = "PASS" if ok else "FAIL"
        return record
    finally:
        try:
            api("POST", f"/api/instances/{iid}/stop", {}, token=token)
            wait_for(token, iid, ("stopped", "failed"), quiet=True)
        except SystemExit:
            record["notes"].append("stop failed")


def cmd_lab_test(args: argparse.Namespace) -> None:
    """lab-format §6: solver against the vulnerable variant (every flag captured and equal to the HMAC-derived
    value, every solver check true) and against each control (no flags, no check backing a non-keep entry)."""
    token = need_token()
    ids = args.ids or [lab["id"] for lab in api("GET", "/api/labs", token=token)]
    records = []
    for lab_id in ids:
        if not LAB_ID_RE.fullmatch(lab_id):
            fail(f"bad lab id: {lab_id}")
        detail = api("GET", f"/api/labs/{lab_id}", token=token)
        if not detail["launchable"]:
            records.append({"lab": lab_id, "variant": "-", "verdict": "FAIL", "notes": [detail["notLaunchableReason"]]})
            continue
        variants = [args.variant] if args.variant else [v["id"] for v in detail["variants"]
                                                         if v.get("default") or v.get("control")]
        for variant in variants:
            print(f"testing {lab_id} {detail['version']} ({variant}) …", flush=True)
            records.append(lab_test_one(token, detail, variant))
            r = records[-1]
            flags = ", ".join(f"{k}: {v}" for k, v in r.get("flags", {}).items()) or "-"
            print(f"  {r['verdict']}  instance {r.get('instance')}  solver exit {r.get('solverExit')}  "
                  f"{r.get('seconds', '-')} s  flags [{flags}]" + "".join(f"\n    note: {n}" for n in r["notes"]))
    passed = sum(1 for r in records if r["verdict"] == "PASS")
    print(f"\n{passed}/{len(records)} lab test(s) passed")
    if args.json:
        Path(args.json).write_text(json.dumps({"schema": "iav.labtest.v1", "results": records}, indent=2) + "\n",
                                   encoding="utf-8")
    sys.exit(0 if records and passed == len(records) else 1)


def main() -> None:
    parser = argparse.ArgumentParser(prog="iav", description="Run IAV locally.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("up", help="preflight, build images and start the stack")
    p.add_argument("--no-build", action="store_true", help="start without rebuilding images")
    p.set_defaults(fn=cmd_up)
    p = sub.add_parser("down", help="stop the stack (keeps data)")
    p.add_argument("--stop-instances", action="store_true", help="also remove running lab instances")
    p.set_defaults(fn=cmd_down)
    sub.add_parser("status", help="show stack and instance state").set_defaults(fn=cmd_status)
    sub.add_parser("doctor", help="run every preflight check").set_defaults(fn=cmd_doctor)
    sub.add_parser("setup-code", help="show the one-time setup code").set_defaults(fn=cmd_setup_code)
    p = sub.add_parser("labs", help="lab image commands")
    labs_sub = p.add_subparsers(dest="labs_cmd", required=True)
    b = labs_sub.add_parser("build", help="build lab images with the local Docker (no push)")
    b.add_argument("ids", nargs="*", help="lab ids (default: all)")
    b.set_defaults(fn=cmd_labs_build)
    p = sub.add_parser("logs", help="show stack logs")
    p.add_argument("service", nargs="?", choices=["edge", "api", "socket-proxy"])
    p.add_argument("--tail", type=int, default=200)
    p.set_defaults(fn=cmd_logs)
    p = sub.add_parser("setup", help="complete the first run from the terminal (setup code + account)")
    p.add_argument("--username", required=True)
    p.add_argument("--password-stdin", action="store_true", help="read the new password from stdin")
    p.set_defaults(fn=cmd_setup)
    p = sub.add_parser("lab", help="lab commands")
    lab_sub = p.add_subparsers(dest="lab_cmd", required=True)
    lt = lab_sub.add_parser("test", help="run solvers against vulnerable and control variants (lab-format §6)")
    lt.add_argument("ids", nargs="*", help="lab ids (default: every lab)")
    lt.add_argument("--variant", help="only this variant")
    lt.add_argument("--json", help="also write the results to this file")
    lt.set_defaults(fn=cmd_lab_test)
    p = sub.add_parser("login", help="sign in and save a token for the instance commands")
    p.add_argument("--username")
    p.add_argument("--password-stdin", action="store_true", help="read the password from stdin (for scripts)")
    p.set_defaults(fn=cmd_login)
    sub.add_parser("logout", help="revoke and forget the saved token").set_defaults(fn=cmd_logout)
    p = sub.add_parser("instances", help="list instances")
    p.add_argument("--all", action="store_true", help="include stopped and failed instances")
    p.set_defaults(fn=cmd_instances)
    p = sub.add_parser("launch", help="launch a lab and wait until it's ready")
    p.add_argument("lab")
    p.add_argument("--variant")
    p.add_argument("--ttl", type=int, help="time to live in minutes (default: the lab's)")
    p.set_defaults(fn=cmd_launch)
    for action, text in (("stop", "stop an instance"), ("reset", "reset an instance (same addresses and ports)"),
                         ("extend", "extend an instance's time to live")):
        p = sub.add_parser(action, help=text)
        p.add_argument("id")
        if action == "extend":
            p.add_argument("--minutes", type=int)
        p.set_defaults(fn=instance_cmd(action))
    p = sub.add_parser("bench", help="benchmark runs (external mode): run, submit, status, report, end")
    bench_sub = p.add_subparsers(dest="bench_cmd", required=True)
    b = bench_sub.add_parser("run", help="launch a suite and write its targets file")
    b.add_argument("--suite", required=True)
    b.add_argument("--external", action="store_true", help="scan from outside IAV (the only mode until 2D)")
    b.add_argument("--with-controls", action="store_true", help="also launch every patched control")
    b.add_argument("--timeout", type=int, help="minutes until the run ends and its instances go (default 60)")
    b.add_argument("--labs", help="only these labs of the suite, comma-separated")
    b.add_argument("--out", help="directory for targets.json and targets.txt (default: ~/.iav/runs/<run>)")
    b.add_argument("--wait", action="store_true", help="wait until the run is ready (the default)")
    b.add_argument("--no-wait", action="store_true", help="return once the run is created")
    b.add_argument("--wait-timeout", type=int, default=600, help="seconds to wait for the run to be ready")
    b.set_defaults(fn=cmd_bench_run)
    b = bench_sub.add_parser("submit", help="submit a scanner's findings to a run")
    b.add_argument("--run", required=True)
    b.add_argument("--adapter", default="finding.v1", choices=["finding.v1"])
    b.add_argument("files", nargs="+")
    b.set_defaults(fn=cmd_bench_submit)
    b = bench_sub.add_parser("status", help="show starting and ready runs (or one with --run)")
    b.add_argument("--run")
    b.add_argument("--all", action="store_true", help="include ended and failed runs")
    b.add_argument("--json", action="store_true")
    b.set_defaults(fn=cmd_bench_status)
    b = bench_sub.add_parser("report", help="score a run: iav.bench-report.v1 JSON or Markdown")
    b.add_argument("run")
    b.add_argument("--format", choices=["json", "md"], default="json")
    b.add_argument("--out", help="write the report to this file instead of stdout")
    b.add_argument("--fail-under", help="e.g. precision=0.95,recall=0.8,recall[method=authenticated]=0.9")
    b.add_argument("--max-fp-decoy", type=int)
    b.add_argument("--strict-cwe", action="store_true", help="match on CWE only (no CVE keys, no rule IDs)")
    b.add_argument("--strict-location", action="store_true", help="a weaker match is no match")
    b.add_argument("--include-info", action="store_true", help="score severity-info findings too")
    b.set_defaults(fn=cmd_bench_report)
    b = bench_sub.add_parser("end", help="end a run and remove its instances")
    b.add_argument("run")
    b.set_defaults(fn=cmd_bench_end)
    args = parser.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
