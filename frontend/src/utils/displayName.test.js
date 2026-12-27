import { describe, it, expect } from "vitest";
import { displayName, displayInitial, deriveFromEmail } from "./displayName";

describe("displayName", () => {
  it("returns full_name when set", () => {
    expect(displayName({ full_name: "Jane Doe", email: "x@y.com" })).toBe("Jane Doe");
  });
  it("trims full_name whitespace", () => {
    expect(displayName({ full_name: "  Jane Doe  ", email: "x@y.com" })).toBe("Jane Doe");
  });
  it("derives when full_name empty", () => {
    expect(displayName({ full_name: "", email: "test.user@x.com" })).toBe("Test User");
  });
  it("derives when full_name null", () => {
    expect(displayName({ full_name: null, email: "test.user@x.com" })).toBe("Test User");
  });
  it("returns User when no email", () => {
    expect(displayName({ full_name: null, email: "" })).toBe("User");
  });
  it("returns User for null user", () => {
    expect(displayName(null)).toBe("User");
  });
});

describe("deriveFromEmail", () => {
  it("stormy.anubis", () => expect(deriveFromEmail("stormy.anubis@x.com")).toBe("Stormy Anubis"));
  it("stormy_anubis", () => expect(deriveFromEmail("stormy_anubis@x.com")).toBe("Stormy Anubis"));
  it("stormy+work", () => expect(deriveFromEmail("stormy+work@x.com")).toBe("Stormy"));
  it("john.doe+promo", () => expect(deriveFromEmail("john.doe+promo@x.com")).toBe("John Doe"));
  it("stormyanubis", () => expect(deriveFromEmail("stormyanubis@x.com")).toBe("Stormyanubis"));
  it("digits", () => expect(deriveFromEmail("12345@x.com")).toBe("12345"));
  it("short", () => expect(deriveFromEmail("a@x.com")).toBe("User"));
  it("john123", () => expect(deriveFromEmail("john123@x.com")).toBe("John123"));
  it("empty", () => expect(deriveFromEmail("")).toBe("User"));
  it("@x.com", () => expect(deriveFromEmail("@x.com")).toBe("User"));
});

describe("displayInitial", () => {
  it("from name", () => expect(displayInitial({ full_name: "Jane Doe", email: "x@y.com" })).toBe("J"));
  it("from derived", () => expect(displayInitial({ full_name: null, email: "stormy.anubis@x.com" })).toBe("S"));
  it("empty", () => expect(displayInitial(null)).toBe("U"));
});
