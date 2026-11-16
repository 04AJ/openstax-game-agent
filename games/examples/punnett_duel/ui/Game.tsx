import { useState } from "react";
import type { GameProps } from "./bridge";
import {
  AnswerGrid,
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
  fitGrid,
  lastEvent,
  reasoningAsked,
  reasoningReady,
  useBoardSpace,
  withReasoning,
} from "./kit";

// Punnett Duel's screen, built with the screen kit (./kit): the reference for generated screens.
// The crosses lie on the table (the board); clicking one opens the prediction panel beside it.
// From round square_from on, that panel is a Punnett square to fill in (like Founders): the engine
// gives each parent's gametes, and the student says what each box's offspring looks like.
// The screen shows only what view.state holds: it never works out a cross or an answer.
// The play page around it shows the rival's explanations and their textbook citations.

interface Square {
  top: string[]; // parent 1's gametes, across the top
  side: string[]; // parent 2's gametes, down the side
  choices: string[]; // what a box can say
}

interface Cross {
  id: string;
  gene: string;
  parent1: string;
  parent2: string;
  phenotype: string;
  square?: Square; // only in the square stage
}

interface Outcome {
  challenge: string;
  answer: string;
  truth: string;
  correct: boolean;
  square?: boolean;
  boxes_right?: number;
  boxes?: number;
}

interface State {
  species: { name: string };
  stage: "predict" | "square";
  square_from: number;
  table: Cross[];
  left: number;
  history: Outcome[];
  candidates: string[];
}

// The board's coordinates: the crosses on the table as cards, 162 units tall and 540 to 820 wide.
// fitGrid lays them out for the shape of the board's space on screen (useBoardSpace): one column
// of three (about 550 units tall) in the play page's frame, two columns on a wide screen, so the
// cards fill the table instead of leaving empty table at the sides.
const BOARD = { row: 162, minCell: 540, maxCell: 820 };
// Inside a card: the parents on the left, the question to the right of the divider.
const CARD = { divider: 262, question: 286 };

/** One color per gene, the same for a gene all game. */
function geneColor(gene: string): string {
  let h = 0;
  for (const ch of gene) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  return category(h % 6);
}

function CrossCard({ cross, x, y, w, species, selected, disabled, onSelect }: { cross: Cross; x: number; y: number; w: number; species: string; selected: boolean; disabled: boolean; onSelect: () => void }) {
  const h = BOARD.row;
  const chars = Math.max(16, Math.floor((w - CARD.question - 24) / 11)); // what fits on one line at size 19
  return (
    <Target
      selected={selected}
      disabled={disabled}
      onSelect={onSelect}
      label={`${cross.gene}: ${cross.parent1} × ${cross.parent2}, how likely is ${cross.phenotype}?`}
      transform={`translate(${x} ${y})`}
    >
      <rect className="k-hit" width={w} height={h} rx={16} fill={C.tile} stroke={C.tileLine} strokeWidth={1.5} />
      <rect width={12} height={h} rx={6} fill={geneColor(cross.gene)} />
      <text x={32} y={34} fontSize={17} fontWeight={800}>
        {cross.gene}
      </text>
      <CreatureShape x={30} y={52} scale={0.7} title={`${species} parent ${cross.parent1}`} />
      <text x={130} y={92} textAnchor="middle" fontSize={24} fontWeight={900} className="k-light">
        ×
      </text>
      <CreatureShape x={148} y={52} scale={0.7} flip title={`${species} parent ${cross.parent2}`} />
      <Tag x={72} y={138} text={cross.parent1} color={C.tileAlt} size={13} />
      <Tag x={190} y={138} text={cross.parent2} color={C.tileAlt} size={13} />
      <line x1={CARD.divider} x2={CARD.divider} y1={20} y2={h - 20} stroke={C.tileLine} strokeWidth={1.5} />
      <text x={CARD.question} y={44} fontSize={15} className="k-light">
        How likely is an offspring
      </text>
      <TextLines x={CARD.question} y={72} text={`with ${cross.phenotype}?`} max={chars} size={19} weight={800} lineHeight={24} />
      <text x={CARD.question} y={h - 18} fontSize={14} fontWeight={700} className={selected ? undefined : "k-light"} style={selected ? { fill: C.accent } : undefined}>
        {selected ? "✓ Selected" : disabled ? "" : cross.square ? "Click to fill in its square" : "Click to predict"}
      </text>
    </Target>
  );
}

