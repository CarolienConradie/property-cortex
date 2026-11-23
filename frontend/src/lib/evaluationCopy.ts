/**
 * The sentences the model-evaluation page puts next to a score.
 *
 * Kept here, away from the JSX, because they are claims about the model rather
 * than presentation. The cross-town verdict used to be the hardcoded string
 * "Worse than predicting the mean", written once when the model was worse than
 * the mean and then left alone as the model improved. By the time it was caught
 * it was false in both countries:
 *
 *                          cross-town R²
 *   lightgbm              ZA  +0.0533    GB  +0.1746   <- what the page described
 *   baseline_cell_median  ZA  -0.2373    GB  -1.0274   <- what is actually worse
 *
 * R² is the fraction of variance explained relative to predicting the mean, so
 * the sign is the whole claim: below zero is worse than the mean, above zero is
 * better. A page whose subject is honest reporting cannot hardcode either.
 */

/**
 * How far off the model's typical prediction is, as a percentage.
 *
 * Residuals are in log space because the model is fitted on log(price), so a
 * bias of -0.21 is not "21% low" — it is exp(-0.21) - 1, about 19% low. The
 * difference is small here and the habit is not: the same slip on a wider
 * interval would be badly wrong.
 */
export function biasAsPercentage(medianBiasLog: number): number {
  return Math.exp(medianBiasLog) - 1;
}

/**
 * The sentence under the temporal row.
 *
 * Deliberately leads with the bias rather than the R². Holding out a year is
 * not the same shape of test as holding out a neighbourhood: a single year's
 * sale prices vary far less than thirty years of them do, and R² is measured
 * against the variance of whatever it is scored on. A lower temporal R² is
 * therefore partly a fact about the test set, not only about the model — the
 * same trap the model card records for the South African scoping. The bias is
 * comparable, and it is the number that says what goes wrong.
 */
export function temporalSummary(r2: number, medianBiasLog: number): string {
  const direction = medianBiasLog < 0 ? "under" : "over";
  const magnitude = Math.abs(Math.round(biasAsPercentage(medianBiasLog) * 100));
  const score = r2.toFixed(2);

  if (magnitude < 2) {
    return (
      `Temporal R² of ${score}, with no material bias. The model's predictions do not ` +
      `drift systematically in a year it was not trained on.`
    );
  }
  return (
    `Temporal R² of ${score}, and the model ${direction}-predicts by ${magnitude}% in a ` +
    `year it has never seen. Compare the R² with the other rows carefully: one year's ` +
    `prices vary far less than thirty years of them, and R² is measured against the ` +
    `variance of whatever it is scored on. The bias is the comparable number.`
  );
}

/** True when the score is worse than simply predicting the mean. */
export function isWorseThanTheMean(r2: number): boolean {
  return r2 < 0;
}

/** The short verdict shown beside the cross-district row. */
export function crossTownVerdict(r2: number): string {
  if (isWorseThanTheMean(r2)) return "Worse than predicting the mean";
  if (r2 < 0.2) return "Barely better than predicting the mean";
  return "Holds up in a district it has never seen";
}

/**
 * The paragraph under the table. Names the model explicitly, because the claim
 * that was wrong here was true of the baseline and had drifted onto the model.
 */
export function crossTownSummary(r2: number): string {
  const score = r2.toFixed(2);
  if (isWorseThanTheMean(r2)) {
    return (
      `Cross-district R² of ${score} means a model trained on one district does worse ` +
      `than guessing the mean in another.`
    );
  }
  if (r2 < 0.2) {
    return (
      `Cross-district R² of ${score} means a model trained on one district barely beats ` +
      `guessing the mean in another — better than nothing, and not much more.`
    );
  }
  return (
    `Cross-district R² of ${score} means a model trained on one district still explains ` +
    `${Math.round(r2 * 100)}% of the variance in one it has never seen.`
  );
}
