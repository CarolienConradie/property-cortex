import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation } from "@tanstack/react-query";
import { Compass, Info, Sparkles, Tag, TrendingUp } from "lucide-react";
import { apiFetch } from "@/lib/utils";
import { COUNTRIES, formatMoney, useCountryStore } from "@/stores/useCountryStore";

/**
 * The page the rest of the project is scaffolding for.
 *
 * Every other view answers "what is this worth?". This one answers "which of
 * these should I buy, given what I care about?" — so the weights live here, in
 * the user's hands, rather than inside the model.
 */

interface Recommendation {
  property_id: string;
  municipality: string;
  property_type: string;
  category: string | null;
  market_value: number;
  fair_value_estimate: number;
  erf_size_sq_m: number | null;
  score: number;
  components: { value: number; fit: number; growth: number | null };
  growth_available: boolean;
  value_suspicious: boolean;
  proximity: { preference: string; distance: string; metres: number }[];
}

interface AppraisalResponse {
  postcode: string;
  asking_price: number;
  benchmark: number | null;
  benchmark_basis: string;
  verdict: { label: string; summary: string; difference_pct: number | null };
  comparables: {
    level: string;
    n: number;
    median: number | null;
    lower_quartile: number | null;
    upper_quartile: number | null;
    oldest: string | null;
    newest: string | null;
    notes: string[];
  };
  annual_growth: number | null;
  extrapolation: { last_observed_sale: string | null; years_beyond_data: number | null; note: string | null };
  disclaimer: string;
}

interface RecommendationResponse {
  country: string;
  candidates_considered: number;
  scoring: {
    relative_to: string;
    value_basis: string;
    growth_available: boolean;
    growth_note: string | null;
  };
  on_market: boolean;
  on_market_note: string;
  filters_applied: {
    property_types: string[];
    min_price: number | null;
    max_price: number | null;
    max_price_age_years: number | null;
    defaults_note: string | null;
    implausible_note: string | null;
  };
  results: Recommendation[];
  note?: string;
}

// Ordered by how often someone actually cares, not alphabetically.
const PREFERENCE_LABELS: Record<string, string> = {
  beach: "Beach",
  school: "Schools",
  shops: "Shops",
  hospital: "Hospital",
  restaurants: "Restaurants",
  parks: "Parks & recreation",
  station: "Train station",
  transport: "Public transport",
  coast: "Coastline",
  nature: "Nature reserve",
  viewpoint: "A view",
  waterfront: "Waterfront",
  safety_services: "Police / fire",
  banking: "Banking",
  community: "Community facilities",
};

const WEIGHT_STEPS = [
  { value: 0, label: "Don't care" },
  { value: 0.33, label: "Nice to have" },
  { value: 0.66, label: "Important" },
  { value: 1, label: "Essential" },
];

