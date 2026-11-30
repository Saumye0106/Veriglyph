import { useEffect, useState } from "react";

const GLYPHS = "0123456789abcdef";
const reduced = () => typeof window !== "undefined" && !!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

/** Shows `text` after a short scramble, left to right, like a hash being computed. Runs again whenever `text`
 *  changes, so a new chain head resolves in front of you. With reduced motion, or in tests, it shows the text at once. */
export function useResolved(text: string, { ms = 640, delay = 0 }: { ms?: number; delay?: number } = {}): string {
  const [shown, setShown] = useState(text);
  useEffect(() => {
    if (reduced() || import.meta.env.MODE === "test") { setShown(text); return; }
    let raf = 0; let start = 0;
    const tick = (now: number) => {
      if (!start) start = now + delay;
      const p = Math.min(1, Math.max(0, (now - start) / ms));
      const fixed = Math.floor(p * text.length);
      setShown(text.split("").map((ch, i) => (i < fixed || !/[0-9a-f]/i.test(ch) ? ch : GLYPHS[(Math.random() * 16) | 0])).join(""));
      if (p < 1) raf = requestAnimationFrame(tick); else setShown(text);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [text, ms, delay]);
  return shown;
}
