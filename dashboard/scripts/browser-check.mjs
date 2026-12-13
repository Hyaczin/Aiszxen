// Drives the production build in an installed Chrome or Edge, with /api answered from the samples.
// Screenshots go to .browser-check/. Nothing is downloaded and nothing outside localhost is allowed.
import { mkdirSync, readFileSync, rmSync } from "node:fs";
import { createRequire } from "node:module";
import { join } from "node:path";
import { chromium } from "playwright-core";
import { preview } from "vite";
import { manageBackend } from "../dev/sample-manage.ts";
import { liveBackend } from "../dev/sample-live.ts";

const root = join(import.meta.dirname, "..");
const shots = join(root, ".browser-check");
rmSync(shots, { recursive: true, force: true });
mkdirSync(shots, { recursive: true });
const axe = readFileSync(createRequire(import.meta.url).resolve("axe-core/axe.min.js"), "utf8");

const T = "/engagements/htb-labs/targets/10.10.11.42";
const PAGES = { overview: "/", engagement: "/engagements/htb-labs", "never-run": "/engagements/acme-webapp", target: T,
  results: `${T}/results?finding=F-0001`, filtered: `${T}/results?severity=high&confidence=high`, evidence: `${T}/evidence`, runs: `${T}/runs`, run: `${T}/runs/R-20261211-2`, compare: `${T}/compare`,
  jobs: "/engagements/htb-labs/jobs", job: "/engagements/htb-labs/jobs/task-1", "job-ended": "/engagements/htb-labs/jobs/task-0",
  error: "/engagements/htb-labs/targets/10.10.11.58", unknown: "/nope" };
// 320x256 is what a 1280x1024 window leaves at 400% zoom.
const SIZES = { wide: [1440, 900], medium: [900, 800], phone: [320, 640], zoom400: [320, 256] };

const failures = [];
const fail = (where, what) => failures.push(`${where}: ${what}`);

const server = await preview({ root, logLevel: "error", preview: { port: 4399, strictPort: true } });
const origin = "http://127.0.0.1:4399";
let browser;
for (const channel of ["chrome", "msedge"]) {
  browser ??= await chromium.launch({ channel }).catch(() => undefined);
}
if (!browser) throw new Error("Neither Chrome nor Edge was found.");

async function newPage(theme, [width, height], options = {}) {
  const context = await browser.newContext({ viewport: { width, height }, ...options });
  await context.addInitScript((t) => localStorage.setItem("aiszxen-theme", t), theme);
  const page = await context.newPage();
  page.where = "";
  page.live = liveBackend();
  page.manage = manageBackend();
  page.posts = [];
  await page.route("**/*", (route) => {
    const url = new URL(route.request().url());
    if (url.origin !== origin) {
      fail(page.where, `outside request to ${url.origin}`);
      return route.abort();
    }
    if (!url.pathname.startsWith("/api")) return route.continue();
    const method = route.request().method();
    if (method === "POST") page.posts.push({ path: url.pathname, body: route.request().postDataJSON() });
    const { status, body } = /^\/api\/(tasks|policy)/.test(url.pathname)
      ? page.live.answer(method, url.pathname + url.search, method === "POST" ? route.request().postDataJSON() : {}) : page.manage.answer(method, url.pathname, method === "POST" ? route.request().postDataJSON() : {});
    return route.fulfill({ status, json: body });
  });
  page.on("console", (m) => {
    // A 4xx/5xx answer is logged by the browser itself; the error page is tested on purpose.
    if (m.type() === "error" && !/Failed to load resource/.test(m.text())) fail(page.where, `console: ${m.text()}`);
  });
  page.on("pageerror", (e) => fail(page.where, `exception: ${e.message}`));
  return page;
}
const ready = (page) => page.waitForFunction(() => document.querySelector("h1") && !document.querySelector(".loading"));

