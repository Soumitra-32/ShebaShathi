// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const getServiceChecklist = vi.fn();
const service = {
  service_id: "death_registration", service_name_bn: "মৃত্যু নিবন্ধন", service_name_en: "Death registration",
  last_verified: "2026-10-17", review_status: "fresh", source_check_status: "not_checked", last_checked: null,
  tasks: [
    {
      id: "new_registration", label_bn: "নতুন", label_en: "New", documents: [], steps_bn: ["ধাপ"], steps_en: ["Step"],
      questions: [{ field: "related_to_deceased", type: "boolean", required: true, label_bn: "আমি আত্মীয়", label_en: "I am a relative" }],
    },
    { id: "reprint", label_bn: "পুনঃমুদ্রণ", label_en: "Reprint", documents: [], steps_bn: [], steps_en: [], questions: [] },
  ],
};

vi.mock("next/navigation", () => ({
  useParams: () => ({ serviceId: "death_registration" }),
  useSearchParams: () => new URLSearchParams("task=new_registration"),
}));
vi.mock("../lib/api", async (original) => ({
  ...(await original<typeof import("../lib/api")>()),
  getService: async () => service,
  getServiceChecklist: (...args: unknown[]) => getServiceChecklist(...args),
}));

import "../lib/i18n";
import { LanguageProvider } from "../lib/language";
import ServiceGuidePage from "../app/services/[serviceId]/guide/page";
import bn from "../locales/bn.json";

const text = bn.service_guide;

beforeEach(() => {
  getServiceChecklist.mockReset().mockResolvedValue({
    documents: [], steps: ["ধাপ"], warnings: [], official_links: [], fallback_used: false,
    source_url: "https://bdris.gov.bd/", last_verified: "2026-10-17",
  });
});
afterEach(cleanup);

describe("required yes/no questions in the guide", () => {
  it("accepts an explicit 'no' as an answer", async () => {
    render(<LanguageProvider><ServiceGuidePage /></LanguageProvider>);
    fireEvent.click(await screen.findByRole("radio", { name: text.no }));
    fireEvent.click(screen.getByRole("button", { name: text.create }));
    await waitFor(() => expect(getServiceChecklist).toHaveBeenCalledTimes(1));
    expect(getServiceChecklist.mock.calls[0].slice(0, 3)).toEqual([
      "death_registration", "new_registration", { related_to_deceased: false },
    ]);
  });

  it("still asks for an answer when neither option was chosen", async () => {
    render(<LanguageProvider><ServiceGuidePage /></LanguageProvider>);
    await screen.findByRole("radio", { name: text.no });
    fireEvent.click(screen.getByRole("button", { name: text.create }));
    expect(screen.getByRole("alert").textContent).toBe(text.answerFirst);
    expect(getServiceChecklist).not.toHaveBeenCalled();
  });

  it("clears earlier answers when another task is chosen", async () => {
    render(<LanguageProvider><ServiceGuidePage /></LanguageProvider>);
    const task = await screen.findByLabelText(text.taskLabel);
    fireEvent.click(screen.getByRole("radio", { name: text.no }));
    fireEvent.change(task, { target: { value: "reprint" } });
    fireEvent.change(task, { target: { value: "new_registration" } });
    fireEvent.click(await screen.findByRole("button", { name: text.create }));
    expect((await screen.findByRole("alert")).textContent).toBe(text.answerFirst);
    expect(getServiceChecklist).not.toHaveBeenCalled();
  });

  it("keeps the selected task in the address", async () => {
    render(<LanguageProvider><ServiceGuidePage /></LanguageProvider>);
    fireEvent.change(await screen.findByLabelText(text.taskLabel), { target: { value: "reprint" } });
    expect(window.location.search).toBe("?task=reprint");
  });
});
