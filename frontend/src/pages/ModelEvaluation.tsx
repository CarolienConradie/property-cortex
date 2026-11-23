import { useQuery } from "@tanstack/react-query";
import {
  biasAsPercentage,
  crossTownSummary,
  crossTownVerdict,
  temporalSummary,
} from "@/lib/evaluationCopy";
import {
  AlertTriangle,
  ArrowDownRight,
  CheckCircle2,
  FlaskConical,
  CalendarClock,
  Globe2,
  MapPin,
  Shuffle,
  XCircle,
} from "lucide-react";
import { apiFetch } from "@/lib/utils";
import { formatMoney } from "@/stores/useCountryStore";
import CoverageMap from "@/components/map/CoverageMap";
import { ChartSkeleton, StatCardSkeleton } from "@/components/ui/Skeleton";
import { evaluationStatus, retryUnlessMissing } from "@/lib/evaluationStatus";

interface CrossValidationRow {
  model: string;
  strategy: string;
  r2: number;
  r2_sd: number | null;
  mae_log: number;
  median_ape: number;
  n_test: number;
  folds: number;
}

/** What the published numbers are scored on. Absent from reports generated before
 *  scoping existed, and a no-op (nothing excluded) for the UK. */
interface EvaluationScope {
  name: string;
  excluded_use_classes: string[];
  rows_all: number;
  rows_excluded: number;
  all_rows_model?: {
    median_pct_error_all_parcels: number;
    median_pct_error_market_rows: number;
    median_pct_error_administrative_rows: number;
    r2_pooled_all_parcels: number;
    r2_pooled_market_rows: number;
  };
  market_model_r2_pooled?: number;
}

interface EvaluationReport {
  generated_at: string;
  scope?: EvaluationScope;
  dataset: {
    valuations: number;
    municipalities: string[];
    h3_cells: number;
    median_value: number;
    min_value: number;
    max_value: number;
  };
  cross_validation: CrossValidationRow[];
  feature_ablation: {
    strategy: string;
    current: number;
    without_amenities: number;
    with_raw_coordinates: number;
  }[];
  residuals: {
    overall_median_pct_error: number;
    by_property_type: {
      property_type: string;
      n: number;
      median_value: number;
      median_pct_error: number;
      median_residual: number;
    }[];
    by_value_decile: {
      value_decile: number;
      n: number;
      lowest: number;
      highest: number;
      median_pct_error: number;
      median_residual: number;
    }[];
    by_geocode_accuracy: {
      location_accuracy: string;
      n: number;
      median_pct_error: number;
    }[];
  };
  prediction_intervals: {
    nominal: number;
    empirical: number;
    median_width_ratio: number;
    /** The same uncalibrated interval, re-measured when the conformal result was
     *  produced. Present only on an artifact patched by
     *  scripts/measure_conformal_intervals.py. */
    remeasured?: CoverageBlock & { trained_on?: string };
    remeasured_at?: string;
  };
  /** Absent on every report generated before the temporal split existed, and on
   *  any dataset without a usable time axis — a valuation roll holds one year. */
  temporal_evaluation?: {
    last_complete_year: number | null;
    temporal: {
      r2: number;
      r2_sd: number;
      median_ape: number;
      median_bias: number;
      baseline_r2: number;
      folds: { test_year: number; trained_through: number; median_bias: number }[];
    };
    without_sale_year?: { r2: number; median_ape: number; median_bias: number };
    by_horizon?: {
      cutoff: number;
      years: {
        year: number;
        years_ahead: number;
        n: number;
        r2: number;
        median_ape: number;
        median_bias: number;
        median_price_vs_cutoff: number;
      }[];
    };
  };
  /** Absent on every report generated before conformal calibration existed. */
  conformal_intervals?: {
    nominal: number;
    folds: number;
    raw_quantile: CoverageBlock;
    calibrated_in_sample: CoverageBlock;
    calibrated_spatially: CoverageBlock;
    serving?: { correction: number; group_column: string | null; calibration_rows: number };
  };
}

