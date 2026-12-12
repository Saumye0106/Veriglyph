import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { DiffView } from "../components/DiffView";
import { FindingCard } from "../components/FindingCard";
import { SignDialog } from "../components/SignDialog";
import { layoutBlocks } from "../components/LabelField";
import { PipelineRail } from "../components/PipelineRail";
import type { Change, Finding, Progress } from "../api/types";

vi.mock("../lib/auth", () => ({
  useAuth: () => ({ me: { display_name: "Demo QA", role: "qa_reviewer" }, reauth: vi.fn().mockResolvedValue(undefined) }),
  ApiError: class extends Error {},
}));

const finding = (over: Partial<Finding> = {}): Finding => ({
  id: "1", rule_code: "R-1", rule_version_no: 1, severity: "major", status: "open", kind: "x", blocking: true, message: "Storage range is wrong",
  expected: "2 to 8 C", found: "2 to 9 C", suggested_fix: null, citation_doc: "Synthetic standard", citation_clause: "4.2", citation_version: null, ...over,
});

describe("DiffView", () => {
  it("shows struck and inserted words", () => {
    const { container } = render(<DiffView changes={[{ element_key: "storage", change: "changed", before: "Keep at 2 C", after: "Keep at 4 C" }]} />);
    expect(container.querySelector("del")?.textContent).toBe("2");
    expect(container.querySelector("ins")?.textContent).toBe("4");
  });
  it("shows UDI segments and flags the changed one", () => {
    render(<DiffView changes={[{ element_key: "udi", change: "changed", before: "(01)111(17)300101", after: "(01)111(17)310101" }]} />);
    expect(screen.getByText("changed")).toBeInTheDocument();
    expect(screen.getByText(/Expires/)).toBeInTheDocument();
  });
  it("explains an empty diff", () => {
    render(<DiffView changes={[]} />);
    expect(screen.getByText(/text is the same/)).toBeInTheDocument();
  });
});

describe("FindingCard", () => {
  it("always shows the citation", () => {
    render(<FindingCard f={finding()} />);
    expect(screen.getByText(/Synthetic standard, 4.2/)).toBeInTheDocument();
  });
  it("says so when the clause is not verified", () => {
    render(<FindingCard f={finding({ citation_clause: "TODO(verify)" })} />);
    expect(screen.getByText(/Source clause not yet verified/)).toBeInTheDocument();
    expect(screen.queryByText(/TODO/)).not.toBeInTheDocument();
  });
});

describe("SignDialog", () => {
  const open = (onSign = vi.fn().mockResolvedValue(undefined), extra = {}) =>
    render(<SignDialog open onOpenChange={() => {}} title="Reject" summary="s" confirmLabel="Sign" meanings={["Reviewed"]} onSign={onSign} {...extra} />);
  it("needs a password before it can sign", async () => {
    const onSign = vi.fn().mockResolvedValue(undefined);
    open(onSign);
    const btn = screen.getByRole("button", { name: "Sign" });
    expect(btn).toBeDisabled();
    await userEvent.type(screen.getByLabelText(/Confirm with your password/), "pw");
    expect(btn).toBeEnabled();
    await userEvent.click(btn);
    expect(onSign).toHaveBeenCalledWith(expect.objectContaining({ meaning: "Reviewed" }));
  });
  it("needs a reason when one is required", async () => {
    open(undefined, { commentRequired: true });
    await userEvent.type(screen.getByLabelText(/Confirm with your password/), "pw");
    expect(screen.getByRole("button", { name: "Sign" })).toBeDisabled();
    await userEvent.type(screen.getByLabelText(/Reason/), "wrong range");
    expect(screen.getByRole("button", { name: "Sign" })).toBeEnabled();
  });
});

describe("layoutBlocks", () => {
  it("gives every market the same height and fits the width", () => {
    const field = { markets: ["A", "B"], languages: [], packaging_levels: [], ids: Array.from({ length: 300 }, (_, i) => String(i)),
      market: Array.from({ length: 300 }, (_, i) => (i < 200 ? 0 : 1)), language: [], packaging: [] };
    const { blocks } = layoutBlocks(field, 400, 6);
    expect(blocks[0].rows).toBe(blocks[1].rows);
    expect(blocks[1].x + blocks[1].w).toBeLessThanOrEqual(400);
    expect(blocks[0].w).toBeGreaterThan(blocks[1].w);
  });
});

describe("PipelineRail", () => {
  const change = { status: "analyzed" } as unknown as Change;
  const progress = { impacted: 10, drafted: 2 } as unknown as Progress;
  it("shows the owner of each step and who it is waiting for", () => {
    const { rerender } = render(<PipelineRail change={change} progress={progress} role="admin" />);
    expect(screen.getByText("Waiting for a labeling engineer")).toBeInTheDocument();
    expect(screen.getByText("Labeling engineer")).toBeInTheDocument();
    expect(screen.getByText("QA reviewer")).toBeInTheDocument();
    rerender(<PipelineRail change={change} progress={progress} role="labeling_engineer" />);
    expect(screen.queryByText(/Waiting for a/)).toBeNull();
  });
});
