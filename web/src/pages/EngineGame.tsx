import { useCallback, useEffect, useRef, useState } from "react";
import HomeButton from "../components/HomeButton";
import { ApiError, api, type GameRef } from "../api";
import Citations from "../components/Citations";
import { Walkthrough } from "../components/HowToPlay";
import { SourceBadge } from "../components/OpponentFeed";
import { TipPopup, useTips } from "../components/Tips";
import type { EngineGameView, EventSource, Explanation } from "../types";

/** The game in progress for one game data entry, so each entry resumes separately. */
const gameKey = (gameDataId: string) => `engine.game.${gameDataId}`;
/** Set once a student has seen an engine's instructions, so they open by themselves only the first time. */
const howtoKey = (engineId: string) => `engine.howto-seen.${engineId}`;

function stored(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

function store(key: string, value: string) {
  try {
    localStorage.setItem(key, value);
  } catch {
    /* storage unavailable; the game still works */
  }
}

/**
 * A game on a generated engine. The engine's own UI runs in an iframe sandboxed without
 * same-origin access: it gets the game's view by postMessage and asks this page to act
 * (web/engine-host/bridge.ts). Without a built UI, a generic view offers the legal moves.
 * In an instructor's preview, a level menu starts a new game at any level of the pack (when it has
 * levels), to show each kind of question without playing through the ones before.
 * Either way, this page shows the rival's explanations with their textbook citations, in a side
 * panel that starts collapsed (so the game fills the page) and counts the new ones on its button.
 */
export default function EngineGame({ gameDataId, game, preview = false }: { gameDataId: string; game: GameRef; preview?: boolean }) {
  const [view, setView] = useState<EngineGameView | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [help, setHelp] = useState(false);
  // The rival's explanations start collapsed, so the game gets the whole width; the button
  // counts the ones that arrived since the student last looked.
  const [feedOpen, setFeedOpen] = useState(false);
  const [seenSeq, setSeenSeq] = useState(0);
  const frame = useRef<HTMLIFrameElement>(null);
  const viewRef = useRef<EngineGameView | null>(null);
  viewRef.current = view;

  const post = useCallback((message: unknown) => frame.current?.contentWindow?.postMessage(message, "*"), []);

  const run = useCallback(
    async (work: () => Promise<EngineGameView>) => {
      setBusy(true);
      setError(null);
      post({ type: "status", busy: true, error: null });
      try {
        const next = await work();
        setView(next);
        store(gameKey(gameDataId), next.id);
        post({ type: "view", view: next });
        post({ type: "status", busy: false, error: null });
      } catch (e) {
        const message = e instanceof ApiError || e instanceof Error ? e.message : String(e);
        setError(message);
        post({ type: "status", busy: false, error: message });
      } finally {
        setBusy(false);
      }
    },
    [gameDataId, post],
  );

  useEffect(() => {
    setView(null);
    const saved = stored(gameKey(gameDataId));
    const fresh = () => api.newEngineGame(gameDataId, undefined, undefined, game);
    // Resume a saved game only if it plays the version this page plays (not an older version, or a draft on a student's page).
    const same = (g: EngineGameView) => g.game_data?.id === gameDataId && g.game_data?.version === game.version;
    run(() => (saved ? api.getEngineGame(saved).then((g) => (same(g) ? g : fresh()), fresh) : fresh()));
  }, [gameDataId, game, run]);

  const tips = useTips({ scope: view?.engine_info.id ?? gameDataId, tips: view?.tips, events: view?.events, gameId: view?.id, paused: help, preview });
  const onMove = tips.onMove;

  const act = useCallback(
    (action: Record<string, unknown>) => {
      const current = viewRef.current;
      onMove(action.type);
      if (current) run(() => api.actEngine(current.id, action));
    },
    [run, onMove],
  );

  // A student's first game on an engine opens its instructions.
  const engineId = view?.engine_info.id;
  const hasSteps = Boolean(view?.how_to_play?.length);
  useEffect(() => {
    if (engineId && hasSteps && !stored(howtoKey(engineId))) setHelp(true);
  }, [engineId, hasSteps]);

  const closeHelp = useCallback(() => {
    setHelp(false);
    if (engineId) store(howtoKey(engineId), "1");
  }, [engineId]);

  useEffect(() => {
    function onMessage(event: MessageEvent) {
      if (!frame.current || event.source !== frame.current.contentWindow) return;
      const msg = event.data as { type: string; action?: Record<string, unknown>; request?: number; id?: string };
      const current = viewRef.current;
      if (msg.type === "ready" && current) post({ type: "view", view: current });
      else if (msg.type === "act" && msg.action) act(msg.action);
      else if (msg.type === "passage" && current && msg.id) {
        api
          .passage(current.id, msg.id)
          .then((passage) => post({ type: "passage", request: msg.request, passage }))
          .catch((e) => post({ type: "passage", request: msg.request, error: String(e?.message ?? e) }));
      }
    }
    window.addEventListener("message", onMessage);
    return () => window.removeEventListener("message", onMessage);
  }, [act, post]);

  // While the panel is open, every explanation counts as seen. A game that is resumed or started
  // anew counts the explanations it already has as seen, so only ones from this visit are "new".
  const latestSeq = view?.events.reduce((top, e) => (e.kind === "explanation" && e.seq > top ? e.seq : top), 0) ?? 0;
  const loadedGame = useRef<string | null>(null);
  useEffect(() => {
    if (!view) return;
    if (feedOpen || loadedGame.current !== view.id) setSeenSeq(latestSeq);
    loadedGame.current = view.id;
  }, [view, feedOpen, latestSeq]);

  if (!view) {
    return (
      <main className="loading">
        {!error && <div className="spinner" />}
        <p>{error ?? "Starting the game…"}</p>
        <HomeButton />
      </main>
    );
  }

  const explanations = view.events
    .filter((e) => e.kind === "explanation")
    .map((e) => ({ seq: e.seq, round: e.round, source: e.source as EventSource | undefined, explanation: e.data as unknown as Explanation }))
    .reverse();
  const unseen = feedOpen ? 0 : explanations.filter((e) => e.seq > seenSeq).length;
  const over =view.events.find((e) => e.kind === "game_over")?.data as { winner?: string } | undefined;

  return (
    <main className="page engine-game">
      {preview && <p className="preview-banner">Preview of a draft game. Students can't see it until it's approved.</p>}
      {/* A slim header: the game's own screen (its HUD) shows the scores and the round, so the
          page gives the screen as much room as it can. Only the generic view shows them here. */}
      <header className="page-head engine-head">
        <div>
          <h1>{view.game_data.title}</h1>
          <p className="muted">
            {view.engine_info.name} · Biology 2e §{view.section.number} · {view.section.title}
          </p>
        </div>
        <div className="engine-score">
          {!view.engine_info.ui && (
            <>
              <span>
                Round {Math.min(view.round, view.rounds)} of {view.rounds}
              </span>
              <strong>
                You {view.scores.student} · Rival {view.scores.opponent}
              </strong>
            </>
          )}
          <div className="engine-buttons">
            <button
              className={`ghost small feed-toggle${unseen > 0 ? " has-new" : ""}`}
              aria-expanded={feedOpen}
              aria-controls="rival-explanations"
              onClick={() => setFeedOpen((open) => !open)}
            >
              💬 {feedOpen ? "Hide explanations" : "Rival's explanations"}
              {unseen > 0 && (
                <span className="feed-badge" aria-label={`${unseen} new`}>
                  {unseen} new
                </span>
              )}
            </button>
            {preview && (view.pack_levels?.length ?? 0) > 1 && (
              <label className="level-jump" title="Instructors only: start a new game at this level">
                <span>Start at</span>
                <select
                  value={view.start_level ?? view.pack_levels![0].id}
                  disabled={busy}
                  onChange={(e) => run(() => api.newEngineGame(gameDataId, undefined, e.target.value, game))}
                >
                  {view.pack_levels!.map((level, i) => (
                    <option key={level.id} value={level.id}>
                      Level {i + 1}: {level.title}
                    </option>
                  ))}
                </select>
              </label>
            )}
            {view.how_to_play?.length > 0 && (
              <button className="ghost small" onClick={() => setHelp(true)}>
                ❓ How to play
              </button>
            )}
            <HomeButton />
            <button className="ghost small" disabled={busy} onClick={() => run(() => api.newEngineGame(gameDataId, undefined, undefined, game))}>
              ↻ New game
            </button>
          </div>
        </div>
      </header>

      {error && (
        <p className="error banner" role="alert">
          {error}
          <button className="small ghost" onClick={() => setError(null)}>
            Dismiss
          </button>
        </p>
      )}
      {view.over && (
        <p className="banner engine-over">
          🏁 Game over: {over?.winner === "student" ? "you win!" : over?.winner === "opponent" ? "the rival wins." : "it's a tie."}
        </p>
      )}

      <div className={`engine-layout${feedOpen ? " feed-open" : ""}`}>
        <section className="panel engine-stage">
          {view.engine_info.ui ? (
            <iframe
              ref={frame}
              className="engine-frame"
              title={`${view.engine_info.name} game`}
              src={view.engine_info.ui}
              sandbox="allow-scripts"
              referrerPolicy="no-referrer"
            />
          ) : (
            <GenericEngineView view={view} busy={busy} act={act} />
          )}
        </section>

        <section className="panel feed" id="rival-explanations" hidden={!feedOpen}>
          <div className="panel-head">
            <h2>Rival's explanations</h2>
            <span className="muted">Newest first</span>
            <button className="ghost small" aria-label="Hide the rival's explanations" onClick={() => setFeedOpen(false)}>
              ✕
            </button>
          </div>
          {explanations.length === 0 ? (
            <p className="muted">After each answer, the rival explains it and quotes the textbook.</p>
          ) : (
            <ol className="feed-list">
              {explanations.map(({ seq, round, source, explanation }) => (
                <li key={seq} className="feed-row ai">
                  <div className="bubble ai">
                    <div className="bubble-head">
                      <span className="bubble-tag">Round {round}</span>
                      <SourceBadge source={source} />
                    </div>
                    <p>{explanation.text}</p>
                    <Citations gameId={view.id} ids={explanation.citations} section={view.section.number} />
                  </div>
                </li>
              ))}
            </ol>
          )}
        </section>
      </div>

      <footer>{view.license.attribution}</footer>
      {help && view.how_to_play?.length > 0 && <Walkthrough steps={view.how_to_play} onClose={closeHelp} />}
      <TipPopup text={tips.current} onClose={tips.dismiss} onTurnOff={tips.turnOff} />
    </main>
  );
}

/** Used when an engine has no built UI: the legal moves as buttons, and the engine's state. */
function GenericEngineView({ view, busy, act }: { view: EngineGameView; busy: boolean; act: (a: Record<string, unknown>) => void }) {
  return (
    <div className="generic-engine">
      <p className="muted">This engine has no custom screen, so its moves are listed directly.</p>
      {!view.over && (
        <div className="generic-moves">
          {view.student_moves.map((move, i) => (
            <button key={i} className="small" disabled={busy} onClick={() => act(move)}>
              {describe(move)}
            </button>
          ))}
        </div>
      )}
      <details open>
        <summary>Game state</summary>
        <pre>{JSON.stringify(view.state, null, 2)}</pre>
      </details>
    </div>
  );
}

function describe(move: Record<string, unknown>): string {
  const { type, ...rest } = move;
  const details = Object.entries(rest)
    .filter(([k]) => k !== "reasoning")
    .map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v) : String(v)}`)
    .join(", ");
  return details ? `${String(type)} (${details})` : String(type);
}
