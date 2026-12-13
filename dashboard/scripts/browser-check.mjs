// Drives the production build in an installed Chrome or Edge, with /api answered from the samples.
// Screenshots go to .browser-check/. Nothing is downloaded and nothing outside localhost is allowed.
import { mkdirSync, readFileSync, rmSync } from "node:fs";
import { createRequire } from "node:module";
import { join } from "node:path";
import { chromium } from "playwright-core";
import { preview } from "vite";
import { answer } from "../dev/sample-api.ts";

const root = join(import.meta.dirname, "..");
const shots = join(root, ".browser-check");
rmSync(shots, { recursive: true, force: true });
mkdirSync(shots, { recursive: true });
const axe = readFileSync(createRequire(import.meta.url).resolve("axe-core/axe.min.js"), "utf8");

const T = "/engagements/htb-labs/targets/10.10.11.42";
const PAGES = { overview: "/", engagement: "/engagements/htb-labs", "never-run": "/engagements/acme-webapp", target: T,
  results: `${T}/results?finding=F-0001`, filtered: `${T}/results?severity=high&confidence=high`, evidence: `${T}/evidence`,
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
  await page.route("**/*", (route) => {
    const url = new URL(route.request().url());
    if (url.origin !== origin) {
      fail(page.where, `outside request to ${url.origin}`);
      return route.abort();
    }
    if (!url.pathname.startsWith("/api")) return route.continue();
    const { status, body } = answer(url.pathname);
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

// The native dialog and popover, by keyboard.
const check = async (page, what, fn, arg) => {
  if (!(await page.evaluate(fn, arg))) fail(page.where, what);
};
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
