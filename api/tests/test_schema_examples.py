"""The Phase 0 schema check (environment.md §4) as a pytest that CI runs (decided 2026-11-27).

- `schemas/lab.v1.json` is a valid Draft 2020-12 schema;
- the worked examples in lab-format.md §10 and §11 validate, and so does every lab in `labs/`;
- 16 mutations of example A are rejected (the negative controls from Phase 0);
- every ```yaml block in docs/*.md parses (the spec's draft included, since the approved 2026-11-27 edit).
"""

import copy
import json
import re

import pytest
import yaml
from jsonschema import Draft202012Validator, FormatChecker

from conftest import REPO

SCHEMA = json.loads((REPO / "schemas" / "lab.v1.json").read_text(encoding="utf-8"))
VALIDATOR = Draft202012Validator(SCHEMA, format_checker=FormatChecker())
LAB_FORMAT = (REPO / "docs" / "lab-format.md").read_text(encoding="utf-8")
YAML_BLOCK = re.compile(r"```yaml\n(.*?)```", re.S)


def example(section: str) -> dict:
    """The first ```yaml block after the '## <section>.' heading of lab-format.md."""
    start = LAB_FORMAT.index(f"\n## {section}.")
    block = YAML_BLOCK.search(LAB_FORMAT, start)
    assert block, f"no yaml block after §{section}"
    return yaml.safe_load(block.group(1))


def errors(doc: dict) -> list[str]:
    return [e.message for e in VALIDATOR.iter_errors(doc)]


def test_schema_is_valid_draft_2020_12():
    Draft202012Validator.check_schema(SCHEMA)
    assert SCHEMA["$schema"] == "https://json-schema.org/draft/2020-12/schema"


@pytest.mark.parametrize("section,lab_id", [("10", "acme-shop-sqli"), ("11", "joystash-redis")])
def test_worked_examples_validate(section, lab_id):
    doc = example(section)
    assert doc["id"] == lab_id
    assert errors(doc) == []


def test_every_repo_lab_validates():
    labs = sorted(p for p in (REPO / "labs").glob("*/lab.yaml"))
    assert labs
    for path in labs:
        assert errors(yaml.safe_load(path.read_text(encoding="utf-8"))) == [], path.parent.name


def _set(doc, path, value):
    node = doc
    for key in path[:-1]:
        node = node[key]
    if value is DELETE:
        del node[path[-1]]
    else:
        node[path[-1]] = value


DELETE = object()
NEGATIVE = [
    ("builtin lab without solver", ("solver",), DELETE),
    ("builtin lab without variants", ("variants",), DELETE),
    ("missing expected", ("expected",), DELETE),
    ("unknown top-level key", ("privileged",), True),
    ("bad id (uppercase)", ("id",), "Acme-Shop"),
    ("bad version (not semver)", ("version",), "1.0"),
    ("OWASP tag without edition", ("classification", "owasp"), ["A05"]),
    ("flag env not IAV_FLAG_*", ("flags", 0, "inject", "env"), "ADMIN_FLAG"),
    ("flag inject with env and file", ("flags", 0, "inject"),
     {"service": "web", "env": "IAV_FLAG_ADMIN_PANEL", "file": "/run/iav/flags/x"}),
    ("flag file outside /run/iav/flags", ("flags", 0, "inject"), {"service": "web", "file": "/etc/flag"}),
    ("expose proxy on tcp service", ("services", 0, "protocol"), "tcp"),
    ("solver path with ..", ("solver",), "../../etc/passwd"),
    ("proof not flag:/solver:/none", ("expected", 0, "proof"), "trust me"),
    ("decoy without any match key", ("mustNotReport", 0),
     {"service": "web", "path": "/search", "note": "Parameterised decoy: same table, bound parameters"}),
    ("CWE id malformed", ("expected", 0, "cwe"), ["89"]),
    ("egress as a string", ("network", "egress"), "yes"),
]


@pytest.mark.parametrize("name,path,value", NEGATIVE, ids=[n for n, _, _ in NEGATIVE])
def test_negative_controls_are_rejected(name, path, value):
    doc = copy.deepcopy(example("10"))
    _set(doc, path, value)
    assert errors(doc), f"{name}: the schema accepted it"


def test_every_yaml_block_in_the_docs_parses():
    checked = 0
    for md in sorted((REPO / "docs").glob("*.md")):
        text = md.read_text(encoding="utf-8")
        for block in YAML_BLOCK.findall(text):
            # The compose examples carry digest placeholders; nothing else is substituted.
            yaml.safe_load(block.replace("<pinned>", "0" * 64))
            checked += 1
    assert checked >= 7  # lab-format.md's six blocks + the spec's draft lab.yaml


# --- `/**` prefix paths (lab-format §7.1, §14; slice 2A) ------------------------------------------------
@pytest.mark.parametrize("path, param, ok", [
    ("/.git/**", None, True),
    ("/api/v1/projects/{id}", "id", True),
    ("/static/**", None, True),
    ("/{id}/**", None, True),
    ("/files/*.txt", None, True),     # a single * is a literal character, as before the prefix form
    ("/**", None, False),             # the whole service: a service-level entry instead (2A review)
    ("//**", None, False),
    ("/a/**/b", None, False),         # ** only as the last segment
    ("/a**", None, False),            # ... and only as a whole segment
    ("/a/***", None, False),
    ("/.git/**", "file", False),      # never together with param
    ("/**", "file", False),
])
def test_prefix_paths(path, param, ok):
    doc = example("10")
    loc = {"path": path, **({"param": param} if param else {})}
    doc["expected"][0]["location"] = loc
    doc["mustNotReport"][0] = {"service": "web", "path": path, "cwe": ["CWE-89"], "note": "decoy"}
    if param:
        doc["mustNotReport"][0] = {"service": "web", "location": loc, "cwe": ["CWE-89"], "note": "decoy"}
    assert (errors(doc) == []) is ok, errors(doc)
