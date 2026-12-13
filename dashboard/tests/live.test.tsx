// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { answer } from "../dev/sample-api.ts";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { liveBackend } from "../dev/sample-live.ts";
import { App } from "../src/app";
import { placeItems, readGraph } from "../src/live/nodes";
import { automaticRisks } from "../src/live/types";
import { stepsToApprove, whyNotGrouped, wordToType } from "../src/live/risk";

type Json = Record<string, any>;
let backend: ReturnType<typeof liveBackend>;
let posts: { url: string; body: Json }[];
let offline: boolean;
/** Replaces the answer to a POST: "lost" arrives but is not answered, "dropped" never arrives. */
let onPost: "lost" | "dropped" | "held" | undefined;
let release: (() => void) | undefined;
let detail: Json | undefined;

// Loaded once in real time. Under fake timers a first import would never arrive.
beforeAll(() => Promise.all([import("../src/pages/job"), import("../src/pages/jobs"), import("../src/live/graph")]));
beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  backend = liveBackend();
  posts = [];
  offline = false;
  onPost = release = detail = undefined;
  vi.stubGlobal("scrollTo", vi.fn());
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    if (offline) throw new TypeError("offline");
    const reply = ({ status, body }: { status: number; body: unknown }) => new Response(JSON.stringify(body), { status });
    if (init?.method === "POST") {
      const body = JSON.parse(String(init.body));
      posts.push({ url, body });
      if (onPost === "dropped") throw new TypeError("dropped");
      const result = backend.answer("POST", url, body);
      if (onPost === "lost") throw new TypeError("lost");
      if (onPost === "held") await new Promise<void>((r) => (release = r));
      return reply(result);
    }
    if (/^\/api\/(tasks|policy)/.test(url)) return reply(backend.answer("GET", url));
    if (detail && url === "/api/engagements/htb-labs") return reply({ status: 200, body: detail });
    return reply(answer(url));
  }));
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const pass = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));
const task = () => backend.tasks.get("task-1")!;
async function open(path = "/engagements/htb-labs/jobs/task-1") {
  history.replaceState(null, "", path);
  render(<App />);
  await act(() => vi.dynamicImportSettled());
  for (let i = 0; i < 100 && !document.querySelector(".queue li, main .table, .band"); i++) await pass(50);
  await pass(100);
}
const bay = () => document.querySelector<HTMLElement>(".bay")!;
const row = (name: RegExp) => within(document.querySelector<HTMLElement>(".queue")!).getByRole("button", { name });
const button = (name: RegExp | string) => screen.getByRole("button", { name });
const no = (name: RegExp) => expect(screen.queryByRole("button", { name })).toBeNull();
const click = (el: HTMLElement) => act(async () => void fireEvent.click(el));
const decisions = () => posts.filter((p) => p.url.endsWith("/decide")).map((p) => p.body);
const openRow = async (name: RegExp) => {
  await click(row(name));
  await pass(850);
};
const APPROVE = /^Approve|^Continue to approve/;
const SET = /http_probe.*Review group/;

describe("the queue", () => {
  it("shows the server's sets, keeps higher levels apart, and opens nothing by itself", async () => {
    await open();
    expect(row(SET).textContent).toContain("4 requests, 1 not in scope. Review groupRisk 1 of 5 passive");
    expect(document.querySelectorAll(".queue li")).toHaveLength(5);
    expect(bay()).toBeNull();
    const all = document.querySelector(".queue")!;
    expect(all.textContent).toContain("Risk 4 of 5 intrusive");
    expect(all.querySelector(".gauge, .sev")).toBeNull();
    expect(document.querySelectorAll(".queue li button[tabindex='0']")).toHaveLength(1);
    await click(button("Each request"));
    expect(document.querySelectorAll(".queue li")).toHaveLength(8);
  });

  it("puts arrivals at the end and never in the open group", async () => {
    await open();
    await openRow(SET);
    task().pending.unshift(backend.intent("port_check", "passive", "10.10.11.42", "tcp/22", "New."));
    task().pending.push(backend.intent("http_probe", "passive", "10.10.11.42", { method: "GET", path: "/robots.txt" }, "Late."));
    await pass(2100);
        expect(within(bay()).getAllByRole("checkbox")).toHaveLength(4);
    await click(button(/^Continue to approve these 3/));
    await pass(850);
    await click(button("Confirm approval"));
    expect(decisions()[0]!.intent_ids).toEqual(["in-0001", "in-0002", "in-0003"]);
  });

  it("keeps a focused row in place when its request goes away", async () => {
    await open();
    const r = row(/dir_scan/);
    act(() => r.focus());
    task().pending = task().pending.filter((p: Json) => p.type !== "dir_scan");
    await pass(2100);
    expect(document.activeElement).toBe(row(/dir_scan.*No longer waiting/));
    await click(row(/dir_scan/));
    expect(bay()).toBeNull();
  });
});

