import { ApiError } from "./api";

/**
 * Locale key for a failed request.
 *
 * Backend messages are English and written for API callers, so the UI shows its
 * own bilingual text chosen from the status and code instead.
 */
export function errorKey(reason: unknown): string {
  if (!(reason instanceof ApiError)) return "errors.server";
  if (reason.code === "NETWORK") return "errors.network";
  if (reason.code === "IDENTITY_DATA_REJECTED") return "intake.pii";
  if (reason.status === 429) return "intake.rate";
  if (reason.status === 422) return "errors.invalid";
  return "errors.server";
}
