import { useSyncExternalStore, type AnchorHTMLAttributes, type MouseEvent } from "react";

// A few routes and URL filters need no library.
export type Route =
  | { page: "overview" }
  | { page: "engagement"; slug: string }
  | { page: "target" | "results" | "evidence" | "runs" | "compare"; slug: string; target: string }
  | { page: "run"; slug: string; target: string; run: string }
  | { page: "jobs"; slug: string }
  | { page: "job"; slug: string; job: string }
  | { page: "unknown" };

const part = encodeURIComponent;
export const paths = {
  overview: () => "/",
  engagement: (slug: string) => `/engagements/${part(slug)}`,
  target: (slug: string, target: string) => `/engagements/${part(slug)}/targets/${part(target)}`,
  results: (slug: string, target: string, search = "") => `${paths.target(slug, target)}/results${search}`,
  evidence: (slug: string, target: string) => `${paths.target(slug, target)}/evidence`,
  runs: (slug: string, target: string) => `${paths.target(slug, target)}/runs`,
  run: (slug: string, target: string, run: string) => `${paths.runs(slug, target)}/${part(run)}`,
  compare: (slug: string, target: string, from = "", to = "") => `${paths.target(slug, target)}/compare${from && to ? `?${new URLSearchParams({ from, to })}` : ""}`,
  jobs: (slug: string) => `${paths.engagement(slug)}/jobs`,
  job: (slug: string, id: string) => `${paths.jobs(slug)}/${part(id)}`,
};

export function parse(pathname: string): Route {
  let p: string[];
  try {
    p = pathname.split("/").filter(Boolean).map(decodeURIComponent);
  } catch {
    return { page: "unknown" };
  }
  if (p.length === 0) return { page: "overview" };
  const [root, slug, targets, target, leaf, run] = p;
  if (root !== "engagements" || !slug || p.length > 6) return { page: "unknown" };
  if (p.length === 2) return { page: "engagement", slug };
  if (targets === "jobs" && p.length <= 4) return target ? { page: "job", slug, job: target } : { page: "jobs", slug };
  if (targets !== "targets" || !target) return { page: "unknown" };
  if (leaf === undefined) return { page: "target", slug, target };
  if (run !== undefined) return leaf === "runs" ? { page: "run", slug, target, run } : { page: "unknown" };
  return leaf === "results" || leaf === "evidence" || leaf === "runs" || leaf === "compare" ? { page: leaf, slug, target } : { page: "unknown" };
}

const listeners = new Set<() => void>();
let moved = false;
const notify = () => {
  moved = true;
  listeners.forEach((l) => l());
};
window.addEventListener("popstate", notify);

/** False until the first move inside the app. The first page does not take focus. */
export const hasNavigated = () => moved;

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => void listeners.delete(listener);
}

export function navigate(to: string, options: { replace?: boolean } = {}) {
  const before = location.pathname;
  history[options.replace ? "replaceState" : "pushState"](null, "", to);
  if (location.pathname !== before) window.scrollTo(0, 0);
  notify();
}

export const usePathname = () => useSyncExternalStore(subscribe, () => location.pathname);
export const useSearch = () => useSyncExternalStore(subscribe, () => location.search);

export function Link({ href, onClick, ...rest }: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string }) {
  const follow = (event: MouseEvent<HTMLAnchorElement>) => {
    onClick?.(event);
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    navigate(href);
  };
  return <a href={href} onClick={follow} {...rest} />;
}
