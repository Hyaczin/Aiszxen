import { Component, useEffect, useRef, useState, type ReactNode } from "react";
import type { Resource } from "../api";
import { time } from "../format";
import { hasNavigated, Link, usePathname } from "../router";
import { loadingDelayMs } from "../styles/tokens";
import { Text } from "./marks";

/** The page title. After a navigation, focus moves here, so a keyboard or screen reader starts at the top. */
export function PageHead({ title, mono, trail, children }: { title: string; mono?: boolean; trail?: { href: string; label: string }[]; children?: ReactNode }) {
  const ref = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (hasNavigated()) ref.current?.focus({ preventScroll: true });
  }, []);
  useEffect(() => {
    document.title = `${title} · Aiszxen`;
  }, [title]);
  return (
    <div className="page-head">
      {trail && (
        <nav aria-label="Breadcrumb" className="trail">
          {trail.map((t) => <span key={t.href}><Link href={t.href}>{t.label}</Link> / </span>)}
        </nav>
      )}
      <h1 ref={ref} tabIndex={-1}><Text value={title} mono={mono} /></h1>
      {children}
    </div>
  );
}

/** "As of ‹time›." Nothing refreshes by itself. */
export function AsOf({ resource }: { resource: Resource<unknown> }) {
  if (!resource.at) return null;
  return (
    <p className="as-of">
      <span role="status">As of <time dateTime={resource.at.toISOString()}>{time(resource.at)}</time>.</span>{" "}
      <button type="button" className="plain" onClick={resource.reload} aria-disabled={resource.loading}>Load again</button>
    </p>
  );
}

export function Loading({ what }: { what: string }) {
  const [late, setLate] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setLate(true), loadingDelayMs);
    return () => clearTimeout(timer);
  }, []);
  return <p role="status" className="loading">{late ? `Loading ${what}.` : ""}</p>;
}

/** Loading, error, not found, or the content. Earlier data stays on the page when loading again fails. */
export function Loaded<T>({ resource, what, notFound, children }: { resource: Resource<T>; what: string; notFound: string; children: (data: T) => ReactNode }) {
  const { data, error, loading, at, reload } = resource;
  return (
    <>
      {error && (
        <div role="alert" className="alert">
          <p><strong>{error.notFound ? notFound : `Could not load ${what}.`}</strong> {!error.notFound && error.message}</p>
          {data && at && <p>What you see below is from {time(at)}.</p>}
          <button type="button" onClick={reload}>Try again</button>
        </div>
      )}
      {!data && loading && <Loading what={what} />}
      {data && children(data)}
    </>
  );
}

/** One section of a page. A section the backend did not send is not the same as an empty one. */
export function Section({ id, title, supplied = true, empty, children }: { id?: string; title: string; supplied?: boolean; empty?: ReactNode; children?: ReactNode }) {
  return (
    <section aria-labelledby={id ? `${id}-title` : undefined} id={id} className="section">
      <h2 id={id ? `${id}-title` : undefined}>{title}</h2>
      {!supplied ? <p className="empty">Not supplied by the backend.</p> : empty ? <p className="empty">{empty}</p> : children}
    </section>
  );
}

export function Facts({ items }: { items: [label: string, value: ReactNode][] }) {
  return (
    <dl className="facts">
      {items.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value || "Not supplied"}</dd></div>)}
    </dl>
  );
}

type BoundaryState = { failed: boolean; path: string };
/** Keeps the shell when a page fails. Moving to another page clears the failure without remounting. */
class Boundary extends Component<{ path: string; children: ReactNode }, BoundaryState> {
  state: BoundaryState = { failed: false, path: this.props.path };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  static getDerivedStateFromProps(props: { path: string }, state: BoundaryState) {
    return props.path === state.path ? null : { failed: false, path: props.path };
  }
  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div role="alert" className="alert">
        <p><strong>This page could not be shown.</strong> The data may have a form this interface does not know.</p>
        <button type="button" onClick={() => location.reload()}>Load the page again</button>
      </div>
    );
  }
}
export function PageBoundary({ children }: { children: ReactNode }) {
  return <Boundary path={usePathname()}>{children}</Boundary>;
}
