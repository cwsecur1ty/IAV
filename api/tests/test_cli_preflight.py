"""Host CLI: the preflight port check tells "in use", "permission denied but free" and "rootless Docker" apart
(push review, F1), the preflight refuses Docker Engines older than 28 (F4), and passwords piped from Windows
PowerShell lose its byte-order mark. Nothing here needs Docker; the probes are faked except for one real socket
test."""

import errno
import importlib.util
import io
import os
import socket
import subprocess
import sys

import pytest

from conftest import REPO

_spec = importlib.util.spec_from_file_location("iav_cli", REPO / "tools" / "iav" / "__main__.py")
cli = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cli)

NAMES = {80: "IAV_LABS_HTTP_PORT", 8470: "IAV_UI_PORT", 41200: "IAV_PORT_FIRST..IAV_PORT_LAST (41200-41299)"}
BIND = "127.0.0.1"

SS = """\
LISTEN 0      511          0.0.0.0:80        0.0.0.0:*    users:(("nginx",pid=812,fd=6),("nginx",pid=811,fd=6))
LISTEN 0      4096   127.0.0.53%lo:53        0.0.0.0:*
LISTEN 0      128             [::]:22           [::]:*
LISTEN 0      4096       192.0.2.5:8470      0.0.0.0:*    users:(("other",pid=900,fd=3))
"""


def probe(codes):
    """A fake test bind: port -> errno (absent = free)."""
    return lambda _bind, port: codes.get(port)


def never():
    raise AssertionError("must not be called")


def statuses(results):
    return [(status, name) for status, name, _ in results]


def text(results):
    return " | ".join(msg for _, _, msg in results)


# --- case (a): something listens --------------------------------------------------------------------------
def test_in_use_fails_and_names_the_process():
    res = cli.check_ports_posix(BIND, NAMES, probe({80: errno.EADDRINUSE}),
                                lambda: cli.parse_ss_listeners(SS), rootless=never)
    assert statuses(res) == [("FAIL", "listeners")]
    assert "in use: 80 (IAV_LABS_HTTP_PORT) is used by nginx (pid 812) on 0.0.0.0" in text(res)
    assert "IAV_LABS_HTTP_PORT=8080" in text(res)


def test_in_use_by_another_users_process_still_fails():
    # A non-root user gets EACCES on port 80 even when root's nginx holds it; ss then shows no process.
    ss = "LISTEN 0 511 0.0.0.0:80 0.0.0.0:*\n"
    res = cli.check_ports_posix(BIND, NAMES, probe({80: errno.EACCES}), lambda: cli.parse_ss_listeners(ss),
                                rootless=lambda: False)
    assert statuses(res) == [("FAIL", "listeners")]
    assert "is used by a process this user cannot see on 0.0.0.0" in text(res)
    assert "nothing listening" not in text(res)


def test_in_use_without_a_listener_list_still_fails():
    res = cli.check_ports_posix(BIND, NAMES, probe({41200: errno.EADDRINUSE}), lambda: None, rootless=never)
    assert statuses(res) == [("FAIL", "listeners")]
    assert "41200 (IAV_PORT_FIRST..IAV_PORT_LAST (41200-41299)) is used by another process" in text(res)


def test_windows_listeners_use_the_same_message():
    res = cli.port_results(NAMES, BIND, {80: "httpd on 0.0.0.0"})
    assert statuses(res) == [("FAIL", "listeners")]
    assert "in use: 80 (IAV_LABS_HTTP_PORT) is used by httpd on 0.0.0.0" in text(res)


# --- case (b): permission denied, nothing listens ---------------------------------------------------------
def test_permission_denied_and_free_passes_with_a_note():
    res = cli.check_ports_posix(BIND, NAMES, probe({80: errno.EACCES}), lambda: cli.parse_ss_listeners(""),
                                rootless=lambda: False)
    assert statuses(res) == [("PASS", "listeners"), ("PASS", "low-ports")]
    assert "permission denied, nothing listening" in text(res)
    assert "Docker publishes the port as root" in text(res)


