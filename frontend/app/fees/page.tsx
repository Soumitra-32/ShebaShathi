"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useTranslation } from "react-i18next";
import { ArrowRight, Calculator, ExternalLink, ShieldCheck } from "lucide-react";
import { getFeeSchedules } from "../../lib/api";
import { FeeCatalog, FeeRule, FeeService } from "../../lib/fees";
import { serviceIcon, serviceTone } from "../../components/service-icons";
import { useLanguage } from "../../lib/language";

function selectionLabel(service: FeeService, rule: FeeRule, lang: "bn" | "en"): string[] {
  return Object.entries(rule.selection).map(([key, value]) => {
    const parameter = service.parameters.find(item => item.id === key);
    const option = parameter?.options?.find(item => item.value === String(value));
    const label = option ? (lang === "bn" ? option.label_bn : option.label_en) : String(value);
    return label;
  });
}

function money(amount: number, lang: "bn" | "en") {
  return new Intl.NumberFormat(lang === "bn" ? "bn-BD" : "en-US", {
    style: "currency",
    currency: "BDT",
    maximumFractionDigits: 0,
  }).format(amount);
}

function FeeServiceSection({ service, lang }: { service: FeeService; lang: "bn" | "en" }) {
  const { t } = useTranslation("translation");
  const Icon = serviceIcon(service.service_id);
  const scope = lang === "bn" ? service.scope_note_bn : service.scope_note_en;
  return (
    <section id={`fee-${service.service_id}`} className="card-modern overflow-hidden">
      <header className="flex items-start gap-4 p-5 sm:p-6">
        <span className={`grid h-12 w-12 shrink-0 place-items-center rounded-xl ${serviceTone(service.service_id)}`}>
          <Icon size={24} aria-hidden="true" />
        </span>
        <div className="min-w-0">
          <h2 className="text-xl font-bold text-slate-900 sm:text-2xl">{lang === "bn" ? service.label_bn : service.label_en}</h2>
          <p className="mt-0.5 text-sm text-slate-600">{lang === "bn" ? service.authority_bn : service.authority_en}</p>
          {scope && <p className="mt-3 max-w-prose leading-7 text-slate-700">{scope}</p>}
        </div>
      </header>

      {!service.available && (
        <p className="mx-5 mb-5 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900 sm:mx-6">{t("fees_page.unavailable")}</p>
      )}

      {service.available && service.fee_rules.length === 0 && (
        <p className="px-5 pb-5 text-sm text-slate-600 sm:px-6">{t("fees_page.noRules")}</p>
      )}

      {service.available && service.fee_rules.length > 0 && (
        <table className="w-full border-t border-slate-200 text-left">
          <thead className="bg-slate-50 text-sm text-slate-600">
            <tr>
              <th scope="col" className="px-5 py-2.5 font-semibold sm:px-6">{t("fees_page.col_option")}</th>
              <th scope="col" className="hidden px-4 py-2.5 font-semibold md:table-cell">{t("fees_page.col_parts")}</th>
              <th scope="col" className="px-5 py-2.5 text-right font-semibold sm:px-6">{t("fees_page.total")}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200">
            {service.fee_rules.map((rule) => {
              const parts = rule.components.map((component) =>
                `${lang === "bn" ? component.label_bn : component.label_en} ${money(component.amount, lang)}`);
              const notes = lang === "bn" ? rule.notes_bn : rule.notes_en;
              return (
                <tr key={rule.id} className="align-top transition-colors duration-150 hover:bg-emerald-50/60">
                  <th scope="row" className="px-5 py-3.5 font-normal sm:px-6">
                    <span className="block font-semibold leading-7 text-slate-900">{selectionLabel(service, rule, lang).join(" · ") || rule.id}</span>
                    {notes && <span className="block text-sm text-slate-600">{notes}</span>}
                    {parts.length > 1 && <span className="mt-1 block text-sm text-slate-600 md:hidden">{parts.join(" + ")}</span>}
                  </th>
                  <td className="hidden w-[38%] px-4 py-3.5 text-sm leading-7 text-slate-600 md:table-cell">{parts.length > 1 ? parts.join(" + ") : "—"}</td>
                  <td className="w-px whitespace-nowrap px-5 py-3.5 text-right text-lg font-bold tabular-nums text-brand-800 sm:px-6">{money(rule.total, lang)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}

      <footer className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 border-t border-slate-200 p-5 sm:px-6">
        <p className="min-w-0 text-sm text-slate-600">
          {t("fees_page.verified")}: {service.last_verified}
          <a href={service.source_url} target="_blank" rel="noopener noreferrer" className="mt-0.5 flex items-start gap-1.5 text-emerald-800 underline underline-offset-4 [overflow-wrap:anywhere]">
            <ExternalLink size={15} className="mt-1 shrink-0" aria-hidden="true" />{t("fees_page.source")}: {service.source_url}
          </a>
        </p>
        <div className="flex flex-wrap gap-2">
          <Link href={`/redflag?service=${service.service_id}`} className="btn-secondary">
            <Calculator size={17} aria-hidden="true" />{t("fees_page.openChecker")}
          </Link>
          <Link href={`/services/${service.service_id}`} className="btn-secondary">
            {t("fees_page.serviceGuide")}<ArrowRight size={16} aria-hidden="true" />
          </Link>
        </div>
      </footer>
    </section>
  );
}

export default function FeesPage() {
  const { t } = useTranslation("translation");
  const { lang } = useLanguage();
  const currentLang = lang as "bn" | "en";
  const [catalog, setCatalog] = useState<FeeCatalog | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [offline, setOffline] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const loadError = t("fees_page.error");

  useEffect(() => {
    let active = true;
    (async () => {
      setLoading(true); setError("");
      try {
        const data = await getFeeSchedules();
        if (active) {
          setCatalog(data);
          setOffline(Boolean((data as FeeCatalog & { offline_fallback?: boolean }).offline_fallback));
        }
      } catch {
        if (active) setError(loadError);
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => { active = false; };
  }, [loadError, attempt]);

  const services = catalog?.services ?? [];

  return (
    <main className="page">
        <header className="page-head">
          <h1>{t("fees_page.title")}</h1>
          <p>{t("fees_page.intro")}</p>
          <div className="mt-5 flex flex-wrap items-center gap-x-4 gap-y-2">
            <Link href="/redflag" className="btn-primary">
              <Calculator size={18} aria-hidden="true" />{t("fees_page.openChecker")}
            </Link>
            <span className="text-slate-700">{t("fees_page.checkerIntro")}</span>
          </div>
        </header>

        {loading && <p role="status" className="card-modern p-8 text-center text-slate-500">{t("fees_page.loading")}</p>}
        {!loading && error && <div role="alert" className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-red-200 bg-red-50 p-5 text-red-800">
          <span>{error}</span>
          <button type="button" onClick={() => setAttempt((value) => value + 1)} className="btn-primary text-xs">{t("common.retry")}</button>
        </div>}
        {!loading && !error && offline && <p role="status" className="mb-5 rounded-xl border border-amber-200 bg-amber-50 p-3.5 text-sm text-amber-900">{t("fees_page.offline")}</p>}
        {!loading && !error && services.length === 0 && <p className="card-modern p-8 text-center text-slate-500">{t("fees_page.empty")}</p>}

        {!loading && !error && services.length > 0 && (
          <div className="grid gap-6 lg:grid-cols-[15rem_minmax(0,1fr)] lg:gap-10">
            <nav aria-label={t("fees_page.jump")} className="lg:sticky lg:top-24 lg:self-start">
              <p className="mb-2 text-sm font-semibold text-slate-600">{t("fees_page.jump")}</p>
              <ul className="flex flex-wrap gap-2 lg:flex-col lg:gap-1">
                {services.map((service) => {
                  const Icon = serviceIcon(service.service_id);
                  return (
                    <li key={service.service_id}>
                      <a href={`#fee-${service.service_id}`} className="flex min-h-11 items-center gap-2.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm font-semibold text-slate-800 transition-colors duration-150 hover:bg-emerald-50 hover:text-emerald-800 lg:border-transparent lg:bg-transparent">
                        <Icon size={18} className="shrink-0 text-emerald-700" aria-hidden="true" />
                        {currentLang === "bn" ? service.label_bn : service.label_en}
                      </a>
                    </li>
                  );
                })}
              </ul>
            </nav>
            <div className="min-w-0 space-y-6">
              {services.map((service) => (
                <FeeServiceSection key={service.service_id} service={service} lang={currentLang} />
              ))}
            </div>
          </div>
        )}

        <p className="mt-8 flex max-w-prose items-start gap-2.5 text-sm text-slate-600">
          <ShieldCheck size={18} className="mt-0.5 shrink-0 text-emerald-700" aria-hidden="true" />
          {t("fees_page.disclaimer")}
        </p>
    </main>
  );
}
