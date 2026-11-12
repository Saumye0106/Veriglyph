import { useEffect, useMemo, useRef, useState } from "react";
import type { LabelField as Field, Stage } from "../api/types";

/**
 * Every label in the system as one dot, grouped by market. The labels a change touches are lit and coloured by
 * how far they have got. It is a picture of the table below it, so the canvas is hidden from screen readers
 * and the numbers are repeated in text.
 */
const STAGE_VAR: Record<Stage, string> = {
  not_drafted: "--primary", drafted: "--agent", blocking: "--danger", in_review: "--warn",
  approved: "--ok", released: "--ok", rejected: "--danger",
};
const GAP = 14, HEAD = 34;

interface Props {
  field: Field;
  impacted: string[];
  stages?: Map<string, Stage>;
  market?: string;
  onPickMarket?: (market: string | undefined) => void;
}
interface Block { market: string; x: number; y: number; w: number; cols: number; rows: number; start: number; n: number }

export function layoutBlocks(field: Field, width: number, step: number): { blocks: Block[]; height: number } {
  const counts = field.markets.map((_, i) => field.market.filter((m) => m === i).length);
  const gaps = GAP * (field.markets.length - 1);
  // Every market gets the same number of rows, so block width shows how many labels it holds.
  let rows = 1;
  while (counts.reduce((sum, n) => sum + Math.ceil(n / rows), 0) * step + gaps > width && rows < 400) rows++;
  const blocks: Block[] = [];
  let start = 0, x = 0;
  field.markets.forEach((market, i) => {
    const cols = Math.max(1, Math.ceil(counts[i] / rows));
    blocks.push({ market, x, y: 0, w: cols * step, cols, rows, start, n: counts[i] });
    x += cols * step + GAP;
    start += counts[i];
  });
  return { blocks, height: HEAD + rows * step };
}

