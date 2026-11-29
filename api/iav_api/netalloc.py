"""Address and port allocation (architecture §5.1). Pure functions, unit-tested.

Every IAV network has an explicit subnet, so no launch depends on Docker's default pools (29 networks on the
workstation; environment.md §6).
"""

from __future__ import annotations

import ipaddress
from collections.abc import Iterable


class CapacityError(Exception):
    pass


def allocate_subnets(pool: str, prefix: int, taken: Iterable[str], count: int) -> list[str]:
    """`count` free subnets of size /prefix inside `pool`, none overlapping `taken`."""
    pool_net = ipaddress.IPv4Network(pool)
    busy = [ipaddress.IPv4Network(t, strict=False) for t in taken]
    chosen: list[ipaddress.IPv4Network] = []
    if count == 0:
        return []
    for cand in pool_net.subnets(new_prefix=prefix):
        if any(cand.overlaps(b) for b in busy) or any(cand.overlaps(c) for c in chosen):
            continue
        chosen.append(cand)
        if len(chosen) == count:
            return [str(c) for c in chosen]
    raise CapacityError(f"no free /{prefix} left in {pool} (IAV_SUBNET_POOL); stop an instance first")


def allocate_ip(subnet: str, taken: Iterable[str], first_host: int = 16) -> str:
    """The first free address in `subnet` from host offset `first_host` (lower ones are reserved)."""
    net = ipaddress.IPv4Network(subnet)
    busy = {ipaddress.IPv4Address(t) for t in taken}
    base = int(net.network_address)
    for offset in range(first_host, net.num_addresses - 1):  # skip the broadcast address
        addr = ipaddress.IPv4Address(base + offset)
        if addr not in busy:
            return str(addr)
    raise CapacityError(f"no free sidecar address left in {subnet} (iav-edge)")


def allocate_ports(first: int, last: int, taken: Iterable[int], count: int) -> list[int]:
    busy = set(taken)
    free = [p for p in range(first, last + 1) if p not in busy]
    if len(free) < count:
        raise CapacityError(f"not enough free ports in {first}-{last} (IAV_PORT_RANGE); stop an instance first")
    return free[:count]