interface CoverageBlock {
  nominal?: number;
  empirical: number;
  median_width_ratio: number;
  n?: number;
  worst_group?: string;
  worst_group_coverage?: number;
  by_group?: { group: string; n: number; empirical: number; median_width_ratio: number }[];
}

const STRATEGY_META: Record<
  string,
  { label: string; blurb: string; icon: typeof Shuffle; tone: string }
> = {
  random_kfold: {
    label: "Random k-fold",
    blurb: "Rows split at random. Every test neighbourhood also appears in training.",
    icon: Shuffle,
    tone: "text-rose-600 dark:text-rose-400",
  },
  spatial_block: {
    label: "Spatial blocks",
    blurb: "Whole neighbourhoods held out. No test property has a neighbour in training.",
    icon: MapPin,
    tone: "text-emerald-600 dark:text-emerald-400",
  },
  cross_town: {
    label: "Cross-district",
    blurb: "Trained on one district, tested on another it has never seen.",
    icon: Globe2,
    tone: "text-slate-600 dark:text-slate-300",
  },
  temporal: {
    label: "Temporal",
    blurb: "Trained on every sale before a year, tested on that year. The only split that holds out time.",
    icon: CalendarClock,
    tone: "text-amber-600 dark:text-amber-400",
  },
};

// Was a local helper hardcoded to ZAR, left behind by the narrowing to
// England and Wales: it rendered HM Land Registry sale prices with a rand sign.
const money = formatMoney;

const pct = (value: number) => `${(value * 100).toFixed(0)}%`;

function r2Colour(r2: number) {
  if (r2 >= 0.8) return "bg-rose-500";
  if (r2 >= 0.4) return "bg-emerald-500";
  return "bg-slate-500";
}

