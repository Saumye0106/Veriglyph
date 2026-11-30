import { useMemo } from "react";

/** The 5x5 mark for a hash: 15 bits from the hash fill the left three columns, mirrored to the right. Same hash,
 *  same mark, so a changed entry is visible at a glance. It sits beside the hash text and adds no information of
 *  its own (aria-hidden); it is a hallmark, not an identifier. */
const nibble = (ch: string) => (/[0-9a-f]/i.test(ch) ? parseInt(ch, 16) : ch.charCodeAt(0) % 16);

export function glyphCells(hash: string): boolean[] {
  const src = hash || "0";
  const bits: boolean[] = Array(15).fill(false);
  if (src.length <= 16) {                                   // short strings are drawn as they are (the logo's "9122")
    for (let i = 0; i < 15; i++) bits[i] = ((nibble(src[Math.floor(i / 4) % src.length]) >> (3 - (i % 4))) & 1) === 1;
  } else {                                                  // a full hash is folded over the 15 cells, so every character counts
    let k = 0;
    for (const ch of src) for (let b = 3; b >= 0; b--, k++) bits[k % 15] = bits[k % 15] !== (((nibble(ch) >> b) & 1) === 1);
  }
  const out: boolean[] = [];
  for (let row = 0; row < 5; row++) {
    const [a, b, c] = bits.slice(row * 3, row * 3 + 3);          // columns 0, 1, 2; then mirrored
    out.push(a, b, c, b, a);
  }
  return out;
}

export function HashGlyph({ hash, size = 18, stamp = false, delay = 0 }: { hash: string; size?: number; stamp?: boolean; delay?: number }) {
  const cells = useMemo(() => glyphCells(hash), [hash]);
  let n = 0;
  return (
    <svg className={`glyph${stamp ? " stamp" : ""}`} width={size} height={size} viewBox="0 0 5 5" aria-hidden focusable="false"
         style={{ ["--d" as string]: `${delay}ms` }}>
      {cells.map((on, i) => on && (
        <rect key={i} x={i % 5 + 0.06} y={Math.floor(i / 5) + 0.06} width={0.88} height={0.88} rx={0.14}
              style={{ ["--i" as string]: n++ }} />
      ))}
    </svg>
  );
}
