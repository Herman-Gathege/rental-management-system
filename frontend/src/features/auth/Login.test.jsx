// Login tests (Sprint 7.5 Group F).
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import Login from "./Login";

const login = vi.fn();
const navigate = vi.fn();
let searchParams = new URLSearchParams();

vi.mock("../../context/AuthContext", () => ({ useAuth: () => ({ login }) }));
vi.mock("react-router-dom", () => ({
  useNavigate: () => navigate,
  useSearchParams: () => [searchParams],
}));
vi.mock("../../components/SEO", () => ({ default: () => null }));

beforeEach(() => {
  vi.clearAllMocks();
  searchParams = new URLSearchParams();
});

describe("Login (Group F)", () => {
  it("submits credentials and navigates to /dashboard on success", async () => {
    login.mockResolvedValue({ id: "u1" });
    render(<Login />);
    await userEvent.type(screen.getByPlaceholderText("Email"), "a@b.com");
    await userEvent.type(screen.getByPlaceholderText("Password"), "secret");
    await userEvent.click(screen.getByRole("button", { name: "Login" }));
    await waitFor(() => expect(login).toHaveBeenCalledWith("a@b.com", "secret"));
    await waitFor(() => expect(navigate).toHaveBeenCalledWith("/dashboard"));
  });

  it("shows an inline error on failure (no alert)", async () => {
    login.mockRejectedValue({ response: { data: { detail: "Invalid credentials" } } });
    render(<Login />);
    await userEvent.type(screen.getByPlaceholderText("Email"), "a@b.com");
    await userEvent.type(screen.getByPlaceholderText("Password"), "bad");
    await userEvent.click(screen.getByRole("button", { name: "Login" }));
    expect(await screen.findByText("Invalid credentials")).toBeInTheDocument();
  });

  it("shows a loading state while submitting", async () => {
    login.mockReturnValue(new Promise(() => {})); // never resolves
    render(<Login />);
    await userEvent.type(screen.getByPlaceholderText("Email"), "a@b.com");
    await userEvent.type(screen.getByPlaceholderText("Password"), "secret");
    await userEvent.click(screen.getByRole("button", { name: "Login" }));
    expect(await screen.findByRole("button", { name: /Signing in/ })).toBeDisabled();
  });

  it("shows a session-expired message when redirected after expiry", () => {
    searchParams = new URLSearchParams("session=expired");
    render(<Login />);
    expect(screen.getByText(/Your session expired/)).toBeInTheDocument();
  });
});