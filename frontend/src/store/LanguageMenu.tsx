// The store's language, in the header next to "Deliver to": a globe with the code that opens the three
// languages, each in its own words. Picking one changes the whole screen and Mira's answers.
import { useEffect, useRef, useState } from "react";
import { LOCALE_LABEL, LOCALE_NAME, LOCALES } from "../i18n";
import type { Preferences } from "../preferences";
import { Icon } from "./Icon";
import type { StoreText } from "./storeText";

export function LanguageMenu({ s, prefs }: { s: StoreText; prefs: Preferences }) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const outside = (event: MouseEvent) => box.current?.contains(event.target as Node) || setOpen(false);
    const escape = (event: KeyboardEvent) => event.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("mousedown", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);

  return (
    <div className="language-menu" ref={box}>
      <button
        type="button"
        className="language-button"
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={s.languageLabel(LOCALE_NAME[prefs.locale])}
        onClick={() => setOpen(!open)}
      >
        <Icon name="globe" size={18} />
        <b>{LOCALE_LABEL[prefs.locale]}</b>
        <Icon name="chevron-down" size={14} />
      </button>
      {open && (
        <ul className="language-list" role="listbox" aria-label={s.languageTitle}>
          {LOCALES.map((locale) => (
            <li key={locale} role="option" aria-selected={locale === prefs.locale}>
              <button
                type="button"
                lang={locale}
                className={locale === prefs.locale ? "on" : ""}
                onClick={() => {
                  prefs.setLocale(locale);
                  setOpen(false);
                }}
              >
                {LOCALE_NAME[locale]}
                {locale === prefs.locale && <Icon name="check" size={16} />}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