for (const theme of ["dark", "light"]) {
  for (const [size, viewport] of Object.entries(SIZES)) {
    const page = await newPage(theme, viewport);
    for (const [name, path] of Object.entries(PAGES)) {
      page.where = `${name} ${theme} ${size}`;
      await page.goto(origin + path);
      await ready(page);
      await page.evaluate(() => Promise.all([document.fonts.ready, ...document.getAnimations().map((a) => a.finished)]));
      const overflow = await page.evaluate(() => {
        const limit = document.documentElement.clientWidth;
        if (document.documentElement.scrollWidth <= limit) return null;
        return [...document.querySelectorAll("body *")].filter((e) => e.getBoundingClientRect().right > limit + 1).slice(0, 3).map((e) => `${e.tagName}.${e.className}`);
      });
      if (overflow) fail(page.where, `scrolls sideways: ${overflow.join(", ")}`);
      await page.evaluate(axe);
      const { violations } = await page.evaluate(() => window.axe.run(document, { runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] }));
      for (const v of violations) fail(page.where, `axe ${v.id}: ${v.nodes.slice(0, 2).map((n) => n.html.slice(0, 120)).join(" | ")}`);
      await page.evaluate(() => scrollTo(0, 0));
      if (size !== "zoom400") await page.screenshot({ path: join(shots, `${name}-${theme}-${size}.png`), fullPage: true });
    }
    await page.context().close();
  }
}

// Keyboard: every stop is visible, has a focus ring, and is not under the sticky header.
for (const size of ["wide", "phone", "zoom400"]) {
  const page = await newPage("dark", SIZES[size]);
  for (const [name, path] of Object.entries(PAGES)) {
    page.where = `${name} keyboard ${size}`;
    await page.goto(origin + path.replace("?finding=F-0001", ""));
    await ready(page);
    const seen = new Set();
    for (let i = 0; i < 250; i++) {
      await page.keyboard.press("Tab");
      const stop = await page.evaluate(() => {
        const e = document.activeElement;
        if (!e || e === document.body) return null;
        e.dataset.stop ??= String(Math.random());
        const r = e.getBoundingClientRect();
        const s = getComputedStyle(e);
        const top = document.elementFromPoint(Math.min(r.left + 4, innerWidth - 1), r.top + Math.min(r.height / 2, innerHeight / 2));
        return { id: e.dataset.stop, what: `${e.tagName} "${e.textContent.trim().slice(0, 30)}"`, visible: r.width > 0 && r.bottom > 0 && r.top < innerHeight,
          ring: s.outlineStyle !== "none" && parseFloat(s.outlineWidth) >= 2, covered: !!top?.closest(".header") && !e.closest(".header"), small: e.tagName === "BUTTON" && r.height < 24 };
      });
      if (!stop || seen.has(stop.id)) break;
      seen.add(stop.id);
      if (!stop.visible) fail(page.where, `focus is off screen on ${stop.what}`);
      if (!stop.ring) fail(page.where, `no focus ring on ${stop.what}`);
      if (stop.covered) fail(page.where, `${stop.what} is under the header`);
      if (stop.small) fail(page.where, `${stop.what} is smaller than 24px`);
    }
    if (seen.size < 5) fail(page.where, `only ${seen.size} keyboard stops`);
  }
  await page.context().close();
}

const check = async (page, what, fn, arg) => {
  if (!(await page.evaluate(fn, arg))) fail(page.where, what);
};

