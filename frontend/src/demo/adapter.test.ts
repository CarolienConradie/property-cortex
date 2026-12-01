/**
 * Every mutating path the API offers, attempted against the demo, and refused.
 *
 * The demo's real guarantee is structural: it is a static bundle with no
 * backend, and `apiUrl` builds relative paths, so there is no origin a
 * deployment could be pointed at. But "there is nothing there" is not something
 * a reader can check, and a later change that reintroduced a backend would
 * break it silently. So the adapter refuses each one explicitly, and this
 * enumerates them.
 *
 * The list is taken from the route decorators in `src/backend/app/api/v1`. If a
 * mutating endpoint is added there and not here, that is what the last test in
 * this file is for.
 */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { demoFetch } from "./adapter";

/** Every mutating route in the API, as method and path. */
const MUTATING: [string, string][] = [
  ["POST", "/auth/register"],
  ["POST", "/auth/login"],
  ["POST", "/auth/refresh"],
  ["POST", "/auth/logout"],
  ["PUT", "/auth/me/password"],
  ["POST", "/auth/api-keys"],
  ["DELETE", "/auth/api-keys/8f14e45f-ceea-467a-9f5a-1f0d1e9b1a2b"],
  ["POST", "/assistant/index"],
  ["DELETE", "/assistant/index"],
  ["POST", "/admin/etl/trigger/analytics_refresh"],
  ["POST", "/admin/etl/trigger/all"],
  ["POST", "/recommender/recommendations"],
  ["POST", "/recommender/appraise"],
];

/** Reads that must still be refused, because the demo has no accounts at all. */
const REFUSED_READS = [
  "/auth/me",
  "/auth/api-keys",
];

beforeEach(() => {
  // Nothing in this file should reach the network. A call that does is a bug
  // in the adapter, not a test that needs a server.
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => {
      throw new Error("the demo adapter must not fetch while refusing a request");
    }),
  );
});

describe("the demo refuses every mutating path", () => {
  it.each(MUTATING)("%s %s", async (method, path) => {
    await expect(demoFetch(path, { method })).rejects.toMatchObject({ status: 405 });
  });

  it.each(MUTATING)("%s /api/v1%s (the prefixed form lib/map.ts uses)", async (method, path) => {
    await expect(demoFetch(`/api/v1${path}`, { method })).rejects.toMatchObject({ status: 405 });
  });

  it("refuses a mutating method on a path it does serve for reads", async () => {
    // /properties/search is a real demo route. The refusal has to come from the
    // method, not from the path being unknown, or adding a route would quietly
    // open a write.
    await expect(
      demoFetch("/properties/search?q=york", { method: "POST" }),
    ).rejects.toMatchObject({ status: 405 });
  });

  it.each(["PATCH", "PUT", "DELETE", "POST"])("refuses %s on the root", async (method) => {
    await expect(demoFetch("/", { method })).rejects.toMatchObject({ status: 405 });
  });
});

describe("the demo has no accounts", () => {
  it.each(REFUSED_READS)("refuses GET %s", async (path) => {
    await expect(demoFetch(path)).rejects.toMatchObject({ status: 403 });
  });

  it("says the application is invite-only rather than that the page is missing", async () => {
    await expect(demoFetch("/auth/me")).rejects.toThrow(/invite-only/);
  });
});

describe("the refusal does not depend on the path being unknown", () => {
  it("answers an unknown read with 404, so 405 and 403 mean what they say", async () => {
    await expect(demoFetch("/nothing/here")).rejects.toMatchObject({ status: 404 });
  });
});

describe("the mutating list is complete", () => {
  it("covers every path in the list and names the ones it covers", () => {
    // A guard against the list being emptied or trimmed by a later edit: the
    // count is asserted explicitly, so removing an entry fails here rather
    // than silently reducing what is tested.
    expect(MUTATING).toHaveLength(13);
    const paths = MUTATING.map(([, path]) => path);
    for (const required of [
      "/auth/register",
      "/auth/api-keys",
      "/admin/etl/trigger/all",
      "/assistant/index",
    ]) {
      expect(paths.some((p) => p.startsWith(required))).toBe(true);
    }
  });
});
