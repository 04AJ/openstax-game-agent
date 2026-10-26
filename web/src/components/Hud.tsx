import { Link } from "react-router-dom";
import type { GameView, OpponentMode, Side } from "../types";
import { resourceIcon } from "../traits";
import Critter from "./Critter";
import { AiAvatar } from "./OpponentFeed";

function PlayerCard({ view, side }: { view: GameView; side: Side }) {
  const produced = Object.entries(view.produced[side] ?? {});
  const settled = view.colonies.filter((c) => c.owner === side && c.hex).length;
  return (
    <div className={`player ${side}`}>
      {side === "student" ? (
        <span className="avatar you" aria-hidden>
          <Critter size={42} />
        </span>
      ) : (
        <AiAvatar size={38} />
      )}
      <div className="player-info">
        <span className="player-name">{side === "student" ? "You" : view.opponent.mode === "llm" ? "AI rival ✨" : "Scripted rival"}</span>
        <span className="player-stats">
          <span title="Supplies: spend them to recruit or test cross">🪙 {view.supplies[side]}</span>
          <span title="Settled colonies">🏡 {settled}</span>
          {produced.map(([res, n]) => (
            <span key={res} title={`${res} produced`}>
              {resourceIcon(res)} {n}
            </span>
          ))}
        </span>
      </div>
      <span className="player-score" title="Score = supplies + 2 per producing settlement">
        {view.scores[side]}
      </span>
    </div>
  );
}

/** Switches the rival between the scripted opponent and Claude; takes effect from the next round. */
function OpponentToggle({ view, busy, onChange }: { view: GameView; busy: boolean; onChange: (mode: OpponentMode) => void }) {
  return (
    <div className="opponent-toggle" role="radiogroup" aria-label="Rival">
      <span className="muted small-text">Rival</span>
      {view.opponent_modes.map((option) => {
        const on = view.opponent.mode === option.mode;
        const title = !option.available
          ? option.reason ?? "Unavailable"
          : option.mode === "llm"
            ? `Claude (${option.model}) plays and explains, checked against the textbook. Falls back to the scripted rival if it fails.`
            : "Rule-based rival with templated explanations. Works offline.";
        return (
          <button
            key={option.mode}
            role="radio"
            aria-checked={on}
            className={`small${on ? "" : " ghost"}`}
            disabled={busy || !option.available}
            title={title}
            onClick={() => onChange(option.mode)}
          >
            {option.mode === "llm" ? "✨ AI (Claude)" : "📜 Scripted"}
          </button>
        );
      })}
    </div>
  );
}

export default function Hud({
  view,
  busy,
  onHelp,
  onNewGame,
  onOpponent,
}: {
  view: GameView;
  busy: boolean;
  onHelp: () => void;
  onNewGame: () => void;
  onOpponent: (mode: OpponentMode) => void;
}) {
  const round = Math.min(view.round, view.rounds);
  const next = view.tiers.find((t) => t.tier === view.unlocked_tier + 1);
  const settlements = view.settlements.student;
  const prev = view.tiers.find((t) => t.tier === view.unlocked_tier)?.unlock_after_settlements ?? 0;
  const tierProgress = next ? (settlements - prev) / (next.unlock_after_settlements - prev) : 1;

  return (
    <header className="hud">
      <div className="brand">
        <span className="brand-mark">
          <Critter phenotype="long tail" size={46} />
        </span>
        <div>
          <h1>Founders</h1>
          <span className="muted">
            Biology 2e §{view.section.number} · {view.section.title} · <Link to="/">All games</Link>
          </span>
        </div>
      </div>

      <div className="hud-center">
        <PlayerCard view={view} side="student" />
        <span className="vs">vs</span>
        <PlayerCard view={view} side="opponent" />
      </div>

      <div className="hud-progress">
        <div className="meter-row">
          <span>
            Round <strong>{round}</strong> / {view.rounds}
          </span>
          <div className="meter">
            <span style={{ width: `${(round / view.rounds) * 100}%` }} />
          </div>
        </div>
        <div className="meter-row">
          <span>
            Tier <strong>{view.unlocked_tier}</strong>
          </span>
          <div className="meter tier">
            <span style={{ width: `${Math.min(1, tierProgress) * 100}%` }} />
          </div>
          <span className="muted small-text">
            {next ? `${Math.max(0, next.unlock_after_settlements - settlements)} more to tier ${next.tier}` : "all unlocked"}
          </span>
        </div>
      </div>

      <div className="hud-buttons">
        <OpponentToggle view={view} busy={busy} onChange={onOpponent} />
        <button className="ghost" onClick={onHelp}>
          ❓ How to play
        </button>
        <button className="ghost" disabled={busy} onClick={onNewGame}>
          ↻ New game
        </button>
      </div>
    </header>
  );
}
