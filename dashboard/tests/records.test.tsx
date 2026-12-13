// @vitest-environment jsdom
// Classifying results, past runs, comparing runs and the place of the report files.
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { manageBackend } from "../dev/sample-manage.ts";
import { App } from "../src/app";
import { elapsed } from "../src/format";

type Json = Record<string, any>;
const T = "/engagements/htb-labs/targets/10.10.11.42";
let backend: ReturnType<typeof manageBackend>;
let posts: { path: string; body: Json }[];
let asked: string[];
let change: ((path: string, body: Json) => void) | undefined;
let onPost: (() => Response) | undefined;

beforeEach(() => {
  backend = manageBackend();
  posts = [];
  asked = [];
  change = onPost = undefined;
  vi.stubGlobal("scrollTo", vi.fn());
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    const body = init?.body ? JSON.parse(String(init.body)) : {};
    if (method === "POST") posts.push({ path: url, body });
    else asked.push(url);
    if (method === "POST" && onPost) return onPost();
    const reply = backend.answer(method, url.split("?")[0]!, body);
    const answer = structuredClone(reply.body) as Json;
    change?.(url, answer);
    return new Response(JSON.stringify(answer), { status: reply.status });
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

const user = userEvent.setup();
const main = () => document.querySelector("main")!;
async function open(path: string) {
  history.replaceState(null, "", path);
  render(<App />);
  await waitFor(() => expect(main().textContent).toMatch(/As of|not known|not in the engagement|Could not/));
  await waitFor(() => expect(document.querySelector("main .loading")).toBeNull());
}
const said = (words: RegExp) => waitFor(() => expect(screen.getAllByRole("status").map((s) => s.textContent).join("\n")).toMatch(words));

describe("classifying a result", () => {
  const form = (id: string) => within(screen.getByRole("form", { name: `Classify ${id}` }));
  const choose = async (id: string, value: string, note?: string) => {
    await user.selectOptions(form(id).getByLabelText(/Your classification/), value);
    if (note) await user.type(form(id).getByLabelText(/^Note/), note);
    await user.click(form(id).getByRole("button", { name: "Save classification" }));
  };
  const section = (id: string) => document.getElementById(id);

  it("chooses nothing for the person and sends nothing until they do", async () => {
    await open(`${T}/results?finding=F-0001`);
    await user.click(form("F-0001").getByRole("button", { name: "Save classification" }));
    await said(/Choose a classification first/);
    expect(posts).toHaveLength(0);
  });

  it("saves one result, stays with it, and shows what counts now", async () => {
    await open(`${T}/results?finding=F-0001`);
    await choose("F-0001", "potential_vulnerability", "Seen by hand");
    await said(/Saved as potential_vulnerability\. It counts as potential_vulnerability/);
    expect(posts).toEqual([{ path: "/api/findings/F-0001/mark", body: { classification: "potential_vulnerability", note: "Seen by hand" } }]);
    expect(await screen.findByText("Seen by hand")).toBeTruthy();
    expect(screen.getByText("Classified by an analyst as")).toBeTruthy();
  });

  it("follows a false positive to its list with the focus, and can undo it", async () => {
    await open(`${T}/results?finding=F-0001`);
    await choose("F-0001", "false_positive");
    await waitFor(() => expect(section("false-positives")?.textContent).toContain("F-0001"));
    expect(section("open")!.querySelector("[aria-label='Classify F-0001']")).toBeNull();
    expect(section("false-positives")!.textContent).toContain("Saved as false_positive");
    await waitFor(() => expect(document.activeElement?.className).toBe("said"));
    await choose("F-0001", "clear");
    await waitFor(() => expect(section("open")!.textContent).toContain("The analyst's classification was removed"));
    expect(posts.map((p) => p.body.classification)).toEqual(["false_positive", "clear"]);
    expect(section("false-positives")?.textContent ?? "").not.toContain("F-0001");
  });

  it("says so when a filter hides the result after the change", async () => {
    await open(`${T}/results`);
    const before = (backend.answer("GET", `/api${T}/report`).body as Json).findings.groups.flatMap((g: Json) => g.entries).find((f: Json) => f.id === "F-0001");
    cleanup();
    await open(`${T}/results?classification=${before.classification}&finding=F-0001`);
    const other = before.classification === "potential_vulnerability" ? "confirmed_observation" : "potential_vulnerability";
    await choose("F-0001", other);
    await waitFor(() => expect(main().textContent).toContain("A filter may hide it."));
    await said(new RegExp(`Saved as ${other}`));
  });

  it("shows a refusal and an unknown outcome, and never sends again", async () => {
    await open(`${T}/results?finding=F-0001`);
    onPost = () => new Response(JSON.stringify({ error: "not_found" }), { status: 404 });
    await choose("F-0001", "false_positive");
    await said(/Refused: the server does not know this result\.\s+The classification was not changed/);
    onPost = () => new Response("", { status: 500 });
    await user.click(form("F-0001").getByRole("button", { name: "Save classification" }));
    await said(/Not confirmed/);
    expect(posts).toHaveLength(2);
  });

  it("offers to remove a classification only where there is one", async () => {
    await open(`${T}/results?finding=F-0001`);
    expect(form("F-0001").queryByRole("option", { name: /Remove the analyst/ })).toBeNull();
  });
});

describe("past runs", () => {
  it("lists runs without inventing an end, a length or a number", async () => {
    await open(`${T}/runs`);
    const row = (id: string) => screen.getByRole("link", { name: id }).closest("tr")!.textContent!;
    expect(row("R-20261211-2")).toContain("23 min 52 s");
    expect(row("R-20261211-2")).toMatch(/COMPLETED 8.*FAILED 1/);
    expect(row("R-20261209-1")).toContain("Not supplied");
    expect(main().textContent).not.toMatch(/undefined|null|NaN/);
  });

  it("opens one run and shows its checks", async () => {
    await open(`${T}/runs`);
    await user.click(screen.getByRole("link", { name: "R-20261211-2" }));
    await screen.findByText("Checks in this run");
    expect(main().textContent).toContain("web.enum / tcp/80");
    expect(main().querySelector(".mask")).toBeTruthy();
    expect(screen.getByText("Not started")).toBeTruthy();
  });

  it("says when there are no runs, and when a run is not known", async () => {
    await open("/engagements/htb-labs/targets/dev.lab.htb/runs");
    expect(main().textContent).toContain("No runs yet.");
    cleanup();
    await open(`${T}/runs/nope`);
    expect(main().textContent).toContain("This run is not known for this target.");
  });

  it("does not send a comparison of a run with itself", async () => {
    await open(`${T}/runs`);
    await user.selectOptions(screen.getByLabelText("Earlier run"), "R-20261209-1");
    await user.selectOptions(screen.getByLabelText("Later run"), "R-20261209-1");
    await user.click(screen.getByRole("button", { name: "Compare" }));
    await said(/Choose two different runs/);
    await user.selectOptions(screen.getByLabelText("Later run"), "R-20261211-2");
    await user.click(screen.getByRole("button", { name: "Compare" }));
    expect(location.pathname + location.search).toBe(`${T}/compare?from=R-20261209-1&to=R-20261211-2`);
  });

  it("writes durations plainly", () => {
    expect([0, 9.44, 59.96, 60, 3600, 3723, 1432].map(elapsed)).toEqual(["0 s", "9.4 s", "1 min", "1 min", "1 h", "1 h 2 min 3 s", "23 min 52 s"]);
  });
});

describe("comparing runs", () => {
  const part = (id: string) => document.getElementById(id)!.textContent!;

  it("shows what differs, between which runs, and gives the reason where nothing was compared", async () => {
    await open(`${T}/compare`);
    expect(asked.at(-1)).toBe(`/api${T}/compare`);
    expect(part("summary")).toContain("1 newly open port(s)");
    expect(part("ports")).toContain("Open in the later run only 1tcp/443, open");
    expect(part("ports")).toContain("Open in the earlier run only 1tcp/80");
    expect(part("ports")).not.toContain("State changed");
    expect(within(document.getElementById("ports")!).getByRole("link", { name: "2026-12-05_090000" }).getAttribute("href")).toBe(`${T}/runs/2026-12-05_090000`);
    expect(part("services")).toContain("tcp/443: https, nginx 1.25.3");
    expect(part("services")).toContain("version: 8.2p1 to 9.0p1");
    expect(part("web")).toContain("title: Home to Welcome");
    expect(part("web")).toContain("Apache: 2.4.41 to 2.4.52");
    expect(part("web")).toContain("http://198.51.100.37:80/login");
    expect(document.querySelector("#web a[href*='198.51']")).toBeNull();
    expect(part("findings")).toContain("severity: medium to high");
    expect(within(document.getElementById("findings")!).getByRole("link", { name: "F-0003" }).getAttribute("href")).toBe(`${T}/results?finding=F-0003`);
    expect(main().textContent).not.toMatch(/undefined|null|\[object/);
  });

  it("gives only the reason for a part that was not compared", async () => {
    change = (path, body) => path.includes("/compare") && (body.categories.services = { compared: false, reason: "only 0 run(s) with service identification" });
    await open(`${T}/compare`);
    expect(part("services")).toContain("Not compared: only 0 run(s) with service identification");
    expect(part("services")).not.toContain("No difference");
  });

  it("tells a list that could not be compared from one without differences", async () => {
    change = (path, body) => {
      if (!path.includes("/compare")) return;
      const { from, to } = body.categories.web;
      body.categories.web = { compared: true, from, to, endpoints_new: [], endpoints_removed: [], endpoints_changed: [], notes: ["content discovery did not complete in both runs"] };
    };
    await open(`${T}/compare`);
    expect(part("web")).toContain("No difference found in what was compared.");
    expect(part("web")).toMatch(/Not compared: technologies in the later run only.*paths in the earlier run only\./);
    expect(part("web")).toContain("content discovery did not complete in both runs");
  });

  it("passes on the two chosen runs", async () => {
    await open(`${T}/compare?from=a&to=b`);
    expect(asked.at(-1)).toBe(`/api${T}/compare?from=a&to=b`);
  });

  it("never says that nothing changed when nothing was compared", async () => {
    await open("/engagements/htb-labs/targets/dev.lab.htb/compare");
    expect(part("summary")).toContain("Nothing could be compared.");
    expect(main().textContent).not.toMatch(/No difference/);
  });

  it("limits \"no difference\" to what was compared, and shows the warnings about coverage", async () => {
    change = (path, body) => {
      if (!path.includes("/compare")) return;
      Object.assign(body.categories.ports, { opened: [], closed: [], notes: ["udp was scanned in only one run"] });
      Object.assign(body.summary, { lines: [], no_changes: true });
    };
    await open(`${T}/compare`);
    expect(part("summary")).toContain("No difference found in what was compared: ports, services, web, findings.");
    expect(part("ports")).toContain("No difference found between these two runs.");
    expect(part("ports")).toContain("udp was scanned in only one run");
    expect(main().textContent).not.toMatch(/\b(safe|clean|all clear)\b/i);
  });

  it("does not call a missing list empty, and never shows a field the contract does not name", async () => {
    change = (path, body) => {
      if (!path.includes("/compare")) return;
      delete body.categories.ports.state_changed;
      Object.assign(body.categories.ports, { opened: [{ protocol: "tcp", port: 1, state: "open", file: "secret-name.txt" }], closed: [] });
      body.categories.findings.changed[0].changes.evidence = { before: "secret-name.txt", after: "x" };
      body.categories.findings.new[0].files = ["secret-name.txt"];
    };
    await open(`${T}/compare`);
    expect(part("ports")).toContain("Not compared: state changed.");
    expect(main().textContent).not.toContain("secret-name");
  });

  it("names an unknown run", async () => {
    const get = backend.answer;
    backend.answer = (method, path, body) => (path.endsWith("/compare") ? { status: 404, body: { error: "not_found" } } : get(method, path, body));
    await open(`${T}/compare?from=x&to=y`);
    expect(main().textContent).toContain("This target or one of these runs is not known.");
  });
});

describe("report files", () => {
  const files = () => document.getElementById("files")!;

  it("shows the place, the files and the command as received, and offers no way to make or fetch them", async () => {
    await open(T);
    await waitFor(() => expect(files().textContent).toContain("/home/operator/aiszxen/engagements/htb-labs/targets/10.10.11.42/consolidated"));
    expect(files().textContent).toContain("report.html");
    expect(files().textContent).toContain("python3 pentest.py -e htb-labs report 10.10.11.42");
    expect(files().querySelector("a, button")).toBeNull();
  });

  it("tells a missing folder, an empty one and a switched-off one apart", async () => {
    change = (path, body) => path.endsWith("/location") && Object.assign(body, { exists: false, files: [] });
    await open(T);
    await waitFor(() => expect(files().textContent).toContain("This folder does not exist yet."));
    cleanup();
    change = (path, body) => path.endsWith("/location") && Object.assign(body, { files: [], consolidated_enabled: false });
    await open(T);
    await waitFor(() => expect(files().textContent).toContain("No report files yet."));
    expect(files().textContent).toContain("turned off in the server's settings");
  });

  it("keeps the rest of the page when the place cannot be loaded", async () => {
    change = (path) => {
      if (path.endsWith("/location")) throw new TypeError("down");
    };
    await open(T);
    await waitFor(() => expect(files().textContent).toContain("Could not load the place of the report files."));
    expect(document.getElementById("ports")!.querySelector("table")).toBeTruthy();
  });
});
