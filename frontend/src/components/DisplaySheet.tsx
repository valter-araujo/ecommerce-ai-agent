// Bottom sheet with the two display choices on the phone chat: language and theme.
import type { Messages } from "../i18n";
import type { Preferences } from "../preferences";
import { LanguagePicker, ThemeButton } from "./Pickers";

export function DisplaySheet({ t, prefs, onClose }: { t: Messages; prefs: Preferences; onClose: () => void }) {
  return (
    <div role="dialog" aria-modal="true" aria-label={t.display} className="sheet">
      <div className="sheet-head">
        <h2>{t.display}</h2>
        <button type="button" className="link-button" onClick={onClose}>
          {t.done}
        </button>
      </div>
      <fieldset>
        <legend>{t.language}</legend>
        <LanguagePicker prefs={prefs} />
      </fieldset>
      <div className="sheet-theme">
        <ThemeButton t={t} prefs={prefs} named />
      </div>
    </div>
  );
}
