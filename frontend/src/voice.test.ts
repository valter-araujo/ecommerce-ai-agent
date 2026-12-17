import { describe, expect, it } from "vitest";
import { ApiError } from "./api";
import { MESSAGES } from "./i18n";
import { appendTranscript, failureStatus, pickMimeType } from "./voice";

describe("voice input", () => {
  it("records webm/opus where the browser can, else mp4 (iPhone)", () => {
    expect(pickMimeType(() => true)).toBe("audio/webm;codecs=opus");
    expect(pickMimeType((type) => type === "audio/mp4")).toBe("audio/mp4");
    expect(pickMimeType(() => false)).toBe("");
  });

  it("puts spoken text after what was typed, never over it", () => {
    expect(appendTranscript("", " Where is my order? ")).toBe("Where is my order?");
    expect(appendTranscript("Hi.", "Where is my order?")).toBe("Hi. Where is my order?");
    expect(appendTranscript("Hi.", "  ")).toBe("Hi.");
  });

  it("tells a used-up limit, a blocked microphone and other failures apart", () => {
    expect(failureStatus(new ApiError(429, "limit"))).toBe("limit");
    expect(failureStatus(new DOMException("denied", "NotAllowedError"))).toBe("blocked");
    expect(failureStatus(new DOMException("none", "NotFoundError"))).toBe("blocked");
    expect(failureStatus(new ApiError(502, "openai"))).toBe("failed");
    expect(failureStatus(new TypeError("network"))).toBe("failed");
  });

  it("asks to speak in the language of the screen", () => {
    expect(MESSAGES["pt-BR"].voiceSpeakIn(30)).toContain("português");
    expect(MESSAGES.en.voiceSpeakIn(30)).toContain("English");
    expect(MESSAGES.es.voiceSpeakIn(30)).toContain("español");
  });
});
