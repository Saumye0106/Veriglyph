import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import postcss from "postcss";

// landing.css is bundled with the whole app, so a bare class like .demo or .card would restyle other pages
// (it once broke the sign-in page). Every rule must sit under .lp, or be a keyframe step.
describe("landing.css", () => {
  it("scopes every selector to the welcome page", () => {
    const root = postcss.parse(readFileSync(resolve(process.cwd(), "src/pages/landing.css"), "utf8"));
    const loose: string[] = [];
    root.walkRules((r) => {
      if (r.parent?.type === "atrule" && /keyframes/.test((r.parent as postcss.AtRule).name)) return;
      for (const s of r.selectors) if (!/^(\.lp\b|:root)/.test(s)) loose.push(s);
    });
    expect(loose).toEqual([]);
  });
});
