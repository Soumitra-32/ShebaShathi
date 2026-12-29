/**
 * What the app may claim about its source checks.
 *
 * The automated check is a scheduled job that can silently stop. Its last
 * result must therefore never be worded as if it ran today, and an old result
 * must be shown as overdue rather than as reassurance.
 */
import type { ServiceSummary } from "./api";

type Lang = "bn" | "en";
type SourceCheckFields = Pick<
  ServiceSummary,
  "last_checked" | "source_check_status" | "source_check_pending_review" | "source_check_interval_hours"
>;

export type SourceCheckTone = "ok" | "attention" | "neutral";

export interface SourceCheckSummary {
  label: string;
  tone: SourceCheckTone;
  /** An official page changed and nobody has reviewed the guide against it. */
  needsReview: boolean;
  /** The scheduled check has missed at least one full run. */
  overdue: boolean;
}

const DEFAULT_INTERVAL_HOURS = 24;
const HOUR_MS = 3_600_000;

const COPY = {
  bn: {
    not_checked: "সরকারি উৎসের স্বয়ংক্রিয় যাচাই এখনো হয়নি",
    unchanged: "সর্বশেষ উৎস যাচাইয়ে কোনো পরিবর্তন পাওয়া যায়নি",
    overdue: "উৎস যাচাইয়ের সময় পেরিয়ে গেছে — সরকারি পোর্টালে মিলিয়ে নিন",
    changed: "সরকারি পেজে পরিবর্তন পাওয়া গেছে — পর্যালোচনা বাকি",
    partial: "সর্বশেষ যাচাইয়ে কিছু সরকারি পেজে পৌঁছানো যায়নি",
    unreachable: "সর্বশেষ যাচাইয়ে সরকারি পেজে পৌঁছানো যায়নি",
  },
  en: {
    not_checked: "Automated official-source check has not run yet",
    unchanged: "No change found at the last source check",
    overdue: "Source check is overdue — confirm on the official portal",
    changed: "A change was found on an official page — review pending",
    partial: "Some official pages were unreachable at the last check",
    unreachable: "Official pages were unreachable at the last check",
  },
} as const;

export function describeSourceCheck(
  service: SourceCheckFields,
  lang: Lang,
  now: Date = new Date()
): SourceCheckSummary {
  const copy = COPY[lang];
  const status = service.source_check_status ?? "not_checked";
  const checkedAt = service.last_checked ? Date.parse(service.last_checked) : Number.NaN;
  const intervalMs = (service.source_check_interval_hours ?? DEFAULT_INTERVAL_HOURS) * HOUR_MS;
  // One interval of grace: a run that is a few hours late is not a missed run.
  const overdue = Number.isFinite(checkedAt) && now.getTime() - checkedAt > intervalMs * 2;

  // A change stays unreviewed even when later runs see the same changed page.
  if (service.source_check_pending_review || status === "changed") {
    return { label: copy.changed, tone: "attention", needsReview: true, overdue };
  }
  if (status === "not_checked" || !Number.isFinite(checkedAt)) {
    return { label: copy.not_checked, tone: "neutral", needsReview: false, overdue: false };
  }
  if (overdue) return { label: copy.overdue, tone: "attention", needsReview: false, overdue };
  return {
    label: copy[status],
    tone: status === "unchanged" ? "ok" : "neutral",
    needsReview: false,
    overdue,
  };
}
