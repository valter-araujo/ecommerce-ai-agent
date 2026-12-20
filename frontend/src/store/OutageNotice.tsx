import type { Outage } from "../outage";
import type { StoreText } from "./storeText";

/** In place of the shelves when a part is out: which part, what it means, and that the page retries on its own.
 * Its title is the results heading above it (Store.tsx), so the page keeps one h2. */
export function OutageNotice({ s, outage }: { s: StoreText; outage: Outage }) {
  const text = s.outage;
  return (
    <section className="outage" role="alert">
      <p className="outage-part">
        <span className="outage-dot" aria-hidden="true" />
        {text.down}: <strong>{text.part[outage]}</strong>
      </p>
      <p>{text.body[outage]}</p>
      <p className="outage-retry">{text.retry}</p>
    </section>
  );
}