// The live job: the parts that must be seen together, deciding by keyboard alone, and Stop.
const JOB = "/engagements/htb-labs/jobs/task-1";
const openJob = async (page) => {
  await page.goto(origin + JOB);
  await page.locator(".queue li").first().waitFor();
};
for (const [width, height] of [[1440, 900], [1280, 720], [1024, 768], [960, 900], [960, 600], [960, 484], [900, 720]]) {
  const page = await newPage("dark", [width, height]);
  page.where = `live ${width}x${height}`;
  await openJob(page);
  await page.locator(".react-flow__node").first().waitFor();
  await page.getByRole("button", { name: /Review group/ }).click();
  const visible = () => page.evaluate(() => {
    const out = {};
    for (const s of [".band", ".graph-canvas", ".activity", ".log .pane-body", ".bay", ".queue"]) {
      const r = document.querySelector(s).getBoundingClientRect();
      out[s] = r.top >= 0 && r.bottom <= innerHeight + 1 ? Math.round(r.height) : `${Math.round(r.top)} to ${Math.round(r.bottom)}`;
    }
    out.page = document.documentElement.scrollHeight <= innerHeight + 1;
    return out;
  });
  const before = await visible();
  for (const [k, v] of Object.entries(before)) if (typeof v === "string" || v === false) fail(page.where, `${k} is not fully on screen: ${v}`);
  if (before[".log .pane-body"] < 6 * 18) fail(page.where, `fewer than six log lines: ${before[".log .pane-body"]}px`);
  await page.getByRole("button", { name: "Stop job" }).click();
  const after = await visible();
  if (after[".band"] !== before[".band"] || after[".bay"] !== before[".bay"]) fail(page.where, `the layout moved while confirming a stop: ${JSON.stringify([before, after])}`);
  await check(page, "the band cuts off its text", () => [...document.querySelectorAll(".band *")].every((e) => e.getBoundingClientRect().bottom <= document.querySelector(".band").getBoundingClientRect().bottom + 1));
  await page.screenshot({ path: join(shots, `live-${width}x${height}.png`) });
  await page.context().close();
}
for (const theme of ["dark", "light"]) {
  const page = await newPage(theme, SIZES.wide);
  page.where = `live by keyboard ${theme}`;
  await openJob(page);
  let keys = 0;
  const press = async (...names) => {
    for (const k of names) {
      await page.keyboard.press(k);
      keys++;
    }
  };
  const axeNow = async (what) => {
    await page.evaluate(() => Promise.all(document.getAnimations().map((a) => a.finished.catch(() => {}))));
    await page.evaluate(axe);
    const { violations } = await page.evaluate(() => window.axe.run(document, { runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] }));
    for (const v of violations) fail(`${page.where}, ${what}`, `axe ${v.id}: ${v.nodes.slice(0, 2).map((n) => n.html.slice(0, 120)).join(" | ")}`);
  };
  await page.locator(".queue li button").first().focus();
  await press("Enter");
  await axeNow("group open");
  await page.screenshot({ path: join(shots, `live-group-${theme}.png`) });
  await press("Tab", "Enter");
  await check(page, "Go to decision did not go there", () => document.activeElement.textContent.startsWith("Decision on 3"));
  await page.waitForTimeout(900);
  await press("Tab", "Tab", "Enter");
  await check(page, "the confirmation did not take the focus", () => document.activeElement.textContent.startsWith("Approve http_probe on 3 targets"));
  await page.waitForTimeout(900);
  await check(page, "the confirmation is not fully in view", () => {
    const c = document.querySelector(".confirm").getBoundingClientRect();
    const b = document.querySelector(".bay").getBoundingClientRect();
    return c.top >= b.top - 1 && c.bottom <= b.bottom + 1;
  });
  await axeNow("confirming");
  await page.screenshot({ path: join(shots, `live-confirm-${theme}.png`) });
  await press("Tab", "Tab", "Enter");
  await page.getByText("Approved. http_probe on 3 targets.").first().waitFor();
  await check(page, "focus is not on the outcome", () => document.activeElement.className === "outcome");
  if (page.posts.length !== 1 || page.posts[0].body.intent_ids.length !== 3) fail(page.where, `sent ${JSON.stringify(page.posts)}`);
  if (keys > 15) fail(page.where, `a group took ${keys} key presses`);
  await page.locator(".crossed").first().waitFor();
  await page.locator(".crossing").waitFor({ state: "detached" });
  await axeNow("approved");
  await page.getByRole("button", { name: "Stop job" }).press("Enter");
  await page.waitForTimeout(350);
  await page.getByRole("button", { name: "Confirm stop" }).press("Enter");
  await page.locator(".band").getByText(/^Stopping since/).waitFor();
  await axeNow("stopping");
  await page.getByText("Stopped at").waitFor({ timeout: 8000 });
  await page.screenshot({ path: join(shots, `live-stopped-${theme}.png`) });
  await page.context().close();
}
{
  const page = await newPage("dark", SIZES.wide);
  page.where = "graph of 300";
  const t = page.live.tasks.get("task-1");
  const item = (id, from) => {
    t.nodes.push({ id, kind: "asset", ref_id: id, label: `/${id}/`, state: "", payload: {} });
    t.edges.push({ src: from, dst: id, relation: "produces", meta: {} });
  };
  for (let i = t.nodes.length; i < 300; i++) item(`path-${i}`, t.nodes[Math.floor(i / 6)].id);
  await openJob(page);
  await page.locator(".react-flow__node").first().waitFor();
  await page.evaluate(() => {
    window.long = [];
    new PerformanceObserver((l) => window.long.push(...l.getEntries().map((e) => Math.round(e.duration)))).observe({ type: "longtask" });
  });
  const at = () => page.evaluate(() => [...document.querySelectorAll(".react-flow__node")].slice(0, 5).map((n) => n.dataset.id + n.style.transform).join());
  const before = await at();
  const p = page.live.intent("x", "passive", "10.10.11.42", "y", "z");
  for (let i = 0; i < 3; i++) {
    item(`late-${i}`, t.nodes[1].id);
    page.live.say(t, "intent.attempt", "found", p.intent_id);
    await page.waitForTimeout(2100);
  }
  if (before !== await at()) fail(page.where, "placed nodes moved");
  const box = await page.locator(".graph-canvas").boundingBox();
  await page.mouse.move(box.x + 300, box.y + 100);
  await page.mouse.down();
  await page.mouse.move(box.x + 100, box.y + 60, { steps: 15 });
  await page.mouse.up();
  const long = await page.evaluate(() => window.long);
  console.log(`Graph of 300: long tasks ${long.length ? long.join(", ") + "ms" : "none"}`);
  if (long.some((d) => d > 50)) fail(page.where, `long tasks over 50ms: ${long.join(", ")}`);
  await page.screenshot({ path: join(shots, "live-graph-300.png") });
  await page.context().close();
}

