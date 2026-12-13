// Size, offline and sample-data checks on the production build in dist/.
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";
import { gzipSync } from "node:zlib";

const KB = 1024;
const LIMIT = { initialJs: 150 * KB, routeJs: 150 * KB, liveJs: 225 * KB, fonts: 80 * KB, preRenderFonts: 60 * KB };
const dist = new URL("../dist/", import.meta.url);
if (!existsSync(new URL("index.html", dist))) {
  console.error("No build found. Run: npm run build");
  process.exit(1);
}
const read = (p) => readFileSync(new URL(p, dist));
const gz = (p) => gzipSync(read(p), { level: 9 }).length;
const files = readdirSync(dist, { recursive: true, withFileTypes: true })
  .filter((f) => f.isFile())
  .map((f) => relative(fileURLToPath(dist), join(f.parentPath, f.name)).replaceAll("\\", "/"));
const html = read("index.html").toString();
const failures = [];

const manifest = JSON.parse(read(".vite/manifest.json"));
const staticGraph = (key, seen = new Set()) => {
  if (seen.has(key)) return seen;
  seen.add(key);
  for (const i of manifest[key].imports ?? []) staticGraph(i, seen);
  return seen;
};
const entry = Object.keys(manifest).find((k) => manifest[k].isEntry);
const initial = staticGraph(entry);
const jsSize = (keys) => [...keys].reduce((n, k) => n + gz(manifest[k].file), 0) + gz("theme.js");
const report = [["Initial route JS", jsSize(initial), LIMIT.initialJs]];
for (const k of Object.keys(manifest).filter((k) => manifest[k].isDynamicEntry)) {
  // The graph is never loaded alone: it opens on the job page.
  const graph = k.endsWith("live/graph.tsx");
  const loaded = staticGraph(k, graph ? staticGraph("src/pages/job.tsx", new Set(initial)) : new Set(initial));
  report.push([graph ? "Live job JS with the graph" : `Route JS with ${k}`, jsSize(loaded), graph ? LIMIT.liveJs : LIMIT.routeJs]);
}
const fonts = files.filter((f) => f.endsWith(".woff2"));
const size = (list) => list.reduce((n, f) => n + read(f).length, 0);
report.push(["Fonts, total", size(fonts), LIMIT.fonts]);
report.push(["Fonts, sans", size(fonts.filter((f) => /sans/i.test(f))), LIMIT.preRenderFonts]);
report.push(["CSS", files.filter((f) => f.endsWith(".css")).reduce((n, f) => n + gz(f), 0), null]);
for (const [label, bytes, limit] of report) {
  console.log(`${label}: ${(bytes / KB).toFixed(1)}KB${limit ? ` of ${limit / KB}KB` : ""}`);
  if (limit && bytes >= limit) failures.push(`${label} is over its limit`);
}

// Samples must never reach a production build.
const samples = ["htb-labs", "acme-webapp", "10.10.11.42", "Exposed .git repository", "Sample data"];
for (const f of files.filter((f) => /\.(js|css|html|json)$/.test(f))) {
  const text = read(f).toString();
  for (const s of samples) if (text.includes(s)) failures.push(`${f} contains sample content: ${s}`);
  if (f.endsWith(".css")) {
    for (const m of text.matchAll(/url\(\s*["']?(https?:|\/\/|data:)/g)) failures.push(`${f} loads from outside: ${m[0]}`);
  }
}
for (const m of html.matchAll(/(?:src|href)="(https?:)?\/\//g)) failures.push(`index.html loads from outside: ${m[0]}`);
const csp = html.match(/http-equiv="Content-Security-Policy" content="([^"]+)"/)?.[1];
if (!csp) failures.push("index.html has no content security policy");
else if (/unsafe|\*|https?:|data:/.test(csp)) failures.push(`The policy is too wide: ${csp}`);
if (/<script(?![^>]*\ssrc=)[^>]*>|<style|\sstyle=/.test(html)) failures.push("index.html has inline script or style, which the policy blocks");
if (!files.some((f) => /licenses\/.*OFL/.test(f))) failures.push("The font licence is missing");

if (failures.length) {
  console.error(failures.join("\n"));
  process.exit(1);
}
console.log("Build: sizes pass, no samples, no outside requests, policy present, licence shipped.");
