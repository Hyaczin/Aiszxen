import { useRef, useState, type ReactNode } from "react";
import { fadeIn } from "../motion";
import { Link, paths, type Route } from "../router";
import { Literal, ScopeState, Severity } from "./marks";

function NavLinks({ route, onFollow }: { route: Route; onFollow?: () => void }) {
  const item = (href: string, label: string, page: Route["page"]) => (
    <li><Link href={href} aria-current={route.page === page ? "page" : undefined} onClick={onFollow}>{label}</Link></li>
  );
  return (
    <>
      <ul>{item(paths.overview(), "Overview", "overview")}</ul>
      {"slug" in route && (
        <>
          <p className="nav-group"><Literal value={route.slug} /></p>
          <ul>{item(paths.engagement(route.slug), "Engagement", "engagement")}{item(paths.jobs(route.slug), "Jobs", "jobs")}</ul>
        </>
      )}
      {"target" in route && (
        <>
          <p className="nav-group"><Literal value={route.target} /></p>
          <ul>
            {item(paths.target(route.slug, route.target), "Target", "target")}
            {item(paths.results(route.slug, route.target), "Results", "results")}
            {item(paths.evidence(route.slug, route.target), "Evidence", "evidence")}
            {item(paths.runs(route.slug, route.target), "Runs", "runs")}
            {item(paths.compare(route.slug, route.target), "Compare", "compare")}
          </ul>
        </>
      )}
    </>
  );
}

function ThemeButton() {
  const [light, setLight] = useState(document.documentElement.dataset.theme === "light");
  const toggle = () => {
    const next = light ? "dark" : "light";
    document.documentElement.dataset.theme = next;
    try {
      localStorage.setItem("aiszxen-theme", next);
    } catch {
      /* Storage is blocked: the choice lasts until reload. */
    }
    setLight(!light);
  };
  return <button type="button" onClick={toggle}>{light ? "Dark" : "Light"}<span className="max-sm:hidden"> theme</span></button>;
}

function Help() {
  const dialog = useRef<HTMLDialogElement>(null);
  const title = useRef<HTMLHeadingElement>(null);
  const open = () => {
    dialog.current?.showModal();
    // Start at the top. By itself the dialog focuses Close, which scrolls a small screen to the end.
    title.current?.focus();
    fadeIn(dialog.current);
  };
  return (
    <>
      <button type="button" aria-haspopup="dialog" onClick={open}>Help</button>
      <dialog ref={dialog} aria-labelledby="help-title" className="help">
        <h2 id="help-title" ref={title} tabIndex={-1}>What the words mean</h2>
        <h3>Scope</h3>
        <ul>
          <li><ScopeState scope="in_scope" checked /> At least one run has completed against the target, or a service was identified on the port. It does not mean that every check ran.</li>
          <li><ScopeState scope="in_scope" checked={false} /> Nothing has completed for it yet.</li>
          <li><ScopeState scope="out_of_scope" checked={undefined} /> Not part of the authorised scope. Exclusions always win.</li>
          <li><ScopeState scope="undecided" checked={undefined} /> The engine has no scope decision for it.</li>
        </ul>
        <h3>Severity and confidence</h3>
        <p>Severity is the impact if the issue is real. Confidence is how strongly the evidence supports it. Highest severity first:</p>
        <ul className="inline-list">
          {["critical", "high", "medium", "low", "info"].map((s) => <li key={s}><Severity value={s} /></li>)}
        </ul>
        <h3>Masked and raw</h3>
        <p>Text from the report was masked by the redactor, which puts <span className="mask">[REDACTED]</span> where it replaced a value. That does not promise that nothing sensitive is left. Raw files were not masked, so they are counted and not shown.</p>
        <h3>Live and not live</h3>
        <p>Only the page of a single job updates by itself, every two seconds. All other pages show the state at the time after “As of”. They change only when you choose “Load again”.</p>
        <form method="dialog"><button>Close</button></form>
      </dialog>
    </>
  );
}

export function Shell({ route, children }: { route: Route; children: ReactNode }) {
  const menu = useRef<HTMLElement>(null);
  return (
    <>
      <a className="skip" href="#record">Go to record</a>
      <header className="header">
        <button type="button" className="md:hidden" popoverTarget="menu">Menu</button>
        <Link href={paths.overview()} className="brand">Aiszxen</Link>
        <span className="read-only">{"target" in route && route.page !== "results" && "Read only"}</span>
        <ThemeButton />
        <Help />
      </header>
      {__SAMPLE_DATA__ && (
        <p className="sample" role="note"><strong>Sample data.</strong> Invented lab values from contract/sample. Nothing here comes from a real engagement.</p>
      )}
      <nav ref={menu} id="menu" popover="auto" aria-label="Pages" className="menu"
        onToggle={(e) => e.newState === "open" && fadeIn(menu.current)}>
        <NavLinks route={route} onFollow={() => menu.current?.hidePopover?.()} />
      </nav>
      <div className="frame">
        <nav aria-label="Pages" className="side max-md:hidden"><NavLinks route={route} /></nav>
        <main id="record" tabIndex={-1} className={route.page === "job" ? "wide" : undefined}>{children}</main>
      </div>
    </>
  );
}
