// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { liveBackend } from "../dev/sample-live.ts";
import { manageBackend } from "../dev/sample-manage.ts";
import { App } from "../src/app";
import { isAddress } from "../src/manage/targets";

type Json = Record<string, any>;
let backend: ReturnType<typeof manageBackend>;
let live: ReturnType<typeof liveBackend>;
let posts: { path: string; body: Json }[];
/** Replaces the answer to a POST. */
let onPost: ((path: string) => Response | undefined) | undefined;
let consoleDown: boolean;
let asked: string[];

beforeAll(() => Promise.all([import("../src/pages/job"), import("../src/live/graph")]));
beforeEach(() => {
  backend = manageBackend();
  live = liveBackend();
  posts = [];
  asked = [];
  onPost = undefined;
  consoleDown = false;
  vi.stubGlobal("scrollTo", vi.fn());
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
  // jsdom has no modal dialogs. Focus and the modal state are checked in a real browser.
  HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  HTMLDialogElement.prototype.close = function () { this.open = false; this.dispatchEvent(new Event("close")); };
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    const body = init?.body ? JSON.parse(String(init.body)) : {};
    if (method === "POST") {
      posts.push({ path: url, body });
      const instead = onPost?.(url);
      if (instead) return instead;
    }
    if (url.includes("/console")) {
      asked.push(url);
      if (consoleDown) throw new TypeError("down");
    }
    const { status, body: answer } = url.startsWith("/api/tasks") || url === "/api/policy" ? live.answer(method, url, body) : backend.answer(method, url, body);
    return new Response(JSON.stringify(answer), { status });
  }));
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const user = userEvent.setup();
const button = (name: RegExp | string) => screen.getByRole("button", { name });
const form = (name: string) => within(screen.getByRole("form", { name }));
const field = (name: string, label: RegExp | string) => form(name).getByLabelText(label);
async function open(path = "/engagements/htb-labs") {
  history.replaceState(null, "", path);
  render(<App />);
  await waitFor(() => expect(document.querySelector("main")!.textContent).toMatch(/As of/));
  await waitFor(() => expect(document.querySelector("main .loading")).toBeNull());
}
const said = (words: RegExp) => waitFor(() => expect(screen.getAllByRole("status").map((s) => s.textContent).join("\n")).toMatch(words));
const main = () => document.querySelector("main")!.textContent!;

describe("engagements", () => {
  it("creates one with only the filled fields and opens it", async () => {
    await open("/");
    await user.click(button("New engagement"));
    await user.type(field("New engagement", /Short name/), " lab-2 ");
    await user.type(field("New engagement", /Authorisation reference/), "T-1");
    await user.click(button("Create engagement"));
    await waitFor(() => expect(location.pathname).toBe("/engagements/lab-2"));
    expect(posts).toEqual([{ path: "/api/engagements", body: { slug: "lab-2", authorisation_ref: "T-1" } }]);
  });

  it("shows a refusal in the server's words, keeps the fields, and sends nothing again", async () => {
    await open("/");
    await user.click(button("New engagement"));
    await user.click(button("Create engagement"));
    await said(/Write a short name first/);
    expect(posts).toHaveLength(0);
    await user.type(field("New engagement", /Short name/), "htb-labs");
    await user.click(button("Create engagement"));
    await said(/Refused: engagement 'htb-labs' already exists\s+No engagement was created/);
    expect(posts).toHaveLength(1);
    expect(location.pathname).toBe("/");
    expect(field("New engagement", /Short name/)).toHaveProperty("value", "htb-labs");
  });

  it("never says that a reference authorises anything", async () => {
    await open("/");
    await user.click(button("New engagement"));
    expect(main()).toContain("The engine's own checks decide if a job may start.");
    expect(main()).not.toMatch(/\b(authorises|authorizes|permits|safe|clean)\b/i);
  });

  it("edits from the stored values: sends only what changed, and names an emptied field in clear", async () => {
    Object.assign(backend.all.get("htb-labs")!.info, { authorisation_ref: "LOA-1", valid_until: "2026-12-31T23:59:59Z", max_safety: "active_noisy" });
    await open();
    await user.click(button("Edit engagement"));
    expect(field("Edit engagement", /Authorisation reference/)).toHaveProperty("value", "LOA-1");
    await user.click(button("Save changes"));
    await said(/Nothing to save/);
    await user.clear(field("Edit engagement", "Name"));
    await user.click(button("Save changes"));
    await said(/The name cannot be empty/);
    expect(posts).toHaveLength(0);
    await user.type(field("Edit engagement", "Name"), "Lab");
    await user.clear(field("Edit engagement", /Valid until/));
    await user.selectOptions(field("Edit engagement", /Highest level/), "active_safe");
    await user.click(button("Save changes"));
    await said(/Saved\. Validity: active/);
    expect(posts).toEqual([{ path: "/api/engagements/htb-labs", body: { name: "Lab", max_safety: "active_safe", clear: ["valid_until"] } }]);
    expect(await screen.findByRole("heading", { level: 1, name: "Lab" })).toBeTruthy();
    expect(field("Edit engagement", /Authorisation reference/)).toHaveProperty("value", "LOA-1");
  });

  it("never saves the mask over the real value", async () => {
    backend.all.get("htb-labs")!.info.description = "Key [REDACTED] from the client";
    await open();
    await user.click(button("Edit engagement"));
    await user.type(field("Edit engagement", "Description"), ", new");
    await user.click(button("Save changes"));
    await said(/Part of the description is masked/);
    expect(posts).toHaveLength(0);
    // Changing something else leaves the masked value alone.
    await user.type(field("Edit engagement", /Authorisation reference/), "T-1");
    await user.clear(field("Edit engagement", "Description"));
    await user.type(field("Edit engagement", "Description"), "Key [[REDACTED] from the client");
    await user.click(button("Save changes"));
    await said(/Saved/);
    expect(posts[0]!.body).toEqual({ authorisation_ref: "T-1" });
  });
});

