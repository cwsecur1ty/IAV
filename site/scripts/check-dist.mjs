// Checks the built site in dist/ (CI runs it after `astro build`). No network unless --external.
//
// 1. Links. Every href, src and srcset in every page, every url() in the CSS, and the Open Graph image:
//    - same-site paths (and https://iamvulnerable.dev/...) must resolve to a file in dist/, and a #fragment
//      to an id on the target page;
//    - links into this repo on GitHub (https://github.com/cwsecur1ty/IAV/blob|tree/main/<path>) must name a
//      path that exists in this checkout, and a #fragment on a Markdown file must match one of its headings;
//    - any other external URL fails, unless it is listed in GITHUB_PAGES below.
//    With --external, every external URL is also fetched once and must answer 2xx (after redirects).
// 2. Spoilers. No lab's hints, flag locations, ground-truth titles or notes, solver path or writeup text may
//    appear in any page, and nothing shaped like a flag (IAV{...}).
//
// Usage: node scripts/check-dist.mjs [--external]
import { existsSync, readdirSync, readFileSync, statSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { parse } from 'yaml';

const siteDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const repoRoot = path.resolve(siteDir, '..');
const dist = path.join(siteDir, 'dist');
const SITE = 'https://iamvulnerable.dev';
const REPO = 'https://github.com/cwsecur1ty/IAV';
// GitHub pages of the repo that aren't files in it (they can only be checked with --external).
const GITHUB_PAGES = new Set([REPO, `${REPO}/security/policy`]);
const external = process.argv.includes('--external');

const errors = [];
const fail = (msg) => errors.push(msg);

function walk(dir) {
  return readdirSync(dir, { withFileTypes: true }).flatMap((e) =>
    e.isDirectory() ? walk(path.join(dir, e.name)) : [path.join(dir, e.name)],
  );
}

if (!existsSync(path.join(dist, 'index.html'))) {
  console.error('check-dist: dist/index.html is missing; run `npm run build` first');
  process.exit(2);
}
const files = walk(dist);
const pages = files.filter((f) => f.endsWith('.html'));
const html = new Map(pages.map((f) => [f, readFileSync(f, 'utf8')]));

// ---------- ids per page ----------
const idsOf = new Map();
for (const [file, text] of html) {
  idsOf.set(file, new Set([...text.matchAll(/\sid="([^"]+)"/g)].map((m) => m[1])));
}

// ---------- GitHub heading anchors per Markdown file ----------
function githubSlug(heading) {
  return heading
    .trim()
    .toLowerCase()
    .replace(/<[^>]+>/g, '')
    .replace(/\[([^\]]*)\]\([^)]*\)/g, '$1')
    .replace(/[^\p{L}\p{N}\s_-]/gu, '')
    .replace(/\s/g, '-');
}
const mdAnchors = new Map();
function anchorsOf(mdFile) {
  if (!mdAnchors.has(mdFile)) {
    const seen = new Map();
    const set = new Set();
    let inFence = false;
    for (const line of readFileSync(mdFile, 'utf8').split(/\r?\n/)) {
      if (/^\s*```/.test(line)) inFence = !inFence;
      const m = !inFence && /^#{1,6}\s+(.*?)\s*#*\s*$/.exec(line);
      if (!m) continue;
      const base = githubSlug(m[1]);
      const n = seen.get(base) ?? 0;
      seen.set(base, n + 1);
      set.add(n ? `${base}-${n}` : base);
    }
    mdAnchors.set(mdFile, set);
  }
  return mdAnchors.get(mdFile);
}

// ---------- resolve same-site paths ----------
function distFileFor(urlPath) {
  const clean = decodeURIComponent(urlPath).replace(/^\/+/, '');
  const candidates = clean === '' ? ['index.html'] : [clean, path.join(clean, 'index.html'), `${clean}.html`];
  for (const c of candidates) {
    const f = path.join(dist, c);
    if (existsSync(f) && statSync(f).isFile()) return f;
  }
  return null;
}

const externalUrls = new Set();
let checked = 0;

function checkUrl(raw, from) {
  const url = raw.trim().replace(/&amp;/g, '&');
  if (!url || url.startsWith('data:') || url.startsWith('mailto:')) return;
  checked++;
  const where = path.relative(dist, from);
  if (url.startsWith('#')) {
    if (url.length > 1 && !idsOf.get(from)?.has(decodeURIComponent(url.slice(1)))) fail(`${where}: no id for ${url}`);
    return;
  }
  let target = url;
  if (target.startsWith(SITE)) target = target.slice(SITE.length) || '/';
  if (target.startsWith('/') && !target.startsWith('//')) {
    const [pathPart, hash] = target.split('#');
    const file = distFileFor(pathPart.split('?')[0]);
    if (!file) return fail(`${where}: broken link ${url}`);
    if (hash && file.endsWith('.html') && !idsOf.get(file)?.has(decodeURIComponent(hash))) {
      fail(`${where}: ${url} has no #${hash} on its page`);
    }
    return;
  }
  if (/^https?:\/\//.test(target)) {
    externalUrls.add(url);
    const [noHash, hash] = url.split('#');
    if (GITHUB_PAGES.has(noHash.replace(/\/$/, ''))) return;
    const m = new RegExp(`^${REPO}/(blob|tree)/main/(.*)$`).exec(noHash);
    if (!m) return fail(`${where}: external URL outside this repo: ${url}`);
    const rel = decodeURIComponent(m[2]);
    const local = path.join(repoRoot, rel);
    if (!existsSync(local)) return fail(`${where}: ${url} points at ${rel}, which isn't in the repo`);
    const isDir = statSync(local).isDirectory();
    if ((m[1] === 'tree') !== isDir) fail(`${where}: ${url} uses /${m[1]}/ for a ${isDir ? 'directory' : 'file'}`);
    if (hash && rel.endsWith('.md') && !anchorsOf(local).has(hash)) fail(`${where}: ${url}: no heading #${hash} in ${rel}`);
    return;
  }
  fail(`${where}: unrecognised URL ${url}`);
}

for (const [file, text] of html) {
  for (const m of text.matchAll(/\s(href|src)="([^"]*)"/g)) checkUrl(m[2], file);
  for (const m of text.matchAll(/\ssrcset="([^"]*)"/g)) {
    for (const part of m[1].split(',')) checkUrl(part.trim().split(/\s+/)[0] ?? '', file);
  }
  for (const m of text.matchAll(/<meta\s+property="og:image"\s+content="([^"]*)"/g)) checkUrl(m[1], file);
}
for (const css of files.filter((f) => f.endsWith('.css'))) {
  for (const m of readFileSync(css, 'utf8').matchAll(/url\(\s*['"]?([^'")]+)['"]?\s*\)/g)) checkUrl(m[1], css);
}
for (const required of ['robots.txt', 'sitemap.xml', '_headers', 'og.png', 'favicon.svg', '404.html']) {
  if (!existsSync(path.join(dist, required))) fail(`missing dist/${required}`);
}

// ---------- spoiler guard ----------
const forbidden = [];
for (const entry of readdirSync(path.join(repoRoot, 'labs'), { withFileTypes: true })) {
  const dir = path.join(repoRoot, 'labs', entry.name);
  const manifest = path.join(dir, 'lab.yaml');
  if (!entry.isDirectory() || !existsSync(manifest)) continue;
  const lab = parse(readFileSync(manifest, 'utf8'));
  const add = (what, s) => typeof s === 'string' && s.trim().length >= 12 && forbidden.push({ lab: entry.name, what, s: s.trim() });
  for (const h of lab.hints ?? []) add('hint', h.text);
  for (const f of lab.flags ?? []) add('flag location', f.location);
  for (const e of lab.expected ?? []) { add('expected title', e.title); add('expected note', e.notes); }
  for (const list of ['mustNotReport', 'tolerate', 'allow']) for (const e of lab[list] ?? []) add(`${list} note`, e.note);
  add('solver path', lab.solver);
  if (typeof lab.writeup === 'string' && existsSync(path.join(dir, lab.writeup))) {
    for (const line of readFileSync(path.join(dir, lab.writeup), 'utf8').split(/\r?\n/)) {
      const text = line.replace(/^[#>*\-\d.\s]+/, '').trim();
      if (text.length >= 40) add('writeup', text);
    }
  }
}
const decode = (s) => s.replace(/&#39;|&#x27;/g, "'").replace(/&quot;/g, '"').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&');
for (const [file, text] of html) {
  const hay = decode(text).toLowerCase();
  if (/IAV\{[0-9a-f]{8,}\}/i.test(text)) fail(`${path.relative(dist, file)}: contains something shaped like a flag`);
  for (const f of forbidden) {
    if (hay.includes(f.s.toLowerCase())) fail(`${path.relative(dist, file)}: shows ${f.lab}'s ${f.what}: "${f.s.slice(0, 60)}"`);
  }
}

// ---------- optional: fetch external URLs ----------
if (external) {
  for (const url of [...externalUrls].map((u) => u.split('#')[0]).filter((u, i, a) => a.indexOf(u) === i)) {
    try {
      const res = await fetch(url, { method: 'GET', redirect: 'follow', headers: { 'User-Agent': 'iav-site-link-check' } });
      console.log(`external ${res.status} ${url}`);
      if (!res.ok) fail(`external URL answered ${res.status}: ${url}`);
    } catch (e) {
      fail(`external URL failed: ${url} (${e.message})`);
    }
  }
}

console.log(
  `check-dist: ${pages.length} pages, ${checked} links checked (${externalUrls.size} to GitHub${external ? ', fetched' : ', resolved against the checkout'}), ` +
    `${forbidden.length} spoiler strings guarded`,
);
if (errors.length) {
  for (const e of errors) console.error(`  ✗ ${e}`);
  console.error(`check-dist: ${errors.length} problem(s)`);
  process.exit(1);
}
console.log('check-dist: no broken links, no spoilers');
