"""Socket-proxy deny tests: raw HTTP from inside iav-api (the only container that can reach the proxy) must get
**403 from the proxy** for every section IAV doesn't grant — never judged by docker CLI exit codes (spike d-5,
m-5). The grants are in deploy/compose.yaml; a 403 here comes from HAProxy, before the engine sees anything."""

import json

import pytest

from conftest import docker

RAW = r"""
import http.client, json, os, sys
host, port = os.environ["IAV_DOCKER_HOST"].removeprefix("tcp://").split(":")
out = {}
for spec in json.loads(sys.argv[1]):
    method, path = spec.split(" ", 1)
    c = http.client.HTTPConnection(host, int(port), timeout=10)
    c.request(method, path, body=b"{}" if method == "POST" else None, headers={"Content-Type": "application/json"})
    r = c.getresponse()
    out[spec] = r.status
    c.close()
print(json.dumps(out))
"""

DENIED = [
    "POST /build", "POST /v1.47/build", "POST /session", "POST /grpc", "GET /system/df", "GET /plugins",
    "GET /swarm", "GET /secrets", "GET /configs", "GET /services", "GET /nodes", "GET /tasks",
    "GET /distribution/alpine/json", "POST /auth", "POST /commit", "POST /exec/0123456789ab/start",
    "GET /info", "POST /swarm/init", "POST /plugins/pull",
]
ALLOWED = ["GET /_ping", "GET /version", "GET /containers/json", "GET /networks", "GET /images/json"]


def statuses(specs):
    r = docker("exec", "iav-api", "python", "-c", RAW, json.dumps(specs), timeout=120)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@pytest.fixture(scope="module")
def results():
    return statuses(DENIED + ALLOWED)


@pytest.mark.parametrize("spec", DENIED)
def test_denied_sections_get_403(results, spec):
    assert results[spec] == 403, f"{spec} -> HTTP {results[spec]}"


@pytest.mark.parametrize("spec", ALLOWED)
def test_granted_sections_answer(results, spec):
    assert results[spec] == 200, f"{spec} -> HTTP {results[spec]}"


def test_api_image_has_no_buildx():
    """CLAUDE.md invariant: docker CLI + compose plugin only (spike d-5: buildx bypasses BUILD=0)."""
    plugins = docker("exec", "iav-api", "sh", "-c", "ls /usr/local/libexec/docker/cli-plugins "
                     "/usr/local/lib/docker/cli-plugins /usr/libexec/docker/cli-plugins 2>/dev/null; "
                     "docker buildx version >/dev/null 2>&1 && echo HAS-BUILDX || echo no-buildx").stdout.split()
    assert "no-buildx" in plugins and "docker-buildx" not in plugins
    assert "docker-compose" in plugins
