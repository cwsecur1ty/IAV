"""Per-instance flags (lab-format §5, decision D0-10).

`IAV{<32 hex>}` where the hex is the first 128 bits of
HMAC-SHA256(server_secret, "iav.flag.v1" 0x00 instance_id 0x00 flag_id). Flags are derived, never stored, so a
database leak doesn't leak them. The server secret is generated once into the API's volume (0600).

Never log a flag. `python -m iav_api.flags verify <instance> <flag-id>` (run inside iav-api) reads a candidate
on stdin and says only "match" or "no match" — it never prints the expected value.
"""

from __future__ import annotations

import hmac
import os
import re
import secrets
import sys
from hashlib import sha256

FLAG_RE = re.compile(r"^IAV\{[0-9a-f]{32}\}$")
DOMAIN = b"iav.flag.v1"


def load_or_create_secret(path: str) -> bytes:
    try:
        with open(path, "rb") as fh:
            data = fh.read()
        if len(data) >= 32:
            return data
    except FileNotFoundError:
        pass
    data = secrets.token_bytes(32)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as fh:
        fh.write(data)
    return data


def derive(secret: bytes, instance_id: str, flag_id: str) -> str:
    msg = DOMAIN + b"\x00" + instance_id.encode() + b"\x00" + flag_id.encode()
    return "IAV{" + hmac.new(secret, msg, sha256).hexdigest()[:32] + "}"


def check(secret: bytes, instance_id: str, flag_id: str, candidate: str) -> bool:
    return hmac.compare_digest(derive(secret, instance_id, flag_id).encode(), candidate.strip().encode())


def env_name(flag_id: str) -> str:
    return "IAV_FLAG_" + re.sub(r"[^A-Z0-9]", "_", flag_id.upper())


def _main(argv: list[str]) -> int:
    if len(argv) != 3 or argv[0] != "verify":
        print("usage: python -m iav_api.flags verify <instance> <flag-id>  (candidate on stdin)", file=sys.stderr)
        return 2
    data_dir = os.environ.get("IAV_DATA_DIR", "/var/lib/iav")
    secret = load_or_create_secret(os.path.join(data_dir, "flag-secret"))
    ok = check(secret, argv[1], argv[2], sys.stdin.read())
    print("match" if ok else "no match")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
