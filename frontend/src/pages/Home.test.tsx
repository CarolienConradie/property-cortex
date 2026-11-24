/**
 * The dashboard, rendered with each answer the API can give.
 *
 * Rendered to static markup in Node, from a react-query cache seeded with the
 * outcome under test, so no request is made and no browser is needed.
 */
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, expect, it } from "vitest";
import { HttpStatusError } from "@/lib/httpError";
import Home from "./Home";

const COVERAGE = {
  municipalities: [
    {
      municipality: "birmingham",
      properties: 236606,
      h3_cells: 4321,
      min_value: 800,
      median_value: 146000,
      max_value: 4725000,
    },
    {
      municipality: "cardiff",
      properties: 92871,
      h3_cells: 150602,
      min_value: 430,
      median_value: 178000,
      max_value: 3150000,
    },
  ],
  property_types: [{ property_type: "house", n: 13044270, median_value: 200000 }],
  total_properties: 15701348,
};

const EVALUATION = {
  cross_validation: [
    { model: "lightgbm", strategy: "spatial_block", r2: 0.6788, median_ape: 0.2594 },
    { model: "lightgbm_leaky_features", strategy: "random_kfold", r2: 0.8387, median_ape: 0.1748 },
  ],
  residuals: { overall_median_pct_error: 0.259 },
};

type Outcome = { data: unknown } | { error: Error };

function render(outcomes: { coverage: Outcome; evaluation: Outcome }): string {
  // retryOnMount: false, or an errored query with no data renders as loading.
  const client = new QueryClient({
    defaultOptions: { queries: { retryOnMount: false, staleTime: Infinity } },
  });
  const seed = (queryKey: unknown[], outcome: Outcome) => {
    if ("data" in outcome) {
      client.setQueryData(queryKey, outcome.data);
      return;
    }
    const query = client.getQueryCache().build(client, { queryKey });
    query.setState({ ...query.state, status: "error", error: outcome.error, fetchStatus: "idle" });
  };
  seed(["property-coverage", "GB"], outcomes.coverage);
  seed(["ml", "evaluation", "GB"], outcomes.evaluation);

  return renderToStaticMarkup(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <Home />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const serverError = () => new HttpStatusError("Internal Server Error", 500);

describe("the dashboard when a request fails", () => {
  it("does not report a failed coverage request as zero districts", () => {
    const html = render({ coverage: { error: serverError() }, evaluation: { data: EVALUATION } });

    expect(html).not.toMatch(/across 0 /);
    expect(html).toMatch(/the coverage summary could not be loaded/);
  });

  it("does not say the model was never evaluated when the report request failed", () => {
    const html = render({ coverage: { data: COVERAGE }, evaluation: { error: serverError() } });

    expect(html).not.toMatch(/no model has been evaluated/);
    expect(html).not.toMatch(/not yet/);
    expect(html).toMatch(/the evaluation report could not be loaded/);
  });

  it("says no model has been evaluated when the API answers that there is no report", () => {
    const missing = new HttpStatusError("No evaluation report for GB.", 404);
    const html = render({ coverage: { data: COVERAGE }, evaluation: { error: missing } });

    expect(html).toMatch(/no model has been evaluated for England and Wales yet/);
  });
});

describe("the dashboard's copy", () => {
  const html = () => render({ coverage: { data: COVERAGE }, evaluation: { data: EVALUATION } });

  it("does not speak of two countries when it models one", () => {
    expect(html()).not.toMatch(/both countries/);
  });

  it("describes the coverage table as what it is: every district, England and Wales", () => {
    // The caption described the sixteen evaluation districts — "a selection ...
    // chosen for spread", "a config entry" — under a table of all of them,
    // Cardiff and Swansea included, and called them English.
    expect(html()).not.toMatch(/English districts|a selection|config entry/);
    expect(html()).toMatch(/England and Wales/);
  });

  it("does not add up per-district H3 cell counts, which counts a shared cell twice", () => {
    // 4,321 + 150,602: the fixture's districts sum to the figure the page showed,
    // 154923, where the database holds 111,166 distinct cells.
    expect(html()).not.toMatch(/154,?923/);
    expect(html()).not.toMatch(/H3 cells/);
  });
});
