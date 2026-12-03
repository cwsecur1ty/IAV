import type { APIRoute } from 'astro';
import { SITE_URL } from '../lib/repo';

// The site's indexable pages. The 404 page is left out on purpose.
const PAGES = ['/'];

export const GET: APIRoute = () => {
  const urls = PAGES.map((p) => `  <url><loc>${new URL(p, SITE_URL).href}</loc></url>`).join('\n');
  const body = `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${urls}\n</urlset>\n`;
  return new Response(body, { headers: { 'Content-Type': 'application/xml; charset=utf-8' } });
};
