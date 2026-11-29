"""Host CLI: the preflight port check tells "in use", "permission denied but free" and "rootless Docker" apart
(push review, F1), and passwords piped from Windows PowerShell lose its byte-order mark. Nothing here needs
Docker; the probes are faked except for one real socket test."""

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
