"use client";

import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { useRouter } from "next/navigation";
import {
  askCopilotChat,
  getServices,
  type Citation,
  type CopilotChatResponse,
  type ServiceSummary,
} from "../../lib/api";
import { useTranslation } from "react-i18next";
import { useLanguage } from "../../lib/language";
import { Bot, ClipboardCheck, RotateCcw, Send, ShieldCheck, User, ExternalLink } from "lucide-react";
import IntakeCard from "../../components/intake-card";
import { CopilotViewSync, INTAKE_HREF, type CopilotView } from "../../components/copilot-view-sync";
import { errorKey } from "../../lib/errors";

type Lang = "bn" | "en";

type ChatMessage = {
  id: number;
  role: "user" | "assistant";
  content: string;
  response?: CopilotChatResponse;
};

const officialLinks = {
  bn: [
    { category: "পাসপোর্ট", items: [
      { label: "সরকারি ই-পাসপোর্ট পোর্টাল", url: "https://www.epassport.gov.bd/" },
      { label: "ই-পাসপোর্ট আবেদন নির্দেশনা", url: "https://epassport.gov.bd/instructions/instructions" },
      { label: "পাসপোর্ট ফি তালিকা", url: "https://www.epassport.gov.bd/instructions/passport-fees" },
    ]},
    { category: "জাতীয় পরিচয়পত্র (NID)", items: [
      { label: "NID আবেদন পোর্টাল", url: "https://services.nidw.gov.bd/" },
      { label: "নির্বাচন কমিশন ওয়েবসাইট", url: "https://ecs.gov.bd/" },
    ]},
    { category: "জন্ম ও মৃত্যু নিবন্ধন", items: [
      { label: "BDRIS পোর্টাল", url: "https://bdris.gov.bd/" },
      { label: "জন্ম নিবন্ধন যাচাই (everify)", url: "https://everify.bdris.gov.bd" },
    ]},
    { category: "জমি ও নামজারি", items: [
      { label: "ভূমি মন্ত্রণালয়", url: "https://land.gov.bd/" },
      { label: "ই-নামজারি পোর্টাল", url: "https://mutation.land.gov.bd/" },
    ]},
    { category: "অভিযোগ নিষ্পত্তি (GRS)", items: [
      { label: "GRS অভিযোগ পোর্টাল", url: "https://www.grs.gov.bd/complainWithoutLogin.do" },
    ]},
    { category: "ড্রাইভিং লাইসেন্স", items: [
      { label: "BRTA সার্ভিস পোর্টাল", url: "https://bsp.brta.gov.bd/" },
      { label: "BRTA ড্রাইভিং লাইসেন্স", url: "https://brta.gov.bd/pages/static-pages/6922e0e7933eb65569e2919e" },
      { label: "BRTA ফি তালিকা", url: "https://brta.gov.bd/pages/static-pages/6addd34265d13e4ec446546c" },
    ]},
  ],
  en: [
    { category: "Passport", items: [
      { label: "Official e-Passport portal", url: "https://www.epassport.gov.bd/" },
      { label: "e-Passport application instructions", url: "https://epassport.gov.bd/instructions/instructions" },
      { label: "Passport fee schedule", url: "https://www.epassport.gov.bd/instructions/passport-fees" },
    ]},
    { category: "National ID (NID)", items: [
      { label: "NID application portal", url: "https://services.nidw.gov.bd/" },
      { label: "Election Commission website", url: "https://ecs.gov.bd/" },
    ]},
    { category: "Birth and death registration", items: [
      { label: "BDRIS portal", url: "https://bdris.gov.bd/" },
      { label: "Birth record verification (everify)", url: "https://everify.bdris.gov.bd" },
    ]},
    { category: "Land and mutation", items: [
      { label: "Ministry of Land", url: "https://land.gov.bd/" },
      { label: "e-Mutation portal", url: "https://mutation.land.gov.bd/" },
    ]},
    { category: "Grievance redress (GRS)", items: [
      { label: "GRS complaint portal", url: "https://www.grs.gov.bd/complainWithoutLogin.do" },
    ]},
    { category: "Driving licence", items: [
      { label: "BRTA Service Portal", url: "https://bsp.brta.gov.bd/" },
      { label: "BRTA driving licence", url: "https://brta.gov.bd/pages/static-pages/6922e0e7933eb65569e2919e" },
      { label: "BRTA fee list", url: "https://brta.gov.bd/pages/static-pages/6addd34265d13e4ec446546c" },
    ]},
  ],
};

