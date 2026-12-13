import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";

vi.mock("../lib/auth", () => ({ useAuth: () => ({ me: null, login: vi.fn() }) }));

async function renderLogin(state?: { role: string }) {
  vi.resetModules();
  const { Login } = await import("../pages/Login");
  render(<MemoryRouter initialEntries={[{ pathname: "/login", state }]}><Login /></MemoryRouter>);
}

afterEach(() => vi.unstubAllEnvs());

describe("Login demo role guide", () => {
  it("lists the four working roles and defaults to the labeling engineer", async () => {
    vi.stubEnv("VITE_DEMO", "1");
    vi.stubEnv("VITE_DEMO_PASSWORD", "pw");
    await renderLogin();
    expect(screen.getByText(/prepares corrected drafts/)).toBeInTheDocument();
    expect(screen.getByText(/approves or rejects/)).toBeInTheDocument();
    expect(screen.getByText(/releases the package/)).toBeInTheDocument();
    expect(screen.getByText(/checks the record/)).toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toHaveValue("labeling_engineer@example.invalid");
  });
  it("starts on the role chosen on the welcome page", async () => {
    vi.stubEnv("VITE_DEMO", "1");
    vi.stubEnv("VITE_DEMO_PASSWORD", "pw");
    await renderLogin({ role: "qa_reviewer" });
    expect(screen.getByLabelText("Email")).toHaveValue("qa_reviewer@example.invalid");
    expect(screen.getByRole("radio", { name: /QA reviewer/ })).toBeChecked();
  });
  it("fills the email when another role is chosen", async () => {
    vi.stubEnv("VITE_DEMO", "1");
    await renderLogin();
    await userEvent.click(screen.getByRole("radio", { name: /QA reviewer/ }));
    expect(screen.getByLabelText("Email")).toHaveValue("qa_reviewer@example.invalid");
  });
  it("shows no role guide outside demo mode", async () => {
    vi.stubEnv("VITE_DEMO", "");
    await renderLogin();
    expect(screen.queryByText(/prepares corrected drafts/)).toBeNull();
    expect(screen.getByLabelText("Email")).toHaveValue("");
  });
});