// Management: every form open at every size, then a whole round by keyboard, dialogs included. And the console.
const inspect = async (page, name) => {
  // From the top, so that nothing is measured while it is half under the sticky header.
  await page.evaluate(() => scrollTo(0, 0));
  await page.evaluate(() => Promise.all(document.getAnimations().map((a) => a.finished.catch(() => {}))));
  const wide = await page.evaluate(() => [...document.querySelectorAll("main *, dialog[open] *")].filter((e) => e.getBoundingClientRect().right > document.documentElement.clientWidth + 1 && !e.closest(".pane, .sr-only, thead")).slice(0, 3).map((e) => `${e.tagName}.${e.className}`));
  if (wide.length) fail(page.where, `${name} is cut off or scrolls sideways: ${wide.join(", ")}`);
  await page.evaluate(axe);
  const { violations } = await page.evaluate(() => window.axe.run(document, { runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] }));
  for (const v of violations) fail(page.where, `${name}, axe ${v.id}: ${v.nodes.slice(0, 2).map((n) => n.html.slice(0, 120)).join(" | ")}`);
};
for (const theme of ["dark", "light"]) {
  for (const [size, viewport] of Object.entries({ ...SIZES, table: [768, 900], split: [960, 484] })) {
    const page = await newPage(theme, viewport);
    page.where = `manage ${theme} ${size}`;
    await page.goto(origin);
    await ready(page);
    await page.getByRole("button", { name: "New engagement" }).click();
    await inspect(page, "new engagement");
    await page.screenshot({ path: join(shots, `manage-new-${theme}-${size}.png`), fullPage: true });
    await page.goto(`${origin}/engagements/htb-labs`);
    await ready(page);
    for (const name of ["Edit engagement", "Add target", "Add scope rule", "Check scope"]) await page.getByRole("button", { name, exact: true }).first().click();
    const add = page.getByRole("form", { name: "Add target" });
    await add.getByLabel(/^Target/).fill("203.0.113.5");
    await add.getByRole("button", { name: "Add target" }).click();
    await page.getByRole("button", { name: "Add this target to the scope" }).waitFor();
    await inspect(page, "forms");
    await page.screenshot({ path: join(shots, `manage-forms-${theme}-${size}.png`), fullPage: true });
    await page.getByRole("button", { name: "Re-pin 10.10.11.42" }).click();
    await inspect(page, "re-pin");
    await page.screenshot({ path: join(shots, `manage-repin-${theme}-${size}.png`) });
    await page.goto(origin + JOB);
    await page.getByRole("button", { name: "Console" }).click();
    await page.locator(".out-cmd").first().waitFor();
    await inspect(page, "console");
    const room = await page.evaluate(() => document.querySelector(".console .pane-body").getBoundingClientRect().height);
    if (room < 6 * 18) fail(page.where, `fewer than six console lines: ${room}px`);
    await page.screenshot({ path: join(shots, `console-${theme}-${size}.png`), fullPage: size === "phone" });
    await page.context().close();
  }
}
{
  const page = await newPage("dark", SIZES.wide);
  page.where = "manage by keyboard";
  await page.goto(`${origin}/engagements/htb-labs`);
  await ready(page);
  const archive = page.getByRole("button", { name: "Archive 10.10.11.58" });
  await archive.press("Enter");
  await check(page, "the question is not a modal dialog with the focus", () => document.querySelector(".ask").matches(":modal") && document.activeElement.id === "ask-title");
  await page.keyboard.press("Escape");
  await page.locator(".ask").waitFor({ state: "detached" });
  await check(page, "Escape did not give the focus back", () => document.activeElement.getAttribute("aria-label") === "Archive 10.10.11.58");
  if (page.posts.length) fail(page.where, "Escape sent something");
  await archive.press("Enter");
  for (const k of ["Tab", "Tab", "Enter"]) await page.keyboard.press(k);
  await page.getByText(/^Archived: 10.10.11.58/).waitFor();
  await check(page, "the focus is not on the outcome", () => document.activeElement.classList.contains("said"));
  if (page.posts.length !== 1) fail(page.where, `sent ${JSON.stringify(page.posts)}`);
  await page.getByRole("button", { name: "Re-pin 10.10.11.42" }).press("Enter");
  for (const k of ["Tab", "1", "/", "8", "Enter"]) await page.keyboard.press(k);
  await check(page, "a wrong address closed the dialog or was not named", () => document.querySelector(".ask[open] [role=alert]").textContent.startsWith("This is not a single IP address"));
  if (page.posts.length !== 1) fail(page.where, "a wrong address was sent");

  // The console follows, holds when scrolled up, and follows again.
  await page.goto(origin + JOB);
  await page.getByRole("button", { name: "Console" }).press("Enter");
  await page.locator(".out-cmd").first().waitFor();
  await check(page, "the switch lost the focus", () => document.activeElement.textContent === "Console");
  const t = page.live.tasks.get("task-1");
  const atEnd = () => page.evaluate(() => { const e = document.querySelector(".console .pane-body"); return Math.abs(e.scrollHeight - e.scrollTop - e.clientHeight) < 2; });
  page.live.say(t, "intent.attempt", "first late line");
  await page.getByText("first late line").waitFor();
  if (!(await atEnd())) fail(page.where, "the console does not follow");
  await page.locator(".console .pane-body").hover();
  await page.mouse.wheel(0, -200);
  await page.getByText(/^Paused/).waitFor();
  page.live.say(t, "intent.attempt", "second late line");
  await page.getByText("1 new line").waitFor();
  await page.getByRole("button", { name: "Go to latest" }).click();
  await page.getByText("second late line").waitFor();
  if (!(await atEnd())) fail(page.where, "Go to latest did not go there");
  await page.context().close();
}

