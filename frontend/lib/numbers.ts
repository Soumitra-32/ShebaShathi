import { toAsciiDigits } from "./local/compare";

/** Read "৫,৭৫০", "5750" or "৳ 5750"; `null` when the text is not an amount. */
export function parseAmount(value: string): number | null {
  const text = toAsciiDigits(value.normalize("NFC")).replace(/[,\s৳]|টাকা|taka|tk\.?|bdt/gi, "");
  return /^\d{1,9}(?:\.\d{1,2})?$/.test(text) ? Number(text) : null;
}

/** A whole number typed in Bangla or English digits, or `null`. */
export function parseWholeNumber(value: string): number | null {
  const amount = parseAmount(value);
  return amount !== null && Number.isInteger(amount) ? amount : null;
}
