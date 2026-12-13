import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { App } from "../App";
import { Landing } from "../pages/Landing";
import { Term } from "../components/Term";
import { GLOSSARY } from "../lib/glossary";

// jsdom has no ResizeObserver, which the popover needs to place itself
globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} };

let me: { display_name: string; role: string } | null = null;
vi.mock("../lib/auth", () => ({
  useAuth: () => ({ me, loading: false, login: vi.fn(), logout: vi.fn() }),
  ApiError: class extends Error {},
}));

describe("Landing page", () => {
  it("says what the product does in plain words and lists the ten checks", () => {
    me = null;
    const { container } = render(<MemoryRouter><Landing /></MemoryRouter>);
    expect(screen.getByRole("heading", { level: 1 }).textContent).toMatch(/every label follows/i);
    expect(container.querySelectorAll(".lp-more ol li")).toHaveLength(10);
    expect(container.querySelectorAll(".lp-steps li .chip")).toHaveLength(6);   // every step says whether software or a person does it
    expect(container.querySelectorAll(".lp-steps li")).toHaveLength(6);
    expect(screen.getByText("Drafts prepared")).toBeInTheDocument();
    expect(screen.getByText("A working copy of each label with the proven corrections applied.")).toBeInTheDocument();
    expect(screen.getByText("A person approves the wording and signs with their password.")).toBeInTheDocument();
    expect(screen.queryByText("Corrected versions, many at a time.")).toBeNull();
    // every nav anchor points at a section that exists
    for (const a of screen.getByRole("navigation", { name: /on this page/i }).querySelectorAll("a")) {
      expect(document.getElementById(a.getAttribute("href")!.slice(1))).not.toBeNull();
    }
  });

  it("sends a visitor to the demo, and a signed-in person to their work", () => {
    me = null;
    const { unmount } = render(<MemoryRouter><Landing /></MemoryRouter>);
    expect(screen.getAllByRole("link", { name: /try the demo/i })[0]).toHaveAttribute("href", "/login");
    unmount();
    me = { display_name: "Eng", role: "labeling_engineer" };
    render(<MemoryRouter><Landing /></MemoryRouter>);
    expect(screen.getAllByRole("link", { name: /open your work/i })[0]).toHaveAttribute("href", "/");
  });

  it("sends the chosen demo role along with the visitor to sign-in", () => {
    me = null;
    render(<MemoryRouter><Landing /></MemoryRouter>);
    const link = screen.getByRole("link", { name: /QA reviewer/i });
    expect(link).toHaveAttribute("href", "/login");
  });

  it("shows tampering: editing entry 2 breaks every later entry, and undoing restores them", async () => {
    me = null;
    const { container } = render(<MemoryRouter><Landing /></MemoryRouter>);
    expect(container.querySelectorAll(".blk.bad")).toHaveLength(0);
    await userEvent.click(screen.getByRole("button", { name: "Edit entry 2" }));
    expect(container.querySelectorAll(".blk.bad")).toHaveLength(3);        // the edited entry and the two after it
    expect(screen.getByRole("status").textContent).toMatch(/3 entries no longer match/i);
    // regression: re-rendering must not drop the "seen" mark, or the cards fade out after the click
    expect(container.querySelectorAll(".blk[data-in]")).toHaveLength(4);
    await userEvent.click(screen.getByRole("button", { name: "Undo the edit" }));
    expect(container.querySelectorAll(".blk.bad")).toHaveLength(0);
  });

  it("explains every word it uses in the glossary", () => {
    me = null;
    render(<MemoryRouter><Landing /></MemoryRouter>);
    for (const g of Object.values(GLOSSARY)) expect(screen.getByText(g.plain)).toBeInTheDocument();
  });
});

describe("front door", () => {
  it("shows the explanation to a first visitor at the root, and sign-in for a deep link", () => {
    me = null;
    const { unmount } = render(<MemoryRouter initialEntries={["/"]}><App /></MemoryRouter>);
    expect(screen.getByRole("heading", { level: 1 }).textContent).toMatch(/every label follows/i);
    unmount();
    render(<MemoryRouter initialEntries={["/changes"]}><App /></MemoryRouter>);
    expect(screen.getByRole("heading", { name: "Sign in" })).toBeInTheDocument();
  });
});

describe("Term", () => {
  it("opens a plain explanation on activation", async () => {
    render(<Term id="gtin" />);
    await userEvent.click(screen.getByRole("button", { name: /GTIN: what does this mean/i }));
    expect(await screen.findByText(GLOSSARY.gtin.plain)).toBeInTheDocument();
  });
});