export default function ModelEvaluation() {
  const { data, isLoading, error } = useQuery<EvaluationReport>({
    queryKey: ["ml", "evaluation"],
    queryFn: () => apiFetch<EvaluationReport>("/ml/evaluation"),
    retry: retryUnlessMissing,
  });

  if (isLoading) {
    return (
      <div className="space-y-6">
        <StatCardSkeleton />
        <ChartSkeleton />
      </div>
    );
  }

  if (error || !data) {
    // A 404 means no report exists; anything else means we could not find out,
    // and telling someone to generate a report the server failed to send is
    // the wrong advice.
    const missing = evaluationStatus({ data, error }) === "not_evaluated";
    return (
      <div className="rounded-lg border border-amber-300 bg-amber-50 p-6 dark:border-amber-800 dark:bg-amber-950">
        <div className="flex items-start gap-3">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />
          <div>
            <h2 className="font-semibold text-amber-900 dark:text-amber-200">
              {missing ? "Evaluation report not available" : "The evaluation report could not be loaded"}
            </h2>
            <p className="mt-1 text-sm text-amber-800 dark:text-amber-300">
              {missing ? (
                <>
                  Generate it with{" "}
                  {/* --country is required: the script's default is ZA, a country
                      this build no longer models. */}
                  <code className="rounded bg-amber-100 px-1 py-0.5 text-xs dark:bg-amber-900">
                    PYTHONPATH=src/backend python scripts/generate_evaluation_report.py --country GB
                  </code>
                </>
              ) : (
                "The request failed, which says nothing about whether a report exists. Reload once the API is running."
              )}
            </p>
          </div>
        </div>
      </div>
    );
  }

  // The argument depends on reading these in descending order of honesty, so the
  // report's alphabetical ordering is overridden here.
  const STRATEGY_ORDER = ["random_kfold", "spatial_block", "cross_town", "temporal"];
  const lgbm = data.cross_validation
    .filter((r) => r.model === "lightgbm")
    .sort((a, b) => STRATEGY_ORDER.indexOf(a.strategy) - STRATEGY_ORDER.indexOf(b.strategy));
  const leaky = data.cross_validation.find((r) => r.model === "lightgbm_leaky_features");
  const naive = leaky?.r2 ?? lgbm.find((r) => r.strategy === "random_kfold")?.r2 ?? 0;
  const honest = lgbm.find((r) => r.strategy === "spatial_block")?.r2 ?? 0;
  const crossTown = lgbm.find((r) => r.strategy === "cross_town")?.r2 ?? 0;
  const scope = data.scope;
  const scoped = (scope?.rows_excluded ?? 0) > 0;

  const rows = [
    leaky
      ? {
          label: "Leaky features + random k-fold",
          sub: "Neighbourhood averages computed across train and test together",
          r2: leaky.r2,
          err: leaky.median_ape,
          verdict: "The number a careless analysis publishes",
          bad: true,
        }
      : null,
    ...lgbm.map((r) => ({
      label: `Correct features + ${STRATEGY_META[r.strategy]?.label.toLowerCase() ?? r.strategy}`,
      sub: STRATEGY_META[r.strategy]?.blurb ?? "",
      r2: r.r2,
      err: r.median_ape,
      verdict:
        r.strategy === "random_kfold"
          ? "Still wrong — the split is the larger leak"
          : r.strategy === "spatial_block"
            ? "Honest: performance in an unseen neighbourhood"
            : r.strategy === "temporal"
              ? "The deployment case: a year that had not happened yet"
              : crossTownVerdict(r.r2),
      bad: r.strategy === "random_kfold",
    })),
  ].filter(Boolean) as {
    label: string;
    sub: string;
    r2: number;
    err: number;
    verdict: string;
    bad: boolean;
  }[];

  return (
    <div className="space-y-8">
      <header>
        <div className="flex items-center gap-2 text-sm font-medium text-emerald-600 dark:text-emerald-400">
          <FlaskConical className="h-4 w-4" />
          Model evaluation
        </div>
        <h1 className="mt-1 text-2xl font-bold text-slate-900 dark:text-slate-50">
          How much of this model&rsquo;s accuracy is real?
        </h1>
        <p className="mt-2 max-w-3xl text-slate-600 dark:text-slate-400">
          One model, one feature set, {data.dataset.valuations.toLocaleString()} real recorded
          sales{scoped ? " of market property" : ""}. The only thing that changes below is{" "}
          <strong>how the data is divided</strong>. Most applications hide their evaluation. This
          page is the project.
        </p>
        {scoped && scope?.all_rows_model && (
          // Scoping a target is exactly how an evaluation starts to flatter itself,
          // so the page says what was left out, why, and what it costs to include.
          <p className="mt-3 max-w-3xl text-sm text-slate-500 dark:text-slate-400">
            <strong className="text-slate-700 dark:text-slate-300">
              {scope.rows_excluded.toLocaleString()} administrative parcels are left out
            </strong>{" "}
            — {scope.excluded_use_classes.map((c) => c.replace(/_/g, " ")).join(", ")} land, whose
            roll values are administrative figures rather than prices. The model scored{" "}
            {pct(scope.all_rows_model.median_pct_error_administrative_rows)} error on them. Kept in,
            the headline would read {pct(scope.all_rows_model.median_pct_error_all_parcels)}; but
            scored on the same market properties, the model trained with them is worse —{" "}
            {pct(scope.all_rows_model.median_pct_error_market_rows)} error against{" "}
            {pct(data.residuals.overall_median_pct_error)}
            {scope.market_model_r2_pooled != null && (
              <>
                , R² {scope.all_rows_model.r2_pooled_market_rows.toFixed(3)} against{" "}
                {scope.market_model_r2_pooled.toFixed(3)}
              </>
            )}
            . Leaving them out improves the model, not just the number.
          </p>
        )}
      </header>

      {/* Headline */}
      <section className="grid gap-4 sm:grid-cols-3">
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-5 dark:border-rose-900 dark:bg-rose-950/40">
          <div className="text-xs font-semibold uppercase tracking-wide text-rose-700 dark:text-rose-400">
            Naive estimate
          </div>
          <div className="mt-2 text-3xl font-bold text-rose-900 dark:text-rose-200">
            {naive.toFixed(3)}
          </div>
          <p className="mt-1 text-sm text-rose-800 dark:text-rose-300">
            R² with leaked neighbourhoods
          </p>
        </div>
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-5 dark:border-emerald-900 dark:bg-emerald-950/40">
          <div className="text-xs font-semibold uppercase tracking-wide text-emerald-700 dark:text-emerald-400">
            Honest estimate
          </div>
          <div className="mt-2 text-3xl font-bold text-emerald-900 dark:text-emerald-200">
            {honest.toFixed(3)}
          </div>
          <p className="mt-1 text-sm text-emerald-800 dark:text-emerald-300">
            R² on unseen neighbourhoods
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-slate-50 p-5 dark:border-slate-700 dark:bg-slate-900">
          <div className="flex items-center gap-1 text-xs font-semibold uppercase tracking-wide text-slate-600 dark:text-slate-400">
            <ArrowDownRight className="h-3.5 w-3.5" />
            The illusion
          </div>
          <div className="mt-2 text-3xl font-bold text-slate-900 dark:text-slate-100">
            {(naive - honest).toFixed(3)}
          </div>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
            R² that evaporates under an honest split
          </p>
        </div>
      </section>

      <CoverageMap />

      {/* Comparison table */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-700 dark:bg-slate-900">
        <h2 className="text-lg font-semibold text-slate-900 dark:text-slate-100">
          The same model, evaluated five ways
        </h2>
        <div className="mt-4 space-y-3">
          {rows.map((row) => (
            <div key={row.label} className="grid items-center gap-3 sm:grid-cols-[1fr_auto]">
              <div>
                <div className="flex items-center gap-2">
                  {row.bad ? (
                    <XCircle className="h-4 w-4 shrink-0 text-rose-500" />
                  ) : row.r2 > 0.3 ? (
                    <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-500" />
                  ) : (
                    <AlertTriangle className="h-4 w-4 shrink-0 text-slate-400" />
                  )}
                  <span className="font-medium text-slate-900 dark:text-slate-100">{row.label}</span>
                </div>
                <p className="ml-6 text-sm text-slate-500 dark:text-slate-400">{row.sub}</p>
                <p className="ml-6 text-xs italic text-slate-400 dark:text-slate-500">
                  {row.verdict}
                </p>
                <div className="ml-6 mt-1.5 h-2 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
                  <div
                    className={`h-full rounded-full ${r2Colour(row.r2)}`}
                    style={{ width: `${Math.max(0, Math.min(1, row.r2)) * 100}%` }}
                  />
                </div>
              </div>
              <div className="ml-6 flex gap-6 sm:ml-0 sm:justify-end">
                <div className="text-right">
                  <div className="text-xs uppercase text-slate-400">R²</div>
                  <div className="font-mono text-lg font-semibold text-slate-900 dark:text-slate-100">
                    {row.r2.toFixed(3)}
                  </div>
                </div>
                <div className="text-right">
                  <div className="text-xs uppercase text-slate-400">Median error</div>
                  <div className="font-mono text-lg font-semibold text-slate-900 dark:text-slate-100">
                    {pct(row.err)}
                  </div>
                </div>
              </div>
            </div>
          ))}
        </div>
        <p className="mt-4 border-t border-slate-100 pt-3 text-sm text-slate-500 dark:border-slate-800 dark:text-slate-400">
          {crossTownSummary(crossTown)}
        </p>
        {data.temporal_evaluation != null && (
          <p className="mt-2 text-sm text-slate-500 dark:text-slate-400">
            {temporalSummary(
              data.temporal_evaluation.temporal.r2,
              data.temporal_evaluation.temporal.median_bias,
            )}
          </p>
        )}
      </section>

      {/* Honest limits */}
      <section className="rounded-xl border border-amber-200 bg-amber-50 p-5 dark:border-amber-900 dark:bg-amber-950/40">
        <div className="flex items-start gap-3">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />
          <div>
            <h2 className="font-semibold text-amber-900 dark:text-amber-200">
              What this model must not be used for
            </h2>
            <p className="mt-1 text-sm text-amber-800 dark:text-amber-300">
              A median error of {pct(data.residuals.overall_median_pct_error)} makes individual
              property valuation indefensible. Do not use it for rates objections, lending,
              insurance, or any decision attached to a specific address. It is defensible for
              comparing broad price levels between neighbourhoods.
            </p>
          </div>
        </div>
      </section>

      {/* How the failure is shaped: one model, frozen at a cutoff, asked about
          each following year. A single temporal score hides this. */}
      {data.temporal_evaluation?.by_horizon != null && (
        <section className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-700 dark:bg-slate-900">
          <h2 className="text-lg font-semibold text-slate-900 dark:text-slate-100">
            What happens as the model ages
          </h2>
          <p className="mt-1 max-w-3xl text-sm text-slate-500 dark:text-slate-400">
            One model, trained once on every sale through{" "}
            {data.temporal_evaluation.by_horizon.cutoff}, then asked about each year after it.{" "}
            <strong>sale_year is a feature</strong>, and a gradient-boosted tree cannot split
            past the largest value it was trained on — so every year below lands in the leaf
            for {data.temporal_evaluation.by_horizon.cutoff}. The model does not decline to
            answer. It answers with the last year it knows.
          </p>
          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-left text-xs uppercase text-slate-400 dark:border-slate-700">
                  <th className="pb-2 pr-4 font-medium">Year</th>
                  <th className="pb-2 pr-4 text-right font-medium">Ahead</th>
                  <th className="pb-2 pr-4 text-right font-medium">Median error</th>
                  <th className="pb-2 pr-4 text-right font-medium">Model bias</th>
                  <th className="pb-2 text-right font-medium">Median price</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {data.temporal_evaluation.by_horizon.years.map((row) => (
                  <tr key={row.year}>
                    <td className="py-2 pr-4 font-mono tabular-nums text-slate-700 dark:text-slate-300">
                      {row.year}
                    </td>
                    <td className="py-2 pr-4 text-right text-slate-400">+{row.years_ahead}</td>
                    <td className="py-2 pr-4 text-right font-mono tabular-nums">
                      {pct(row.median_ape)}
                    </td>
                    <td className="py-2 pr-4 text-right font-mono tabular-nums text-rose-600 dark:text-rose-400">
                      {(biasAsPercentage(row.median_bias) * 100).toFixed(0)}%
                    </td>
                    <td className="py-2 text-right font-mono tabular-nums text-slate-500">
                      {row.median_price_vs_cutoff.toFixed(2)}×
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="mt-3 rounded-lg bg-slate-50 p-3 text-sm text-slate-600 dark:bg-slate-800/50 dark:text-slate-300">
            Read the last two columns together: the shortfall grows as prices rise above the
            level the model was frozen at, because nothing in the feature set can express a
            price level it never saw. This is not a tuning problem —{" "}
            <strong>it is what trees are</strong>, and it is why a model like this needs
            retraining on a schedule rather than a better validation score. The last column is
            the <em>median</em> sale price against the cutoff year, which conflates price
            change with a change in what happened to sell — the reason this project builds a
            repeat-sales index elsewhere. Read it for direction, not as a number to subtract.
          </p>
        </section>
      )}

      {/* Prediction intervals */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-700 dark:bg-slate-900">
        <h2 className="text-lg font-semibold text-slate-900 dark:text-slate-100">
          Prediction intervals
        </h2>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
          Held out spatially — so the coverage below is what you would actually get in an unseen
          neighbourhood, not on rows the model has already seen.
        </p>

        {/* The calibration comparison. Three methods, one frame, one set of folds:
            the only thing that changes between rows is where the correction was
            learned from, which is the whole finding. */}
        {data.conformal_intervals != null && (
          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-left text-xs uppercase text-slate-400 dark:border-slate-700">
                  <th className="pb-2 pr-4 font-medium">Method</th>
                  <th className="pb-2 pr-4 text-right font-medium">Coverage</th>
                  <th className="pb-2 pr-4 text-right font-medium">Width</th>
                  <th className="pb-2 font-medium">Guarantee</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {(
                  [
                    [
                      "Quantile regression",
                      "What this app served until now",
                      data.conformal_intervals.raw_quantile,
                      "None",
                      false,
                    ],
                    [
                      "Conformal, calibrated in-sample",
                      "Corrected using rows from the neighbourhoods it trained on",
                      data.conformal_intervals.calibrated_in_sample,
                      "Void — calibration rows are not exchangeable with test rows",
                      false,
                    ],
                    [
                      "Conformal, calibrated on held-out blocks",
                      "Corrected using whole H3 blocks absent from training",
                      data.conformal_intervals.calibrated_spatially,
                      `≥ ${pct(data.conformal_intervals.nominal)}`,
                      true,
                    ],
                  ] as [string, string, CoverageBlock, string, boolean][]
                ).map(([label, blurb, block, guarantee, highlight]) => (
                  <tr
                    key={label}
                    className={
                      highlight ? "bg-emerald-50/60 dark:bg-emerald-950/20" : undefined
                    }
                  >
                    <td className="py-2 pr-4">
                      <div
                        className={
                          highlight
                            ? "font-semibold text-slate-900 dark:text-slate-100"
                            : "text-slate-700 dark:text-slate-300"
                        }
                      >
                        {label}
                      </div>
                      <div className="text-xs text-slate-400">{blurb}</div>
                    </td>
                    <td className="py-2 pr-4 text-right font-mono tabular-nums">
                      {pct(block.empirical)}
                    </td>
                    <td className="py-2 pr-4 text-right font-mono tabular-nums text-slate-500">
                      {block.median_width_ratio.toFixed(2)}×
                    </td>
                    <td className="py-2 text-xs text-slate-500">{guarantee}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="mt-3 rounded-lg bg-slate-50 p-3 text-sm text-slate-600 dark:bg-slate-800/50 dark:text-slate-300">
              The middle row is the point. Conformal prediction guarantees coverage only when
              the rows it calibrates on are exchangeable with the rows it predicts — and rows
              from neighbourhoods the model trained on are not: their errors are far smaller
              than an unseen neighbourhood's. Calibrated that way the correction comes out near
              zero and buys almost nothing, while still carrying the language of a guarantee.
              The same arithmetic, calibrated on whole blocks held out of training, reaches the
              nominal level. <strong>Where the calibration rows come from is the result.</strong>
            </p>
            {data.conformal_intervals.calibrated_spatially.by_group != null && (
              <div className="mt-4">
                <div className="text-xs uppercase text-slate-400">
                  Calibrated coverage by build form
                </div>
                <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                  The guarantee above is <em>marginal</em> — an average over every home. It is
                  the honest overall figure and it is not a promise about one property, so the
                  breakdown is published beside it.
                </p>
                <div className="mt-2 flex flex-wrap gap-3">
                  {data.conformal_intervals.calibrated_spatially.by_group.map((row) => (
                    <div
                      key={row.group}
                      className="rounded-lg border border-slate-200 px-3 py-2 dark:border-slate-700"
                    >
                      <div className="text-xs capitalize text-slate-500">
                        {row.group.replace(/_/g, "-")}
                      </div>
                      <div className="font-mono text-lg tabular-nums text-slate-900 dark:text-slate-100">
                        {pct(row.empirical)}
                      </div>
                      <div className="text-[11px] text-slate-400">
                        {row.n.toLocaleString()} sales · {row.median_width_ratio.toFixed(2)}×
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
        {/* The pre-calibration view, kept for an artifact with no conformal
            section — every report generated before this existed. */}
        {data.conformal_intervals == null && (
        <div className="mt-4 grid gap-4 sm:grid-cols-3">
          <div>
            <div className="text-xs uppercase text-slate-400">Nominal coverage</div>
            <div className="font-mono text-2xl font-semibold text-slate-900 dark:text-slate-100">
              {pct(data.prediction_intervals.nominal)}
            </div>
          </div>
          <div>
            <div className="text-xs uppercase text-slate-400">Empirical coverage</div>
            <div className="font-mono text-2xl font-semibold text-slate-900 dark:text-slate-100">
              {pct(data.prediction_intervals.empirical)}
            </div>
          </div>
          <div>
            <div className="text-xs uppercase text-slate-400">Median interval width</div>
            <div className="font-mono text-2xl font-semibold text-slate-900 dark:text-slate-100">
              {data.prediction_intervals.median_width_ratio.toFixed(1)}×
            </div>
          </div>
        </div>
        )}
        {data.conformal_intervals == null &&
          data.prediction_intervals.empirical < data.prediction_intervals.nominal - 0.05 && (
          <p className="mt-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-800 dark:bg-rose-950/40 dark:text-rose-300">
            <strong>These intervals are miscalibrated.</strong> They are built to contain{" "}
            {pct(data.prediction_intervals.nominal)} of true values but actually contain{" "}
            {pct(data.prediction_intervals.empirical)} — and they are already{" "}
            {data.prediction_intervals.median_width_ratio.toFixed(1)}× wide. The quantiles are
            fitted within folds and, like the point estimate, do not transfer to an unseen
            neighbourhood. Reported rather than hidden, because an over-confident interval is
            more dangerous than a wide one.
          </p>
        )}
      </section>

      {/* Failure modes */}
      <section className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-700 dark:bg-slate-900">
          <h2 className="text-lg font-semibold text-slate-900 dark:text-slate-100">
            Error by property type
          </h2>
          <table className="mt-3 w-full text-sm">
            <thead>
              <tr className="border-b border-slate-100 text-left text-xs uppercase text-slate-400 dark:border-slate-800">
                <th className="pb-2">Type</th>
                <th className="pb-2 text-right">n</th>
                <th className="pb-2 text-right">Median value</th>
                <th className="pb-2 text-right">Median error</th>
              </tr>
            </thead>
            <tbody>
              {data.residuals.by_property_type.map((row) => (
                <tr
                  key={row.property_type}
                  className="border-b border-slate-50 last:border-0 dark:border-slate-800"
                >
                  <td className="py-2 capitalize text-slate-700 dark:text-slate-300">
                    {row.property_type.replace("_", " ")}
                  </td>
                  <td className="py-2 text-right font-mono text-slate-500">
                    {row.n.toLocaleString()}
                  </td>
                  <td className="py-2 text-right font-mono text-slate-500">
                    {money(row.median_value)}
                  </td>
                  <td
                    className={`py-2 text-right font-mono font-semibold ${
                      row.median_pct_error > 0.85 ? "text-rose-600" : "text-slate-700 dark:text-slate-300"
                    }`}
                  >
                    {pct(row.median_pct_error)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-3 text-xs text-slate-500 dark:text-slate-400">
            Farms and vacant land are worst — their value depends on water rights and improvements
            the valuation roll does not publish.
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-700 dark:bg-slate-900">
          <h2 className="text-lg font-semibold text-slate-900 dark:text-slate-100">
            Regression to the mean
          </h2>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            Deprived of the neighbourhood&rsquo;s own price level, the model falls back towards the
            population average — over-predicting cheap properties and under-predicting expensive
            ones.
          </p>
          <div className="mt-4 space-y-1.5">
            {data.residuals.by_value_decile.map((row) => {
              const width = Math.min(100, Math.abs(row.median_residual) * 45);
              const over = row.median_residual > 0;
              return (
                <div key={row.value_decile} className="flex items-center gap-2 text-xs">
                  <span className="w-24 shrink-0 text-right font-mono text-slate-400">
                    {money(row.lowest)}
                  </span>
                  <div className="flex h-4 flex-1 items-center">
                    <div className="flex w-1/2 justify-end">
                      {!over && (
                        <div
                          className="h-3 rounded-l bg-sky-500"
                          style={{ width: `${width}%` }}
                        />
                      )}
                    </div>
                    <div className="h-4 w-px bg-slate-300 dark:bg-slate-600" />
                    <div className="flex w-1/2">
                      {over && (
                        <div
                          className="h-3 rounded-r bg-amber-500"
                          style={{ width: `${width}%` }}
                        />
                      )}
                    </div>
                  </div>
                  <span className="w-12 shrink-0 font-mono text-slate-500">
                    {row.median_residual > 0 ? "+" : ""}
                    {row.median_residual.toFixed(2)}
                  </span>
                </div>
              );
            })}
          </div>
          <div className="mt-3 flex gap-4 text-xs text-slate-500">
            <span className="flex items-center gap-1">
              <span className="inline-block h-2 w-3 rounded bg-sky-500" /> under-predicted
            </span>
            <span className="flex items-center gap-1">
              <span className="inline-block h-2 w-3 rounded bg-amber-500" /> over-predicted
            </span>
          </div>
        </div>
      </section>

      {/* Ablation + geocoding */}
      <section className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-700 dark:bg-slate-900">
          <h2 className="text-lg font-semibold text-slate-900 dark:text-slate-100">
            Which features actually transfer?
          </h2>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            A tree that splits on latitude learns nothing transferable when the test town sits at
            different coordinates. Distance to a school means the same thing in both towns.
          </p>
          <table className="mt-3 w-full text-sm">
            <thead>
              <tr className="border-b border-slate-100 text-left text-xs uppercase text-slate-400 dark:border-slate-800">
                <th className="pb-2">Split</th>
                <th className="pb-2 text-right">Plot + lat/lon</th>
                <th className="pb-2 text-right">+ amenities</th>
                <th className="pb-2 text-right">Amenities, no lat/lon</th>
              </tr>
            </thead>
            <tbody>
              {data.feature_ablation.map((row) => (
                <tr
                  key={row.strategy}
                  className="border-b border-slate-50 last:border-0 dark:border-slate-800"
                >
                  <td className="py-2 text-slate-700 dark:text-slate-300">
                    {STRATEGY_META[row.strategy]?.label ?? row.strategy}
                  </td>
                  <td className="py-2 text-right font-mono text-slate-500">
                    {row.without_amenities.toFixed(3)}
                  </td>
                  <td className="py-2 text-right font-mono text-slate-500">
                    {row.with_raw_coordinates.toFixed(3)}
                  </td>
                  <td className="py-2 text-right font-mono font-semibold text-emerald-600 dark:text-emerald-400">
                    {row.current.toFixed(3)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-700 dark:bg-slate-900">
          <h2 className="text-lg font-semibold text-slate-900 dark:text-slate-100">
            Geocoding quality matters
          </h2>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            Properties placed at a parent parcel&rsquo;s centroid rather than their own are
            measurably worse — a self-consistent check that the fallback is lower quality.
          </p>
          <div className="mt-4 space-y-3">
            {data.residuals.by_geocode_accuracy.map((row) => (
              <div key={row.location_accuracy}>
                <div className="flex justify-between text-sm">
                  <span className="text-slate-700 dark:text-slate-300">
                    {row.location_accuracy.replace("_", " ")}
                  </span>
                  <span className="font-mono text-slate-500">
                    {pct(row.median_pct_error)} · n={row.n.toLocaleString()}
                  </span>
                </div>
                <div className="mt-1 h-2 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
                  <div
                    className="h-full rounded-full bg-slate-500"
                    style={{ width: `${Math.min(100, row.median_pct_error * 100)}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      <footer className="border-t border-slate-100 pt-4 text-xs text-slate-400 dark:border-slate-800">
        Generated {new Date(data.generated_at).toLocaleString()} ·{" "}
        {data.dataset.valuations.toLocaleString()} recorded sales ·{" "}
        {data.dataset.municipalities.join(", ")} · {data.dataset.h3_cells} H3 cells · values{" "}
        {money(data.dataset.min_value)}–{money(data.dataset.max_value)}
      </footer>
    </div>
  );
}
