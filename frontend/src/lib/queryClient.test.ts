import { MutationObserver } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createQueryClient } from "./queryClient";
import { apiFetch } from "./utils";

const toastError = vi.hoisted(() => vi.fn());
vi.mock("react-hot-toast", () => ({ default: { error: toastError, success: vi.fn() } }));

/** Every request answers as a stopped backend does through the Vite proxy. */
function backendDown() {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      async () =>
        new Response("Internal Server Error", { status: 500, statusText: "Internal Server Error" }),
    ),
  );
}

function failingQuery(client: ReturnType<typeof createQueryClient>, path: string) {
  return client
    .fetchQuery({ queryKey: [path], queryFn: () => apiFetch(path), retryDelay: 0 })
    .catch(() => undefined);
}

beforeEach(() => {
  toastError.mockClear();
  backendDown();
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("failed requests are announced once", () => {
  it("a query that fails is announced once, however many times it was tried", async () => {
    await failingQuery(createQueryClient(), "/properties/coverage");

    expect(fetch).toHaveBeenCalledTimes(3); // the first attempt and the app's two retries
    expect(toastError).toHaveBeenCalledTimes(1);
  });

  it("queries failing together with the same message share one toast", async () => {
    const client = createQueryClient();
    await Promise.all([
      failingQuery(client, "/properties/coverage"),
      failingQuery(client, "/ml/evaluation"),
    ]);

    // react-hot-toast replaces a toast that has the same id rather than stacking it.
    const ids = new Set(toastError.mock.calls.map(([, options]) => options?.id));
    expect(ids).toEqual(new Set(["Internal Server Error"]));
  });

  it("apiFetch does not toast, so a caller that reports its own error is not doubled", async () => {
    // The admin page's pipeline trigger catches and toasts its own message.
    await apiFetch("/admin/etl/trigger/data_quality", { method: "POST" }).catch(() => undefined);

    expect(toastError).not.toHaveBeenCalled();
  });

  it("a failed mutation is left to its page, which shows the error itself", async () => {
    // The recommender renders mutation errors inline.
    const client = createQueryClient();
    await new MutationObserver(client, {
      mutationFn: () => apiFetch("/recommender/appraise", { method: "POST" }),
    })
      .mutate()
      .catch(() => undefined);

    expect(toastError).not.toHaveBeenCalled();
  });
});
