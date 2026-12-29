"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { getFeeSchedules } from "../../lib/api";
import {
  calculateFee,
  compareWithClaimed,
  resolveSelection,
  visibleParameters,
  FeeCatalog,
  FeeService,
} from "../../lib/fees";
import { useTranslation } from "react-i18next";
import { useLanguage } from "../../lib/language";
import { serviceIcon, serviceTone } from "../../components/service-icons";
import { AlertTriangle, CheckCircle2 } from "lucide-react";
import NumberField from "../../components/number-field";
import { parseAmount } from "../../lib/numbers";

type Lang = "bn" | "en";

function ServiceTile({ serviceId }: { serviceId: string }) {
  const Icon = serviceIcon(serviceId);
  return (
    <span className={`grid h-10 w-10 shrink-0 place-items-center rounded-lg ${serviceTone(serviceId)}`}>
      <Icon size={20} aria-hidden="true" />
    </span>
  );
}

export default function FeeCheckPage() {
  const { t } = useTranslation("translation");
  const { lang } = useLanguage();
  const currentLang = lang;
  const [catalog, setCatalog] = useState<FeeCatalog | null>(null);
  const [offline, setOffline] = useState(false);
  const [loading, setLoading] = useState(true);
  const [errorKey, setErrorKey] = useState<"error" | null>(null);
  const [serviceId, setServiceId] = useState<string>("");
  const [selection, setSelection] = useState<Record<string, string>>({});
  const [claimed, setClaimed] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setErrorKey(null);
    try {
      const data = await getFeeSchedules();
      setCatalog(data);
      setOffline(Boolean((data as { offline_fallback?: boolean }).offline_fallback));
      // The fee list links here as /redflag?service=<id>.
      const requested = new URLSearchParams(window.location.search).get("service");
      const known = data.services.find((service) => service.service_id === requested);
      const initial = known ?? data.services.find((service) => service.available);
      setServiceId((current) => current || initial?.service_id || "");
    } catch {
      setErrorKey("error");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const service: FeeService | undefined = useMemo(
    () => catalog?.services.find((item) => item.service_id === serviceId),
    [catalog, serviceId]
  );

  useEffect(() => {
    if (service) setSelection(resolveSelection(service, {}));
  }, [service]);

  const parameters = useMemo(
    () => (service ? visibleParameters(service, selection) : []),
    [service, selection]
  );

  const calculation = useMemo(
    () => (service && service.available ? calculateFee(service, selection) : null),
    [service, selection]
  );

  const comparison = useMemo(() => {
    if (!calculation?.ok) return null;
    const amount = parseAmount(claimed);
    if (amount === null) return null;
    return compareWithClaimed(calculation.total, amount);
  }, [calculation, claimed]);

  const money = (amount: number) =>
    new Intl.NumberFormat(currentLang === "bn" ? "bn-BD" : "en-US", {
      style: "currency",
      currency: "BDT",
      maximumFractionDigits: 0,
    }).format(amount);

  const updateParameter = (parameterId: string, value: string) => {
    if (!service) return;
    const next = { ...selection, [parameterId]: value };
    setSelection(resolveSelection(service, next));
  };

  const isEn = currentLang === "en";

  return (
    <main className="page">
        <header className="page-head">
          <h1>{t("fees.title")}</h1>
          <p>{t("fees.intro")}</p>
          <p className="!text-sm">{t("fees.privacy")}</p>
        </header>

        {loading && (
          <p role="status" className="rounded-xl border border-slate-200 bg-white p-4 text-slate-700">
            {t("fees.loading")}
          </p>
        )}
        {errorKey && (
          <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4">
            <p className="text-sm text-red-800">{t("fees.error")}</p>
            <button
              type="button"
              onClick={() => void load()}
              className="btn-primary mt-3 text-xs"
            >
              {t("common.retry")}
            </button>
          </div>
        )}

        {!loading && !errorKey && catalog && (
          <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,26rem)] lg:gap-8">
            <div className="min-w-0 space-y-6">
            <fieldset>
              <legend className="text-lg font-bold text-slate-900">{t("fees.service")}</legend>
              <p className="mb-3 text-sm text-slate-600">{t("fees.serviceHint")}</p>
              <div className="grid gap-2 sm:grid-cols-2">
                {catalog.services.map((item) => (
                  <label
                    key={item.service_id}
                    className={`flex cursor-pointer items-center gap-3 rounded-xl border-2 bg-white p-3 transition-colors duration-150 ${
                      serviceId === item.service_id
                        ? "border-brand-700 !bg-emerald-50"
                        : "border-slate-200 hover:border-emerald-300"
                    }`}
                  >
                    <input
                      type="radio"
                      name="fee-service"
                      value={item.service_id}
                      checked={serviceId === item.service_id}
                      onChange={() => setServiceId(item.service_id)}
                      className="h-5 w-5 shrink-0"
                    />
                    <ServiceTile serviceId={item.service_id} />
                    <span>
                      <span className="block font-semibold text-slate-900">
                        {currentLang === "bn" ? item.label_bn : item.label_en}
                      </span>
                      <span className="block text-sm text-slate-600">
                        {currentLang === "bn" ? item.authority_bn : item.authority_en}
                      </span>
                      {!item.available && (
                        <span className="mt-1 block text-sm font-medium text-amber-800">
                          {t("fees.unavailable")}
                        </span>
                      )}
                    </span>
                  </label>
                ))}
              </div>
            </fieldset>

            {service && !service.available && (
              <section className="rounded-2xl border border-amber-300 bg-amber-50 p-5 text-sm text-amber-900">
                <h2 className="font-bold">{t("fees.unavailable")}</h2>
                <p className="mt-1">
                  {currentLang === "bn"
                    ? service.unavailable_reason_bn || t("fees.unavailableDefault")
                    : service.unavailable_reason_en || t("fees.unavailableDefault")}
                </p>
                <a
                  href={service.source_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="mt-3 inline-block font-medium underline"
                >
                  {t("fees.officialLink")}
                </a>
              </section>
            )}

            {service && service.available && (
              <section className="rounded-2xl border border-slate-200 bg-white p-5">
                <div className="grid gap-4 sm:grid-cols-2">
                  {parameters.map((parameter) => (
                    <label key={parameter.id} className="block text-sm font-semibold text-slate-800">
                      {currentLang === "bn" ? parameter.label_bn : parameter.label_en}
                      {parameter.type === "select" ? (
                        <select
                          value={selection[parameter.id] ?? ""}
                          onChange={(event) => updateParameter(parameter.id, event.target.value)}
                          className="mt-2 min-h-11 w-full rounded-lg border border-slate-300 bg-white px-3 font-normal"
                        >
                          {(parameter.options ?? []).map((option) => (
                            <option key={option.value} value={option.value}>
                              {currentLang === "bn" ? option.label_bn : option.label_en}
                            </option>
                          ))}
                        </select>
                      ) : (
                        <NumberField
                          min={parameter.min ?? 0}
                          max={parameter.max ?? 100}
                          value={selection[parameter.id] ? Number(selection[parameter.id]) : null}
                          onValue={(value) => updateParameter(parameter.id, value === null ? "" : String(value))}
                          className="mt-2 min-h-11 w-full rounded-lg border border-slate-300 px-3 font-normal"
                        />
                      )}
                      {parameter.hint_bn && (
                        <span className="mt-1 block text-xs font-normal text-slate-600">
                          {currentLang === "bn" ? parameter.hint_bn : parameter.hint_en}
                        </span>
                      )}
                    </label>
                  ))}
                  <label className="block text-sm font-semibold text-slate-800" htmlFor="claimed-amount">
                    {t("fees.claimed")}
                    <input
                      id="claimed-amount"
                      type="text"
                      inputMode="decimal"
                      autoComplete="off"
                      maxLength={16}
                      value={claimed}
                      onChange={(event) => setClaimed(event.target.value)}
                      className="mt-2 min-h-11 w-full rounded-lg border border-slate-300 px-3 font-normal"
                    />
                    <span className="mt-1 block text-xs font-normal text-slate-600">{t("fees.claimedHint")}</span>
                    {claimed.trim() && parseAmount(claimed) === null ? (
                      <span role="alert" className="mt-1 block text-xs font-medium text-red-700">{t("common.wholeNumber")}</span>
                    ) : null}
                  </label>
                </div>
              </section>
            )}

            </div>

            <div className="min-w-0 space-y-4 lg:sticky lg:top-24">
            {offline && (
              <p role="status" className="rounded-lg bg-amber-50 p-3 text-sm text-amber-900">
                {t("fees.offline")}
              </p>
            )}

            {calculation && !calculation.ok && (
              <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-800">
                {t("fees.notPublished")}
              </p>
            )}

            {calculation?.ok && (
              <section
                aria-live="polite"
                className="card-modern p-5 sm:p-6"
              >
                <h2 className="text-lg font-bold text-slate-900">{t("fees.breakdown")}</h2>
                <dl className="mt-4 space-y-3 tabular-nums">
                  {calculation.components.map((component) => (
                    <div key={component.id} className="flex justify-between gap-4">
                      <dt className="text-slate-700">
                        {currentLang === "bn" ? component.label_bn : component.label_en}
                      </dt>
                      <dd className="font-medium text-slate-900">{money(component.amount)}</dd>
                    </div>
                  ))}
                  <div className="flex justify-between gap-4 border-t pt-3 text-lg font-bold">
                    <dt className="text-slate-900">{t("fees.officialTotal")}</dt>
                    <dd className="text-2xl font-bold text-brand-700">{money(calculation.total)}</dd>
                  </div>
                </dl>

                {comparison && (
                  <div className={`mt-5 rounded-xl border p-4.5 ${
                    comparison.status === "higher"
                      ? "border-red-200 bg-red-50/80 text-red-900"
                      : comparison.status === "equal"
                      ? "border-emerald-200 bg-emerald-50 text-emerald-950"
                      : "border-slate-200 bg-slate-50 text-slate-800"
                  }`}>
                    <p className="flex items-start gap-2 text-base font-bold">
                      {comparison.status === "higher" && <AlertTriangle size={19} className="mt-0.5 shrink-0" aria-hidden="true" />}
                      {comparison.status === "equal" && <CheckCircle2 size={19} className="mt-0.5 shrink-0" aria-hidden="true" />}
                      {comparison.status === "higher"
                        ? t("fees.higher")
                        : comparison.status === "equal"
                          ? t("fees.equal")
                          : t("fees.lower")}
                    </p>
                    <dl className="mt-3 space-y-2 text-sm tabular-nums">
                      <div className="flex justify-between gap-4">
                        <dt className="text-slate-600">{t("fees.claimed")}</dt>
                        <dd className="font-semibold">{money(comparison.claimed)}</dd>
                      </div>
                      <div className="flex justify-between gap-4">
                        <dt className="text-slate-600">{t("fees.officialTotal")}</dt>
                        <dd className="font-semibold">{money(comparison.official)}</dd>
                      </div>
                      <div className="flex justify-between gap-4 pt-1 border-t border-slate-200/50">
                        <dt className="text-slate-600">{t("fees.difference")}</dt>
                        <dd className={`font-bold ${comparison.status === "higher" ? "text-red-700" : "text-emerald-800"}`}>
                          {money(Math.abs(comparison.difference))} ({new Intl.NumberFormat(currentLang === "bn" ? "bn-BD" : "en-US", { maximumFractionDigits: 2 }).format(Math.abs(comparison.differencePct))}%)
                        </dd>
                      </div>
                    </dl>
                  </div>
                )}

                <div className="mt-5 border-t border-slate-200 pt-4 text-sm text-slate-700">
                  <p className="font-semibold text-slate-900">{t("fees.assumptions")}</p>
                  <p className="mt-1">
                    {currentLang === "bn"
                      ? calculation.service?.scope_note_bn || t("fees.assumptionsDefault")
                      : calculation.service?.scope_note_en || t("fees.assumptionsDefault")}
                  </p>
                  {calculation.rule?.notes_bn && (
                    <p className="mt-1">
                      {currentLang === "bn" ? calculation.rule.notes_bn : calculation.rule.notes_en}
                    </p>
                  )}
                  <p className="mt-2">{t("fees.noThirdParty")}</p>
                </div>

                <p className="mt-4 text-sm text-slate-600">
                  {t("fees.source")}:{" "}
                  <a href={calculation.service?.source_url} target="_blank" rel="noopener noreferrer" className="underline [overflow-wrap:anywhere]">
                    {calculation.service?.source_url}
                  </a>{" "}
                  · {t("fees.verified")}: {calculation.service?.last_verified}
                </p>
              </section>
            )}

            </div>
          </div>
        )}
        <p className="mt-8 max-w-prose text-sm text-slate-600">
          {currentLang === "bn"
            ? "ShebaShathi BD একটি স্বাধীন নাগরিক সহায়তা টুল, সরকারি ওয়েবসাইট নয়। চূড়ান্ত অঙ্ক সরকারি পোর্টালে যাচাই করুন।"
            : "ShebaShathi BD is an independent citizen-help tool, not a government website. Confirm the final amount on the official portal."}
        </p>
    </main>
  );
}
