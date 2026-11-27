import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The SPA is served by iav-api under a strict CSP (script-src 'self'; style-src 'self'; connect-src 'self').
// The build must therefore emit only external, same-origin script and style files: no inline <script>,
// no inline <style>, no CDN. There is deliberately no dev server proxy here: the API checks `Origin` on
// every state change, and a proxy that rewrote it would bypass that check.
export default defineConfig({
  base: "/",
  plugins: [react()],
  build: {
    outDir: "dist",
    assetsDir: "assets",
    emptyOutDir: true,
    sourcemap: false,
    // Every browser IAV supports has native modulepreload; skip the polyfill.
    modulePreload: { polyfill: false },
  },
});
