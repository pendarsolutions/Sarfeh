import { useLayoutEffect, type CSSProperties } from "react";
import { flushSync } from "react-dom";

/** An item's place in its group, for the staggers in site.css (one by one, in reading order). */
export const at = (i: number) => ({ "--i": i }) as CSSProperties;

/**
 * Marks each `[data-reveal]` block with `data-in` the first time it scrolls into view, so its `.reveal` items rise
 * one by one, once (motion guideline: a list staggers only when it first appears).
 *
 * Items wait out of sight only while `data-reveal-on` is on <html>, which this sets before the first paint and
 * removes on unmount; so if it never runs, when motion is reduced, or when printing, everything is simply there.
 * Blocks already in view when the page opens get `data-in="load"`, so they can wait for the hero above them.
 *
 * `ready` holds it back until content that arrives later (the price list) has pushed the blocks under it down to
 * where they belong; until then they are simply shown.
 */
export function useReveal(ready = true): void {
  useLayoutEffect(() => {
    if (!ready) return;
    const root = document.documentElement;
    const blocks = [...document.querySelectorAll<HTMLElement>("[data-reveal]:not([data-in])")];
    const opened = performance.now();
    const show = (el: Element) => el.setAttribute("data-in", performance.now() - opened < 500 ? "load" : "");
    if (!("IntersectionObserver" in window)) {
      blocks.forEach(show);
      return;
    }
    root.setAttribute("data-reveal-on", "");
    const io = new IntersectionObserver(
      (entries) => {
        for (const e of entries) {
          if (!e.isIntersecting) continue;
          show(e.target);
          io.unobserve(e.target);
        }
      },
      { rootMargin: "0px 0px -15% 0px" },
    );
    blocks.forEach((b) => io.observe(b));
    return () => {
      io.disconnect();
      root.removeAttribute("data-reveal-on");
    };
  }, [ready]);
}

let running: ViewTransition | null = null;

/**
 * Makes a change inside the page (a tab) through a view transition, so site.css can move what changed: while it
 * runs, <html> carries `data-vt` (the kind) and `data-vt-dir` (fwd or back). Returns false, having done nothing,
 * when the browser can't or motion is reduced; the caller then makes the change itself.
 */
export function transition(kind: string, dir: "fwd" | "back", update: () => void): boolean {
  if (!("startViewTransition" in document) || matchMedia("(prefers-reduced-motion: reduce)").matches) return false;
  const root = document.documentElement;
  root.dataset.vt = kind;
  root.dataset.vtDir = dir;
  const vt = document.startViewTransition(() => flushSync(update));
  running = vt;
  // skipped (another one started, or the tab was hidden) is fine: the change has still been made
  vt.ready.catch(() => undefined);
  void vt.finished.finally(() => {
    if (running !== vt) return;
    running = null;
    delete root.dataset.vt;
    delete root.dataset.vtDir;
  });
  return true;
}

/**
 * Before a page is captured for a cross-page view transition (pageswap on the page left, pagereveal on the page
 * reached): a header scrolled out of sight is left out of it, or it would fly in from far above (or out to there).
 */
export function carryHeaderOnlyInView(): void {
  const check = () => {
    for (const el of document.querySelectorAll<HTMLElement>(".lp-nav, .nav-ink")) {
      el.style.setProperty("view-transition-name", el.getBoundingClientRect().bottom < 0 ? "none" : "");
    }
  };
  window.addEventListener("pageswap", check);
  window.addEventListener("pagereveal", check);
}
