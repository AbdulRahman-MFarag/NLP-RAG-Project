// Shared GSAP motion: one easing and duration family for the whole page, and no motion at all
// when the reader asks for reduced motion (the elements simply appear).

import { useGSAP } from "@gsap/react";
import gsap from "gsap";

gsap.registerPlugin(useGSAP);

export function prefersReducedMotion(): boolean {
  return typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/** Fade and rise new elements into place (messages, trace lines). */
export function enter(targets: gsap.TweenTarget, vars: gsap.TweenVars = {}): void {
  if (prefersReducedMotion()) return;
  gsap.from(targets, { y: 10, autoAlpha: 0, duration: 0.45, ease: "power3.out", stagger: 0.06, ...vars });
}

export { gsap, useGSAP };
