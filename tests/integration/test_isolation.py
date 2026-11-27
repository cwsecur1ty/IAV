"""Spike checks a–c and v as automated tests, plus the D0-3 sidecar test and the 1A-review addition (labs and
sidecars can't reach Traefik's API). Every probe must come back anything but "open"."""

import pytest

from conftest import (API_APP, PROXY_CTL, TRAEFIK_APP, TRAEFIK_EDGE, TRAEFIK_FRONT, bytes_from_sidecar, container,
                      docker, ip_on, probe_from_lab, probe_from_sidecar)

EGRESS = [
    ("1.1.1.1", 443), ("8.8.8.8", 53), ("example.com", 443),          # internet by IP and by name
    ("host.docker.internal", 80), ("host.docker.internal", 8470),     # the host
    ("gateway.docker.internal", 80), ("http.docker.internal", 3128),  # Docker Desktop's gateway and HTTP proxy
]


# --- a: a lab container has no egress ---------------------------------------------------------------------
@pytest.mark.parametrize("host,port", EGRESS)
def test_a_lab_has_no_egress(pair, host, port):
    a, _ = pair
    assert probe_from_lab(container(a["id"], "web"), host, port) != "open"


def test_a_lab_cannot_reach_its_network_gateway(pair):
    a, _ = pair
    net = docker("network", "inspect", "--format", "{{range .IPAM.Config}}{{.Gateway}}{{end}}",
                 a["network"]["name"]).stdout.strip()
    web = container(a["id"], "web")
    for port in (22, 80, 443, 2375, 8470):
        assert probe_from_lab(web, net or a["network"]["subnet"].rsplit(".", 1)[0] + ".1", port) != "open"


# --- b: a sidecar has no egress -------------------------------------------------------------------------
@pytest.mark.parametrize("host,port", EGRESS)
def test_b_sidecar_has_no_egress(pair, host, port):
    a, _ = pair
    assert probe_from_sidecar(container(a["id"], "iav-sidecar"), host, port) != "open"


# --- c: instances are isolated from each other and from the control plane --------------------------------
def test_c_lab_cannot_reach_another_instance(pair):
    a, b = pair
    a_web, b_web, b_side = container(a["id"], "web"), container(b["id"], "web"), container(b["id"], "iav-sidecar")
    assert probe_from_lab(a_web, ip_on(b_web, "_default"), 8080) != "open"
    assert probe_from_lab(a_web, ip_on(b_side, "_default"), 9000) != "open"
    assert probe_from_lab(a_web, ip_on(b_side, "iav-edge"), 9000) != "open"


@pytest.mark.parametrize("host,port", [(API_APP, 8000), (PROXY_CTL, 2375), (TRAEFIK_FRONT, 8470),
                                       (TRAEFIK_APP, 8081), (TRAEFIK_EDGE, 8081), (TRAEFIK_EDGE, 8470)])
def test_c_lab_cannot_reach_the_control_plane(pair, host, port):
    a, _ = pair
    assert probe_from_lab(container(a["id"], "web"), host, port) != "open"


# --- v: nothing on the edge network reaches a Traefik listener or Traefik's API ---------------------------
@pytest.mark.parametrize("host,port", [(TRAEFIK_EDGE, 8470), (TRAEFIK_EDGE, 8080), (TRAEFIK_EDGE, 41200),
                                       (TRAEFIK_EDGE, 8081), (TRAEFIK_EDGE, 8082), (TRAEFIK_APP, 8081),
                                       (TRAEFIK_FRONT, 8470), (API_APP, 8000), (PROXY_CTL, 2375)])
def test_v_sidecar_cannot_reach_traefik_or_the_api(pair, host, port):
    a, _ = pair
    assert probe_from_sidecar(container(a["id"], "iav-sidecar"), host, port) != "open"


# --- D0-3: a sidecar can't use another sidecar or pose as Traefik ----------------------------------------
def test_sidecar_cannot_use_another_sidecars_listener(pair):
    a, b = pair
    a_side, b_side = container(a["id"], "iav-sidecar"), container(b["id"], "iav-sidecar")
    assert bytes_from_sidecar(a_side, ip_on(b_side, "iav-edge"), 9000) == 0
    assert bytes_from_sidecar(a_side, ip_on(a_side, "iav-edge"), 9000) == 0   # not even its own


def test_sidecar_cannot_add_traefiks_address_or_open_raw_sockets(pair):
    a, _ = pair
    side = container(a["id"], "iav-sidecar")
    add = docker("exec", side, "ip", "addr", "add", f"{TRAEFIK_EDGE}/22", "dev", "eth0")
    assert add.returncode != 0 and "not permitted" in (add.stderr + add.stdout).lower()
    raw = docker("exec", side, "arping", "-c", "1", "-w", "1", TRAEFIK_EDGE)
    assert raw.returncode != 0 and "not permitted" in (raw.stderr + raw.stdout).lower()
    ping = docker("exec", side, "ping", "-c", "1", "-W", "1", TRAEFIK_EDGE)
    assert ping.returncode != 0 and "permission denied" in (ping.stderr + ping.stdout).lower()


def test_sidecar_has_no_capabilities_and_a_read_only_root(pair):
    a, _ = pair
    side = container(a["id"], "iav-sidecar")
    caps = docker("exec", side, "grep", "-E", "^Cap(Prm|Eff|Bnd):", "/proc/1/status").stdout.split()
    assert caps and all(v == "0000000000000000" for v in caps[1::2]), caps
    assert docker("exec", side, "touch", "/iav-write-test").returncode != 0
    assert docker("exec", side, "cat", "/proc/sys/net/ipv4/ping_group_range").stdout.split() == ["1", "0"]
    inspect = docker("inspect", "--format", "{{json .HostConfig.PortBindings}} {{.HostConfig.ReadonlyRootfs}}",
                     side).stdout.split()
    assert inspect[0] in ("{}", "null") and inspect[1] == "true"


def test_lab_containers_publish_nothing(pair):
    a, _ = pair
    ids = docker("ps", "-q", "--filter", f"label=iav.instance={a['id']}").stdout.split()
    for cid in ids:
        assert docker("port", cid).stdout.strip() == "", f"{cid} publishes ports"


# --- positive controls: the probes do see open ports where they should ----------------------------------
def test_probes_detect_open_ports(pair):
    a, _ = pair
    web, side = container(a["id"], "web"), container(a["id"], "iav-sidecar")
    assert probe_from_lab(web, "127.0.0.1", 8080) == "open"          # the lab's own listener
    assert probe_from_sidecar(side, "web", 8080) == "open"            # the sidecar reaches its lab service
    assert bytes_from_sidecar(side, "web", 8080) > 0                  # and gets an HTTP answer
