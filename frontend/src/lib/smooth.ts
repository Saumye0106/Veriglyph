import { useEffect } from "react";
import Lenis from "lenis";

/** Smooth page scrolling (Lenis). Off for reduced motion. Scrolling inside dialogs, popovers, side lists and wide
 *  tables is left to the browser, so they keep their own scroll. */
export function useSmoothScroll() {
  useEffect(() => {
    if (typeof window === "undefined" || window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return;
    const lenis = new Lenis({
      lerp: 0.11, wheelMultiplier: 0.95,
      prevent: (node) => !!node.closest?.(".dialog, .popover, .rv-list, .tablewrap, [role=dialog], textarea"),
    });
    let raf = 0;
    const loop = (t: number) => { lenis.raf(t); raf = requestAnimationFrame(loop); };
    raf = requestAnimationFrame(loop);
    return () => { cancelAnimationFrame(raf); lenis.destroy(); };
  }, []);
}
