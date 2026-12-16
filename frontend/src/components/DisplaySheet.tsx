// Bottom sheet with the two display choices: language and theme.
import { LOCALE_LABEL, LOCALES, type Messages } from "../i18n";
import type { Preferences } from "../preferences";
import type { ThemeChoice } from "../theme";
import { Segmented } from "./Segmented";

export function DisplaySheet({ t, prefs, onClose }: { t: Messages; prefs: Preferences; onClose: () => void }) {
  const themes: ThemeChoice[] = ["dark", "light", "system"];
  return (
    <div role="dialog" aria-label={t.display} className="sheet">
      <div className="sheet-head">
        <h2>{t.display}</h2>
        <button type="button" className="link-button" onClick={onClose}>
          {t.done}
        </button>
      </div>
      <fieldset>
        <legend>{t.language}</legend>
        <Segmented
          options={LOCALES.map((value) => ({ value, label: LOCALE_LABEL[value] }))}
          value={prefs.locale}
          onChange={prefs.setLocale}
        />
      </fieldset>
      <fieldset>
        <legend>{t.theme}</legend>
        <Segmented
          options={themes.map((value) => ({ value, label: t[value] }))}
          value={prefs.themeChoice}
          onChange={prefs.setThemeChoice}
        />
      </fieldset>
    </div>
  );
}
