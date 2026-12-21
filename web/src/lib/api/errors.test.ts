import { describe, expect, it } from "vitest";

import { ApiError, call, NETWORK_ERROR_MESSAGE, toApiError } from "./errors";

function response(status: number): Response {
  return new Response(null, { status });
}

describe("toApiError", () => {
  it("reads the API's error shape, field errors included", () => {
    const error = toApiError(422, {
      error: {
        code: "invalid_input",
        message: "Some fields need fixing.",
        fields: [
          { path: "timezone", message: "Pick a time zone from the list" },
          { path: "job_titles.2", message: "Too long" },
        ],
      },
    });

    expect(error.status).toBe(422);
    expect(error.code).toBe("invalid_input");
    expect(error.fields).toEqual({ timezone: "Pick a time zone from the list", "job_titles.2": "Too long" });
  });

  it("falls back to a readable message for anything else", () => {
    const error = toApiError(502, "<html>Bad gateway</html>");

    expect(error.code).toBe("http_error");
    expect(error.message).toMatch(/Try again/);
  });
});

describe("call", () => {
  it("returns the data of a successful response", async () => {
    await expect(call(Promise.resolve({ data: { ok: true }, response: response(200) }))).resolves.toEqual({
      ok: true,
    });
  });

  it("throws an ApiError for an error response", async () => {
    const failing = call(
      Promise.resolve({
        error: { error: { code: "not_signed_in", message: "Sign in to continue." } },
        response: response(401),
      }),
    );

    await expect(failing).rejects.toMatchObject({ status: 401, code: "not_signed_in" });
  });

  it("explains a network failure in plain words", async () => {
    const failing = call(Promise.reject(new TypeError("Failed to fetch")));

    await expect(failing).rejects.toBeInstanceOf(ApiError);
    await expect(failing).rejects.toMatchObject({ status: 0, message: NETWORK_ERROR_MESSAGE });
  });
});
