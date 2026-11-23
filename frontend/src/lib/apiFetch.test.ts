import { afterEach, describe, expect, it, vi } from "vitest";
import { apiFetch } from "./utils";

function respond(response: Response) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => response),
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("apiFetch's errors keep the HTTP status", () => {
  it("for a 404, so a caller can tell 'there is none' from 'the request failed'", async () => {
    respond(
      new Response(JSON.stringify({ detail: "No evaluation report for GB." }), {
        status: 404,
        headers: { "Content-Type": "application/json" },
      }),
    );

    await expect(apiFetch("/ml/evaluation?country=GB")).rejects.toMatchObject({
      status: 404,
      message: "No evaluation report for GB.",
    });
  });

  it("for FastAPI's plain-text 500", async () => {
    respond(new Response("Internal Server Error", { status: 500, statusText: "Internal Server Error" }));

    await expect(apiFetch("/ml/evaluation?country=GB")).rejects.toMatchObject({ status: 500 });
  });
});
