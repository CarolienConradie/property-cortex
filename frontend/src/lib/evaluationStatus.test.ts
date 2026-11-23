import { describe, expect, it } from "vitest";
import { evaluationNote, evaluationStatus, retryUnlessMissing } from "./evaluationStatus";
import { HttpStatusError } from "./httpError";

describe("evaluationStatus", () => {
  it("is evaluated when a report arrived", () => {
    expect(evaluationStatus({ data: { cross_validation: [] } })).toBe("evaluated");
  });

  it("is not evaluated only when the API says there is no report", () => {
    const missing = new HttpStatusError("No evaluation report for GB.", 404);
    expect(evaluationStatus({ error: missing })).toBe("not_evaluated");
  });

  it("is unavailable, not unevaluated, when the server failed", () => {
    // What the home page met while the backend was still starting.
    const failed = new HttpStatusError("Internal Server Error", 500);
    expect(evaluationStatus({ error: failed })).toBe("unavailable");
  });

  it("is unavailable when the request never reached the server", () => {
    expect(evaluationStatus({ error: new TypeError("Failed to fetch") })).toBe("unavailable");
  });

  it("is loading before either", () => {
    expect(evaluationStatus({})).toBe("loading");
  });
});

describe("evaluationNote", () => {
  it("says a model has not been evaluated only when that is what the API said", () => {
    expect(evaluationNote("not_evaluated", "United Kingdom")).toMatch(
      /no model has been evaluated for United Kingdom/,
    );
    for (const status of ["unavailable", "loading"] as const) {
      expect(evaluationNote(status, "United Kingdom")).not.toMatch(/evaluated|not yet|modelled/i);
    }
  });

  it("says plainly when the report could not be loaded", () => {
    expect(evaluationNote("unavailable", "United Kingdom")).toMatch(/could not be loaded/);
  });
});

describe("retryUnlessMissing", () => {
  it("does not retry a report the API says does not exist", () => {
    expect(retryUnlessMissing(0, new HttpStatusError("No evaluation report for GB.", 404))).toBe(false);
  });

  it("retries a failure, but not for ever", () => {
    const failed = new HttpStatusError("Internal Server Error", 500);
    expect(retryUnlessMissing(0, failed)).toBe(true);
    expect(retryUnlessMissing(1, failed)).toBe(true);
    expect(retryUnlessMissing(2, failed)).toBe(false);
  });
});
