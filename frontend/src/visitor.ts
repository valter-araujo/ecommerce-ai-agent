// Who this browser is to the agent's long-term memory. Each phone keeps facts of its own, so two
// visitors who pick the same customer never see each other's preferences; the id survives reloads.
const STORAGE_KEY = "copilot.visitor";
const VISITOR_ID = /^[A-Za-z0-9-]{8,64}$/; // the same rule as the API

type KeyValueStore = Pick<Storage, "getItem" | "setItem">;

export function visitorId(storage: KeyValueStore = localStorage, newId: () => string = randomId): string {
  const saved = storage.getItem(STORAGE_KEY);
  if (saved && VISITOR_ID.test(saved)) return saved;
  const created = newId();
  storage.setItem(STORAGE_KEY, created);
  return created;
}

function randomId(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
}
