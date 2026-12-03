// Build-time readers for the IAV repository. Everything the site states as a number or a command comes from
// here, read from the checkout at build time, so the page can't drift from the repo.
//
// The site is built from the `site/` directory (locally, in CI and on Cloudflare Pages, whose root directory
// is `site`), so the repository root is the parent of the working directory.
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import path from 'node:path';
import { parse } from 'yaml';

export const REPO_URL = 'https://github.com/cwsecur1ty/IAV';
export const SITE_URL = 'https://iamvulnerable.dev';

const repoRoot = path.resolve(process.cwd(), '..');

function repoPath(...parts: string[]): string {
  return path.join(repoRoot, ...parts);
}

if (!existsSync(repoPath('labs')) || !existsSync(repoPath('README.md'))) {
  throw new Error(`site build: run it from site/ inside an IAV checkout (no labs/ or README.md under ${repoRoot})`);
}

/** A link to a file or directory on the default branch. The link checker verifies the path exists. */
export function repoLink(relPath: string, anchor?: string): string {
  const kind = relPath === '' || relPath.endsWith('/') ? 'tree' : 'blob';
  const clean = relPath.replace(/\/$/, '');
  return `${REPO_URL}/${kind}/main/${clean}${anchor ? `#${anchor}` : ''}`;
}

/** GitHub's heading anchor: lower case, punctuation dropped (hyphens kept), spaces become hyphens. */
export function githubSlug(heading: string): string {
  return heading
    .trim()
    .toLowerCase()
    .replace(/[^\p{L}\p{N}\s_-]/gu, '')
    .replace(/\s/g, '-');
}

// ---------------------------------------------------------------------------------------------------------
// Labs. Only the public catalogue fields leave this function. Flags, hints, objectives, briefings,
// writeups, solver paths and every ground-truth list (expected, mustNotReport, tolerate, allow) stay behind;
// the only thing taken from expected[] is its CWE ids, which the schema names as the lab's CWE
// classification (schemas/lab.v1.json, `classification`).

export type Category = 'web' | 'api' | 'database' | 'service' | 'infra-cve' | 'cloud-mock' | 'multi-host';
export type Difficulty = 'easy' | 'medium' | 'hard' | 'insane';

export interface PublicLab {
  id: string;
  name: string;
  version: string;
  summary: string;
  category: Category;
  difficulty: Difficulty;
  estMinutes: number;
  owasp: string[];
  cwe: string[];
  services: number;
  hasPatchedControl: boolean;
  benchReady: boolean;
  suites: string[];
  egress: boolean;
}

interface RawLab {
  schema?: unknown;
  id?: unknown;
  name?: unknown;
  version?: unknown;
  summary?: unknown;
  category?: unknown;
  difficulty?: unknown;
  estMinutes?: unknown;
  classification?: { owasp?: unknown; owaspApi?: unknown };
  services?: unknown;
  network?: { egress?: unknown };
  variants?: unknown;
  expected?: unknown;
  benchmark?: { ready?: unknown; suites?: unknown };
  solver?: unknown;
}

function str(v: unknown, field: string, file: string): string {
  if (typeof v !== 'string' || v.trim() === '') throw new Error(`${file}: ${field} must be a non-empty string`);
  return v;
}

function strList(v: unknown): string[] {
  return Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string') : [];
}

const CWE_ID = /^CWE-(\d+)$/;

