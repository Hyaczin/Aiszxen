// @vitest-environment jsdom
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { answer } from "../dev/sample-api.ts";
import { App } from "../src/app";

type Json = Record<string, any>;
type Handler = (path: string) => { status: number; body: unknown } | Promise<never>;

const TARGET = "/engagements/htb-labs/targets/10.10.11.42";
const PAGES = [TARGET, `${TARGET}/results`, `${TARGET}/evidence`];
const sampleReport = () => answer("/api/engagements/htb-labs/targets/10.10.11.42/report").body as Json;

let handler: Handler;
beforeEach(() => {
  handler = answer;
  vi.stubGlobal("scrollTo", vi.fn());
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    const { status, body } = await handler(url);
    return new Response(JSON.stringify(body), { status });
  }));
  vi.spyOn(console, "error").mockImplementation((...args) => {
    throw new Error(`console.error: ${args.join(" ")}`);
  });
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

async function open(path: string) {
  history.replaceState(null, "", path);
  const view = render(<App />);
  await waitFor(() => expect(document.querySelector("main")!.textContent).toMatch(/As of|could not|Could not|not in |not found/i));
  // The Evidence page makes a second request.
  await waitFor(() => expect(document.querySelector("main .loading")).toBeNull());
  return view;
}
const emptied = (value: any): any =>
  Array.isArray(value) ? [] : value && typeof value === "object" ? Object.fromEntries(Object.entries(value).map(([k, v]) => [k, emptied(v)])) : value;
const main = () => document.querySelector("main")!;
const withReport = (report: unknown, evidence?: unknown): Handler => (path) =>
  path.endsWith("/report") ? { status: 200, body: report }
    : path.endsWith("/evidence") && evidence !== undefined ? { status: 200, body: evidence } : answer(path);
const row = (name: string) => screen.getByRole("rowheader", { name: new RegExp(name) }).closest("tr")!;

