"use client";

import Link from "next/link";
import { useTranslation } from "react-i18next";
import { ArrowRight, Calculator, CheckCircle2, ClipboardCheck, FileSearch, MessageSquareWarning } from "lucide-react";
import catalog from "../public/services/catalog.json";
import BuildathonBadge from "../components/buildathon-badge";
import { INTAKE_HREF } from "../components/copilot-view-sync";
import { serviceIcon, serviceTone } from "../components/service-icons";
import { useLanguage } from "../lib/language";

const services = catalog.services.filter((service) => service.enabled);

const TOOLS = [
  { href: INTAKE_HREF, icon: ClipboardCheck, title: "nav.intake", text: "home.tool_intake" },
  { href: "/redflag", icon: Calculator, title: "nav.redflag", text: "home.tool_fee" },
  { href: "/identity-check", icon: FileSearch, title: "nav.identity-check", text: "home.tool_documents" },
  { href: "/grs", icon: MessageSquareWarning, title: "nav.grs", text: "home.tool_complaint" },
];

export default function HomePage() {
  const { t } = useTranslation("translation");
  const { lang } = useLanguage();

  return (
    <main>
      <section className="on-dark bg-brand-900 px-[var(--gutter)] py-10 text-white sm:py-14">
        <div className="grid items-center gap-10 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:gap-14">
          <div>
            <BuildathonBadge variant="hero" />
            <h1 className="text-[clamp(2.1rem,4.6vw,3.5rem)] font-bold leading-[1.28]">
              {t("home.title_line1")}
              <span className="block text-marigold-400">{t("home.title_line2")}</span>
            </h1>
            <p className="mt-5 max-w-xl text-lg leading-8 text-brand-100">{t("home.copy")}</p>
            <div className="mt-7 flex flex-wrap gap-3">
              <Link href={INTAKE_HREF} className="btn-accent min-h-12">
                {t("home.cta_intake")}
                <ArrowRight size={18} aria-hidden="true" />
              </Link>
              <Link href="/services" className="btn-on-dark min-h-12">
                {t("home.cta_browse")}
              </Link>
            </div>
          </div>

          <div className="rounded-2xl bg-white p-3 text-slate-900 sm:p-4">
            <h2 className="px-3 pb-2 pt-2 text-lg font-bold text-brand-900">{t("home.quick_access_title")}</h2>
            <ul className="grid sm:grid-cols-2">
              {services.map((service) => {
                const Icon = serviceIcon(service.service_id);
                return (
                  <li key={service.service_id}>
                    <Link
                      href={`/services/${service.service_id}`}
                      className="group flex min-h-[72px] items-center gap-3 rounded-xl p-3 transition-colors duration-150 hover:bg-brand-50 focus-visible:!outline-brand-500"
                    >
                      <span className={`grid h-11 w-11 shrink-0 place-items-center rounded-xl ${serviceTone(service.service_id)}`}>
                        <Icon size={22} aria-hidden="true" />
                      </span>
                      <span className="min-w-0 flex-1 font-semibold leading-6">
                        {lang === "bn" ? service.service_name_bn : service.service_name_en}
                      </span>
                      <ArrowRight
                        size={17}
                        aria-hidden="true"
                        className="shrink-0 text-slate-400 transition-transform duration-200 group-hover:translate-x-1 group-hover:text-brand-700"
                      />
                    </Link>
                  </li>
                );
              })}
            </ul>
          </div>
        </div>

        <ul className="mt-10 flex flex-wrap gap-x-8 gap-y-2 border-t border-white/15 pt-5 text-sm text-brand-100">
          {["home.trust_badge1", "home.trust_badge2", "home.trust_badge3"].map((key) => (
            <li key={key} className="flex items-center gap-2">
              <CheckCircle2 size={16} className="shrink-0 text-marigold-400" aria-hidden="true" />
              {t(key)}
            </li>
          ))}
        </ul>
      </section>

      <section className="grid gap-x-14 gap-y-6 px-[var(--gutter)] py-14 lg:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
        <h2 className="text-[clamp(1.5rem,2.6vw,2rem)] font-bold leading-snug text-brand-900">{t("home.tools_title")}</h2>
        <ul className="divide-y divide-slate-200 border-y border-slate-200">
          {TOOLS.map(({ href, icon: Icon, title, text }) => (
            <li key={href}>
              <Link href={href} className="group flex items-center gap-4 py-5 transition-colors duration-150 hover:text-brand-700">
                <Icon size={26} strokeWidth={1.75} className="shrink-0 text-brand-700" aria-hidden="true" />
                <span className="min-w-0 flex-1">
                  <span className="block text-lg font-bold">{t(title)}</span>
                  <span className="mt-0.5 block leading-7 text-slate-600">{t(text)}</span>
                </span>
                <ArrowRight size={19} aria-hidden="true" className="shrink-0 text-slate-400 transition-transform duration-200 group-hover:translate-x-1 group-hover:text-brand-700" />
              </Link>
            </li>
          ))}
        </ul>
      </section>
    </main>
  );
}
