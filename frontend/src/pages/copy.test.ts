/**
 * Claims in the page copy that have stopped being true.
 *
 * A source scan rather than a render: the sentence is the claim, wherever a page
 * puts it. Read through Vite's import.meta.glob, so no Node types are needed.
 */
import { describe, expect, it } from "vitest";

const pages = import.meta.glob<string>(["./*.tsx", "!./*.test.tsx"], {
  query: "?raw",
  import: "default",
  eager: true,
});

describe("page copy", () => {
  it("finds the pages to check", () => {
    expect(Object.keys(pages).length).toBeGreaterThan(5);
  });

  it("does not speak of two countries now that one is modelled", () => {
    // South Africa went in September 2026; "both countries" outlived it on the
    // dashboard and the machine-learning page.
    const offenders = Object.entries(pages)
      .filter(([, source]) => /both countries/i.test(source))
      .map(([path]) => path);
    expect(offenders).toEqual([]);
  });
});
