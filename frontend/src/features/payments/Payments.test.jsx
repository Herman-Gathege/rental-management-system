// Payments search + pagination tests (Sprint 7.5 Group A) + Edit tests (Bundle 1).
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";

import Payments from "./Payments";
import { getPayments } from "../../api/payments";

vi.mock("../../context/PropertyContext", () => ({
  useProperty: () => ({ activeProperty: null }),
}));
vi.mock("../../api/payments", () => ({ getPayments: vi.fn() }));

const page = (items, total) => ({ items, total, limit: 25, offset: 0 });

const samplePayment = {
  id: "p1",
  tenant_name: "Bob",
  amount: 2000,
  payment_method: "mpesa",
  reference: "REF1",
  payment_date: "2026-01-01",
};

const renderPayments = (role = "LANDLORD") => {
  vi.mock("../../context/AuthContext", () => ({
    useAuth: () => ({ user: { role } }),
  }));
  return render(
    <MemoryRouter>
      <Payments />
    </MemoryRouter>
  );
};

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
    getPayments.mockResolvedValue(page([samplePayment], 1));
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

describe("Payments - Edit permissions (Bundle 1)", () => {
  beforeEach(() => {
    getPayments.mockResolvedValue(page([samplePayment], 1));
  });

  it("shows Actions column and Edit button for FINANCE role", async () => {
    renderPayments("FINANCE");
    await waitFor(() => screen.findByText("Bob"));
    expect(screen.getByText("Actions")).toBeInTheDocument();
    expect(screen.getByLabelText("Edit payment")).toBeInTheDocument();
  });

  it("shows Actions column and Edit button for LANDLORD role", async () => {
    renderPayments("LANDLORD");
    await waitFor(() => screen.findByText("Bob"));
    expect(screen.getByText("Actions")).toBeInTheDocument();
    expect(screen.getByLabelText("Edit payment")).toBeInTheDocument();
  });

  it("hides Actions column and Edit button for PROPERTY_MANAGER role", async () => {
    renderPayments("PROPERTY_MANAGER");
    await waitFor(() => screen.findByText("Bob"));
    expect(screen.queryByText("Actions")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Edit payment")).not.toBeInTheDocument();
  });

  it("hides Actions column and Edit button for TENANT role", async () => {
    renderPayments("TENANT");
    await waitFor(() => screen.findByText("Bob"));
    expect(screen.queryByText("Actions")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Edit payment")).not.toBeInTheDocument();
  });
});