describe("steps to approve", () => {
  it("belong to the names, and the server can only make them stricter", () => {
    const steps = (r: string | undefined, grouped = false, server?: number) => stepsToApprove(r, grouped, server);
    expect(["passive", "active_safe", "active_noisy", "intrusive", "destructive", "odd", undefined, "constructor"].map((r) => steps(r))).toEqual([1, 1, 2, 2, 3, 3, 3, 3]);
    expect(steps("passive", true)).toBe(2);
    expect(steps("destructive", false, 1)).toBe(3);
    expect(steps("passive", false, 3)).toBe(3);
  });

  it("group only what may be grouped", () => {
    const group = (risk: string, n: number, more: Json = {}) => ({ type: "t", risk, groupable: true, ...more, members: Array.from({ length: n }, (_, i) => ({ intent_id: `i${i}`, target: "a", payload: "p", ...more.member })) });
    const why = (g: Json) => whyNotGrouped(g, g.members);
    expect(why(group("passive", 20))).toBeUndefined();
    expect(why(group("active_noisy", 10))).toBeUndefined();
    for (const g of [group("passive", 21), group("active_noisy", 11), group("intrusive", 2), group("destructive", 2), group("odd", 2),
      group("passive", 2, { groupable: false }), group("passive", 2, { member: { target: "[REDACTED]" } })]) expect(why(g)).toBeTruthy();
    const mixed = group("passive", 2);
    (mixed.members[1] as Json).payload = "other";
    expect(why(mixed)).toContain("differ");
    expect(wordToType({ intent_id: "in-000123", target: "host [REDACTED]" })).toBe("000123");
  });

  it("passive: one press, then focus on the outcome, and the job continues", async () => {
    task().pending = task().pending.slice(0, 1);
    await open();
    await openRow(/http_probe/);
    expect(document.activeElement!.tagName).toBe("H2");
    onPost = "held";
    await click(button(/^Approve/));
    expect(document.activeElement!.className).toBe("outcome");
    expect(document.activeElement!.textContent).toContain("Sending your approval");
    expect(bay().textContent).not.toContain("Approved.");
    no(APPROVE);
    const line = document.activeElement;
    release!();
    await pass(50);
    expect(document.activeElement).toBe(line);
    expect(line!.textContent).toContain("Approved. http_probe on 10.10.11.42");
    expect(document.querySelector(".activity .crossed:last-child")!.textContent).toContain("in-0001");
    expect(decisions()).toEqual([{ intent_ids: ["in-0001"], decision: "approved" }]);
  });

  it("intrusive: a second step that restates it. Escape goes back, then out", async () => {
    await open();
    await openRow(/login_check/);
    expect(bay().textContent).toContain("Contains masked values");
    await click(button(APPROVE));
    expect(posts).toHaveLength(0);
    expect(document.activeElement!.textContent).toBe("Approve login_check on 10.10.11.42?");
    fireEvent.keyDown(document.activeElement!, { key: "Escape" });
    expect(document.activeElement).toBe(button(APPROVE));
    fireEvent.keyDown(document.activeElement!, { key: "Escape" });
    expect(bay()).toBeNull();
    expect(document.activeElement).toBe(row(/login_check/));
  });

  it("destructive: nothing is sent until the target is typed", async () => {
    await open();
    await openRow(/file_write/);
    await click(button(APPROVE));
    await pass(850);
    await click(button("Confirm approval"));
    expect(posts).toHaveLength(0);
    fireEvent.change(screen.getByRole("textbox", { name: /Type 10.10.11.42/ }), { target: { value: "10.10.11.42" } });
    await click(button("Confirm approval"));
    expect(decisions()).toHaveLength(1);
  });

  it("denies a single request in one step and a group in two", async () => {
    await open();
    await openRow(/file_write/);
    await click(button(/^Deny/));
    expect(decisions()).toEqual([{ intent_ids: ["in-0006"], decision: "denied" }]);
    await pass(50);
    expect(bay().textContent).toContain("It will not run.");
    await click(button(/^Open next/));
    await pass(850);
    await click(button("Deny these 3"));
    expect(decisions()).toHaveLength(1);
    await pass(850);
    await click(button("Confirm denial"));
    expect(decisions()).toHaveLength(2);
  });

  it.each([
    ["the target is undecided", "dev.lab.htb", "undecided"], ["the target is out of scope, though it is the job's own", "10.10.11.42", "out_of_scope"],
    ["no scope was sent", "10.10.11.42", undefined], ["the scope is a word nobody knows", "10.10.11.42", "maybe"],
  ])("offers Deny only when %s", async (_s, target, scope) => {
    task().pending = [{ ...backend.intent("port_check", "passive", target, "tcp/8080", "x"), scope }];
    await open();
    await openRow(/port_check/);
    no(APPROVE);
    no(/Continue with/);
    expect(bay().textContent).toContain("not known to be in scope");
    expect(button(/^Deny/)).toBeTruthy();
  });
});

