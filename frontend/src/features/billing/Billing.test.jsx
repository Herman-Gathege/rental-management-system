// Billing search + pagination tests (Sprint 7.5 Group A) + Edit tests (Bundle 1).
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import Billing from "./Billing";
import { getCharges, generateMonthlyCharges } from "../../api/charges";

vi.mock("../../context/PropertyContext", () => ({
  useProperty: () => ({ activeProperty: null }),
}));
vi.mock("../../api/charges", () => ({
  getCharges: vi.fn(),
  generateMonthlyCharges: vi.fn(),
}));

const page = (items, total) => ({ items, total, limit: 25, offset: 0 });

const sampleCharge = {
  id: "c1",
  tenant_name: "Alice",
  unit_name: "A1",
  property_name: "Test Property",
  amount: 1000,
  amount_paid: 0,
  balance: 1000,
  due_date: "2026-01-01",
  status: "pending",
  charge_type: "rent",
};

const renderBilling = (role = "LANDLORD") => {
  vi.mock("../../context/AuthContext", () => ({
    useAuth: () => ({ user: { role } }),
  }));
  return render(<Billing />);
};

beforeEach(() => {
  vi.clearAllMocks();
  getCharges.mockResolvedValue(page([], 0));
  generateMonthlyCharges.mockResolvedValue({ message: "OK" });
});

describe("Billing (Group A)", () => {
  it("fetches the first server page on mount", async () => {
    renderBilling();
    await waitFor(() =>
      expect(getCharges).toHaveBeenCalledWith(null, null, null, 25, 0, null)
    );
  });

  it("passes the search term to the backend (full-dataset search)", async () => {
    getCharges.mockResolvedValue(page([sampleCharge], 1));
    renderBilling();
    const input = await screen.findByPlaceholderText(/Search tenant/);
    await userEvent.type(input, "ali");
    await waitFor(() =>
      expect(getCharges).toHaveBeenCalledWith(null, null, null, 25, 0, "ali")
    );
  });

  it("resets to page 1 when the search changes", async () => {
    getCharges.mockResolvedValue(page([], 100));
    renderBilling();
    await waitFor(() => expect(getCharges).toHaveBeenCalledTimes(1));
    const input = await screen.findByPlaceholderText(/Search tenant/);
    await userEvent.type(input, "x");
    await waitFor(() => expect(getCharges).toHaveBeenCalledWith(null, null, null, 25, 0, "x"));
  });

  it("shows an empty state when there are no charges", async () => {
    renderBilling();
    expect(await screen.findByText("No charges yet.")).toBeInTheDocument();
  });

  it("shows the correct showing range", async () => {
    getCharges.mockResolvedValue(page([sampleCharge], 40));
    renderBilling();
    expect(await screen.findByText(/Showing 1–25 of 40/)).toBeInTheDocument();
  });
});

describe("Billing - Edit permissions (Bundle 1)", () => {
  beforeEach(() => {
    getCharges.mockResolvedValue(page([sampleCharge], 1));
  });

  it("shows Actions column and Edit button for FINANCE role", async () => {
    renderBilling("FINANCE");
    await waitFor(() => screen.findByText("Alice"));
    expect(screen.getByText("Actions")).toBeInTheDocument();
    expect(screen.getByText("Edit")).toBeInTheDocument();
  });

  it("shows Actions column and Edit button for LANDLORD role", async () => {
    renderBilling("LANDLORD");
    await waitFor(() => screen.findByText("Alice"));
    expect(screen.getByText("Actions")).toBeInTheDocument();
    expect(screen.getByText("Edit")).toBeInTheDocument();
  });

  it("hides Actions column and Edit button for PROPERTY_MANAGER role", async () => {
    renderBilling("PROPERTY_MANAGER");
    await waitFor(() => screen.findByText("Alice"));
    expect(screen.queryByText("Actions")).not.toBeInTheDocument();
    expect(screen.queryByText("Edit")).not.toBeInTheDocument();
  });

  it("hides Actions column and Edit button for TENANT role", async () => {
    renderBilling("TENANT");
    await waitFor(() => screen.findByText("Alice"));
    expect(screen.queryByText("Actions")).not.toBeInTheDocument();
    expect(screen.queryByText("Edit")).not.toBeInTheDocument();
  });
});
