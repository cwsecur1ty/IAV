"""Launch linter (stage N) and override generator. Slice 1B adds a fixture pair per rule for stages R and M."""

import copy

import pytest
import yaml

from conftest import REPO
from iav_api.config import Settings
from iav_api.labs import LabCatalog
from iav_api.linter import errors, lint_lab_labels, lint_normalised
from iav_api.override import Forward, build_override

DIGEST = "localhost/x@sha256:" + "a" * 64
EDGE = "iav-edge"


def good_config():
    """Shaped like `docker compose config --format json` for lab + override."""
    return {
        "name": "iav-abcdef",
        "services": {
            "web": {
                "image": DIGEST, "pull_policy": "never", "user": "10001:10001",
                "cap_drop": ["ALL"], "security_opt": ["no-new-privileges:true"], "read_only": True,
                "cpus": 0.5, "mem_limit": "268435456", "memswap_limit": "268435456", "pids_limit": 128,
                "restart": "no", "logging": {"driver": "local", "options": {"max-size": "5m"}},
                "healthcheck": {"test": ["CMD", "true"], "interval": "3s"},
                "networks": {"default": None},
                "environment": {"IAV_FLAG_X": "IAV{secret}"},
            },
            "iav-sidecar": {
                "image": DIGEST, "pull_policy": "never", "user": "99:99",
                "cap_drop": ["ALL"], "security_opt": ["no-new-privileges:true"], "read_only": True,
                "cpus": 0.25, "mem_limit": "67108864", "pids_limit": 64, "restart": "no",
                "logging": {"driver": "local"}, "healthcheck": {"test": ["CMD", "nc", "-z", "x", "9000"]},
                "networks": {"default": None, "iav-edge": {"ipv4_address": "10.212.4.16"}},
            },
        },
        "networks": {
            "default": {"name": "iav-abcdef_default", "internal": True, "driver": "bridge",
                        "driver_opts": {"com.docker.network.bridge.gateway_mode_ipv4": "isolated"},
                        "enable_ipv6": False, "ipam": {"config": [{"subnet": "10.213.0.0/24"}]}},
            "iav-edge": {"name": EDGE, "external": True},
        },
    }


def rules(cfg):
    return {f.rule for f in errors(lint_normalised(cfg, edge_network=EDGE))}


def test_good_config_passes():
    assert rules(good_config()) == set()


def mutate(path, value):
    cfg = good_config()
    node = cfg
    for key in path[:-1]:
        node = node[key]
    if value is DELETE:
        node.pop(path[-1], None)
    else:
        node[path[-1]] = value
    return cfg


DELETE = object()
W = ("services", "web")


@pytest.mark.parametrize("path,value,rule", [
    (W + ("privileged",), True, "L-N01"),
    (W + ("network_mode",), "host", "L-N02"),
    (W + ("pid",), "host", "L-N02"),
    (W + ("volumes",), [{"type": "bind", "source": "/", "target": "/host"}], "L-N03"),
    (W + ("volumes",), [{"type": "volume", "source": "x", "target": "/var/run/docker.sock"}], "L-N03"),
    (W + ("devices",), ["/dev/kvm"], "L-N04"),
    (W + ("cap_drop",), [], "L-N05"),
    (W + ("cap_add",), ["SYS_ADMIN"], "L-N05"),
    (W + ("security_opt",), [], "L-N06"),
    (W + ("security_opt",), ["no-new-privileges:true", "seccomp=unconfined"], "L-N06"),
    (W + ("pids_limit",), DELETE, "L-N07"),
    (W + ("mem_limit",), DELETE, "L-N07"),
    (W + ("cpus",), DELETE, "L-N07"),
    (W + ("ports",), [{"target": 8080, "published": "8080"}], "L-N08"),
    (W + ("networks",), {"iav-edge": None}, "L-N09"),
    (("networks", "default", "internal"), False, "L-N09"),
    (("networks", "default", "driver"), "macvlan", "L-N09"),
    (("networks", "default", "driver_opts"), DELETE, "L-N09"),
    (("networks", "default", "driver_opts"), {"com.docker.network.bridge.gateway_mode_ipv4": "nat"}, "L-N09"),
    (("networks", "default", "driver_opts"), {"com.docker.network.bridge.gateway_mode_ipv4": "isolated",
                                              "com.docker.network.bridge.inhibit_ipv4": "false"}, "L-N09"),
    (("networks", "default", "enable_ipv6"), DELETE, "L-N09"),
    (("networks", "default", "enable_ipv6"), True, "L-N09"),
    (W + ("extra_hosts",), ["host.docker.internal:host-gateway"], "L-N10"),
    (W + ("dns",), ["1.1.1.1"], "L-N10"),
    (W + ("container_name",), "fixed", "L-N11"),
    (W + ("build",), {"context": "."}, "L-N12"),
    (W + ("image",), "localhost/x:1.0.0", "L-N12"),
    (W + ("healthcheck",), DELETE, "L-N13"),
    (W + ("logging",), {"driver": "syslog"}, "L-N14"),
    (W + ("restart",), "always", "L-N17"),
    (W + ("runtime",), "runsc", "L-N17"),
])
def test_each_rule_fails(path, value, rule):
    assert rule in rules(mutate(path, value))


