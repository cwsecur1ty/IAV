// Copies (and where noted, crops) the real product screenshots the site shows from docs/screenshots/, the
// single source, into src/assets/shots/ (git-ignored). Astro then optimises them to AVIF/WebP at build time.
//
// Every source image here was reviewed for machine details before the first push (docs/phase-1c-review.md,
// "Screenshots under docs/") and again for the site (docs/site.md). Crops only cut pixels away; nothing is
// drawn on or edited. sharp writes no metadata unless asked to, so the outputs carry pixel data only.
import { mkdir, stat } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import sharp from 'sharp';

const siteDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const repoRoot = path.resolve(siteDir, '..');
const outDir = path.join(siteDir, 'src', 'assets', 'shots');

/** @type {{ out: string, src: string, crop?: { left: number, top: number, width: number, height: number } }[]} */
const SHOTS = [
  // Hero: a running lab's Access tab (Phase 1 gate screenshot).
  { out: 'workspace-access.png', src: 'docs/screenshots/phase-1c/gate-04-access-tab.png' },
  // 01 Launch: launch progress with the live log and the launch linter.
  { out: 'launch.png', src: 'docs/screenshots/phase-1c/gate-03-launch.png' },
  // 02 Attack: the lab itself, opened through its subdomain (empty space below the page cut away).
  {
    out: 'lab-storefront.png',
    src: 'docs/screenshots/phase-1a/08-lab-via-subdomain.png',
    crop: { left: 0, top: 0, width: 1440, height: 690 },
  },
  // 04 Contain: the dashboard's status and capacity panels (the lab list below is cut away: it shows lab
  // names from before the S3 renames).
  {
    out: 'dashboard-status.png',
    src: 'docs/screenshots/phase-1c/gate-02-dashboard.png',
    crop: { left: 224, top: 60, width: 1208, height: 284 },
  },
  // 05 Train: the Mission panel of the running lab (briefing, objectives, flags, hints).
  {
    out: 'mission-panel.png',
    src: 'docs/screenshots/phase-1c/gate-04-access-tab.png',
    crop: { left: 224, top: 170, width: 352, height: 596 },
  },
];

await mkdir(outDir, { recursive: true });
for (const shot of SHOTS) {
  const src = path.join(repoRoot, shot.src);
  try {
    await stat(src);
  } catch {
    throw new Error(`prepare-shots: missing source screenshot ${shot.src}`);
  }
  let img = sharp(src);
  if (shot.crop) img = img.extract(shot.crop);
  await img.png({ compressionLevel: 9 }).toFile(path.join(outDir, shot.out));
  console.log(`prepare-shots: ${shot.out} <- ${shot.src}${shot.crop ? ' (cropped)' : ''}`);
}
