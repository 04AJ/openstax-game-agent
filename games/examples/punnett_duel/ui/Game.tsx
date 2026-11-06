import { useState } from "react";
import type { GameProps } from "./bridge";
import {
  Board,
  C,
  Choices,
  Coach,
  CreatureShape,
  Creature,
  ErrorNote,
  GameOver,
  Hud,
  Legend,
  Panel,
  Reasoning,
  Row,
  Screen,
  Tag,
  Target,
  TextLines,
  category,
  emptyReasoning,
  lastEvent,
  reasoningReady,
  withReasoning,
} from "./kit";

// Punnett Duel's screen, built with the screen kit (./kit): the reference for generated screens.
// The crosses lie on the table (the board); clicking one opens the prediction panel beside it.
// The screen shows only what view.state holds: it never works out a cross or an answer.
// The play page around it shows the rival's explanations and their textbook citations.

interface Cross {
  id: string;
  gene: string;
  parent1: string;
  parent2: string;
  phenotype: string;
}

interface Outcome {
  challenge: string;
  answer: string;
  truth: string;
  correct: boolean;
}

interface State {
  species: { name: string };
  table: Cross[];
  left: number;
  history: Outcome[];
  candidates: string[];
}

// The board's coordinates: one row per cross on the table. The board's column is about 700 px
// wide, so one unit is about one pixel; three rows fit the frame's height (about 520 units).
const BOARD = { w: 700, top: 44, row: 140, gap: 12, pad: 16 };

/** One color per gene, the same for a gene all game. */
function geneColor(gene: string): string {
  let h = 0;
  for (const ch of gene) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  return category(h % 6);
}

function CrossCard({ cross, y, species, selected, disabled, onSelect }: { cross: Cross; y: number; species: string; selected: boolean; disabled: boolean; onSelect: () => void }) {
  const w = BOARD.w - BOARD.pad * 2;
  const h = BOARD.row;
  return (
    <Target
      selected={selected}
      disabled={disabled}
      onSelect={onSelect}
      label={`${cross.gene}: ${cross.parent1} × ${cross.parent2}, how likely is ${cross.phenotype}?`}
      transform={`translate(${BOARD.pad} ${y})`}
    >
      <rect className="k-hit" width={w} height={h} rx={16} fill={C.tile} stroke={C.tileLine} strokeWidth={1.5} />
      <rect width={12} height={h} rx={6} fill={geneColor(cross.gene)} />
      <text x={30} y={27} fontSize={17} fontWeight={800}>
        {cross.gene}
      </text>
      <CreatureShape x={30} y={34} scale={0.85} title={`${species} parent ${cross.parent1}`} />
      <text x={152} y={86} textAnchor="middle" fontSize={26} fontWeight={900} className="k-light">
        ×
      </text>
      <CreatureShape x={172} y={34} scale={0.85} flip title={`${species} parent ${cross.parent2}`} />
      <Tag x={80} y={120} text={cross.parent1} color={C.tileAlt} size={13} />
      <Tag x={222} y={120} text={cross.parent2} color={C.tileAlt} size={13} />
      <line x1={300} x2={300} y1={18} y2={h - 18} stroke={C.tileLine} strokeWidth={1.5} />
      <text x={322} y={42} fontSize={15} className="k-light">
        How likely is an offspring
      </text>
      <TextLines x={322} y={70} text={`with ${cross.phenotype}?`} max={28} size={20} weight={800} lineHeight={24} />
      <text x={322} y={h - 16} fontSize={14} fontWeight={700} className={selected ? undefined : "k-light"} style={selected ? { fill: C.accent } : undefined}>
        {selected ? "✓ Selected: predict it on the right" : disabled ? "" : "Click to predict"}
      </text>
    </Target>
  );
}

function lastMove(view: GameProps["view"], state: State) {
  const mine = lastEvent(view, { actor: "student", kind: ["predict", "pass"] });
  const rival = lastEvent(view, { actor: "opponent", kind: ["claim", "pass"] });
  const rivalText = rival?.kind === "claim" ? ` The rival claimed a cross for +${view.rules.claim_points}.` : rival ? " The rival passed." : "";
  if (!mine) return { tone: "info" as const, text: `Pick a ${state.species.name} cross on the table, then predict its offspring.` };
  if (mine.kind === "pass") return { tone: "info" as const, text: `You passed.${rivalText}` };
  const last = state.history[state.history.length - 1];
  if (!last) return { tone: "info" as const, text: rivalText.trim() };
  return last.correct
    ? { tone: "good" as const, text: `Right! It was ${last.truth}: +${view.rules.correct_points}.${rivalText}` }
    : { tone: "bad" as const, text: `Not quite: you said ${last.answer}, it was ${last.truth}. Rival +${view.rules.wrong_points}.${rivalText}` };
}

