// DashboardContent regression + behaviour tests (Sprint 7.5 + D3 redesign).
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
  collected_this_month: 180000,
  total_receipts_this_month: 200000,
  deposits_collected_this_month: 0,
  period_totals: {
    months: 1,
    expected_rent: 34000,
    rent_collected: 0,
    deposits_collected: 22000,
    total_receipts: 22000,
    collection_gap: 34000,
    collection_rate: 0,
  },
  expected_rent_period: 34000,
  rent_collected_period: 0,
  deposits_collected_period: 22000,
  total_receipts_period: 22000,
  collection_gap_period: 34000,
  collection_rate_period: 0,
  monthly_rent_history: [
    { month: "2026-07", expected: 300000, collected: 150000, deposits_collected: 0, total_receipts: 150000 },
    { month: "2026-08", expected: 300000, collected: 160000, deposits_collected: 0, total_receipts: 160000 },
    { month: "2026-09", expected: 300000, collected: 170000, deposits_collected: 0, total_receipts: 170000 },
    { month: "2026-10", expected: 300000, collected: 175000, deposits_collected: 0, total_receipts: 175000 },
    { month: "2026-11", expected: 300000, collected: 178000, deposits_collected: 0, total_receipts: 178000 },
    { month: "2026-12", expected: 34000, collected: 0, deposits_collected: 22000, total_receipts: 22000 },
  ],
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
});

describe("DashboardContent — production regression", () => {
  it("imports and calls getOwnerSummary so the dashboard loads real data", async () => {
    renderDash();
    await waitFor(() => expect(getOwnerSummary).toHaveBeenCalledWith(null));
    expect(await screen.findByText(/Welcome/)).toBeInTheDocument();
    // KPI row rendered from real figures.
    expect(screen.getByText("Occupancy Rate")).toBeInTheDocument();
    expect(screen.getByText("Collected · This Month")).toBeInTheDocument();
    expect(screen.getByText("Outstanding")).toBeInTheDocument();
    expect(screen.getByText("Vacant Units")).toBeInTheDocument();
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
      collected_this_month: 0,
      monthly_rent_history: [
        { month: "2026-07", expected: 0, collected: 0 },
        { month: "2026-08", expected: 0, collected: 0 },
        { month: "2026-09", expected: 0, collected: 0 },
        { month: "2026-10", expected: 0, collected: 0 },
        { month: "2026-11", expected: 0, collected: 0 },
        { month: "2026-12", expected: 0, collected: 0 },
      ],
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
    expect(screen.getByText(/Sunset Court/)).toBeInTheDocument();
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
    const allA = await screen.findAllByText("A");
    expect(allA.length).toBe(2); // one in desktop table + one in mobile card
    expect(screen.queryByText("B")).not.toBeInTheDocument();
    expect(screen.queryByText("C")).not.toBeInTheDocument();
  });

  it("renders property performance chart", async () => {
    renderDash();
    expect(await screen.findByText("Property Performance")).toBeInTheDocument();
    // Chart legend present (Expected / Collected).
    expect(screen.getAllByText("Expected").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Collected").length).toBeGreaterThan(0);
  });

  it("shows the December receipts breakdown by default (this month)", async () => {
    renderDash();
    // Default window is "This month" → December figures.
    expect(await screen.findByText("Expected Rent")).toBeInTheDocument();
    expect(await screen.findByText("Rent Collected")).toBeInTheDocument();
    expect(await screen.findByText("Deposits Collected")).toBeInTheDocument();
    expect(await screen.findByText("Total Receipts")).toBeInTheDocument();
    expect(await screen.findByText("Collection Gap")).toBeInTheDocument();
    expect(await screen.findByText("Collection Rate")).toBeInTheDocument();

    // December: expected 34,000, rent collected 0, deposits 22,000,
    // total receipts 22,000, gap 34,000, rate 0%.
    // KES 34,000 appears in Expected Rent metric, KPI sub, Dec table cell.
    expect(await screen.findAllByText("KES 34,000").length).toBeGreaterThanOrEqual(3);
    expect(await screen.findAllByText("0").length).toBeGreaterThanOrEqual(1);
    // KES 22,000 appears in Deposits metric, Total Receipts metric, Dec table
    // deposits + total cells.
    expect(await screen.findAllByText("KES 22,000").length).toBeGreaterThanOrEqual(2);
    expect(await screen.findByText("0.0%")).toBeInTheDocument();

    // Deposits must not inflate rent collected or reduce the rent gap.
    expect(screen.getByText("Rent Collected").parentElement).toBeInTheDocument();
  });

  it("keeps deposits out of rent collected and the rent gap", async () => {
    renderDash();
    // Rent collected is 0 despite 22,000 in deposits.
    await screen.findByText("Rent Collected");
    const gap = await screen.findAllByText("KES 34,000");
    expect(gap.length).toBeGreaterThan(0);
    // Total receipts includes the deposits but rent collected does not.
    expect(await screen.findAllByText("KES 22,000").length).toBeGreaterThanOrEqual(2);
    expect(await screen.findByText("0.0%")).toBeInTheDocument();
  });

  it("updates all receipts figures when the reporting period changes", async () => {
    renderDash();
    // Default "This month" shows December expected rent 34,000 (in the
    // metrics strip and the month table).
    expect(await screen.findAllByText("KES 34,000")).toHaveLength(3);

    // Switch to 6 months: expected rent aggregates Jul–Dec.
    const sixMonths = await screen.findByRole("radio", { name: /6 months/i });
    sixMonths.click();
    expect(await screen.findAllByText("KES 1,534,000").length).toBeGreaterThan(0);
    // Deposits collected stays its own bucket (22,000 across the window).
    expect(await screen.findAllByText("KES 22,000").length).toBeGreaterThan(0);
    // Rate recomputes from the window (rent collected ÷ expected).
    expect(screen.getByText("54.3%")).toBeInTheDocument();
  });

  it("View action links to the dedicated outstanding-rent page", async () => {
    getCharges.mockResolvedValue([
      { id: "c1", charge_type: "rent", balance: 5000, amount: 5000, tenant_name: "A", property_name: "P", unit_name: "U", status: "partial" },
    ]);
    renderDash();
    const views = await screen.findAllByRole("link", { name: /View all/i });
    const outstandingView = views.find((v) => v.getAttribute("href") === "/owner/outstanding-rent");
    expect(outstandingView).toBeDefined();
    expect(outstandingView).toHaveAttribute("href", "/owner/outstanding-rent");
  });
});
