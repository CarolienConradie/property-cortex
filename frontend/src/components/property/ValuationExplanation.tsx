import { useQuery } from "@tanstack/react-query";
import { AlertTriangle } from "lucide-react";
import { apiFetch, formatCurrency } from "@/lib/utils";
import {
  coverageSentence,
  intervalCaption,
  stalenessWarning,
  type StalenessFacts,
} from "@/lib/intervalCopy";
import { ChartSkeleton } from "@/components/ui/Skeleton";

export interface ValuationExplanationResponse {
  property_id: string;
  municipality: string;
  predicted_value: number;
  interval: {
    lower: number;
    upper: number;
    nominal_coverage: number;
    /** Absent on a response from a model trained before calibration existed. */
    method?: string;
    calibrated?: boolean;
    measured_coverage?: number | null;
    /** How much wider the correction made the raw quantile band. */
    widened_by?: number;
    uncalibrated?: { lower: number; upper: number };
  };
  roll_value: number | null;
  ratio_to_roll: number | null;
  neighbourhood_leave_one_out: boolean;
  explanation: {
    base_log_value: number;
    base_value: number;
    contributions: {
      feature: string;
      log_contribution: number;
      multiplier: number;
      value: string | number;
    }[];
  };
  model: {
    trained_at: string | null;
    training_rows: number;
    /** Absent on a model trained before staleness reporting existed. */
    staleness?: StalenessFacts;
    honest_metrics: {
      strategy?: string;
      r2?: number;
      median_abs_pct_error?: number;
      interval_nominal_coverage?: number;
      interval_empirical_coverage?: number;
      interval_method?: string;
      interval_uncalibrated_coverage?: number;
      interval_worst_group?: string | null;
      interval_worst_group_coverage?: number | null;
    };
  };
}

const FEATURE_LABELS: Record<string, string> = {
  neighbourhood_log_value: "Neighbourhood price level",
  neighbourhood_level: "Neighbourhood data quality",
  log_erf_size: "Plot size",
  latitude: "Latitude",
  longitude: "Longitude",
  property_type: "Property type",
  // Both of these are the district in an England-and-Wales build:
  // COUNTRY_REGION_SQL["GB"] is `lower(v.category)`, so `municipality` is the
  // normalised form of `category` and the model carries both. "Rates category"
  // was South Africa's — a rates category is a municipal valuation concept and
  // there has not been one in this database since the narrowing.
  category: "District as recorded",
  municipality: "District",
  use_class: "Use class",
  development: "Built or vacant",
  log_building_footprint_m2: "Building footprint",
  log_largest_building_m2: "Largest building",
  building_count: "Buildings on the plot",
  footprint_ratio: "Share of plot built on",
};

const label = (feature: string) => FEATURE_LABELS[feature] ?? feature.replace(/_/g, " ");

