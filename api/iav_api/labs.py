"""Lab catalogue: labs come only from the repo, baked into the API image (D0-15 rule — no lab definition from
outside the repo until the policy proxy is in place). Each lab.yaml is validated against schemas/lab.v1.json
and linted (stages R and M, lab-format §4) when the catalogue loads; a lab with errors isn't launchable.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Any

import yaml
from jsonschema import Draft202012Validator, FormatChecker

from . import linter
from .config import parse_duration_minutes

LAB_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,38}[a-z0-9]$")
DEFAULT_TTL_MINUTES = 120


@dataclass
class Lab:
    id: str
    dir: str
    manifest: dict[str, Any]
    compose_path: str
    images: list[tuple[str, str]] = field(default_factory=list)  # (service, ref) from compose.yaml
    error: str | None = None
    findings: list[linter.Finding] = field(default_factory=list)  # stages R and M
    compose_raw: dict[str, Any] = field(default_factory=dict)

    def attack_networks(self) -> list[str]:
        """Networks the attack box and the solver join (lab-format §2/§6): `attackBox.networks`, else the
        networks of the exposed services."""
        declared = (self.manifest.get("attackBox") or {}).get("networks")
        if declared:
            return list(declared)
        services = self.compose_raw.get("services") or {}
        nets: list[str] = []
        for s in self.manifest.get("services", []):
            if s.get("expose") in ("proxy", "tcp"):
                for net in (services.get(s["name"]) or {}).get("networks") or ["default"]:
                    if net not in nets:
                        nets.append(net)
        return nets or ["default"]

    def solver_checks(self) -> list[dict[str, str]]:
        return [{"check": str(e["proof"])[7:], "expected": e["id"]}
                for e in self.manifest.get("expected", []) if str(e.get("proof", "")).startswith("solver:")]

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

    def compose_files(self, variant_id: str) -> list[str]:
        """compose.yaml plus the variant's extra override file, if it has one (lab-format §5)."""
        files = [self.compose_path]
        extra = (self.variant(variant_id) or {}).get("compose")
        if extra:
            files.append(os.path.join(self.dir, extra))
        return files

    def ttl_minutes(self, host_max: int) -> tuple[int, int]:
        """(default, max) in minutes, both capped by the host's IAV_TTL_MAX."""
        ttl = self.manifest.get("ttl") or {}
        maximum = min(parse_duration_minutes(ttl.get("max"), host_max), host_max)
        default = min(parse_duration_minutes(ttl.get("default"), DEFAULT_TTL_MINUTES), maximum)
        return default, maximum

    def declared_security(self) -> dict[str, dict[str, Any]]:
        return {s["name"]: s.get("security") or {} for s in self.manifest.get("services", []) if s.get("name")}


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
                    labs[name] = self.load_one(name, lab_dir)
        self.labs = labs

    def load_one(self, name: str, lab_dir: str) -> Lab:
        compose_path = os.path.join(lab_dir, "compose.yaml")
        try:
            with open(os.path.join(lab_dir, "lab.yaml"), encoding="utf-8") as fh:
                manifest = yaml.safe_load(fh) or {}
        except yaml.YAMLError as exc:
            return Lab(name, lab_dir, {}, compose_path, error=f"lab.yaml isn't valid YAML: {exc}")
        lab = Lab(name, lab_dir, manifest if isinstance(manifest, dict) else {}, compose_path)
        schema_errors = [
            f"lab.yaml fails schema iav.lab.v1 at {'/'.join(str(p) for p in e.path) or '(root)'}: {e.message}"
            for e in sorted(self.validator.iter_errors(manifest), key=lambda e: list(e.path))
        ]
        if not schema_errors and (not LAB_ID_RE.fullmatch(name) or manifest.get("id") != name):
            schema_errors.append("lab id must match its directory name")
        if not os.path.isfile(compose_path):
            lab.error = "compose.yaml is missing"
            return lab

        raw_docs: dict[str, Any] = {}
        try:
            with open(compose_path, encoding="utf-8") as fh:
                raw_docs["compose.yaml"] = yaml.safe_load(fh) or {}
            if not schema_errors:
                for v in manifest.get("variants", []):
                    extra = v.get("compose")
                    if extra and linter._inside(lab_dir, extra) and os.path.isfile(os.path.join(lab_dir, extra)):
                        with open(os.path.join(lab_dir, extra), encoding="utf-8") as fh:
                            raw_docs[extra] = yaml.safe_load(fh) or {}
        except yaml.YAMLError as exc:
            lab.error = f"compose YAML isn't valid: {exc}"
            return lab
        compose = raw_docs["compose.yaml"] if isinstance(raw_docs["compose.yaml"], dict) else {}
        lab.compose_raw = compose
        for svc, spec in (compose.get("services") or {}).items():
            if isinstance(spec, dict) and isinstance(spec.get("image"), str):
                lab.images.append((svc, spec["image"]))

        lab.findings = linter.lint_raw(raw_docs, lab_dir) + linter.lint_manifest(
            manifest, compose, lab_dir, schema_errors=schema_errors)
        errs = linter.errors(lab.findings)
        if errs:
            lab.error = f"{errs[0].rule}: {errs[0].message}" + (f" (+{len(errs) - 1} more)" if len(errs) > 1 else "")
        return lab

    def get(self, lab_id: str) -> Lab | None:
        return self.labs.get(lab_id)


def summary(lab: Lab, image_digests: dict[str, str | None], host_ttl_max: int = 480) -> dict[str, Any]:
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
    try:
        ttl_default, ttl_max = lab.ttl_minutes(host_ttl_max)
    except ValueError:
        ttl_default, ttl_max = DEFAULT_TTL_MINUTES, host_ttl_max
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
            {k: v[k] for k in ("id", "label", "default", "control", "keep") if k in v} for v in m.get("variants", [])
        ],
        "flags": [{"id": f["id"], "points": f.get("points")} for f in m.get("flags", [])],
        "benchmarkReady": bool((m.get("benchmark") or {}).get("ready")),
        "source": {k: (m.get("source") or {}).get(k) for k in ("type", "licence")},
        "ttl": {"defaultMinutes": ttl_default, "maxMinutes": ttl_max},
        "lint": {"errors": len(linter.errors(lab.findings)),
                 "warnings": len([f for f in lab.findings if f.severity == "warn"])},
        "launchable": reason is None,
        "notLaunchableReason": reason,
    }


def detail(lab: Lab, image_digests: dict[str, str | None], host_ttl_max: int = 480) -> dict[str, Any]:
    m = lab.manifest
    out = summary(lab, image_digests, host_ttl_max)
    out.update({
        "briefing": m.get("briefing", ""),
        "objectives": [{k: o.get(k) for k in ("id", "text", "flag")} for o in m.get("objectives", [])],
        "hints": [{"cost": h.get("cost")} for h in m.get("hints", [])],
        "images": [{"service": svc, "ref": ref, "digest": image_digests.get(ref)} for svc, ref in lab.images],
        "lintFindings": [f.as_dict() for f in lab.findings],
        "attackBox": {"mode": (m.get("attackBox") or {}).get("mode", "optional"), "networks": lab.attack_networks()},
        "solverChecks": lab.solver_checks(),
        "solver": m.get("solver"),
    })
    return out