def test_permission_denied_ignores_listeners_on_other_addresses():
    ss = "LISTEN 0 511 192.0.2.5:80 0.0.0.0:*\n"   # another address: no conflict with 127.0.0.1:80
    res = cli.check_ports_posix(BIND, NAMES, probe({80: errno.EACCES}), lambda: cli.parse_ss_listeners(ss),
                                rootless=lambda: False)
    assert statuses(res) == [("PASS", "listeners"), ("PASS", "low-ports")]


def test_permission_denied_without_a_listener_list_warns():
    res = cli.check_ports_posix(BIND, NAMES, probe({80: errno.EACCES}), lambda: None, rootless=lambda: False)
    assert statuses(res) == [("PASS", "listeners"), ("WARN", "low-ports")]
    assert "permission denied, not checked" in text(res)


# --- case (c): rootless Docker ----------------------------------------------------------------------------
def test_rootless_docker_fails_on_a_privileged_port():
    res = cli.check_ports_posix(BIND, NAMES, probe({80: errno.EACCES}), lambda: [], rootless=lambda: True)
    assert statuses(res) == [("PASS", "listeners"), ("FAIL", "low-ports")]
    msg = text(res)
    assert "rootless Docker: 80 (IAV_LABS_HTTP_PORT)" in msg
    assert "IAV_LABS_HTTP_PORT=8080" in msg and "ip_unprivileged_port_start" in msg


def test_rootless_and_in_use_reports_both():
    res = cli.check_ports_posix(BIND, NAMES, probe({80: errno.EACCES}), lambda: cli.parse_ss_listeners(SS),
                                rootless=lambda: True)
    assert statuses(res) == [("FAIL", "listeners"), ("FAIL", "low-ports")]


def test_rootless_is_detected_from_docker_info(monkeypatch):
    seen = []

    def fake_run(argv, **_kw):
        seen.append(argv)
        out = '["name=seccomp,profile=builtin","name=rootless","name=cgroupns"]\n'
        return subprocess.CompletedProcess(argv, 0, stdout=out, stderr="")

    monkeypatch.setattr(cli, "docker_exe", lambda: "docker")
    monkeypatch.setattr(cli.subprocess, "run", fake_run)
    assert cli.docker_rootless() is True
    assert seen == [["docker", "info", "--format", "{{json .SecurityOptions}}"]]
    monkeypatch.setattr(cli.subprocess, "run", lambda argv, **_kw: subprocess.CompletedProcess(
        argv, 0, stdout='["name=seccomp,profile=builtin","name=cgroupns"]\n', stderr=""))
    assert cli.docker_rootless() is False


# --- the rest ---------------------------------------------------------------------------------------------
def test_free_ports_pass_without_asking_docker_or_listing():
    res = cli.check_ports_posix(BIND, NAMES, probe({}), list_listeners=never, rootless=never)
    assert statuses(res) == [("PASS", "listeners")]


def test_other_bind_errors_fail_with_the_reason():
    res = cli.check_ports_posix("192.0.2.9", NAMES, probe({8470: errno.EADDRNOTAVAIL}), never, rootless=never)
    assert statuses(res) == [("FAIL", "listeners")]
    assert "test bind failed: 8470 (IAV_UI_PORT) gave" in text(res) and "IAV_BIND=192.0.2.9" in text(res)


def test_ss_parser():
    rows = cli.parse_ss_listeners(SS)
    assert rows == [("0.0.0.0", 80, "nginx (pid 812)"), ("127.0.0.53", 53, ""), ("::", 22, ""),
                    ("192.0.2.5", 8470, "other (pid 900)")]


