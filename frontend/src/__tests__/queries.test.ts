import { beforeEach, describe, expect, it, vi } from "vitest";

const calls: { path: string; params?: Record<string, unknown> }[] = [];
let respond: (path: string, params?: Record<string, unknown>) => unknown = () => ({});
vi.mock("../api/client", () => ({
  api: vi.fn(async (path: string, init?: { params?: Record<string, unknown> }) => { calls.push({ path, params: init?.params }); return respond(path, init?.params); }),
}));
import { fetchDraftVersionIds, fetchReview } from "../lib/queries";

beforeEach(() => { calls.length = 0; });

describe("fetchReview", () => {
  it("reads every page so a large review is not cut at the first 500 labels", async () => {
    respond = (_p, params) => params?.cursor
      ? { id: "r", status: "open", counts: {}, items: [{ id: "c" }], next_cursor: null }
      : { id: "r", status: "open", counts: {}, items: [{ id: "a" }, { id: "b" }], next_cursor: "cur1" };
    const r = await fetchReview("r");
    expect(r.items.map((i) => i.id)).toEqual(["a", "b", "c"]);
    expect(calls).toHaveLength(2);
    expect(calls[1].params?.cursor).toBe("cur1");
  });
});

describe("fetchDraftVersionIds", () => {
  it("collects draft versions across pages and asks only for drafted labels", async () => {
    respond = (_p, params) => params?.cursor
      ? { items: [{ work: { version_id: "v3" } }], next_cursor: null }
      : { items: [{ work: { version_id: "v1" } }, { work: null }, { work: { version_id: "v2" } }], next_cursor: "n" };
    expect(await fetchDraftVersionIds("chg")).toEqual(["v1", "v2", "v3"]);
    expect(calls.every((c) => c.params?.stage === "drafted")).toBe(true);
  });
});
