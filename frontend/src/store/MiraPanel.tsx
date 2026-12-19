// Mira's side panel in the store: the same agent and conversation as the phone chat, with her face.
// Her greeting stays first in the conversation, as in a real chat.
import { Chat } from "../components/Chat";
import type { Conversation } from "../conversation";
import type { Messages } from "../i18n";
import { Icon } from "./Icon";
import { Mira } from "./Mira";
import type { StoreText } from "./storeText";

interface PanelProps {
  t: Messages;
  s: StoreText;
  conversation: Conversation;
  suggestions: { label: string; text: string }[];
  shopperName: string;
  onClose: () => void;
}

export function MiraPanel({ t, s, conversation, suggestions, shopperName, onClose }: PanelProps) {
  const greeting = <div className="bubble agent">{s.miraGreeting(shopperName)}</div>;
  return (
    <>
      <div className="mira-scrim" aria-hidden="true" onClick={onClose} />
      <aside className="mira-panel" aria-label={s.miraTitle}>
        <header className="mira-head">
          <Mira size={34} state={conversation.busy ? "thinking" : "idle"} />
          <div>
            <b>{s.miraTitle}</b> <span className="muted">· {s.miraRole}</span>
            <div className="muted small">{s.miraSees}</div>
          </div>
          <button type="button" className="square ghost-x" aria-label={s.close} onClick={onClose}>
            <Icon name="x" />
          </button>
        </header>
        <Chat
          t={t}
          conversation={conversation}
          placeholder={t.customerPlaceholder}
          suggestions={suggestions}
          head={greeting}
          showPath
        />
      </aside>
    </>
  );
}
