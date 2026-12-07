import { StrictMode, type ReactNode } from "react";
import { flushSync } from "react-dom";
import { createRoot } from "react-dom/client";
import { carryHeaderOnlyInView } from "./motion";

/**
 * Puts a page on screen in one go, before the browser's first paint. Each page's script holds that paint
 * (blocking="render", added at build in vite.config.ts), so a page reached through a cross-page view transition is
 * captured with its header already there: the header stays still and the current page's mark slides across
 * (site.css, "page motion").
 */
export function mount(page: ReactNode): void {
  const root = createRoot(document.getElementById("root")!);
  flushSync(() => root.render(<StrictMode>{page}</StrictMode>));
  carryHeaderOnlyInView();
}
