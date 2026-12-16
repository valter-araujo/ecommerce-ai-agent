// Keeps a scrolling list at its newest item, unless the reader scrolled up on purpose.
import { type RefObject, useEffect, useRef } from "react";

const NEAR_BOTTOM_PX = 80;

/** True when the list shows (almost) its last item. */
export function isNearBottom(list: Pick<HTMLElement, "scrollHeight" | "scrollTop" | "clientHeight">): boolean {
  return list.scrollHeight - list.scrollTop - list.clientHeight <= NEAR_BOTTOM_PX;
}

/**
 * Scrolls `list` to the end whenever `size` grows. A new question from the reader always scrolls
 * (`force`), because they just asked it; an answer scrolls only if they were already at the end.
 */
export function useStickToBottom(list: RefObject<HTMLElement | null>, size: number, force: boolean): void {
  const following = useRef(true);

  useEffect(() => {
    const element = list.current;
    if (!element) return;
    const onScroll = () => {
      following.current = isNearBottom(element);
    };
    element.addEventListener("scroll", onScroll, { passive: true });
    return () => element.removeEventListener("scroll", onScroll);
  }, [list]);

  useEffect(() => {
    const element = list.current;
    if (!element || !(force || following.current)) return;
    element.scrollTo({ top: element.scrollHeight, behavior: "smooth" });
    following.current = true;
  }, [list, size, force]);
}
