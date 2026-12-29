"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useTranslation } from "react-i18next";
import { useEffect, useState } from "react";
import { Menu, X, ShieldCheck } from "lucide-react";
import { LanguageProvider, useLanguage } from "../lib/language";
import { warmupBackend } from "../lib/api";
import "../lib/i18n";
import BuildathonBadge from "../components/buildathon-badge";
import { CopilotViewSync, INTAKE_HREF, type CopilotView } from "../components/copilot-view-sync";

/** Client-side nav with one global language switcher and a collapsible menu. */
function SiteNav() {
  const { t, i18n } = useTranslation("translation");
  const { lang, setLang } = useLanguage();
  const pathname = usePathname();
  const currentLang = lang;
  const [menuOpen, setMenuOpen] = useState(false);
  const [copilotView, setCopilotView] = useState<CopilotView>("chat");

  // sync i18n language
  useEffect(() => {
    if (i18n.resolvedLanguage !== lang) {
      void i18n.changeLanguage(lang);
    }
  }, [i18n, lang]);

  // close on Escape
  useEffect(() => {
    if (!menuOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMenuOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [menuOpen]);

  const navItems = [
    { href: INTAKE_HREF, key: "nav.intake", match: (p: string) => p === "/copilot" && copilotView === "intake" },
    { href: "/services", key: "nav.services", match: (p: string) => p.startsWith("/services") },
    { href: "/fees", key: "nav.fees", match: (p: string) => p === "/fees" },
    { href: "/copilot", key: "nav.copilot", match: (p: string) => p === "/copilot" && copilotView === "chat" },
    { href: "/identity-check", key: "nav.identity-check", match: (p: string) => p === "/identity-check" },
    { href: "/grs", key: "nav.grs", match: (p: string) => p === "/grs" },
  ];

  return (
    <nav aria-label={t("nav.label")} className="site-nav print:hidden">
      <CopilotViewSync onChange={setCopilotView} />
      <Link href="/" className="site-brand" onClick={() => setMenuOpen(false)}>
        <span className="brand-mark" aria-hidden="true">শ</span>
        <span>ShebaShathi <span className="brand-bd">BD</span></span>
      </Link>
      <BuildathonBadge variant="nav" />
      <div className="nav-controls">
        <button
          type="button"
          onClick={() => setLang(currentLang === "bn" ? "en" : "bn")}
          aria-label={t("common.switch_language")}
          className="nav-lang"
        >
          {currentLang === "bn" ? t("common.language_en") : t("common.language_bn")}
        </button>
        <button
          type="button"
          className="nav-menu-toggle"
          onClick={() => setMenuOpen((open) => !open)}
          aria-expanded={menuOpen}
          aria-controls="site-menu"
          aria-label={menuOpen ? t("nav.close_menu") : t("nav.menu")}
        >
          {menuOpen ? <X size={20} aria-hidden="true" /> : <Menu size={20} aria-hidden="true" />}
        </button>
      </div>
      <div id="site-menu" className={`site-links ${menuOpen ? "is-open" : ""}`}>
        {navItems.map((item) => {
          const isActive = pathname ? item.match(pathname) : false;
          return (
            <Link
              key={item.href}
              href={item.href}
              className={`nav-link ${isActive ? "is-active" : ""}`}
              aria-current={isActive ? "page" : undefined}
              onClick={() => setMenuOpen(false)}
            >
              {t(item.key)}
            </Link>
          );
        })}
      </div>
    </nav>
  );
}

function SiteFooter() {
  const { t } = useTranslation("translation");
  return (
    <footer className="site-footer print:hidden">
      <div className="site-footer-inner">
        <div>
          <div className="site-footer-brand">
            <span className="brand-mark" aria-hidden="true">শ</span>
            <span>ShebaShathi BD</span>
          </div>
          <p className="site-footer-disclaimer">{t("common.disclaimer")}</p>
        </div>
        <div className="site-footer-links">
          <Link href="/services">{t("nav.services")}</Link>
          <Link href="/fees">{t("nav.fees")}</Link>
          <Link href="/redflag">{t("nav.redflag")}</Link>
          <Link href="/copilot">{t("nav.copilot")}</Link>
          <Link href="/identity-check">{t("nav.identity-check")}</Link>
          <Link href="/grs">{t("nav.grs")}</Link>
        </div>
      </div>
      <p className="site-footer-note">
        <ShieldCheck size={17} aria-hidden="true" />
        {t("common.privacy_boundary")}
      </p>
    </footer>
  );
}

export default function ClientLayout({ children }: { children: React.ReactNode }) {
  // Wake the free-tier backend while the visitor browses (no user data sent).
  useEffect(() => {
    warmupBackend();
  }, []);
  return (
    <LanguageProvider>
      <SiteNav />
      <div className="site-content">
        {children}
      </div>
      <SiteFooter />
    </LanguageProvider>
  );
}
