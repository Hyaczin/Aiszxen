// Checks every text and mark colour against every surface, in both themes,
// and that no colour is typed by hand anywhere in src/.
import { readdirSync, readFileSync } from "node:fs";
import { buildCss, loadTokens, resolveColors } from "./tokens.mjs";

const luminance = (hex) => {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
const ratio = (a, b) => {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
};

const SURFACES = ["bg", "surface-1", "surface-2", "surface-3"];
const TEXT = ["text", "text-2", "text-3", "link", "live", "brand-line", "sev-2", "sev-3", "sev-4", "sev-5",
  "risk-text", "scope-out", "scope-checked", "scope-undecided"];
const MARKS = ["border-control", "focus-ring", "sev-1", "risk-edge", "scope-unchecked", "hold-edge"];
const PAIRS = [["on-brand-fill", "brand-fill", 4.5], ["on-brand-fill", "brand-fill-hover", 4.5],
  ["on-sev-1", "sev-1-fill", 4.5], ["on-find", "find", 4.5]];
// Not checked on their own, each with the reason from design-system.md 3.
const EXEMPT = { "border-subtle": "decorative", hold: "always with hold-edge", "brand-fill": "fill, see pairs",
  "brand-fill-hover": "fill, see pairs", "sev-1-fill": "fill, edged by sev-1", "on-brand-fill": "see pairs",
  "on-sev-1": "see pairs", find: "fill, see pairs", "on-find": "see pairs", scrim: "overlay" };

const tokens = loadTokens();
const failures = [];
let checked = 0;
for (const theme of ["dark", "light"]) {
  const c = resolveColors(tokens, theme);
  for (const name of Object.keys(c)) {
    if (![...SURFACES, ...TEXT, ...MARKS].includes(name) && !(name in EXEMPT)) failures.push(`${theme}: "${name}" has no contrast rule`);
  }
  const test = (fg, bg, min) => {
    checked++;
    const r = ratio(c[fg], c[bg]);
    if (r < min) failures.push(`${theme}: ${fg} on ${bg} is ${r.toFixed(2)}, needs ${min}`);
  };
  for (const s of SURFACES) {
    for (const t of TEXT) test(t, s, 4.5);
    for (const m of MARKS) test(m, s, 3);
  }
  for (const [fg, bg, min] of PAIRS) test(fg, bg, min);
}

const src = new URL("../src/", import.meta.url);
for (const file of readdirSync(src, { recursive: true })) {
  const name = String(file).replaceAll("\\", "/");
  if (!/\.(css|tsx?)$/.test(name) || name.startsWith("styles/tokens.")) continue;
  readFileSync(new URL(name, src), "utf8").split("\n").forEach((line, i) => {
    if (/#[0-9a-f]{3,8}\b|\b(rgba?|hsla?|oklch|oklab|lab|lch)\(/i.test(line)) failures.push(`src/${name}:${i + 1} colour typed by hand: ${line.trim()}`);
  });
}
if (readFileSync(new URL("styles/tokens.css", src), "utf8").replaceAll("\r\n", "\n") !== buildCss(tokens)) {
  failures.push("src/styles/tokens.css is out of date. Run: npm run tokens");
}

if (failures.length) {
  console.error(failures.join("\n"));
  process.exit(1);
}
console.log(`Contrast: ${checked} pairs pass in both themes. No colour typed by hand.`);
