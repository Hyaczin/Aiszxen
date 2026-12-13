// Development only. Answers /api from contract/sample/. It is never imported by src/,
// so it cannot end up in a production build.
import { readFileSync } from "node:fs";
import { join } from "node:path";
import type { Plugin } from "vite";
import { liveBackend } from "./sample-live.ts";
import { manageBackend } from "./sample-manage.ts";

export const sample = (name: string) =>
  JSON.parse(readFileSync(join(import.meta.dirname, "../contract/sample", name), "utf8"));

type Reply = { status: number; body: unknown };
const notFound: Reply = { status: 404, body: { error: "not_found" } };
const noSample = (what: string): Reply => ({
  status: 501,
  body: { error: "no_sample", message: `The sample files contain no ${what}.` },
});

export function answer(path: string): Reply {
  const parts = path.replace(/^\/api\/?/, "").split("/").filter(Boolean).map(decodeURIComponent);
  if (parts[0] !== "engagements") return notFound;
  const file = sample("engagements.sample.json");
  if (parts.length === 1) return { status: 200, body: file.overview };

  const detail = [file.detail, file.detail_empty_engagement].find((d) => d.slug === parts[1]);
  if (!detail) return notFound;
  if (parts.length === 2) return { status: 200, body: detail };

  if (parts[2] !== "targets" || parts.length !== 5) return notFound;
  if (!detail.targets.some((t: { canonical: string }) => t.canonical === parts[3])) return notFound;
  const report = sample("target-report.sample.json");
  if (report.target.canonical !== parts[3]) return noSample(`${parts[4]} for ${parts[3]}`);
  if (parts[4] === "report") return { status: 200, body: report };
  if (parts[4] === "evidence") return { status: 200, body: sample("evidence.sample.json") };
  return notFound;
}

export function sampleApi(): Plugin {
  return {
    name: "aiszxen-sample-api",
    apply: "serve",
    configureServer(server) {
      const live = liveBackend();
      const manage = manageBackend();
      server.middlewares.use((req, res, next) => {
        const path = (req.url ?? "").split("?")[0]!;
        if (path !== "/api" && !path.startsWith("/api/")) return next();
        const reply = ({ status, body }: Reply) => {
          res.statusCode = status;
          res.setHeader("Content-Type", "application/json; charset=utf-8");
          res.end(JSON.stringify(body));
        };
        const method = req.method ?? "GET";
        const jobs = path.startsWith("/api/tasks") || path === "/api/policy";
        let sent = "";
        req.on("data", (chunk) => (sent += chunk));
        req.on("end", () => {
          const body = sent ? JSON.parse(sent) : {};
          reply(jobs ? live.answer(method, req.url!, body) : manage.answer(method, path, body));
        });
      });
    },
  };
}
