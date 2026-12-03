// @ts-check
import { defineConfig } from 'astro/config';

// Static output only. Every setting below keeps the build compatible with the strict CSP in public/_headers
// (script-src 'self', style-src 'self', no 'unsafe-inline'): nothing is inlined into the HTML.
export default defineConfig({
  site: 'https://iamvulnerable.dev',
  output: 'static',
  trailingSlash: 'ignore',
  build: {
    // Styles always go to an external .css file, never a <style> tag.
    inlineStylesheets: 'never',
    format: 'directory',
  },
  // Pages are served as-is: no view transitions, no prefetch script, no dev toolbar in the build.
  prefetch: false,
  devToolbar: { enabled: false },
  vite: {
    build: {
      // 0 = never inline scripts, fonts or images as data: URIs or inline <script> tags.
      assetsInlineLimit: 0,
    },
  },
});