export default function ValuationExplanation({ propertyId }: { propertyId: string }) {
  const { data, isLoading, error } = useQuery<ValuationExplanationResponse>({
    queryKey: ["valuation-explanation", propertyId],
    queryFn: () => apiFetch(`/ml/valuation/${propertyId}`),
    enabled: !!propertyId,
    retry: false,
  });

  if (isLoading) return <ChartSkeleton height="h-80" />;

  if (error || !data) {
    // The server says why: no roll valuation at all, or an administrative parcel
    // whose roll value is not a price. A fixed message used to cover both, and
    // told the owner of an administrative parcel it had no valuation when it has one.
    return (
      <p className="text-sm text-surface-400">
        {error instanceof Error && error.message
          ? error.message
          : "The valuation model cannot explain this property."}
      </p>
    );
  }

  const { contributions, base_value } = data.explanation;
  const maxMagnitude = Math.max(...contributions.map((c) => Math.abs(c.log_contribution)), 0.01);
  const metrics = data.model.honest_metrics;

  return (
    <div className="space-y-5">
      {/* Estimate + interval */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs text-surface-400">Model estimate</p>
          <p className="text-3xl font-bold gradient-text">
            {formatCurrency(data.predicted_value)}
          </p>
          <p className="mt-1 text-xs text-surface-500">
            {intervalCaption(data.interval)} {formatCurrency(data.interval.lower)} –{" "}
            {formatCurrency(data.interval.upper)}
          </p>
          {/* What calibration cost in width. Shown because the honest interval is
              visibly wider than the one this replaced, and a reader comparing it
              against a screenshot deserves to see why rather than guess. */}
          {data.interval.uncalibrated != null && data.interval.widened_by != null && (
            <p className="mt-0.5 text-[11px] text-surface-600">
              {data.interval.widened_by.toFixed(2)}× wider than the uncalibrated{" "}
              {formatCurrency(data.interval.uncalibrated.lower)} –{" "}
              {formatCurrency(data.interval.uncalibrated.upper)}
            </p>
          )}
        </div>
        {data.roll_value != null && (
          <div className="text-right">
            <p className="text-xs text-surface-400">Last recorded sale</p>
            <p className="text-xl font-semibold text-white">{formatCurrency(data.roll_value)}</p>
            {data.ratio_to_roll != null && (
              <p className="text-xs text-surface-500">
                {/* Not "× the roll": the figure above it is a recorded sale
                    price, and a valuation roll is the South African quantity
                    this build no longer holds. The field keeps its name
                    because the API does. */}
                model is {data.ratio_to_roll.toFixed(2)}× the recorded sale
              </p>
            )}
          </div>
        )}
      </div>

      {/* The caveat travels with the number */}
      {metrics.median_abs_pct_error != null && (
        <div className="flex items-start gap-2 rounded-lg border border-amber-700/40 bg-amber-500/10 p-3">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
          <p className="text-xs text-amber-200">
            This model has a <strong>{Math.round(metrics.median_abs_pct_error * 100)}% median
            error</strong> on unseen neighbourhoods (R² {metrics.r2?.toFixed(2)} under spatial
            cross-validation). It is not suitable for valuing an individual property, a rates
            objection, or a lending decision.
            {coverageSentence(data.interval, metrics) != null &&
              ` ${coverageSentence(data.interval, metrics)}`}
          </p>
        </div>
      )}

      {stalenessWarning(data.model.staleness) != null && (
        <div className="flex items-start gap-2 rounded-lg border border-rose-700/40 bg-rose-500/10 p-3">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
          <p className="text-xs text-rose-200">
            <strong>This model is out of date.</strong>{" "}
            {stalenessWarning(data.model.staleness)} The estimate above is likely to be too
            low, and the interval around it is shifted with it.
          </p>
        </div>
      )}

      {/* Contributions */}
      <div>
        <p className="mb-1 text-xs text-surface-400">
          Starting from a base of {formatCurrency(base_value)}, each feature multiplies the
          estimate up (green) or down (rose). Contributions are additive in log space, so they
          combine by multiplication rather than by addition.
        </p>
        <div className="mt-3 space-y-2">
          {contributions.map((c) => {
            const width = (Math.abs(c.log_contribution) / maxMagnitude) * 50;
            const up = c.log_contribution >= 0;
            return (
              <div key={c.feature} className="flex items-center gap-3 text-xs">
                <span className="w-44 shrink-0 truncate text-surface-300" title={String(c.value)}>
                  {label(c.feature)}
                </span>
                <div className="flex h-4 flex-1 items-center">
                  <div className="flex w-1/2 justify-end">
                    {!up && (
                      <div
                        className="h-3 rounded-l bg-rose-500"
                        style={{ width: `${width * 2}%` }}
                      />
                    )}
                  </div>
                  <div className="h-4 w-px bg-surface-600" />
                  <div className="flex w-1/2">
                    {up && (
                      <div
                        className="h-3 rounded-r bg-emerald-500"
                        style={{ width: `${width * 2}%` }}
                      />
                    )}
                  </div>
                </div>
                <span
                  className={`w-16 shrink-0 text-right font-mono ${
                    up ? "text-emerald-400" : "text-rose-400"
                  }`}
                >
                  ×{c.multiplier.toFixed(2)}
                </span>
              </div>
            );
          })}
        </div>
      </div>

      <p className="border-t border-surface-800 pt-3 text-[11px] text-surface-500">
        {data.neighbourhood_leave_one_out
          ? "This property was in the training set, so its neighbourhood feature excludes its own value — otherwise it would partly be explaining itself."
          : "This property was not in the training set."}{" "}
        {/* "valuations" was the South African word for these. A Price Paid row is
            a recorded sale price — the distinction the project refuses to blur. */}
        Model trained on {data.model.training_rows.toLocaleString()} real recorded sales.
      </p>
    </div>
  );
}
