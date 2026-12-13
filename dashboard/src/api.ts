import { useCallback, useEffect, useState } from "react";

const part = encodeURIComponent;
export const api = {
  overview: () => "/api/engagements",
  engagement: (slug: string) => `/api/engagements/${part(slug)}`,
  report: (slug: string, target: string) => `/api/engagements/${part(slug)}/targets/${part(target)}/report`,
  evidence: (slug: string, target: string) => `/api/engagements/${part(slug)}/targets/${part(target)}/evidence`,
  history: (slug: string, target: string) => `/api/engagements/${part(slug)}/targets/${part(target)}/history`,
  run: (slug: string, target: string, run: string) => `${api.history(slug, target)}/${part(run)}`,
  compare: (slug: string, target: string, search: string) => `/api/engagements/${part(slug)}/targets/${part(target)}/compare${search}`,
  reportFiles: (slug: string, target: string) => `${api.report(slug, target)}/location`,
  mark: (finding: string) => `/api/findings/${part(finding)}/mark`,
  targets: (slug: string) => `${api.engagement(slug)}/targets`,
  archive: (slug: string) => `${api.targets(slug)}/archive`,
  repin: (slug: string) => `${api.targets(slug)}/repin`,
  scope: (slug: string) => `${api.engagement(slug)}/scope`,
  scopeRemove: (slug: string) => `${api.scope(slug)}/remove`,
  scopeCheck: (slug: string) => `${api.scope(slug)}/check`,
  tasks: (slug: string) => `/api/tasks?engagement=${part(slug)}`,
  policy: () => "/api/policy",
  startTask: () => "/api/tasks",
  task: (id: string) => `/api/tasks/${part(id)}`,
  events: (id: string, after: number | string) => `/api/tasks/${part(id)}/events?after=${part(after)}&limit=500`,
  console: (id: string, after: number) => `/api/tasks/${part(id)}/console?after=${after}&limit=500`,
  graph: (id: string) => `/api/tasks/${part(id)}/graph`,
  approvals: (id: string) => `/api/tasks/${part(id)}/approvals`,
  decisions: (id: string) => `/api/tasks/${part(id)}/decisions`,
  stop: (id: string) => `/api/tasks/${part(id)}/stop`,
  resume: (id: string) => `/api/tasks/${part(id)}/resume`,
  decide: (id: string) => `/api/tasks/${part(id)}/decide`,
};

export interface LoadError {
  notFound: boolean;
  message: string;
}

export async function getJson<T>(url: string, signal: AbortSignal): Promise<T> {
  const fail = (message: string, notFound = false): never => {
    throw { notFound, message } satisfies LoadError;
  };
  let response: Response;
  try {
    response = await fetch(url, { signal, cache: "no-store", headers: { Accept: "application/json" } });
  } catch {
    return fail("The dashboard server did not answer.");
  }
  let body: unknown;
  try {
    body = await response.json();
  } catch {
    body = undefined;
  }
  if (response.status === 404) return fail("Not found.", true);
  if (!response.ok) {
    const detail = (body as { message?: unknown } | undefined)?.message;
    return fail(`The server answered with status ${response.status}.${typeof detail === "string" ? ` ${detail}` : ""}`);
  }
  if (typeof body !== "object" || body === null || Array.isArray(body)) {
    return fail("The server's answer could not be read.");
  }
  return body as T;
}

export type Posted =
  | { kind: "accepted"; body: Record<string, unknown> }
  /** The server answered no. Nothing happened. */
  | { kind: "refused"; status: number; detail: string }
  /** No readable answer. It may or may not have happened. Never sent again by itself. */
  | { kind: "unknown" };

const POST_TIMEOUT_MS = 15_000;
export async function post(url: string, body: unknown): Promise<Posted> {
  try {
    const response = await fetch(url, {
      method: "POST", cache: "no-store", signal: AbortSignal.timeout(POST_TIMEOUT_MS),
      headers: { Accept: "application/json", "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
    if (response.status >= 500) return { kind: "unknown" };
    const answer: unknown = await response.json().catch(() => undefined);
    const fields = (typeof answer === "object" && answer !== null ? answer : undefined) as Record<string, unknown> | undefined;
    if (response.ok) return fields ? { kind: "accepted", body: fields } : { kind: "unknown" };
    const detail = [fields?.detail, fields?.message, fields?.error].find((d) => typeof d === "string" && d) as string | undefined;
    return { kind: "refused", status: response.status, detail: detail ?? `status ${response.status}` };
  } catch {
    return { kind: "unknown" };
  }
}

export interface Resource<T> {
  data?: T;
  /** When `data` was received. Nothing refreshes by itself. */
  at?: Date;
  error?: LoadError;
  loading: boolean;
  reload: () => void;
}

/** Loads once. Loads again only when the person asks; earlier data stays if that fails. */
export function useResource<T>(url: string): Resource<T> {
  const [state, setState] = useState<Omit<Resource<T>, "reload"> & { url: string }>({ url, loading: true });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const abort = new AbortController();
    setState((s) => (s.url === url ? { ...s, loading: true } : { url, loading: true }));
    getJson<T>(url, abort.signal).then(
      (data) => !abort.signal.aborted && setState({ url, data, at: new Date(), loading: false }),
      (error: LoadError) => !abort.signal.aborted && setState((s) => ({ ...s, error, loading: false })),
    );
    return () => abort.abort();
  }, [url, attempt]);

  const reload = useCallback(() => setAttempt((n) => n + 1), []);
  return { ...(state.url === url ? state : { loading: true }), reload };
}
