"""Request checks and response headers for every request (pure ASGI middleware).

- `Host` allowlist (DNS-rebinding defence) on everything except the container healthcheck.
- State-changing requests need the UI's own `Origin` and a JSON body (no form posts from other sites).
- Strict CSP, COOP/CORP same-origin, `Origin-Agent-Cluster` (lab ports are same-site; architecture §9).
"""

from __future__ import annotations

import json

SAFE_METHODS = {"GET", "HEAD"}
CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; "
       "connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
SECURITY_HEADERS = [
    (b"content-security-policy", CSP.encode()),
    (b"cross-origin-opener-policy", b"same-origin"),
    (b"cross-origin-resource-policy", b"same-origin"),
    (b"origin-agent-cluster", b"?1"),
    (b"referrer-policy", b"no-referrer"),
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
]
HEALTH_PATH = "/api/health"


class SecurityMiddleware:
    def __init__(self, app, allowed_hosts: frozenset[str], allowed_origins: frozenset[str]) -> None:
        self.app = app
        self.allowed_hosts = allowed_hosts
        self.allowed_origins = allowed_origins

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        path = scope.get("path", "")
        method = scope.get("method", "GET").upper()

        if path != HEALTH_PATH:
            host = headers.get(b"host", b"").decode("latin-1")
            if host not in self.allowed_hosts:
                return await self._reject(send, 421, "Unknown host. Open IAV at its configured address.")
            if method not in SAFE_METHODS:
                origin = headers.get(b"origin", b"").decode("latin-1")
                if origin not in self.allowed_origins:
                    return await self._reject(send, 403, "Origin check failed.")
                ctype = headers.get(b"content-type", b"").decode("latin-1").split(";")[0].strip().lower()
                if ctype != "application/json":
                    return await self._reject(send, 415, "Send JSON (Content-Type: application/json).")

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                existing = {k.lower() for k, _ in message.get("headers", [])}
                extra = [(k, v) for k, v in SECURITY_HEADERS if k not in existing]
                if path.startswith("/api/"):
                    extra.append((b"cache-control", b"no-store"))
                message = {**message, "headers": [*message.get("headers", []), *extra]}
            await send(message)

        return await self.app(scope, receive, send_with_headers)

    async def _reject(self, send, status: int, detail: str) -> None:
        body = json.dumps({"detail": detail}).encode()
        await send({
            "type": "http.response.start",
            "status": status,
            "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode()),
                        *SECURITY_HEADERS],
        })
        await send({"type": "http.response.body", "body": body})
