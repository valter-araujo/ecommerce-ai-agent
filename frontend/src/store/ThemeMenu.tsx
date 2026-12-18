// The store's theme, in the header next to the language: an icon (sun, moon or screen) that opens
// Dark, Light and System. On the phone the same three choices sit at the foot of the ☰ menu.
import { useRef, useState } from "react";
import { ThemeIcon } from "../components/Pickers";
import type { Messages } from "../i18n";
import type { Preferences } from "../preferences";
import type { ThemeChoice } from "../theme";
import { Icon } from "./Icon";
import { useDismiss } from "./useDismiss";

const CHOICES: ThemeChoice[] = ["dark", "light", "system"];

export function ThemeMenu({ t, prefs }: { t: Messages; prefs: Preferences }) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useDismiss(open, box, () => setOpen(false));

  return (
    <div className="language-menu theme-menu" ref={box}>
      <button
        type="button"
        className="language-button"
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={`${t.theme}: ${t[prefs.themeChoice]}`}
        onClick={() => setOpen(!open)}
      >
        <ThemeIcon choice={prefs.themeChoice} />
      </button>
      {open && (
        <ul className="language-list" role="listbox" aria-label={t.theme}>
          {CHOICES.map((choice) => (
            <li key={choice} role="option" aria-selected={choice === prefs.themeChoice}>
              <button
                type="button"
                className={choice === prefs.themeChoice ? "on" : ""}
                onClick={() => {
                  prefs.setThemeChoice(choice);
                  setOpen(false);
                }}
              >
                <span className="theme-choice">
                  <ThemeIcon choice={choice} />
                  {t[choice]}
                </span>
                {choice === prefs.themeChoice && <Icon name="check" size={16} />}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** Phone: the three choices side by side, at the foot of the ☰ menu. */
export function ThemeChoices({ t, prefs }: { t: Messages; prefs: Preferences }) {
  return (
    <div className="theme-row" role="group" aria-label={t.theme}>
      <span className="theme-row-name">{t.theme}</span>
      {CHOICES.map((choice) => (
        <button
          key={choice}
          type="button"
          className={choice === prefs.themeChoice ? "on" : ""}
          aria-pressed={choice === prefs.themeChoice}
          onClick={() => prefs.setThemeChoice(choice)}
        >
          <ThemeIcon choice={choice} />
          {t[choice]}
        </button>
      ))}
    </div>
  );
}
