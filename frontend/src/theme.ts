// Every color, font, size and space of the screen. Colors come from brand/tokens.json
// (the project's single palette); nothing in a component hard-codes a value.
import brand from "../../brand/tokens.json";

export type ThemeName = "dark" | "light";
export type ThemeChoice = ThemeName | "system";
export type ColorName = keyof typeof brand.color.dark;

export const fonts = brand.font;

// Font sizes and spaces in px, shared by phone and projector (the projector scales them).
export const size = { xs: 12, sm: 14, md: 16, lg: 18, xl: 20, xxl: 28 } as const;
export const space = { xs: 4, sm: 8, md: 12, lg: 16, xl: 24, xxl: 32 } as const;
export const radius = { sm: 6, md: 12, lg: 16, pill: 22 } as const;
export const touch = 44; // minimum touch target

export function resolveTheme(choice: ThemeChoice, systemDark: boolean): ThemeName {
  return choice === "system" ? (systemDark ? "dark" : "light") : choice;
}

/** Writes the palette of one theme as CSS variables (--bg, --surface, ...) on the root element. */
export function applyTheme(theme: ThemeName, root: HTMLElement = document.documentElement): void {
  const colors = brand.color[theme];
  for (const [name, value] of Object.entries(colors)) root.style.setProperty(`--${name}`, value);
  root.style.setProperty("--font-heading", fonts.heading);
  root.style.setProperty("--font-body", fonts.body);
  root.style.setProperty("--font-mono", fonts.mono);
  for (const [name, value] of Object.entries(size)) root.style.setProperty(`--size-${name}`, `${value}px`);
  for (const [name, value] of Object.entries(space)) root.style.setProperty(`--space-${name}`, `${value}px`);
  for (const [name, value] of Object.entries(radius)) root.style.setProperty(`--radius-${name}`, `${value}px`);
  root.style.setProperty("--touch", `${touch}px`);
  root.style.colorScheme = theme;
  root.dataset.theme = theme; // lets CSS soften what was drawn for the dark screen
}
