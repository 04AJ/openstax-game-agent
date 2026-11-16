import { useState } from "react";
import type { GameProps } from "./bridge";
import {
  Board,
  C,
  Choices,
  Coach,
  ErrorNote,
  GameOver,
  Hud,
  Legend,
  Panel,
  Reasoning,
  Row,
  Screen,
  emptyReasoning,
  fitGrid,
  lastEvent,
  reasoningAsked,
  reasoningReady,
  topicColor,
  useBoardSpace,
  withReasoning,
} from "./kit";

// Cycle Sprint's screen, built with the screen kit (./kit): the reference for fact-based screens.
// The board is a winding path of question spaces from Start to Finish, through the section's topics;
// both tokens race along it. Each space's band is its topic's color (topicColor: the same in every game). The question on the space ahead of the student's token is in the side
// panel: choose an answer, fill in a blank, match terms, or put stages in order.
// The screen shows only what view.state holds: it never works out an answer.
// The play page around it shows the rival's explanations and their textbook citations.

type Ask = "choose" | "fill" | "match" | "order";

interface Question {
  prompt?: string; // choose
  choices?: string[];
  before?: string; // fill: the textbook's sentence around the blank
  after?: string;
  words?: string[];
  terms?: string[]; // match
  meanings?: string[];
  sequence?: string; // order
  items?: string[];
}

interface Space {
  id: string;
  ask: Ask;
  zone: string;
  reasoning: boolean; // whether this space asks for claim-evidence-reasoning
}

interface State {
  track: Space[];
  zones: { id: string; name: string }[];
  position: { student: number; opponent: number }; // spaces moved; track.length is Finish
  next: { space: string; ask: Ask; reasoning: boolean; question: Question } | null;
  rival_next: number;
  history: { space: string; ask: Ask; correct: boolean }[];
}

// Each kind of question: its symbol, its name, where its answer goes, and its button (move_names).
const KIND: Record<Ask, { symbol: string; name: string; key: string; button: string }> = {
  choose: { symbol: "?", name: "Choose", key: "choice", button: "Answer" },
  fill: { symbol: "✎", name: "Fill in", key: "word", button: "Fill in" },
  match: { symbol: "⇄", name: "Match", key: "meanings", button: "Check matches" },
  order: { symbol: "⇅", name: "Order", key: "items", button: "Check order" },
};

// The board's coordinates: Start and the spaces laid out along a winding path, row by row (left to
// right, then right to left). fitGrid picks how many fit in a row for the board's space on screen.
const PATH = { row: 128, minCell: 104, maxCell: 150, gap: 0, pad: 14, maxCols: 7, box: 92 };
const LETTERS = ["A", "B", "C", "D"];

/** The kit's grid, walked as a path: odd rows run right to left. */
function pathPoint(grid: ReturnType<typeof fitGrid>, i: number) {
  const row = Math.floor(i / grid.cols);
  const col = row % 2 === 0 ? i % grid.cols : grid.cols - 1 - (i % grid.cols);
  const at = grid.at(row * grid.cols + col);
  return { x: at.x + grid.cell / 2, y: at.y + PATH.row / 2 };
}

function Token({ x, y, who }: { x: number; y: number; who: "student" | "opponent" }) {
  return (
    <g className="k-piece" style={{ transform: `translate(${x}px, ${y}px)` }}>
      <circle r={17} fill={who === "student" ? C.student : C.opponent} stroke="#fff" strokeWidth={3} />
      <text textAnchor="middle" y={5} fontSize={13} fontWeight={900} style={{ fill: "#fff" }}>
        {who === "student" ? "You" : "AI"}
      </text>
    </g>
  );
}

function lastMove(view: GameProps["view"], state: State) {
  const mine = lastEvent(view, { actor: "student", kind: ["choose", "fill", "match", "order", "pass"] });
  const rival = lastEvent(view, { actor: "opponent", kind: ["move", "pass"] });
  const steps = rival?.kind === "move" ? Number((rival.data as { steps?: number }).steps ?? 0) : 0;
  const rivalText = steps ? ` The rival moved ${steps} space${steps === 1 ? "" : "s"}.` : "";
  if (!mine) return { tone: "info" as const, text: "Answer the question on the space ahead of your token to move." };
  if (mine.kind === "pass") return { tone: "info" as const, text: `You passed.${rivalText}` };
  const last = state.history[state.history.length - 1];
  if (!last) return { tone: "info" as const, text: rivalText.trim() };
  return last.correct
    ? { tone: "good" as const, text: `Right! You moved ahead.${rivalText}` }
    : { tone: "bad" as const, text: `Not quite: you stay put, and the rival gets an extra step.${rivalText}` };
}

