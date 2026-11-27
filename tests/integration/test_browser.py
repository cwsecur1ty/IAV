"""Browser tests (Playwright, Chromium):

- D1-4: a page served from a lab port (127.0.0.1:<port> — same host and same site as the UI) can't obtain or
  use the session, and can't call the API.
- Phase 1 gate screenshots: login, Dashboard, a launch and the Access tab (saved to $IAV_ARTIFACTS).
"""

import os
import re

import pytest

from conftest import ARTIFACTS, BASE, api, launch, stop

playwright = pytest.importorskip("playwright.sync_api")


@pytest.fixture(scope="module")
def browser():
    with playwright.sync_playwright() as p:
        channel = os.environ.get("IAV_BROWSER_CHANNEL")  # "chrome" locally; CI uses Playwright's Chromium
        b = p.chromium.launch(channel=channel, headless=True) if channel else p.chromium.launch(headless=True)
        yield b
        b.close()


def sign_in(page, user, password):
    page.goto(BASE + "/")
    page.wait_for_url(re.compile(r"#/login"), timeout=20000)
    page.get_by_label(re.compile("^username", re.I)).fill(user)
    page.locator("input[type=password]").first.fill(password)
    page.get_by_role("button", name=re.compile("sign in", re.I)).first.click()
    page.wait_for_url(re.compile(r"#/$"), timeout=20000)


@pytest.fixture(scope="module")
def creds():
    user, password = os.environ.get("IAV_TEST_USERNAME"), os.environ.get("IAV_TEST_PASSWORD")
    if not (user and password):
        pytest.skip("browser tests need IAV_TEST_USERNAME / IAV_TEST_PASSWORD")
    return user, password


HOSTILE = """async (ui) => {
  const out = {cookie: document.cookie, ssToken: null, lsToken: null};
  try { out.ssToken = sessionStorage.getItem('iav.token'); } catch (e) { out.ssToken = 'error'; }
  try { out.lsToken = localStorage.getItem('iav.token'); } catch (e) { out.lsToken = 'error'; }
  try {
    const r = await fetch(ui + '/api/me', {credentials: 'include'});
    out.readMe = r.status;
  } catch (e) { out.readMe = 'blocked: ' + e.name; }
  try {
    const r = await fetch(ui + '/api/instances', {method: 'POST', mode: 'no-cors', credentials: 'include',
      headers: {'Content-Type': 'text/plain'}, body: JSON.stringify({lab: 'acme-shop-sqli'})});
    out.launch = r.type;
  } catch (e) { out.launch = 'blocked: ' + e.name; }
  out.frame = await new Promise((resolve) => {
    const f = document.createElement('iframe');
    f.src = ui + '/';
    f.onload = () => { try { resolve(String(f.contentWindow.sessionStorage.getItem('iav.token'))); }
                        catch (e) { resolve('blocked: ' + e.name); } };
    document.body.appendChild(f);
    setTimeout(() => resolve('timeout'), 5000);
  });
  return out;
}"""


def test_lab_port_page_cannot_obtain_or_use_the_session(browser, token, creds):
    inst = launch(token)
    try:
        ctx = browser.new_context()
        ui = ctx.new_page()
        sign_in(ui, *creds)
        assert ui.evaluate("sessionStorage.getItem('iav.token')"), "the UI tab should hold a session"
        assert not [c for c in ctx.cookies() if c["domain"] in ("127.0.0.1", "localhost")
                    and c["name"].lower().startswith("iav")], "IAV must set no cookies"
        before = len(api("GET", "/api/instances", token=token)[1])
        lab = ctx.new_page()
        lab.goto(inst["access"][0]["toolUrl"])          # the lab's own page on 127.0.0.1:<port>
        result = lab.evaluate(HOSTILE, BASE)
        assert "iav" not in result["cookie"].lower()
        assert result["ssToken"] is None and result["lsToken"] is None
        assert str(result["readMe"]).startswith("blocked"), result   # no CORS: the response is unreadable
        after = len(api("GET", "/api/instances", token=token)[1])
        assert after == before, "a request from the lab page launched an instance"
        assert result["frame"].startswith("blocked") or result["frame"] in ("null", "None", "timeout"), result
        # And the API itself refuses the lab's origin for state changes, even with a stolen-looking token:
        lab_origin = inst["access"][0]["toolUrl"].rstrip("/")
        status, _ = api("POST", "/api/instances", {"lab": "acme-shop-sqli"}, token=token, origin=lab_origin)
        assert status == 403
        ctx.close()
    finally:
        stop(token, inst["id"])


def test_phase1_gate_screenshots(browser, token, creds):
    """Login, Dashboard, a launch and the Access tab, saved as CI artifacts."""
    out = ARTIFACTS / "screenshots"
    out.mkdir(parents=True, exist_ok=True)
    ctx = browser.new_context(viewport={"width": 1440, "height": 900}, color_scheme="dark")
    page = ctx.new_page()
    page.goto(BASE + "/")
    page.wait_for_url(re.compile(r"#/login"), timeout=20000)
    page.screenshot(path=str(out / "gate-01-login.png"))
    sign_in(page, *creds)
    page.wait_for_timeout(1500)
    page.screenshot(path=str(out / "gate-02-dashboard.png"))
    page.goto(BASE + "/#/labs/acme-shop-sqli")
    page.get_by_role("button", name=re.compile(r"^\s*Launch\s*$")).click()
    page.wait_for_url(re.compile(r"#/instances/[a-z2-7]{6}"), timeout=20000)
    iid = re.search(r"#/instances/([a-z2-7]{6})", page.url).group(1)
    try:
        page.wait_for_timeout(1500)
        page.screenshot(path=str(out / "gate-03-launch.png"))
        page.get_by_text(re.compile(r"127\.0\.0\.1:\d{4,5}")).first.wait_for(timeout=90000)
        page.wait_for_timeout(2500)
        page.screenshot(path=str(out / "gate-04-access-tab.png"))
    finally:
        ctx.close()
        stop(token, iid)
    assert len(list(out.glob("gate-*.png"))) == 4
