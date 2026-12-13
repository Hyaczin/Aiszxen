// The only use of the Motion library: a short fade when something the person opened appears
// (motion-spec.md rows 19, 21, 22). It uses the smallest entry point, on the browser's own animation API.
import { animate } from "motion/mini";
import { easing, seconds } from "./styles/tokens";

export const reducedMotion = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;

export function fadeIn(element: HTMLElement | null) {
  if (!element || reducedMotion() || typeof element.animate !== "function") return;
  animate(element, { opacity: [0, 1] }, { duration: seconds["fast-02"], ease: easing.entrance });
}
