// The only use of the Motion library: a short fade when something the person opened appears
// (motion-spec.md rows 19, 21, 22), and the approved line that crosses to Activity (row 6). It uses the smallest entry point, on the browser's own animation API.
import { animate } from "motion/mini";
import { easing, seconds } from "./styles/tokens";

export const reducedMotion = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;

export function fadeIn(element: HTMLElement | null) {
  if (!element || reducedMotion() || typeof element.animate !== "function") return;
  animate(element, { opacity: [0, 1] }, { duration: seconds["fast-02"], ease: easing.entrance });
}

let stopLast: (() => void) | undefined;
/** Only called after the server has recorded an approval. A copy of one line goes to Activity; the real text stays. */
export function cross(from: HTMLElement | null, to: HTMLElement | null, words: string) {
  stopLast?.();
  if (!from || !to || reducedMotion() || document.visibilityState !== "visible" || typeof from.animate !== "function") return;
  const a = from.getBoundingClientRect();
  const b = to.getBoundingClientRect();
  // On narrow screens the two are not side by side, so there is nothing to cross.
  if (b.right > a.left || b.bottom < 0 || b.top > innerHeight) return;
  const copy = document.createElement("p");
  copy.className = "crossing";
  copy.setAttribute("aria-hidden", "true");
  copy.textContent = words;
  copy.style.left = `${a.left}px`;
  copy.style.top = `${a.top}px`;
  document.body.append(copy);
  const move = animate(copy, { transform: ["none", `translate(${b.left + 12 - a.left}px, ${b.bottom - 28 - a.top}px)`], opacity: [1, 1, 0] },
    { duration: seconds["moderate-02"], ease: easing.crossing });
  const done = () => copy.remove();
  stopLast = () => (move.cancel(), done());
  void move.finished.then(done, done);
}
