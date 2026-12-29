import { afterEach, describe, expect, it } from "vitest";
import i18n from "../lib/i18n";

afterEach(() => i18n.changeLanguage("bn"));

describe("i18n setup", () => {
  it("is ready at once in Bangla, so the first render never shows a key", () => {
    expect(i18n.isInitialized).toBe(true);
    expect(i18n.resolvedLanguage).toBe("bn");
    expect(i18n.t("common.retry")).toMatch(/[\u0980-\u09ff]/);
  });

  it("switches to English and back", async () => {
    await i18n.changeLanguage("en");
    expect(i18n.t("common.retry")).toMatch(/^[\x20-\x7e]+$/);
    await i18n.changeLanguage("bn");
    expect(i18n.t("common.retry")).toMatch(/[\u0980-\u09ff]/);
  });

  it("fills in values without escaping them; React does that", () => {
    expect(i18n.t("common.numberMin", { lng: "en", value: "1/2 & 3" })).toBe("Enter 1/2 & 3 or more.");
    expect(i18n.t("common.numberMin", { lng: "bn", value: "১৮" })).toContain("১৮");
  });

  it("falls back to Bangla for a string that has no English text yet", () => {
    i18n.addResource("bn", "translation", "test.only_bn", "শুধু বাংলা");
    expect(i18n.t("test.only_bn", { lng: "en" })).toBe("শুধু বাংলা");
  });
});
