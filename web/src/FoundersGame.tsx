import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, type GameRef } from "./api";
import Actions, { TradeOffer } from "./components/Actions";
import Board from "./components/Board";
import BreedLab from "./components/BreedLab";
import Colonies from "./components/Colonies";
import HabitatGuide from "./components/HabitatGuide";
import HexDetail from "./components/HexDetail";
import HowToPlay from "./components/HowToPlay";
import { TipPopup, useTips } from "./components/Tips";
import HomeButton from "./components/HomeButton";
import Hud from "./components/Hud";
import OpponentFeed from "./components/OpponentFeed";
import ResultModal from "./components/ResultModal";
import type { GameEvent, GameView, OpponentMode } from "./types";

/** The game in progress for one game data entry, so each entry resumes separately. */
const gameKey = (gameDataId: string) => `founders.game.${gameDataId}`;
const HOWTO_KEY = "founders.howto-seen.short"; // the short walkthrough: students who saw the long one see it once
const OPPONENT_KEY = "founders.opponent";

function preferredOpponent(): OpponentMode {
  return stored(OPPONENT_KEY) === "llm" ? "llm" : "scripted";
}

/** Start a game against the preferred rival, or the scripted one if the AI rival is unavailable. */
function startGame(gameDataId: string, mode: OpponentMode, game: GameRef): Promise<GameView> {
  return api
    .newGame(gameDataId, mode, undefined, game)
    .catch((e) => (mode === "scripted" ? Promise.reject(e) : api.newGame(gameDataId, "scripted", undefined, game)));
}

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

