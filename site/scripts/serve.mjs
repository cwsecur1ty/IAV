// Serves dist/ on 127.0.0.1 with the headers from public/_headers applied, the way Cloudflare Pages applies
// them, so the CSP can be checked locally before deploying. Supports what this site's _headers uses: path
// rules with a trailing `*`, and absolute https:// rules (ignored here: they only match pages.dev hosts).
// No dependencies. Usage: npm run preview   (PORT=4321 by default)
import { createServer } from 'node:http';
import { readFile, stat } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const siteDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const dist = path.join(siteDir, 'dist');
const port = Number(process.env.PORT ?? 4321);

const TYPES = {
  '.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
  '.svg': 'image/svg+xml', '.png': 'image/png', '.webp': 'image/webp', '.avif': 'image/avif',
  '.woff2': 'font/woff2', '.woff': 'font/woff', '.xml': 'application/xml; charset=utf-8',
  '.txt': 'text/plain; charset=utf-8', '.ico': 'image/x-icon', '.json': 'application/json',
};

/** Parses _headers into [{ pattern, headers: [[name, value]] }]. */
function parseHeaders(text) {
  const rules = [];
  let current = null;
  for (const raw of text.split(/\r?\n/)) {
    if (!raw.trim() || raw.trim().startsWith('#')) continue;
    if (!/^\s/.test(raw)) {
      current = { pattern: raw.trim(), headers: [] };
      rules.push(current);
    } else if (current) {
      const i = raw.indexOf(':');
      if (i > 0) current.headers.push([raw.slice(0, i).trim(), raw.slice(i + 1).trim()]);
    }
  }
  return rules;
}

function matches(pattern, urlPath) {
  if (/^https?:\/\//.test(pattern)) return false;
  const escape = (s) => s.replace(/[.+?^${}()|[\]\\]/g, '\\$&');
  const re = new RegExp(`^${pattern.split('*').map(escape).join('.*')}$`);
  return re.test(urlPath);
}

const rules = parseHeaders(await readFile(path.join(dist, '_headers'), 'utf8'));

async function resolveFile(urlPath) {
  const clean = path.normalize(decodeURIComponent(urlPath)).replace(/^[/\\]+/, '');
  const file = path.join(dist, clean);
  if (!file.startsWith(dist)) return null;
  for (const candidate of [file, path.join(file, 'index.html'), `${file}.html`]) {
    try {
      if ((await stat(candidate)).isFile()) return candidate;
    } catch { /* try the next */ }
  }
  return null;
}

createServer(async (req, res) => {
  const urlPath = new URL(req.url ?? '/', 'http://localhost').pathname;
  let file = await resolveFile(urlPath);
  let status = 200;
  if (!file || path.basename(file) === '_headers') {
    file = path.join(dist, '404.html');
    status = 404;
  }
  for (const rule of rules) {
    if (!matches(rule.pattern, urlPath)) continue;
    for (const [name, value] of rule.headers) {
      const prev = res.getHeader(name);
      res.setHeader(name, prev ? `${prev}, ${value}` : value);
    }
  }
  res.setHeader('Content-Type', TYPES[path.extname(file)] ?? 'application/octet-stream');
  res.writeHead(status);
  res.end(req.method === 'HEAD' ? undefined : await readFile(file));
}).listen(port, '127.0.0.1', () => {
  console.log(`serve: dist/ with _headers on http://127.0.0.1:${port}/`);
});
