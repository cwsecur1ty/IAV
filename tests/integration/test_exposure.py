"""Nothing IAV publishes is reachable on a non-loopback address of this host (Principle 2). This is the
same-host half of the roadmap check; the other half — a connection from a second device on the LAN — is
manual (docs/phase-1c-review.md). Addresses aren't printed (machine details stay out of logs)."""

import socket

import pytest

from conftest import api

PORTS = ("uiPort", "labsHttpPort")


def local_ipv4() -> list[str]:
    found = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            found.add(info[4][0])
    except OSError:
        pass
    try:  # the primary interface's address: a UDP "connect" sends nothing
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("192.0.2.1", 9))
        found.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    return sorted(ip for ip in found if not ip.startswith("127."))


def connects(ip: str, port: int) -> bool:
    s = socket.socket()
    s.settimeout(2)
    try:
        s.connect((ip, port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def test_iav_ports_answer_on_loopback_only(token):
    system = api("GET", "/api/system", token=token)[1]
    assert system["bind"] == "127.0.0.1"
    ports = [system["uiPort"], system["labsHttpPort"], system["portRange"][0], system["portRange"][1]]
    assert connects("127.0.0.1", system["uiPort"]), "the UI should answer on 127.0.0.1"
    addresses = local_ipv4()
    if not addresses:
        pytest.skip("no non-loopback IPv4 address on this host")
    open_ = [(n, port) for n, ip in enumerate(addresses) for port in ports if connects(ip, port)]
    assert not open_, f"{len(open_)} IAV port(s) answered on a non-loopback address (address #, port): {open_}"
