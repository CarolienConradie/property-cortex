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

/** True when the score is worse than simply predicting the mean. */
export function isWorseThanTheMean(r2: number): boolean {
  return r2 < 0;
}

/** The short verdict shown beside the cross-town row. */
export function crossTownVerdict(r2: number): string {
  if (isWorseThanTheMean(r2)) return "Worse than predicting the mean";
  if (r2 < 0.2) return "Barely better than predicting the mean";
  return "Holds up in a town it has never seen";
}

/**
 * The paragraph under the table. Names the model explicitly, because the claim
 * that was wrong here was true of the baseline and had drifted onto the model.
 */
export function crossTownSummary(r2: number): string {
  const score = r2.toFixed(2);
  if (isWorseThanTheMean(r2)) {
    return (
      `Cross-town R² of ${score} means a model trained on one town does worse than ` +
      `guessing the mean in the other.`
    );
  }
  if (r2 < 0.2) {
    return (
      `Cross-town R² of ${score} means a model trained on one town barely beats ` +
      `guessing the mean in the other — better than nothing, and not much more.`
    );
  }
  return (
    `Cross-town R² of ${score} means a model trained on one town still explains ` +
    `${Math.round(r2 * 100)}% of the variance in a town it has never seen.`
  );
}
