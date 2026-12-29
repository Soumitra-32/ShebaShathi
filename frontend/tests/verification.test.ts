import { describe, expect, it } from "vitest";
import { describeSourceCheck } from "../lib/verification";

const NOW = new Date("2026-12-24T12:00:00Z");
const base = { source_check_interval_hours: 24, source_check_pending_review: false } as const;

describe("describeSourceCheck", () => {
  it("reports a recent unchanged check without claiming it ran today", () => {
    const result = describeSourceCheck(
      { ...base, source_check_status: "unchanged", last_checked: "2026-12-24T02:00:00+00:00" }, "en", NOW);
    expect(result).toMatchObject({ tone: "ok", overdue: false, needsReview: false });
    expect(result.label).not.toMatch(/today/i);
  });

  it("does not reassure the reader when the scheduled check has stopped running", () => {
    const service = { ...base, source_check_status: "unchanged", last_checked: "2026-11-17T10:45:43+00:00" } as const;
    expect(describeSourceCheck(service, "en", NOW)).toMatchObject({ tone: "attention", overdue: true });
    expect(describeSourceCheck(service, "en", NOW).label).toMatch(/overdue/i);
    expect(describeSourceCheck(service, "bn", NOW).label).not.toContain("আজকের");
  });

  it("allows one interval of grace before calling a check overdue", () => {
    const at = (last_checked: string) =>
      describeSourceCheck({ ...base, source_check_status: "unchanged", last_checked }, "en", NOW).overdue;
    expect(at("2026-12-22T12:00:00Z")).toBe(false);
    expect(at("2026-12-22T11:59:00Z")).toBe(true);
  });

  it("keeps an unreviewed change visible after a later unchanged run", () => {
    const result = describeSourceCheck(
      { ...base, source_check_pending_review: true, source_check_status: "unchanged", last_checked: "2026-12-24T02:00:00Z" },
      "en", NOW);
    expect(result).toMatchObject({ needsReview: true, tone: "attention" });
  });

  it.each([undefined, null, "", "not a date"])("treats last_checked=%s as never checked", (last_checked) => {
    const result = describeSourceCheck({ ...base, source_check_status: "unchanged", last_checked }, "en", NOW);
    expect(result).toMatchObject({ tone: "neutral", overdue: false });
    expect(result.label).toMatch(/has not run/i);
  });
});
