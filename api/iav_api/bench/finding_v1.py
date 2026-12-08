"""The finding.v1 adapter (benchmark.md §6.1): the only contract for Kanine and, later, the consolidated platform.

It routes on `schema: finding.v1`, reads `schemaVersion` (absent means 1.0) and validates every record against
the newest 1.x schema, IAV's copy of Tooling's file (`schemas/vendor/finding.v1.schema.json`; Tooling owns
it). A 1.0 record validates against 1.1, so it still works: it has no `cwe`, so it matches on CVE, then on rule
ID, and with no `asset.parameter` its parameter-level matches are weaker.

Validation errors name the field and the rule that failed, never the value: a record's values can carry
evidence, and evidence can carry secrets.
"""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

from jsonschema import Draft202012Validator

from .normalise import Finding, norm_cves, norm_cwes, norm_http_method, split_url

NAME = "finding.v1"
SUPPORTED_MINOR = (1, 1)   # IAV's copy is finding.v1 1.1
MAX_RECORDS = 50_000


class AdapterError(ValueError):
    """The submission as a whole can't be read (not a single bad record)."""


@lru_cache(maxsize=4)
def validator(schema_path: str) -> Draft202012Validator:
    with open(schema_path, encoding="utf-8") as fh:
        return Draft202012Validator(json.load(fh))


def parse(text: str) -> list[Any]:
    """Records from a JSON array, an object with `findings`, one record, or JSON Lines."""
    text = text.lstrip("﻿").strip()
    if not text:
        return []
    try:
        doc = json.loads(text)
    except json.JSONDecodeError:
        records = []
        for n, line in enumerate(text.splitlines(), 1):
            if line.strip():
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError as exc:
                    raise AdapterError(f"line {n}: not JSON ({exc.msg})") from None
    else:
        if isinstance(doc, list):
            records = doc
        elif isinstance(doc, dict) and isinstance(doc.get("findings"), list):
            records = doc["findings"]
        elif isinstance(doc, dict):
            records = [doc]
        else:
            raise AdapterError("expected a JSON array, an object with `findings`, a record, or JSON Lines")
    if len(records) > MAX_RECORDS:
        raise AdapterError(f"{len(records)} records; at most {MAX_RECORDS} per submission")
    return records


def schema_version(record: dict[str, Any]) -> tuple[int, int] | None:
    raw = record.get("schemaVersion", "1.0")
    try:
        major, minor = (int(p) for p in str(raw).split("."))
    except ValueError:
        return None
    return major, minor


def _path(err) -> str:
    return ".".join(str(p) for p in err.absolute_path) or "(record)"


def validate(record: Any, schema_path: str) -> list[str]:
    if not isinstance(record, dict):
        return ["(record): not an object"]
    if record.get("schema") != NAME:
        return ["schema: not finding.v1"]
    version = schema_version(record)
    if version is None or version[0] != 1:
        return ["schemaVersion: not a finding.v1 1.x version"]
    if version > SUPPORTED_MINOR:
        return [f"schemaVersion: {version[0]}.{version[1]} is newer than IAV's copy of the schema "
                f"({SUPPORTED_MINOR[0]}.{SUPPORTED_MINOR[1]}); ask for a newer copy from Tooling"]
    errors = []
    for err in sorted(validator(schema_path).iter_errors(record), key=lambda e: list(e.absolute_path)):
        if err.validator == "required":
            errors.append(f"{_path(err)}: {err.message}")       # names the missing property, not a value
        elif err.validator == "additionalProperties":
            errors.append(f"{_path(err)}: unexpected property")
        else:
            errors.append(f"{_path(err)}: fails `{err.validator}`")
        if len(errors) >= 10:
            break
    return errors


def normalise(record: dict[str, Any]) -> Finding:
    asset = record.get("asset") or {}
    tool = record.get("tool") or {}
    url = asset.get("url")
    url_host, url_port, path = split_url(url)
    port = asset.get("port")
    evidence = record.get("evidence") or []
    text = "\n".join(str(part) for e in evidence for part in (e.get("summary"), e.get("content")) if part)
    return Finding(
        adapter=NAME,
        title=str(record.get("title", ""))[:500],
        tool=str(tool.get("name") or "").lower() or None,
        tool_version=tool.get("version"),
        run_token=tool.get("runToken"),
        cwe=norm_cwes(record.get("cwe")),
        cves=norm_cves(record.get("cves")),
        rule_id=record.get("ruleId"),
        host=str(asset.get("host") or url_host or "").lower() or None,
        port=port if isinstance(port, int) else url_port,
        url=url,
        http_method=norm_http_method(asset.get("httpMethod")),
        path=path,
        param=asset.get("parameter") or None,
        method=record.get("method"),
        confidence=record.get("confidence"),
        severity=record.get("severity"),
        evidence_text=text,
        first_seen=record.get("firstSeen"),
    )


def ingest(text: str, schema_path: str) -> tuple[list[tuple[dict[str, Any], Finding]], list[dict[str, Any]]]:
    """([(raw record, finding)], rejected). A bad record is rejected with its position and errors; the others
    still count."""
    accepted, rejected = [], []
    for i, record in enumerate(parse(text)):
        errors = validate(record, schema_path)
        if errors:
            rejected.append({"record": i, "errors": errors})
        else:
            accepted.append((record, normalise(record)))
    return accepted, rejected