function CitationList({ citations, title }: { citations: Citation[]; title: string }) {
  if (citations.length === 0) return null;
  return (
    <details className="mt-3 rounded-xl border border-emerald-100 bg-emerald-50/40 p-3.5 text-sm transition-all">
      <summary className="cursor-pointer font-semibold text-emerald-900 select-none">
        {title} ({citations.length})
      </summary>
      <ul className="mt-3 space-y-2.5">
        {citations.map((citation) => (
          <li
            key={`${citation.url}-${citation.last_verified}-${citation.quote_snippet.slice(0, 24)}`}
            className="rounded-lg bg-white border border-emerald-100 p-2.5 "
          >
            <div className="flex flex-wrap items-center justify-between gap-1">
              <a
                href={citation.url}
                target="_blank"
                rel="noopener noreferrer"
                className="font-medium text-emerald-800 hover:text-emerald-950 underline inline-flex items-center gap-1"
              >
                {citation.title}
                <ExternalLink size={12} aria-hidden="true" />
              </a>
              <span className="text-xs font-semibold text-emerald-700 bg-emerald-50 border border-emerald-200 rounded-full px-2 py-0.5">
                ✓ {citation.last_verified}
              </span>
            </div>
            <p className="mt-1.5 text-xs leading-5 text-slate-600 italic">“{citation.quote_snippet}”</p>
          </li>
        ))}
      </ul>
    </details>
  );
}

