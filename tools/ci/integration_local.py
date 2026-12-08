"""Run the integration tests on a throwaway stack, the way CI's integration job does: a fresh data volume and a
throwaway account whose password is generated here and never printed. Your own data volume, account and saved
token are never used. If your stack is running, it's stopped for the run and started again afterwards on its own
data volume, with the images this run built.

    python tools/ci/integration_local.py [--lab-test] [--no-build] [PYTEST ARGS...]

    python tools/ci/integration_local.py test_bench.py      # the benchmark end-to-end test only
    python tools/ci/integration_local.py --lab-test          # iav lab test, then every integration test

PYTEST ARGS are passed to pytest, run in tests/integration (default: every test there). The Python running this
needs tests/integration/requirements.txt (pytest; Playwright and a browser for test_browser.py). Lab images must
be built (`iav labs build`). It refuses to start while lab instances exist: they belong to your stack's database.
Stdlib only, so it runs on Windows and on CI's Linux.
"""

from __future__ import annotations

import argparse
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
IAV = [sys.executable, str(REPO / "tools" / "iav")]
USERNAME = "it-local"


def docker_exe() -> str:
    exe = shutil.which("docker")
    if exe:
        return exe
    candidate = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Docker/Docker/resources/bin/docker.exe"
    if candidate.exists():
        return str(candidate)
    sys.exit("integration_local: docker not found on PATH")


def docker(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([docker_exe(), *args], capture_output=True, text=True, timeout=120)


def iav(*args: str, env: dict[str, str], stdin: str | None = None, check: bool = True) -> int:
    print(f"\n$ iav {' '.join(args)}", flush=True)
    code = subprocess.run([*IAV, *args], env=env, input=stdin, text=True).returncode
    if check and code != 0:
        raise SystemExit(f"integration_local: `iav {args[0]}` failed with exit {code}")
    return code


def running_stack_volume() -> str | None:
    """The data volume of the running iav-api, or None if the stack isn't running."""
    r = docker("inspect", "--format", '{{.State.Running}} {{range .Mounts}}{{if eq .Destination "/var/lib/iav"}}'
               '{{.Name}}{{end}}{{end}}', "iav-api")
    if r.returncode != 0:
        return None
    running, _, volume = r.stdout.strip().partition(" ")
    return volume if running == "true" and volume else None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--lab-test", action="store_true", help="run `iav lab test` before the integration tests")
    parser.add_argument("--no-build", action="store_true", help="start the stack without rebuilding its images")
    args, pytest_args = parser.parse_known_args()

    projects = docker("ps", "-a", "--filter", "label=iav.instance", "--format",
                      '{{.Label "com.docker.compose.project"}}').stdout.split()
    if projects:
        sys.exit(f"integration_local: lab instances exist ({', '.join(sorted(set(projects)))}). They belong to "
                 "your stack's database: stop them first (in the UI, or `iav down --stop-instances`).")
    own_volume = running_stack_volume()
    volume = f"iav-test-{secrets.token_hex(3)}"
    if docker("volume", "inspect", volume).returncode == 0:
        sys.exit(f"integration_local: volume {volume} already exists; run again")
    tmp = Path(tempfile.mkdtemp(prefix="iav-it-"))
    password = secrets.token_urlsafe(24)
    env = {**os.environ, "IAV_DATA_VOLUME": volume, "IAV_TOKEN_FILE": str(tmp / "token"),
           "IAV_TEST_USERNAME": USERNAME}
    print(f"throwaway stack: data volume {volume}, account {USERNAME} (password generated, not shown)")
    if own_volume:
        print(f"your stack is running on {own_volume}: stopping it for the run")

    lab_code, code = 0, 1
    try:
        if own_volume:
            iav("down", env={**os.environ, "IAV_DATA_VOLUME": own_volume})
        iav("up", *(["--no-build"] if args.no_build else []), env=env)
        iav("setup", "--username", USERNAME, "--password-stdin", env=env, stdin=password + "\n")
        env["IAV_TEST_PASSWORD"] = password
        if args.lab_test:
            lab_code = iav("lab", "test", env=env, check=False)
        print(f"\n$ pytest -q -rf {' '.join(pytest_args)}  (in tests/integration)", flush=True)
        code = subprocess.run([sys.executable, "-m", "pytest", "-q", "-rf", *pytest_args],
                              cwd=REPO / "tests" / "integration", env=env).returncode
    finally:
        print("\ncleaning up the throwaway stack", flush=True)
        iav("down", "--stop-instances", env=env, check=False)
        removed = docker("volume", "rm", volume)
        print(f"volume {volume}: {'removed' if removed.returncode == 0 else 'NOT removed: ' + removed.stderr.strip()}")
        shutil.rmtree(tmp, ignore_errors=True)
        if own_volume:
            print(f"starting your stack again on {own_volume}")
            iav("up", "--no-build", env={**os.environ, "IAV_DATA_VOLUME": own_volume}, check=False)
    print(f"\nintegration_local: pytest exit {code}" + (f", iav lab test exit {lab_code}" if args.lab_test else ""))
    return code or lab_code


if __name__ == "__main__":
    sys.exit(main())
