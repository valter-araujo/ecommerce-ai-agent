// The pieces of voice input inside the message box (DIF-08): the notice above it, the microphone
// button and the recording bar. State lives in useVoiceInput (voice.ts).
import type { Messages } from "../i18n";
import { MAX_SECONDS, type VoiceInput, WARN_AT_SECONDS } from "../voice";

const LEVEL_BARS = [0.15, 0.35, 0.6, 0.35, 0.15]; // relative height of each bar at full volume

function MicIcon({ crossed = false, size = 22 }: { crossed?: boolean; size?: number }) {
  return (
    <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
      <rect x="9" y="3" width="6" height="11" rx="3" />
      <path d="M5 11a7 7 0 0 0 14 0" />
      <path d="M12 18v3" />
      {crossed && <path d="M3 3l18 18" />}
    </svg>
  );
}

function clock(seconds: number): string {
  return `0:${String(seconds).padStart(2, "0")}`;
}

/** One line above the box. Plain notices are a status (read once); problems are an alert. */
export function VoiceNotice({ t, voice }: { t: Messages; voice: VoiceInput }) {
  const alerts: Partial<Record<VoiceInput["status"], string>> = { failed: t.voiceFailed, blocked: t.voiceBlocked };
  const alert = alerts[voice.status];
  if (alert) {
    return (
      <p className="voice-notice voice-alert" role="alert">
        {alert}
      </p>
    );
  }
  return (
    <p className="voice-notice" role="status">
      {noticeText(t, voice)}
    </p>
  );
}

function noticeText(t: Messages, voice: VoiceInput) {
  switch (voice.status) {
    case "recording":
      if (voice.silent) return <b className="voice-warn">{t.voiceSilent}</b>;
      return (
        <>
          <b>{t.voiceListening}</b> {t.voiceSpeakIn(MAX_SECONDS)}
          {voice.seconds >= WARN_AT_SECONDS && <b className="voice-warn"> · {t.voiceSecondsLeft(MAX_SECONDS - WARN_AT_SECONDS)}</b>}
        </>
      );
    case "transcribing":
      return t.voiceTranscribing;
    case "ready":
      return (
        <>
          <MicIcon size={16} /> {t.voiceReady}
        </>
      );
    case "empty":
      return t.voiceEmpty;
    case "limit":
      return t.voiceLimit;
    default:
      return null;
  }
}

export function MicButton({ t, voice, disabled }: { t: Messages; voice: VoiceInput; disabled: boolean }) {
  const unavailable = voice.status === "blocked" || voice.status === "limit";
  const label = voice.status === "blocked" ? t.voiceBlockedLabel : voice.status === "limit" ? t.voiceLimit : t.voiceStart;
  return (
    <button type="button" className="mic" aria-label={label} title={label} disabled={disabled || unavailable || voice.busy} onClick={() => void voice.start()}>
      <MicIcon crossed={unavailable} />
    </button>
  );
}

/** Replaces the text box while recording: discard · time and level · stop (where the microphone was). */
export function RecordingBar({ t, voice }: { t: Messages; voice: VoiceInput }) {
  return (
    <>
      <button type="button" className="ghost" aria-label={t.voiceCancel} onClick={voice.cancel}>
        <svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
          <path d="M6 6l12 12M18 6L6 18" />
        </svg>
      </button>
      <div className="recording" aria-hidden="true">
        <span className="rec-dot" />
        <span className="rec-time">
          {clock(voice.seconds)} <span>/ {clock(MAX_SECONDS)}</span>
        </span>
        <span className="rec-level">
          {LEVEL_BARS.map((height, index) => (
            <i key={index} style={{ height: `${Math.max(3, Math.round(height * Math.min(1, voice.level * 3) * 40))}px` }} />
          ))}
        </span>
      </div>
      <button type="button" aria-label={t.voiceStop} onClick={voice.stop}>
        <svg aria-hidden="true" width="18" height="18" viewBox="0 0 18 18">
          <rect x="2" y="2" width="14" height="14" rx="3" fill="currentColor" />
        </svg>
      </button>
    </>
  );
}
