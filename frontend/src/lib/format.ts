const TYPE_LABELS: Record<string, string> = {
  gtin_changed: "Product barcode number (GTIN) changed",
  storage_changed: "Storage range changed",
  shelf_life_changed: "Shelf life changed",
  nrl_flag_changed: "Latex flag changed",
  product_renamed: "Product renamed",
  approved_text_revised: "Approved wording revised",
  approved_text_source_revised: "Source wording revised",
  required_symbols_revised: "Required symbols revised",
  manufacturer_address_changed: "Manufacturer address changed",
  ec_rep_changed: "EC representative changed",
};
export function changeTitle(type: string) {
  return TYPE_LABELS[type] ?? (type.charAt(0).toUpperCase() + type.slice(1).replaceAll("_", " "));
}

export const ROLE_LABELS: Record<string, string> = {
  admin: "Administrator", regulatory: "Regulatory affairs", labeling_engineer: "Labeling engineer",
  qa_reviewer: "QA reviewer", auditor: "Auditor",
};

export function iso(ts: string) { return ts.replace("T", " ").replace(/\.\d+/, "").replace(/(\+00:00|Z)$/, " UTC"); }
export function localTime(ts: string) { return new Date(ts).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }); }
export function shortHash(h: string, n = 8) { return h.slice(0, n); }
export const plural = (n: number, one: string, many = one + "s") => `${n.toLocaleString()} ${n === 1 ? one : many}`;

export function packagingLabel(p: string) { return { unit: "Unit", box: "Box", shipper: "Shipper" }[p] ?? p; }

/** Does the signed-in role have any of these? */
export const can = (role: string | undefined, ...roles: string[]) => !!role && roles.includes(role);

/** Split "(01)0290…(17)310328" into application identifier segments. */
export function parseAIs(data: string): { ai: string; value: string }[] {
  const out: { ai: string; value: string }[] = [];
  for (const m of data.matchAll(/\((\d{2,4})\)([^(]*)/g)) out.push({ ai: m[1], value: m[2] });
  return out;
}
export const AI_NAMES: Record<string, string> = { "01": "GTIN", "10": "Lot", "11": "Made", "17": "Expires", "21": "Serial" };

/** Word-level diff by longest common subsequence. Short strings only (label text). */
export function wordDiff(a: string, b: string): { text: string; kind: "same" | "del" | "add" }[] {
  const x = a.split(/(\s+)/), y = b.split(/(\s+)/);
  const dp = Array.from({ length: x.length + 1 }, () => new Array<number>(y.length + 1).fill(0));
  for (let i = x.length - 1; i >= 0; i--) for (let j = y.length - 1; j >= 0; j--)
    dp[i][j] = x[i] === y[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
  const out: { text: string; kind: "same" | "del" | "add" }[] = [];
  let i = 0, j = 0;
  while (i < x.length && j < y.length) {
    if (x[i] === y[j]) { out.push({ text: x[i], kind: "same" }); i++; j++; }
    else if (dp[i + 1][j] >= dp[i][j + 1]) out.push({ text: x[i++], kind: "del" });
    else out.push({ text: y[j++], kind: "add" });
  }
  while (i < x.length) out.push({ text: x[i++], kind: "del" });
  while (j < y.length) out.push({ text: y[j++], kind: "add" });
  return out;
}

/** Same bytes the server hashes: sorted keys, no spaces, non-ASCII left as is (Python's ensure_ascii=False). */
export function canonicalJson(value: unknown): string {
  if (Array.isArray(value)) return "[" + value.map(canonicalJson).join(",") + "]";
  if (value && typeof value === "object") {
    const o = value as Record<string, unknown>;
    return "{" + Object.keys(o).sort().map((k) => JSON.stringify(k) + ":" + canonicalJson(o[k])).join(",") + "}";
  }
  return JSON.stringify(value);
}
export async function sha256Hex(text: string): Promise<string> {
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
}