function lastMove(view: GameProps["view"], state: State) {
  const mine = lastEvent(view, { actor: "student", kind: ["predict", "square", "pass"] });
  const rival = lastEvent(view, { actor: "opponent", kind: ["claim", "pass"] });
  const rivalText = rival?.kind === "claim" ? ` The rival claimed a cross for +${view.rules.claim_points}.` : rival ? " The rival passed." : "";
  // The first square round says what changed.
  const newStage = state.stage === "square" && !state.history.some((h) => h.square) ? " Now: fill in a Punnett square." : "";
  if (!mine) return { tone: "info" as const, text: `Pick a ${state.species.name} cross on the table, then predict its offspring.${newStage}` };
  if (mine.kind === "pass") return { tone: "info" as const, text: `You passed.${rivalText}${newStage}` };
  const last = state.history[state.history.length - 1];
  if (!last) return { tone: "info" as const, text: (rivalText + newStage).trim() };
  if (last.square)
    return last.correct
      ? { tone: "good" as const, text: `Right! Every box matches: +${view.rules.correct_points}.${rivalText}` }
      : { tone: "bad" as const, text: `Not quite: ${last.boxes_right} of ${last.boxes} boxes were right. Rival +${view.rules.wrong_points}.${rivalText}` };
  return last.correct
    ? { tone: "good" as const, text: `Right! It was ${last.truth}: +${view.rules.correct_points}.${rivalText}${newStage}` }
    : { tone: "bad" as const, text: `Not quite: you said ${last.answer}, it was ${last.truth}. Rival +${view.rules.wrong_points}.${rivalText}${newStage}` };
}

/** The Punnett square to fill in: parent 1's gametes across the top, parent 2's down the side. */
function SquarePanel({
  cross,
  boxes,
  active,
  onActivate,
  onChoose,
  disabled,
  small,
}: {
  cross: Cross;
  boxes: (string | null)[];
  active: number;
  onActivate: (i: number) => void;
  onChoose: (value: string) => void;
  disabled: boolean;
  /** A small, read-only copy beside the reasoning boxes. */
  small?: boolean;
}) {
  const sq = cross.square!;
  const cols = sq.top.length;
  if (small)
    return (
      <AnswerGrid
        compact
        label={`Your Punnett square for ${cross.parent1} × ${cross.parent2}`}
        cols={sq.top}
        rows={sq.side}
        cell={(r, c) => ({ filled: true, content: <span className="k-small">{boxes[r * cols + c]}</span> })}
      />
    );
  return (
    <div style={{ display: "flex", flexWrap: "wrap", gap: 20, alignItems: "flex-start" }}>
      <div>
        <AnswerGrid
          large
          label={`Punnett square for ${cross.parent1} × ${cross.parent2}`}
          cols={sq.top}
          rows={sq.side}
          cell={(r, c) => {
            const i = r * cols + c;
            return {
              filled: boxes[i] !== null,
              active: i === active,
              label: `Box ${sq.top[c]} and ${sq.side[r]}: ${boxes[i] ?? "empty"}`,
              onClick: disabled ? undefined : () => onActivate(i),
              content: (
                <span style={{ display: "grid", gap: 6, padding: "6px 8px", lineHeight: 1.25 }}>
                  <span className="k-muted" style={{ fontSize: "0.9rem" }}>
                    {sq.top[c]} {sq.side[r]}
                  </span>
                  <strong style={{ fontSize: "1rem" }}>{boxes[i] ?? "?"}</strong>
                </span>
              ),
            };
          }}
        />
      </div>
      <div style={{ display: "grid", gap: 10, flex: "1 1 140px", minWidth: 140 }}>
        <span className="k-muted k-small">
          Top: {cross.parent1}'s gametes · Side: {cross.parent2}'s
        </span>
        <span className="k-small">Click a box, then choose what that offspring looks like:</span>
        <Choices label="What this box looks like" options={sq.choices} value={boxes[active]} onChange={onChoose} disabled={disabled} />
      </div>
    </div>
  );
}

