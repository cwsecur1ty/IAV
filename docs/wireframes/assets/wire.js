/* IAV wireframes: shared behaviour. Load synchronously in <head>.
   Theme boot runs immediately; everything else waits for DOMContentLoaded.
   Fixture-only, no network, works from file://. */
(function () {
  "use strict";

  /* ---------- theme ---------- */
  var THEME_KEY = "iav-wire-theme";
  function storedTheme() { try { return localStorage.getItem(THEME_KEY); } catch (e) { return null; } }
  function storeTheme(t) { try { localStorage.setItem(THEME_KEY, t); } catch (e) { /* storage blocked: ignore */ } }
  var qp = new URLSearchParams(location.search);
  var initial = qp.get("theme") || storedTheme() || "dark";
  if (initial !== "light" && initial !== "dark") initial = "dark";
  document.documentElement.setAttribute("data-theme", initial);

  function setTheme(t) {
    document.documentElement.setAttribute("data-theme", t);
    storeTheme(t);
    document.querySelectorAll("[data-theme-toggle]").forEach(syncToggle);
  }
  function currentTheme() { return document.documentElement.getAttribute("data-theme"); }
  function syncToggle(btn) {
    var dark = currentTheme() === "dark";
    btn.setAttribute("aria-label", dark ? "Switch to light theme" : "Switch to dark theme");
    btn.title = btn.getAttribute("aria-label");
    btn.innerHTML = icon(dark ? "i-sun" : "i-moon");
  }

  /* ---------- icons (inline sprite so <use> works on file://) ---------- */
  var P = {
    "i-mark": '<rect x="3" y="3" width="18" height="18" rx="3"/><rect x="7.5" y="7.5" width="9" height="9" rx="1.5" stroke-dasharray="2.2 2"/>',
    "i-dashboard": '<rect x="3.5" y="3.5" width="7" height="9" rx="1.5"/><rect x="13.5" y="3.5" width="7" height="5" rx="1.5"/><rect x="13.5" y="11.5" width="7" height="9" rx="1.5"/><rect x="3.5" y="15.5" width="7" height="5" rx="1.5"/>',
    "i-catalogue": '<path d="M4 4.5h4v15H4zM10 4.5h4v15h-4z"/><path d="M15.6 5.6l3.6-1 3.3 14.2-3.6 1z"/>',
    "i-instances": '<rect x="3.5" y="4" width="17" height="6" rx="1.5"/><rect x="3.5" y="14" width="17" height="6" rx="1.5"/><path d="M7 7h.01M7 17h.01"/>',
    "i-bench": '<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="4.5"/><circle cx="12" cy="12" r=".9" fill="currentColor"/>',
    "i-progress": '<path d="M4 19.5h16M6.5 16v-4M10.5 16V8.5M14.5 16v-5M18.5 16V5.5"/>',
    "i-studio": '<path d="M9.5 3.5h5M10.5 3.5v5.2L5.2 18a1.8 1.8 0 0 0 1.6 2.6h10.4a1.8 1.8 0 0 0 1.6-2.6l-5.3-9.3V3.5"/><path d="M7.6 14h8.8"/>',
    "i-settings": '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',
    "i-web": '<rect x="3" y="4.5" width="18" height="15" rx="2"/><path d="M3 9h18M6 6.8h.01M8.5 6.8h.01"/>',
    "i-api": '<path d="M9 4.5c-2 0-2.5 1-2.5 2.5v2.5c0 1.2-.8 2.5-2.5 2.5 1.7 0 2.5 1.3 2.5 2.5V17c0 1.5.5 2.5 2.5 2.5M15 4.5c2 0 2.5 1 2.5 2.5v2.5c0 1.2.8 2.5 2.5 2.5-1.7 0-2.5 1.3-2.5 2.5V17c0 1.5-.5 2.5-2.5 2.5"/>',
    "i-database": '<ellipse cx="12" cy="6" rx="7" ry="2.5"/><path d="M5 6v12c0 1.4 3.1 2.5 7 2.5s7-1.1 7-2.5V6M5 12c0 1.4 3.1 2.5 7 2.5s7-1.1 7-2.5"/>',
    "i-service": '<rect x="4" y="7" width="16" height="10" rx="2"/><path d="M8 11v2M12 11v2M16 11v2"/>',
    "i-infra-cve": '<rect x="7" y="7" width="10" height="10" rx="1.5"/><path d="M10 3.5V7M14 3.5V7M10 17v3.5M14 17v3.5M3.5 10H7M3.5 14H7M17 10h3.5M17 14h3.5"/>',
    "i-cloud-mock": '<path d="M7 18.5h10a4 4 0 0 0 .6-7.95A5.5 5.5 0 0 0 7.1 9.3 4.6 4.6 0 0 0 7 18.5z"/>',
    "i-multi-host": '<circle cx="6" cy="6.5" r="2.5"/><circle cx="18" cy="6.5" r="2.5"/><circle cx="12" cy="17.5" r="2.5"/><path d="M8.3 7.6l2.6 7.6M15.7 7.6l-2.6 7.6M8.5 6.5h7"/>',
    "i-check": '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    "i-check-circle": '<circle cx="12" cy="12" r="8.5"/><path d="M8 12.3l2.7 2.7L16 9.6"/>',
    "i-x": '<path d="M6 6l12 12M18 6L6 18"/>',
    "i-x-circle": '<circle cx="12" cy="12" r="8.5"/><path d="M9 9l6 6M15 9l-6 6"/>',
    "i-minus-circle": '<circle cx="12" cy="12" r="8.5" stroke-dasharray="3 2.4"/><path d="M8.5 12h7"/>',
    "i-alert": '<path d="M12 4l9 16H3z"/><path d="M12 10v4.5M12 17.2h.01"/>',
    "i-info": '<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5.5M12 7.8h.01"/>',
    "i-clock": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
    "i-lock": '<rect x="5" y="10.5" width="14" height="10" rx="2"/><path d="M8 10.5V8a4 4 0 0 1 8 0v2.5"/>',
    "i-unlock": '<rect x="5" y="10.5" width="14" height="10" rx="2"/><path d="M8 10.5V8a4 4 0 0 1 7.7-1.5"/>',
    "i-copy": '<rect x="8.5" y="8.5" width="11" height="11" rx="2"/><path d="M15.5 8.5V6A1.5 1.5 0 0 0 14 4.5H6A1.5 1.5 0 0 0 4.5 6v8A1.5 1.5 0 0 0 6 15.5h2.5"/>',
    "i-external": '<path d="M13.5 4.5h6v6M19.5 4.5L11 13M17 13.5V18a1.5 1.5 0 0 1-1.5 1.5h-9A1.5 1.5 0 0 1 5 18V8.5A1.5 1.5 0 0 1 6.5 7H11"/>',
    "i-play": '<path d="M8 5.5v13l10-6.5z"/>',
    "i-stop": '<rect x="6.5" y="6.5" width="11" height="11" rx="1.5"/>',
    "i-reset": '<path d="M4.5 12a7.5 7.5 0 1 0 2.2-5.3M4.5 4.5v4h4"/>',
    "i-plus": '<path d="M12 5v14M5 12h14"/>',
    "i-more": '<circle cx="6" cy="12" r="1.2" fill="currentColor"/><circle cx="12" cy="12" r="1.2" fill="currentColor"/><circle cx="18" cy="12" r="1.2" fill="currentColor"/>',
    "i-search": '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4 4"/>',
    "i-chev-down": '<path d="M6 9.5l6 6 6-6"/>',
    "i-chev-left": '<path d="M14.5 6l-6 6 6 6"/>',
    "i-chev-right": '<path d="M9.5 6l6 6-6 6"/>',
    "i-terminal": '<rect x="3" y="4.5" width="18" height="15" rx="2"/><path d="M7 9.5l3 2.5-3 2.5M12.5 15H17"/>',
    "i-eye": '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="3"/>',
    "i-eye-off": '<path d="M4 4l16 16M10 5.7c.6-.1 1.3-.2 2-.2 6 0 9.5 6.5 9.5 6.5a17 17 0 0 1-2.8 3.6M6.5 7.6C3.9 9.4 2.5 12 2.5 12S6 18.5 12 18.5c1.5 0 2.9-.4 4.1-1M9.9 10a3 3 0 0 0 4.1 4.1"/>',
    "i-flag": '<path d="M5.5 20.5v-16M5.5 5H16l-2.3 3.7L16 12.5H5.5"/>',
    "i-hint": '<path d="M9 18h6M10 21h4M12 3.5a6 6 0 0 0-3.6 10.8c.7.6 1.1 1.4 1.1 2.2v.5h5v-.5c0-.8.4-1.6 1.1-2.2A6 6 0 0 0 12 3.5z"/>',
    "i-sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4"/>',
    "i-moon": '<path d="M19.5 14.5A7.5 7.5 0 0 1 9.5 4.5a7.5 7.5 0 1 0 10 10z"/>',
    "i-keyboard": '<rect x="2.5" y="6" width="19" height="12" rx="2"/><path d="M6 10h.01M9 10h.01M12 10h.01M15 10h.01M18 10h.01M7.5 14h9"/>',
    "i-download": '<path d="M12 4v11M7.5 10.5L12 15l4.5-4.5M5 19.5h14"/>',
    "i-upload": '<path d="M12 15.5v-11M7.5 9L12 4.5 16.5 9M5 19.5h14"/>',
    "i-filter": '<path d="M4 5.5h16l-6.2 7.3v5.7l-3.6 1.5v-7.2z"/>',
    "i-grid": '<rect x="4" y="4" width="6.5" height="6.5" rx="1"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="1"/><rect x="4" y="13.5" width="6.5" height="6.5" rx="1"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1"/>',
    "i-list": '<path d="M8.5 6.5h11M8.5 12h11M8.5 17.5h11M4.5 6.5h.01M4.5 12h.01M4.5 17.5h.01"/>',
    "i-box": '<rect x="3.5" y="8" width="17" height="11.5" rx="1.5"/><path d="M9 8V6a1.5 1.5 0 0 1 1.5-1.5h3A1.5 1.5 0 0 1 15 6v2M3.5 13h17M10.5 13v2h3v-2"/>',
    "i-shield": '<path d="M12 3.5l7.5 3v5.2c0 4.4-3.2 7.7-7.5 8.8-4.3-1.1-7.5-4.4-7.5-8.8V6.5z"/>',
    "i-gauge": '<path d="M4.5 16.5a7.5 7.5 0 1 1 15 0"/><path d="M12 16.5l3.5-4.5"/>',
    "i-memory": '<rect x="3" y="7.5" width="18" height="9" rx="1.5"/><path d="M7 10.5v3M11 10.5v3M15 10.5v3M6 19.5v-3M18 19.5v-3"/>',
    "i-disk": '<rect x="3.5" y="13" width="17" height="6.5" rx="1.5"/><path d="M5 13l2.5-7.5h9L19 13M16.5 16.3h.01"/>',
    "i-star": '<path d="M12 4l2.5 5.2 5.6.7-4.1 3.9 1 5.6L12 16.7l-5 2.7 1-5.6-4.1-3.9 5.6-.7z"/>',
    "i-layers": '<path d="M12 4l8.5 4.5L12 13 3.5 8.5z"/><path d="M3.5 12.5L12 17l8.5-4.5M3.5 16.5L12 21l8.5-4.5"/>',
    "i-pause": '<path d="M9 6v12M15 6v12"/>',
    "i-menu": '<path d="M4 7h16M4 12h16M4 17h16"/>',
    "i-network": '<rect x="9" y="3.5" width="6" height="5" rx="1"/><rect x="3" y="15.5" width="6" height="5" rx="1"/><rect x="15" y="15.5" width="6" height="5" rx="1"/><path d="M12 8.5V12M6 15.5V12h12v3.5"/>',
    "i-trash": '<path d="M4.5 7h15M9.5 7V4.5h5V7M6.5 7l1 12.5h9l1-12.5"/>',
    "i-sidebar": '<rect x="3.5" y="4.5" width="17" height="15" rx="2"/><path d="M9.5 4.5v15"/>',
    "i-user": '<circle cx="12" cy="8.5" r="3.5"/><path d="M5 20c.8-3.6 3.6-5.5 7-5.5s6.2 1.9 7 5.5"/>',
    "i-key": '<circle cx="8" cy="15" r="4"/><path d="M11 12l8.5-8.5M16 7l2.5 2.5M14 9l2 2"/>',
    "i-log": '<path d="M7 3.5h7.5L19 8v12.5H7z"/><path d="M14.5 3.5V8H19M10 12h6M10 15.5h6"/>',
    "i-code": '<path d="M8.5 7.5L4 12l4.5 4.5M15.5 7.5L20 12l-4.5 4.5"/>',
    "i-arrow-up": '<path d="M12 19V5M6.5 10.5L12 5l5.5 5.5"/>',
    "i-arrow-down": '<path d="M12 5v14M6.5 13.5L12 19l5.5-5.5"/>'
  };
  function icon(id, cls) {
    return '<svg class="icon' + (cls ? " " + cls : "") + '" aria-hidden="true" focusable="false"><use href="#' + id + '"/></svg>';
  }
  function injectSprite() {
    var s = '<svg xmlns="http://www.w3.org/2000/svg" style="display:none" aria-hidden="true">';
    for (var k in P) s += '<symbol id="' + k + '" viewBox="0 0 24 24">' + P[k] + "</symbol>";
    s += "</svg>";
    document.body.insertAdjacentHTML("afterbegin", s);
  }

  /* ---------- shell ---------- */
  var NAV = [
    { k: "dashboard", label: "Dashboard", href: "dashboard.html", icon: "i-dashboard", key: "d" },
    { k: "catalogue", label: "Catalogue", href: "catalogue.html", icon: "i-catalogue", key: "c" },
    { k: "instances", label: "Instances", href: "stub.html?p=instances", icon: "i-instances", key: "i", count: "3", stub: true },
    { k: "benchmarks", label: "Benchmarks", href: "benchmark-run.html", icon: "i-bench", key: "b" },
    { k: "progress", label: "Progress", href: "stub.html?p=progress", icon: "i-progress", key: "p", stub: true },
    { k: "studio", label: "Lab Studio", href: "stub.html?p=studio", icon: "i-studio", key: "l", stub: true },
    { k: "settings", label: "Settings", href: "settings-host.html", icon: "i-settings", key: "s" }
  ];

  function buildShell() {
    var page = document.body.getAttribute("data-page");
    var rail = document.querySelector("[data-rail]");
    if (rail) {
      var h = '<a class="brand" href="index.html" title="Wireframe index">' + icon("i-mark") +
        '<span><b>IAV</b><small>IAmVulnerable</small></span></a><ul class="nav">';
      NAV.forEach(function (n) {
        var cur = n.k === page ? ' aria-current="page"' : "";
        var tail = n.count ? '<span class="count" aria-label="' + n.count + ' running">' + n.count + "</span>"
          : n.stub ? '<span class="stub-mark">stub</span>' : "";
        h += '<li><a href="' + n.href + '"' + cur + ">" + icon(n.icon) + "<span>" + n.label + "</span>" + tail + "</a></li>";
      });
      h += "</ul>" +
        '<div class="rail-foot">' +
        '<div class="row"><span>Instances</span><span>3 of 8</span></div><div class="bar ok"><span style="--v:37%"></span></div>' +
        '<div class="row"><span>Memory</span><span>3.1 of 7.7 GiB</span></div><div class="bar"><span style="--v:40%"></span></div>' +
        '<div class="row"><span class="mono">v0.0.0-wire</span><a href="#" data-shortcuts>Shortcuts <kbd>?</kbd></a></div>' +
        "</div>";
      rail.innerHTML = h;
    }
    var top = document.querySelector("[data-topbar]");
    if (top) {
      var crumbs = (top.getAttribute("data-crumbs") || "").split("|").filter(Boolean);
      var c = '<button class="btn btn-ghost btn-icon menu-btn" type="button" data-rail-toggle aria-label="Open navigation">' + icon("i-menu") + "</button>" +
        '<nav class="crumbs" aria-label="Breadcrumb">';
      crumbs.forEach(function (cr, i) {
        var parts = cr.split(">"); var label = parts[0]; var href = parts[1];
        if (i) c += icon("i-chev-right");
        if (i === crumbs.length - 1) c += '<span aria-current="page">' + label + "</span>";
        else c += '<a href="' + (href || "#") + '">' + label + "</a>";
      });
      c += "</nav>" +
        '<button class="palette-launch" type="button" data-palette-open aria-label="Open command palette (Ctrl+K)">' + icon("i-search") +
        "<span>Search labs or run a command</span><kbd>Ctrl</kbd><kbd>K</kbd></button>" +
        '<a class="safety" href="settings-host.html" title="Control plane and all instances are bound to 127.0.0.1">' + icon("i-lock") + '<span class="lbl">Loopback only</span></a>' +
        '<button class="btn btn-ghost btn-icon" type="button" data-theme-toggle></button>' +
        '<span class="avatar" title="Rowan Vale (admin)">RV</span>';
      top.innerHTML = c;
    }
    if (qp.get("exposed")) {
      var hz = '<div class="hazard" role="alert">' + icon("i-alert") +
        '<span><b>IAV is reachable from your network</b> on <span class="mono">192.0.2.10</span>. Labs are intentionally vulnerable.</span>' +
        '<span class="actions"><a class="btn btn-sm" href="settings-host.html">Change bind address</a></span></div>';
      var host = document.querySelector(".main") || document.body;
      host.insertAdjacentHTML("afterbegin", hz);
      document.querySelectorAll(".safety").forEach(function (s) {
        s.classList.add("exposed"); s.innerHTML = icon("i-unlock") + '<span class="lbl">Exposed on 192.0.2.10</span>';
      });
      document.querySelectorAll("[data-exposure-alert]").forEach(function (a) {
        a.className = "alert-row danger";
        a.innerHTML = icon("i-unlock") + '<span><b>Exposed.</b> Bound to <span class="mono">192.0.2.10</span> by an admin setting</span><a class="btn btn-sm" href="settings-host.html">Review</a>';
      });
    }
    document.querySelectorAll("[data-theme-toggle]").forEach(function (b) {
      syncToggle(b);
      b.addEventListener("click", function () { setTheme(currentTheme() === "dark" ? "light" : "dark"); });
    });
    document.querySelectorAll("[data-rail-toggle]").forEach(function (b) {
      b.addEventListener("click", function () { document.body.classList.toggle("rail-open"); });
    });
  }

  /* ---------- toast ---------- */
  function toast(msg, ic) {
    var r = document.querySelector(".toast-region");
    if (!r) { r = document.createElement("div"); r.className = "toast-region"; r.setAttribute("role", "status"); r.setAttribute("aria-live", "polite"); document.body.appendChild(r); }
    var t = document.createElement("div"); t.className = "toast"; t.innerHTML = icon(ic || "i-check") + "<span></span>";
    t.querySelector("span").textContent = msg; r.appendChild(t);
    setTimeout(function () { t.remove(); }, 2600);
  }

  /* ---------- command palette ---------- */
  var CMDS = [
    { g: "Go to", label: "Dashboard", icon: "i-dashboard", href: "dashboard.html", sub: "g d" },
    { g: "Go to", label: "Catalogue", icon: "i-catalogue", href: "catalogue.html", sub: "g c" },
    { g: "Go to", label: "Instances", icon: "i-instances", href: "stub.html?p=instances", sub: "g i" },
    { g: "Go to", label: "Benchmark run r-8h2k4w", icon: "i-bench", href: "benchmark-run.html", sub: "g b" },
    { g: "Go to", label: "Settings: Host", icon: "i-settings", href: "settings-host.html", sub: "g s" },
    { g: "Launch", label: "Launch Acme Shop: login bypass", icon: "i-play", href: "launch.html?lab=acme-shop-sqli", sub: "cached" },
    { g: "Launch", label: "Launch CacheCade: session cache", icon: "i-play", href: "launch.html?lab=cachecade-redis", sub: "cached" },
    { g: "Launch", label: "Launch Skyforge: link preview", icon: "i-play", href: "launch.html?lab=skyforge-ssrf", sub: "cached" },
    { g: "Launch", label: "Launch with options…", icon: "i-settings", href: "lab-detail.html", sub: "" },
    { g: "My instances", label: "Open k3f9q2  CacheCade: session cache", icon: "i-external", href: "workspace.html", sub: "1:42 left" },
    { g: "My instances", label: "Open p7w2nc  Acme Shop: login bypass", icon: "i-external", href: "workspace.html", sub: "0:04 left" },
    { g: "My instances", label: "Extend k3f9q2 by 30 minutes", icon: "i-clock", act: function () { toast("Extended k3f9q2 by 30 minutes", "i-clock"); } },
    { g: "My instances", label: "Stop all of mine…", icon: "i-stop", act: function () { toast("Confirm step: stop 2 instances (k3f9q2, p7w2nc)?", "i-alert"); } },
    { g: "Preferences", label: "Switch theme", icon: "i-moon", act: function () { setTheme(currentTheme() === "dark" ? "light" : "dark"); } },
    { g: "Preferences", label: "Keyboard shortcuts", icon: "i-keyboard", act: function () { openShortcuts(); }, sub: "?" }
  ];
  var lastFocus = null;
  function openPalette() {
    if (document.querySelector(".palette-wrap")) return;
    lastFocus = document.activeElement;
    var w = document.createElement("div"); w.className = "palette-wrap";
    w.innerHTML = '<div class="palette" role="dialog" aria-modal="true" aria-label="Command palette">' +
      '<div class="input-icon">' + icon("i-search") + '<input type="text" role="combobox" aria-expanded="true" aria-controls="pal-list" aria-autocomplete="list" placeholder="Launch a lab, jump to an instance, run a command" autocomplete="off"></div>' +
      '<ul id="pal-list" role="listbox"></ul>' +
      '<div class="foot"><span><kbd>↑</kbd> <kbd>↓</kbd> move</span><span><kbd>Enter</kbd> run</span><span><kbd>Esc</kbd> close</span></div></div>';
    document.body.appendChild(w);
    var input = w.querySelector("input"), list = w.querySelector("ul"), sel = 0, shown = [];
    function render() {
      var q = input.value.trim().toLowerCase(); shown = CMDS.filter(function (c) { return !q || c.label.toLowerCase().indexOf(q) > -1 || c.g.toLowerCase().indexOf(q) > -1; });
      if (sel >= shown.length) sel = Math.max(0, shown.length - 1);
      var h = "", g = null;
      shown.forEach(function (c, i) {
        if (c.g !== g) { g = c.g; h += '<li class="grp" role="presentation">' + g + "</li>"; }
        h += '<li role="option" id="pal-' + i + '" data-i="' + i + '" aria-selected="' + (i === sel) + '">' + icon(c.icon) + "<span>" + c.label + "</span>" + (c.sub ? '<span class="sub">' + c.sub + "</span>" : "") + "</li>";
      });
      if (!shown.length) h = '<li class="grp" role="presentation">No matches. Try a lab name, an instance id or “stop”.</li>';
      list.innerHTML = h; input.setAttribute("aria-activedescendant", shown.length ? "pal-" + sel : "");
      var a = list.querySelector('[aria-selected="true"]'); if (a) a.scrollIntoView({ block: "nearest" });
    }
    function run(i) { var c = shown[i]; if (!c) return; close(); if (c.href) location.href = c.href; else if (c.act) c.act(); }
    function close() { w.remove(); if (lastFocus) lastFocus.focus(); }
    input.addEventListener("input", function () { sel = 0; render(); });
    input.addEventListener("keydown", function (e) {
      if (e.key === "ArrowDown") { sel = Math.min(sel + 1, shown.length - 1); render(); e.preventDefault(); }
      else if (e.key === "ArrowUp") { sel = Math.max(sel - 1, 0); render(); e.preventDefault(); }
      else if (e.key === "Enter") { run(sel); e.preventDefault(); }
      else if (e.key === "Escape") { close(); }
    });
    list.addEventListener("click", function (e) { var li = e.target.closest("[data-i]"); if (li) run(+li.getAttribute("data-i")); });
    w.addEventListener("mousedown", function (e) { if (e.target === w) close(); });
    render(); input.focus();
  }

  function openShortcuts() {
    if (document.querySelector(".palette-wrap")) return;
    lastFocus = document.activeElement;
    var rows = [["Ctrl K", "Command palette"], ["/", "Focus search on this page"], ["g then d / c / i / b / s", "Go to Dashboard, Catalogue, Instances, Benchmarks, Settings"], ["[", "Collapse or expand the workspace side panel"], ["1 to 5", "Switch workspace tabs"], ["e", "Extend the current instance by 30 minutes"], ["Shift R", "Reset the current instance (asks first)"], ["?", "This list"], ["Esc", "Close any overlay"]];
    var w = document.createElement("div"); w.className = "palette-wrap";
    var h = '<div class="palette" role="dialog" aria-modal="true" aria-labelledby="sc-h"><div class="panel-h"><h2 id="sc-h">Keyboard shortcuts</h2><button class="btn btn-ghost btn-icon btn-sm" style="margin-left:auto" type="button" data-close aria-label="Close">' + icon("i-x") + '</button></div><div class="panel-b"><table class="table"><tbody>';
    rows.forEach(function (r) { h += "<tr><td>" + r[0].split(" ").map(function (k) { return k === "then" || k === "to" || k === "/" && r[0].length > 2 ? '<span class="muted">' + k + "</span>" : "<kbd>" + k + "</kbd>"; }).join(" ") + "</td><td>" + r[1] + "</td></tr>"; });
    h += "</tbody></table></div></div>";
    w.innerHTML = h; document.body.appendChild(w);
    var closeBtn = w.querySelector("[data-close]");
    function close() { w.remove(); if (lastFocus) lastFocus.focus(); }
    closeBtn.addEventListener("click", close);
    w.addEventListener("keydown", function (e) { if (e.key === "Escape") close(); });
    w.addEventListener("mousedown", function (e) { if (e.target === w) close(); });
    closeBtn.focus();
  }

  /* ---------- tabs ---------- */
  function initTabs(root) {
    (root || document).querySelectorAll('[role="tablist"]').forEach(function (tl) {
      var tabs = Array.prototype.slice.call(tl.querySelectorAll('[role="tab"]'));
      function select(t, focus) {
        if (t.getAttribute("aria-disabled") === "true") return;
        tabs.forEach(function (x) {
          var on = x === t; x.setAttribute("aria-selected", on); x.tabIndex = on ? 0 : -1;
          var p = document.getElementById(x.getAttribute("aria-controls")); if (p) p.hidden = !on;
        });
        if (focus) t.focus();
        if (tl.id) { try { history.replaceState(null, "", "#" + t.id.replace(/^tab-/, "")); } catch (e) { /* file:// may refuse */ } }
      }
      tabs.forEach(function (t, i) {
        t.addEventListener("click", function () { select(t); });
        t.addEventListener("keydown", function (e) {
          var d = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0; if (!d) return;
          var j = i; do { j = (j + d + tabs.length) % tabs.length; } while (tabs[j].getAttribute("aria-disabled") === "true" && j !== i);
          select(tabs[j], true); e.preventDefault();
        });
      });
      tl._select = function (idx) { if (tabs[idx]) select(tabs[idx], true); };
      var want = location.hash && document.getElementById("tab-" + location.hash.slice(1));
      if (want && tl.contains(want)) select(want);
    });
  }

  /* ---------- menus, disclosures, confirms ---------- */
  function closeMenus(except) {
    document.querySelectorAll("[data-menu-target]").forEach(function (b) {
      var m = document.getElementById(b.getAttribute("data-menu-target"));
      if (m && m !== except) { m.hidden = true; b.setAttribute("aria-expanded", "false"); }
    });
  }
  function initMenus() {
    document.addEventListener("click", function (e) {
      var b = e.target.closest("[data-menu-target]");
      if (b) {
        var m = document.getElementById(b.getAttribute("data-menu-target"));
        var open = m.hidden; closeMenus(m); m.hidden = !open; b.setAttribute("aria-expanded", String(open));
        if (open) { var f = m.querySelector("button, a, input"); if (f) f.focus(); }
        e.stopPropagation(); return;
      }
      if (!e.target.closest(".menu, .confirm")) closeMenus();
      var t = e.target.closest("[data-toggle]");
      if (t) {
        var el = document.getElementById(t.getAttribute("data-toggle"));
        if (el) { el.hidden = !el.hidden; t.setAttribute("aria-expanded", String(!el.hidden)); }
      }
      var cl = e.target.closest("[data-dismiss]");
      if (cl) { var d = document.getElementById(cl.getAttribute("data-dismiss")); if (d) d.hidden = true; closeMenus(); }
      var ts = e.target.closest("[data-toast]");
      if (ts) toast(ts.getAttribute("data-toast"), ts.getAttribute("data-toast-icon") || "i-check");
    });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") closeMenus(); });
  }

  /* ---------- spoilers ---------- */
  function initSpoilers() {
    document.querySelectorAll("[data-spoiler-toggle]").forEach(function (sw) {
      var scope = document.getElementById(sw.getAttribute("data-spoiler-toggle"));
      function apply() {
        var on = sw.checked !== undefined ? sw.checked : sw.getAttribute("aria-pressed") === "true";
        scope.querySelectorAll("[data-spoiler]").forEach(function (x) { x.hidden = !on; });
        scope.querySelectorAll("[data-spoiler-guard]").forEach(function (x) { x.hidden = on; });
        var st = sw.closest("label") && sw.closest("label").querySelector(".state"); if (st) st.textContent = on ? "On" : "Off";
      }
      sw.addEventListener("change", apply); apply();
    });
    document.addEventListener("click", function (e) {
      var r = e.target.closest("[data-reveal]"); if (!r) return;
      var sc = document.getElementById(r.getAttribute("data-reveal"));
      sc.querySelectorAll("[data-spoiler]").forEach(function (x) { x.hidden = false; });
      sc.querySelectorAll("[data-spoiler-guard]").forEach(function (x) { x.hidden = true; });
    });
  }

  /* ---------- TTL countdowns ---------- */
  function fmt(s) { s = Math.max(0, s); var h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), x = s % 60; return (h ? h + ":" + String(m).padStart(2, "0") : m) + ":" + String(x).padStart(2, "0"); }
  function initTTL() {
    var els = Array.prototype.slice.call(document.querySelectorAll("[data-ttl]"));
    if (!els.length) return;
    els.forEach(function (el) { el._left = +el.getAttribute("data-ttl"); el._total = +(el.getAttribute("data-ttl-total") || el._left); });
    function tick() {
      els.forEach(function (el) {
        el._left = Math.max(0, el._left - 1);
        var out = el.querySelector("[data-ttl-text]") || el; out.textContent = fmt(el._left);
        var expiring = el._left <= 300;
        el.classList.toggle("is-expiring", expiring);
        var ring = el.querySelector("circle.fg");
        if (ring) { var c = 2 * Math.PI * +ring.getAttribute("r"); ring.style.strokeDasharray = c; ring.style.strokeDashoffset = c * (1 - el._left / el._total); }
        var st = el.closest("[data-ttl-row]") && el.closest("[data-ttl-row]").querySelector("[data-ttl-status]");
        if (st && expiring && !st.classList.contains("expiring")) { st.className = "status expiring"; st.textContent = "Expires soon"; }
      });
    }
    tick(); setInterval(tick, 1000);
  }

  /* ---------- copy ---------- */
  function initCopy() {
    document.addEventListener("click", function (e) {
      var b = e.target.closest("[data-copy]"); if (!b) return;
      var src = b.getAttribute("data-copy"); var txt = src.charAt(0) === "#" ? (document.querySelector(src) || {}).textContent : src;
      try { navigator.clipboard.writeText(txt || ""); } catch (err) { /* clipboard blocked on file:// in some browsers */ }
      var old = b.innerHTML; b.innerHTML = icon("i-check") + (b.classList.contains("btn-icon") ? "" : "<span>Copied</span>");
      b.setAttribute("aria-label", "Copied"); setTimeout(function () { b.innerHTML = old; b.setAttribute("aria-label", "Copy"); }, 1400);
    });
  }

  /* ---------- keyboard ---------- */
  function initKeys() {
    var gPending = 0;
    document.addEventListener("keydown", function (e) {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); openPalette(); return; }
      var tag = (e.target.tagName || "").toLowerCase();
      if (tag === "input" || tag === "textarea" || tag === "select" || e.target.isContentEditable || e.ctrlKey || e.metaKey || e.altKey) return;
      if (document.querySelector(".palette-wrap")) return;
      if (gPending) {
        var n = NAV.filter(function (x) { return x.key === e.key; })[0]; gPending = 0;
        if (n) { location.href = n.href; e.preventDefault(); } return;
      }
      if (e.key === "g") { gPending = 1; setTimeout(function () { gPending = 0; }, 1200); return; }
      if (e.key === "/") { var s = document.querySelector("[data-search]"); if (s) { s.focus(); e.preventDefault(); } return; }
      if (e.key === "?") { openShortcuts(); e.preventDefault(); return; }
      if (e.key === "[") { var p = document.querySelector("[data-panel-toggle]"); if (p) p.click(); return; }
      if (e.key === "e") { var x = document.querySelector("[data-extend]"); if (x) x.click(); return; }
      if (/^[1-5]$/.test(e.key)) { var tl = document.querySelector('[role="tablist"][data-numkeys]'); if (tl && tl._select) tl._select(+e.key - 1); }
    });
    document.addEventListener("click", function (e) {
      if (e.target.closest("[data-palette-open]")) openPalette();
      if (e.target.closest("[data-shortcuts]")) { e.preventDefault(); openShortcuts(); }
    });
  }

  window.IAV = { icon: icon, toast: toast, fmt: fmt, initTabs: initTabs, setTheme: setTheme };

  document.addEventListener("DOMContentLoaded", function () {
    injectSprite();
    buildShell();
    initTabs();
    initMenus();
    initSpoilers();
    initTTL();
    initCopy();
    initKeys();
    document.querySelectorAll("[data-icon]").forEach(function (el) { el.insertAdjacentHTML("afterbegin", icon(el.getAttribute("data-icon"), el.getAttribute("data-icon-class"))); });
    document.dispatchEvent(new CustomEvent("iav:ready"));
  });
})();
