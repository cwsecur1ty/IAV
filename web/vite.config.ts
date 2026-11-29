import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The SPA is served by iav-api under a strict CSP (script-src 'self'; style-src 'self'; connect-src 'self').
// The build must therefore emit only external, same-origin script and style files: no inline <script>,
// no inline <style>, no CDN, and nothing that injects a <style> element at runtime (see the alias below).
//
// Dev server (decision D1-5; web/README.md): `npm run dev` serves the UI on http://127.0.0.1:5173 and
// proxies /api to the stack on 127.0.0.1:8470. `changeOrigin` rewrites only the Host header (so the API's
// Host allowlist accepts it); the browser's Origin stays http://127.0.0.1:5173, which the API accepts only
// while IAV_DEV_ORIGINS lists it. Development only: never set IAV_DEV_ORIGINS anywhere else.
/**
 * file:///C:/x/y.ts -> C:/x/y.ts and file:///x/y.ts -> /x/y.ts (Vite accepts forward slashes on Windows).
 * Like node:url's fileURLToPath, without pulling Node's typings into this browser project.
 */
function fileUrlToPath(url: URL): string {
  const path = decodeURIComponent(url.pathname);
  return /^\/[A-Za-z]:\//.test(path) ? path.slice(1) : path;
}

interface ProxyEvents {
  on(
    event: "proxyRes",
    listener: (
      proxyRes: { headers: Record<string, string | string[] | undefined>; destroy: () => void },
      req: unknown,
      res: { on: (event: "close", fn: () => void) => void },
    ) => void,
  ): void;
}

export default defineConfig({
  base: "/",
  plugins: [react()],
  resolve: {
    alias: [
      {
        // Radix's scroll lock (react-remove-scroll) injects a <style> element, which the CSP blocks.
        // This stand-in keeps the package's API and adopts the CSS through CSSOM instead.
        find: /^react-style-singleton$/,
        // Absolute: the dev server's dependency optimizer can't resolve a root-relative path.
        replacement: fileUrlToPath(new URL("./src/csp/style-singleton.ts", import.meta.url)),
      },
    ],
  },
  build: {
    outDir: "dist",
    assetsDir: "assets",
    emptyOutDir: true,
    sourcemap: false,
    // Every browser IAV supports has native modulepreload; skip the polyfill.
    modulePreload: { polyfill: false },
  },
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8470",
        changeOrigin: true,
        configure: (proxy) => {
          // Server-Sent Events (/api/events): the proxy pipes the response through unbuffered (Vite doesn't
          // compress proxied responses). Close the upstream stream when the browser goes away, so a closed
          // tab or a reconnect doesn't leave a stream open on the API. (The proxy's event typings come from
          // @types/node, which this project doesn't install, hence the narrow local type.)
          const events = proxy as unknown as ProxyEvents;
          events.on("proxyRes", (proxyRes, _req, res) => {
            const type = String(proxyRes.headers["content-type"] ?? "");
            if (!type.startsWith("text/event-stream")) return;
            res.on("close", () => proxyRes.destroy());
          });
        },
      },
    },
  },
});
