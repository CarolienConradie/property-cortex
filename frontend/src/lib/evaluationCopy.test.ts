import { describe, expect, it } from "vitest";
import { crossTownSummary, crossTownVerdict, isWorseThanTheMean } from "./evaluationCopy";

// The two figures the page actually renders, read from data/models/.
const ZA_CROSS_TOWN = 0.0533;
const GB_CROSS_TOWN = 0.1746;
// The baseline the old copy was really describing.
const ZA_BASELINE_CROSS_TOWN = -0.2373;
const GB_BASELINE_CROSS_TOWN = -1.0274;

describe("isWorseThanTheMean", () => {
  it("is the sign of R², and nothing else", () => {
    expect(isWorseThanTheMean(-0.0001)).toBe(true);
    expect(isWorseThanTheMean(0)).toBe(false);
    expect(isWorseThanTheMean(0.0001)).toBe(false);
  });
});

describe("the cross-town claim", () => {
  it("does not call either country's model worse than the mean", () => {
    // This is the regression. Both scores are positive, and the page said
    // "worse than guessing the mean" about both of them.
    for (const r2 of [ZA_CROSS_TOWN, GB_CROSS_TOWN]) {
      expect(isWorseThanTheMean(r2)).toBe(false);
      expect(crossTownVerdict(r2)).not.toMatch(/worse than/i);
      expect(crossTownSummary(r2)).not.toMatch(/worse than/i);
    }
  });

  it("still says it of the baseline, which really is worse than the mean", () => {
    for (const r2 of [ZA_BASELINE_CROSS_TOWN, GB_BASELINE_CROSS_TOWN]) {
      expect(isWorseThanTheMean(r2)).toBe(true);
      expect(crossTownVerdict(r2)).toMatch(/worse than predicting the mean/i);
      expect(crossTownSummary(r2)).toMatch(/worse than guessing the mean/i);
    }
  });

  it("flips exactly at zero", () => {
    expect(crossTownVerdict(-0.01)).toMatch(/worse than/i);
    expect(crossTownVerdict(0)).not.toMatch(/worse than/i);
  });

  it("does not oversell a score that is only just above zero", () => {
    // ZA is +0.05. Calling that "holds up" would be the opposite error.
    expect(crossTownVerdict(ZA_CROSS_TOWN)).toMatch(/barely/i);
    expect(crossTownSummary(ZA_CROSS_TOWN)).toMatch(/barely/i);
  });

  it("reports the variance explained when the score is genuinely useful", () => {
    expect(crossTownSummary(0.4)).toContain("40%");
  });

  it("prints the score it was given", () => {
    expect(crossTownSummary(GB_CROSS_TOWN)).toContain("0.17");
    expect(crossTownSummary(ZA_CROSS_TOWN)).toContain("0.05");
  });
});