describe("targets", () => {
  const add = async (target: string) => {
    await user.click(button("Add target"));
    await user.type(field("Add target", /^Target/), target);
    await user.click(form("Add target").getByRole("button", { name: "Add target" }));
  };

  it("does not retry an out-of-scope target, and offers the rule as a separate choice", async () => {
    await open();
    await add("203.0.113.5");
    await said(/Refused: 203\.0\.113\.5 is out of scope[^]*The target was not added/);
    const choice = await screen.findByRole("button", { name: "Add this target to the scope" });
    expect(posts.map((p) => p.path.split("/").at(-1))).toEqual(["targets", "check"]);
    expect(posts[0]!.body).toEqual({ target: "203.0.113.5" });
    await user.click(choice);
    await said(/Added 203\.0\.113\.5\. It is in scope/);
    expect(posts[2]!.body).toEqual({ target: "203.0.113.5", add_to_scope: true });
    expect(posts).toHaveLength(3);
    expect(await screen.findByRole("link", { name: "203.0.113.5" })).toBeTruthy();
    expect(await screen.findByRole("button", { name: "Remove the rule that includes 203.0.113.5" })).toBeTruthy();
  });

  it("takes the offer away when the target changes", async () => {
    await open();
    await add("203.0.113.5");
    await screen.findByRole("button", { name: "Add this target to the scope" });
    await user.type(field("Add target", /^Target/), "0");
    expect(screen.queryByRole("button", { name: "Add this target to the scope" })).toBeNull();
  });

  it("does not offer the scope when that is not the reason", async () => {
    await open();
    onPost = (path) => path.endsWith("/targets") ? new Response(JSON.stringify({ error: "conflict", detail: "engagement is archived" }), { status: 409 })
      : new Response(JSON.stringify({ in_scope: true, reasons: [] }));
    await add("10.10.11.42");
    await said(/Refused: engagement is archived/);
    await waitFor(() => expect(posts).toHaveLength(2));
    expect(screen.queryByRole("button", { name: "Add this target to the scope" })).toBeNull();
  });

  it("says that it does not know after a lost answer, and sends once", async () => {
    await open();
    onPost = () => new Response(JSON.stringify({ error: "internal_error" }), { status: 500 });
    await add("10.10.11.42");
    await said(/Not confirmed\. We do not know if the change was made/);
    expect(posts).toHaveLength(1);
  });

  it("archives only after the question, and has no purge", async () => {
    await open();
    await user.click(button("Archive 10.10.11.58"));
    expect(posts).toHaveLength(0);
    await user.click(button("Go back"));
    expect(screen.queryByRole("dialog")).toBeNull();
    await user.click(button("Archive 10.10.11.58"));
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Archive" }));
    await said(/Archived: 10\.10\.11\.58\. Add it again to bring it back/);
    expect(posts).toEqual([{ path: "/api/engagements/htb-labs/targets/archive", body: { target: "10.10.11.58" } }]);
    await waitFor(() => expect(screen.queryByRole("link", { name: "10.10.11.58" })).toBeNull());
    expect(screen.queryByRole("button", { name: /purge|delete/i })).toBeNull();
  });

  it("never sends a range or a name as a new address", async () => {
    for (const bad of ["198.51.100.0/24", "other.example", "1.2.3", "1.2.3.256", "01.2.3.4", "::1/64", "::zz", "fe80::1%eth0", "a:b", ""]) expect(isAddress(bad), bad).toBe(false);
    for (const good of ["192.0.2.9", "2001:db8::1", "::1"]) expect(isAddress(good), good).toBe(true);
    await open();
    await user.click(button("Re-pin 10.10.11.42"));
    const dialog = within(screen.getByRole("dialog"));
    await user.type(dialog.getByLabelText(/New IP address/), "198.51.100.0/24");
    await user.click(dialog.getByRole("button", { name: "Re-pin" }));
    expect(dialog.getByRole("alert").textContent).toBe("This is not a single IP address. Nothing was sent.");
    expect(posts).toHaveLength(0);
    await user.clear(dialog.getByLabelText(/New IP address/));
    await user.type(dialog.getByLabelText(/New IP address/), "192.0.2.9");
    await user.click(dialog.getByRole("button", { name: "Re-pin" }));
    await said(/10\.10\.11\.42 now points to 192\.0\.2\.9, and a rule includes that address/);
    expect(posts).toEqual([{ path: "/api/engagements/htb-labs/targets/repin", body: { target: "10.10.11.42", ip: "192.0.2.9" } }]);
  });
});