/** The controls for the next space's question. `answer` is what the student has given so far. */
function QuestionControls({ ask, q, answer, setAnswer, disabled }: { ask: Ask; q: Question; answer: unknown; setAnswer: (a: unknown) => void; disabled: boolean }) {
  if (ask === "choose")
    return (
      <div style={{ display: "grid", gap: 14 }}>
        <p style={{ margin: 0 }}>{q.prompt}</p>
        <Choices label="Answer" options={q.choices!} value={(answer as string) ?? null} onChange={setAnswer} disabled={disabled} />
      </div>
    );
  if (ask === "fill")
    return (
      <div style={{ display: "grid", gap: 14 }}>
        <p style={{ margin: 0, lineHeight: 1.7 }}>
          {q.before}
          <span style={{ display: "inline-block", minWidth: 110, padding: "0 8px", borderBottom: `3px solid ${C.accent}`, fontWeight: 800, textAlign: "center" }}>{(answer as string) ?? " "}</span>
          {q.after}
        </p>
        <span className="k-small k-muted">Choose the missing words:</span>
        <Choices label="Missing words" options={q.words!} value={(answer as string) ?? null} onChange={setAnswer} disabled={disabled} />
      </div>
    );
  if (ask === "match") {
    const picks = (answer as (string | null)[] | null) ?? q.terms!.map(() => null);
    return (
      <div style={{ display: "grid", gap: 12 }}>
        <ol style={{ margin: 0, paddingLeft: 0, listStyle: "none", display: "grid", gap: 6 }}>
          {q.meanings!.map((m, i) => (
            <li key={m}>
              <strong>{LETTERS[i]}.</strong> {m}
            </li>
          ))}
        </ol>
        {q.terms!.map((term, t) => (
          <Row key={term}>
            <strong style={{ minWidth: 130 }}>{term}</strong>
            <Choices
              label={`Meaning of ${term}`}
              options={q.meanings!.map((m, i) => ({ value: m, label: LETTERS[i] }))}
              value={picks[t]}
              onChange={(m) => setAnswer(picks.map((p, i) => (i === t ? m : p === m ? null : p)))}
              disabled={disabled}
            />
          </Row>
        ))}
      </div>
    );
  }
  const order = (answer as string[] | null) ?? [];
  const rest = q.items!.filter((it) => !order.includes(it));
  return (
    <div style={{ display: "grid", gap: 14 }}>
      <p style={{ margin: 0 }}>
        Click the stages of <strong>{q.sequence}</strong> in order.
      </p>
      <ol style={{ margin: 0, paddingLeft: 24, display: "grid", gap: 6 }}>
        {q.items!.map((_, i) => (
          <li key={i} style={{ fontWeight: 800 }}>
            {order[i] ?? <span className="k-muted">…</span>}
          </li>
        ))}
      </ol>
      <Row>
        {rest.map((it) => (
          <button key={it} className="k-chip" type="button" disabled={disabled} onClick={() => setAnswer([...order, it])}>
            {it}
          </button>
        ))}
        {order.length > 0 && (
          <button className="ghost small" type="button" disabled={disabled} onClick={() => setAnswer([])}>
            Start over
          </button>
        )}
      </Row>
    </div>
  );
}

function complete(ask: Ask, q: Question, answer: unknown): boolean {
  if (answer == null) return false;
  if (ask === "match") return (answer as (string | null)[]).every((a) => a !== null);
  if (ask === "order") return (answer as string[]).length === q.items!.length;
  return true;
}

