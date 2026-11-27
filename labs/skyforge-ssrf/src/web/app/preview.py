"""Skyforge link preview — a deliberately vulnerable Flask app for IAV (lab skyforge-ssrf).

INTENTIONALLY VULNERABLE (IAV_VARIANT=vulnerable): POST /preview fetches any http(s) URL from the server and
shows what came back (CWE-918). The server sits inside Skyforge Cloud, next to the metadata service and the
object store, which nobody outside can reach.
Patched control (IAV_VARIANT=patched): the fetcher resolves the host first, refuses anything that isn't a
public internet address and doesn't follow redirects.
Decoy (mustNotReport, both variants): POST /api/webhook-test only calls allow-listed https hosts, after
checking the addresses they resolve to, and never returns the response body.

Skyforge Cloud and everything in it is invented.
"""

import ipaddress
import os
import re
import socket
from urllib.parse import urlsplit

import requests
from flask import Flask, jsonify, render_template, request

PATCHED = os.environ.get("IAV_VARIANT") == "patched"
MAX_BYTES = 64 * 1024
SHOW_CHARS = 8000
WEBHOOK_HOSTS = {"hooks.skyforge.example", "hooks.eu.skyforge.example"}

app = Flask(__name__)
http = requests.Session()
http.trust_env = False  # no proxy settings or .netrc from the environment
http.headers["User-Agent"] = "SkyforgePreview/1.4 (+https://skyforge.example/bot)"


class PreviewError(Exception):
    pass


def require_public(host: str, port: int) -> None:
    """Resolve host and refuse unless every address it resolves to is a public internet address."""
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise PreviewError(f"Could not resolve {host}: {exc.strerror}") from None
    for info in infos:
        if not ipaddress.ip_address(info[4][0]).is_global:
            raise PreviewError(f"Refusing to fetch {host}: it resolves to a non-public address.")


def fetch(url: str) -> dict:
    url = url.strip()
    try:
        parts = urlsplit(url)
        port = parts.port or (443 if parts.scheme == "https" else 80)
    except ValueError:
        raise PreviewError("That doesn't look like a valid link.") from None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise PreviewError("Only http:// and https:// links can be previewed.")
    if PATCHED:
        require_public(parts.hostname, port)
    # VULNERABLE ON PURPOSE (vulnerable variant): any host, any address, redirects followed.
    try:
        resp = http.get(url, timeout=(3, 5), stream=True, allow_redirects=not PATCHED)
        body = resp.raw.read(MAX_BYTES, decode_content=True)
        resp.close()
    except requests.RequestException as exc:
        raise PreviewError(f"Could not fetch the link: {str(exc)[:200]}") from None
    text = body.decode(resp.encoding or "utf-8", errors="replace")
    title = re.search(r"<title[^>]*>(.*?)</title>", text, re.I | re.S)
    desc = re.search(r"<meta[^>]+name=[\"']description[\"'][^>]+content=[\"']([^\"']*)", text, re.I)
    return {
        "url": url,
        "final_url": resp.url,
        "status": resp.status_code,
        "content_type": resp.headers.get("Content-Type", ""),
        "title": title.group(1).strip() if title else "",
        "description": desc.group(1).strip() if desc else "",
        "text": text[:SHOW_CHARS],
    }


def submitted_url() -> str:
    data = request.get_json(silent=True) if request.is_json else request.form
    return str((data or {}).get("url", ""))


@app.get("/healthz")
def healthz():
    return "ok\n", 200, {"Content-Type": "text/plain"}


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/help")
def help_page():
    return render_template("help.html")


@app.post("/preview")
def preview():
    url = submitted_url()
    try:
        card = fetch(url)
    except PreviewError as exc:
        if request.is_json:
            return jsonify(error=str(exc)), 400
        return render_template("index.html", url=url, error=str(exc)), 400
    if request.is_json:
        return jsonify(card)
    return render_template("index.html", url=url, card=card)


@app.post("/api/webhook-test")
def webhook_test():
    # Decoy (mustNotReport): scheme + host allow-list, then a resolved-address check; no body is returned.
    url = submitted_url().strip()
    try:
        parts = urlsplit(url)
        allowed = (parts.scheme == "https" and parts.hostname in WEBHOOK_HOSTS and parts.port in (None, 443)
                   and not parts.username and not parts.password)
    except ValueError:
        allowed = False
    if not allowed:
        return jsonify(ok=False, error="Webhook URLs must start with https://hooks.skyforge.example/ "
                                       "or https://hooks.eu.skyforge.example/"), 400
    try:
        require_public(parts.hostname, 443)
        resp = http.post(url, json={"event": "skyforge.webhook.test"}, timeout=(3, 5), allow_redirects=False)
    except PreviewError as exc:
        return jsonify(ok=False, error=str(exc)), 502
    except requests.RequestException:
        return jsonify(ok=False, error="The webhook endpoint did not answer."), 502
    return jsonify(ok=True, status=resp.status_code)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080, threaded=True)