/** Words that must never appear, on any page, with any data. */
function expectHonest() {
  const words = main().textContent!;
  expect(words).not.toMatch(/\b(safe|clean|all clear)\b/i);
  expect(words).not.toMatch(/undefined|NaN|\[object/);
  expect(screen.queryByRole("button", { name: /reveal|download|start|stop|approve|purge|generate/i })).toBeNull();
}

describe("Overview", () => {
  it("lists five severities, critical first, and says so when nothing ran", async () => {
    await open("/");
    const heads = screen.getAllByRole("columnheader").map((h) => h.textContent);
    expect(heads.slice(1, 6)).toEqual(["critical", "high", "medium", "low", "info"]);
    const acme = row("ACME");
    expect(acme.textContent).toContain("No runs yet");
    expect(acme.querySelectorAll(".count")).toHaveLength(0);
    expectHonest();
  });

  it("does not write zero without coverage data, and does when targets were checked", async () => {
    handler = () => ({ status: 200, body: { engagements: [{ slug: "a", name: "A", targets: 3, last_activity: "2026-12-11T20:14:03Z", open_findings_by_severity: { critical: 1, low: 0 } }] } });
    const { unmount } = await open("/");
    expect(within(row("^.*A")).getAllByText("not known").length).toBeGreaterThan(0);
    unmount();
    handler = answer;
    await open("/");
    expect(row("HTB labs").textContent).toContain("2 of 3 targets");
    expect(within(row("HTB labs")).queryByText("not known")).toBeNull();
    cleanup();
    handler = () => ({ status: 200, body: { engagements: [{ slug: "a", name: "A", targets: 3, checked_targets: 2, last_activity: "2026-12-11T20:14:03Z", open_findings_by_severity: { critical: 1, high: 0, medium: 0, low: 0, info: 0 } }] } });
    await open("/");
    expect(row("^.*A").textContent).toContain("2 of 3 targets");
    expect([...main().querySelectorAll(".count")].map((c) => c.textContent)).toEqual(["1", "0", "0", "0", "0"]);
  });

  it("has an empty state, an error state with retry, and tolerates an empty object", async () => {
    handler = () => ({ status: 200, body: {} });
    const { unmount } = await open("/");
    expect(main().textContent).toContain("No engagements found");
    unmount();
    handler = () => Promise.reject(new Error("offline"));
    await open("/");
    expect(screen.getByRole("alert").textContent).toContain("did not answer");
    handler = answer;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    await screen.findByText("HTB labs");
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("keeps earlier data when loading again fails", async () => {
    await open("/");
    handler = () => ({ status: 500, body: { error: "x" } });
    await userEvent.click(screen.getByRole("button", { name: "Load again" }));
    await screen.findByRole("alert");
    expect(screen.getByText("HTB labs")).toBeTruthy();
    expect(main().textContent).toContain("What you see below is from");
  });
});

describe("Engagement", () => {
  it("never calls an undecided target not yet checked", async () => {
    await open("/engagements/htb-labs");
    const undecided = row("dev.lab.htb");
    expect(within(undecided).getByText("Scope not decided")).toBeTruthy();
    expect(undecided.textContent).not.toMatch(/not yet checked/i);
    expect(within(row("10.10.11.58")).getByText("In scope, checked")).toBeTruthy();
    expect(main().textContent).toContain("2 of 11 checks still open");
    expectHonest();
  });

  it("shows a never-run engagement, and one that does not exist", async () => {
    const { unmount } = await open("/engagements/acme-webapp");
    expect(main().textContent).toContain("No runs yet. Nothing has been checked.");
    expect(main().textContent).toContain("No checks recorded.");
    expect(row("app.acme.example").textContent).not.toMatch(/not yet checked/i);
    expect(document.getElementById("totals")!.querySelector(".empty")!.textContent).toBe("No completed runs");
    expectHonest();
    unmount();
    await open("/engagements/nope");
    expect(screen.getByRole("alert").textContent).toContain("not in the connected data");
  });

  it("keeps results from out-of-scope targets out of the totals", async () => {
    handler = () => ({ status: 200, body: { slug: "x", targets: [
      { canonical: "a", scope: "in_scope", checked: true, open_findings_by_severity: { critical: 0, high: 1, medium: 0, low: 0, info: 0 } },
      { canonical: "b", scope: "out_of_scope", checked: true, open_findings_by_severity: { critical: 4, high: 0, medium: 0, low: 0, info: 0 } },
      { canonical: "c", scope: "somewhere" },
      { canonical: "d", scope: "in_scope" },
    ] } });
    await open("/engagements/x");
    const totals = document.getElementById("totals")!;
    expect(totals.querySelector(".count")!.textContent).toBe("0");
    expect(totals.textContent).toContain("4 results from targets now out of scope");
    expect(main().textContent).toContain("somewhere");
    expect(within(row("^.*d")).getByText("In scope. No coverage data.")).toBeTruthy();
    expectHonest();
  });

  it("tolerates every section missing", async () => {
    handler = () => ({ status: 200, body: {} });
    await open("/engagements/x");
    expect(main().textContent).toContain("Not supplied by the backend.");
    expectHonest();
  });
});

describe("Target", () => {
  it("puts scope first, exclusions before inclusions, and links no address from the data", async () => {
    await open(TARGET);
    expect(main().querySelector("section h2")!.textContent).toBe("Scope");
    const heads = [...document.getElementById("scope")!.querySelectorAll("h3")].map((h) => h.textContent);
    expect(heads).toEqual(["Excluded", "Included"]);
    for (const a of main().querySelectorAll("a")) expect(a.getAttribute("href")).toMatch(/^(\/|#)/);
    const port = () => within(document.getElementById("ports")!).getByText("udp/161").closest("tr")!.textContent;
    expect(port()).toMatch(/not yet checked/i);
    expect(main().querySelector("#web .mask")!.textContent).toBe("[REDACTED]");
    expectHonest();
    cleanup();

    const report = sampleReport();
    report.ports.entries.find((p: Json) => p.port === 161).scope = "undecided";
    handler = withReport(report);
    await open(TARGET);
    expect(port()).toContain("Scope not decided");
    expect(port()).not.toMatch(/not yet checked/i);
  });

  it("names the runs made under other scope rules, and only then says the rules changed", async () => {
    for (const runs of [[], ["R-1", "R-2"]]) {
      const report = sampleReport();
      report.scope.changed_since = runs;
      handler = withReport(report);
      const { unmount } = await open(TARGET);
      const scope = document.getElementById("scope")!.textContent!;
      if (runs.length) expect(scope).toContain("changed since these runs: R-1, R-2.");
      else expect(scope).not.toContain("changed since");
      unmount();
    }
  });

  it("describes screenshots without a way to open them, even when they are all the web data", async () => {
    const report = sampleReport();
    report.web = { screenshots: [{ description: "Login page" }, {}] };
    handler = withReport(report);
    await open(TARGET);
    const web = document.getElementById("web")!;
    expect(web.textContent).toContain("Login page");
    expect(web.textContent).toContain("No description recorded");
    expect(web.querySelectorAll("a, button, img")).toHaveLength(0);
  });

  it("says which target is unknown, and passes on why a sample is missing", async () => {
    const { unmount } = await open("/engagements/htb-labs/targets/10.0.0.0%2F24");
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("10.0.0.0/24");
    expect(screen.getByRole("alert").textContent).toContain("not in the engagement");
    unmount();
    await open("/engagements/htb-labs/targets/10.10.11.58");
    expect(screen.getByRole("alert").textContent).toContain("The sample files contain no report");
  });
});

describe("Results", () => {
  const titles = () => [...document.querySelectorAll("#open .finding h4")].map((h) => h.textContent);

  it("has a real matrix that adds up to the list and filters it through the URL", async () => {
    await open(`${TARGET}/results`);
    const table = screen.getByRole("table", { name: /Open results by severity and confidence/ });
    expect(within(table).getAllByRole("rowheader").map((h) => h.textContent)).toEqual(["critical", "high", "medium", "low", "info"]);
    expect(titles()).toHaveLength(3);
    expect(main().textContent).not.toContain("do not agree");

    await userEvent.click(within(table).getByRole("link", { name: "1: severity high, confidence high" }));
    expect(location.search).toBe("?severity=high&confidence=high");
    expect(titles()).toEqual(["Exposed .git repository"]);
    expect(main().textContent).toContain("Showing severity high, confidence high. 2 hidden by filters.");

    await userEvent.click(within(table).getByRole("link", { name: "0: severity critical, any confidence" }));
    expect(main().textContent).toContain("No results match.");
    await userEvent.click(screen.getByRole("link", { name: "Clear filters" }));
    expect(location.search).toBe("");
    expect(titles()).toHaveLength(3);
    expectHonest();
  });

  it("filters by the contract's classification literals, repeatable, and by text", async () => {
    await open(`${TARGET}/results?classification=confirmed_observation&classification=unverified_hypothesis`);
    expect(titles()).toHaveLength(2);
    await userEvent.type(screen.getByRole("searchbox", { name: "Find" }), "openssh");
    expect(titles()).toHaveLength(1);
    expect(location.search).toContain("q=openssh");
  });

  it("opens one result from a link, and shows its masked value", async () => {
    await open(`${TARGET}/results?finding=F-0001`);
    const button = screen.getByRole("button", { name: /Exposed .git/ });
    expect(button.getAttribute("aria-expanded")).toBe("true");
    expect(document.activeElement).toBe(button);
    expect(document.querySelector(".finding .mask")!.textContent).toBe("[REDACTED]");
    await userEvent.keyboard("{Enter}");
    expect(button.getAttribute("aria-expanded")).toBe("false");
  });

  it("keeps false positives and results not reproduced apart from the open ones", async () => {
    await open(`${TARGET}/results`);
    expect(document.getElementById("false-positives")!.textContent).toContain("Reflected XSS");
    expect(document.getElementById("not-reproduced")!.textContent).toContain("Anonymous FTP");
    expect(document.getElementById("open")!.textContent).not.toContain("Anonymous FTP");
  });

  it("states a disagreement between matrix and list, and shows unknown values as received", async () => {
    const report = sampleReport();
    report.findings.groups[0].entries[0].severity = "urgent";
    report.findings.groups[0].entries[0].confidence = "certain";
    report.scales.matrix[0].total = 7;
    handler = withReport(report);
    await open(`${TARGET}/results`);
    expect(main().textContent).toContain("do not agree");
    expect([...document.querySelectorAll(".severity-group h3")].map((h) => h.textContent)).toEqual(["medium 1", "info 1", "?urgent 1"]);
    expect(main().textContent).toContain("Confidence certain");
  });

  it("says not yet checked instead of a matrix of zeros", async () => {
    const report = sampleReport();
    report.target.checked = false;
    report.findings = { groups: [], false_positives: [], not_reproduced: [] };
    handler = withReport(report);
    await open(`${TARGET}/results`);
    expect(main().textContent).toContain("Not yet checked");
    expect(document.querySelector(".matrix")).toBeNull();
  });

  it.each(["undecided", "out_of_scope"])("never says not yet checked when the scope is %s", async (state) => {
    const report = emptied(sampleReport());
    report.scope.state = state;
    report.target.checked = false;
    handler = withReport(report);
    for (const page of PAGES) {
      const { unmount } = await open(page);
      expect(main().textContent).not.toMatch(/not yet checked/i);
      unmount();
    }
  });
});

describe("Evidence", () => {
  it("opens on the report's evidence, and counts raw files without a way to open them", async () => {
    await open(`${TARGET}/evidence`);
    await screen.findByText("gobuster content discovery");
    expect([...main().querySelectorAll("section h2")].map((h) => h.textContent)).toEqual(["From the report", "Raw files", "Open results and their raw files"]);
    const raw = document.getElementById("raw")!;
    expect(raw.textContent).toContain("12 raw files not shown.");
    expect(raw.querySelectorAll("a, button")).toHaveLength(0);
    expectHonest();
  });

  it("is never blank, even if the evidence list fails", async () => {
    handler = (path) => (path.endsWith("/evidence") ? { status: 500, body: {} } : answer(path));
    await open(`${TARGET}/evidence`);
    expect(main().textContent).toContain("Could not load the evidence list.");
    expect(main().textContent).toContain("Exposed .git repository");
  });
});

describe("any report", () => {
  it("never shows a raw file name, even if the backend sent one", async () => {
    const name = "hunter2-secret.txt";
    const report = sampleReport();
    for (const g of report.findings.groups) for (const f of g.entries) f.evidence = [{ run_id: "R", file_count: 1, files: [`raw/${name}`], path: name }];
    report.evidence.entries = [{ id: "ev", kind: "raw", path: name, description: name }];
    report.web.screenshots = [{ path: name }];
    const evidence = { from_report: [{ id: "ev_1", kind: "parsed", path: name }], raw_files: [{ id: "kind_raw", kind: "raw", count: 1, names: [name], path: name }] };
    handler = withReport(report, evidence);
    for (const page of PAGES) {
      const { unmount, container } = await open(page);
      for (const b of container.querySelectorAll<HTMLElement>("main button[aria-expanded=false]")) await userEvent.click(b);
      expect(container.innerHTML).not.toContain(name);
      unmount();
    }
  });

  const sections = Object.keys(sampleReport()).filter((k) => !k.startsWith("_"));
  const cases: [string, () => Json][] = [
    ["{}", () => ({})],
    ["every list emptied", () => emptied(sampleReport())],
    ["every section {}", () => Object.fromEntries(sections.map((k) => [k, {}]))],
    ["every section null", () => Object.fromEntries(sections.map((k) => [k, null]))],
    ...sections.map((k): [string, () => Json] => [`without ${k}`, () => {
      const r = sampleReport();
      delete r[k];
      return r;
    }]),
  ];
  it.each(cases)("renders every page: %s", async (_name, make) => {
    handler = withReport(make(), {});
    for (const page of PAGES) {
      const { unmount } = await open(page);
      expect(main().textContent).not.toContain("This page could not be shown");
      expect(main().querySelector("h1")!.textContent).not.toBe("");
      expectHonest();
      unmount();
    }
  });
});

describe("moving between pages", () => {
  it("moves focus to the title, sets the document title, and loads the report once", async () => {
    await open(TARGET);
    await userEvent.click(within(main()).getAllByRole("link", { name: "F-0001" })[0]!);
    expect(location.pathname + location.search).toBe(`${TARGET}/results?finding=F-0001`);
    const side = document.querySelector<HTMLElement>(".side")!;
    await userEvent.click(within(side).getByText("Evidence"));
    expect(document.activeElement).toBe(screen.getByRole("heading", { level: 1 }));
    expect(document.title).toBe("Evidence · Aiszxen");
    const reports = vi.mocked(fetch).mock.calls.filter(([u]) => String(u).endsWith("/report"));
    expect(reports).toHaveLength(1);
  });

  it("has a page for unknown addresses, also badly encoded ones", async () => {
    for (const path of ["/nope", "/engagements/%E0%A4%A", `${TARGET}/reveal`]) {
      history.replaceState(null, "", path);
      const { unmount } = render(<App />);
      expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Page not found");
      unmount();
    }
  });
});
