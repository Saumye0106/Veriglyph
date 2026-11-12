import { describe, expect, it } from "vitest";
import { canonicalJson, parseAIs, sha256Hex, wordDiff } from "../lib/format";

describe("canonicalJson", () => {
  it("sorts keys and drops whitespace like the server does", () => {
    expect(canonicalJson({ b: 1, a: { d: [2, { z: 1, y: 2 }], c: "é" } })).toBe('{"a":{"c":"é","d":[2,{"y":2,"z":1}]},"b":1}');
  });
  it("hashes to the known SHA-256 of a fixed string", async () => {
    expect(await sha256Hex("abc")).toBe("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
  });
});

describe("wordDiff", () => {
  it("marks only the changed words", () => {
    const d = wordDiff("Store at 2 to 8 C", "Store at 4 to 8 C");
    expect(d.filter((p) => p.kind === "del").map((p) => p.text)).toEqual(["2"]);
    expect(d.filter((p) => p.kind === "add").map((p) => p.text)).toEqual(["4"]);
  });
  it("returns everything as same for equal text", () => {
    expect(wordDiff("a b", "a b").every((p) => p.kind === "same")).toBe(true);
  });
});

describe("parseAIs", () => {
  it("splits a UDI string into application identifiers", () => {
    expect(parseAIs("(01)0290(17)310328")).toEqual([{ ai: "01", value: "0290" }, { ai: "17", value: "310328" }]);
  });
});
