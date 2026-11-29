"""gitleaks for CI: the full git history with .gitleaks.toml (default secret rules, Windows user paths,
private-LAN addresses outside IAV's ranges), plus any private terms from the IAV_PRIVATE_TERMS secret
(comma-separated; e.g. a Windows username) as extra rules. Stdlib only; runs the pinned gitleaks image.

    python3 tools/ci/gitleaks.py            # exit 0 = clean, 1 = findings, 2 = couldn't run
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

IMAGE = "zricethezav/gitleaks@sha256:c00b6bd0aeb3071cbcb79009cb16a60dd9e0a7c60e2be9ab65d25e6bc8abbb7f"  # v8.30.1
REPO = Path(__file__).resolve().parents[2]


def main() -> int:
    docker = shutil.which("docker")
    if not docker:
        print("gitleaks: docker not found", file=sys.stderr)
        return 2
    config = "/repo/.gitleaks.toml"
    terms = [re.sub(r"[^A-Za-z0-9._-]", "", t) for t in os.environ.get("IAV_PRIVATE_TERMS", "").split(",")]
    terms = [t for t in terms if len(t) >= 3]
    extra = REPO / ".git" / "gitleaks.ci.toml"
    if terms:
        rules = "".join(
            f'\n[[rules]]\nid = "iav-private-term-{i}"\ndescription = "A private term from IAV_PRIVATE_TERMS"\n'
            f"regex = '''(?i)\\b{re.escape(t)}\\b'''\n" for i, t in enumerate(terms))
        extra.write_text('[extend]\npath = "/repo/.gitleaks.toml"\n' + rules, encoding="utf-8")
        config = "/repo/.git/gitleaks.ci.toml"
        print(f"gitleaks: {len(terms)} private term(s) added from IAV_PRIVATE_TERMS (values not shown)")
    else:
        # Not a failure: a fork's pull request never gets the secret. On this repo the line shows it's missing.
        notice = "::warning::" if os.environ.get("GITHUB_ACTIONS") == "true" else ""
        print(f"{notice}gitleaks: IAV_PRIVATE_TERMS is empty, so only the shared rules run (no private terms)")
    cmd = [docker, "run", "--rm", "-v", f"{REPO}:/repo", "-e", "GIT_CONFIG_COUNT=1",
           "-e", "GIT_CONFIG_KEY_0=safe.directory", "-e", "GIT_CONFIG_VALUE_0=*",
           IMAGE, "git", "--no-banner", "--redact", "--config", config, "/repo"]
    try:
        return subprocess.run(cmd, check=False).returncode
    finally:
        extra.unlink(missing_ok=True)


if __name__ == "__main__":
    sys.exit(main())