export default function CopilotPage() {
  const { t } = useTranslation("translation");
  const { lang } = useLanguage();
  const currentLang = lang as Lang;
  const links = currentLang === "bn" ? officialLinks.bn : officialLinks.en;

  const [services, setServices] = useState<ServiceSummary[]>([]);
  const [serviceId, setServiceId] = useState("");
  const [detected, setDetected] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [wakingUp, setWakingUp] = useState(false);
  const [error, setError] = useState("");
  const [mode, setMode] = useState<CopilotView>("chat");
  // Once opened, the checklist stays mounted so switching tabs keeps its answers.
  const [intakeOpened, setIntakeOpened] = useState(false);
  const router = useRouter();
  const currentTurn = useRef(0);
  const nextId = useRef(1);
  const slowTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const catalog = await getServices();
        if (active) setServices(catalog.services);
      } catch {
        // The assistant still works without a service scope selector.
      }
    })();
    return () => { active = false; };
  }, []);

  useEffect(() => {
    // Bring the latest question to the top, so its answer is read from the start.
    const box = scrollRef.current;
    const question = [...(box?.querySelectorAll<HTMLElement>("[data-role=user]") ?? [])].at(-1);
    if (!box || !question || typeof box.scrollTo !== "function") return;
    const top = box.scrollTop + question.getBoundingClientRect().top - box.getBoundingClientRect().top - 12;
    box.scrollTo({ top, behavior: "smooth" });
  }, [messages, loading, wakingUp]);

  useEffect(() => () => {
    if (slowTimerRef.current) clearTimeout(slowTimerRef.current);
  }, []);

  // Links shared before the view moved into the query string used #intake.
  useEffect(() => {
    if (window.location.hash === "#intake") router.replace(INTAKE_HREF, { scroll: false });
  }, [router]);

  // Bring the checklist panel into view when the intake tab is opened.
  useEffect(() => {
    if (mode !== "intake") return;
    setIntakeOpened(true);
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    document.getElementById("intake")?.scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "start" });
  }, [mode]);

  // Next.js keeps useSearchParams in step with replaceState, which updates `mode`.
  function changeMode(next: CopilotView) {
    window.history.replaceState(null, "", next === "intake" ? INTAKE_HREF : "/copilot");
  }

  function onTabKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    event.preventDefault();
    const next = mode === "chat" ? "intake" : "chat";
    changeMode(next);
    document.getElementById(`copilot-tab-${next}`)?.focus();
  }

  const selected = useMemo(
    () => services.find((service) => service.service_id === serviceId) ?? null,
    [services, serviceId]
  );
  const detectedService = useMemo(
    () => services.find((service) => service.service_id === detected) ?? null,
    [services, detected]
  );

  const lastSuggestions = useMemo(() => {
    const assistant = [...messages].reverse().find((message) => message.role === "assistant");
    return assistant?.response?.suggested_questions ?? [];
  }, [messages]);

  async function send(text: string) {
    const question = text.trim();
    if (!question || loading) return;
    const turn = ++currentTurn.current;
    setError("");
    setInput("");
    const history = messages.map(({ role, content }) => ({ role, content }));
    const questionId = nextId.current++;
    setMessages((prev) => [...prev, { id: questionId, role: "user", content: question }]);
    setLoading(true);
    // Free-tier backend may need ~60s to wake; say so before the user leaves.
    if (slowTimerRef.current) clearTimeout(slowTimerRef.current);
    slowTimerRef.current = setTimeout(() => setWakingUp(true), 6_000);
    try {
      const response = await askCopilotChat(question, history, currentLang, serviceId || undefined, detected || undefined);
      if (turn !== currentTurn.current) return;
      setMessages((prev) => [
        ...prev,
        { id: nextId.current++, role: "assistant", content: response.answer, response },
      ]);
      if (response.service_id) setDetected(response.service_id);
    } catch (reason) {
      if (turn !== currentTurn.current) return;
      // Put the unanswered question back so it can be sent again unchanged.
      setMessages((prev) => prev.filter((message) => message.id !== questionId));
      setInput(question);
      setError(t(errorKey(reason)));
    } finally {
      if (turn === currentTurn.current) stopWaiting();
    }
  }

  function stopWaiting() {
    setLoading(false);
    setWakingUp(false);
    if (slowTimerRef.current) clearTimeout(slowTimerRef.current);
  }

  function reset() {
    // A reply still on its way belongs to the old conversation.
    currentTurn.current += 1;
    stopWaiting();
    setMessages([]);
    setDetected(null);
    setError("");
    setInput("");
  }

  const scopeName = selected
    ? currentLang === "bn" ? selected.service_name_bn : selected.service_name_en
    : detectedService
      ? currentLang === "bn" ? detectedService.service_name_bn : detectedService.service_name_en
      : null;

  return (
    <main className="page">
      <CopilotViewSync onChange={setMode} />
      <div>
        <header className="mb-2 flex flex-wrap items-start justify-between gap-x-4">
          <div className="page-head !mb-5">
            <h1>{t("copilot.title")}</h1>
            <p>{t("copilot.intro")}</p>
            <p className="!text-sm font-semibold">{t("copilot.ai_badge")}</p>
          </div>
          {mode === "chat" && messages.length > 0 && (
            <button
              type="button"
              onClick={reset}
              className="btn-secondary text-sm"
            >
              <RotateCcw size={15} aria-hidden="true" /> {t("copilot.new_chat")}
            </button>
          )}
        </header>

        <div
          role="tablist"
          onKeyDown={onTabKeyDown}
          aria-label={t("copilot.mode_label")}
          className="mb-6 inline-flex w-full flex-wrap gap-1 rounded-xl border border-slate-200 bg-white p-1  sm:w-auto"
        >
          <button
            type="button"
            role="tab"
            id="copilot-tab-chat"
            aria-selected={mode === "chat"}
            aria-controls="copilot-panel-chat"
            tabIndex={mode === "chat" ? 0 : -1}
            onClick={() => changeMode("chat")}
            className={`inline-flex min-h-10 flex-1 items-center justify-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold transition sm:flex-none ${
              mode === "chat" ? "bg-brand-700 text-white " : "text-slate-600 hover:bg-slate-100"
            }`}
          >
            <Bot size={16} aria-hidden="true" /> {t("copilot.mode_chat")}
          </button>
          <button
            type="button"
            role="tab"
            id="copilot-tab-intake"
            aria-selected={mode === "intake"}
            aria-controls="copilot-panel-intake"
            tabIndex={mode === "intake" ? 0 : -1}
            onClick={() => changeMode("intake")}
            className={`inline-flex min-h-10 flex-1 items-center justify-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold transition sm:flex-none ${
              mode === "intake" ? "bg-brand-700 text-white " : "text-slate-600 hover:bg-slate-100"
            }`}
          >
            <ClipboardCheck size={16} aria-hidden="true" /> {t("copilot.mode_intake")}
          </button>
        </div>

        <div id="copilot-panel-intake" role="tabpanel" aria-labelledby="copilot-tab-intake" hidden={mode !== "intake"}>
          {(mode === "intake" || intakeOpened) && <IntakeCard embedded />}
        </div>

        <div id="copilot-panel-chat" role="tabpanel" aria-labelledby="copilot-tab-chat" hidden={mode !== "chat"}>
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="min-w-0 lg:col-span-2">
            <section className="flex flex-col sm:h-[80vh] sm:max-h-[760px] sm:min-h-[580px] overflow-hidden rounded-2xl border border-slate-200 bg-white ">
              <div className="border-b border-slate-200 bg-slate-50/80 px-5 py-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <label htmlFor="service-scope" className="text-sm font-semibold text-slate-700">
                    {t("copilot.scope")}
                  </label>
                  <select
                    id="service-scope"
                    value={serviceId}
                    onChange={(event) => {
                      setServiceId(event.target.value);
                      setDetected(null);
                    }}
                    className="min-h-10 rounded-lg border border-slate-300 bg-white px-3 text-sm focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-100"
                  >
                    <option value="">{t("copilot.general")}</option>
                    {services.map((service) => (
                      <option key={service.service_id} value={service.service_id}>
                        {currentLang === "bn" ? service.service_name_bn : service.service_name_en}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="mt-2.5 flex flex-wrap items-center gap-2 text-xs text-slate-500">
                  {scopeName ? (
                    <span className="rounded-full bg-emerald-100 px-2.5 py-1 font-semibold text-emerald-800">
                      {scopeName}
                    </span>
                  ) : (
                    <span>{t("copilot.auto_scope")}</span>
                  )}
                  <span className="inline-flex items-center gap-1 text-slate-500">
                    <ShieldCheck size={13} aria-hidden="true" className="text-emerald-700" /> {t("copilot.privacy")}
                  </span>
                </div>
              </div>

              <div ref={scrollRef} className="max-h-[65vh] min-h-[18rem] flex-1 space-y-5 overflow-y-auto px-4 py-5 sm:max-h-none sm:min-h-0 sm:px-5" aria-live="polite">
                {messages.length === 0 && (
                  <div className="rounded-xl border border-emerald-100 bg-emerald-50 p-4">
                    <div className="mb-2 flex items-center gap-2 font-semibold text-emerald-900">
                      <Bot size={18} aria-hidden="true" /> {t("copilot.welcome")}
                    </div>
                    <p className="text-sm leading-6 text-slate-700">{t("copilot.welcome_copy")}</p>
                    <div className="mt-3 flex flex-wrap gap-2">
                      {(currentLang === "bn"
                        ? ["পাসপোর্টের ফি কত?", "জন্ম নিবন্ধন সংশোধন করব কীভাবে?", "দালাল ছাড়া কীভাবে আবেদন করব?"]
                        : ["What is the passport fee?", "How do I correct a birth record?", "How do I apply without an agent?"]
                      ).map((prompt) => (
                        <button
                          key={prompt}
                          type="button"
                          onClick={() => void send(prompt)}
                          className="min-h-10 rounded-full border border-emerald-200 bg-white px-3.5 py-1.5 text-left text-sm font-medium text-emerald-800 hover:bg-emerald-100/70 transition-colors"
                        >
                          {prompt}
                        </button>
                      ))}
                    </div>
                  </div>
                )}

                {messages.map((message) => (
                  <div key={message.id} data-role={message.role} className="animate-fadeIn">
                    <div className={`flex items-start gap-2.5 ${message.role === "user" ? "flex-row-reverse" : ""}`}>
                      <span
                        className={`mt-0.5 grid h-8 w-8 flex-none place-items-center rounded-full text-white ${
                          message.role === "user" ? "bg-slate-800" : "bg-brand-700"
                        }`}
                        aria-hidden="true"
                      >
                        {message.role === "user" ? <User size={16} /> : <Bot size={16} />}
                      </span>
                      <div className={`min-w-0 max-w-[85%] ${message.role === "user" ? "text-right" : ""}`}>
                        <p className="mb-1 text-xs font-semibold text-slate-600">
                          {message.role === "user" ? t("copilot.you") : t("copilot.assistant")}
                        </p>
                        <div
                          className={`inline-block max-w-full whitespace-pre-wrap [overflow-wrap:anywhere] rounded-2xl px-4 py-3 text-left text-[15px] leading-7  ${
                            message.role === "user"
                              ? "rounded-tr-xs bg-brand-700 text-white"
                              : "rounded-tl-xs bg-white text-slate-800 border border-slate-200"
                          }`}
                        >
                          {message.content}
                        </div>
                        {message.role === "assistant" && message.response && (
                          <div className="mt-2">
                            <div className="flex flex-wrap items-center gap-2 text-xs">
                              {message.response.grounded && message.response.answer_found !== false ? (
                                <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2.5 py-1 font-semibold text-emerald-800">
                                  <ShieldCheck size={13} aria-hidden="true" /> {t("copilot.grounded")}
                                </span>
                              ) : message.response.answer_found === false || message.response.answer_found === undefined ? (
                                <span className="rounded-full bg-amber-100 px-2.5 py-1 font-semibold text-amber-900">
                                  {t("copilot.fallback")}
                                </span>
                              ) : null}
                              {message.response.generation_mode === "api" && message.response.llm_provider && (
                                <span className="text-slate-500">
                                  {t("copilot.answeredBy")}: {message.response.llm_provider}
                                  {message.response.llm_model ? ` · ${message.response.llm_model}` : ""}
                                </span>
                              )}
                              {message.response.generation_mode === "extractive" && (
                                <span className="text-slate-500">{t("copilot.extractive")}</span>
                              )}
                              {message.response.generation_mode === "screened_local" && (
                                <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2.5 py-1 font-semibold text-slate-700">
                                  <ShieldCheck size={13} aria-hidden="true" /> {t("copilot.localPrivacy")}
                                </span>
                              )}
                            </div>
                            <CitationList citations={message.response.citations} title={t("copilot.source")} />
                          </div>
                        )}
                      </div>
                    </div>
                  </div>
                ))}

                {loading && (
                  <div className="flex items-start gap-2.5 animate-fadeIn">
                    <span className="mt-0.5 grid h-8 w-8 flex-none place-items-center rounded-full bg-brand-700 text-white">
                      <Bot size={16} />
                    </span>
                    <div>
                      <p className="mb-1 text-xs font-semibold text-slate-600">
                        {t("copilot.assistant")}
                      </p>
                      <div className="inline-flex items-center gap-2.5 rounded-2xl rounded-tl-xs border border-emerald-100 bg-emerald-50 px-4 py-3 text-slate-600">
                        <span className="inline-flex gap-1 items-center">
                          <span className="h-2 w-2 rounded-full bg-brand-700 pulse-dot-1" />
                          <span className="h-2 w-2 rounded-full bg-brand-700 pulse-dot-2" />
                          <span className="h-2 w-2 rounded-full bg-brand-700 pulse-dot-3" />
                        </span>
                        <span className="text-xs text-slate-500 font-medium">{t("copilot.loading")}</span>
                      </div>
                      {wakingUp && (
                        <div className="mt-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800 max-w-md">
                          {t("copilot.waking")}
                        </div>
                      )}
                    </div>
                  </div>
                )}
              </div>

              {lastSuggestions.length > 0 && !loading && (
                <div className="flex flex-wrap items-center gap-2 border-t border-slate-200 bg-slate-50 px-4 py-3">
                  <span className="w-full text-sm font-semibold text-slate-600 sm:w-auto">{t("copilot.suggested")}</span>
                  {lastSuggestions.map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      onClick={() => void send(prompt)}
                      className="min-h-10 rounded-full border border-slate-300 bg-white px-3.5 py-1 text-left text-sm font-medium text-slate-700 hover:border-emerald-300 hover:text-emerald-800 transition-colors"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
              )}

              <form
                onSubmit={(event) => {
                  event.preventDefault();
                  void send(input);
                }}
                className="border-t border-slate-200 p-3 sm:p-4 bg-white"
              >
                <div className="flex items-end gap-2">
                  <label htmlFor="copilot-input" className="sr-only">
                    {t("copilot.question")}
                  </label>
                  <textarea
                    id="copilot-input"
                    required
                    minLength={2}
                    maxLength={1000}
                    rows={2}
                    value={input}
                    onChange={(event) => setInput(event.target.value)}
                    onKeyDown={(event) => {
                      // Enter also confirms a word in Bangla input methods; do not send then.
                      if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                        event.preventDefault();
                        void send(input);
                      }
                    }}
                    placeholder={t("copilot.placeholder")}
                    className="min-h-11 flex-1 resize-none rounded-xl border border-slate-300 px-3 py-2.5 text-[15px] focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-100"
                    disabled={loading}
                  />
                  <button
                    type="submit"
                    disabled={loading || !input.trim()}
                    className="btn-primary min-h-11 px-4 py-2.5"
                  >
                    <Send size={17} aria-hidden="true" />
                    <span className="hidden sm:inline">{loading ? t("copilot.loading") : t("copilot.ask")}</span>
                  </button>
                </div>
                <p className="mt-2 text-xs text-slate-500">{t("copilot.boundary")}</p>
                {error && <p role="alert" className="mt-2 rounded-lg bg-red-50 p-2 text-sm text-red-800">{error}</p>}
              </form>
            </section>
          </div>

          <aside className="lg:col-span-1">
            <section className="rounded-2xl border border-slate-200 bg-white p-5 ">
              <h2 className="mb-2 text-lg font-bold text-slate-900">{t("copilot.links_title")}</h2>
              <p className="mb-4 text-xs text-slate-500 leading-relaxed">{t("copilot.links_intro")}</p>
              <div className="space-y-4">
                {links.map((group) => (
                  <div key={group.category} className="space-y-1.5">
                    <h3 className="text-xs font-boldr text-emerald-900">{group.category}</h3>
                    <ul className="space-y-1">
                      {group.items.map((item) => (
                        <li key={item.url}>
                          <a
                            href={item.url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="text-sm text-emerald-800 underline hover:text-emerald-950 inline-flex items-center gap-1"
                          >
                            {item.label}
                            <ExternalLink size={11} aria-hidden="true" className="text-emerald-600" />
                          </a>
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            </section>
          </aside>
        </div>
        </div>
      </div>
    </main>
  );
}