export default function Game({ view, act, busy, error }: GameProps) {
  const state = view.state as State;
  const [picked, setPicked] = useState<string | null>(null);
  const [answer, setAnswer] = useState<string | null>(null);
  const [boxes, setBoxes] = useState<(string | null)[]>([]);
  const [active, setActive] = useState(0);
  const [cer, setCer] = useState(emptyReasoning);
  const [writing, setWriting] = useState(false); // a move's second step: the reasoning, when this question asks for it
  const cross = state.table.find((c) => c.id === picked) ?? null;
  const right = state.history.filter((h) => h.correct).length;
  const claims = view.events.filter((e) => e.actor === "opponent" && e.kind === "claim").length;
  const move = lastMove(view, state);
  const [spaceRef, space] = useBoardSpace();
  const grid = fitGrid(space, state.table.length, BOARD);

  function choose(id: string) {
    const next = id === picked ? null : id;
    const sq = state.table.find((c) => c.id === next)?.square;
    setPicked(next);
    setAnswer(null);
    setBoxes(sq ? Array(sq.top.length * sq.side.length).fill(null) : []);
    setActive(0);
    setWriting(false);
  }

  function fillBox(value: string) {
    const next = boxes.map((b, i) => (i === active ? value : b));
    setBoxes(next);
    const empty = next.findIndex((b, i) => b === null && i > active);
    setActive(empty >= 0 ? empty : Math.max(0, next.indexOf(null)));
  }

  function predict() {
    if (!cross) return;
    if (cross.square) {
      if (boxes.some((b) => b === null)) return;
      act(withReasoning(view, { type: "square", challenge: cross.id, boxes }, cer));
    } else {
      if (!answer) return;
      act(withReasoning(view, { type: "predict", challenge: cross.id, answer }, cer));
    }
    setPicked(null);
    setAnswer(null);
    setBoxes([]);
    setCer(emptyReasoning);
    setWriting(false);
  }
  const ready = cross?.square ? boxes.length > 0 && boxes.every((b) => b !== null) : answer !== null;

  // Your predictions so far, one mark each: in the table's header during the game, under it at the end.
  const results = state.history.map((h, i) => (
    <span
      key={i}
      className="k-swatch"
      title={h.square ? `Punnett square: ${h.boxes_right} of ${h.boxes} boxes right` : h.correct ? `Right: ${h.truth}` : `Wrong: you said ${h.answer}, it was ${h.truth}`}
      style={{ background: h.correct ? C.good : C.bad, minWidth: 20, height: 20, borderRadius: 10 }}
    >
      {h.correct ? "✓" : "✗"}
    </span>
  ));

  const board = (
    <Panel
      title={view.over ? "Your season" : "The table"}
      note={
        view.over ? undefined : (
          <Row>
            {results}
            <span>{`${state.left} cross${state.left === 1 ? "" : "es"} left`}</span>
          </Row>
        )
      }
    >
      {view.over && <Row>{results}</Row>}
      {!view.over && (
        <>
          <Board width={grid.width} height={grid.height} label="Crosses on the table" spaceRef={spaceRef}>
            {state.table.map((c, i) => (
              <CrossCard
                key={c.id}
                cross={c}
                x={grid.at(i).x}
                y={grid.at(i).y}
                w={grid.cell}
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
    </Panel>
  );

  const side = view.over ? (
    <GameOver view={view}>
      <p className="k-small">
        You got {right} of {state.history.length} predictions right.
      </p>
    </GameOver>
  ) : cross?.square && writing ? (
    // A square's second step: one focus at a time, the big square first, then the reasoning beside a small copy.
    <Panel title="Explain your square" note={`${cross.parent1} × ${cross.parent2}`}>
      <div style={{ display: "grid", gap: 16 }}>
        <SquarePanel small cross={cross} boxes={boxes} active={active} onActivate={setActive} onChoose={fillBox} disabled={busy} />
        <Reasoning view={view} value={cer} onChange={setCer} />
        <Row>
          <button className="big" onClick={predict} disabled={!ready || busy || !reasoningReady(view, cer)}>
            {busy ? "…" : "Check square"}
          </button>
          <button className="ghost" onClick={() => setWriting(false)} disabled={busy}>
            Back to the square
          </button>
        </Row>
      </div>
    </Panel>
  ) : cross?.square ? (
    <Panel title="Fill in the Punnett square" note={`${cross.parent1} × ${cross.parent2}`}>
      <div style={{ display: "grid", gap: 20 }}>
        <SquarePanel cross={cross} boxes={boxes} active={active} onActivate={setActive} onChoose={fillBox} disabled={busy} />
        <Row>
          {reasoningAsked(view) ? (
            <button className="big" onClick={() => setWriting(true)} disabled={!ready || busy}>
              Next: explain
            </button>
          ) : (
            <button className="big" onClick={predict} disabled={!ready || busy}>
              {busy ? "…" : "Check square"}
            </button>
          )}
          <button className="ghost" onClick={() => setPicked(null)} disabled={busy}>
            Pick another
          </button>
        </Row>
      </div>
    </Panel>
  ) : cross && writing ? (
    // The prediction's second step, on a question that asks for reasoning.
    <Panel title="Explain your prediction" note={cross.gene}>
      <div style={{ display: "grid", gap: 16 }}>
        <p style={{ margin: 0 }}>
          <strong>{cross.parent1}</strong> × <strong>{cross.parent2}</strong>: you say an offspring with <strong>{cross.phenotype}</strong> has a chance of{" "}
          <strong>{answer}</strong>.
        </p>
        <Reasoning view={view} value={cer} onChange={setCer} />
        <Row>
          <button className="big" onClick={predict} disabled={!ready || busy || !reasoningReady(view, cer)}>
            {busy ? "…" : "Predict"}
          </button>
          <button className="ghost" onClick={() => setWriting(false)} disabled={busy}>
            Back
          </button>
        </Row>
      </div>
    </Panel>
  ) : cross ? (
    <Panel title="Predict" note={cross.gene}>
      <div style={{ display: "flex", justifyContent: "center", alignItems: "center", gap: 16 }}>
        <Creature size={84} label={`parent ${cross.parent1}`} />
        <strong style={{ fontSize: "1rem", color: C.muted }}>×</strong>
        <Creature size={84} flip label={`parent ${cross.parent2}`} />
      </div>
      <p style={{ textAlign: "center", margin: "8px 0 14px", lineHeight: 1.6 }}>
        <strong>{cross.parent1}</strong> × <strong>{cross.parent2}</strong>
        <br />
        How likely is an offspring with <strong>{cross.phenotype}</strong>?
      </p>
      <div style={{ display: "grid", gap: 16 }}>
        <Choices label="Probability" options={state.candidates} value={answer} onChange={setAnswer} disabled={busy} />
        <Row>
          {reasoningAsked(view) ? (
            <button className="big" onClick={() => setWriting(true)} disabled={!ready || busy}>
              Next: explain
            </button>
          ) : (
            <button className="big" onClick={predict} disabled={!ready || busy}>
              {busy ? "…" : "Predict"}
            </button>
          )}
          <button className="ghost" onClick={() => setPicked(null)} disabled={busy}>
            Pick another
          </button>
        </Row>
      </div>
    </Panel>
  ) : (
    <Panel title="Your turn">
      <p style={{ margin: "0 0 14px" }}>
        {state.stage === "square" ? "Click a cross on the table to fill in its Punnett square." : "Click a cross on the table to predict its offspring."}
      </p>
      <p className="k-muted k-small" style={{ margin: "0 0 16px" }}>
        {state.stage === "square" ? "A square with every box right" : "A right prediction"} scores +{view.rules.correct_points}. A wrong one gives the rival +{view.rules.wrong_points}.
        {state.stage === "predict" && ` From round ${state.square_from}, you fill in Punnett squares.`}
      </p>
      <button className="ghost" onClick={() => act({ type: "pass" })} disabled={busy}>
        Pass this round
      </button>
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
      side={side}
    />
  );
}
