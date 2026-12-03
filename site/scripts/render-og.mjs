// Re-renders the Open Graph image, public/og.png (1200 x 630), from og/og.html with the locally installed
// Chrome, then compresses it with sharp. Run it after changing og/og.html: `npm run og`.
// Chrome is found at its default Windows path; set CHROME to use another binary. Nothing is downloaded.
import { spawnSync } from 'node:child_process';
import { existsSync, mkdtempSync, rmSync } from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import sharp from 'sharp';

const siteDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const source = path.join(siteDir, 'og', 'og.html');
const target = path.join(siteDir, 'public', 'og.png');
const chrome =
  process.env.CHROME ?? path.join(process.env.ProgramFiles ?? 'C:\\Program Files', 'Google', 'Chrome', 'Application', 'chrome.exe');

if (!existsSync(chrome)) {
  console.error(`render-og: Chrome not found at ${chrome}; set CHROME to its path`);
  process.exit(2);
}
const tmp = mkdtempSync(path.join(os.tmpdir(), 'iav-og-'));
const raw = path.join(tmp, 'og.png');
try {
  // argv list, no shell. Chrome waits for the page's fonts (local files) before the load event.
  const run = spawnSync(
    chrome,
    ['--headless=new', '--disable-gpu', '--hide-scrollbars', '--window-size=1200,630', `--screenshot=${raw}`, pathToFileURL(source).href],
    { stdio: 'ignore', timeout: 60_000 },
  );
  if (run.status !== 0 || !existsSync(raw)) {
    console.error(`render-og: Chrome exited with ${run.status ?? run.error?.message}`);
    process.exit(1);
  }
  const { width, height } = await sharp(raw).metadata();
  if (width !== 1200 || height !== 630) {
    console.error(`render-og: expected 1200 x 630, got ${width} x ${height}`);
    process.exit(1);
  }
  const info = await sharp(raw).png({ palette: true, effort: 10, compressionLevel: 9 }).toFile(target);
  console.log(`render-og: wrote public/og.png (${info.width} x ${info.height}, ${info.size} bytes)`);
} finally {
  rmSync(tmp, { recursive: true, force: true });
}
