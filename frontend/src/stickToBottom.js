// Keeps a scrolling list at its newest item, unless the reader scrolled up on purpose.
import { useEffect, useRef } from "react";
const NEAR_BOTTOM_PX = 80;
const SCROLL_SETTLE_MS = 500; // fallback where the browser has no scrollend event
/** True when the list shows (almost) its last item. */
export function isNearBottom(list) {
    return list.scrollHeight - list.scrollTop - list.clientHeight <= NEAR_BOTTOM_PX;
}
/**
 * Scrolls `list` to the end whenever `size` grows. A new question from the reader always scrolls
 * (`force`), because they just asked it; an answer scrolls only if they were already at the end.
 */
export function useStickToBottom(list, size, force) {
    const following = useRef(true);
    // While our own smooth scroll runs, its scroll events must not count as the reader leaving the end.
    const scrolling = useRef(false);
    useEffect(() => {
        const element = list.current;
        if (!element)
            return;
        const onScroll = () => {
            if (!scrolling.current)
                following.current = isNearBottom(element);
        };
        const onScrollEnd = () => {
            scrolling.current = false;
        };
        element.addEventListener("scroll", onScroll, { passive: true });
        element.addEventListener("scrollend", onScrollEnd);
        return () => {
            element.removeEventListener("scroll", onScroll);
            element.removeEventListener("scrollend", onScrollEnd);
        };
    }, [list]);
    useEffect(() => {
        const element = list.current;
        if (!element || !(force || following.current))
            return;
        const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;
        scrolling.current = true;
        following.current = true;
        element.scrollTo({ top: element.scrollHeight, behavior: reduceMotion ? "auto" : "smooth" });
        const settle = setTimeout(() => {
            scrolling.current = false;
        }, SCROLL_SETTLE_MS);
        return () => clearTimeout(settle);
    }, [list, size, force]);
}