describe("scope", () => {
  const rules = () => document.querySelector("#rules")!;

  it("shows exclusions first and asks before it removes a rule", async () => {
    backend.all.get("htb-labs")!.rules = [{ action: "include", value: "10.10.11.0/24", note: null }, { action: "exclude", value: "10.10.11.1", note: "Gateway" }];
    await open();
    await screen.findByText("Gateway");
    expect([...rules().querySelectorAll("h3")].map((h) => h.textContent)).toEqual(["Excluded", "Included"]);
    await user.click(button("Remove the rule that excludes 10.10.11.1"));
    expect(screen.getByRole("dialog").textContent).toContain("can then be in scope");
    expect(posts).toHaveLength(0);
    await user.click(button("Remove rule"));
    await said(/Removed: the rule that excludes 10\.10\.11\.1/);
    expect(posts).toEqual([{ path: "/api/engagements/htb-labs/scope/remove", body: { value: "10.10.11.1", exclude: true } }]);
    expect(await screen.findByText("No rule excludes anything.")).toBeTruthy();
  });

  it("chooses neither include nor exclude for the person", async () => {
    await open();
    await user.click(button("Add scope rule"));
    await user.type(field("Add scope rule", /^Address/), "10.10.11.1");
    await user.click(button("Add rule"));
    await said(/Choose if the rule includes or excludes/);
    expect(posts).toHaveLength(0);
    await user.click(field("Add scope rule", /^Exclude/));
    await user.click(button("Add rule"));
    await said(/Stored: the rule that excludes 10\.10\.11\.1/);
    expect(posts[0]!.body).toEqual({ value: "10.10.11.1", exclude: true });
  });

  it("previews without changing anything, and drops the answer when the value changes", async () => {
    await open();
    const before = JSON.stringify(backend.all.get("htb-labs"));
    await user.click(button("Check scope"));
    await user.type(field("Check scope", /^Address/), "203.0.113.5");
    await user.click(button("Check"));
    await said(/203\.0\.113\.5: not in scope, by the rules stored now/);
    expect(await screen.findByText("not covered by any include rule")).toBeTruthy();
    expect(main()).toContain("it is not a permission to act");
    expect(JSON.stringify(backend.all.get("htb-labs"))).toBe(before);
    await user.type(field("Check scope", /^Address/), "6");
    expect(screen.queryByText("not covered by any include rule")).toBeNull();
  });

  it("shows and edits the rules of an engagement without targets", async () => {
    backend.answer("POST", "/api/engagements", { slug: "new" });
    await open("/engagements/new");
    expect(rules().textContent).toContain("No rule includes anything, so nothing is in scope.");
    await user.click(button("Add scope rule"));
    await user.type(field("Add scope rule", /^Address/), "192.0.2.0/24");
    await user.click(field("Add scope rule", /^Include/));
    await user.click(button("Add rule"));
    expect(await screen.findByRole("button", { name: "Remove the rule that includes 192.0.2.0/24" })).toBeTruthy();
  });

  it("does not call missing rules empty", async () => {
    const get = backend.answer;
    backend.answer = (method, path, body) => {
      const reply = get(method, path, body);
      if (path === "/api/engagements/htb-labs") delete (reply.body as Json).scope;
      return reply;
    };
    await open();
    expect(rules().textContent).toContain("Not supplied by the backend.");
    expect(rules().textContent).not.toContain("No rule");
  });
});