export default function Game({ view, act, busy, error }: GameProps) {
  const state = view.state as State;
  const [answer, setAnswer] = useState<unknown>(null);
  const [cer, setCer] = useState(emptyReasoning);
  const [writing, setWriting] = useState(false); // a hard space's second step: the reasoning
  const [forSpace, setForSpace] = useState<string | null>(null);
  const next = state.next;
  if (next && forSpace !== next.space) {
    // a new space ahead: start its answer afresh
    setForSpace(next.space);
    setAnswer(null);
    setWriting(false);
    setCer(emptyReasoning);
  }
  const n = state.track.length;
  const move = lastMove(view, state);
  const [spaceRef, space] = useBoardSpace();
  const grid = fitGrid(space, n + 1, { row: PATH.row, minCell: PATH.minCell, maxCell: PATH.maxCell, gap: PATH.gap, pad: PATH.pad, maxCols: PATH.maxCols });
  const points = Array.from({ length: n + 1 }, (_, i) => pathPoint(grid, i)); // 0 is Start; i is space i
  const ready = next ? complete(next.ask, next.question, answer) : false;
  const asked = next ? reasoningAsked(view, next.reasoning) : false;
  const box = Math.min(PATH.box, grid.cell - 14);
  const at = (who: "student" | "opponent") => {
    const p = points[Math.min(n, state.position[who])];
    const same = state.position.student === state.position.opponent;
    return { x: p.x + (same ? (who === "student" ? -14 : 14) : 0), y: p.y - box / 2 + 4 };
  };

  function send() {
    if (!next || !ready) return;
    act(withReasoning(view, { type: next.ask, space: next.space, [KIND[next.ask].key]: answer }, cer, next.reasoning));
  }

  const results = state.history.map((h, i) => (
    <span key={i} className="k-swatch" title={`${KIND[h.ask].name}: ${h.correct ? "right" : "wrong"}`} style={{ background: h.correct ? C.good : C.bad, minWidth: 20, height: 20, borderRadius: 10 }}>
      {h.correct ? "✓" : "✗"}
    </span>
  ));

  const board = (
    <Panel title="The path" note={<Row>{results}</Row>}>
      <Board width={grid.width} height={grid.height} label="The path from Start to Finish" spaceRef={spaceRef}>
        <polyline points={points.map((p) => `${p.x},${p.y}`).join(" ")} fill="none" stroke={C.tileLine} strokeWidth={30} strokeLinejoin="round" strokeLinecap="round" />
        <polyline points={points.map((p) => `${p.x},${p.y}`).join(" ")} fill="none" stroke={C.tile} strokeWidth={3} strokeDasharray="10 10" strokeLinejoin="round" />
        {points.map((p, i) => {
          const s = i > 0 ? state.track[i - 1] : null;
          const isNext = !!next && s?.id === next.space;
          const passed = i > 0 && i <= state.position.student;
          const x = p.x - box / 2;
          const y = p.y - box / 2;
          if (!s)
            return (
              <g key="start">
                <rect x={x} y={y} width={box} height={box} rx={46} fill={C.tile} stroke={C.tileLine} strokeWidth={2} />
                <text x={p.x} y={p.y + 6} textAnchor="middle" fontSize={17} fontWeight={900}>
                  Start
                </text>
              </g>
            );
          const finish = i === n;
          return (
            <g key={s.id} aria-label={`Space ${i}: ${KIND[s.ask].name}${finish ? ", Finish" : ""}`}>
              <rect x={x} y={y} width={box} height={box} rx={16} fill={passed ? C.tileAlt : C.tile} stroke={isNext ? C.accent : C.tileLine} strokeWidth={isNext ? 4 : 1.5} />
              <path d={`M${x} ${y + 14} a14 14 0 0 1 14 -14 h${box - 28} a14 14 0 0 1 14 14 v6 h${-box} z`} fill={topicColor(view, s.zone)} />
              <text x={p.x} y={y + box / 2 + 6} textAnchor="middle" fontSize={24} fontWeight={900}>
                {KIND[s.ask].symbol}
              </text>
              <text x={p.x} y={y + box - 12} textAnchor="middle" fontSize={14} fontWeight={800}>
                {finish ? "🏁 Finish" : KIND[s.ask].name}
              </text>
              {isNext && (
                <text x={p.x} y={y + box + 18} textAnchor="middle" fontSize={14} fontWeight={900} style={{ fill: C.accent }}>
                  Next
                </text>
              )}
            </g>
          );
        })}
        <Token {...at("opponent")} who="opponent" />
        <Token {...at("student")} who="student" />
      </Board>
      <Legend
        items={[
          { label: "You", color: C.student },
          { label: "Rival", color: C.opponent },
          ...state.zones.map((z) => ({ label: z.name, color: topicColor(view, z.id) })),
        ]}
      />
    </Panel>
  );

  const side = view.over ? (
    <GameOver view={view}>
      <p>
        You reached space {state.position.student} of {n}; the rival reached {state.position.opponent}.
      </p>
    </GameOver>
  ) : next && writing ? (
    // A hard space's second step: one focus at a time, the answer first, then the reasoning.
    <Panel title="Explain your answer" note={KIND[next.ask].name}>
      <div style={{ display: "grid", gap: 16 }}>
        <p style={{ margin: 0 }}>Your answer is ready. Explain how you worked it out, then check it.</p>
        <Reasoning view={view} value={cer} onChange={setCer} asked={next.reasoning} />
        <Row>
          <button className="big" onClick={send} disabled={!ready || busy || !reasoningReady(view, cer, next.reasoning)}>
            {busy ? "…" : KIND[next.ask].button}
          </button>
          <button className="ghost" onClick={() => setWriting(false)} disabled={busy}>
            Back
          </button>
        </Row>
      </div>
    </Panel>
  ) : next ? (
    <Panel title={`Space ${state.position.student + 1}: ${KIND[next.ask].name}`} note={state.zones.find((z) => z.id === state.track[state.position.student].zone)?.name}>
      <div style={{ display: "grid", gap: 18 }}>
        <QuestionControls ask={next.ask} q={next.question} answer={answer} setAnswer={setAnswer} disabled={busy} />
        <Row>
          {asked ? (
            <button className="big" onClick={() => setWriting(true)} disabled={!ready || busy}>
              Next: explain
            </button>
          ) : (
            <button className="big" onClick={send} disabled={!ready || busy}>
              {busy ? "…" : KIND[next.ask].button}
            </button>
          )}
          <button className="ghost" onClick={() => act({ type: "pass" })} disabled={busy}>
            Pass this round
          </button>
        </Row>
      </div>
    </Panel>
  ) : null;

  return (
    <Screen
      hud={
        <Hud
          view={view}
          title="Cycle Sprint"
          student={`space ${state.position.student} of ${n}`}
          opponent={`space ${state.position.opponent} of ${n}`}
        />
      }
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
