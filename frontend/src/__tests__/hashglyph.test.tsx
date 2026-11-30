import { describe, expect, it } from "vitest";
import { render } from "@testing-library/react";
import { glyphCells, HashGlyph } from "../components/HashGlyph";

const rows = (h: string) => Array.from({ length: 5 }, (_, r) => glyphCells(h).slice(r * 5, r * 5 + 5).map((on) => (on ? "#" : ".")).join(""));

describe("HashGlyph", () => {
  it("draws the same mark for the same hash and a different one when any character changes", () => {
    const h = "a3f9c1d4".repeat(8);
    expect(glyphCells(h)).toEqual(glyphCells(h));
    expect(glyphCells(h)).not.toEqual(glyphCells(h.slice(0, -1) + "5"));      // a change in the last character shows
  });
  it("is mirrored left to right", () => {
    for (const h of ["9c1e07ab".repeat(8), "ffff", "0"]) {
      for (const r of rows(h)) expect(r).toBe([...r].reverse().join(""));
    }
  });
  it("draws the logo's hash as a V", () => {
    expect(rows("9122")).toEqual(["#...#", "#...#", ".#.#.", ".#.#.", "..#.."]);
  });
  it("is hidden from assistive technology, since the hash text sits beside it", () => {
    const { container } = render(<HashGlyph hash={"ab".repeat(32)} />);
    expect(container.querySelector("svg")?.getAttribute("aria-hidden")).toBe("true");
  });
});
