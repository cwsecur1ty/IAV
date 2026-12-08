"""The normalised finding every adapter produces (benchmark.md §3), and the key and path normalisation the
matcher relies on."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any
from urllib.parse import unquote, urlsplit

SEVERITIES = ("critical", "high", "medium", "low", "info")
CONFIDENCES = ("possible", "probable", "confirmed")
DETECTION_METHODS = ("authenticated", "remote-check", "banner", "imported")
HTTP_METHOD_RE = re.compile(r"^[A-Z]{3,10}$")
_CWE_RE = re.compile(r"^(?:CWE-?)?0*([1-9][0-9]{0,5})$", re.I)
_CVE_RE = re.compile(r"^CVE-[0-9]{4}-[0-9]{4,}$", re.I)


@dataclass
class Finding:
    """One scanner finding, normalised. `index` is its position in the run (assigned when it's stored)."""

    adapter: str
    title: str = ""
    tool: str | None = None              # lower-case scanner name, keys `ruleIds` in ground truth
    tool_version: str | None = None
    run_token: str | None = None
    cwe: list[str] = field(default_factory=list)
    cves: list[str] = field(default_factory=list)
    rule_id: str | None = None
    host: str | None = None
    port: int | None = None
    url: str | None = None
    http_method: str | None = None      # the HTTP method (finding.v1 1.1 asset.httpMethod)
    path: str | None = None             # normalised (norm_path)
    param: str | None = None
    method: str | None = None           # the detection method (finding.v1 `method`)
    confidence: str | None = None
    severity: str | None = None
    evidence_text: str = ""             # for flag detection only; never copied into reports
    first_seen: str | None = None
    index: int = -1

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Finding:
        known = {k: data[k] for k in cls.__dataclass_fields__ if k in data}
        return cls(**known)


def norm_cwe(value: Any) -> str | None:
    """`CWE-89`, `cwe-089`, `89` → `CWE-89`; anything else → None."""
    m = _CWE_RE.match(str(value).strip())
    return f"CWE-{int(m[1])}" if m else None


def norm_cwes(values: Any) -> list[str]:
    out: list[str] = []
    for v in values or []:
        n = norm_cwe(v)
        if n and n not in out:
            out.append(n)
    return out


def norm_cves(values: Any) -> list[str]:
    out: list[str] = []
    for v in values or []:
        s = str(v).strip().upper()
        if _CVE_RE.match(s) and s not in out:
            out.append(s)
    return out


def norm_path(path: str | None) -> str | None:
    """benchmark.md §4 step 3: query stripped, percent-decoded, duplicate and trailing slashes removed. Dot
    segments are kept: a traversal payload in the path is part of where the finding is."""
    if path is None:
        return None
    path = path.split("?", 1)[0].split("#", 1)[0]
    path = unquote(path)
    if not path.startswith("/"):
        path = "/" + path
    path = re.sub(r"/{2,}", "/", path)
    if len(path) > 1 and path.endswith("/"):
        path = path.rstrip("/") or "/"
    return path


def split_url(url: str | None) -> tuple[str | None, int | None, str | None]:
    """(host, port, normalised path) from a URL; the port falls back to the scheme's default."""
    if not url:
        return None, None, None
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return None, None, None
    if not parts.scheme or not parts.hostname:
        return None, None, None
    if port is None:
        port = {"http": 80, "https": 443}.get(parts.scheme.lower())
    return parts.hostname.lower(), port, norm_path(parts.path or "/")


def norm_http_method(value: Any) -> str | None:
    if not value:
        return None
    s = str(value).strip().upper()
    return s if HTTP_METHOD_RE.match(s) else None


def confidence_rank(value: str | None) -> int | None:
    return CONFIDENCES.index(value) if value in CONFIDENCES else None
