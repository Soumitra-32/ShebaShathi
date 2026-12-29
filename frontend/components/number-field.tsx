"use client";

import { useEffect, useRef, useState, type InputHTMLAttributes } from "react";
import { useTranslation } from "react-i18next";
import { useLanguage } from "../lib/language";
import { parseWholeNumber } from "../lib/numbers";

type Props = Omit<InputHTMLAttributes<HTMLInputElement>, "value" | "onChange" | "min" | "max" | "type"> & {
  value: number | null;
  min?: number | null;
  max?: number | null;
  /** Says why a number below ``min`` is not accepted. */
  minNote?: string | null;
  onValue: (value: number | null) => void;
};

/**
 * Whole-number field that accepts Bangla and English digits. A browser number
 * field silently drops Bangla digits.
 */
export default function NumberField({ value, min, max, minNote, onValue, ...rest }: Props) {
  const { t } = useTranslation("translation");
  const { lang } = useLanguage();
  const ref = useRef<HTMLInputElement>(null);
  const [text, setText] = useState(value === null ? "" : String(value));

  // Follow a value set from outside, but keep what the visitor is typing.
  useEffect(() => {
    setText((current) => (parseWholeNumber(current) === value ? current : value === null ? "" : String(value)));
  }, [value]);

  const digits = (number: number) => number.toLocaleString(lang === "bn" ? "bn-BD" : "en-US", { useGrouping: false });
  const problem = (raw: string): string => {
    if (!raw.trim()) return "";
    const parsed = parseWholeNumber(raw);
    if (parsed === null) return t("common.wholeNumber");
    if (typeof min === "number" && parsed < min) return minNote || t("common.numberMin", { value: digits(min) });
    if (typeof max === "number" && parsed > max) return t("common.numberMax", { value: digits(max) });
    return "";
  };
  const message = problem(text);

  useEffect(() => {
    ref.current?.setCustomValidity(message);
  }, [message]);

  return (
    <>
      <input
        {...rest}
        ref={ref}
        type="text"
        inputMode="numeric"
        autoComplete="off"
        maxLength={12}
        value={text}
        aria-invalid={message ? true : rest["aria-invalid"]}
        onChange={(event) => {
          const raw = event.target.value;
          setText(raw);
          onValue(parseWholeNumber(raw));
        }}
      />
      {message ? <span role="alert" className="mt-1 block text-xs font-medium text-red-700">{message}</span> : null}
    </>
  );
}
