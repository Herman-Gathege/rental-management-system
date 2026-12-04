// Payments search + pagination tests (Sprint 7.5 Group A).
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";

import Payments from "./Payments";
import { getPayments } from "../../api/payments";

vi.mock("../../context/PropertyContext", () => ({
  useProperty: () => ({ activeProperty: null }),
}));
vi.mock("../../context/AuthContext", () => ({
  useAuth: () => ({ user: { role: "LANDLORD" } }),
}));
vi.mock("../../api/payments", () => ({ getPayments: vi.fn() }));

const page = (items, total) => ({ items, total, limit: 25, offset: 0 });

const renderPayments = () =>
  render(
    <MemoryRouter>
      <Payments />
    </MemoryRouter>
  );

beforeEach(() => {
  vi.clearAllMocks();
  getPayments.mockResolvedValue(page([], 0));
});

describe("Payments (Group A)", () => {
  it("fetches the first server page on mount", async () => {
    renderPayments();
    await waitFor(() =>
      expect(getPayments).toHaveBeenCalledWith(null, null, null, 25, 0, null)
    );
  });

  it("passes the search term to the backend (full-dataset search)", async () => {
    getPayments.mockResolvedValue(
      page([{ id: "p1", tenant_name: "Bob", amount: 2000, payment_method: "mpesa", reference: "REF1", payment_date: "2026-01-01" }], 1)
    );
    renderPayments();
    const input = await screen.findByPlaceholderText(/Search tenant/);
    await userEvent.type(input, "ref");
    await waitFor(() =>
      expect(getPayments).toHaveBeenCalledWith(null, null, null, 25, 0, "ref")
    );
  });

  it("shows an empty state when there are no payments", async () => {
    renderPayments();
    expect(await screen.findByText("No payments recorded yet.")).toBeInTheDocument();
  });
});