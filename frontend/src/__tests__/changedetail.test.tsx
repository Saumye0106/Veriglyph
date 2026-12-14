import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ChangeDetail } from "../pages/ChangeDetail";

const toast = { ok: vi.fn(), fail: vi.fn() };
const post = vi.fn();
let role = "labeling_engineer";
let changeStatus = "analyzed";
let impactItems: unknown[] = [];
let dismissedList: unknown[] = [];
let progress = { impacted: 120, drafted: 20, blocking: 0, in_review: 0, approved: 0, released: 0, rejected: 0 };

const idle = (data: unknown) => ({ data, isLoading: false, isError: false, isSuccess: true, error: null });
const act = () => ({ isPending: false, mutate: vi.fn() });

vi.mock("../lib/auth", () => ({ useAuth: () => ({ me: { display_name: "Eng", role } }), ApiError: class extends Error {} }));
vi.mock("../lib/toast", () => ({ useToast: () => toast }));
vi.mock("../api/client", () => ({ api: vi.fn(async () => ({ items: [], total: 0 })) }));
vi.mock("../lib/queries", () => ({
  CHANGE_STATE_KEYS: [],
  post: (...a: unknown[]) => post(...a),
  fetchDraftVersionIds: vi.fn(),
  useAct: () => act(),
  useChange: () => idle({ id: "c1", type: "storage_changed", status: changeStatus, source_system: "PLM", source_record_id: "CHG-0003", received_at: "2026-01-01T00:00:00Z", payload: { changed: [] } }),
  useProgress: () => idle(progress),
  useImpactIds: () => idle([]),
  useFixes: () => idle(undefined),
  useActivity: () => idle({ agents: [] }),
  useLabelField: () => idle(undefined),
  useReviewsFor: () => idle([]),
  useDismissed: () => idle(dismissedList),
  useImpact: () => ({ ...idle({ pages: [{ items: impactItems, total: impactItems.length }] }), hasNextPage: false, fetchNextPage: vi.fn(), isFetchingNextPage: false }),
}));

const batch = (o: Record<string, number>) => ({ created: 50, with_blocking: 0, remaining: 0, version_ids: [], corrected: 0, needs_person: 0, ...o });

function renderPage() {
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={["/changes/c1"]}><Routes><Route path="/changes/:id" element={<ChangeDetail />} /></Routes></MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("ChangeDetail prepare button", () => {
  beforeEach(() => { vi.clearAllMocks(); impactItems = []; dismissedList = []; role = "labeling_engineer"; changeStatus = "analyzed"; progress = { impacted: 120, drafted: 20, blocking: 0, in_review: 0, approved: 0, released: 0, rejected: 0 }; });

  it("labels the button 'Prepare corrected drafts' for an engineer and shows 'N corrected, M need your edit'", async () => {
    post.mockResolvedValueOnce(batch({ remaining: 50, corrected: 40, needs_person: 10 }))
      .mockResolvedValueOnce(batch({ corrected: 30, needs_person: 20 }));
    renderPage();
    await userEvent.click(await screen.findByRole("button", { name: "Prepare 100 corrected drafts" }));
    await waitFor(() => expect(toast.ok).toHaveBeenCalledWith("70 corrected automatically, 30 need your edit."));
    expect(post).toHaveBeenCalledTimes(2);
  });

  it("shows the change id and its own label count after analysis, with one line saying what the count means", async () => {
    progress = { ...progress, impacted: 30 };
    renderPage();
    expect(await screen.findByText("CHG-0003 · 30 labels")).toBeInTheDocument();
    expect(screen.getByText("Labels whose approved version links to the changed item.")).toBeInTheDocument();
  });

  it("explains blocked drafts to a reviewer who has nothing to review yet", async () => {
    progress = { ...progress, impacted: 30, drafted: 30, blocking: 19 };
    role = "qa_reviewer";
    renderPage();
    expect(await screen.findByText(/19 drafts cannot go to review yet/)).toBeInTheDocument();
    expect(screen.getByText(/nothing for you to review until then/)).toBeInTheDocument();
  });

  describe("marking a label not affected", () => {
    const row = { id: "i1", label_id: "l1", required_action: "Update storage", reason: "Linked field changed", origin: "deterministic", accepted: null, market: "KR", language: "ko", packaging_level: "box", stage: "blocking", work: { version_id: "v1", version_no: 2, state: "draft", findings: 1, blocking: 1 } };

    it("is offered to regulatory, and not to the engineer who prepares the drafts", async () => {
      impactItems = [row];
      role = "labeling_engineer";
      const { unmount } = renderPage();
      expect(await screen.findByRole("button", { name: "Fix" })).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: /Not affected/ })).toBeNull();
      unmount();
      role = "regulatory";
      renderPage();
      expect(await screen.findByRole("button", { name: /Not affected/ })).toBeInTheDocument();
    });

    it("needs a written reason before it sends anything, then names the label and the reason", async () => {
      impactItems = [row];
      role = "regulatory";
      post.mockResolvedValue({ status: "dismissed" });
      renderPage();
      await userEvent.click(await screen.findByRole("button", { name: /Not affected/ }));
      const confirm = await screen.findByRole("button", { name: "Mark not affected" });
      expect(confirm).toBeDisabled();
      await userEvent.type(screen.getByLabelText("Why is this label not affected?"), "too short");
      expect(confirm).toBeDisabled();
      await userEvent.type(screen.getByLabelText("Why is this label not affected?"), " and then a real reason");
      await userEvent.click(confirm);
      await waitFor(() => expect(post).toHaveBeenCalledWith("/changes/c1/impact/i1/dismiss", { reason: "too short and then a real reason" }));
    });

    it("says so when every affected label was marked not affected", async () => {
      dismissedList = [{ id: "i9", label_id: "l9", market: "JP", language: "ja", packaging_level: "box", reason: "Not shipped here", occurred_at: null, by: null }];
      role = "regulatory";
      renderPage();
      expect(await screen.findByText(/All 1 affected labels were marked not affected/)).toBeInTheDocument();
    });

    it("lists dismissed labels with the reason and who said so, with Put back only for regulatory or admin", async () => {
      dismissedList = [{ id: "i9", label_id: "l9", market: "JP", language: "ja", packaging_level: "box", reason: "Not shipped to this market", occurred_at: "2026-01-02T00:00:00Z", by: "reg@example.invalid" }];
      role = "qa_reviewer";
      const { unmount } = renderPage();
      expect(await screen.findByText("Not shipped to this market")).toBeInTheDocument();
      expect(screen.getByText("reg@example.invalid")).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: /Put back/ })).toBeNull();
      unmount();
      role = "regulatory";
      renderPage();
      expect(await screen.findByRole("button", { name: /Put back/ })).toBeInTheDocument();
    });
  });
});
