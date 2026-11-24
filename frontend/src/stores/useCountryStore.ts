import { create } from "zustand";
import { persist } from "zustand/middleware";

export type CountryCode = "GB";

export interface CountryMeta {
  code: CountryCode;
  name: string;
  flag: string;
  currency: string;
  locale: string;
  /** What the price figure actually is. */
  valueLabel: string;
  valueNote: string;
  /** Whether repeat sales exist, so growth can be measured at all. */
  growthAvailable: boolean;
  /** What the administrative area is called here. */
  regionLabel: string;
  regionLabelPlural: string;
}

export const COUNTRIES: Record<CountryCode, CountryMeta> = {
  GB: {
    code: "GB",
    // England and Wales, not the United Kingdom. Scotland is Registers of
    // Scotland and Northern Ireland is Land & Property Services — separate
    // registries, neither free, and the map dims both. The coverage caption
    // reads this, so "466 districts in United Kingdom" was claiming two
    // countries' worth of data this project has never held.
    name: "England and Wales",
    flag: "🇬🇧",
    currency: "GBP",
    locale: "en-GB",
    valueLabel: "Sale price",
    valueNote:
      "An actual recorded transaction from HM Land Registry Price Paid, 1995 onwards.",
    growthAvailable: true,
    regionLabel: "District",
    regionLabelPlural: "Districts",
  },
};

export const DEFAULT_COUNTRY: CountryCode = "GB";

interface CountryState {
  country: CountryCode;
  setCountry: (country: CountryCode) => void;
  meta: () => CountryMeta;
}

export const PERSIST_KEY = "property-cortex-country";
// Bumped when South Africa was removed. Without it, anyone who had opened the
// app before still had {"country":"ZA"} in localStorage, COUNTRIES["ZA"] came
// back undefined, and every page that reads meta() threw on first paint.
export const PERSIST_VERSION = 1;

/** Coerce any persisted payload to a country this build still knows about. */
export function migrateCountryState(persisted: unknown, _version: number): CountryState {
  const country = (persisted as { country?: string } | null | undefined)?.country;
  const known = typeof country === "string" && country in COUNTRIES;
  return { country: known ? (country as CountryCode) : DEFAULT_COUNTRY } as CountryState;
}

/**
 * The app is scoped to one country at a time.
 *
 * South Africa was removed in 2026-09; the shape stays because the distinction
 * it enforced is real. A municipal valuation and a sale price are different
 * quantities, and the moment a second country returns they must not be mixed in
 * one table, one median, or one accuracy score.
 */
export const useCountryStore = create<CountryState>()(
  persist(
    (set, get) => ({
      country: DEFAULT_COUNTRY,
      setCountry: (country) => set({ country }),
      meta: () => COUNTRIES[get().country] ?? COUNTRIES[DEFAULT_COUNTRY],
    }),
    {
      name: PERSIST_KEY,
      version: PERSIST_VERSION,
      migrate: migrateCountryState,
      partialize: (state) => ({ country: state.country }) as CountryState,
    },
  ),
);

export function formatMoney(value: number, country: CountryCode = DEFAULT_COUNTRY): string {
  const meta = COUNTRIES[country] ?? COUNTRIES[DEFAULT_COUNTRY];
  return new Intl.NumberFormat(meta.locale, {
    style: "currency",
    currency: meta.currency,
    maximumFractionDigits: 0,
  }).format(value);
}
