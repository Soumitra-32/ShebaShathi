"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useTranslation } from "react-i18next";
import { ArrowRight } from "lucide-react";
import { getServices, type ServiceCatalog } from "../../lib/api";
import { serviceIcon, serviceTone } from "../../components/service-icons";
import { VerificationBadges, VerificationDates } from "../../components/verification-status";
import { useLanguage } from "../../lib/language";

export default function ServicesPage() {
  const { t } = useTranslation("translation");
  const { lang } = useLanguage();
  const currentLang = lang;
  const [catalog, setCatalog] = useState<ServiceCatalog | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [offline, setOffline] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const loadError = t("services.error");

  useEffect(() => {
    let active = true;
    (async () => {
      setLoading(true); setError("");
      try {
        let data: ServiceCatalog | null = null;
        let usedFallback = false;
        try {
          data = await getServices();
        } catch {
          try {
            const res = await fetch("/services/catalog.json");
            if (res.ok) {
              data = (await res.json()) as ServiceCatalog;
              usedFallback = true;
            }
          } catch {
            // No static catalog either.
          }
        }
        if (active) {
          setCatalog(data);
          setOffline(usedFallback);
          setError(data ? "" : loadError);
        }
      } catch {
        if (active) setError(loadError);
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => { active = false; };
  }, [loadError, attempt]);

  return (
    <main className="page">
        <header className="page-head">
          <h1>{t("services.title")}</h1>
          <p>{t("services.intro")}</p>
        </header>

        {loading && (
          <p role="status" className="rounded-2xl border border-slate-200 bg-white p-8 text-center text-slate-500 shadow-xs">
            {t("services.loading")}
          </p>
        )}
        {!loading && !catalog && (
          <div role="alert" className="flex items-center justify-between gap-4 rounded-2xl border border-red-200 bg-red-50 p-5 text-red-800">
            <span>{t("services.error")}</span>
            <button
              type="button"
              onClick={() => setAttempt((value) => value + 1)}
              className="btn-primary min-h-9 px-3 text-xs"
            >
              {t("common.retry")}
            </button>
          </div>
        )}
        {!loading && catalog && (
          <>
            {offline && (
              <p role="status" className="mb-5 rounded-xl border border-amber-200 bg-amber-50 p-3.5 text-sm text-amber-900">
                {t("services.offline")}
              </p>
            )}
            {catalog.services.length === 0 && (
              <p role="status" className="rounded-2xl border border-slate-200 bg-white p-8 text-center text-slate-500">
                {t("services.empty")}
              </p>
            )}
            {catalog.services.length > 0 && (
              <ul className="grid grid-cols-1 gap-5 lg:grid-cols-2">
                {catalog.services.map((service) => {
                  const ServiceIcon = serviceIcon(service.service_id);
                  return (
                    <li
                      key={service.service_id}
                      className="card-modern flex min-w-0 flex-col p-5 transition-colors duration-150 hover:border-emerald-300 sm:p-6"
                    >
                      <div className="flex items-start gap-3.5">
                        <span className={`grid h-12 w-12 shrink-0 place-items-center rounded-xl ${serviceTone(service.service_id)}`}>
                          <ServiceIcon size={24} aria-hidden="true" />
                        </span>
                        <div className="min-w-0">
                          <h2 className="text-xl font-bold leading-snug text-slate-900">
                            <Link href={`/services/${service.service_id}`} className="hover:text-emerald-800">
                              {currentLang === "bn" ? service.service_name_bn : service.service_name_en}
                            </Link>
                          </h2>
                          <p className="mt-0.5 text-sm text-slate-600">
                            {currentLang === "bn" ? service.authority_bn : service.authority_en}
                          </p>
                        </div>
                      </div>

                      <p className="mt-4 leading-7 text-slate-700">
                        {currentLang === "bn" ? service.summary_bn : service.summary_en}
                      </p>

                      <div className="mb-5 mt-4 flex flex-wrap gap-2">
                        {service.tasks.map((task) => (
                          <Link
                            key={task.id}
                            href={`/services/${service.service_id}/guide?task=${encodeURIComponent(task.id)}`}
                            className="inline-flex min-h-9 items-center rounded-lg border border-slate-300 px-3 py-1 text-sm font-semibold text-slate-800 transition-colors duration-150 hover:border-emerald-600 hover:bg-emerald-50 hover:text-emerald-800"
                          >
                            {currentLang === "bn" ? task.label_bn : task.label_en}
                          </Link>
                        ))}
                      </div>

                      <div className="mt-auto border-t border-slate-200 pt-4">
                        <VerificationBadges service={service} />
                      </div>
                      <div className="mt-2">
                        <VerificationDates service={service} />
                      </div>
                      <p className="mt-1 truncate text-sm text-slate-600">
                        <a
                          className="underline hover:text-emerald-800"
                          href={service.source_url}
                          target="_blank"
                          rel="noopener noreferrer"
                        >
                          {service.source_url}
                        </a>
                      </p>

                      <Link
                        href={`/services/${service.service_id}`}
                        className="btn-primary mt-4 self-start"
                      >
                        {t("services.open")}
                        <ArrowRight size={15} aria-hidden="true" />
                      </Link>
                    </li>
                  );
                })}
              </ul>
            )}
            <p className="mt-8 max-w-prose text-sm text-slate-600">
              {currentLang === "bn" ? catalog.disclaimer_bn : catalog.disclaimer_en}
            </p>
          </>
        )}
    </main>
  );
}