export default function Game({ view, act, busy, error }: GameProps) {
  const state = view.state as State;
  const [picked, setPicked] = useState<string | null>(null);
  const [answer, setAnswer] = useState<string | null>(null);
  const [cer, setCer] = useState(emptyReasoning);
  const cross = state.table.find((c) => c.id === picked) ?? null;
  const right = state.history.filter((h) => h.correct).length;
  const claims = view.events.filter((e) => e.actor === "opponent" && e.kind === "claim").length;
  const move = lastMove(view, state);
  const height = BOARD.top + Math.max(1, state.table.length) * (BOARD.row + BOARD.gap) + BOARD.pad - BOARD.gap;

  function choose(id: string) {
    setPicked(id === picked ? null : id);
    setAnswer(null);
  }

  function predict() {
    if (!cross || !answer) return;
    act(withReasoning(view, { type: "predict", challenge: cross.id, answer }, cer));
    setPicked(null);
    setAnswer(null);
    setCer(emptyReasoning);
  }

  const board = (
    <Panel title={view.over ? "Your season" : "The table"} note={view.over ? undefined : `${state.left} cross${state.left === 1 ? "" : "es"} left`}>
      {!view.over && (
        <>
          <Board width={BOARD.w} height={height} label="Crosses on the table">
            <text x={BOARD.pad} y={29} fontSize={15} className="k-light">
              Pick one cross to predict. The rival takes one of the others.
            </text>
            {state.table.map((c, i) => (
              <CrossCard
                key={c.id}
                cross={c}
                y={BOARD.top + i * (BOARD.row + BOARD.gap)}
                species={state.species.name}
                selected={c.id === picked}
                disabled={busy}
                onSelect={() => choose(c.id)}
              />
            ))}
          </Board>
          <Legend
            items={[
              { label: "You", color: C.student },
              { label: "Rival", color: C.opponent },
              { label: "Selected cross", color: C.accent, symbol: "✓" },
              { label: "Each gene has its own color", color: category(0) },
            ]}
          />
        </>
      )}
      {state.history.length > 0 && (
        <Row style={{ marginTop: 8 }}>
          <span className="k-muted k-small">Your predictions:</span>
          {state.history.map((h, i) => (
            <span
              key={i}
              className="k-swatch"
              title={h.correct ? `Right: ${h.truth}` : `Wrong: you said ${h.answer}, it was ${h.truth}`}
              style={{ background: h.correct ? C.good : C.bad, minWidth: 20, height: 20, borderRadius: 10 }}
            >
              {h.correct ? "✓" : "✗"}
            </span>
          ))}
        </Row>
      )}
    </Panel>
  );

  const side = view.over ? (
    <GameOver view={view}>
      <p className="k-small">
        You got {right} of {state.history.length} predictions right.
      </p>
    </GameOver>
  ) : cross ? (
    <Panel title="Predict" note={cross.gene}>
      <div style={{ display: "flex", justifyContent: "center", alignItems: "center", gap: 4 }}>
        <Creature size={92} label={`parent ${cross.parent1}`} />
        <strong style={{ fontSize: "1rem", color: C.muted }}>×</strong>
        <Creature size={92} flip label={`parent ${cross.parent2}`} />
      </div>
      <p style={{ textAlign: "center", margin: "2px 0 10px" }}>
        <strong>{cross.parent1}</strong> × <strong>{cross.parent2}</strong>
        <br />
        How likely is an offspring with <strong>{cross.phenotype}</strong>?
      </p>
      <div style={{ display: "grid", gap: 10 }}>
        <Choices label="Probability" options={state.candidates} value={answer} onChange={setAnswer} disabled={busy} />
        <Reasoning view={view} value={cer} onChange={setCer} />
        <Row>
          <button className="big" onClick={predict} disabled={!answer || busy || !reasoningReady(view, cer)}>
            {busy ? "…" : "Predict"}
          </button>
          <button className="ghost" onClick={() => setPicked(null)} disabled={busy}>
            Pick another
          </button>
        </Row>
      </div>
    </Panel>
  ) : (
    <Panel title="Your turn">
      <p style={{ margin: "0 0 10px" }}>Click a cross on the table to predict its offspring.</p>
      <p className="k-muted k-small" style={{ margin: 0 }}>
        A right prediction scores +{view.rules.correct_points}. A wrong one gives the rival +{view.rules.wrong_points}.
      </p>
    </Panel>
  );

  return (
    <Screen
      hud={<Hud view={view} title="Punnett Duel" student={`${right} right`} opponent={`${claims} claimed`} />}
      coach={
        <>
          <ErrorNote error={error} />
          {!view.over && <Coach tone={move.tone}>{move.text}</Coach>}
        </>
      }
      board={board}
      side={
        <>
          {side}
          {!view.over && (
            <button className="ghost" style={{ justifySelf: "start" }} onClick={() => act({ type: "pass" })} disabled={busy}>
              Pass this round
            </button>
          )}
        </>
      }
    />
  );
}