/** One Founders game, started from a library game data entry. */
export default function FoundersGame({ gameDataId, game }: { gameDataId: string; game: GameRef }) {
  const [view, setView] = useState<GameView | null>(null);
  const [selected, setSelected] = useState<string[]>([]);
  const [hex, setHex] = useState<string | null>(null);
  const [inspected, setInspected] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [results, setResults] = useState<GameEvent[] | null>(null);
  const [help, setHelp] = useState(() => !stored(HOWTO_KEY));
  const labRef = useRef<HTMLDivElement>(null);
  const tips = useTips({ scope: "founders", tips: view?.tips, events: view?.events, gameId: view?.id, paused: help || Boolean(results?.length) });

  const run = useCallback(async (work: () => Promise<GameView>) => {
    setBusy(true);
    setError(null);
    try {
      const next = await work();
      setView(next);
      store(gameKey(gameDataId), next.id);
      return next;
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      return null;
    } finally {
      setBusy(false);
    }
  }, [gameDataId]);

  useEffect(() => {
    setView(null);
    const saved = stored(gameKey(gameDataId));
    const fresh = () => startGame(gameDataId, preferredOpponent(), game);
    // Resume a saved game only if it plays the version this page plays (not an older version, or a draft on a student's page).
    run(() =>
      saved
        ? api.getGame(saved).then((g) => (g.game_data.id === gameDataId && g.game_data.version === game.version ? g : fresh()), fresh)
        : fresh(),
    );
  }, [run, gameDataId, game]);

  const parents = useMemo(() => view?.colonies.filter((c) => selected.includes(c.id)) ?? [], [view, selected]);
  const breedable = parents.length === 2 && parents[0].gene === parents[1].gene;
  const targets = useMemo(() => {
    if (!view || !breedable) return [];
    const gene = parents[0].gene;
    return view.map.hexes
      .filter((h) => !h.colony && view.habitats.some((x) => x.id === h.terrain && x.gene === gene && x.unlocked))
      .map((h) => h.id);
  }, [view, parents, breedable]);
  const targetSet = useMemo(() => new Set(targets), [targets]);

  useEffect(() => {
    if (breedable) labRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [breedable]);

  async function act(action: Record<string, unknown>) {
    if (!view) return;
    const lastSeq = view.events[view.events.length - 1]?.seq ?? 0;
    tips.onMove(action.type);
    const next = await run(() => api.act(view.id, action));
    if (next && action.type !== "trade") {
      setSelected([]);
      setHex(null);
      setResults(next.events.filter((e) => e.seq > lastSeq));
    }
  }

  function toggle(id: string) {
    setHex(null);
    setSelected((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id].slice(-2)));
  }

  function chooseOpponent(mode: OpponentMode) {
    store(OPPONENT_KEY, mode);
    if (view && view.opponent.mode !== mode) run(() => api.setOpponent(view.id, mode));
  }

  function closeHelp() {
    store(HOWTO_KEY, "1");
    setHelp(false);
  }

  if (!view) {
    return (
      <main className="loading">
        {!error && <div className="spinner" />}
        <p>{error ?? "Loading the island…"}</p>
        <HomeButton />
      </main>
    );
  }

  const first = parents[0];
  const thinking = busy && view.opponent.mode === "llm";
  const coach = thinking
    ? "✨ Your AI rival is checking your cross against the textbook and planning its move…"
    : view.over
    ? "🏁 The game is over. Start a new game to play again."
    : view.pending_trade
      ? "🤝 Your rival made you an offer. Answering is free, and you still get your move."
      : breedable
        ? "🧬 Work through the breeding lab, then press Breed and settle."
        : parents.length === 2
          ? "⚠️ Both parents must share a trait. Pick two colonies from the same group."
          : first
            ? `👆 Now pick a second ${view.genes[first.gene].name} colony${view.genes[first.gene].x_linked ? " of the opposite sex" : ""}.`
            : "👆 Pick two colonies with the same trait to breed them. You can also recruit, test cross, or pass.";

  const focusGene = first?.gene ?? null;
  const detailHex = inspected ?? hex;

  return (
    <main>
      <Hud
        view={view}
        busy={busy}
        onHelp={() => setHelp(true)}
        onNewGame={() => run(() => startGame(gameDataId, view.opponent.mode, game))}
        onOpponent={chooseOpponent}
      />

      <div className={`coach${thinking ? " thinking" : parents.length === 2 && !breedable ? " warn" : ""}`} role="status">
        {coach}
      </div>
      {error && (
        <p className="error banner" role="alert">
          {error}
          <button className="small ghost" onClick={() => setError(null)}>
            Dismiss
          </button>
        </p>
      )}

      <div className="layout">
        <div className="world">
          <section className="panel board-panel">
            <Board view={view} targets={targetSet} selectedHex={hex} inspected={inspected} onSelect={setHex} onInspect={setInspected} />
            <div className="board-overlay">
              {detailHex ? (
                <HexDetail view={view} hexId={detailHex} isTarget={targetSet.has(detailHex)} />
              ) : (
                <div className="hex-detail hint-card">Hover over a hex to see what it needs.</div>
              )}
            </div>
            <ul className="board-legend">
              <li>
                <span className="legend-dot student" /> You
              </li>
              <li>
                <span className="legend-dot opponent" /> AI rival
              </li>
              <li>⚔ contested</li>
              <li>🔒 locked tier</li>
              {targets.length > 0 && (
                <li className="legend-target">
                  <span className="legend-dot target" /> where you can settle
                </li>
              )}
            </ul>
          </section>
          <HabitatGuide view={view} focusGene={focusGene} />
        </div>

        <div className="turn">
          {!view.over && <TradeOffer view={view} busy={busy} act={act} />}
          <Colonies view={view} selected={selected} onToggle={toggle} onTestCross={(id) => act({ type: "test_cross", colony: id })} busy={busy || view.over} />
          <div ref={labRef}>
            {breedable && !view.over && (
              <BreedLab
                key={parents.map((p) => p.id).join("+")}
                view={view}
                parents={parents}
                hex={hex}
                targets={targets}
                onHex={setHex}
                onBreed={act}
                onCancel={() => setSelected([])}
                busy={busy}
              />
            )}
          </div>
          {!view.over && !breedable && <Actions view={view} busy={busy} act={act} />}
          <OpponentFeed view={view} />
        </div>
      </div>

      <footer>{view.license.attribution}</footer>

      {results && results.length > 0 && <ResultModal view={view} events={results} onClose={() => setResults(null)} />}
      {help && <HowToPlay onClose={closeHelp} />}
      <TipPopup text={tips.current} onClose={tips.dismiss} onTurnOff={tips.turnOff} />
    </main>
  );
}
