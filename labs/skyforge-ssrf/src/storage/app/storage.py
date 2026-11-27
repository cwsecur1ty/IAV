"""Mock object store for Skyforge Cloud (fictional) — lab skyforge-ssrf.

Answers on http://storage.skyforge.internal/ with path-style URLs: `/<bucket>/` lists a bucket (XML) and
`/<bucket>/<key>` returns an object. Private requests are signed like presigned URLs:

    ?X-Sky-Credential=<AccessKeyId>&X-Sky-Security-Token=<Token>&X-Sky-Expires=<unix time>
     &X-Sky-Signature=<hex HMAC-SHA256(SecretAccessKey, "GET\\n" + path + "\\n" + expires)>

The only valid credentials are the metadata service's temporary ones, fetched from it at start-up.

INTENTIONALLY VULNERABLE (IAV_VARIANT=vulnerable): the `public-assets` bucket allows anonymous listing and
reads, and someone parked a draft in it (CWE-284/CWE-732).
Patched control (IAV_VARIANT=patched): every bucket needs a signed request.
"""

import hashlib
import hmac
import json
import mimetypes
import os
import pathlib
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote
from xml.sax.saxutils import escape

PATCHED = os.environ.get("IAV_VARIANT") == "patched"
METADATA = os.environ.get("SKYFORGE_METADATA_URL", "http://metadata.skyforge.internal")
SEED = pathlib.Path(__file__).with_name("seed")
LAST_MODIFIED = "2026-11-20T09:14:00Z"


def load_flags() -> dict:
    path = os.environ.get("SKYFORGE_FLAGS_FILE", "")
    try:
        with open(path, encoding="utf-8") as f:
            flags = json.load(f)
        os.remove(path)
    except (OSError, ValueError):
        flags = {}
    return flags


def fetch_credentials() -> dict:
    """Get the preview role's temporary credentials from the metadata service (token flow, both variants)."""
    deadline = time.time() + 60
    while True:
        try:
            req = urllib.request.Request(f"{METADATA}/latest/api/token", method="PUT",
                                         headers={"X-Skyforge-Metadata-Token-TTL-Seconds": "60"})
            token = urllib.request.urlopen(req, timeout=3).read().decode()
            hdr = {"X-Skyforge-Metadata-Token": token}
            base = f"{METADATA}/latest/meta-data/iam/security-credentials/"
            role = urllib.request.urlopen(urllib.request.Request(base, headers=hdr), timeout=3).read().split()[0]
            body = urllib.request.urlopen(urllib.request.Request(base + role.decode(), headers=hdr), timeout=3).read()
            return json.loads(body)
        except (OSError, ValueError, IndexError) as exc:
            if time.time() > deadline:
                raise SystemExit(f"storage: cannot get credentials from the metadata service: {exc}") from exc
            time.sleep(1)


def load_buckets(flags: dict) -> dict:
    buckets = {"public-assets": {"public": not PATCHED, "objects": {}},
               "skyforge-backups": {"public": False, "objects": {}}}
    for path in sorted(SEED.rglob("*")):
        if path.is_file():
            bucket, key = path.relative_to(SEED).as_posix().split("/", 1)
            buckets[bucket]["objects"][key] = path.read_bytes()
    buckets["public-assets"]["objects"]["drafts/2027-pricing-review.txt"] = (
        "DRAFT - not for publication. Skyforge 2027 pricing review, v0.3 (Priya Nandakumar).\n"
        "forge.small stays at 4.20/month; forge.large goes to 31.00/month from March.\n"
        f"Review reference: {flags.get('IAV_FLAG_PUBLIC_BUCKET', '(no flag injected)')}\n").encode()
    buckets["skyforge-backups"]["objects"]["ops/break-glass.txt"] = (
        "Break-glass procedure for the preview fleet (on-call only).\n"
        "1. Page the platform lead. 2. Rotate the preview role. 3. Use the code below to unlock the vault.\n"
        f"Break-glass code: {flags.get('IAV_FLAG_PRIVATE_OBJECT', '(no flag injected)')}\n").encode()
    return buckets


CREDENTIALS = fetch_credentials()
BUCKETS = load_buckets(load_flags())


def check_signature(path: str, q: dict) -> tuple[bool, str | None]:
    """(signed and valid, error code or None). No signature parameters at all -> (False, None)."""
    names = ("X-Sky-Credential", "X-Sky-Security-Token", "X-Sky-Expires", "X-Sky-Signature")
    if not any(n in q for n in names):
        return False, None
    cred, token, expires, sig = (q.get(n, "") for n in names)
    if not (hmac.compare_digest(cred, CREDENTIALS["AccessKeyId"])
            and hmac.compare_digest(token, CREDENTIALS["Token"])):
        return False, "InvalidAccessKeyId"
    if not expires.isdigit() or int(expires) < time.time():
        return False, "ExpiredRequest"
    want = hmac.new(CREDENTIALS["SecretAccessKey"].encode(), f"GET\n{path}\n{expires}".encode(),
                    hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, want):
        return False, "SignatureDoesNotMatch"
    return True, None


def xml(body: str) -> bytes:
    return f'<?xml version="1.0" encoding="UTF-8"?>\n{body}\n'.encode()


class Handler(BaseHTTPRequestHandler):
    server_version = "SkyforgeStorage/1.0"
    sys_version = ""

    def reply(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def error(self, code: int, err: str, message: str, resource: str) -> None:
        self.reply(code, xml(f"<Error><Code>{err}</Code><Message>{escape(message)}</Message>"
                             f"<Resource>{escape(resource)}</Resource></Error>"), "application/xml")

    def do_GET(self) -> None:
        raw_path, _, query = self.path.partition("?")
        path = unquote(raw_path)
        if path == "/healthz":
            return self.reply(200, b"ok\n", "text/plain")
        signed, why = check_signature(path, {k: v[0] for k, v in parse_qs(query).items()})
        if path == "/":
            if not signed:
                return self.error(403, why or "AccessDenied", "Listing buckets needs a signed request.", path)
            names = "".join(f"<Bucket><Name>{b}</Name></Bucket>" for b in BUCKETS)
            return self.reply(200, xml(f"<ListAllMyBucketsResult><Buckets>{names}</Buckets>"
                                       "</ListAllMyBucketsResult>"), "application/xml")
        name, _, key = path.lstrip("/").partition("/")
        bucket = BUCKETS.get(name)
        if bucket is None:
            return self.error(404, "NoSuchBucket", "The specified bucket does not exist.", path)
        # VULNERABLE ON PURPOSE (vulnerable variant): public-assets is readable and listable anonymously.
        if not (signed or bucket["public"]):
            return self.error(403, why or "AccessDenied",
                              "This bucket is private: use a presigned URL (see the Skyforge help pages).", path)
        if not key:
            items = "".join(f"<Contents><Key>{escape(k)}</Key><Size>{len(v)}</Size>"
                            f"<LastModified>{LAST_MODIFIED}</LastModified></Contents>"
                            for k, v in sorted(bucket["objects"].items()))
            return self.reply(200, xml(f"<ListBucketResult><Name>{name}</Name>"
                                       f"<KeyCount>{len(bucket['objects'])}</KeyCount>{items}</ListBucketResult>"),
                              "application/xml")
        body = bucket["objects"].get(key)
        if body is None:
            return self.error(404, "NoSuchKey", "The specified key does not exist.", path)
        self.reply(200, body, mimetypes.guess_type(key)[0] or "application/octet-stream")


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 80), Handler).serve_forever()
