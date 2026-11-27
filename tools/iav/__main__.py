"""iav — host-side commands for running IAV locally (stdlib only; Python 3.10+).

    python tools/iav up                 build the control-plane images and start the stack
    python tools/iav down [--stop-instances]
    python tools/iav status
    python tools/iav setup-code         show the one-time first-run code (never logged by the API)
    python tools/iav labs build [ID…]   build lab images with the local Docker (nothing is pushed)
    python tools/iav logs [SERVICE]

On Windows use the wrapper: .\\iav.ps1 <command>. Settings come from defaults below, overridden by
KEY=VALUE lines in `iav.local.env` at the repo root (git-ignored) or by the environment.
"""

from __future__ import annotations

import argparse
import ipaddress
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
COMPOSE_FILE = REPO / "deploy" / "compose.yaml"
LABS_DIR = REPO / "labs"

DEFAULTS = {
    "IAV_BIND": "127.0.0.1",
    "IAV_UI_PORT": "8470",
    "IAV_LABS_HTTP_PORT": "80",
    "IAV_PORT_FIRST": "49200",
    "IAV_PORT_LAST": "49299",
    "IAV_LAB_DOMAIN": "iav.localhost",
    "IAV_SUBNET_CONTROL": "10.212.0.0/16",
    "IAV_SUBNET_POOL": "10.213.0.0/16",
    "IAV_SUBNET_PREFIX": "24",
}
LAB_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,38}[a-z0-9]$")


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


def settings() -> dict[str, str]:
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
    except ValueError as exc:
        fail(f"bad setting: {exc}")
        raise AssertionError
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
    if s["IAV_BIND"] != "127.0.0.1":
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
        capture: bool = False) -> subprocess.CompletedProcess:
    full_env = dict(os.environ)
    if env:
        full_env.update(env)
    proc = subprocess.run(argv, env=full_env, text=True, capture_output=capture)
    if check and proc.returncode != 0:
        if capture and proc.stderr:
            print(proc.stderr, file=sys.stderr, end="")
        fail(f"command failed ({proc.returncode}): {' '.join(argv[:4])} …", proc.returncode)
    return proc


def compose(*args: str, capture: bool = False, check: bool = True) -> subprocess.CompletedProcess:
    # No default attestations: an unchanged control-plane image keeps its digest across `iav up` runs.
    env = {**settings(), "BUILDX_NO_DEFAULT_ATTESTATIONS": "1"}
    return run([docker_exe(), "compose", "-f", str(COMPOSE_FILE), *args], env=env, capture=capture, check=check)


def instance_projects() -> list[str]:
    out = run([docker_exe(), "ps", "-a", "--filter", "label=iav.instance",
               "--format", '{{.Label "com.docker.compose.project"}}'], capture=True).stdout
    return sorted({p for p in out.split() if p})


def cmd_up(args: argparse.Namespace) -> None:
    s = settings()
    if not args.no_build:
        compose("--profile", "images", "build")
    compose("up", "-d", "--wait", "--remove-orphans")
    host = "127.0.0.1" if s["IAV_BIND"] == "127.0.0.1" else s["IAV_BIND"]
    print(f"\nIAV is up: http://{host}:{s['IAV_UI_PORT']}")
    print("First run? Show the one-time setup code with:  .\\iav.ps1 setup-code")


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
    print(f"\nlab instances: {', '.join(projects) if projects else 'none'}")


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


def cmd_labs_build(args: argparse.Namespace) -> None:
    wanted = args.ids or sorted(p.name for p in LABS_DIR.iterdir() if (p / "lab.yaml").exists())
    for lab_name in wanted:
        if not LAB_ID_RE.fullmatch(lab_name):
            fail(f"bad lab id: {lab_name}")
        lab_dir = LABS_DIR / lab_name
        if not (lab_dir / "lab.yaml").exists():
            fail(f"no such lab: {lab_name}")
        lab_id, version = lab_meta(lab_dir)
        src = lab_dir / "src"
        services = sorted(p.name for p in src.iterdir() if (p / "Dockerfile").exists()) if src.exists() else []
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
                 str(src / service)])
            digest = run([docker_exe(), "image", "inspect", "--format", "{{.Id}}", tag], capture=True).stdout.strip()
            print(f"  {tag}  {digest}")
    print("\nNothing was pushed. The API pins each image's digest when it launches an instance.")


def cmd_logs(args: argparse.Namespace) -> None:
    compose("logs", "--tail", str(args.tail), *( [args.service] if args.service else [] ))


def main() -> None:
    parser = argparse.ArgumentParser(prog="iav", description="Run IAV locally.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("up", help="build images and start the stack")
    p.add_argument("--no-build", action="store_true", help="start without rebuilding images")
    p.set_defaults(fn=cmd_up)
    p = sub.add_parser("down", help="stop the stack (keeps data)")
    p.add_argument("--stop-instances", action="store_true", help="also remove running lab instances")
    p.set_defaults(fn=cmd_down)
    sub.add_parser("status", help="show stack and instance state").set_defaults(fn=cmd_status)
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
    args = parser.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
