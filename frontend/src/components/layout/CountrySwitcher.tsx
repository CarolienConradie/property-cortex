import { COUNTRIES, type CountryCode, useCountryStore } from "@/stores/useCountryStore";

/**
 * Switches which market the whole app is showing.
 *
 * Not cosmetic: the two countries hold different quantities. South Africa's
 * figure is a municipal valuation produced for rating; the UK's is an actual
 * sale price. Averaging them, or putting them in one table, would produce a
 * number that means nothing, so the app shows one market at a time and says
 * which is which.
 */
export default function CountrySwitcher() {
  const country = useCountryStore((s) => s.country);
  const setCountry = useCountryStore((s) => s.setCountry);
  const meta = COUNTRIES[country];

  return (
    <div className="flex items-center gap-2">
      <div className="flex rounded-lg border border-surface-700 overflow-hidden">
        {(Object.keys(COUNTRIES) as CountryCode[]).map((code) => {
          const active = code === country;
          return (
            <button
              key={code}
              onClick={() => setCountry(code)}
              title={COUNTRIES[code].valueNote}
              className={`px-2.5 py-1 text-xs font-medium transition-colors ${
                active
                  ? "bg-brand-600/25 text-brand-200"
                  : "text-surface-400 hover:text-surface-200 hover:bg-surface-800"
              }`}
            >
              <span className="mr-1">{COUNTRIES[code].flag}</span>
              {code}
            </button>
          );
        })}
      </div>
      <span className="hidden lg:inline text-[11px] text-surface-500" title={meta.valueNote}>
        {meta.valueLabel}
      </span>
    </div>
  );
}
