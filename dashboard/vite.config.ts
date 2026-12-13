import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import type { Plugin, ProxyOptions } from "vite";
import { defineConfig } from "vitest/config";
import { sampleApi } from "./dev/sample-api.ts";

const BACKEND = process.env.AISZXEN_BACKEND ?? "http://127.0.0.1:8787";

const CSP = [
  "default-src 'none'", "script-src 'self'", "style-src 'self'", "font-src 'self'",
  "img-src 'self'", "connect-src 'self'", "base-uri 'none'", "form-action 'none'",
].join("; ");

/** Same-origin policy, in the production build only (the dev server needs inline scripts). */
const csp: Plugin = {
  name: "aiszxen-csp",
  apply: "build",
  transformIndexHtml: (_html, { bundle }) => [
    { tag: "meta", attrs: { "http-equiv": "Content-Security-Policy", content: CSP }, injectTo: "head-prepend" },
    // The body face is preloaded (tech-and-budget.md 3).
    ...Object.keys(bundle ?? {}).filter((f) => f.includes("IBMPlexSans-Text")).map((f) => ({
      tag: "link", attrs: { rel: "preload", href: `/${f}`, as: "font", type: "font/woff2", crossorigin: true }, injectTo: "head" as const,
    })),
  ],
};

/**
 * The backend refuses requests from another origin (contract, S1). Only this server's own page is passed on as the
 * backend's own. Any other origin goes through unchanged and is refused.
 */
const ownOrigin: ProxyOptions["configure"] = (proxy) => {
  proxy.on("proxyReq", (out, req) => {
    if (req.headers.origin === `http://${req.headers.host}`) out.setHeader("origin", BACKEND);
  });
};

export default defineConfig(({ command, mode, isPreview }) => {
  // Samples are the default in development. `--mode live` uses the real backend instead.
  const samples = command === "serve" && !isPreview && mode !== "live" && mode !== "test";
  const proxy: Record<string, ProxyOptions> | undefined = samples ? undefined : { "/api": { target: BACKEND, changeOrigin: true, configure: ownOrigin } };
  return {
    plugins: [react(), tailwindcss(), csp, ...(samples ? [sampleApi()] : [])],
    define: { __SAMPLE_DATA__: JSON.stringify(samples) },
    server: { host: "127.0.0.1", port: 5173, proxy },
    preview: { host: "127.0.0.1", port: 4173, proxy },
    build: { assetsInlineLimit: 0, manifest: true, modulePreload: { polyfill: false } },
    test: { environment: "jsdom", include: ["tests/**/*.test.{ts,tsx}"] },
  };
});