function toPublicLab(raw: RawLab, file: string): PublicLab {
  if (raw.schema !== 'iav.lab.v1') throw new Error(`${file}: schema is not iav.lab.v1`);
  const cwe = new Set<string>();
  if (Array.isArray(raw.expected)) {
    for (const entry of raw.expected) {
      for (const id of strList((entry as { cwe?: unknown }).cwe)) if (CWE_ID.test(id)) cwe.add(id);
    }
  }
  const variants = Array.isArray(raw.variants) ? (raw.variants as { control?: unknown }[]) : [];
  const estMinutes = raw.estMinutes;
  if (typeof estMinutes !== 'number') throw new Error(`${file}: estMinutes must be a number`);
  return {
    id: str(raw.id, 'id', file),
    name: str(raw.name, 'name', file),
    version: str(raw.version, 'version', file),
    summary: str(raw.summary, 'summary', file),
    category: str(raw.category, 'category', file) as Category,
    difficulty: str(raw.difficulty, 'difficulty', file) as Difficulty,
    estMinutes,
    owasp: [...strList(raw.classification?.owasp), ...strList(raw.classification?.owaspApi)],
    cwe: [...cwe].sort((a, b) => Number(CWE_ID.exec(a)?.[1]) - Number(CWE_ID.exec(b)?.[1])),
    services: Array.isArray(raw.services) ? raw.services.length : 0,
    hasPatchedControl: variants.some((v) => v.control === true),
    benchReady: raw.benchmark?.ready === true,
    suites: strList(raw.benchmark?.suites),
    egress: raw.network?.egress === true,
  };
}

/**
 * Built labs: every labs/<id>/ with a lab.yaml, its compose.yaml and the solver the manifest names. Planned
 * labs live only in docs/catalogue.md and are not listed.
 */
export function loadLabs(): PublicLab[] {
  const labsDir = repoPath('labs');
  const labs: PublicLab[] = [];
  for (const entry of readdirSync(labsDir, { withFileTypes: true })) {
    if (!entry.isDirectory()) continue;
    const dir = path.join(labsDir, entry.name);
    const manifest = path.join(dir, 'lab.yaml');
    if (!existsSync(manifest) || !existsSync(path.join(dir, 'compose.yaml'))) continue;
    const rel = `labs/${entry.name}/lab.yaml`;
    const raw = parse(readFileSync(manifest, 'utf8')) as RawLab;
    if (typeof raw.solver !== 'string' || !existsSync(path.join(dir, raw.solver))) continue;
    const lab = toPublicLab(raw, rel);
    if (lab.id !== entry.name) throw new Error(`${rel}: id ${lab.id} doesn't match its directory`);
    labs.push(lab);
  }
  const order: Record<Difficulty, number> = { easy: 0, medium: 1, hard: 2, insane: 3 };
  return labs.sort((a, b) => order[a.difficulty] - order[b.difficulty] || a.name.localeCompare(b.name));
}

// ---------------------------------------------------------------------------------------------------------
// README: the quick-start block under the "Run it locally" heading, verbatim.

export interface QuickStart {
  heading: string;
  anchor: string;
  lines: string[];
}

export function loadQuickStart(): QuickStart {
  const readme = readFileSync(repoPath('README.md'), 'utf8').replace(/\r\n/g, '\n');
  const heading = /^## (Run it locally.*)$/m.exec(readme);
  if (!heading?.[1]) throw new Error('README.md: no "## Run it locally" heading');
  const after = readme.slice(heading.index + heading[0].length);
  const block = /```powershell\n([\s\S]*?)\n```/.exec(after);
  if (!block?.[1]) throw new Error('README.md: no ```powershell block under "Run it locally"');
  return { heading: heading[1], anchor: githubSlug(heading[1]), lines: block[1].split('\n') };
}

// ---------------------------------------------------------------------------------------------------------
// Licence and stats.

export function loadLicence(): string {
  const first = readFileSync(repoPath('LICENSE'), 'utf8').split(/\r?\n/, 1)[0] ?? '';
  const m = /^(\S+) License$/.exec(first.trim());
  if (!m?.[1]) throw new Error(`LICENSE: unexpected first line "${first}"`);
  return m[1];
}

export interface Stats {
  labsBuilt: number;
  suites: string[];
  labsWithEgress: number;
  licence: string;
}

export function loadStats(labs: PublicLab[]): Stats {
  const suites = new Set<string>();
  for (const lab of labs) if (lab.benchReady) for (const s of lab.suites) suites.add(s);
  return {
    labsBuilt: labs.length,
    suites: [...suites].sort(),
    labsWithEgress: labs.filter((l) => l.egress).length,
    licence: loadLicence(),
  };
}
