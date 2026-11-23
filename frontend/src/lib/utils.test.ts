import { describe, expect, it } from "vitest";
import { formatCurrency, formatNumber } from "./utils";

describe("formatCurrency", () => {
  it("renders money in pounds, not rand", () => {
    // The regression. `formatCurrency` was a hardcoded `R ${amount}` and
    // survived the narrowing to England and Wales, so every price in the app —
    // sale prices, model estimates, prediction intervals — carried a South
    // African rand sign. The median UK sale read "R 140 000".
    const formatted = formatCurrency(140_000);

    expect(formatted).toContain("£");
    expect(formatted).not.toContain("R");
  });

  it("drops the pennies, which no sale price here needs", () => {
    expect(formatCurrency(249_999.49)).toBe("£249,999");
  });

  it("still renders a dash for a missing value", () => {
    expect(formatCurrency(null)).toBe("-");
    expect(formatCurrency(undefined)).toBe("-");
  });
});

describe("formatNumber", () => {
  it("groups thousands the way the country's locale does", () => {
    // Was en-ZA, which separates with a space: "2 000 006".
    expect(formatNumber(2_000_006)).toBe("2,000,006");
  });
});
