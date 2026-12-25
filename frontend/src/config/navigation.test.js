// Navigation config tests (Sprint 7.5 Group B).
import { describe, it, expect } from "vitest";
import {
  ownerNavigation,
  financeNavigation,
  tenantNavigation,
  ownerBottomNav,
} from "./navigation";

const labels = (items) => items.map((i) => i.label);

describe("owner navigation (Group B)", () => {
  it("has Dashboard first and Financials second", () => {
    expect(ownerNavigation[0].label).toBe("Dashboard");
    expect(ownerNavigation[1].label).toBe("Financials");
  });

  it("uses the exact Financials label (not Financial)", () => {
    expect(labels(ownerNavigation)).toContain("Financials");
    expect(labels(ownerNavigation)).not.toContain("Financial");
  });

  it("Financials is a group that preserves the financial destinations", () => {
    const money = ownerNavigation.find((i) => i.label === "Financials");
    expect(Array.isArray(money.children)).toBe(true);
    const childPaths = money.children.map((c) => c.path);
    expect(childPaths).toEqual(
      expect.arrayContaining([
        "/owner/billing",
        "/owner/payments/history",
        "/owner/expenses",
        "/owner/reports",
      ])
    );
  });

  it("does not duplicate menu item labels at the top level", () => {
    const top = labels(ownerNavigation);
    expect(new Set(top).size).toBe(top.length);
  });

  it("keeps the mobile bottom nav intact", () => {
    expect(ownerBottomNav.map((i) => i.path)).toEqual([
      "/owner/dashboard",
      "/owner/properties",
      "/owner/tenants",
      "/owner/payments/history",
    ]);
  });
});

describe("role-based visibility (Group B)", () => {
  it("finance navigation has no Money group (distinct role menu)", () => {
    expect(labels(financeNavigation)).not.toContain("Money");
  });

  it("tenant navigation does not expose owner financial routes", () => {
    const paths = tenantNavigation.map((i) => i.path);
    expect(paths).not.toContain("/owner/billing");
  });
});