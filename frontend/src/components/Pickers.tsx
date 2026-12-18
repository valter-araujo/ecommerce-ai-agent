// Language and theme. Header buttons (welcome, projector) of one size, each tap moves to the next
// choice; the phone's display sheet keeps the language as a row of three.
import { LOCALE_LABEL, LOCALE_NAME, LOCALES, type Locale, type Messages } from "../i18n";
import type { Preferences } from "../preferences";
import type { ThemeChoice } from "../theme";
import { Segmented } from "./Segmented";

const THEME_ORDER: ThemeChoice[] = ["system", "light", "dark"];

function next<T>(list: readonly T[], current: T): T {
  return list[(list.indexOf(current) + 1) % list.length];
}

/** "Dark", or "System (dark)" so the visitor sees which theme is in effect. */
export function themeLabel(t: Messages, prefs: Preferences): string {
  return prefs.themeChoice === "system" ? t.systemNow(t[prefs.theme].toLowerCase()) : t[prefs.themeChoice];
}

interface ButtonProps {
  t: Messages;
  prefs: Preferences;
  /** Shows the setting's name ("Theme") before its value, as in the display sheet. */
  named?: boolean;
  /** Room for the long value: "System (dark)" instead of "System" (projector, sheet). */
  wide?: boolean;
}

export function LanguageButton({ t, prefs, named = false }: ButtonProps) {
  const upcoming: Locale = next(LOCALES, prefs.locale);
  return (
    <button
      type="button"
      className="setting"
      aria-label={t.switchTo(t.language, LOCALE_NAME[prefs.locale], LOCALE_NAME[upcoming])}
      onClick={() => prefs.setLocale(upcoming)}
    >
      <span className="setting-face">
        <GlobeIcon />
        {named && <span className="setting-name">{t.language}</span>}
        <span className="setting-value">{LOCALE_LABEL[prefs.locale]}</span>
      </span>
    </button>
  );
}

export function ThemeButton({ t, prefs, named = false, wide = named }: ButtonProps) {
  const upcoming = next(THEME_ORDER, prefs.themeChoice);
  return (
    <button
      type="button"
      className="setting"
      aria-label={t.switchTo(t.theme, themeLabel(t, prefs), t[upcoming])}
      onClick={() => prefs.setThemeChoice(upcoming)}
    >
      <span className="setting-face">
        <ThemeIcon choice={prefs.themeChoice} />
        {named && <span className="setting-name">{t.theme}</span>}
        {/* The phone header has no room for "System (dark)"; the aria-label still says it. */}
        <span className="setting-value">{wide ? themeLabel(t, prefs) : t[prefs.themeChoice]}</span>
      </span>
    </button>
  );
}

export function LanguagePicker({ prefs }: { prefs: Preferences }) {
  return (
    <Segmented
      options={LOCALES.map((value) => ({ value, label: LOCALE_LABEL[value] }))}
      value={prefs.locale}
      onChange={prefs.setLocale}
    />
  );
}

const ICON = { width: 16, height: 16, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: 2 } as const;

function GlobeIcon() {
  return (
    <svg aria-hidden="true" {...ICON} strokeLinecap="round" strokeLinejoin="round">
      <circle cx="12" cy="12" r="9" />
      <path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18" />
    </svg>
  );
}

export function ThemeIcon({ choice }: { choice: ThemeChoice }) {
  if (choice === "light") {
    return (
      <svg aria-hidden="true" {...ICON} strokeLinecap="round">
        <circle cx="12" cy="12" r="4" />
        <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
      </svg>
    );
  }
  if (choice === "dark") {
    return (
      <svg aria-hidden="true" {...ICON} strokeLinecap="round" strokeLinejoin="round">
        <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" />
      </svg>
    );
  }
  return (
    <svg aria-hidden="true" {...ICON} strokeLinecap="round" strokeLinejoin="round">
      <rect x="3" y="4" width="18" height="12" rx="2" />
      <path d="M8 20h8M12 16v4" />
    </svg>
  );
}
