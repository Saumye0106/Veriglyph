import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ReviewPage } from "../pages/Review";

const idle = (data: unknown) => ({ data, isLoading: false, isError: false, error: null });

vi.mock("../lib/auth", () => ({ useAuth: () => ({ me: { display_name: "Rev", role: "qa_reviewer" } }), ApiError: class extends Error {} }));
vi.mock("../components/Checklist", () => ({ Checklist: () => null }));
vi.mock("../components/FixDialog", () => ({ FixDialog: () => null }));
vi.mock("../components/SignDialog", () => ({ SignDialog: () => null }));
vi.mock("../lib/toast", () => ({ useToast: () => ({ ok: vi.fn(), fail: vi.fn() }) }));
vi.mock("../lib/queries", () => ({
  CHANGE_STATE_KEYS: [],
  post: vi.fn(),
  useAct: () => ({ isPending: false, mutate: vi.fn() }),
  useChange: () => idle(undefined),
  useReview: () => idle({ id: "r1", change_event_id: "c1", status: "in_review", counts: {}, items: [{ id: "i1", status: "pending" }] }),
  useItem: () => idle({
    label: { market: "DE", language: "de", packaging_level: "unit" },
    version: { id: "v1", version_no: 2 },
    reasons: [], diff: { changes: [] }, check: { current: true, blocking: 0, findings: [] }, decision: null, status: "pending",
  }),
}));

describe("Review page decision copy", () => {
  it("tells a reviewer that they approve the wording and the software only checks it", () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter initialEntries={["/reviews/r1"]}><Routes><Route path="/reviews/:id" element={<ReviewPage />} /></Routes></MemoryRouter>
      </QueryClientProvider>,
    );
    expect(screen.getByText("You approve the label wording. The software only checks it.")).toBeInTheDocument();
  });
});
