"""Run Kanine's own service_fingerprint check against lab hosts (throwaway, slice 1B follow-up).

Kanine's source is NOT in this repo: mount a read-only copy of Kanine's `backend/` at /kanine (taken from the
Tooling workspace into a scratch directory; Tooling itself is never written) and run on the lab network:

    docker run --rm --network <project>_default -v <copy>:/kanine:ro -e PYTHONPATH=/kanine \
        -e PYTHONDONTWRITEBYTECODE=1 localhost/iav-labtest-kanine:dev python - cache metrics < this file

Uses Kanine's real TrafficPolicy/ScopeChecker (scope = the one host) and ServiceFingerprintCheck unchanged,
and prints what it reports for port 6379.
"""

import sys
from types import SimpleNamespace

from app.scanner.checks.service_fingerprint import ServiceFingerprintCheck
from app.scanner.scope import ScopeChecker
from app.scanner.transport import TrafficPolicy

for host in sys.argv[1:]:
    ctx = SimpleNamespace(target_url=f"http://{host}/",
                          client=SimpleNamespace(policy=TrafficPolicy(ScopeChecker(host), label="labtest")))
    for f in ServiceFingerprintCheck().run(ctx):
        if hasattr(f, "vulnerability"):
            ev = f.evidence or {}
            detail = ev.get("services") or ev.get("banner_preview") or ""
            print(f"{host}: finding '{f.vulnerability}' severity={f.severity} | {str(detail)[:160]}")
        elif getattr(f, "port", None) == 6379:
            print(f"{host}: port-service 6379 service={f.service} product={f.product} version={f.version} "
                  f"warning={f.warning!r} banner={str(f.banner)[:60]!r}")