@pytest.mark.skipif(sys.byteorder != "little", reason="sample rows are in little-endian host order")
def test_proc_net_tcp_parser():
    v4 = ("  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode\n"
          "   0: 00000000:0050 00000000:0000 0A 00000000:00000000 00:00000000 00000000     0        0 1 1 0\n"
          "   1: 0100007F:2116 00000000:0000 0A 00000000:00000000 00:00000000 00000000  1001        0 2 1 0\n"
          "   2: 0100007F:A0F0 0100007F:0050 01 00000000:00000000 00:00000000 00000000  1001        0 3 1 0\n")
    v6 = ("  sl  local_address                         remote_address                        st tx_queue "
          "rx_queue tr tm->when retrnsmt   uid  timeout inode\n"
          "   0: 00000000000000000000000000000000:0016 00000000000000000000000000000000:0000 0A 00000000:00000000 "
          "00:00000000 00000000     0        0 4 1 0\n")
    assert cli.parse_proc_net_tcp(v4) == [("0.0.0.0", 80, "a root process"),
                                          ("127.0.0.1", 8470, "a process of uid 1001")]   # row 2 isn't LISTEN
    assert cli.parse_proc_net_tcp(v6) == [("::", 22, "a root process")]


def test_listener_address_matching():
    rows = [("0.0.0.0", 80, "a"), ("192.0.2.5", 8470, "b"), ("::", 22, "c"), ("127.0.0.1", 41200, "")]
    assert cli.listener_on(rows, BIND, 80) == "a on 0.0.0.0"
    assert cli.listener_on(rows, BIND, 8470) is None                  # another address
    assert cli.listener_on(rows, "0.0.0.0", 8470) == "b on 192.0.2.5"  # binding everything collides with it
    assert cli.listener_on(rows, BIND, 22) == "c on ::"
    assert cli.listener_on(rows, BIND, 41200) == "a process this user cannot see on 127.0.0.1"


@pytest.mark.skipif(os.name == "nt", reason="the bind probe is the Linux and macOS path")
def test_bind_probe_sees_a_real_listener():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as held:
        held.bind((BIND, 0))
        held.listen()
        port = held.getsockname()[1]
        assert cli.bind_errno(BIND, port) == errno.EADDRINUSE
    assert cli.bind_errno(BIND, port) is None


# --- passwords piped from Windows PowerShell 5.1 ---------------------------------------------------------
@pytest.mark.parametrize("raw, want", [
    (b"\xef\xbb\xbfs3cret-Pw_1\r\n", "s3cret-Pw_1"),    # what PowerShell 5.1 pipes: BOM + CRLF
    (b"s3cret-Pw_1\n", "s3cret-Pw_1"),                  # printf on Linux (CI)
    ("päss﻿word\n".encode(), "päss﻿word"),   # only a leading mark is dropped
])
def test_password_stdin_drops_a_leading_byte_order_mark(monkeypatch, raw, want):
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(raw), encoding="utf-8"))
    assert cli.read_password_stdin() == want


def test_byte_order_mark_read_as_ansi_is_dropped_too():
    assert cli.strip_bom("ï»¿s3cret") == "s3cret"   # EF BB BF decoded as cp1252 / latin-1
    assert cli.strip_bom("s3cret") == "s3cret"


# --- F4: Docker Engine 28 or later ------------------------------------------------------------------------
@pytest.mark.parametrize("version", ["28.0.0", "28.0.0-rc.1", "28.5.2", "29.4.2", "29.9.3", "30.0.0"])
def test_engine_28_or_later_passes(version):
    status, check, msg = cli.engine_check(version)
    assert (status, check) == ("PASS", "docker") and version in msg


@pytest.mark.parametrize("version", ["27.5.1", "26.1.4", "20.10.24", "v27.0.3"])
def test_older_engine_fails_and_says_why(version):
    status, check, msg = cli.engine_check(version)
    assert (status, check) == ("FAIL", "docker")
    assert "too old" in msg and "28 or later" in msg and "gateway_mode_ipv4=isolated" in msg


@pytest.mark.parametrize("version", [None, "", "dev", "master-dockerproject-2026"])
def test_unreadable_or_unreachable_engine_fails(version):
    status, _, msg = cli.engine_check(version)
    assert status == "FAIL"
    assert ("can't reach" in msg) if version is None else ("can't read the version" in msg)


