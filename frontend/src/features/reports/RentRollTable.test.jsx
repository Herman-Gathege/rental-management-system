// RentRollTable interaction tests (Sprint 7.5 Group D).
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import RentRollTable from "./RentRollTable";

const navigate = vi.fn();
vi.mock("react-router-dom", () => ({ useNavigate: () => navigate }));

const rows = [
  {
    lease_id: "l1",
    tenant_name: "Alice",
    property_name: "Sunset Court",
    unit_name: "A1",
    monthly_rent: 15000,
    deposit_held: 15000,
    balance: 5000,
    status: "active",
    start_date: "2026-01-01",
  },
];

beforeEach(() => {
  vi.clearAllMocks();
});

describe("RentRollTable (Group D)", () => {
  it("renders a leading indicator on each row", () => {
    render(<RentRollTable rows={rows} />);
    expect(screen.getByText("Alice")).toBeInTheDocument();
    expect(screen.getByText("›")).toBeInTheDocument();
  });

  it("navigates to the lease detail on row click", async () => {
    render(<RentRollTable rows={rows} />);
    await userEvent.click(screen.getByText("Alice"));
    expect(navigate).toHaveBeenCalledWith("/owner/leases/l1");
  });

  it("navigates on Enter", async () => {
    render(<RentRollTable rows={rows} />);
    screen.getByText("Alice").closest("tr").focus();
    await userEvent.keyboard("{Enter}");
    expect(navigate).toHaveBeenCalledWith("/owner/leases/l1");
  });

  it("navigates on Space", async () => {
    render(<RentRollTable rows={rows} />);
    screen.getByText("Alice").closest("tr").focus();
    await userEvent.keyboard(" ");
    expect(navigate).toHaveBeenCalledWith("/owner/leases/l1");
  });

  it("exposes rows as keyboard-accessible buttons", () => {
    render(<RentRollTable rows={rows} />);
    const row = screen.getByText("Alice").closest("tr");
    expect(row).toHaveAttribute("role", "button");
    expect(row).toHaveAttribute("tabindex", "0");
  });

  it("renders no rows for an empty dataset", () => {
    render(<RentRollTable rows={[]} />);
    expect(screen.queryByText("Alice")).not.toBeInTheDocument();
  });
});