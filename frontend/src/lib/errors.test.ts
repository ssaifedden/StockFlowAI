import { AxiosError, AxiosHeaders } from "axios";
import { describe, expect, it } from "vitest";
import { apiErrorMessage } from "./errors";

function httpError(status: number, data: unknown) {
  const config = { headers: new AxiosHeaders() };
  return new AxiosError("Request failed", "ERR_BAD_RESPONSE", config, null, {
    status,
    statusText: "",
    headers: {},
    config,
    data,
  });
}

describe("apiErrorMessage", () => {
  it("prefers DRF detail", () => {
    expect(apiErrorMessage(httpError(400, { detail: "Order is not a draft." }))).toBe("Order is not a draft.");
  });

  it("labels the first field error", () => {
    expect(apiErrorMessage(httpError(400, { unit_price: ["Must be positive."] }))).toBe(
      "Unit price: Must be positive.",
    );
  });

  it("reads non_field_errors without a label", () => {
    expect(apiErrorMessage(httpError(400, { non_field_errors: ["Duplicate SKU."] }))).toBe("Duplicate SKU.");
  });

  it("explains permission and outage statuses when the body is empty", () => {
    expect(apiErrorMessage(httpError(403, {}))).toMatch(/permission/);
    expect(apiErrorMessage(httpError(503, "<html>Bad gateway</html>"))).toMatch(/temporarily unavailable/);
  });

  it("replaces the English throttling message with the wait from Retry-After", () => {
    const throttled = httpError(429, { detail: "Request was throttled. Expected available in 7 seconds." });
    throttled.response!.headers = { "retry-after": "7" };
    expect(apiErrorMessage(throttled)).toBe("Too many attempts. Try again in 7 seconds.");
    expect(apiErrorMessage(httpError(429, {}))).toBe("Too many attempts. Try again in 60 seconds.");
  });

  it("explains network failures", () => {
    expect(apiErrorMessage(new AxiosError("Network Error", "ERR_NETWORK"))).toMatch(/Cannot reach/);
  });

  it("falls back for unknown values", () => {
    expect(apiErrorMessage(undefined)).toBe("Something went wrong. Please try again.");
  });
});
