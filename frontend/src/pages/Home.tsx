import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Building2, FlaskConical, Map as MapIcon, Search } from "lucide-react";
import { apiFetch } from "@/lib/utils";
import { COUNTRIES, formatMoney, useCountryStore } from "@/stores/useCountryStore";
import { StatCardSkeleton } from "@/components/ui/Skeleton";

interface Coverage {
  municipalities: {
    municipality: string;
    properties: number;
    h3_cells: number;
    min_value: number;
    median_value: number;
    max_value: number;
    roll_year: number;
  }[];
  property_types: { property_type: string; n: number; median_value: number }[];
  total_properties: number;
}

interface EvaluationSummary {
  cross_validation: { model: string; strategy: string; r2: number; median_ape: number }[];
  residuals: { overall_median_pct_error: number };
  scope?: { rows_excluded: number };
}

const titleCase = (s: string) => s.charAt(0).toUpperCase() + s.slice(1).replace(/_/g, " ");

export default function Home() {
  const country = useCountryStore((s) => s.country);
  const countryMeta = COUNTRIES[country];
  const formatMoney2 = (value: number) => formatMoney(value, country);

  const { data: coverage, isLoading } = useQuery<Coverage>({
    queryKey: ["property-coverage", country],
    queryFn: () => apiFetch(`/properties/coverage?country=${country}`),
  });

  // One artifact per country. The two targets are different quantities — a
  // municipal valuation and a sale price — so each is scored on its own data and
  // a country without a report shows nothing rather than borrowing the other's.
  const { data: evaluation } = useQuery<EvaluationSummary>({
    queryKey: ["ml", "evaluation", country],
    queryFn: () => apiFetch(`/ml/evaluation?country=${country}`),
    retry: false,
  });

  const honest = evaluation?.cross_validation?.find(
    (r) => r.model === "lightgbm" && r.strategy === "spatial_block",
  );
  const naive = evaluation?.cross_validation?.find(
    (r) => r.model === "lightgbm_leaky_features" && r.strategy === "random_kfold",
  );

  if (isLoading) {
    return (
      <div className="grid gap-4 lg:grid-cols-3">
        <StatCardSkeleton />
        <StatCardSkeleton />
        <StatCardSkeleton />
      </div>
    );
  }

  const totalCells = coverage?.municipalities.reduce((s, m) => s + m.h3_cells, 0) ?? 0;

  return (
    <div className="space-y-8 animate-fade-in">
      <header>
        <h1 className="text-2xl font-bold gradient-text">Property Intelligence</h1>
        <p className="text-surface-400 text-sm mt-1">
          {countryMeta.name} · every figure comes from {countryMeta.valueLabel.toLowerCase()}{" "}
          data. {countryMeta.valueNote} There is no demo data.
        </p>
      </header>

      {/* Headline */}
      <section className="grid gap-4 lg:grid-cols-3">
        <div className="glass-panel stat-tile p-5">
          {/* This counts properties, not price records — one row per property in
              the coverage summary. That is effectively one valuation each in South
              Africa, but the UK holds 29.6m sales across 15.7m addresses, so the
              old "Recorded sales" label understated the sales and misnamed the
              number by half. */}
          <p className="text-xs uppercase tracking-wide text-surface-400">
            {country === "GB" ? "Addresses sold" : "Real valuations"}
          </p>
          <p className="mt-1 stat-figure font-bold text-white">
            {coverage?.total_properties.toLocaleString() ?? "—"}
          </p>
          <p className="mt-1 text-xs text-surface-500">
            across {coverage?.municipalities.length ?? 0}{" "}
            {countryMeta.regionLabelPlural.toLowerCase()} · {totalCells} H3 cells
          </p>
        </div>
        <div className="glass-panel stat-tile p-5">
          <p className="text-xs uppercase tracking-wide text-surface-400">Honest model accuracy</p>
          <p className="mt-1 stat-figure font-bold text-emerald-400">
            {honest ? honest.r2.toFixed(3) : "not yet"}
          </p>
          <p className="mt-1 text-xs text-surface-500">
            {honest ? (
              <>
                R² on unseen neighbourhoods
                {naive && ` · ${naive.r2.toFixed(3)} if you evaluate it carelessly`}
              </>
            ) : (
              // Better to say the model has not been scored here than to leave a
              // dash that reads as a failed request — or worse, to show South
              // Africa's number under a UK heading.
              <>no model has been evaluated for {countryMeta.name} yet</>
            )}
          </p>
        </div>
        <div className="glass-panel stat-tile p-5">
          <p className="text-xs uppercase tracking-wide text-surface-400">Median error</p>
          <p className="mt-1 stat-figure font-bold text-amber-400">
            {evaluation
              ? `${Math.round(evaluation.residuals.overall_median_pct_error * 100)}%`
              : "not yet"}
          </p>
          <p className="mt-1 text-xs text-surface-500">
            {evaluation
              ? (evaluation.scope?.rows_excluded ?? 0) > 0
                ? "on market property · too high for individual valuation"
                : "too high for individual valuation — see the model card"
              : `${countryMeta.valueLabel} data is loaded, but not yet modelled`}
          </p>
        </div>
      </section>

      {/* Call to the point of the project */}
      <Link
        to="/model-evaluation"
        className="glass-panel flex items-center justify-between gap-4 p-5 transition-colors hover:bg-surface-800/60"
      >
        <div className="flex items-start gap-3">
          <FlaskConical className="mt-0.5 h-5 w-5 shrink-0 text-brand-400" />
          <div>
            <p className="font-semibold text-white">How much of this model&rsquo;s accuracy is real?</p>
            <p className="text-sm text-surface-400">
              The same model scored four ways, and a careless split flatters it in both countries.
            </p>
          </div>
        </div>
        <ArrowRight className="h-4 w-4 shrink-0 text-brand-400" />
      </Link>

      {/* Coverage */}
      <section className="glass-panel p-5">
        <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold text-white">
          <Building2 className="h-3.5 w-3.5 text-brand-400" /> Where the data comes from
        </h2>
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-surface-800 text-left text-xs uppercase text-surface-500">
              <th className="pb-2">{countryMeta.regionLabel}</th>
              <th className="pb-2 text-right">Roll</th>
              <th className="pb-2 text-right">Properties</th>
              <th className="pb-2 text-right">Median</th>
              <th className="pb-2 text-right">Range</th>
            </tr>
          </thead>
          <tbody>
            {coverage?.municipalities.map((m) => (
              <tr key={m.municipality} className="border-b border-surface-800/50 last:border-0">
                <td className="py-2 capitalize text-surface-200">{m.municipality}</td>
                <td className="py-2 text-right font-mono text-surface-500">{m.roll_year}</td>
                <td className="py-2 text-right font-mono text-surface-300">
                  {m.properties.toLocaleString()}
                </td>
                <td className="py-2 text-right font-mono text-surface-300">
                  {formatMoney2(m.median_value)}
                </td>
                <td className="py-2 text-right font-mono text-xs text-surface-500">
                  {formatMoney2(m.min_value)} – {formatMoney2(m.max_value)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="mt-3 text-xs text-surface-500">
          {country === "ZA"
            ? "Cape Town publishes no open market-value layer and George withdrew its service, so neither appears here."
            : "A selection of English districts, chosen for spread across price and geography rather than for completeness."}{" "}
          Adding a {countryMeta.regionLabel.toLowerCase()} is a config entry, not new code.
        </p>
      </section>

      {/* Property mix */}
      <section className="glass-panel p-5">
        <h2 className="mb-3 text-sm font-semibold text-white">What kind of property</h2>
        <div className="space-y-2">
          {coverage?.property_types.map((t) => {
            const pct = (t.n / (coverage.total_properties || 1)) * 100;
            return (
              <div key={t.property_type} className="flex items-center gap-3 text-xs">
                <span className="w-28 shrink-0 text-surface-300">
                  {titleCase(t.property_type)}
                </span>
                <div className="h-3 flex-1 overflow-hidden rounded bg-surface-800">
                  <div className="h-full rounded bg-brand-500" style={{ width: `${pct}%` }} />
                </div>
                <span className="w-20 shrink-0 text-right font-mono text-surface-400">
                  {t.n.toLocaleString()}
                </span>
                <span className="w-24 shrink-0 text-right font-mono text-surface-500">
                  {formatMoney2(t.median_value)}
                </span>
              </div>
            );
          })}
        </div>
      </section>

      {/* Where to go next */}
      <section className="grid gap-4 sm:grid-cols-2">
        <Link
          to="/properties"
          className="glass-panel flex items-center gap-3 p-4 transition-colors hover:bg-surface-800/60"
        >
          <Search className="h-4 w-4 text-brand-400" />
          <div>
            <p className="text-sm font-medium text-white">Property search</p>
            <p className="text-xs text-surface-500">
              Look up any of the {coverage?.total_properties.toLocaleString()} valued properties
            </p>
          </div>
        </Link>
        <Link
          to="/map"
          className="glass-panel flex items-center gap-3 p-4 transition-colors hover:bg-surface-800/60"
        >
          <MapIcon className="h-4 w-4 text-brand-400" />
          <div>
            <p className="text-sm font-medium text-white">Interactive map</p>
            <p className="text-xs text-surface-500">Valuations across the Western Cape</p>
          </div>
        </Link>
      </section>
    </div>
  );
}