export default function Recommender() {
  const country = useCountryStore((s) => s.country);
  const meta = COUNTRIES[country];

  const [proximity, setProximity] = useState<Record<string, number>>({ school: 0.66 });
  const [maxPrice, setMaxPrice] = useState<string>("");
  const [minSize, setMinSize] = useState<string>("");
  const [valueWeight, setValueWeight] = useState(1);
  const [fitWeight, setFitWeight] = useState(1);
  const [growthWeight, setGrowthWeight] = useState(1);

  const mutation = useMutation<RecommendationResponse>({
    mutationFn: () =>
      apiFetch("/recommender/recommendations", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          country,
          proximity: Object.fromEntries(Object.entries(proximity).filter(([, w]) => w > 0)),
          max_price: maxPrice ? Number(maxPrice) : null,
          min_size_sq_m: minSize ? Number(minSize) : null,
          value_weight: valueWeight,
          fit_weight: fitWeight,
          growth_weight: growthWeight,
          limit: 20,
        }),
      }),
  });

  const [appraisePostcode, setAppraisePostcode] = useState("");
  const [appraiseType, setAppraiseType] = useState("house");
  const [appraisePrice, setAppraisePrice] = useState("");

  const appraisal = useMutation<AppraisalResponse>({
    mutationFn: () =>
      apiFetch("/recommender/appraise", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          country: "GB",
          postcode: appraisePostcode,
          property_type: appraiseType,
          asking_price: Number(appraisePrice),
        }),
      }),
  });

  const data = mutation.data;
  const money = (v: number) => formatMoney(v, country);
  const gbp = (v: number) =>
    new Intl.NumberFormat("en-GB", {
      style: "currency",
      currency: "GBP",
      maximumFractionDigits: 0,
    }).format(v);

  const VERDICT_COLOUR: Record<string, string> = {
    well_below: "text-emerald-400",
    below: "text-emerald-300",
    about_right: "text-surface-200",
    above: "text-amber-300",
    well_above: "text-rose-400",
    no_benchmark: "text-surface-400",
  };

  return (
    <div className="space-y-6 animate-fade-in">
      <header>
        <h1 className="flex items-center gap-2 text-2xl font-bold text-white">
          <Compass className="h-5 w-5 text-brand-400" /> Find your property
        </h1>
        <p className="mt-1 text-sm text-surface-400">
          Tell it what you care about and it ranks {meta.name}&rsquo;s{" "}
          {meta.valueLabel.toLowerCase()} records against that. Nobody&rsquo;s weights are the
          same, so none of them are baked in.
        </p>
      </header>

      <div className="glass-panel flex items-start gap-3 border-l-2 border-amber-500/60 p-4">
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
        <p className="text-xs text-surface-300">
          <strong className="text-white">These are not properties for sale.</strong>{" "}
          {country === "ZA"
            ? "A municipal valuation roll lists every property in the municipality, whether or not the owner wants to sell."
            : "Price Paid records sales that have already completed — the house was bought by someone else, on that date."}{" "}
          No for-sale feed is connected. Use this to work out{" "}
          <em>what kind of property, in what sort of spot, at what price</em> is good value
          for what you care about — then take that brief to a listings site.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-[22rem_1fr]">
        {/* ---------------------------------------------------------- brief */}
        <div className="space-y-4">
          <section className="glass-panel p-5">
            <h2 className="mb-3 text-sm font-semibold text-white">What matters to you?</h2>
            <div className="space-y-3">
              {Object.entries(PREFERENCE_LABELS).map(([key, label]) => {
                const weight = proximity[key] ?? 0;
                return (
                  <div key={key}>
                    <div className="flex items-center justify-between text-xs">
                      <span className={weight > 0 ? "text-surface-200" : "text-surface-500"}>
                        {label}
                      </span>
                      <span className="font-mono text-[10px] text-surface-500">
                        {WEIGHT_STEPS.find((s) => s.value === weight)?.label ?? ""}
                      </span>
                    </div>
                    <input
                      type="range"
                      min={0}
                      max={3}
                      step={1}
                      value={WEIGHT_STEPS.findIndex((s) => s.value === weight)}
                      onChange={(e) =>
                        setProximity((p) => ({
                          ...p,
                          [key]: WEIGHT_STEPS[Number(e.target.value)].value,
                        }))
                      }
                      className="mt-1 w-full accent-brand-500"
                    />
                  </div>
                );
              })}
            </div>
          </section>

          <section className="glass-panel p-5">
            <h2 className="mb-3 text-sm font-semibold text-white">Hard limits</h2>
            <p className="mb-3 text-xs text-surface-500">
              Applied before scoring, so they are never traded away for a good score elsewhere.
            </p>
            <label className="block text-xs text-surface-400">
              Maximum price ({meta.currency})
              <input
                type="number"
                value={maxPrice}
                onChange={(e) => setMaxPrice(e.target.value)}
                placeholder="no limit"
                className="mt-1 w-full rounded bg-surface-800 px-3 py-2 text-sm text-white"
              />
            </label>
            <label className="mt-3 block text-xs text-surface-400">
              Minimum plot size (m²)
              <input
                type="number"
                value={minSize}
                onChange={(e) => setMinSize(e.target.value)}
                placeholder="no limit"
                className="mt-1 w-full rounded bg-surface-800 px-3 py-2 text-sm text-white"
              />
            </label>
          </section>

          <section className="glass-panel p-5">
            <h2 className="mb-1 text-sm font-semibold text-white">Balance</h2>
            <p className="mb-3 text-xs text-surface-500">
              How much each part of the score counts.
            </p>
            {[
              ["Value for money", valueWeight, setValueWeight],
              ["Match to preferences", fitWeight, setFitWeight],
              ["Area growth", growthWeight, setGrowthWeight],
            ].map(([label, value, setter]) => (
              <div key={label as string} className="mb-2">
                <div className="flex justify-between text-xs text-surface-300">
                  <span>{label as string}</span>
                  <span className="font-mono text-surface-500">
                    {(value as number).toFixed(1)}
                  </span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={2}
                  step={0.1}
                  value={value as number}
                  onChange={(e) =>
                    (setter as (n: number) => void)(Number(e.target.value))
                  }
                  className="w-full accent-brand-500"
                />
              </div>
            ))}
            {!meta.growthAvailable && (
              <p className="mt-2 flex items-start gap-1.5 text-[11px] text-amber-300/80">
                <Info className="mt-px h-3 w-3 shrink-0" />
                Growth cannot be measured in {meta.name} — the rolls carry one valuation per
                property, so there are no repeat sales. This slider will have no effect here.
              </p>
            )}
          </section>

          <button
            onClick={() => mutation.mutate()}
            disabled={mutation.isPending}
            className="w-full rounded-lg bg-brand-500 px-4 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-brand-400 disabled:opacity-50"
          >
            {mutation.isPending ? "Scoring…" : "Find properties"}
          </button>
        </div>

        {/* -------------------------------------------------------- results */}
        <div className="space-y-4">
          {mutation.isError && (
            <div className="glass-panel p-5 text-sm text-rose-300">
              {(mutation.error as Error).message}
            </div>
          )}

          {!data && !mutation.isPending && (
            <div className="glass-panel flex items-start gap-3 p-6 text-sm text-surface-400">
              <Sparkles className="mt-0.5 h-5 w-5 shrink-0 text-brand-400" />
              <div>
                <p className="font-semibold text-white">Nothing scored yet</p>
                <p className="mt-1">
                  Set what you care about and press find. Every result comes back with the
                  reason it ranked where it did — how far it actually is from each thing you
                  asked for, and which part of the score came from where.
                </p>
              </div>
            </div>
          )}

          {data?.note && <div className="glass-panel p-5 text-sm text-amber-300">{data.note}</div>}

          {data && data.results.length > 0 && (
            <>
              <div className="glass-panel p-4 text-xs text-surface-400">
                Scored {data.candidates_considered.toLocaleString()} candidates. Scores are
                relative to {data.scoring.relative_to}. Fair value is the{" "}
                {data.scoring.value_basis}.
                {data.filters_applied.implausible_note && (
                  <span className="mt-1.5 block text-surface-500">
                    {data.filters_applied.implausible_note}
                  </span>
                )}
                {data.filters_applied.defaults_note && (
                  <span className="mt-1.5 block text-surface-500">
                    {data.filters_applied.defaults_note}
                  </span>
                )}
                {data.filters_applied.max_price_age_years && (
                  <span className="mt-1.5 block text-surface-500">
                    Only sales from the last {data.filters_applied.max_price_age_years} years are
                    considered — a 1998 price says nothing about what a property is worth now.
                  </span>
                )}
                {data.scoring.growth_note && (
                  <span className="mt-1.5 block text-amber-300/80">{data.scoring.growth_note}</span>
                )}
              </div>

              {data.results.map((r, i) => (
                <div key={r.property_id} className="glass-panel p-5">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <p className="flex items-center gap-2 text-sm font-semibold text-white">
                        <span className="font-mono text-xs text-surface-500">#{i + 1}</span>
                        <span className="capitalize">{r.municipality}</span>
                        <span className="text-surface-500">·</span>
                        <span className="capitalize text-surface-300">
                          {r.property_type?.replace(/_/g, " ")}
                        </span>
                      </p>
                      <p className="mt-1 text-2xl font-bold text-white">
                        {money(r.market_value)}
                      </p>
                      <p className="text-xs text-surface-500">
                        fair value estimate {money(r.fair_value_estimate)}
                        {/* Both measured against the estimate: a price at half of it is
                            50% below, not "100% below" as (estimate/price - 1) read. */}
                        {r.fair_value_estimate > r.market_value ? (
                          <span className="ml-1 text-emerald-400">
                            · {Math.round((1 - r.market_value / r.fair_value_estimate) * 100)}%
                            below
                          </span>
                        ) : (
                          <span className="ml-1 text-surface-500">
                            · {Math.round((r.market_value / r.fair_value_estimate - 1) * 100)}%
                            above
                          </span>
                        )}
                        {r.erf_size_sq_m ? ` · ${Math.round(r.erf_size_sq_m).toLocaleString()} m²` : ""}
                      </p>
                    </div>
                    <div className="text-right">
                      <p className="text-3xl font-bold text-brand-400">
                        {Math.round(r.score * 100)}
                      </p>
                      <p className="text-[10px] uppercase tracking-wide text-surface-500">score</p>
                    </div>
                  </div>

                  <div className="mt-3 flex flex-wrap gap-3 text-xs">
                    {(["value", "fit"] as const).map((k) => (
                      <span key={k} className="text-surface-400">
                        {k === "value" ? "Value" : "Fit"}{" "}
                        <span className="font-mono text-surface-200">
                          {Math.round(r.components[k] * 100)}
                        </span>
                      </span>
                    ))}
                    <span className="text-surface-400">
                      Growth{" "}
                      <span className="font-mono text-surface-200">
                        {r.components.growth === null ? (
                          <span className="text-surface-600">not measurable</span>
                        ) : (
                          Math.round(r.components.growth * 100)
                        )}
                      </span>
                    </span>
                  </div>

                  {r.value_suspicious && (
                    <p className="mt-2 flex items-start gap-1.5 text-[11px] text-amber-300/90">
                      <Info className="mt-px h-3 w-3 shrink-0" />
                      Priced far below everything around it. That is usually a nominal or
                      non-market entry in the source data rather than a bargain — worth
                      checking before you get excited.
                    </p>
                  )}

                  {r.proximity.length > 0 && (
                    <div className="mt-3 flex flex-wrap gap-2">
                      {r.proximity.map((p) => (
                        <span
                          key={p.preference}
                          className="rounded bg-surface-800 px-2 py-1 text-[11px] text-surface-300"
                        >
                          {PREFERENCE_LABELS[p.preference] ?? p.preference}{" "}
                          <span className="font-mono text-brand-300">{p.distance}</span>
                        </span>
                      ))}
                    </div>
                  )}

                  <Link
                    to={`/properties/${r.property_id}`}
                    className="mt-3 inline-block text-xs text-brand-400 hover:underline"
                  >
                    See this property →
                  </Link>
                </div>
              ))}
            </>
          )}
        </div>
      </div>

      {/* --------------------------------------------- appraise a real listing */}
      <section className="glass-panel p-5">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
          <Tag className="h-4 w-4 text-brand-400" /> Found something on a portal? Price-check it
        </h2>
        <p className="mt-1 text-xs text-surface-400">
          Paste the postcode and asking price from any listing. This scores it against what
          comparable properties on that street <em>actually sold for</em>, adjusted to today
          using growth measured from repeat sales. UK only — South African rolls carry
          valuations, not transactions, so there is nothing to compare an asking price with.
        </p>

        <div className="mt-4 grid gap-3 sm:grid-cols-[9rem_9rem_1fr_auto]">
          <label className="text-xs text-surface-400">
            Postcode
            <input
              value={appraisePostcode}
              onChange={(e) => setAppraisePostcode(e.target.value)}
              placeholder="BN1 3AN"
              className="mt-1 w-full rounded bg-surface-800 px-3 py-2 text-sm text-white"
            />
          </label>
          <label className="text-xs text-surface-400">
            Type
            <select
              value={appraiseType}
              onChange={(e) => setAppraiseType(e.target.value)}
              className="mt-1 w-full rounded bg-surface-800 px-3 py-2 text-sm text-white"
            >
              <option value="house">House</option>
              <option value="apartment">Flat / apartment</option>
            </select>
          </label>
          <label className="text-xs text-surface-400">
            Asking price (GBP)
            <input
              type="number"
              value={appraisePrice}
              onChange={(e) => setAppraisePrice(e.target.value)}
              placeholder="325000"
              className="mt-1 w-full rounded bg-surface-800 px-3 py-2 text-sm text-white"
            />
          </label>
          <button
            onClick={() => appraisal.mutate()}
            disabled={!appraisePostcode || !appraisePrice || appraisal.isPending}
            className="self-end rounded-lg bg-brand-500 px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-brand-400 disabled:opacity-40"
          >
            {appraisal.isPending ? "Checking…" : "Price-check"}
          </button>
        </div>

        {appraisal.isError && (
          <p className="mt-3 text-sm text-rose-300">{(appraisal.error as Error).message}</p>
        )}

        {appraisal.data && (
          <div className="mt-4 border-t border-surface-800 pt-4">
            <p
              className={`text-lg font-semibold ${
                VERDICT_COLOUR[appraisal.data.verdict.label] ?? "text-surface-200"
              }`}
            >
              {appraisal.data.verdict.summary}
              {appraisal.data.verdict.difference_pct !== null && (
                <span className="ml-2 font-mono text-sm">
                  {appraisal.data.verdict.difference_pct > 0 ? "+" : ""}
                  {appraisal.data.verdict.difference_pct}%
                </span>
              )}
            </p>

            {appraisal.data.benchmark && (
              <p className="mt-1 text-sm text-surface-300">
                Asking {gbp(appraisal.data.asking_price)} against a benchmark of{" "}
                <strong className="text-white">{gbp(appraisal.data.benchmark)}</strong> —{" "}
                {appraisal.data.benchmark_basis}.
              </p>
            )}

            {appraisal.data.comparables.n > 0 ? (
              <p className="mt-2 text-xs text-surface-400">
                Based on <strong className="text-surface-200">{appraisal.data.comparables.n}</strong>{" "}
                sales at {appraisal.data.comparables.level.replace(/_/g, " ")}, ranging{" "}
                {gbp(appraisal.data.comparables.lower_quartile ?? 0)}–
                {gbp(appraisal.data.comparables.upper_quartile ?? 0)} (middle half), between{" "}
                {appraisal.data.comparables.oldest} and {appraisal.data.comparables.newest}.
                {appraisal.data.annual_growth !== null &&
                  ` District growth ${(appraisal.data.annual_growth * 100).toFixed(1)}% a year.`}
              </p>
            ) : (
              <p className="mt-2 text-xs text-amber-300">
                {appraisal.data.comparables.notes.join(" ")}
              </p>
            )}

            {appraisal.data.extrapolation?.note && (
              <p className="mt-2 text-xs text-amber-300/80">
                {appraisal.data.extrapolation.note}
              </p>
            )}

            <p className="mt-2 text-[11px] text-surface-500">{appraisal.data.disclaimer}</p>
          </div>
        )}
      </section>

      <Link
        to="/model-evaluation"
        className="glass-panel flex items-center gap-3 p-5 transition-colors hover:bg-surface-800/60"
      >
        <TrendingUp className="h-5 w-5 shrink-0 text-brand-400" />
        <div>
          <p className="font-semibold text-white">How much should you trust the value score?</p>
          <p className="text-sm text-surface-400">
            The fair-value reference and the model behind it, scored honestly.
          </p>
        </div>
      </Link>
    </div>
  );
}