describe("accident test", () => {
  it("ignores presses during the settle time, and presses that began in it", async () => {
    task().pending = task().pending.slice(0, 1);
    await open();
    await click(row(/http_probe/));
    const approve = button(/^Approve/);
    for (const wait of [0, 300, 450]) {
      await pass(wait);
      fireEvent.click(approve);
      fireEvent.keyDown(approve, { key: "Enter" });
      fireEvent.click(approve);
    }
    fireEvent.pointerDown(approve);
    await pass(200);
    expect(approve.getAttribute("aria-disabled")).toBe("false");
    fireEvent.click(approve);
    expect(posts).toHaveLength(0);
    // Repeated keys are stopped before they become clicks.
    expect(fireEvent.keyDown(approve, { key: "Enter", repeat: true })).toBe(false);
    // The click that brings the window back does not count.
    fireEvent.focus(window);
    fireEvent.click(approve);
    expect(posts).toHaveLength(0);
    await pass(850);
    // A click without a press, as a screen reader sends it. A double click is one decision.
    fireEvent.click(approve);
    fireEvent.click(approve);
    await pass(50);
    expect(decisions()).toHaveLength(1);
  });

  it.each(["gone", "changed"])("takes Approve away for good when the open request is %s", async (how) => {
    await open();
    await openRow(/dir_scan/);
    await click(button(APPROVE));
    act(() => button("Go back").focus());
    const before = [...task().pending];
    task().pending = how === "gone" ? before.filter((p) => p.type !== "dir_scan") : before.map((p) => (p.type === "dir_scan" ? { ...p, payload: "other" } : p));
    await pass(2100);
    no(APPROVE);
    no(/Confirm/);
    expect(document.activeElement!.className).toBe("outcome");
    task().pending = before;
    await pass(5000);
    no(APPROVE);
    no(/Continue/);
    expect(posts).toHaveLength(0);
  });

  it("asks for a review when a group changes, and sends only what is left", async () => {
    await open();
    await openRow(SET);
    await click(button(/^Continue to approve these 3/));
    task().pending = task().pending.filter((p: Json) => p.intent_id !== "in-0002");
    await pass(2100);
    no(/Confirm/);
    no(APPROVE);
    await pass(5000);
    no(APPROVE);
    await click(button("Review the remaining 2"));
    await pass(850);
    await click(button(/^Continue to approve these 2/));
    await pass(850);
    await click(within(bay()).getByRole("checkbox", { name: /in-0003/ }));
    no(/Confirm/);
    await click(button(/^Continue to approve these 1/));
    await pass(850);
    await click(button("Confirm approval"));
    expect(decisions()).toEqual([{ intent_ids: ["in-0001"], decision: "approved" }]);
  });

  it("does not bring Approve back after a lost connection until asked", async () => {
    await open();
    await openRow(/dir_scan/);
    offline = true;
    await pass(4500);
    no(APPROVE);
    no(/^Deny/);
    await pass(5000);
    expect(document.querySelector(".band")!.textContent).toContain("Not connected since");
    offline = false;
    await pass(2500);
    no(APPROVE);
    await pass(5000);
    no(APPROVE);
    await click(button("Continue with this request"));
    expect(button(APPROVE).getAttribute("aria-disabled")).toBe("true");
    expect(posts).toHaveLength(0);
  });

  it.each([["lost", /Recorded after all: approved by operator/], ["dropped", /Not received/]] as const)("looks up a %s answer and never sends twice", async (how, words) => {
    task().pending = task().pending.slice(0, 1);
    await open();
    await openRow(/http_probe/);
    onPost = how;
    await click(button(/^Approve/));
    await pass(20);
    expect(bay().textContent).not.toContain("Approved.");
    await pass(2500);
    expect(bay().textContent).toMatch(words);
    await pass(6000);
    expect(decisions()).toHaveLength(1);
    no(APPROVE);
  });

  it("says who decided when another window was first", async () => {
    await open();
    await openRow(/dir_scan/);
    backend.answer("POST", "/api/tasks/task-1/decide", { intent_ids: ["in-0004"], decision: "denied" });
    await pass(2100);
    expect(bay().textContent).toContain("This request was already decided: denied by operator");
    no(APPROVE);
  });

  it("says why the server refused, and that nothing was approved", async () => {
    task().pending = task().pending.slice(0, 1);
    await open();
    await openRow(/http_probe/);
    task().stop_requested = true;
    await click(button(/^Approve/));
    await pass(20);
    expect(bay().textContent).toContain("Refused: the task is stopping. Nothing was approved.");
  });
});

