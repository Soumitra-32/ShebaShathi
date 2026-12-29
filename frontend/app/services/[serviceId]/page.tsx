"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useTranslation } from "react-i18next";
import {
  ArrowRight,
  CheckCircle2,
  Printer,
  ShieldCheck,
} from "lucide-react";
import { useLanguage } from "../../../lib/language";
import {
  getService,
  ApiError,
  ServiceDetail,
  ServiceTaskDocument,
} from "../../../lib/api";
import { serviceIcon, serviceTone } from "../../../components/service-icons";
import { VerificationBadges, VerificationDates } from "../../../components/verification-status";
import { describeSourceCheck } from "../../../lib/verification";

function documentsFor(service: ServiceDetail): ServiceTaskDocument[] {
  const seen = new Map<string, ServiceTaskDocument>();
  for (const task of service.tasks) {
    for (const doc of task.documents ?? []) {
      if (!seen.has(doc.id)) seen.set(doc.id, doc);
    }
  }
  return [...seen.values()];
}

export default function ServiceOverviewPage() {
  const params = useParams<{ serviceId: string }>();
  const serviceId = params?.serviceId ?? "";
  const { t } = useTranslation("translation");
  const { lang } = useLanguage();
  const currentLang = lang;
  const [service, setService] = useState<ServiceDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const notFoundMessage = t("service_overview.notFound");
  const loadError = t("service_overview.error");

  useEffect(() => {
    let active = true;
    (async () => {
      setLoading(true); setError("");
      try {
        const data = await getService(serviceId);
        if (active) setService(data);
      } catch (reason) {
        if (active) setError(reason instanceof ApiError && reason.status === 404 ? notFoundMessage : loadError);
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => { active = false; };
  }, [serviceId, notFoundMessage, loadError]);

  const count = (value: number) => value.toLocaleString(currentLang === "bn" ? "bn-BD" : "en-GB");
  const documents = useMemo(() => service ? documentsFor(service) : [], [service]);
  const ServiceIcon = serviceIcon(serviceId);

  return <main className="page">
    <div>
      <div className="mb-6 print:hidden">
        <Link href="/services" className="text-sm font-medium text-emerald-800 hover:text-emerald-950 underline">{t("service_overview.back")}</Link>
      </div>

      {loading && <p role="status" className="rounded-xl border border-slate-200 bg-white p-6 text-center text-slate-500 print:hidden">{t("service_overview.loading")}</p>}
      {error && <p role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-red-800 print:hidden">{error}</p>}

      {service && <article className="grid items-start print:block gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,22rem)] lg:gap-8">
        <header className="print:hidden lg:col-span-2">
          <div className="flex items-start gap-4">
            <span className={`grid h-14 w-14 shrink-0 place-items-center rounded-2xl ${serviceTone(serviceId)}`}><ServiceIcon size={28} aria-hidden="true" /></span>
            <div className="min-w-0">
              <h1 className="text-[clamp(1.8rem,3.4vw,2.5rem)] font-bold leading-snug text-brand-900">{currentLang === "bn" ? service.service_name_bn : service.service_name_en}</h1>
              <p className="mt-1 text-slate-600">{t("service_overview.authority")}: {currentLang === "bn" ? service.authority_bn : service.authority_en}</p>
            </div>
          </div>
          <p className="mt-4 max-w-3xl text-lg leading-8 text-slate-700">{currentLang === "bn" ? service.summary_bn : service.summary_en}</p>

        </header>

        <div className="min-w-0 space-y-8 print:hidden">
        <section>
          <h2 className="text-xl font-bold text-slate-900">{t("service_overview.tasks")}</h2>
          <p className="mt-1 text-slate-600">{t("service_overview.tasksIntro")}</p>
          <ol className="card-modern mt-4 divide-y divide-slate-200 overflow-hidden">
            {service.tasks.map((task) => <li key={task.id}>
              <Link href={`/services/${service.service_id}/guide?task=${encodeURIComponent(task.id)}`} className="group flex w-full items-center justify-between gap-4 p-4 transition-colors duration-150 hover:bg-emerald-50 focus-visible:!-outline-offset-4 sm:p-5">
                <span className="flex min-w-0 items-start gap-3">
                                    <span className="min-w-0">
                    <span className="block text-lg font-semibold leading-7 text-slate-900">{currentLang === "bn" ? task.label_bn : task.label_en}</span>
                    <span className="mt-0.5 block text-sm text-slate-600">
                      {t("service_overview.taskCounts", {
                        steps: count((currentLang === "bn" ? task.steps_bn : task.steps_en).length),
                        documents: count((task.documents ?? []).length),
                      })}
                    </span>
                  </span>
                </span>
                <span className="inline-flex shrink-0 items-center gap-1.5 font-semibold text-brand-700"><span className="hidden sm:inline">{t("service_overview.choose")}</span><ArrowRight size={18} aria-hidden="true" className="transition-transform duration-200 group-hover:translate-x-1" /></span>
              </Link>
            </li>)}
          </ol>
        </section>

        {documents.length > 0 && <section>
          <h2 className="text-xl font-bold text-slate-900">{t("service_overview.documents")}</h2>
          <ul className="mt-3 grid gap-x-8 sm:grid-cols-2">
            {documents.map(doc => <li key={doc.id} className="border-b border-slate-200 py-3">
              <span className="flex items-start gap-2 font-medium text-slate-800"><CheckCircle2 size={18} className="mt-1 shrink-0 text-emerald-700" aria-hidden="true" />{currentLang === "bn" ? doc.label_bn : doc.label_en}</span>
              <span className="ml-[26px] block text-sm text-slate-600">{doc.conditional ? t("service_guide.optional") : t("service_guide.required")}</span>
            </li>)}
          </ul>
        </section>}

        <section className="border-t border-slate-200 pt-5 text-sm text-slate-600">
          <p className="flex items-start gap-2"><ShieldCheck size={18} className="mt-0.5 shrink-0" aria-hidden="true" />{t("service_overview.privacy")}</p>
          <p className="mt-2">{t("service_overview.boundary")}</p>
        </section>

        </div>

        <aside className="card-modern p-5 print:hidden lg:sticky lg:top-24">
          <div><VerificationBadges service={service} /></div>
          <div className="mt-2"><VerificationDates service={service} /></div>
          {describeSourceCheck(service, currentLang).needsReview && <p role="status" className="mt-3 rounded-lg bg-amber-50 p-3 text-sm text-amber-900">{t("service_overview.changeDetected")}</p>}
          <p className="mt-2 text-sm text-slate-600 [overflow-wrap:anywhere]">{t("service_overview.sourceCheck")}: <a className="underline" href={service.source_url} target="_blank" rel="noopener noreferrer">{service.source_url}</a></p>
          {service.offline_fallback && <p role="status" className="mt-3 rounded-lg bg-amber-50 p-3 text-sm text-amber-900">{t("service_overview.offline")}</p>}

          <div className="mt-5 grid gap-2">
            <button type="button" onClick={() => window.print()} className="btn-secondary">
              <Printer size={17} aria-hidden="true" />{t("service_overview.printFull")}
            </button>
            <Link href="/fees" className="btn-secondary">
              {t("service_overview.feesLink")}<ArrowRight size={16} aria-hidden="true" />
            </Link>
          </div>
          <p className="mt-2 text-sm text-slate-600">{t("service_overview.feesNote")}</p>
        {service.official_links.length > 0 && <section className="mt-6 border-t border-slate-200 pt-5">
          <h2 className="font-bold text-slate-900">{t("service_overview.official")}</h2>
          <ul className="mt-3 space-y-2">{service.official_links.map(link => <li key={link.url}>
            <a className="text-emerald-800 underline hover:text-emerald-950 font-medium" href={link.url} target="_blank" rel="noopener noreferrer">{currentLang === "bn" ? link.label_bn : link.label_en}</a>
          </li>)}</ul>
        </section>}

        </aside>

        <p className="max-w-prose text-sm text-slate-600 print:hidden lg:col-span-2">{t("service_overview.disclaimer")}</p>

        {/* Printable full-service guide: every task, phase and potential document. */}
        <section id="print-service-guide" className="print-doc">
          <header className="print-header">
            <p className="print-brand">ShebaShathi BD</p>
            <h1>{currentLang === "bn" ? service.service_name_bn : service.service_name_en}</h1>
            <p>{t("service_overview.authority")}: {currentLang === "bn" ? service.authority_bn : service.authority_en}</p>
            <p>{t("service_guide.verifiedOn")}: {service.last_verified} · {t("service_guide.source")}: {service.source_url}</p>
            <p>{t("service_overview.printHint")}</p>
          </header>
          {service.tasks.map((task, taskIndex) => <section key={task.id} className="print-task">
            <h2>{taskIndex + 1}. {currentLang === "bn" ? task.label_bn : task.label_en}</h2>
            <h3>{t("service_guide.workflow")}</h3>
            <ol>{(currentLang === "bn" ? task.steps_bn : task.steps_en).map((step, index) => <li key={index}>{step}</li>)}</ol>
            {(task.documents ?? []).length > 0 && <>
              <h3>{t("service_guide.documentsTitle")}</h3>
              <ul>{task.documents.map(doc => <li key={doc.id}>
                {currentLang === "bn" ? doc.label_bn : doc.label_en} — {doc.required ? t("service_guide.required") : t("service_guide.optional")}
                {doc.conditional ? ` (${t("service_guide.optional")})` : ""}
              </li>)}</ul>
            </>}
          </section>)}
          <footer className="print-footer">
            <p>{t("service_guide.boundary")}</p>
            <p>{t("service_overview.disclaimer")}</p>
          </footer>
        </section>
      </article>}

      <style jsx global>{`.print-doc { display: none; } @media print { .print-doc { display: block !important; } body { background: white !important; color: black !important; } main { min-height: 0 !important; padding: 0 !important; } .print-task { break-before: page; page-break-before: always; } .print-task:first-of-type { break-before: auto; page-break-before: auto; } .print-header { border-bottom: 2px solid #111; padding-bottom: 10px; margin-bottom: 16px; } .print-brand { font-size: 11px; letter-spacing: .12em; text-transform: uppercase; margin: 0 0 6px; } .print-header h1 { font-size: 22px; margin: 0 0 6px; } .print-header p { margin: 2px 0; font-size: 11px; } .print-task h2 { font-size: 16px; margin: 0 0 8px; } .print-task h3 { font-size: 13px; margin: 12px 0 4px; } .print-task ol, .print-task ul { margin: 0; padding-left: 20px; font-size: 12px; line-height: 1.6; } .print-footer { margin-top: 18px; border-top: 1px solid #999; padding-top: 8px; font-size: 10px; } @page { margin: 16mm; } }`}</style>
    </div>
  </main>;
}
