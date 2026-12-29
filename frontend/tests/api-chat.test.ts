import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, askCopilotChat, type ChatTurn } from "../lib/api";

afterEach(() => vi.unstubAllGlobals());

describe("askCopilotChat", () => {
  it("never sends a history turn longer than the backend accepts", async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({ answer: "ok" }) });
    vi.stubGlobal("fetch", fetchMock);
    // The published driving-licence document list is a real 1,240-character answer.
    const history: ChatTurn[] = Array.from({ length: 10 }, (_, index) => ({
      role: index % 2 ? "assistant" : "user", content: "ক".repeat(1240),
    }));
    await askCopilotChat("ফি কত?", history, "bn", "driving_licence");
    const body = JSON.parse(fetchMock.mock.calls[0][1].body) as { history: ChatTurn[] };
    expect(body.history).toHaveLength(8);
    expect(body.history.every((turn) => turn.content.length === 1000)).toBe(true);
    expect(history[0].content).toHaveLength(1240);
  });

  it("sends the last service only when there is one", async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({ answer: "ok" }) });
    vi.stubGlobal("fetch", fetchMock);
    await askCopilotChat("জরুরি", [], "bn", undefined, "epassport");
    await askCopilotChat("জরুরি", [], "bn");
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toMatchObject({ service_id: null, last_service_id: "epassport" });
    expect(JSON.parse(fetchMock.mock.calls[1][1].body)).not.toHaveProperty("last_service_id");
  });

  it("reports an unreachable server with a machine-readable code", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    const failure = await askCopilotChat("ফি কত?", []).catch((reason: unknown) => reason);
    expect(failure).toBeInstanceOf(ApiError);
    expect(failure).toMatchObject({ code: "NETWORK", status: 0 });
  });
});
