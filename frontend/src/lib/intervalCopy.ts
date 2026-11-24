/**
 * The sentences shown beside a prediction interval.
 *
 * Kept away from the JSX for the same reason as `evaluationCopy`: these are
 * claims about the model, not presentation. The claim being made here is the one
 * most easily got wrong — an interval's *nominal* coverage is what it was built
 * for and says nothing about what it achieves. The page used to render
 *
 *   "80% interval £120,000 – £260,000"
 *
 * and then, in a footnote, that the interval "is also miscalibrated — built for
 * 80% coverage, it achieves 64%". Both sentences were true and the first one was
 * still the one people read.
 *
 * With a conformal correction the achieved figure is the headline, and the
 * footnote's job changes: it has to say that marginal coverage is not
 * per-property coverage, because one honest overall number can still hide a
 * build form that is covered far less often than the rest.
 */

export interface IntervalFacts {
  nominal_coverage: number;
  method?: string;
  calibrated?: boolean;
  measured_coverage?: number | null;
}

export interface CoverageFacts {
  interval_nominal_coverage?: number;
  interval_empirical_coverage?: number;
  interval_uncalibrated_coverage?: number;
  interval_worst_group?: string | null;
  interval_worst_group_coverage?: number | null;
}

const percent = (value: number): string => `${Math.round(value * 100)}%`;

/** How a build form is written in prose: `semi_detached` is not a word. */
export function readableBuildForm(group: string): string {
  return group.replace(/_/g, "-");
}

/**
 * The caption under the estimate. Leads with what the interval achieves when
 * that has been measured, and falls back to the nominal figure when it has not.
 */
export function intervalCaption(interval: IntervalFacts): string {
  const nominal = percent(interval.nominal_coverage);
  if (interval.calibrated && interval.measured_coverage != null) {
    return `${nominal} interval, calibrated — ${percent(interval.measured_coverage)} measured`;
  }
  if (interval.calibrated) return `${nominal} interval, calibrated`;
  return `${nominal} interval (nominal — not measured)`;
}

/**
 * The sentence in the warning box. Returns null when there is nothing measured
 * to say, rather than a vaguely reassuring sentence.
 */
export function coverageSentence(
  interval: IntervalFacts,
  metrics: CoverageFacts,
): string | null {
  const nominal = percent(metrics.interval_nominal_coverage ?? interval.nominal_coverage);
  const achieved = metrics.interval_empirical_coverage;
  if (achieved == null) return null;

  if (!interval.calibrated) {
    return (
      `The interval above is also miscalibrated — built for ${nominal} coverage, ` +
      `it achieves ${percent(achieved)}.`
    );
  }

  const was = metrics.interval_uncalibrated_coverage;
  const improvement =
    was == null
      ? ""
      : ` The uncalibrated quantile interval it replaces achieved ${percent(was)}.`;

  const worst = metrics.interval_worst_group;
  const worstCoverage = metrics.interval_worst_group_coverage;
  // A marginal guarantee is an average over the whole dataset. Saying so
  // matters more than the headline figure: a reader looking at one flat wants
  // to know the number for flats.
  const conditional =
    worst && worstCoverage != null && worstCoverage < achieved - 0.02
      ? ` That is an average across all homes — ${readableBuildForm(worst)} homes are ` +
        `covered ${percent(worstCoverage)} of the time, so a single property's interval ` +
        `may be narrower than it should be.`
      : "";

  return (
    `The interval above is conformally calibrated: built for ${nominal} coverage, ` +
    `it achieves ${percent(achieved)} on neighbourhoods the model never saw.` +
    improvement +
    conditional
  );
}

export interface StalenessFacts {
  data_through?: number | null;
  years_past_training_data?: number | null;
  expected_bias?: number | null;
  stale?: boolean | null;
  staleness_note?: string;
}

/**
 * The sentence shown when a served model has drifted past what this project
 * carries.
 *
 * Returns null unless there is a measurement saying so. A model nothing has
 * evaluated is `stale: null`, and inventing a reassurance for it would be the
 * same error as the nominal 80% interval that delivered 74%.
 */
export function stalenessWarning(staleness: StalenessFacts | undefined): string | null {
  if (!staleness || staleness.stale !== true) return null;
  return staleness.staleness_note ?? null;
}
