import { describe, expect, it } from "vitest";
import { ApiError } from "../lib/api";
import { localIsoDate } from "../lib/dates";
import { errorKey } from "../lib/errors";
import bn from "../locales/bn.json";
import en from "../locales/en.json";

const lookup = (messages: object, key: string): unknown =>
  key.split(".").reduce<unknown>((node, part) => (node as Record<string, unknown>)?.[part], messages);

describe("errorKey", () => {
  it.each([
    [new ApiError("offline", 0, "NETWORK"), "errors.network"],
    [new ApiError("slow down", 429, "RATE_LIMITED"), "intake.rate"],
    [new ApiError("bad", 422, "VALIDATION_ERROR"), "errors.invalid"],
    [new ApiError("id", 422, "IDENTITY_DATA_REJECTED"), "intake.pii"],
    [new ApiError("boom", 500, "INTERNAL_ERROR"), "errors.server"],
    [new Error("anything"), "errors.server"],
    ["not an error", "errors.server"],
  ])("maps %s to a message that exists in both languages", (reason, key) => {
    expect(errorKey(reason)).toBe(key);
    expect(lookup(bn, key)).toEqual(expect.any(String));
    expect(lookup(en, key)).toEqual(expect.any(String));
  });
});

describe("localIsoDate", () => {
  it("uses the visitor's calendar day, not the UTC one", () => {
    // Just after local midnight, which is still the previous day in UTC for Bangladesh.
    expect(localIsoDate(new Date(2026, 0, 5, 0, 30))).toBe("2026-01-05");
    expect(localIsoDate(new Date(2026, 11, 31, 23, 59))).toBe("2026-12-31");
  });
});
