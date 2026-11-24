import { describe, expect, it } from "vitest";
import {
  coverageSentence,
  intervalCaption,
  readableBuildForm,
  stalenessWarning,
} from "./intervalCopy";

// The figures the page renders, read from data/models/evaluation_report_GB.json.
const UNCALIBRATED = { nominal_coverage: 0.8, calibrated: false, measured_coverage: 0.6407 };
const CALIBRATED = {
  nominal_coverage: 0.8,
  calibrated: true,
  method: "conformalised_quantile_regression",
  measured_coverage: 0.8,
};

describe("intervalCaption", () => {
  it("does not present a nominal figure as though it were measured", () => {
    // The regression. "80% interval" was the whole caption, and 80% was never
    // what the interval achieved.
    const caption = intervalCaption(UNCALIBRATED);
    expect(caption).toMatch(/80%/);
    expect(caption).toMatch(/not measured/);
  });

  it("leads with what a calibrated interval achieves", () => {
    expect(intervalCaption(CALIBRATED)).toBe("80% interval, calibrated — 80% measured");
  });

  it("says calibrated without a figure when none was measured", () => {
    const caption = intervalCaption({ nominal_coverage: 0.8, calibrated: true });
    expect(caption).toBe("80% interval, calibrated");
    expect(caption).not.toMatch(/measured/);
  });
});

describe("coverageSentence", () => {
  it("is nothing at all when no coverage was measured", () => {
    expect(coverageSentence(CALIBRATED, {})).toBeNull();
  });

  it("still calls an uncalibrated interval miscalibrated", () => {
    const sentence = coverageSentence(UNCALIBRATED, {
      interval_nominal_coverage: 0.8,
      interval_empirical_coverage: 0.6407,
    });
    expect(sentence).toMatch(/miscalibrated/);
    expect(sentence).toMatch(/64%/);
  });

  it("reports the calibrated figure and what it replaced", () => {
    const sentence = coverageSentence(CALIBRATED, {
      interval_nominal_coverage: 0.8,
      interval_empirical_coverage: 0.8,
      interval_uncalibrated_coverage: 0.6407,
    });
    expect(sentence).toMatch(/conformally calibrated/);
    expect(sentence).toMatch(/achieves 80%/);
    expect(sentence).toMatch(/replaces achieved 64%/);
    expect(sentence).not.toMatch(/miscalibrated/);
  });

  it("warns that a marginal figure hides a worse-covered build form", () => {
    // The honest limitation of marginal conformal prediction: 80% on average is
    // consistent with much less than that on one kind of home, and a reader
    // looking at one property is asking the conditional question.
    const sentence = coverageSentence(CALIBRATED, {
      interval_empirical_coverage: 0.8,
      interval_worst_group: "semi_detached",
      interval_worst_group_coverage: 0.71,
    });
    expect(sentence).toMatch(/average across all homes/);
    expect(sentence).toMatch(/semi-detached homes are covered 71%/);
  });

  it("leaves the group caveat out when every group is covered alike", () => {
    const sentence = coverageSentence(CALIBRATED, {
      interval_empirical_coverage: 0.8,
      interval_worst_group: "flat",
      interval_worst_group_coverage: 0.795,
    });
    expect(sentence).not.toMatch(/average across all homes/);
  });
});

describe("readableBuildForm", () => {
  it("writes the Price Paid codes as words", () => {
    expect(readableBuildForm("semi_detached")).toBe("semi-detached");
    expect(readableBuildForm("detached")).toBe("detached");
  });
});

describe("stalenessWarning", () => {
  it("warns only when a measurement says the model has drifted", () => {
    expect(
      stalenessWarning({ stale: true, staleness_note: "Fitted on sales through 2023." }),
    ).toBe("Fitted on sales through 2023.");
  });

  it("says nothing for a model still inside the tolerance", () => {
    expect(stalenessWarning({ stale: false, staleness_note: "within the 5%" })).toBeNull();
  });

  it("says nothing for a model nothing has measured", () => {
    // `stale: null` is unknown, not fresh. Reassuring here would repeat the
    // error of the nominal 80% interval that delivered 74%.
    expect(stalenessWarning({ stale: null, staleness_note: "no temporal evaluation" })).toBeNull();
    expect(stalenessWarning(undefined)).toBeNull();
  });
});
