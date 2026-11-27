/* IAV wireframes: catalogue grid/table, filters, multi-select and the lab detail side sheet.
   Used by catalogue.html and lab-detail.html. Depends on wire.js and fixtures.js. */
(function () {
  "use strict";
  var labs = window.IAV_LABS, CAT = window.IAV_CAT, DIFF = window.IAV_DIFF;
  // every built-in lab ships a solver, ground truth and a patched control (catalogue.md §1)
  labs.forEach(function (l) { l.bench = true; l.solver = true; l.source = "builtin"; l.licence = "MIT"; l.version = l.version || "1.0.0"; l.res = l.res || [0.5, 256, 128]; });
  var I = function (id, c) { return window.IAV.icon(id, c); };
  var state = { view: "grid", q: "", cats: {}, diffs: {}, cached: false, bench: false, solver: false, cwe: "", source: "", sel: {} };
  function cap(s) { return s.charAt(0).toUpperCase() + s.slice(1); }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function chip(cat) { return '<span class="chip cat-' + cat + '">' + I("i-" + cat) + CAT[cat] + "</span>"; }
  function diff(d) { return '<span class="diff" data-level="' + DIFF[d] + '"><i aria-hidden="true"><b></b><b></b><b></b><b></b></i>' + cap(d) + "</span>"; }
  function size(l) { return l.cached ? '<span class="badge cached" title="Image layers are already on this host">' + I("i-check-circle") + "<span>Cached</span></span>" : '<span class="badge" title="Download before first launch">' + I("i-download") + l.size + " MB</span>"; }
  function svcCount(l) { var n = l.services.length; return '<span class="badge">' + I("i-network") + n + (n === 1 ? " service" : " services") + "</span>"; }
  function launchBtn(l) {
    return '<div class="split pop-anchor"><a class="btn btn-sm btn-launch" href="launch.html?lab=' + l.id + '">' + I("i-play") + "Launch</a>" +
      '<button class="btn btn-sm btn-launch" type="button" aria-label="More launch options for ' + esc(l.name) + '" aria-haspopup="menu" aria-expanded="false" data-menu-target="m-' + l.id + '">' + I("i-chev-down") + "</button>" +
      '<div class="menu" id="m-' + l.id + '" role="menu" hidden style="top:calc(100% + 4px);right:0">' +
      '<button role="menuitem" type="button" data-open-lab="' + l.id + '" data-focus-options>' + I("i-settings") + "Launch with options…</button>" +
      '<a role="menuitem" href="launch.html?lab=' + l.id + '&variant=patched">' + I("i-shield") + "Launch patched control</a>" +
      '<button role="menuitem" type="button" data-toast="Added ' + esc(l.name) + ' to a draft suite">' + I("i-plus") + "Add to suite…</button></div></div>";
  }
  function matches(l) {
    var q = state.q.toLowerCase();
    if (q && (l.name + " " + l.summary + " " + l.id + " " + l.cwe.join(" ") + " " + l.owasp.join(" ")).toLowerCase().indexOf(q) < 0) return false;
    var cats = Object.keys(state.cats).filter(function (k) { return state.cats[k]; });
    if (cats.length && cats.indexOf(l.cat) < 0) return false;
    var ds = Object.keys(state.diffs).filter(function (k) { return state.diffs[k]; });
    if (ds.length && ds.indexOf(l.diff) < 0) return false;
    if (state.cached && !l.cached) return false;
    if (state.bench && !l.bench) return false;
    if (state.solver && !l.solver) return false;
    if (state.cwe && (l.cwe.join(" ") + " " + l.owasp.join(" ")).toLowerCase().indexOf(state.cwe.toLowerCase()) < 0) return false;
    if (state.source && state.source !== l.source) return false;
    return true;
  }
  function card(l) {
    var on = !!state.sel[l.id];
    return '<article class="lab-card' + (on ? " is-selected" : "") + '" data-id="' + l.id + '">' +
      '<div class="lc-top"><label class="lc-select"><input type="checkbox" data-select="' + l.id + '"' + (on ? " checked" : "") + ' aria-label="Select ' + esc(l.name) + '"></label>' +
      chip(l.cat) + diff(l.diff) + '<span class="spacer"></span>' + size(l) + "</div>" +
      '<h3><a href="#lab=' + l.id + '" data-open-lab="' + l.id + '">' + esc(l.name) + "</a></h3>" +
      '<p class="lc-sum">' + esc(l.summary) + "</p>" +
      '<div class="lc-meta"><span class="badge">' + I("i-clock") + l.est + " min</span>" + svcCount(l) +
      l.cwe.slice(0, 2).map(function (c) { return '<span class="tag mono">' + c + "</span>"; }).join("") + (l.cwe.length > 2 ? '<span class="tag">+' + (l.cwe.length - 2) + "</span>" : "") + "</div>" +
      '<div class="lc-foot"><span class="mono faint">' + l.id + "</span>" + (l.bench ? '<span class="badge" title="Has ground truth and a must-not-report list">' + I("i-bench") + "Bench-ready</span>" : "") + '<span class="spacer"></span>' + launchBtn(l) + "</div></article>";
  }
  function row(l) {
    var on = !!state.sel[l.id];
    return '<tr data-id="' + l.id + '"' + (on ? ' class="is-selected"' : "") + '><td><input type="checkbox" data-select="' + l.id + '"' + (on ? " checked" : "") + ' aria-label="Select ' + esc(l.name) + '"></td>' +
      '<td><a href="#lab=' + l.id + '" data-open-lab="' + l.id + '">' + esc(l.name) + '</a><div class="mono faint" style="font-size:11px">' + l.id + "</div></td>" +
      "<td>" + chip(l.cat) + "</td><td>" + diff(l.diff) + '</td><td class="num">' + l.est + " min</td><td class=\"num\">" + l.services.length + "</td>" +
      "<td>" + l.cwe.map(function (c) { return '<span class="tag mono">' + c + "</span>"; }).join(" ") + "</td>" +
      "<td>" + size(l) + "</td><td>" + (l.bench ? I("i-check", "sm") + '<span class="sr-only">Yes</span>' : "") + "</td><td>" + launchBtn(l) + "</td></tr>";
  }
  function render() {
    var list = labs.filter(matches);
    var out = document.getElementById("cat-results");
    if (!out) return;
    document.getElementById("cat-count").textContent = list.length + " of " + labs.length + " labs";
    if (!list.length) {
      out.innerHTML = '<div class="panel panel-b empty">' + I("i-search", "lg") + "<div><b>No labs match these filters.</b><p class=\"muted\">Clear a filter or search by CWE, for example <span class=\"mono\">CWE-89</span>.</p></div><button class=\"btn\" type=\"button\" data-clear-filters>Clear filters</button></div>";
    } else if (state.view === "grid") {
      out.innerHTML = '<div class="lab-grid">' + list.map(card).join("") + "</div>";
    } else {
      out.innerHTML = '<div class="panel table-wrap"><table class="table"><thead><tr><th><span class="sr-only">Select</span></th><th>Lab</th><th>Category</th><th>Difficulty</th><th class="num">Time</th><th class="num">Services</th><th>CWE</th><th>Image</th><th>Bench</th><th><span class="sr-only">Launch</span></th></tr></thead><tbody>' + list.map(row).join("") + "</tbody></table></div>";
    }
    renderSel();
  }
  function renderSel() {
    var ids = Object.keys(state.sel).filter(function (k) { return state.sel[k]; });
    var bar = document.getElementById("sel-bar"); if (!bar) return;
    bar.hidden = !ids.length;
    var mem = 0; ids.forEach(function (id) { var l = labs.filter(function (x) { return x.id === id; })[0]; mem += l.services.length * l.res[1]; });
    bar.querySelector("[data-sel-count]").textContent = ids.length + (ids.length === 1 ? " lab selected" : " labs selected");
    bar.querySelector("[data-sel-mem]").textContent = "about " + (mem / 1024).toFixed(1) + " GiB if launched together";
  }

  /* ---------- side sheet ---------- */
  var lastFocus = null;
  function topo(l, attack) {
    var svcs = l.services, n = svcs.length, w = 480, h = 190, bx = 150, bw = 316;
    var s = '<svg class="topo" viewBox="0 0 ' + w + " " + h + '" role="img" aria-label="Topology: ' + n + ' services on an internal network with no egress, reached through an access sidecar">';
    s += '<rect x="4" y="70" width="92" height="44" rx="6" class="t-node t-ext"/><text x="50" y="89" class="t-l">127.0.0.1</text><text x="50" y="104" class="t-s">your browser</text>';
    s += '<rect x="' + bx + '" y="8" width="' + bw + '" height="' + (h - 16) + '" rx="10" class="t-bound"/>';
    s += '<text x="' + (bx + 12) + '" y="26" class="t-s t-left">instance network: internal, egress blocked</text>';
    s += '<rect x="118" y="70" width="64" height="44" rx="6" class="t-node t-side"/><text x="150" y="89" class="t-l">sidecar</text><text x="150" y="104" class="t-s">forwarder</text>';
    s += '<path d="M96 92h22" class="t-link"/>';
    var colX = 330, step = (h - 52) / Math.max(n + (attack ? 1 : 0), 1);
    svcs.forEach(function (sv, i) {
      var y = 38 + i * step, cy = y + 18;
      s += '<path d="M182 92 C 240 92, 260 ' + cy + ", " + (colX - 60) + " " + cy + '" class="t-link' + (sv[3] === "none" ? " t-dash" : "") + '"/>';
      s += '<rect x="' + (colX - 60) + '" y="' + y + '" width="180" height="36" rx="6" class="t-node"/>';
      s += '<text x="' + (colX - 48) + '" y="' + (y + 16) + '" class="t-l t-left">' + sv[0] + "</text>";
      s += '<text x="' + (colX - 48) + '" y="' + (y + 29) + '" class="t-s t-left">' + (sv[2] === "none" ? "internal only" : sv[2] + ":" + sv[1] + (sv[3] === "none" ? ", attack box only" : "")) + "</text>";
    });
    if (attack) {
      var ay = 38 + n * step;
      s += '<rect x="' + (colX - 60) + '" y="' + ay + '" width="180" height="36" rx="6" class="t-node t-attack"/><text x="' + (colX - 48) + '" y="' + (ay + 16) + '" class="t-l t-left">attack box</text><text x="' + (colX - 48) + '" y="' + (ay + 29) + '" class="t-s t-left">browser terminal</text>';
    }
    return s + "</svg>";
  }
  function sheetHTML(l) {
    var brief = l.brief || l.summary;
    var objectives = l.objectives || l.flags.map(function (f) { return "Capture the " + f[1].toLowerCase() + " flag"; });
    var vulns = l.vulns, mustNot = l.mustNot || [];
    var r = l.res, n = l.services.length, memAll = r[1] * n;
    var flagsTxt = l.flags.map(function (f) { return '<span class="mono">' + f[0] + "</span> " + f[2]; }).join(", ");
    var pts = l.flags.reduce(function (a, f) { return a + f[2]; }, 0);
    return '<div class="sheet-h"><div class="row">' + chip(l.cat) + diff(l.diff) + '<span class="badge">' + I("i-clock") + l.est + ' min</span><span class="tag mono">v' + l.version + '</span><span class="spacer"></span>' +
      '<button class="btn btn-ghost btn-icon" type="button" data-close-sheet aria-label="Close lab detail">' + I("i-x") + "</button></div>" +
      '<h2 id="sheet-title" tabindex="-1" style="font-size:var(--fs-xl)">' + esc(l.name) + '</h2><p class="muted">' + esc(l.summary) + '</p><div class="row"><span class="mono faint">' + l.id + "</span>" + size(l) +
      l.owasp.map(function (o) { return '<span class="tag mono">' + o + "</span>"; }).join("") + "</div></div>" +
      '<div class="sheet-b" id="sheet-body">' +
      "<section><h3>Briefing</h3><p>" + esc(brief) + '</p><ol class="objectives">' + objectives.map(function (o) { return "<li>" + esc(o) + "</li>"; }).join("") + "</ol></section>" +
      "<section><h3>Topology</h3>" + topo(l, true) + "</section>" +
      '<section><h3>Resources, source and licence</h3><dl class="kv">' +
      "<dt>Limits</dt><dd>" + r[0] + " CPU, " + r[1] + " MiB, " + r[2] + " PIDs per service</dd>" +
      '<dt>Image</dt><dd><span class="mono">ghcr.io/cwsecur1ty/iav-lab-' + l.id + "@sha256:4be1c09f…a71d</span></dd>" +
      "<dt>Download</dt><dd>" + (l.sizeNote || l.size + " MB") + " plus the shared base" + (l.cached ? ", cached on this host" : "") + "</dd>" +
      "<dt>Source</dt><dd>Built-in, " + l.licence + " licence</dd>" +
      "<dt>Flags</dt><dd>" + flagsTxt + " (" + pts + " points)</dd>" +
      "<dt>Ground truth</dt><dd>" + vulns.length + " expected finding" + (vulns.length > 1 ? "s" : "") + ", " + mustNot.length + " must-not-report, solver passes. Suite <span class=\"mono\">" + l.suite + "</span></dd></dl></section>" +
      '<section><h3>Version history</h3><ol class="versions"><li><span class="mono">' + l.version + "</span><span>Current. Solver and patched control verified in CI.</span><span class=\"faint\">2026-11-20</span></li>" +
      '<li><span class="mono">0.9.0</span><span>Pre-release. Decoy endpoint added to the must-not-report list.</span><span class="faint">2026-11-02</span></li></ol></section>' +
      '<section id="launch-options"><h3>Launch options</h3><div class="opt-grid">' +
      '<div class="field"><label for="opt-ttl">Time to live</label><select id="opt-ttl"><option>30 minutes</option><option>1 hour</option><option selected>2 hours</option><option>4 hours</option><option>8 hours (maximum)</option></select></div>' +
      '<div class="field"><span class="label" id="lbl-variant">Variant</span><div class="seg" role="group" aria-labelledby="lbl-variant"><button type="button" aria-pressed="true" data-seg>Vulnerable</button><button type="button" aria-pressed="false" data-seg>' + I("i-shield") + "Patched control</button></div></div>" +
      '<div class="field" style="grid-column:1/-1"><span class="label" id="lbl-access">Access from your machine</span><div class="seg" role="group" aria-labelledby="lbl-access"><button type="button" aria-pressed="true" data-seg>' + I("i-web") + 'Browser URLs and 127.0.0.1 ports</button><button type="button" aria-pressed="false" data-seg>' + I("i-box") + 'Attack box only</button></div><span class="help">Every exposed service gets a <span class="mono">127.0.0.1</span> port from 49200–49299 for command-line tools. HTTP services also get <span class="mono">&lt;id&gt;-&lt;service&gt;.iav.localhost</span> for the browser.</span></div>' +
      '<label class="switch"><input type="checkbox" checked> Attack box <span class="state">On</span></label>' +
      '<label class="switch"><input type="checkbox" id="opt-egress"> Internet egress <span class="state">Off</span></label>' +
      '<div class="banner warn" id="egress-warn" hidden style="grid-column:1/-1">' + I("i-alert") + "<div><b>This lab will be able to reach the internet.</b> It is intentionally vulnerable, so anything that compromises it can use your connection. Only labs that declare a reason can turn this on, an admin must approve it, and the instance header shows an egress badge for its whole life.</div></div>" +
      "</div></section>" +
      '<section id="spoilers"><div class="row"><h3 style="margin-right:auto">Vulnerabilities and ground truth</h3><label class="switch"><input type="checkbox" data-spoiler-toggle="spoilers"> Show spoilers <span class="state">Off</span></label></div>' +
      '<div class="spoiler-guard" data-spoiler-guard>' + I("i-eye-off") + "<span>Hidden so the lab stays a challenge. Benchmark and Lab Studio views always show ground truth.</span></div>" +
      '<div data-spoiler hidden class="stack"><table class="table"><thead><tr><th>CWE</th><th>Finding</th><th>Location</th><th>Detected by</th></tr></thead><tbody>' +
      vulns.map(function (v) { return '<tr><td class="mono">' + v[0] + "</td><td>" + esc(v[1]) + '</td><td class="mono">' + esc(v[2]) + '</td><td><span class="tag">' + v[3] + "</span></td></tr>"; }).join("") +
      "</tbody></table>" + (mustNot.length ? '<p class="muted" style="font-size:var(--fs-sm)"><b>Must not report:</b> ' + mustNot.map(function (m) { return '<span class="mono">' + m[0] + " " + esc(m[1]) + "</span> (" + esc(m[2]) + ")"; }).join("; ") + "</p>" : "") + "</div></section>" +
      "</div>" +
      '<div class="sheet-f"><span class="muted" style="font-size:var(--fs-xs)">2 h, attack box on, egress off. About ' + memAll + ' MiB of 4.6 GiB free.</span><span class="spacer"></span><button class="btn" type="button" data-close-sheet>Cancel</button><a class="btn btn-primary" href="launch.html?lab=' + l.id + '">' + I("i-play") + "Launch</a></div>";
  }
  function openSheet(id, focusOptions) {
    var l = labs.filter(function (x) { return x.id === id; })[0]; if (!l) return;
    closeSheet(true);
    lastFocus = document.activeElement;
    var scrim = document.createElement("div"); scrim.className = "scrim"; scrim.setAttribute("data-close-sheet", "");
    var sh = document.createElement("aside"); sh.className = "sheet"; sh.setAttribute("role", "dialog"); sh.setAttribute("aria-modal", "true"); sh.setAttribute("aria-labelledby", "sheet-title"); sh.setAttribute("data-anim", "");
    sh.innerHTML = sheetHTML(l);
    document.body.appendChild(scrim); document.body.appendChild(sh);
    var eg = sh.querySelector("#opt-egress"), ew = sh.querySelector("#egress-warn");
    eg.addEventListener("change", function () { ew.hidden = !eg.checked; });
    sh.querySelectorAll(".switch input").forEach(function (i) { i.addEventListener("change", function () { var st = i.parentNode.querySelector(".state"); if (st) st.textContent = i.checked ? "On" : "Off"; }); });
    sh.querySelectorAll("[data-seg]").forEach(function (b) { b.addEventListener("click", function () { b.parentNode.querySelectorAll("[data-seg]").forEach(function (x) { x.setAttribute("aria-pressed", String(x === b)); }); }); });
    var sp = sh.querySelector("[data-spoiler-toggle]");
    sp.addEventListener("change", function () {
      sh.querySelectorAll("[data-spoiler]").forEach(function (x) { x.hidden = !sp.checked; });
      sh.querySelectorAll("[data-spoiler-guard]").forEach(function (x) { x.hidden = sp.checked; });
      sp.parentNode.querySelector(".state").textContent = sp.checked ? "On" : "Off";
    });
    if (focusOptions) { var lo = sh.querySelector("#launch-options"); lo.scrollIntoView(); lo.querySelector("select").focus(); }
    else sh.querySelector("#sheet-title").focus();
    try { history.replaceState(null, "", "#lab=" + id); } catch (e) { /* ignore on file:// */ }
  }
  function closeSheet(silent) {
    document.querySelectorAll(".sheet, .scrim").forEach(function (x) { x.remove(); });
    if (!silent && lastFocus && document.contains(lastFocus)) lastFocus.focus();
    if (!silent) { try { history.replaceState(null, "", location.pathname + location.search); } catch (e) { /* ignore */ } }
  }

  document.addEventListener("iav:ready", function () {
    var search = document.querySelector("[data-search]");
    if (search) search.addEventListener("input", function () { state.q = search.value; render(); });
    document.querySelectorAll("[data-view]").forEach(function (b) {
      b.addEventListener("click", function () {
        state.view = b.getAttribute("data-view");
        document.querySelectorAll("[data-view]").forEach(function (x) { x.setAttribute("aria-pressed", String(x === b)); });
        render();
      });
    });
    document.querySelectorAll("[data-f-cat]").forEach(function (c) { c.addEventListener("change", function () { state.cats[c.getAttribute("data-f-cat")] = c.checked; render(); }); });
    document.querySelectorAll("[data-f-diff]").forEach(function (c) { c.addEventListener("change", function () { state.diffs[c.getAttribute("data-f-diff")] = c.checked; render(); }); });
    ["cached", "bench", "solver"].forEach(function (k) { var c = document.querySelector("[data-f-" + k + "]"); if (c) c.addEventListener("change", function () { state[k] = c.checked; render(); }); });
    var cw = document.querySelector("[data-f-cwe]"); if (cw) cw.addEventListener("input", function () { state.cwe = cw.value.trim(); render(); });
    var src = document.querySelector("[data-f-source]"); if (src) src.addEventListener("change", function () { state.source = src.value; render(); });
    document.addEventListener("change", function (e) {
      var s = e.target.closest("[data-select]"); if (!s) return;
      state.sel[s.getAttribute("data-select")] = s.checked;
      var host = s.closest(".lab-card, tr"); if (host) host.classList.toggle("is-selected", s.checked);
      renderSel();
    });
    document.addEventListener("click", function (e) {
      var o = e.target.closest("[data-open-lab]");
      if (o) { e.preventDefault(); openSheet(o.getAttribute("data-open-lab"), o.hasAttribute("data-focus-options")); return; }
      if (e.target.closest("[data-close-sheet]")) { closeSheet(); return; }
      if (e.target.closest("[data-clear-sel]")) { state.sel = {}; render(); return; }
      if (e.target.closest("[data-clear-filters]")) {
        state.q = ""; state.cats = {}; state.diffs = {}; state.cached = state.bench = state.solver = false; state.cwe = ""; state.source = "";
        document.querySelectorAll(".filters input[type=checkbox]").forEach(function (c) { c.checked = false; });
        document.querySelectorAll(".filters input[type=text], [data-search]").forEach(function (c) { c.value = ""; });
        if (src) src.value = ""; render();
      }
    });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape" && document.querySelector(".sheet") && !document.querySelector(".palette-wrap")) closeSheet(); });
    // preselect for the screenshot of the multi-select bar
    (new URLSearchParams(location.search).get("select") || document.body.getAttribute("data-preselect") || "").split(",").filter(Boolean).forEach(function (id) { state.sel[id] = true; });
    render();
    var open = document.body.getAttribute("data-open-lab") || (location.hash.indexOf("#lab=") === 0 ? location.hash.slice(5) : "");
    if (open) openSheet(open);
  });
})();
