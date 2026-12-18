// Voice input (DIF-08): record a short question in the browser, get back text the person edits and sends.
// The audio goes to the API (POST /api/voice), which asks OpenAI for the text; nothing is saved.
import { useEffect, useRef, useState } from "react";
import { ApiError } from "./api";

export const MAX_SECONDS = 30; // the recording stops by itself here (the API refuses more than ~2 MB)
export const WARN_AT_SECONDS = 25; // "5 s left" from here on
const SILENCE_SECONDS = 3; // no sound for this long: "we can't hear you"
const SILENCE_LEVEL = 0.02; // peak amplitude (0..1) under which the microphone counts as silent
const TICK_MS = 200;
/** After the text arrives, Send ignores taps this long: a double tap on Stop must not send unread text. */
export const SEND_GUARD_MS = 600;

// Chrome, Firefox and Android record webm/opus; Safari and the iPhone record mp4. The API takes both.
const MIME_TYPES = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4"];

export type VoiceStatus =
  | "idle"
  | "recording"
  | "transcribing"
  | "ready" // text is in the box, waiting for the person to check and send
  | "empty" // nothing was heard
  | "failed" // network or OpenAI
  | "blocked" // microphone permission denied or no microphone
  | "limit"; // recordings of this session used up

export type Transcribe = (audio: Blob) => Promise<{ text: string }>;

/** The first recording format this browser supports; "" lets the browser choose. */
export function pickMimeType(isSupported: (type: string) => boolean): string {
  return MIME_TYPES.find((type) => isSupported(type)) ?? "";
}

/** Spoken text goes after what was already typed, never over it. */
export function appendTranscript(draft: string, spoken: string): string {
  const before = draft.trim();
  const text = spoken.trim();
  return before && text ? `${before} ${text}` : before || text;
}

export function failureStatus(error: unknown): VoiceStatus {
  if (error instanceof ApiError && error.status === 429) return "limit";
  if (error instanceof DOMException && ["NotAllowedError", "SecurityError", "NotFoundError"].includes(error.name)) {
    return "blocked";
  }
  return "failed";
}

/** getUserMedia needs HTTPS (or localhost) and a browser with MediaRecorder. */
export function voiceSupported(): boolean {
  return typeof window !== "undefined" && window.isSecureContext && "MediaRecorder" in window && !!navigator.mediaDevices?.getUserMedia;
}

/**
 * "We can't hear you" only when the level meter really runs. Chrome can leave an AudioContext made after
 * the permission prompt suspended: the meter then reads flat while the recorder hears every word.
 */
export function hearsNothing(meterRunning: boolean, quietMs: number): boolean {
  return meterRunning && quietMs > SILENCE_SECONDS * 1000;
}

/** Peak amplitude of the microphone right now, 0..1. */
function peakLevel(analyser: AnalyserNode, samples: Uint8Array<ArrayBuffer>): number {
  analyser.getByteTimeDomainData(samples);
  let peak = 0;
  for (const sample of samples) peak = Math.max(peak, Math.abs(sample - 128) / 128);
  return peak;
}

interface Take {
  recorder: MediaRecorder;
  stream: MediaStream;
  audioContext: AudioContext;
  timer: number;
  discard: boolean;
}

export function useVoiceInput(transcribe: Transcribe | null, onText: (text: string) => void) {
  const [status, setStatus] = useState<VoiceStatus>("idle");
  const [seconds, setSeconds] = useState(0);
  const [level, setLevel] = useState(0);
  const [silent, setSilent] = useState(false);
  const readyAt = useRef(0);
  const take = useRef<Take | null>(null);

  function release(current: Take) {
    window.clearInterval(current.timer);
    current.stream.getTracks().forEach((track) => track.stop());
    void current.audioContext.close();
    take.current = null;
  }

  async function finish(audio: Blob) {
    if (!transcribe) return;
    setStatus("transcribing");
    try {
      const { text } = await transcribe(audio);
      if (!text.trim()) {
        setStatus("empty");
        return;
      }
      onText(text);
      readyAt.current = Date.now();
      setStatus("ready");
    } catch (error) {
      setStatus(failureStatus(error));
    }
  }

  async function start() {
    if (!transcribe || take.current) return;
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (error) {
      setStatus(failureStatus(error));
      return;
    }
    const mimeType = pickMimeType((type) => MediaRecorder.isTypeSupported(type));
    const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
    const audioContext = new AudioContext();
    const analyser = audioContext.createAnalyser();
    audioContext.createMediaStreamSource(stream).connect(analyser);
    void audioContext.resume().catch(() => undefined); // started outside the tap: may begin suspended
    const samples = new Uint8Array(analyser.fftSize);
    const chunks: Blob[] = [];
    const startedAt = performance.now();
    let lastSoundAt = startedAt;

    const current: Take = { recorder, stream, audioContext, timer: 0, discard: false };
    recorder.ondataavailable = (event) => event.data.size > 0 && chunks.push(event.data);
    recorder.onstop = () => {
      release(current);
      if (current.discard) return;
      void finish(new Blob(chunks, { type: recorder.mimeType || mimeType }));
    };
    // The clock starts once permission is given (the iPhone's prompt covers the screen until then).
    current.timer = window.setInterval(() => {
      const now = performance.now();
      const meterRunning = audioContext.state === "running";
      const peak = meterRunning ? peakLevel(analyser, samples) : 0;
      if (peak > SILENCE_LEVEL || !meterRunning) lastSoundAt = now;
      setLevel(peak);
      setSilent(hearsNothing(meterRunning, now - lastSoundAt));
      const elapsed = (now - startedAt) / 1000;
      setSeconds(Math.min(Math.floor(elapsed), MAX_SECONDS));
      if (elapsed >= MAX_SECONDS) stop();
    }, TICK_MS);
    take.current = current;
    setSeconds(0);
    setSilent(false);
    setStatus("recording");
    recorder.start();
  }

  /** Stop and transcribe what was recorded. */
  function stop() {
    const current = take.current;
    if (current && current.recorder.state !== "inactive") current.recorder.stop();
  }

  /** Stop and throw the recording away. */
  function cancel() {
    const current = take.current;
    if (current) {
      current.discard = true;
      stop();
    }
    setStatus("idle");
  }

  /** Back to idle once the text was sent or the notice is no longer true. */
  function clear() {
    if (!take.current) setStatus("idle");
  }

  // Locking the phone or switching tabs cuts the microphone on the iPhone: keep what was said so far.
  useEffect(() => {
    const onHide = () => document.hidden && stop();
    document.addEventListener("visibilitychange", onHide);
    return () => {
      document.removeEventListener("visibilitychange", onHide);
      if (take.current) {
        take.current.discard = true;
        stop();
      }
    };
  }, []);

  const busy = status === "recording" || status === "transcribing";
  /** Send waits while recording or transcribing, and for SEND_GUARD_MS after the text arrives. */
  function allowsSend(): boolean {
    return !busy && Date.now() - readyAt.current >= SEND_GUARD_MS;
  }
  return { status, seconds, level, silent, busy, allowsSend, start, stop, cancel, clear };
}
export type VoiceInput = ReturnType<typeof useVoiceInput>;