describe("a group with targets outside the scope", () => {
  it("is shown as one, and what is outside can be neither included nor sent", async () => {
    await open();
    await openRow(SET);
    const outside = within(bay()).getByRole("checkbox", { name: /10\.200\.0\.9/ }) as HTMLInputElement;
    expect([outside.checked, outside.disabled]).toEqual([false, true]);
    expect(bay().textContent).toContain("3 of 4 in scope");
    expect(outside.closest("li")!.textContent).toContain("Out of scope");
    for (const name of [/in-0001/, /in-0002/, /in-0003/]) await click(within(bay()).getByRole("checkbox", { name }));
    expect(bay().textContent).toContain("No request is included.");
    no(APPROVE);
    for (const name of [/in-0001/, /in-0002/, /in-0003/]) await click(within(bay()).getByRole("checkbox", { name }));
    await pass(850);
    await click(button(/^Continue to approve these 3/));
    await pass(850);
    await click(button("Confirm approval"));
    expect(decisions()[0]!.intent_ids).toEqual(["in-0001", "in-0002", "in-0003"]);
    await pass(2500);
    await click(button("Show the list"));
    expect(row(/http_probe/).textContent).toContain("http://10.200.0.9/");
    expect(button(/^Open next \(5 waiting\)/)).toBeTruthy();
  });

  it("loses a member whose scope changes while the group is open", async () => {
    await open();
    await openRow(SET);
    task().pending = task().pending.map((p: Json) => (p.intent_id === "in-0002" ? { ...p, scope: "out_of_scope" } : p));
    await pass(2100);
    no(APPROVE);
    await click(button("Review the remaining 2"));
    expect(button(/^Continue to approve these 2/)).toBeTruthy();
  });

  it("is only denied, one at a time, when nothing in it is in scope", async () => {
    task().pending = ["a.example", "b.example"].map((t) => backend.intent("http_probe", "passive", t, {}, "x", "out_of_scope"));
    await open();
    expect(document.querySelectorAll(".queue li")).toHaveLength(2);
    await openRow(/a\.example/);
    no(APPROVE);
    expect(button(/^Deny/)).toBeTruthy();
  });
});

