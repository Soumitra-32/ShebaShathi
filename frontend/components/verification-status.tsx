"use client";

import { Clock3 } from "lucide-react";
import { useTranslation } from "react-i18next";
import { reviewCopy, type ReviewStatus, type ServiceSummary } from "../lib/api";
import { useLanguage } from "../lib/language";
import { describeSourceCheck, type SourceCheckTone } from "../lib/verification";

type Verifiable = Pick<
  ServiceSummary,
  | "last_verified"
  | "review_status"
  | "last_checked"
  | "source_check_status"
  | "source_check_pending_review"
  | "source_check_interval_hours"
>;

const REVIEW_TONE: Record<ReviewStatus, string> = {
  fresh: "bg-emerald-100 text-emerald-800",
  due_soon: "bg-amber-100 text-amber-900",
  stale: "bg-red-100 text-red-800",
  unknown: "bg-slate-100 text-slate-700",
};

const CHECK_TONE: Record<SourceCheckTone, string> = {
  ok: "bg-sky-50 text-sky-800",
  attention: "bg-amber-100 text-amber-900",
  neutral: "bg-slate-100 text-slate-700",
};

/** Guide-review badge plus the outcome of the last automated source check. */
export function VerificationBadges({ service }: { service: Verifiable }) {
  const { lang } = useLanguage();
  const review = service.review_status ?? "unknown";
  const check = describeSourceCheck(service, lang);
  // The review date can be recent while an official page has changed since;
  // "current" next to "review pending" would contradict it.
  const showReview = !(check.needsReview && review === "fresh");
  return (
    <div className="flex flex-wrap items-center gap-2 text-sm">
      {showReview && (
        <span className={`inline-flex rounded-full px-3 py-0.5 font-semibold ${REVIEW_TONE[review]}`}>
          {reviewCopy[lang][review]}
        </span>
      )}
      <span className={`inline-flex items-center gap-1 rounded-full px-3 py-0.5 font-semibold ${CHECK_TONE[check.tone]}`}>
        <Clock3 size={13} className="shrink-0" aria-hidden="true" />
        {check.label}
      </span>
    </div>
  );
}

/** Dates behind the badges. The schedule is only mentioned while it is kept. */
export function VerificationDates({ service }: { service: Verifiable }) {
  const { t } = useTranslation("translation");
  const { lang } = useLanguage();
  const checked = service.last_checked
    ? new Date(service.last_checked).toLocaleString(lang === "bn" ? "bn-BD" : "en-GB", {
        dateStyle: "medium",
        timeStyle: "short",
      })
    : "—";
  return (
    <p className="text-sm text-slate-600">
      {t("service_overview.verified")}: {service.last_verified} · {t("service_overview.lastChecked")}: {checked}
      {service.last_checked && !describeSourceCheck(service, lang).overdue ? ` · ${t("service_overview.daily")}` : ""}
    </p>
  );
}
