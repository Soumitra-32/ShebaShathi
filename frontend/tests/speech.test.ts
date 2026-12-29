// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  LocalSpeechRecorder,
  MAX_RECORDING_MS,
  SpeechError,
  isRepeatedLoop,
  isSilent,
  isSpeechModelInstalled,
  isSpeechSupported,
  transcribeLocally,
} from "../lib/local/speech";

class FakeMediaRecorder {
  static isTypeSupported = () => true;
  state: "inactive" | "recording" = "inactive";
  mimeType = "audio/webm";
  ondataavailable: ((event: { data: Blob }) => void) | null = null;
  onstop: (() => void) | null = null;
  constructor(public stream: unknown) {}
  start() {
    this.state = "recording";
  }
  stop() {
    this.state = "inactive";
    this.onstop?.();
  }
}

function setMediaDevices(getUserMedia: (() => Promise<MediaStream>) | undefined) {
  Object.defineProperty(navigator, "mediaDevices", {
    configurable: true,
    value: getUserMedia ? { getUserMedia } : undefined,
  });
}

afterEach(() => {
  vi.restoreAllMocks();
  setMediaDevices(undefined);
  delete window.MediaRecorder;
});

describe("local speech support checks", () => {
  it("reports unsupported when the browser has no recorder", () => {
    setMediaDevices(async () => ({}) as MediaStream);
    expect(isSpeechSupported()).toBe(false);
  });

  it("reports supported when media capture and WebAssembly exist", () => {
    setMediaDevices(async () => ({}) as MediaStream);
    // @ts-expect-error test double
    window.MediaRecorder = FakeMediaRecorder;
    expect(isSpeechSupported()).toBe(true);
  });

  it("checks the model config without using a remote host", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response("{}", { status: 200 }));
    await expect(isSpeechModelInstalled()).resolves.toBe(true);
    expect(fetchMock).toHaveBeenCalledWith(
      "/models/onnx-community/whisper-base/config.json",
      expect.objectContaining({ method: "HEAD" })
    );
  });

  it("reports a missing model without throwing", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response("", { status: 404 }));
    await expect(isSpeechModelInstalled()).resolves.toBe(false);
  });
});

describe("LocalSpeechRecorder", () => {
  it("maps a denied microphone to permission_denied", async () => {
    setMediaDevices(async () => {
      throw new DOMException("Permission denied", "NotAllowedError");
    });
    // @ts-expect-error test double
    window.MediaRecorder = FakeMediaRecorder;
    const recorder = new LocalSpeechRecorder();
    await expect(recorder.start()).rejects.toMatchObject({
      name: "SpeechError",
      code: "permission_denied",
    } satisfies Partial<SpeechError>);
  });

  it("stops the microphone tracks when cancelled", async () => {
    const stop = vi.fn();
    setMediaDevices(async () => ({ getTracks: () => [{ stop }] }) as unknown as MediaStream);
    // @ts-expect-error test double
    window.MediaRecorder = FakeMediaRecorder;
    const recorder = new LocalSpeechRecorder();
    await recorder.start();
    recorder.cancel();
    expect(stop).toHaveBeenCalled();
  });

  it("caps a recording at the maximum length and reports the remaining time", async () => {
    vi.useFakeTimers();
    try {
      const stop = vi.fn();
      setMediaDevices(async () => ({ getTracks: () => [{ stop }] }) as unknown as MediaStream);
      // @ts-expect-error test double
      window.MediaRecorder = FakeMediaRecorder;
      const recorder = new LocalSpeechRecorder();
      const onLimitReached = vi.fn();
      await recorder.start({ onLimitReached });

      expect(recorder.remainingMs()).toBe(MAX_RECORDING_MS);
      await vi.advanceTimersByTimeAsync(MAX_RECORDING_MS);

      expect(onLimitReached).toHaveBeenCalledTimes(1);
      expect(recorder.remainingMs()).toBe(0);
      expect(stop).toHaveBeenCalled();
    } finally {
      vi.useRealTimers();
    }
  });
});

describe("transcribeLocally", () => {
  it("rejects empty audio before loading the model", async () => {
    await expect(transcribeLocally(new Float32Array(0))).rejects.toMatchObject({
      name: "SpeechError",
      code: "no_speech",
    } satisfies Partial<SpeechError>);
  });
});

describe("silence and invented text", () => {
  const tone = (level: number, seconds = 1, from = 0) => {
    const samples = new Float32Array(16000 * seconds);
    for (let index = from; index < samples.length; index += 1) samples[index] = level * Math.sin(index / 6);
    return samples;
  };

  it("treats digital silence and faint hiss as no speech", async () => {
    expect(isSilent(new Float32Array(32000))).toBe(true);
    expect(isSilent(tone(0.001))).toBe(true);
    await expect(transcribeLocally(new Float32Array(32000))).rejects.toMatchObject({ code: "no_speech" });
  });

  it("keeps quiet speech, even a short word at the end", () => {
    expect(isSilent(tone(0.01))).toBe(false);
    expect(isSilent(tone(0.05, 3, 16000 * 3 - 2000))).toBe(false);
  });

  it("recognises a looping phrase", () => {
    expect(isRepeatedLoop("Shabu, ".repeat(20))).toBe(true);
    expect(isRepeatedLoop("ধন্যবাদ আপনাকে। ".repeat(8))).toBe(true);
  });

  it("keeps ordinary sentences and natural repetition", () => {
    expect(isRepeatedLoop("না না না, আমি টাকা দিইনি, তারা বারবার টাকা চেয়েছে।")).toBe(false);
    expect(isRepeatedLoop("They asked for money again and again and again at the counter.")).toBe(false);
    expect(isRepeatedLoop("")).toBe(false);
  });
});