describe("the console", () => {
  const task = () => live.tasks.get("task-1")!;
  const pass = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));
  const pane = () => document.querySelector<HTMLElement>(".console")!;
  const lines = () => [...pane().querySelectorAll("li")];
  async function openConsole(id = "task-1") {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    history.replaceState(null, "", `/engagements/htb-labs/jobs/${id}`);
    render(<App />);
    await act(() => vi.dynamicImportSettled());
    for (let i = 0; i < 100 && !document.querySelector(".log"); i++) await pass(50);
    act(() => button("Console").focus());
    await act(async () => void fireEvent.click(button("Console")));
    await pass(100);
  }

  it("shows the four kinds of line, keeps the command sign and has nowhere to type", async () => {
    await openConsole();
    const of = (kind: string) => pane().querySelector(`.out-${kind}`)!.textContent;
    expect(of("system")).toContain("Job started in mode assisted.");
    expect(of("log")).toContain("Read page 1 of 30.");
    expect(of("cmd")).toContain("$ invented-tool");
    expect(of("result")).toContain("-> ok exit 0 1.2s");
    expect(pane().querySelector("input, textarea, select, [contenteditable]")).toBeNull();
    expect(pane().querySelectorAll(".mask").length).toBeGreaterThan(0);
    expect(document.activeElement).toBe(button("Console"));
  });

  it("adds new lines once, and keeps both lines of one event", async () => {
    await openConsole();
    const before = lines().length;
    live.say(task(), "intent.completed", "Done.", "in-0001");
    await pass(2100);
    await pass(2100);
    expect(lines().slice(before).map((l) => l.textContent!.replace(/^\S+ /, "")[0])).toEqual(["$", "-"]);
    expect(asked.at(-1)).toContain(`after=${task().events.at(-1).id}`);
  });

  it("holds its place when scrolled up, and follows again at the end", async () => {
    await openConsole();
    const body = pane().querySelector<HTMLElement>(".pane-body")!;
    Object.defineProperties(body, { scrollHeight: { value: 1000, configurable: true }, clientHeight: { value: 200, configurable: true } });
    const before = lines().length;
    act(() => { body.scrollTop = 100; fireEvent.scroll(body); });
    live.say(task(), "intent.attempt", "Later.");
    await pass(2100);
    expect(lines()).toHaveLength(before);
    expect(body.scrollTop).toBe(100);
    expect(pane().textContent).toContain("Paused. 1 new line.");
    act(() => { body.scrollTop = 800; fireEvent.scroll(body); });
    expect(lines()).toHaveLength(before + 1);
    expect(body.scrollTop).toBe(1000);
    act(() => { body.scrollTop = 100; fireEvent.scroll(body); });
    fireEvent.click(within(pane()).getByRole("button", { name: "Go to latest" }));
    expect(pane().textContent).not.toContain("Paused");
  });

  it("reads on when a page brings no lines, and stops asking once the job has ended", async () => {
    const t = live.tasks.get("task-0")!;
    for (let i = 0; i < 1200; i++) live.say(t, "intent.proposed", "quiet");
    live.say(t, "task.ended", "The end.");
    await openConsole("task-0");
    await pass(2100);
    expect(pane().textContent).toContain("The end.");
    const n = asked.length;
    await pass(10_000);
    expect(asked).toHaveLength(n);
  });

  it("fails alone: Stop and the approvals keep working, and it recovers", async () => {
    consoleDown = true;
    await openConsole();
    await pass(6000);
    expect(pane().textContent).toContain("Could not be updated. Trying again.");
    expect(button("Stop job").getAttribute("aria-disabled")).not.toBe("true");
    expect(document.querySelectorAll(".queue li").length).toBeGreaterThan(0);
    expect(main()).not.toContain("Not connected");
    consoleDown = false;
    await pass(2100);
    expect(lines().length).toBeGreaterThan(0);
  });

  it("does not ask for console lines while the log is shown", async () => {
    await openConsole();
    await act(async () => void fireEvent.click(button("Log")));
    const n = asked.length;
    await pass(6000);
    expect(asked).toHaveLength(n);
    expect(document.querySelector(".log")).toBeTruthy();
  });
});
