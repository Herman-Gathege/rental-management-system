// OutstandingRent page tests (Sprint 7.5 Group E).
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import OutstandingRent from "./OutstandingRent";
import { getCharges } from "../../api/charges";

vi.mock("../../context/PropertyContext", () => ({
  useProperty: () => ({ activeProperty: null }),
}));
vi.mock("../../api/charges", () => ({ getCharges: vi.fn() }));

const page = (items, total) => ({ items, total, limit: 25, offset: 0 });

beforeEach(() => {
  vi.clearAllMocks();
  getCharges.mockResolvedValue(page([], 0));
});

describe("OutstandingRent (Group E)", () => {
  it("requests only outstanding rent from the backend", async () => {
    render(<OutstandingRent />);
    await waitFor(() =>
      expect(getCharges).toHaveBeenCalledWith("outstanding", null, null, 25, 0, null)
    );
  });

  it("renders tenant, property/unit, balance and status", async () => {
    getCharges.mockResolvedValue(
      page(
        [
          {
            id: "c1",
            tenant_name: "Alice",
            property_name: "Sunset Court",
            unit_name: "A1",
            amount: 15000,
            amount_paid: 5000,
            balance: 10000,
            due_date: "2020-01-01",
            status: "partial",
          },
        ],
        1
      )
    );
    render(<OutstandingRent />);
    expect((await screen.findAllByText("Alice")).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Sunset Court \/ A1/).length).toBeGreaterThan(0);
    expect(screen.getAllByText("10,000").length).toBeGreaterThan(0);
  });

  it("passes the search term to the backend", async () => {
    render(<OutstandingRent />);
    const input = await screen.findByPlaceholderText(/Search tenant/);
    await userEvent.type(input, "ali");
    await waitFor(() =>
      expect(getCharges).toHaveBeenCalledWith("outstanding", null, null, 25, 0, "ali")
    );
  });

  it("shows an empty state when nothing is outstanding", async () => {
    render(<OutstandingRent />);
    expect(await screen.findByText("No outstanding rent.")).toBeInTheDocument();
  });
});