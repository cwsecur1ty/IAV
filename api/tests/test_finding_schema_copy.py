"""IAV's copy of Tooling's finding.v1 schema (Cameron, 2026-11-29): Tooling owns it, IAV never edits it.

The copy's first key is a `$comment` header naming the source repo, commit, version and the SHA-256 of the
copied file. These tests fail when the header and the copy disagree: a version bumped in one place only, an
edited copy, or a version whose fields are missing.
"""

import hashlib
import json
import re

import pytest
from jsonschema import Draft202012Validator

from conftest import REPO

COPY = REPO / "schemas" / "vendor" / "finding.v1.schema.json"

# Fields each minor version adds. A new minor version needs a new entry here, so a newer copy can't land
# without this test being looked at.
FIELDS_ADDED = {
    "1.1": [("schemaVersion",), ("cwe",), ("asset", "httpMethod"), ("asset", "parameter")],
}


@pytest.fixture(scope="module")
def raw():
    return COPY.read_bytes().replace(b"\r\n", b"\n")


@pytest.fixture(scope="module")
def schema(raw):
    return json.loads(raw)


@pytest.fixture(scope="module")
def header(schema):
    text = schema["$comment"]
    m = re.search(
        r"owned by Tooling.*?finding\.v1 version (\d+\.\d+), from Tooling's private repo, "
        r"(\S+) at commit ([0-9a-f]{40})\."
        r".*SHA-256 of the copied file without this line: ([0-9a-f]{64})$",
        text,
        re.S,
    )
    assert m, f"header doesn't have the expected form: {text!r}"
    return {"version": m[1], "path": m[2], "commit": m[3], "sha256": m[4]}


def test_header_is_the_first_key_and_names_the_owner_and_source(schema, header):
    assert next(iter(schema)) == "$comment"
    assert header["path"] == "docs/contracts/finding.v1.schema.json"


def test_copy_is_unedited(raw, header):
    lines = raw.split(b"\n")
    assert lines[1].lstrip().startswith(b'"$comment"'), "the header must be the copy's only added line (line 2)"
    body = b"\n".join(lines[:1] + lines[2:])
    assert hashlib.sha256(body).hexdigest() == header["sha256"], (
        "the copy differs from the file the header names: replace it with a fresh copy from Tooling and update "
        "the header, never edit it here"
    )


def test_declared_version_matches_the_schema_text(schema, header):
    m = re.search(r"Minor version (\d+\.\d+)", schema["description"])
    assert m, "the schema's description no longer states its minor version"
    assert m[1] == header["version"]
    assert re.fullmatch(schema["properties"]["schemaVersion"]["pattern"], header["version"])


def _version(v):
    return tuple(int(x) for x in v.split("."))


def _field(schema, path):
    node = schema
    for key in path:
        assert key in node.get("properties", {}), f"field {'.'.join(path)} is missing from the copy"
        node = node["properties"][key]
    return node


def test_declared_version_has_its_fields(schema, header):
    version = header["version"]
    assert version in FIELDS_ADDED, f"finding.v1 {version} is new to IAV: list the fields it adds in FIELDS_ADDED"
    for added_in, paths in FIELDS_ADDED.items():
        if _version(added_in) > _version(version):
            continue
        for path in paths:
            field = _field(schema, path)
            assert field.get("description", "").startswith(f"Added in {added_in}."), path


def test_copy_is_a_valid_2020_12_schema(schema):
    Draft202012Validator.check_schema(schema)
