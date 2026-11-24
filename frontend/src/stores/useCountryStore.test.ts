import { beforeEach, describe, expect, it } from "vitest";
import { COUNTRIES, PERSIST_KEY, PERSIST_VERSION, migrateCountryState } from "./useCountryStore";

describe("the country roster", () => {
  it("names England and Wales, which is what Price Paid covers", () => {
    // Not "United Kingdom": Scotland and Northern Ireland have their own
    // registries and this project holds neither.
    expect(COUNTRIES.GB.name).toBe("England and Wales");
    expect(COUNTRIES.GB.currency).toBe("GBP");
  });

  it("no longer carries South Africa", () => {
    expect(Object.keys(COUNTRIES)).toEqual(["GB"]);
  });

  it("describes every country it lists", () => {
    for (const meta of Object.values(COUNTRIES)) {
      expect(meta.regionLabel).toBeTruthy();
      expect(meta.regionLabelPlural).toBeTruthy();
      expect(meta.regionLabelPlural).not.toBe(meta.regionLabel);
      // A label ending in "y" is the case that produced "municipalitys", so the
      // plural must not be the singular with "s" stuck on the end.
      if (meta.regionLabel.endsWith("y")) {
        expect(meta.regionLabelPlural).not.toBe(meta.regionLabel + "s");
      }
      expect(meta.valueLabel).toBeTruthy();
    }
  });
});

describe("migrating a persisted country", () => {
  beforeEach(() => {
    try {
      localStorage.removeItem(PERSIST_KEY);
    } catch {
      /* storage may be unavailable; the store must not depend on it */
    }
  });

  it("rewrites a stored ZA to GB", () => {
    // The store was persisted while South Africa existed, so anyone who has
    // opened the app before still has {"country":"ZA"} on disk. Left alone,
    // COUNTRIES["ZA"] is undefined and every page reading meta() throws.
    expect(migrateCountryState({ country: "ZA" }, 0)).toEqual({ country: "GB" });
  });

  it("leaves a stored GB alone", () => {
    expect(migrateCountryState({ country: "GB" }, 0)).toEqual({ country: "GB" });
  });

  it("survives a missing or malformed payload", () => {
    expect(migrateCountryState(undefined, 0)).toEqual({ country: "GB" });
    expect(migrateCountryState(null, 0)).toEqual({ country: "GB" });
    expect(migrateCountryState({}, 0)).toEqual({ country: "GB" });
    expect(migrateCountryState({ country: "XX" }, 0)).toEqual({ country: "GB" });
    expect(migrateCountryState("nonsense", 0)).toEqual({ country: "GB" });
  });

  it("is versioned, so the migration actually runs", () => {
    expect(PERSIST_VERSION).toBeGreaterThan(0);
  });
});
