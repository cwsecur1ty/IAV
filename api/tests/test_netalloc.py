import pytest

from iav_api.netalloc import CapacityError, allocate_ip, allocate_ports, allocate_subnets


def test_subnets_skip_taken_and_each_other():
    got = allocate_subnets("10.213.0.0/16", 24, ["10.213.0.0/24", "10.213.2.0/23"], 3)
    assert got == ["10.213.1.0/24", "10.213.4.0/24", "10.213.5.0/24"]


def test_subnets_skip_overlapping_larger_networks():
    # a /16 taken elsewhere (e.g. a VPN or another Docker network) blocks the whole pool
    with pytest.raises(CapacityError):
        allocate_subnets("10.213.0.0/16", 24, ["10.0.0.0/8"], 1)


def test_subnets_capacity():
    assert len(allocate_subnets("10.213.0.0/22", 24, [], 4)) == 4
    with pytest.raises(CapacityError):
        allocate_subnets("10.213.0.0/22", 24, [], 5)


def test_zero_subnets():
    assert allocate_subnets("10.213.0.0/16", 24, [], 0) == []


def test_ip_starts_at_offset_and_skips_taken():
    assert allocate_ip("10.212.4.0/22", ["10.212.4.2"]) == "10.212.4.16"
    assert allocate_ip("10.212.4.0/22", ["10.212.4.16", "10.212.4.17"]) == "10.212.4.18"


def test_ip_never_returns_broadcast():
    taken = [f"10.0.0.{i}" for i in range(16, 255)]
    with pytest.raises(CapacityError):
        allocate_ip("10.0.0.0/24", taken)


def test_ports():
    assert allocate_ports(49200, 49299, [49200, 49202], 2) == [49201, 49203]
    with pytest.raises(CapacityError):
        allocate_ports(49200, 49201, [49200], 2)
