// /insights in support-agent mode: the store and agent dashboards of Atlas Charts inside the MyOnlineRetail frame.
import ChartsEmbedSDK from "@mongodb-js/charts-embed-dom";
import { useEffect, useRef, useState } from "react";
import brand from "../../../brand/tokens.json";
import { LanguageButton } from "../components/Pickers";
import { Logo } from "../components/Logo";
import type { Messages } from "../i18n";
import { atlasUrl, type Board, BOARDS, brtClock, CHARTS_BASE_URL, DASHBOARD_IDS, isStale, REFRESH_MS } from "../insights";
import type { Preferences } from "../preferences";

const CLOCK_TICK_MS = 15_000;

export function Insights({ t, prefs }: { t: Messages; prefs: Preferences }) {
  const [board, setBoard] = useState<Board>("store");
  const [lastRefresh, setLastRefresh] = useState<number | null>(null);
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), CLOCK_TICK_MS);
    return () => clearInterval(timer);
  }, []);
  const stale = isStale(lastRefresh, now);
  const names: Record<Board, string> = { store: t.boardStore, agent: t.boardAgent };

  return (
    <main className="insights">
      <header className="bar wide">
        <div className="brand row">
          <Logo theme={prefs.theme} height={30} />
          <h1>{t.insightsTitle}</h1>
          <div className="tabs" role="tablist" aria-label={t.insightsTitle}>
            {BOARDS.map((name) => (
              <button key={name} type="button" role="tab" aria-selected={board === name} onClick={() => setBoard(name)}>
                {names[name]}
              </button>
            ))}
          </div>
        </div>
        <span className={stale ? "status-chip stale" : "status-chip"} role="status">
          <span className="dot" aria-hidden="true" />
          {stale ? t.insightsStale : t.insightsUpdated(brtClock(lastRefresh ?? now))}
        </span>
        <LanguageButton t={t} prefs={prefs} />
        <a className="outline-link" href={atlasUrl(board)} target="_blank" rel="noreferrer">
          {t.openInAtlas} ↗
        </a>
      </header>
      <p className="board-summary">{board === "store" ? t.storeSummary : t.agentSummary}</p>
      {BOARDS.map((name) => (
        <EmbeddedBoard
          key={`${name}-${prefs.theme}`} // a theme switch builds the embed again, background included
          board={name}
          hidden={board !== name}
          theme={prefs.theme}
          more={name === "store" ? t.storeMore : t.agentMore}
          onRefresh={() => board === name && setLastRefresh(Date.now())}
        />
      ))}
      <footer className="insights-footer">
        <span>{t.insightsSource}</span>
        <span className="mono">retail_demo · M10 · {t.readOnly}</span>
        <span className="end">{t.glossaryNote}</span>
      </footer>
    </main>
  );
}

const sdk = new ChartsEmbedSDK({ baseUrl: CHARTS_BASE_URL });

/** One dashboard, rendered once and kept: switching tabs shows it at once. Refreshed every minute while visible. */
function EmbeddedBoard({ board, hidden, theme, more, onRefresh }: {
  board: Board;
  hidden: boolean;
  theme: "dark" | "light";
  more: string;
  onRefresh: () => void;
}) {
  const container = useRef<HTMLDivElement>(null);
  const [dashboard] = useState(() =>
    sdk.createDashboard({
      dashboardId: DASHBOARD_IDS[board],
      theme,
      background: brand.color[theme].surface, // not transparent: a dark page paints a plain iframe white
      chartsBackground: brand.color[theme].surface,
      showAttribution: false,
      autoRefresh: false, // refreshed below, so the status chip knows when it happened
      maxDataAge: REFRESH_MS / 1000,
      widthMode: "scale",
      heightMode: "fixed",
    }),
  );
  const report = useRef(onRefresh);
  report.current = onRefresh;

  useEffect(() => {
    if (container.current) dashboard.render(container.current).then(() => report.current()).catch(() => undefined);
  }, [dashboard]);
  useEffect(() => {
    if (hidden) return;
    const refresh = () => dashboard.refresh().then(() => report.current()).catch(() => undefined);
    void refresh(); // the tab just came into view: show this minute's data, not the data from when it was hidden
    const timer = setInterval(refresh, REFRESH_MS);
    return () => clearInterval(timer);
  }, [dashboard, hidden]);

  return (
    <section className="board-frame" hidden={hidden} aria-label={board}>
      <div ref={container} className="board-embed" />
      <span className="board-more" aria-hidden="true">↓ {more}</span>
    </section>
  );
}
