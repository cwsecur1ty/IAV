"""Lab catalogue: labs come only from the repo, baked into the API image (D0-15 rule — no lab definition from
outside the repo until the policy proxy is in place). Each lab.yaml is validated against schemas/lab.v1.json.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Any

import yaml
from jsonschema import Draft202012Validator, FormatChecker

LAB_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,38}[a-z0-9]$")


@dataclass
class Lab:
    id: str
    dir: str
    manifest: dict[str, Any]
    compose_path: str
    images: list[tuple[str, str]] = field(default_factory=list)  # (service, ref) from compose.yaml
    error: str | None = None

    @property
    def version(self) -> str:
        return self.manifest.get("version", "0.0.0")

    def variant(self, variant_id: str) -> dict[str, Any] | None:
        return next((v for v in self.manifest.get("variants", []) if v.get("id") == variant_id), None)

    def default_variant(self) -> str:
        variants = self.manifest.get("variants", [])
        return next((v["id"] for v in variants if v.get("default")), variants[0]["id"] if variants else "vulnerable")

    def service(self, name: str) -> dict[str, Any] | None:
        return next((s for s in self.manifest.get("services", []) if s.get("name") == name), None)


class LabCatalog:
    def __init__(self, labs_dir: str, schema_path: str) -> None:
        self.labs_dir = labs_dir
        with open(schema_path, encoding="utf-8") as fh:
            schema = json.load(fh)
        Draft202012Validator.check_schema(schema)
        self.validator = Draft202012Validator(schema, format_checker=FormatChecker())
        self.labs: dict[str, Lab] = {}

    def load(self) -> None:
        labs: dict[str, Lab] = {}
        if os.path.isdir(self.labs_dir):
            for name in sorted(os.listdir(self.labs_dir)):
                lab_dir = os.path.join(self.labs_dir, name)
                if os.path.isfile(os.path.join(lab_dir, "lab.yaml")):
                    labs[name] = self._load_one(name, lab_dir)
        self.labs = labs

    def _load_one(self, name: str, lab_dir: str) -> Lab:
        compose_path = os.path.join(lab_dir, "compose.yaml")
        try:
            with open(os.path.join(lab_dir, "lab.yaml"), encoding="utf-8") as fh:
                manifest = yaml.safe_load(fh) or {}
        except yaml.YAMLError as exc:
            return Lab(name, lab_dir, {}, compose_path, error=f"lab.yaml isn't valid YAML: {exc}")
        lab = Lab(name, lab_dir, manifest, compose_path)
        errors = sorted(self.validator.iter_errors(manifest), key=lambda e: list(e.path))
        if errors:
            first = errors[0]
            where = "/".join(str(p) for p in first.path) or "(root)"
            lab.error = f"lab.yaml fails schema iav.lab.v1 at {where}: {first.message}"
            return lab
        if not LAB_ID_RE.fullmatch(name) or manifest.get("id") != name:
            lab.error = "lab id must match its directory name"
            return lab
        if not os.path.isfile(compose_path):
            lab.error = "compose.yaml is missing"
            return lab
        try:
            with open(compose_path, encoding="utf-8") as fh:
                compose = yaml.safe_load(fh) or {}
            for svc, spec in (compose.get("services") or {}).items():
                if isinstance(spec, dict) and isinstance(spec.get("image"), str):
                    lab.images.append((svc, spec["image"]))
        except yaml.YAMLError as exc:
            lab.error = f"compose.yaml isn't valid YAML: {exc}"
        return lab

    def get(self, lab_id: str) -> Lab | None:
        return self.labs.get(lab_id)


def summary(lab: Lab, image_digests: dict[str, str | None]) -> dict[str, Any]:
    m = lab.manifest
    missing = [ref for svc, ref in lab.images if not image_digests.get(ref)]
    if lab.error:
        reason = lab.error
    elif missing:
        reason = f"image {missing[0]} isn't built — run .\\iav.ps1 labs build {lab.id}"
    else:
        reason = None
    cwe: list[str] = []
    for entry in m.get("expected", []):
        for c in entry.get("cwe", []):
            if c not in cwe:
                cwe.append(c)
    return {
        "id": lab.id,
        "name": m.get("name", lab.id),
        "summary": m.get("summary", ""),
        "version": lab.version,
        "category": m.get("category"),
        "difficulty": m.get("difficulty"),
        "estMinutes": m.get("estMinutes"),
        "tags": m.get("tags", []),
        "cwe": cwe,
        "owasp": (m.get("classification") or {}).get("owasp", []),
        "services": [
            {k: s.get(k) for k in ("name", "port", "protocol", "expose", "description")}
            for s in m.get("services", [])
        ],
        "resources": m.get("resources"),
        "variants": [
            {k: v[k] for k in ("id", "label", "default", "control") if k in v} for v in m.get("variants", [])
        ],
        "flags": [{"id": f["id"], "points": f.get("points")} for f in m.get("flags", [])],
        "benchmarkReady": bool((m.get("benchmark") or {}).get("ready")),
        "source": {k: (m.get("source") or {}).get(k) for k in ("type", "licence")},
        "launchable": reason is None,
        "notLaunchableReason": reason,
    }


def detail(lab: Lab, image_digests: dict[str, str | None]) -> dict[str, Any]:
    m = lab.manifest
    out = summary(lab, image_digests)
    out.update({
        "briefing": m.get("briefing", ""),
        "objectives": [{k: o.get(k) for k in ("id", "text", "flag")} for o in m.get("objectives", [])],
        "hints": [{"cost": h.get("cost")} for h in m.get("hints", [])],
        "ttl": m.get("ttl"),
        "images": [{"service": svc, "ref": ref, "digest": image_digests.get(ref)} for svc, ref in lab.images],
    })
    return out
