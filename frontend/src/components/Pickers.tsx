// Language and theme choices, shown inline (welcome, projector) or inside the display sheet (phone chat).
import { LOCALE_LABEL, LOCALES, type Messages } from "../i18n";
import type { Preferences } from "../preferences";
import type { ThemeChoice } from "../theme";
import { Segmented } from "./Segmented";

const THEMES: ThemeChoice[] = ["dark", "light", "system"];

export function LanguagePicker({ prefs }: { prefs: Preferences }) {
  return (
    <Segmented
      options={LOCALES.map((value) => ({ value, label: LOCALE_LABEL[value] }))}
      value={prefs.locale}
      onChange={prefs.setLocale}
    />
  );
}

export function ThemePicker({ t, prefs }: { t: Messages; prefs: Preferences }) {
  return (
    <Segmented options={THEMES.map((value) => ({ value, label: t[value] }))} value={prefs.themeChoice} onChange={prefs.setThemeChoice} />
  );
}
