// Mira, the store's assistant: a speech bubble with a face, 2px stroke, in the action color only.
export type MiraState = "idle" | "thinking" | "sourced";

const BUBBLE =
  "M6 3.5h12a3.5 3.5 0 0 1 3.5 3.5v7a3.5 3.5 0 0 1-3.5 3.5h-8l-4.5 3.5v-3.5A3.5 3.5 0 0 1 2.5 14V7A3.5 3.5 0 0 1 6 3.5z";

export function Mira({ size = 32, state = "idle", onAction = false }: { size?: number; state?: MiraState; onAction?: boolean }) {
  const classes = ["mira", `mira-${state}`, onAction ? "mira-on-action" : ""].filter(Boolean).join(" ");
  return (
    <span className={classes} style={{ width: size, height: size }} aria-hidden="true">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round">
        <path d={BUBBLE} />
        {state === "thinking" ? (
          <>
            <circle className="mira-dot" cx="8" cy="10.5" r="1.3" fill="currentColor" stroke="none" />
            <circle className="mira-dot" cx="12" cy="10.5" r="1.3" fill="currentColor" stroke="none" />
            <circle className="mira-dot" cx="16" cy="10.5" r="1.3" fill="currentColor" stroke="none" />
          </>
        ) : (
          <>
            <circle className="mira-eye" cx="9" cy="9.5" r="1.4" fill="currentColor" stroke="none" />
            <circle className="mira-eye" cx="15" cy="9.5" r="1.4" fill="currentColor" stroke="none" />
            <path d="M9 13q3 2.2 6 0" />
          </>
        )}
      </svg>
    </span>
  );
}
