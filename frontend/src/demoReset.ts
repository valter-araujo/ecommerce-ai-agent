// The Reset demo button's words after a click: what was done, or why nothing was.
import { ApiError, type ResetResult } from "./api";
import type { Messages } from "./i18n";

const TOO_SOON = 429; // the API allows one reset per 30 s
const NOT_CONFIGURED = 503; // user demo_reset has no password on this server

export function resetNotice(t: Messages, outcome: ResetResult | unknown): string {
  if (outcome instanceof ApiError) {
    if (outcome.status === TOO_SOON) return t.resetWait;
    if (outcome.status === NOT_CONFIGURED) return t.resetOff;
    return t.errorGeneric;
  }
  if (isResetResult(outcome)) return t.resetDone(outcome.purchases_removed);
  return t.errorGeneric;
}

function isResetResult(value: unknown): value is ResetResult {
  return typeof value === "object" && value !== null && "purchases_removed" in value;
}
