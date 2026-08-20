import { create } from "zustand";
import { persist } from "zustand/middleware";

export type CountryCode = "ZA" | "GB";

export interface CountryMeta {
  code: CountryCode;
  name: string;
  flag: string;
  currency: string;
  locale: string;
  /** What the price figure actually is. These are NOT the same quantity. */
  valueLabel: string;
  valueNote: string;
  /** Whether repeat sales exist, so growth can be measured at all. */
  growthAvailable: boolean;
  /** What the administrative area is called here. "Municipality" is South
   *  African vocabulary; the UK Price Paid equivalent is a district. */
  regionLabel: string;
  regionLabelPlural: string;
}

export const COUNTRIES: Record<CountryCode, CountryMeta> = {
  ZA: {
    code: "ZA",
    name: "South Africa",
    flag: "🇿🇦",
    currency: "ZAR",
    locale: "en-ZA",
    valueLabel: "Municipal valuation",
    valueNote:
      "A mass-appraisal estimate produced for rating, not a sale price. One roll year per municipality.",
    growthAvailable: false,
    regionLabel: "Municipality",
    regionLabelPlural: "Municipalities",
  },
  GB: {
    code: "GB",
    name: "United Kingdom",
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

interface CountryState {
  country: CountryCode;
  setCountry: (country: CountryCode) => void;
  meta: () => CountryMeta;
}

/**
 * The app is scoped to one country at a time, deliberately.
 *
 * South Africa's figure is a municipal valuation and the UK's is a sale price —
 * different quantities that must not be mixed in one table, one median, or one
 * accuracy score. Everything downstream reads this rather than guessing.
 */
export const useCountryStore = create<CountryState>()(
  persist(
    (set, get) => ({
      country: "ZA",
      setCountry: (country) => set({ country }),
      meta: () => COUNTRIES[get().country],
    }),
    { name: "property-cortex-country" },
  ),
);

export function formatMoney(value: number, country: CountryCode): string {
  const meta = COUNTRIES[country];
  return new Intl.NumberFormat(meta.locale, {
    style: "currency",
    currency: meta.currency,
    maximumFractionDigits: 0,
  }).format(value);
}
