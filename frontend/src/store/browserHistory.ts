// The store's screens in the browser history: the phone's back and forward (buttons or swipe) move between
// product, category, search, account and cart instead of leaving the site. The address stays as it is, so the
// direct link, ?demo=1 and the access code keep working.
import { useEffect, useRef } from "react";

const KEY = "storeView";
const SCROLL = "storeScroll";

interface StoreView {
  typed: string;
  cartOpen: boolean;
}

export type HistoryStep = "push" | "replace" | "back" | "none";

const sameExcept = <V extends StoreView>(a: V, b: V, key: keyof StoreView) =>
  JSON.stringify({ ...a, [key]: null }) === JSON.stringify({ ...b, [key]: null });

/**
 * What a new screen does to the history: a new entry; a rewrite of the current one (still typing the same
 * search: one entry per search, not per pause); a step back (closing the cart the last entry opened, so back
 * does not open it again); or nothing (the screen the history already shows).
 */
export function historyStep<V extends StoreView>(shown: V | undefined, next: V): HistoryStep {
  if (shown === undefined) return "replace";
  if (JSON.stringify(shown) === JSON.stringify(next)) return "none";
  if (shown.cartOpen && !next.cartOpen && sameExcept(shown, next, "cartOpen")) return "back";
  const stillTyping = shown.typed !== "" && next.typed !== "" && sameExcept(shown, next, "typed");
  return stillTyping ? "replace" : "push";
}

function entry(): Record<string, unknown> {
  return (history.state as Record<string, unknown> | null) ?? {};
}

/** Keeps where the page was scrolled on the current entry; call it before a new screen scrolls to the top. */
export function rememberScroll() {
  history.replaceState({ ...entry(), [SCROLL]: window.scrollY }, "");
}

/**
 * Keeps `view` in the browser history and calls `restore` with the view and its scroll when the shopper goes
 * back or forward.
 */
export function useBrowserHistory<V extends StoreView>(view: V, restore: (view: V, scrollY: number) => void) {
  const restoreRef = useRef(restore);
  const started = useRef(false);

  useEffect(() => {
    restoreRef.current = restore;
  });

  useEffect(() => {
    const shown = entry()[KEY] as V | undefined;
    const step = started.current ? historyStep(shown, view) : "replace"; // a reload starts over on this entry
    started.current = true;
    if (step === "none") return;
    if (step === "back") history.back();
    else if (step === "push") history.pushState({ [KEY]: view }, "");
    else history.replaceState({ ...entry(), [KEY]: view }, "");
  }, [view]);

  useEffect(() => {
    history.scrollRestoration = "manual"; // the store puts the scroll back itself, once the list is there
    const onPop = (event: PopStateEvent) => {
      const state = (event.state as Record<string, unknown> | null) ?? {};
      const view = state[KEY] as V | undefined;
      if (view) restoreRef.current(view, (state[SCROLL] as number | undefined) ?? 0);
    };
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);
}
