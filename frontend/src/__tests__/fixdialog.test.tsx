import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { Fix } from "../api/types";

const posted: { path: string; body: unknown }[] = [];
let fixes: Fix[] = [];
vi.mock("../lib/queries", () => ({
  useFixes: () => ({ data: { version_id: "v1", fixes }, isLoading: false, error: null }),
  post: vi.fn(async (path: string, body: unknown) => { posted.push({ path, body }); return { version_id: "v2", version_no: 3, check: { check_run_id: "c", findings: 0, blocking: 0 } }; }),
}));
import { FixDialog } from "../components/FixDialog";

const fix = (over: Partial<Fix>): Fix => ({ finding_id: "f1", rule: "storage_range_mismatch", action: "set", element_key: "storage_c", value: "5-40 C", summary: "Set the storage range.", current: "2-8 C", ...over });
const show = (props: Partial<React.ComponentProps<typeof FixDialog>> = {}) =>
  render(<QueryClientProvider client={new QueryClient()}><FixDialog versionId="v1" label="US · en" onClose={() => {}} {...props} /></QueryClientProvider>);

beforeEach(() => { posted.length = 0; });

describe("FixDialog", () => {
  it("shows before and after and applies only the ticked fixes", async () => {
    fixes = [fix({}), fix({ finding_id: "f2", rule: "stale_approved_text", element_key: "text_single_use", value: "For single use only", current: "Single use" })];
    show();
    expect(screen.getByText("2-8 C")).toBeInTheDocument();
    expect(screen.getByText("5-40 C")).toBeInTheDocument();
    await userEvent.click(screen.getAllByRole("checkbox")[1]);          // untick the wording fix
    await userEvent.click(screen.getByRole("button", { name: /Apply and check again/ }));
    await waitFor(() => expect(posted).toHaveLength(1));
    expect(posted[0].path).toBe("/label-versions/v1/fix");
    expect(posted[0].body).toEqual({ finding_ids: ["f1"], edits: [] });
    expect(await screen.findByText(/New draft v3 checked/)).toBeInTheDocument();
    expect(screen.getByText(/No blocking findings/)).toBeInTheDocument();
  });

  it("sends typed edits for manual items, and only when they differ from what is there", async () => {
    fixes = [fix({ finding_id: "f3", rule: "expiry_invalid_date", action: "manual", element_key: "udi_barcode", value: null, current: "(17)310232", summary: "Correct the date." })];
    show();
    const apply = screen.getByRole("button", { name: /Apply and check again/ });
    expect(apply).toBeDisabled();                                       // nothing chosen, nothing typed
    const box = screen.getByRole("textbox");
    await userEvent.clear(box); await userEvent.type(box, "(17)310328");
    expect(apply).toBeEnabled();
    await userEvent.click(apply);
    await waitFor(() => expect(posted[0]?.body).toEqual({ finding_ids: [], edits: [{ element_key: "udi_barcode", value: "(17)310328" }] }));
  });

  it("hands the new draft to the caller so a rejected item can be replaced", async () => {
    fixes = [fix({})];
    const onApplied = vi.fn();
    show({ onApplied });
    await userEvent.click(screen.getByRole("button", { name: /Apply and check again/ }));
    await waitFor(() => expect(onApplied).toHaveBeenCalledWith(expect.objectContaining({ version_id: "v2" })));
  });
});