def test_external_network_other_than_edge():
    cfg = good_config()
    cfg["networks"]["iav-edge"]["name"] = "bridge"
    assert "L-N09" in rules(cfg)


def test_file_configs():
    cfg = good_config()
    cfg["configs"] = {"c": {"file": "/etc/passwd"}}
    assert "L-N15" in rules(cfg)


def test_reserved_labels_on_lab_config():
    findings = lint_lab_labels({"services": {"web": {"labels": {"iav.owner": "me"}}}})
    assert [f.rule for f in findings] == ["L-N16"]


def test_warnings_dont_block():
    cfg = mutate(W + ("user",), DELETE)
    findings = lint_normalised(cfg, edge_network=EDGE)
    assert {f.rule for f in findings if f.severity == "warn"} == {"L-N18"}
    assert errors(findings) == []


def test_messages_never_contain_env_values():
    cfg = mutate(W + ("privileged",), True)
    text = " ".join(f.message for f in lint_normalised(cfg, edge_network=EDGE))
    assert "IAV{secret}" not in text


# --- override ------------------------------------------------------------------------------------------

def acme():
    cat = LabCatalog(str(REPO / "labs"), str(REPO / "schemas" / "lab.v1.json"))
    cat.load()
    lab = cat.get("acme-shop-sqli")
    assert lab is not None and lab.error is None, lab and lab.error
    return lab


def naive_merge(base, extra):
    out = copy.deepcopy(base)
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = naive_merge(out[key], value)
        elif isinstance(value, list) and isinstance(out.get(key), list):
            out[key] = out[key] + [v for v in value if v not in out[key]]
        else:
            out[key] = copy.deepcopy(value)
    return out


def test_acme_lab_is_valid_and_override_lints_clean():
    lab = acme()
    with open(lab.compose_path, encoding="utf-8") as fh:
        lab_cfg = yaml.safe_load(fh)
    lab_cfg["services"]["web"]["networks"] = {"default": None}
    lab_cfg["networks"] = {"default": {"name": "iav-abcdef_default"}}
    fwd = Forward(9000, "web", 8080, 49200, "http", "proxy")
    doc = build_override(instance_id="abcdef", lab=lab, lab_config=lab_cfg, variant="patched", owner="admin",
                         subnets={"default": "10.213.0.0/24"}, digests={"web": DIGEST}, sidecar_ip="10.212.4.16",
                         sidecar_ref=DIGEST, forwards=[fwd], settings=Settings())
    web = doc["services"]["web"]
    assert web["cap_drop"] == ["ALL"] and web["read_only"] is True and web["restart"] == "no"
    assert web["environment"]["IAV_VARIANT"] == "patched" and web["image"] == DIGEST
    assert web["labels"]["iav.instance"] == "abcdef"
    side = doc["services"]["iav-sidecar"]
    assert side["environment"] == {"IAV_EDGE_IP": "10.212.4.16", "IAV_TRAEFIK_IP": "10.212.4.2",
                                   "IAV_FORWARD": "9000=web:8080"}
    assert side["networks"]["iav-edge"] == {"ipv4_address": "10.212.4.16"}
    assert "ports" not in side and side["cap_drop"] == ["ALL"] and side["read_only"] is True
    assert doc["networks"]["default"]["internal"] is True
    assert doc["networks"]["default"]["driver_opts"] == {"com.docker.network.bridge.gateway_mode_ipv4": "isolated"}
    assert doc["networks"]["default"]["enable_ipv6"] is False
    assert doc["networks"]["iav-edge"] == {"external": True, "name": "iav-edge"}
    merged = naive_merge(lab_cfg, doc)
    assert errors(lint_normalised(merged, edge_network=EDGE)) == []
