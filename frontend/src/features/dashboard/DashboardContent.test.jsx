// DashboardContent regression + behaviour tests (Sprint 7.5).
//
// The production defect: DashboardContent called getOwnerSummary() and
// getFinanceRecentPayments() without importing them, so the effect threw a
// ReferenceError that was swallowed by the try/catch and surfaced as the
// generic "Could not load your dashboard." message. These tests fail if that
// import regresses (the component would throw before rendering / the summary
// function would never be called).
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

import DashboardContent from "./DashboardContent";
import { getOwnerSummary, getFinanceRecentPayments } from "../../api/dashboard";
import { getCharges } from "../../api/charges";
import { getTicketMetrics } from "../../api/ticketMetrics";

const mockUser = { email: "owner@example.com", role: "LANDLORD" };

let mockActiveProperty = null;

vi.mock("../../context/AuthContext", () => ({
  useAuth: () => ({ user: mockUser }),
}));
vi.mock("../../context/PropertyContext", () => ({
  useProperty: () => ({ activeProperty: mockActiveProperty }),
}));
vi.mock("../../api/dashboard", () => ({
  getOwnerSummary: vi.fn(),
  getFinanceRecentPayments: vi.fn(),
}));
vi.mock("../../api/charges", () => ({ getCharges: vi.fn() }));
vi.mock("../../api/ticketMetrics", () => ({ getTicketMetrics: vi.fn() }));
// Child cards fetch their own data; stub them so they don't hit the network.
vi.mock("../../components/ui/NotificationsCard", () => ({
  default: () => <div>NotificationsCard</div>,
}));
vi.mock("../../components/ui/TicketsSummaryCard", () => ({
  default: () => <div>TicketsSummaryCard</div>,
}));

const summary = {
  properties: 3,
  units: 12,
  occupied_units: 9,
  vacant_units: 3,
  active_leases: 9,
  tenants: 9,
  expected_rent: 300000,
  total_collected: 200000,
  outstanding_balance: 100000,
  deposits_expected: 50000,
  deposits_collected: 40000,
};

const renderDash = () =>
  render(
    <MemoryRouter>
      <DashboardContent roleLabel="Landlord" />
    </MemoryRouter>
  );

beforeEach(() => {
  vi.clearAllMocks();
  mockActiveProperty = null;
  getOwnerSummary.mockResolvedValue(summary);
  getFinanceRecentPayments.mockResolvedValue([]);
  getCharges.mockResolvedValue([]);
  getTicketMetrics.mockResolvedValue(null);
});

describe("DashboardContent — production regression", () => {
  it("imports and calls getOwnerSummary so the dashboard loads real data", async () => {
    renderDash();
    await waitFor(() => expect(getOwnerSummary).toHaveBeenCalledWith(null));
    expect(await screen.findByText(/Welcome/)).toBeInTheDocument();
    // Summary cards rendered from real figures.
    expect(screen.getAllByText("Expected Rent").length).toBeGreaterThan(0);
    expect(screen.getAllByText(/300,000/).length).toBeGreaterThan(0);
    // No error banner.
    expect(screen.queryByText("Could not load your dashboard.")).not.toBeInTheDocument();
  });

  it("shows the generic error only when the summary request rejects", async () => {
    getOwnerSummary.mockRejectedValue(new Error("boom"));
    renderDash();
    expect(await screen.findByText("Could not load your dashboard.")).toBeInTheDocument();
  });

  it("renders empty dashboard data without crashing", async () => {
    getOwnerSummary.mockResolvedValue({
      properties: 0, units: 0, occupied_units: 0, vacant_units: 0,
      active_leases: 0, tenants: 0, expected_rent: 0, total_collected: 0,
      outstanding_balance: 0, deposits_expected: 0, deposits_collected: 0,
    });
    renderDash();
    expect(await screen.findByText("No outstanding rent.")).toBeInTheDocument();
    expect(screen.getAllByText("0").length).toBeGreaterThan(0);
  });

  it("tolerates missing/null optional fields", async () => {
    getOwnerSummary.mockResolvedValue({ properties: 1 });
    getCharges.mockResolvedValue(undefined);
    renderDash();
    await waitFor(() => expect(getOwnerSummary).toHaveBeenCalled());
    expect(await screen.findByText(/Welcome/)).toBeInTheDocument();
  });
});

describe("DashboardContent — property scoping", () => {
  it("requests all properties when none is selected", async () => {
    renderDash();
    await waitFor(() => expect(getOwnerSummary).toHaveBeenCalledWith(null));
    expect(screen.getByText(/All Properties/)).toBeInTheDocument();
  });

  it("scopes the summary to the selected property", async () => {
    mockActiveProperty = { id: "prop-1", name: "Sunset Court" };
    renderDash();
    await waitFor(() => expect(getOwnerSummary).toHaveBeenCalledWith("prop-1"));
    expect(screen.getByText(/Viewing: Sunset Court/)).toBeInTheDocument();
  });
});

describe("DashboardContent — outstanding rent + performance", () => {
  it("lists only rent charges with a positive balance (deposits excluded)", async () => {
    getCharges.mockResolvedValue([
      { id: "c1", charge_type: "rent", balance: 5000, amount: 5000, tenant_name: "A", property_name: "P", unit_name: "U", status: "partial" },
      { id: "c2", charge_type: "deposit", balance: 5000, amount: 5000, tenant_name: "B", property_name: "P", unit_name: "U", status: "pending" },
      { id: "c3", charge_type: "rent", balance: 0, amount: 5000, tenant_name: "C", property_name: "P", unit_name: "U", status: "paid" },
    ]);
    renderDash();
    expect(await screen.findByText("A")).toBeInTheDocument();
    expect(screen.queryByText("B")).not.toBeInTheDocument();
    expect(screen.queryByText("C")).not.toBeInTheDocument();
  });

  it("renders property performance expected/collected/outstanding", async () => {
    renderDash();
    expect(await screen.findByText("Property Performance")).toBeInTheDocument();
    expect(screen.getAllByText("Expected Rent").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Collected").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Outstanding").length).toBeGreaterThan(0);
  });

  it("View action links to the dedicated outstanding-rent page", async () => {
    getCharges.mockResolvedValue([
      { id: "c1", charge_type: "rent", balance: 5000, amount: 5000, tenant_name: "A", property_name: "P", unit_name: "U", status: "partial" },
    ]);
    renderDash();
    const view = await screen.findByRole("link", { name: "View" });
    expect(view).toHaveAttribute("href", "/owner/outstanding-rent");
  });
});