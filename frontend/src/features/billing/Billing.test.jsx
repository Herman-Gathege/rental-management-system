// Billing search + pagination tests (Sprint 7.5 Group A).
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import Billing from "./Billing";
import { getCharges } from "../../api/charges";

vi.mock("../../context/PropertyContext", () => ({
  useProperty: () => ({ activeProperty: null }),
}));
vi.mock("../../api/charges", () => ({
  getCharges: vi.fn(),
  generateMonthlyCharges: vi.fn(),
}));

const page = (items, total) => ({ items, total, limit: 25, offset: 0 });

beforeEach(() => {
  vi.clearAllMocks();
  getCharges.mockResolvedValue(page([], 0));
});

describe("Billing (Group A)", () => {
  it("fetches the first server page on mount", async () => {
    render(<Billing />);
    await waitFor(() =>
      expect(getCharges).toHaveBeenCalledWith(null, null, null, 25, 0, null)
    );
  });

  it("passes the search term to the backend (full-dataset search)", async () => {
    getCharges.mockResolvedValue(
      page([{ id: "c1", tenant_name: "Alice", amount: 1000, amount_paid: 0, balance: 1000, due_date: "2026-01-01", status: "pending", charge_type: "rent" }], 1)
    );
    render(<Billing />);
    const input = await screen.findByPlaceholderText(/Search tenant/);
    await userEvent.type(input, "ali");
    await waitFor(() =>
      expect(getCharges).toHaveBeenCalledWith(null, null, null, 25, 0, "ali")
    );
  });

  it("resets to page 1 when the search changes", async () => {
    getCharges.mockResolvedValue(page([], 100));
    render(<Billing />);
    await waitFor(() => expect(getCharges).toHaveBeenCalledTimes(1));
    const input = await screen.findByPlaceholderText(/Search tenant/);
    await userEvent.type(input, "x");
    await waitFor(() => expect(getCharges).toHaveBeenCalledWith(null, null, null, 25, 0, "x"));
  });

  it("shows an empty state when there are no charges", async () => {
    render(<Billing />);
    expect(await screen.findByText("No charges yet.")).toBeInTheDocument();
  });

  it("shows the correct showing range", async () => {
    getCharges.mockResolvedValue(
      page([{ id: "c1", tenant_name: "Alice", amount: 1000, amount_paid: 0, balance: 1000, due_date: "2026-01-01", status: "pending", charge_type: "rent" }], 40)
    );
    render(<Billing />);
    expect(await screen.findByText(/Showing 1–25 of 40/)).toBeInTheDocument();
  });
});