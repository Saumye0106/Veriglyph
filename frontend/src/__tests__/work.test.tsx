import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { OriginChip } from "../components/ui";
import { WorkPage } from "../pages/Work";
import type { Task } from "../api/types";

let tasks: Task[] = [];
let totals: Record<string, number> | undefined;
vi.mock("../lib/auth", () => ({ useAuth: () => ({ me: { display_name: "Eng", role: "labeling_engineer" } }), ApiError: class extends Error {} }));
vi.mock("../lib/queries", () => ({ useWork: () => ({ isLoading: false, isError: false, data: { role: "labeling_engineer", tasks, totals } }) }));

const task = (over: Partial<Task>): Task => ({ kind: "fix_blocking", change_id: "c1", change_type: "storage_changed", source_record_id: "CHG-1", count: 3, ...over });

describe("OriginChip", () => {
  it("says whether software or a person acted, and the job", () => {
    render(<><OriginChip origin="agent" agent={1} /><OriginChip origin="agent" agent={2} /><OriginChip origin="human" /></>);
    expect(screen.getByText("Software · finds labels")).toBeInTheDocument();
    expect(screen.getByText("Software · checks")).toBeInTheDocument();
    expect(screen.getByText("Person")).toBeInTheDocument();
  });
});

describe("WorkPage", () => {
  it("leads with the first task and links it to where the work happens", () => {
    tasks = [task({ kind: "decide", review_id: "r1", count: 2 }), task({ kind: "prepare_drafts", count: 5 })];
    render(<MemoryRouter><WorkPage /></MemoryRouter>);
    expect(screen.getByText("Next up")).toBeInTheDocument();
    expect(screen.getByText("Decide on 2 labels").closest("a")).toHaveAttribute("href", "/reviews/r1");
    expect(screen.getByText("5 labels without a draft").closest("a")).toHaveAttribute("href", "/changes/c1");
  });
  it("says how many more are waiting than are listed", () => {
    tasks = [task({ kind: "run_impact", count: 1 })];
    totals = { run_impact: 975 };
    render(<MemoryRouter><WorkPage /></MemoryRouter>);
    expect(screen.getByText(/974 more changes to analyze/)).toBeInTheDocument();
    totals = undefined;
  });
  it("says so when nothing is waiting", () => {
    tasks = [];
    render(<MemoryRouter><WorkPage /></MemoryRouter>);
    expect(screen.getByText("Nothing is waiting for you")).toBeInTheDocument();
  });
});