// The native dialog and popover, by keyboard.
{
  const page = await newPage("dark", SIZES.phone);
  page.where = "native overlays";
  await page.goto(`${origin}${T}`);
  await ready(page);
  await page.getByRole("button", { name: "Help" }).focus();
  await page.keyboard.press("Enter");
  await check(page, "Help did not open as a modal", () => document.querySelector("dialog").matches(":modal"));
  await check(page, "focus did not enter the dialog", () => document.querySelector("dialog").contains(document.activeElement));
  for (let i = 0; i < 4; i++) {
    await page.keyboard.press("Tab");
    await check(page, "focus left the dialog for the page", () => document.activeElement === document.body || document.querySelector("dialog").contains(document.activeElement));
  }
  await page.waitForTimeout(200);
  await page.screenshot({ path: join(shots, "help-phone.png") });
  await page.evaluate(axe);
  const { violations } = await page.evaluate(() => window.axe.run(document.querySelector("dialog")));
  for (const v of violations) fail(page.where, `axe ${v.id} in the dialog`);
  await page.keyboard.press("Escape");
  await check(page, "Escape did not close Help and return focus", () => !document.querySelector("dialog").open && document.activeElement.textContent === "Help");
  await page.keyboard.press("Enter");
  await page.getByRole("button", { name: "Close" }).press("Enter");
  await check(page, "Close did not close Help", () => !document.querySelector("dialog").open);

  const menu = page.getByRole("button", { name: "Menu" });
  await menu.focus();
  await page.keyboard.press("Enter");
  await check(page, "Menu did not open", () => document.querySelector("#menu").matches(":popover-open"));
  await page.waitForTimeout(200);
  await page.screenshot({ path: join(shots, "menu-phone.png") });
  await page.keyboard.press("Tab");
  await check(page, "Tab does not go from Menu into the menu", () => document.querySelector("#menu").contains(document.activeElement));
  await page.keyboard.press("Escape");
  await check(page, "Escape did not close the menu and return focus", () => !document.querySelector("#menu").matches(":popover-open") && document.activeElement.textContent === "Menu");
  await page.keyboard.press("Enter");
  await page.locator("#menu").getByRole("link", { name: "Evidence" }).press("Enter");
  await page.waitForURL(`**/evidence`);
  await check(page, "following a menu link did not close it and focus the title", () => !document.querySelector("#menu").matches(":popover-open") && document.activeElement.tagName === "H1");
  await page.context().close();
}

// Theme: the stored one is set before anything is drawn, the default is dark, and the button switches it.
{
  const context = await browser.newContext();
  const page = await context.newPage();
  page.where = "theme";
  await page.route("**/api/**", (r) => r.fulfill({ json: { engagements: [] } }));
  await page.goto(origin);
  await check(page, "dark is not the default", () => getComputedStyle(document.documentElement).colorScheme === "dark");
  await page.getByRole("button", { name: "Light theme" }).click();
  // The app bundle is held back: the theme must already be right without it.
  await page.route("**/assets/index-*.js", (r) => r.abort());
  await page.reload();
  await check(page, "the stored theme is not applied before the app runs", () => getComputedStyle(document.documentElement).colorScheme === "light");
  await context.close();
}

await browser.close();
await server.close();
if (failures.length) {
  console.error([...new Set(failures)].join("\n"));
  process.exit(1);
}
console.log(`Browser: ${Object.keys(PAGES).length} pages, 2 themes, ${Object.keys(SIZES).length} sizes, keyboard, dialog, menu and theme pass. Screenshots in .browser-check/`);