export function LabelFieldView({ field, impacted, stages, market, onPickMarket }: Props) {
  const wrap = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [width, setWidth] = useState(900);
  const [hover, setHover] = useState<{ x: number; y: number; text: string } | null>(null);
  const [theme, setTheme] = useState(0);

  const lit = useMemo(() => new Set(impacted), [impacted]);
  const step = width < 560 ? 5 : 6;
  const { blocks, height } = useMemo(() => layoutBlocks(field, width, step), [field, width, step]);
  const affectedByMarket = useMemo(() => {
    const out = new Map<string, number>();
    field.ids.forEach((id, i) => { if (lit.has(id)) out.set(field.markets[field.market[i]], (out.get(field.markets[field.market[i]]) ?? 0) + 1); });
    return out;
  }, [field, lit]);

  useEffect(() => {
    const el = wrap.current; if (!el) return;
    const ro = new ResizeObserver(() => setWidth(Math.max(280, Math.floor(el.clientWidth))));
    ro.observe(el); setWidth(Math.max(280, Math.floor(el.clientWidth)));
    return () => ro.disconnect();
  }, []);
  useEffect(() => {  // repaint when the theme changes
    const bump = () => setTheme((t) => t + 1);
    const mo = new MutationObserver(bump); mo.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    const mq = window.matchMedia("(prefers-color-scheme: dark)"); mq.addEventListener("change", bump);
    return () => { mo.disconnect(); mq.removeEventListener("change", bump); };
  }, []);

  useEffect(() => {
    const cv = canvas.current; if (!cv) return;
    const dpr = window.devicePixelRatio || 1;
    cv.width = width * dpr; cv.height = height * dpr; cv.style.height = `${height}px`;
    const ctx = cv.getContext("2d")!;
    const css = getComputedStyle(document.documentElement);
    const color = (v: string) => css.getPropertyValue(v).trim();
    const idle = color("--dot-idle");
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const litIdx: number[] = [];
    field.ids.forEach((id, i) => { if (lit.has(id)) litIdx.push(i); });

    const pos = (i: number) => {
      const b = blocks.find((bb) => i >= bb.start && i < bb.start + bb.n)!;
      const k = i - b.start;
      return { b, x: b.x + (k % b.cols) * step + step / 2, y: b.y + HEAD + Math.floor(k / b.cols) * step + step / 2 };
    };
    const paint = (progress: number) => {
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, width, height);
      const dim = market ? 0.35 : 1;
      ctx.fillStyle = idle;
      for (const b of blocks) {
        ctx.globalAlpha = !market || b.market === market ? 1 : 0.4;
        for (let k = 0; k < b.n; k++) {
          ctx.fillRect(b.x + (k % b.cols) * step + 1, b.y + HEAD + Math.floor(k / b.cols) * step + 1, step - 3, step - 3);
        }
      }
      ctx.globalAlpha = 1;
      litIdx.forEach((i, order) => {
        const { b, x, y } = pos(i);
        const delay = litIdx.length > 400 ? 0 : (order / Math.max(litIdx.length, 1)) * 0.5;
        const t = Math.min(1, Math.max(0, (progress - delay) / 0.5));
        if (t <= 0) return;
        const stage = stages?.get(field.ids[i]) ?? "not_drafted";
        const c = color(STAGE_VAR[stage]);
        ctx.globalAlpha = (!market || b.market === market ? 1 : dim) * t;
        const r = (step * 0.62) * (0.4 + 0.6 * t);
        ctx.fillStyle = c; ctx.strokeStyle = c;
        if (stage === "blocking" || stage === "rejected") {         // squares, so it is not colour alone
          ctx.beginPath(); ctx.moveTo(x, y - r - 1); ctx.lineTo(x + r + 1, y); ctx.lineTo(x, y + r + 1); ctx.lineTo(x - r - 1, y); ctx.closePath(); ctx.fill();
        } else if (stage === "released") { ctx.lineWidth = 1.6; ctx.beginPath(); ctx.arc(x, y, r + 0.6, 0, 7); ctx.stroke(); }
        else { ctx.beginPath(); ctx.arc(x, y, r + 0.4, 0, 7); ctx.fill(); }
        if (t < 1 && litIdx.length <= 400) { ctx.globalAlpha = (1 - t) * 0.5; ctx.beginPath(); ctx.arc(x, y, r + 7 * t, 0, 7); ctx.stroke(); }
      });
      ctx.globalAlpha = 1;
    };
    if (reduce || litIdx.length === 0) { paint(1.5); return; }
    let raf = 0; const t0 = performance.now();
    const tick = (now: number) => { const p = Math.min((now - t0) / 900, 1.5); paint(p); if (p < 1.5) raf = requestAnimationFrame(tick); };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
    // the ignite animation plays when the set of lit labels or the layout changes, and on theme change
  }, [field, lit, stages, blocks, width, height, step, market, theme]);

  function onMove(e: React.PointerEvent) {
    const r = canvas.current!.getBoundingClientRect();
    const px = e.clientX - r.left, py = e.clientY - r.top;
    for (const b of blocks) {
      const lx = px - b.x, ly = py - b.y - HEAD;
      if (lx < 0 || ly < 0 || lx > b.cols * step) continue;
      const k = Math.floor(ly / step) * b.cols + Math.floor(lx / step);
      if (k < 0 || k >= b.n) continue;
      const i = b.start + k;
      const isLit = lit.has(field.ids[i]);
      const stage = stages?.get(field.ids[i]);
      setHover({ x: px, y: py, text: `${field.markets[field.market[i]]} · ${field.languages[field.language[i]]} · ${field.packaging_levels[field.packaging[i]]}${isLit ? ` · needs action${stage ? ` (${stage.replace("_", " ")})` : ""}` : ""}` });
      return;
    }
    setHover(null);
  }

  return (
    <div ref={wrap} className="lfield">
      <div style={{ position: "relative" }}>
        {blocks.map((b) => {
          const n = affectedByMarket.get(b.market) ?? 0;
          return (
            <button key={b.market} type="button" className={`lf-head${market === b.market ? " on" : ""}`}
              style={{ left: b.x, top: b.y, width: b.w }} aria-pressed={market === b.market}
              onClick={() => onPickMarket?.(market === b.market ? undefined : b.market)}
              aria-label={`${b.market}: ${b.n.toLocaleString()} labels, ${n.toLocaleString()} need action. ${market === b.market ? "Clear filter" : "Filter the table to this market"}`}>
              <strong>{b.market}</strong>
              <span className="num">{n > 0 ? <><b>{n.toLocaleString()}</b> of {b.n.toLocaleString()}</> : b.n.toLocaleString()}</span>
            </button>
          );
        })}
        <canvas ref={canvas} aria-hidden style={{ width: "100%", display: "block", touchAction: "pan-y" }} onPointerMove={onMove} onPointerLeave={() => setHover(null)} />
        {hover && <div className="lf-tip" style={{ left: Math.min(hover.x + 12, width - 220), top: hover.y + 16 }}>{hover.text}</div>}
      </div>
    </div>
  );
}

export function FieldLegend({ withStages }: { withStages: boolean }) {
  const items: [string, string][] = withStages
    ? [["--primary", "Needs action"], ["--agent", "Drafted and checked"], ["--danger", "Blocked or rejected"], ["--warn", "In review"], ["--ok", "Approved or released"]]
    : [["--primary", "Needs action"]];
  return (
    <ul className="lf-legend" aria-label="Legend">
      <li><i style={{ background: "var(--dot-idle)" }} />Not affected</li>
      {items.map(([v, l]) => <li key={l}><i style={{ background: `var(${v})` }} />{l}</li>)}
    </ul>
  );
}