def quiet_host(monkeypatch, version):
    """The real preflight with every host probe faked: no listeners, no routes, the given engine version."""
    monkeypatch.setattr(cli, "engine_version", lambda: version)
    monkeypatch.setattr(cli, "iav_published_ports", lambda: set())
    monkeypatch.setattr(cli, "listening_ports", lambda: {})
    monkeypatch.setattr(cli, "windows_excluded_ranges", lambda: [])
    monkeypatch.setattr(cli, "check_ports_posix", lambda bind, names: [("PASS", "listeners", "fake")])
    monkeypatch.setattr(cli, "host_routes", lambda: [])
    monkeypatch.setattr(cli, "stale_networks", lambda: {})
    monkeypatch.setattr(cli, "settings", lambda quiet=False: dict(cli.DEFAULTS))


def test_preflight_checks_the_engine_first(monkeypatch):
    quiet_host(monkeypatch, "29.4.2")
    assert cli.preflight(dict(cli.DEFAULTS))[0][:2] == ("PASS", "docker")
    quiet_host(monkeypatch, "27.5.1")
    assert cli.preflight(dict(cli.DEFAULTS))[0][:2] == ("FAIL", "docker")


def test_up_refuses_an_old_engine_before_starting_anything(monkeypatch, capsys):
    quiet_host(monkeypatch, "27.5.1")
    monkeypatch.setattr(cli, "compose", lambda *a, **k: never())
    with pytest.raises(SystemExit):
        cli.cmd_up(type("Args", (), {"no_build": True})())
    out = capsys.readouterr()
    assert "FAIL  docker" in out.out and "too old" in out.out and "nothing was started" in out.err


# --- F4: networks created before the isolated-gateway setting (an upgraded install) -----------------------
ISOLATED = {"com.docker.network.bridge.gateway_mode_ipv4": "isolated", "com.docker.network.enable_ipv4": "true"}
OLD = {"com.docker.network.enable_ipv4": "true", "com.docker.network.enable_ipv6": "false"}


@pytest.mark.parametrize("info,internal,want", [
    ({"EnableIPv6": False, "Options": ISOLATED}, True, []),
    ({"EnableIPv6": False, "Options": OLD}, False, []),                       # iav-front isn't internal
    ({"EnableIPv6": False, "Options": OLD}, True, ["host address on the network (no gateway_mode_ipv4=isolated)"]),
    ({"EnableIPv6": True, "Options": ISOLATED}, True, ["IPv6 on"]),
    ({"EnableIPv6": True, "Options": None}, False, ["IPv6 on"]),
])
def test_network_problems(info, internal, want):
    assert cli.network_problems(info, internal) == want


def test_networks_check():
    assert cli.networks_check({})[0] == "PASS"
    status, _, msg = cli.networks_check({"iav-edge": ["IPv6 on"]})
    assert status == "WARN" and "iav-edge: IPv6 on" in msg and "`iav up` recreates" in msg


def test_up_recreates_stale_stack_networks_when_no_instance_exists(monkeypatch):
    calls = []
    monkeypatch.setattr(cli, "stale_networks", lambda: {"iav-app": ["x"], "iav-abcdef_default": ["x"]})
    monkeypatch.setattr(cli, "instance_projects", lambda: [])
    monkeypatch.setattr(cli, "compose", lambda *a, **k: calls.append(a))
    cli.recreate_stale_networks()
    assert calls == [("down", "--remove-orphans")]


def test_up_refuses_to_recreate_networks_while_instances_exist(monkeypatch, capsys):
    monkeypatch.setattr(cli, "stale_networks", lambda: {"iav-edge": ["x"]})
    monkeypatch.setattr(cli, "instance_projects", lambda: ["iav-abcdef"])
    monkeypatch.setattr(cli, "compose", lambda *a, **k: never())
    with pytest.raises(SystemExit):
        cli.recreate_stale_networks()
    assert "iav-abcdef" in capsys.readouterr().err


def test_current_networks_need_nothing(monkeypatch):
    monkeypatch.setattr(cli, "stale_networks", lambda: {"iav-abcdef_default": ["x"]})   # an instance's, not ours
    monkeypatch.setattr(cli, "compose", lambda *a, **k: never())
    cli.recreate_stale_networks()

