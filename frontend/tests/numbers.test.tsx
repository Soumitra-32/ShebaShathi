// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import "../lib/i18n";
import NumberField from "../components/number-field";
import { LanguageProvider } from "../lib/language";
import { parseAmount, parseWholeNumber } from "../lib/numbers";

afterEach(cleanup);

describe("numbers", () => {
  it.each([["৫৭৫০", 5750], ["5,750", 5750], ["৳ ৫,৭৫০", 5750], ["৫৭৫০ টাকা", 5750], ["5750.50", 5750.5], ["0", 0]])(
    "reads %s", (text, value) => expect(parseAmount(text)).toBe(value));

  it.each(["", "abc", "-5", "1e5", "12a", "5.5.5", "1234567890"])("rejects %s", (text) => {
    expect(parseAmount(text)).toBeNull();
  });

  it("allows whole numbers only where a count is asked", () => expect(parseWholeNumber("2.5")).toBeNull());
});

describe("NumberField", () => {
  const show = (onValue = vi.fn()) => {
    render(<LanguageProvider><NumberField aria-label="age" min={0} max={120} value={null} onValue={onValue} /></LanguageProvider>);
    return { onValue, input: screen.getByLabelText("age") as HTMLInputElement };
  };

  it("accepts Bangla digits", () => {
    const { onValue, input } = show();
    fireEvent.change(input, { target: { value: "২৫" } });
    expect(onValue).toHaveBeenLastCalledWith(25);
  });

  it("gives the reason for a minimum when the service has one", () => {
    render(<LanguageProvider><NumberField aria-label="age" min={16} minNote="Turned 16" value={null} onValue={vi.fn()} /></LanguageProvider>);
    const input = screen.getByLabelText("age") as HTMLInputElement;
    fireEvent.change(input, { target: { value: "১৫" } });
    expect(screen.getByRole("alert").textContent).toBe("Turned 16");
    fireEvent.change(input, { target: { value: "১৬" } });
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("explains a number outside the range or text that is not a number", () => {
    const { onValue, input } = show();
    fireEvent.change(input, { target: { value: "১৫০" } });
    expect(screen.getByRole("alert").textContent).toMatch(/১২০|120/);
    expect(input.validity.valid).toBe(false);
    fireEvent.change(input, { target: { value: "abc" } });
    expect(onValue).toHaveBeenLastCalledWith(null);
    expect(input.validity.valid).toBe(false);
  });
});
