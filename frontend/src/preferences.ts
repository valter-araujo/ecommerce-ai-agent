// Language and theme chosen on the screen, kept in this browser only.
import { useEffect, useState } from "react";
import { initialLocale, type Locale, LOCALES } from "./i18n";
import { applyTheme, resolveTheme, type ThemeChoice, type ThemeName } from "./theme";

const STORAGE = { locale: "copilot.locale", theme: "copilot.theme" };
const DARK_QUERY = "(prefers-color-scheme: dark)";

function stored<T extends string>(key: string, allowed: readonly T[], fallback: T): T {
  const value = localStorage.getItem(key);
  return allowed.includes(value as T) ? (value as T) : fallback;
}

export function usePreferences() {
  const [locale, setLocale] = useState<Locale>(() => stored(STORAGE.locale, LOCALES, initialLocale(navigator.languages)));
  const [themeChoice, setThemeChoice] = useState<ThemeChoice>(() =>
    stored(STORAGE.theme, ["dark", "light", "system"] as const, "system"),
  );
  const [systemDark, setSystemDark] = useState(() => matchMedia(DARK_QUERY).matches);

  useEffect(() => {
    const query = matchMedia(DARK_QUERY);
    const listener = (event: MediaQueryListEvent) => setSystemDark(event.matches);
    query.addEventListener("change", listener);
    return () => query.removeEventListener("change", listener);
  }, []);

  const theme: ThemeName = resolveTheme(themeChoice, systemDark);
  useEffect(() => applyTheme(theme), [theme]);
  useEffect(() => {
    localStorage.setItem(STORAGE.locale, locale);
    document.documentElement.lang = locale;
  }, [locale]);
  useEffect(() => localStorage.setItem(STORAGE.theme, themeChoice), [themeChoice]);

  return { locale, setLocale, themeChoice, setThemeChoice, theme };
}
export type Preferences = ReturnType<typeof usePreferences>;
