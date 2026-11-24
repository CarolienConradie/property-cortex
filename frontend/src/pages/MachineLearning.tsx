import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, Brain, FlaskConical, Layers, TrendingUp } from "lucide-react";
import { apiFetch } from "@/lib/utils";
import { COUNTRIES, useCountryStore } from "@/stores/useCountryStore";
import { ChartSkeleton } from "@/components/ui/Skeleton";
import { evaluationStatus, retryUnlessMissing } from "@/lib/evaluationStatus";

interface EvaluationReport {
  generated_at: string;
  dataset: { valuations: number; municipalities: string[] };
  cross_validation: { model: string; strategy: string; r2: number; median_ape: number }[];
  residuals: {
    overall_median_pct_error: number;
    by_property_type: {
      property_type: string;
      n: number;
      median_pct_error: number;
      median_residual: number;
    }[];
  };
  prediction_intervals: { nominal: number; empirical: number; median_width_ratio: number };
}

const pct = (v: number) => `${Math.round(v * 100)}%`;

/**
 * What the served model is and how it behaves.
 *
 * This page previously read MLPrediction rows written by the legacy
 * PredictionService, which depends on the feature_store table. Neither the
 * valuation rolls nor Price Paid populate that table, so both panels were
 * permanently empty. It now describes the model that is actually served through
 * /ml/valuation, and says plainly where a country has not been modelled yet.
 */
export default function MachineLearning() {
  const country = useCountryStore((s) => s.country);
  const meta = COUNTRIES[country];

  const { data, isLoading, error } = useQuery<EvaluationReport>({
    queryKey: ["ml", "evaluation", country],
    queryFn: () => apiFetch(`/ml/evaluation?country=${country}`),
    retry: retryUnlessMissing,
  });

  const lgbm = (data?.cross_validation ?? []).filter((r) => r.model === "lightgbm");
  const honest = lgbm.find((r) => r.strategy === "spatial_block");
  const crossTown = lgbm.find((r) => r.strategy === "cross_town");

  return (
    <div className="space-y-6 animate-fade-in">
      <header>
        <h1 className="text-2xl font-bold text-white flex items-center gap-2">
          <Brain className="w-5 h-5 text-brand-400" /> Machine learning
        </h1>
        <p className="text-surface-400 text-sm mt-1">
          One model per country, scored on held-out neighbourhoods. {meta.name} predicts{" "}
          {meta.valueLabel.toLowerCase()}.
        </p>
      </header>

      {isLoading ? (
        <ChartSkeleton height="h-64" />
      ) : evaluationStatus({ data, error }) === "unavailable" ? (
        <div className="glass-panel flex items-start gap-3 p-6">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-400" />
          <div>
            <p className="font-semibold text-white">The evaluation report could not be loaded</p>
            <p className="mt-1 text-sm text-surface-400">
              The request failed, which says nothing about whether {meta.name} has a model.
              Reload once the API is running.
            </p>
          </div>
        </div>
      ) : !data ? (
        <div className="glass-panel flex items-start gap-3 p-6">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-400" />
          <div>
            <p className="font-semibold text-white">No model has been evaluated for {meta.name}</p>
            <p className="mt-1 text-sm text-surface-400">
              Each country is scored on its own data, because what a country publishes as a
              property value is rarely the same quantity twice. Generate this one with{" "}
              <code className="rounded bg-surface-800 px-1 py-0.5 text-xs">
                python scripts/generate_evaluation_report.py --country {country}
              </code>
            </p>
          </div>
        </div>
      ) : (
        <>
          <section className="grid gap-4 sm:grid-cols-3">
            <div className="glass-panel p-5">
              <p className="text-xs uppercase tracking-wide text-surface-400">Honest R²</p>
              <p className="mt-1 text-3xl font-bold text-emerald-400">
                {honest?.r2.toFixed(3) ?? "—"}
              </p>
              <p className="mt-1 text-xs text-surface-500">on unseen neighbourhoods</p>
            </div>
            <div className="glass-panel p-5">
              <p className="text-xs uppercase tracking-wide text-surface-400">Median error</p>
              <p className="mt-1 text-3xl font-bold text-amber-400">
                {pct(data.residuals.overall_median_pct_error)}
              </p>
              <p className="mt-1 text-xs text-surface-500">too high for individual valuation</p>
            </div>
            <div className="glass-panel p-5">
              <p className="text-xs uppercase tracking-wide text-surface-400">Cross-region</p>
              <p className="mt-1 text-3xl font-bold text-sky-400">
                {crossTown?.r2.toFixed(3) ?? "—"}
              </p>
              <p className="mt-1 text-xs text-surface-500">
                in a {meta.regionLabel.toLowerCase()} it has never seen
              </p>
            </div>
          </section>

          <section className="glass-panel p-5">
            <h2 className="text-sm font-semibold text-white flex items-center gap-2 mb-1">
              <Layers className="w-4 h-4 text-brand-400" /> Where it fails
            </h2>
            <p className="text-xs text-surface-400 mb-3">
              Error by property class, measured out-of-fold. Value drivers differ sharply between
              them, which is why they are scored separately rather than averaged into one number.
            </p>
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-surface-800 text-left text-xs uppercase text-surface-500">
                  <th className="pb-2">Type</th>
                  <th className="pb-2 text-right">Properties</th>
                  <th className="pb-2 text-right">Median error</th>
                  <th className="pb-2 text-right">Bias</th>
                </tr>
              </thead>
              <tbody>
                {data.residuals.by_property_type.map((row) => (
                  <tr key={row.property_type} className="border-b border-surface-800/50 last:border-0">
                    <td className="py-2 capitalize text-surface-200">
                      {row.property_type.replace("_", " ")}
                    </td>
                    <td className="py-2 text-right font-mono text-surface-400">
                      {row.n.toLocaleString()}
                    </td>
                    <td
                      className={`py-2 text-right font-mono ${
                        row.median_pct_error > 0.85 ? "text-rose-400" : "text-surface-200"
                      }`}
                    >
                      {pct(row.median_pct_error)}
                    </td>
                    <td className="py-2 text-right font-mono text-surface-500">
                      {row.median_residual > 0 ? "over" : "under"}-predicts
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>

          <section className="glass-panel p-5">
            <h2 className="text-sm font-semibold text-white flex items-center gap-2 mb-1">
              <TrendingUp className="w-4 h-4 text-brand-400" /> Prediction intervals
            </h2>
            <p className="text-xs text-surface-400">
              Built for {pct(data.prediction_intervals.nominal)} coverage, they achieve{" "}
              <strong className="text-rose-300">{pct(data.prediction_intervals.empirical)}</strong>{" "}
              while already being {data.prediction_intervals.median_width_ratio.toFixed(1)}× wide.
              They are miscalibrated, and saying so is safer than showing a confident-looking range.
            </p>
          </section>
        </>
      )}

      <Link
        to="/model-evaluation"
        className="glass-panel flex items-center gap-3 p-5 transition-colors hover:bg-surface-800/60"
      >
        <FlaskConical className="h-5 w-5 shrink-0 text-brand-400" />
        <div>
          <p className="font-semibold text-white">How much of this accuracy is real?</p>
          <p className="text-sm text-surface-400">
            The same model scored five ways — and a careless split flatters it.
          </p>
        </div>
      </Link>
    </div>
  );
}
