import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { TracePage } from "../pages/Trace";
import type { Trace } from "../api/types";

const trace: Trace = {
  version: { id: "v1", label_id: "l1", version_no: 2, state: "approved", market: "EU", language: "it", author: "Eng", created_at: "2026-11-21T06:10:00+00:00" },
  change: { id: "c1", type: "storage_changed", source_system: "mock_plm", source_record_id: "CHG-1" },
  check: { id: "k1", rule_base_hash: "a".repeat(64), started_at: "2026-11-21T06:10:00+00:00" },
  review: { request_id: "r1", item_id: "i1", status: "approved", release: null,
    decisions: [{ id: "d1", reviewer: "QA Person", outcome: "approved", meaning: "Reviewed and approved for release", comment: "Matches master", decided_at: "2026-11-21T06:11:00+00:00" }] },
  elements: [
    { element_key: "storage_c", element_type: "text", locale: "it", value: "5-40 C", findings: [],
      sources: [{ type: "product_field", name: "SYN.storage_c", value: "5-40 C", system: "mock_plm", record: "abc" }] },
    { element_key: "free_text", element_type: "text", locale: "it", value: "x", sources: [], findings: [{ rule: "R", severity: "major", message: "Does not match master", status: "open" }] },
  ],
  completeness: { elements: 2, with_source: 1, ratio: 0.5 },
};
vi.mock("../lib/queries", () => ({ useTrace: () => ({ isLoading: false, error: null, data: trace }) }));
vi.mock("../lib/toast", () => ({ useToast: () => ({ ok: vi.fn(), fail: vi.fn() }) }));

describe("TracePage", () => {
  it("shows each element's source, flags the unsourced one, and names the approver", () => {
    render(<MemoryRouter initialEntries={["/versions/v1/trace"]}><Routes><Route path="/versions/:id/trace" element={<TracePage />} /></Routes></MemoryRouter>);
    expect(screen.getByText(/SYN.storage_c = 5-40 C/)).toBeInTheDocument();
    expect(screen.getByText("No source linked")).toBeInTheDocument();
    expect(screen.getByText("Does not match master")).toBeInTheDocument();
    expect(screen.getByText(/approved by QA Person/)).toBeInTheDocument();
    expect(screen.getByText("1")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /PDF/ })).toBeInTheDocument();
  });
});