describe("what runs by itself", () => {
  it("is read from the server's policy, and unknown is never called off", () => {
    const policy = { always_gated_risks: ["intrusive", "destructive"], assisted: "all", semi_auto_gated_risks: ["active_noisy"], auto_gated_risks: [] };
    const auto = (mode?: string, approval_policy?: Json) => automaticRisks({ mode, approval_policy });
    expect(auto("assisted", policy)).toEqual([]);
    expect(auto("assisted", { ...policy, assisted: "none" })).toEqual(["passive", "active_safe", "active_noisy"]);
    // Without a reported floor, none is assumed.
    expect(auto("auto", { ...policy, always_gated_risks: undefined })).toHaveLength(5);
    expect(auto("semi_auto", policy)).toEqual(["passive", "active_safe"]);
    expect(auto("auto", policy)).toEqual(["passive", "active_safe", "active_noisy"]);
    for (const a of [auto("assisted"), auto("auto", {}), auto(undefined, policy), auto("odd", policy)]) expect(a).toBeUndefined();
  });
});

describe("the contract's own sample", () => {
  it("is shown in full, with its group of three as one and only two of them to approve", async () => {
    const sample = JSON.parse(readFileSync(join(import.meta.dirname, "../contract/sample/live.sample.json"), "utf8"));
    vi.spyOn(backend, "answer").mockImplementation((_m, url) => {
      const leaf = url.split("?")[0]!.split("/")[4];
      const key = !leaf ? "GET /api/tasks/{id}" : leaf === "events" ? "GET /api/tasks/{id}/events?after=38" : `GET /api/tasks/{id}/${leaf}`;
      return { status: 200, body: sample[key] };
    });
    await open(`/engagements/htb-labs/jobs/${sample["GET /api/tasks/{id}"].task_id}`);
    const page = document.querySelector("main")!.textContent!;
    expect(page).toContain("Phase: attack");
    expect(page).toContain("Automatic: off");
    expect(page).toContain("Exposed .git directory");
    expect(page).toContain("Probe for an exploitable path");
    expect(document.querySelector(".activity")!.textContent).toContain("#I-0005 http_probe on http://10.10.11.42/.git/. Approved. Not started.");
    expect(document.querySelector(".activity")!.textContent).not.toContain("I-0004");
    expect(page).not.toMatch(/undefined|NaN|\[object|could not be read/);
    expect(document.querySelectorAll(".queue li")).toHaveLength(1);
    await openRow(/http_probe/);
    expect(bay().textContent).toContain("2 of 3 in scope");
    expect(bay().textContent).toContain("benign HTTP probe of a path");
    expect(button(/^Continue to approve these 2, risk active_noisy/)).toBeTruthy();
  });
});

describe("stop", () => {
  const stopNow = async () => {
    await click(button("Stop job"));
    expect(document.activeElement!.textContent).toContain("Stop this job?");
    await pass(350);
    await click(button("Confirm stop"));
  };
  const band = () => document.querySelector(".band")!.textContent!;

  it("asks first, then goes through stopping to stopped, on the server's word only", async () => {
    await open();
    await openRow(/dir_scan/);
    await click(button("Stop job"));
    await click(button("Confirm stop"));
    expect(posts).toHaveLength(0);
    await click(button("Keep running"));
    expect(document.activeElement).toBe(button("Stop job"));
    expect(button(APPROVE)).toBeTruthy();
    Object.assign(task(), { status: "running" });
    onPost = "held";
    await stopNow();
    expect(band()).toContain("Sending stop.");
    expect(document.activeElement!.textContent).toContain("Sending stop.");
    no(APPROVE);
    release!();
    await pass(50);
    expect(band()).toContain("Stopping since");
    expect(band()).not.toContain("Stopped");
    expect(bay().textContent).toContain("The job is stopping. This can no longer be approved.");
    no(APPROVE);
    no(/^Deny/);
    await pass(2100);
    expect(band()).toContain("Stopped at");
    no(/Stop job/);
  });

  it("stops a waiting job at once, and nothing that waited runs", async () => {
    await open();
    await openRow(/dir_scan/);
    await stopNow();
    await pass(50);
    expect(band()).toContain("Stopped at");
    expect(bay().textContent).toContain("This job has ended. Nothing can be decided.");
    expect(document.querySelector(".activity")!.textContent).not.toContain("Cancelled");
  });

  it("does not claim a stop it cannot confirm, and does not send it twice", async () => {
    await open();
    await openRow(/dir_scan/);
    onPost = "dropped";
    await stopNow();
    await pass(20);
    await pass(2500);
    expect(band()).toContain("The server has no stop on record. The job may still be running.");
    no(APPROVE);
    expect(button("Continue with this request")).toBeTruthy();
    await pass(5000);
    expect(posts).toHaveLength(1);
    onPost = "lost";
    await click(button("Try again"));
    await pass(350);
    await click(button("Confirm stop"));
    await pass(20);
    await pass(5000);
    expect(band()).toContain("Stopped at");
  });

  it("says so when the job ended first", async () => {
    await open();
    await click(button("Stop job"));
    Object.assign(task(), { status: "completed", ended_at: "2026-12-13T09:00:00Z" });
    await pass(350);
    await click(button("Confirm stop"));
    await pass(50);
    expect(band()).toContain("The job finished before it could be stopped.");
    expect(band()).not.toContain("Stopped");
  });
});

describe("the job page", () => {
  it("allows no decision while a run is working", async () => {
    Object.assign(task(), { status: "running" });
    await open();
    await openRow(/dir_scan/);
    no(APPROVE);
    expect(bay().textContent).toContain("You can decide when it waits for you");
  });

  it("keeps the log still while someone reads it", async () => {
    await open();
    const log = document.querySelector(".log")!;
    const lines = log.querySelectorAll("li").length;
    fireEvent.focus(log.querySelector(".pane-body")!);
    backend.say(task(), "note", "A new line");
    await pass(2100);
    expect(log.querySelectorAll("li")).toHaveLength(lines);
    expect(log.textContent).toContain("Paused. 1 new line.");
    await click(button("Go to latest"));
    expect(log.textContent).toContain("A new line");
    expect(log.querySelector(".mask")).toBeTruthy();
  });

  it("stops asking after the end, and knows an unknown job", async () => {
    await open("/engagements/htb-labs/jobs/task-0");
    expect(document.querySelector(".band")!.textContent).toContain("Ended: completed");
    const asked = vi.mocked(fetch).mock.calls.length;
    await pass(10_000);
    expect(vi.mocked(fetch).mock.calls.length).toBe(asked);
    cleanup();
    await open("/engagements/htb-labs/jobs/nope");
    expect(document.querySelector("main")!.textContent).toContain("not in the connected data");
  });

  it("still decides and stops when the graph and the decisions do not load", async () => {
    const real = backend.answer;
    vi.spyOn(backend, "answer").mockImplementation((m, u, b) => (/graph|decisions/.test(u) ? { status: 500, body: {} } : real(m, u, b)));
    await open();
    await pass(5000);
    expect(document.querySelector(".map")!.textContent).toContain("Could not be updated");
    await openRow(/dir_scan/);
    expect(button(APPROVE)).toBeTruthy();
    expect(button("Stop job")).toBeTruthy();
  });

  it("tolerates an answer with nothing in it", async () => {
    for (const k of Object.keys(task())) if (!["task_id", "pending", "events", "nodes", "edges", "decisions"].includes(k)) delete task()[k];
    Object.assign(task(), { pending: [], events: [], nodes: [], edges: [], decisions: [] });
    await open();
    const words = document.querySelector("main")!.textContent!;
    expect(words).toContain("Automatic: not known. Steps may run without asking.");
    expect(words).toContain("No actions yet.");
    expect(words).not.toMatch(/undefined|NaN|\[object/);
  });
});

describe("starting a job", () => {
  it("offers only targets in scope, starts at assisted, and asks before it sends", async () => {
    await open("/engagements/htb-labs/jobs");
    const target = screen.getByRole("combobox", { name: "Target" });
    expect([...target.querySelectorAll("option")].map((o) => o.textContent)).not.toContain("dev.lab.htb");
    expect((screen.getByRole("radio", { name: /assisted/ }) as HTMLInputElement).checked).toBe(true);
    expect(screen.getByRole("radio", { name: /assisted/ }).closest("label")!.textContent).toContain("Every action waits for your decision.");
    expect(screen.getByRole("radio", { name: /^auto/ }).closest("label")!.textContent).toContain("Runs without asking: passive, active_safe, active_noisy.");
    await click(button("Continue to start"));
    expect(document.querySelector(".start")!.textContent).toContain("Choose a target first.");
    fireEvent.change(target, { target: { value: "10.10.11.42" } });
    fireEvent.change(screen.getByRole("textbox", { name: /^Goal/ }), { target: { value: "Look around" } });
    await click(button("Continue to start"));
    await click(button("Start job"));
    expect(posts).toHaveLength(0);
    await pass(850);
    await click(button("Start job"));
    expect(posts[0]!.body).toEqual({ engagement: "htb-labs", target: "10.10.11.42", goal: "Look around", objective: "web", mode: "assisted" });
    await pass(200);
    expect(location.pathname).toBe("/engagements/htb-labs/jobs/task-3");
  });
});

describe("a policy that reports no floor", () => {
  it("is not offered when a job is started, and is spelled out on a job that has it", async () => {
    const policy = { assisted: "all", semi_auto_gated_risks: ["intrusive", "destructive"], auto_gated_risks: [] };
    const real = backend.answer;
    vi.spyOn(backend, "answer").mockImplementation((m, u, b) => (u === "/api/policy" ? { status: 200, body: { approval_policy: policy } } : real(m, u, b)));
    await open("/engagements/htb-labs/jobs");
    const mode = (name: RegExp) => screen.getByRole("radio", { name }) as HTMLInputElement;
    expect([mode(/^assisted/).disabled, mode(/^semi_auto/).disabled, mode(/^auto/).disabled]).toEqual([false, false, true]);
    expect(mode(/^auto/).closest("label")!.textContent).toContain("Not offered.");
    cleanup();
    Object.assign(task(), { mode: "auto", approval_policy: policy });
    await open();
    expect(document.querySelector(".band")!.textContent).toContain("Automatic: passive, active_safe, active_noisy, intrusive, destructive");
  });
});

describe("graph", () => {
  it("keeps Stop and the approvals when the graph fails", async () => {
    vi.stubGlobal("matchMedia", () => ({ matches: true, addEventListener() {}, removeEventListener() {} }));
    vi.stubGlobal("ResizeObserver", undefined);
    vi.spyOn(console, "error").mockImplementation(() => {});
    await open();
    expect(document.querySelector(".map")!.textContent).toContain("The graph could not be shown");
    expect(document.querySelector(".map")!.textContent).toContain("Exposed .git directory");
    expect(button("Stop job")).toBeTruthy();
    expect(row(SET)).toBeTruthy();
    vi.restoreAllMocks();
  });

  it("never moves a placed node, also in a circle, and counts what it cannot read", () => {
    const { items, links, unread } = readGraph({ nodes: [{ id: "a" }, { id: "b" }, { id: "c" }, {}], edges: [{ src: "a", dst: "b" }, { src: "b", dst: "a", relation: "anchors" }, { src: "c", dst: "gone" }] });
    expect([items.length, links.length, unread]).toEqual([3, 2, 2]);
    links.push({ from: "b", to: "a" });
    const placed = placeItems(new Map(), items, links);
    const before = JSON.stringify([...placed]);
    placeItems(placed, [{ id: "new", label: "new" }, ...items], [...links, { from: "a", to: "new" }]);
    expect(JSON.stringify([...placed].slice(0, 3))).toBe(before);
    expect(new Set([...placed.values()].map((p) => `${p.column}/${p.row}`)).size).toBe(4);
  });
});
