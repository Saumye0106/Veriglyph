import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { RulesPage } from "../pages/Rules";
import type { RuleProposal } from "../api/types";

let me = { id: "u-reg", display_name: "Reg", role: "regulatory" };
let proposals: RuleProposal[] = [];
vi.mock("../lib/auth", () => ({ useAuth: () => ({ me, reauth: vi.fn() }), ApiError: class extends Error {} }));
vi.mock("../lib/toast", () => ({ useToast: () => ({ ok: vi.fn(), error: vi.fn() }) }));
vi.mock("../lib/queries", () => ({
  useRules: () => ({ isLoading: false, data: [{ code: "HARD.storage_range_mismatch", title: "Storage range", kind: "hard", check_type: "x", versions: 2, current: { severity: "critical" } }] }),
  useProposals: () => ({ data: proposals }),
  useRuleHistory: () => ({ isLoading: false, data: { versions: [] } }),
  useAct: () => ({ mutateAsync: vi.fn(), isPending: false }),
  post: vi.fn(),
}));

const proposal = (over: Partial<RuleProposal> = {}): RuleProposal => ({
  id: "p1", code: "HARD.storage_range_mismatch", status: "pending", reason: "advisory in this market", proposed_by: "u-other",
  proposed_at: "2026-11-01T00:00:00Z", severity: "minor", decided_by: null, decided_at: null, decision_comment: null, ...over,
});

describe("RulesPage", () => {
  it("lists the rules with the severity in force and how many versions exist", () => {
    proposals = [];
    render(<RulesPage />);
    expect(screen.getByText("HARD.storage_range_mismatch")).toBeInTheDocument();
    expect(screen.getByText("critical (blocks release)")).toBeInTheDocument();
    expect(screen.queryByText(/Waiting for a second person/)).toBeNull();
  });
  it("offers approval for someone else's proposal", () => {
    proposals = [proposal()];
    render(<RulesPage />);
    expect(screen.getByText(/Waiting for a second person \(1\)/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Approve" })).toBeInTheDocument();
  });
  it("does not let the proposer decide their own proposal", () => {
    proposals = [proposal({ proposed_by: "u-reg" })];
    render(<RulesPage />);
    expect(screen.queryByRole("button", { name: "Approve" })).toBeNull();
    expect(screen.getByText(/someone else decides/)).toBeInTheDocument();
  });
  it("shows an auditor the proposal but no buttons", () => {
    me = { id: "u-aud", display_name: "Aud", role: "auditor" };
    proposals = [proposal()];
    render(<RulesPage />);
    expect(screen.queryByRole("button", { name: "Approve" })).toBeNull();
    me = { id: "u-reg", display_name: "Reg", role: "regulatory" };
  });
});
