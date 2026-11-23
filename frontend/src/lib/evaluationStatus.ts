/**
 * Has a country's model been evaluated, or did we fail to find out?
 *
 * GET /ml/evaluation answers 404 for a country with no report: a stable fact
 * about the model. Anything else short of a report — a 500, a backend still
 * starting, no network — says nothing about the model at all. The three pages
 * that read the report treated both the same, because apiFetch dropped the
 * status, so a backend that was still starting put this on the home page:
 *
 *   Honest model accuracy   not yet
 *   no model has been evaluated for United Kingdom yet
 *
 * It said the same while the request was merely in flight.
 */
import { HttpStatusError } from "./httpError";

export type EvaluationStatus = "loading" | "evaluated" | "not_evaluated" | "unavailable";

function isMissing(error: unknown): boolean {
  return error instanceof HttpStatusError && error.status === 404;
}

export function evaluationStatus(query: { data?: unknown; error?: unknown }): EvaluationStatus {
  if (query.data) return "evaluated";
  if (isMissing(query.error)) return "not_evaluated";
  if (query.error) return "unavailable";
  return "loading";
}

/** The note shown where a score would be. */
export function evaluationNote(status: EvaluationStatus, countryName: string): string {
  switch (status) {
    case "not_evaluated":
      return `no model has been evaluated for ${countryName} yet`;
    case "unavailable":
      return "the evaluation report could not be loaded";
    case "loading":
      return "loading the evaluation report";
    case "evaluated":
      return "";
  }
}

/**
 * react-query `retry` for the report. A missing report is a fact and is not
 * retried; a failure is, twice, so a backend that was still starting recovers
 * without a reload.
 */
export function retryUnlessMissing(failureCount: number, error: unknown): boolean {
  return !isMissing(error) && failureCount < 2;
}
