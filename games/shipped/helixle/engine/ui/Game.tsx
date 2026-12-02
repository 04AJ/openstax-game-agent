import { useEffect, useState, type ReactElement } from "react";
import type { EngineView, GameProps } from "./bridge";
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
  Target,
  TextLines,
  category,
  emptyReasoning,
  lastEvent,
  reasoningReady,
  withReasoning,
} from "./kit";

// Helixle's screen, built with the screen kit (./kit). Strand rounds: the board shows each guess
// with the complementary row the student built under it; the feedback colors sit on the
// complementary rows only, and from level 3 the guess rows fold away. Replication rounds: the
// board shows an optional sorting sketch of daughter helices beside the density-gradient tube.
// The screen shows only what view.state holds: it never pairs a base or works out a band.

type Color = "green" | "yellow" | "gray";

interface Violation {
  row: number;
  position: number;
  kind: "green" | "gray";
  base: string;
  strand_base: string;
}

interface StrandRow {
  guess: string | null;
  guess_ends: string[];
  first_try: boolean;
  how: "first" | "fixed" | "shown";
  complement: string | null;
  complement_ends: string[] | null;
  colors: Color[] | null;
  violation: Violation | null;
}

interface Pending {
  tries: number;
  mismatch: { position: number; base: string; pairs_with: string } | null;
  ends_wrong: boolean;
  last_row: string;
  last_ends: string[] | null;
}

interface StrandPuzzle {
  kind: "strand";
  id: string;
  number: number;
  length: number;
  direction: string;
  given_ends: string[] | null;
  fold: boolean;
  retry: "fix" | "show";
  rows: StrandRow[];
  pending: Pending | null;
  guesses: number;
  tracker: Record<string, Color | null>;
  rival: { rows: Color[][]; cracked: boolean; done: boolean };
}

interface TubePuzzle {
  kind: "replication";
  id: string;
  number: number;
  model: string;
  rounds: number;
  grown_in: string;
  moved_to: string;
  ask: "hybrid_fraction" | "band_percent";
  positions: string[];
}

interface Last {
  kind: "strand" | "replication";
  id: string;
  abandoned: boolean;
  hidden?: string;
  cracked?: boolean;
  guesses?: number;
  rival_guesses?: number;
  rival_cracked?: boolean;
  bonus?: "student" | "opponent" | null;
  model?: string;
  rounds?: number;
  ask?: string;
  answer?: string | Record<string, number> | null;
  correct?: boolean | null;
  rival_answer?: string | Record<string, number> | null;
  rival_correct?: boolean | null;
  tube?: { band_count: number; dna_percent: Record<string, number>; hybrid_fraction: string } | null;
}

interface LevelInfo {
  number: number;
  id: string;
  name: string;
  kind: string;
  mastered: boolean;
  unlocked: boolean;
  streak: number;
  needed: number;
}

interface State {
  level: { number: number; id: string; name: string; goal: string; kind: string; opened: boolean; review: boolean };
  levels: LevelInfo[];
  alphabet: string[];
  max_guesses: number;
  puzzle: StrandPuzzle | TubePuzzle;
  last: Last | null;
  summary: Record<string, number>;
}

const W = 700;
// Gray ("not in the hidden row") is the kit's muted gray darkened toward its outline, so the white
// letter on it stays readable on the light stage in dark mode too (C.muted alone turns pale there).
const GRAY = `color-mix(in srgb, ${C.muted} 60%, ${C.outline})`;
const COLOR: Record<Color, string> = { green: C.good, yellow: C.warn, gray: GRAY };
const MARK: Record<Color, string> = { green: "✓", yellow: "~", gray: "×" };
const PERCENTS = ["0", "25", "50", "75", "100"];

const prime = (end: string | null | undefined) => (end ? end.replace(/'/g, "′") : "?");
const dirText = (direction: string) => direction.split("-").map(prime).join("→");
const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;
const written = (bases: string, ends: string[]) => `${prime(ends[0])}-${bases}-${prime(ends[1])}`;

function percentsText(answer: Last["answer"]): string {
  if (answer === null || answer === undefined) return "nothing";
  if (typeof answer === "string") return answer;
  return Object.entries(answer)
    .filter(([, v]) => v > 0)
    .map(([k, v]) => `${v}% ${k}`)
    .join(", ");
}

// --------------------------------------------------------------------------- strand board pieces

interface Geo {
  step: number;
  tile: number;
  endW: number;
  x0: number;
  tilesX: number;
  rightX: number;
  stripRight: number;
}

// The strand board keeps a full-size slot for every guess from the start (a guess line over its
// complementary row), so it fills the frame's height and doesn't grow as guesses are made.
const TOP = 38;
const GUESS_H = 32;
const ROW_H = 40;
const SLOT = GUESS_H + 2 + ROW_H + 4;
const slotTop = (k: number) => TOP + k * SLOT;
const RIVAL_X = 572;

function geometry(length: number): Geo {
  const step = Math.min(52, Math.floor(443 / length));
  const endW = 36;
  const x0 = 16;
  const tilesX = x0 + endW + 6;
  const rightX = tilesX + length * step + 1;
  return { step, tile: step - 5, endW, x0, tilesX, rightX, stripRight: rightX + endW };
}

function EndBox({ x, y, h, w, end, editable, onClick, label }: { x: number; y: number; h: number; w: number; end: string | null; editable: boolean; onClick?: () => void; label: string }) {
  const body = (
    <>
      <rect className={editable ? "k-hit" : undefined} x={x} y={y} width={w} height={h} rx={8} fill={editable ? C.tile : C.tileAlt} stroke={C.tileLine} strokeWidth={1.5} strokeDasharray={editable && !end ? "4 3" : undefined} />
      <text x={x + w / 2} y={y + h / 2 + 6} textAnchor="middle" fontSize={16} fontWeight={800}>
        {prime(end)}
      </text>
    </>
  );
  return editable ? (
    <Target label={label} onSelect={onClick}>
      {body}
    </Target>
  ) : (
    body
  );
}

/** One strand drawn as a row of base tiles between its two end labels. */
function StrandLine({
  geo,
  y,
  h,
  bases,
  ends,
  colors,
  fill,
  cursor,
  bad,
  onTile,
  onEnd,
  endsEditable,
  name,
}: {
  geo: Geo;
  y: number;
  h: number;
  bases: string[];
  ends: (string | null)[];
  colors?: Color[] | null;
  fill: string;
  cursor?: number | null;
  bad?: number | null;
  onTile?: (i: number) => void;
  onEnd?: (side: 0 | 1) => void;
  endsEditable?: boolean;
  name: string;
}) {
  const size = h >= ROW_H ? 22 : 20;
  return (
    <g>
      <EndBox x={geo.x0} y={y} h={h} w={geo.endW} end={ends[0]} editable={!!endsEditable} onClick={() => onEnd?.(0)} label={`${name}: left end label`} />
      {bases.map((b, i) => {
        const x = geo.tilesX + i * geo.step;
        const col = colors?.[i];
        const stroke = bad === i ? C.bad : C.tileLine;
        const tile = (
          <>
            <rect className={onTile ? "k-hit" : undefined} x={x} y={y} width={geo.tile} height={h} rx={6} fill={col ? COLOR[col] : fill} stroke={stroke} strokeWidth={bad === i ? 3 : 1.2} />
            <text x={x + geo.tile / 2} y={y + (col ? 23 : h / 2 + size * 0.36)} textAnchor="middle" fontSize={size} fontWeight={800} style={col ? { fill: "#fff" } : undefined}>
              {b}
            </text>
            {col && (
              <text x={x + geo.tile / 2} y={y + h - 4} textAnchor="middle" fontSize={13} fontWeight={800} style={{ fill: "#fff" }}>
                {MARK[col]}
              </text>
            )}
          </>
        );
        return onTile ? (
          <Target key={i} label={`${name}, position ${i + 1}${b ? `: ${b}` : ""}`} selected={cursor === i} onSelect={() => onTile(i)}>
            {tile}
          </Target>
        ) : (
          <g key={i}>{tile}</g>
        );
      })}
      <EndBox x={geo.rightX} y={y} h={h} w={geo.endW} end={ends[1]} editable={!!endsEditable} onClick={() => onEnd?.(1)} label={`${name}: right end label`} />
    </g>
  );
}

/** The rival's own strand: its feedback colors only (never its bases), one row beside each of your guesses, with counts. */
function RivalColumn({ p, max }: { p: StrandPuzzle; max: number }) {
  const x = RIVAL_X;
  const sq = Math.max(6, Math.min(13, Math.floor(118 / p.length) - 1));
  const used = p.rival.rows.length;
  const statusY = used ? slotTop(used - 1) + 10 + sq + 38 : slotTop(0) + 10 + sq + 18;
  return (
    <g>
      <circle cx={x + 6} cy={21} r={6} fill={C.opponent} />
      <text x={x + 18} y={26} fontSize={16} fontWeight={800}>
        Rival
      </text>
      {Array.from({ length: max }, (_, j) => {
        const colors = p.rival.rows[j];
        const y = slotTop(j) + 10;
        const count = (c: Color) => (colors ? colors.filter((v) => v === c).length : 0);
        return (
          <g key={j}>
            {Array.from({ length: p.length }, (_, i) => (
              <rect
                key={i}
                x={x + i * (sq + 1)}
                y={y}
                width={sq}
                height={sq}
                rx={2}
                fill={colors ? COLOR[colors[i]] : "none"}
                stroke={colors ? "none" : C.tileLine}
                strokeDasharray={colors ? undefined : "2 2"}
              />
            ))}
            {colors && (
              <text x={x} y={y + sq + 18} fontSize={13} className="k-light">
                {`${j + 1}.  ✓${count("green")}  ~${count("yellow")}  ×${count("gray")}`}
              </text>
            )}
          </g>
        );
      })}
      <text x={x} y={statusY} fontSize={14} fontWeight={800} style={p.rival.cracked ? { fill: C.opponent } : undefined}>
        {p.rival.cracked ? `Cracked in ${p.rival.rows.length} ✓` : p.rival.done ? "Out of guesses" : "Still guessing"}
      </text>
    </g>
  );
}

// --------------------------------------------------------------------------- strand round

function StrandPlay({ view, act, busy, error, state, p }: GameProps & { state: State; p: StrandPuzzle }) {
  const L = p.length;
  const pending = p.pending;
  const pendingRow = pending ? p.rows[p.rows.length - 1] : null;
  const empty = () => Array.from({ length: L }, () => "");
  const [guess, setGuess] = useState<string[]>(() => (pendingRow?.guess ? pendingRow.guess.split("") : empty()));
  const [row, setRow] = useState<string[]>(() => (pending ? pending.last_row.split("") : empty()));
  const [ends, setEnds] = useState<(string | null)[]>(() => (pending?.last_ends ? [...pending.last_ends] : [null, null]));
  const [cursor, setCursor] = useState<{ line: "guess" | "row"; i: number }>(() =>
    pending ? { line: "row", i: pending.mismatch ? pending.mismatch.position - 1 : 0 } : { line: "guess", i: 0 },
  );
  const geo = geometry(L);
  const given = p.given_ends;
  const rowEnds = given ?? ends;
  const ready = guess.every(Boolean) && row.every(Boolean) && rowEnds.every(Boolean);
  const active = !view.over && !busy;

  function put(base: string) {
    if (cursor.line === "guess" && !pending) {
      const next = [...guess];
      next[cursor.i] = base;
      setGuess(next);
      setCursor(cursor.i + 1 < L ? { line: "guess", i: cursor.i + 1 } : { line: "row", i: Math.max(0, row.findIndex((b) => !b)) });
    } else {
      const next = [...row];
      next[cursor.i] = base;
      setRow(next);
      setCursor({ line: "row", i: Math.min(L - 1, cursor.i + 1) });
    }
  }

  function erase() {
    const lineBases = cursor.line === "guess" ? guess : row;
    const set = cursor.line === "guess" ? setGuess : setRow;
    if (lineBases[cursor.i]) {
      const next = [...lineBases];
      next[cursor.i] = "";
      set(next);
    } else if (cursor.i > 0) {
      const next = [...lineBases];
      next[cursor.i - 1] = "";
      set(next);
      setCursor({ line: cursor.line, i: cursor.i - 1 });
    } else if (cursor.line === "row" && !pending) {
      setCursor({ line: "guess", i: L - 1 });
    }
  }

  function flipEnd(side: 0 | 1) {
    const next = [...ends];
    next[side] = next[side] === "5'" ? "3'" : "5'";
    setEnds(next);
  }

  function submit() {
    if (!ready || !active) return;
    const labelled = given ? {} : { ends };
    act(pending ? { type: "fix", row: row.join(""), ...labelled } : { type: "guess", guess: guess.join(""), row: row.join(""), ...labelled });
  }

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      const key = e.key.toUpperCase();
      if (state.alphabet.includes(key)) {
        e.preventDefault();
        put(key);
      } else if (e.key === "Backspace") {
        e.preventDefault();
        erase();
      } else if (e.key === "ArrowLeft" && cursor.i > 0) setCursor({ ...cursor, i: cursor.i - 1 });
      else if (e.key === "ArrowRight" && cursor.i < L - 1) setCursor({ ...cursor, i: cursor.i + 1 });
      else if (e.key === "Enter" && ready) submit();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  // ---- the board: settled rows, the row being built, and empty slots for the guesses left
  const latest = p.rows.length ? p.rows[p.rows.length - 1].violation : null;
  const settled = p.rows.filter((r) => r.colors);
  const pieces: ReactElement[] = [];
  settled.forEach((r, k) => {
    const top = slotTop(k);
    let y = top;
    if (r.guess) {
      pieces.push(<StrandLine key={`g${k}`} geo={geo} y={y} h={GUESS_H} bases={r.guess.split("")} ends={r.guess_ends} fill={C.tile} name={`Guess ${k + 1}`} />);
    } else {
      pieces.push(
        <text key={`f${k}`} x={geo.tilesX} y={y + 21} fontSize={14} className="k-light">
          {`Guess ${k + 1} folded away`}
        </text>,
      );
    }
    y += GUESS_H + 2;
    pieces.push(
      <StrandLine key={`c${k}`} geo={geo} y={y} h={ROW_H} bases={(r.complement ?? "").split("")} ends={r.complement_ends ?? [null, null]} colors={r.colors} fill={C.tileAlt} name={`Complementary row ${k + 1}`} />,
    );
    pieces.push(
      <text key={`t${k}`} x={geo.stripRight + 6} y={y + ROW_H / 2 + 6} fontSize={17} fontWeight={800} style={{ fill: r.first_try ? C.good : C.bad }}>
        {r.first_try ? "✓" : "✗"}
      </text>,
    );
    if (latest && latest.row === k + 1 && r.guess) {
      const cx = geo.tilesX + (latest.position - 1) * geo.step + geo.tile / 2;
      pieces.push(
        <g key={`v${k}`}>
          <rect x={cx - geo.tile / 2 - 2} y={top - 2} width={geo.tile + 4} height={y + ROW_H - top + 4} rx={8} fill="none" stroke={C.bad} strokeWidth={3} />
        </g>,
      );
    }
  });
  const drafting = !view.over && settled.length < state.max_guesses;
  if (drafting) {
    let y = slotTop(settled.length);
    pieces.push(
      <StrandLine
        key="draft-guess"
        geo={geo}
        y={y}
        h={GUESS_H}
        bases={guess}
        ends={p.direction.split("-")}
        fill={C.tile}
        cursor={cursor.line === "guess" && !pending ? cursor.i : null}
        onTile={pending ? undefined : (i) => setCursor({ line: "guess", i })}
        name="Your guess"
      />,
    );
    y += GUESS_H + 2;
    pieces.push(
      <StrandLine
        key="draft-row"
        geo={geo}
        y={y}
        h={ROW_H}
        bases={row}
        ends={rowEnds}
        fill={C.tile}
        cursor={cursor.line === "row" ? cursor.i : null}
        bad={pending?.mismatch ? pending.mismatch.position - 1 : null}
        onTile={(i) => setCursor({ line: "row", i })}
        onEnd={flipEnd}
        endsEditable={!given}
        name="Your complementary row"
      />,
    );
  }
  // The guesses still to come: one dashed slot each, numbered.
  for (let k = settled.length + (drafting ? 1 : 0); k < state.max_guesses; k++) {
    const top = slotTop(k);
    pieces.push(
      <g key={`e${k}`}>
        <text x={geo.x0 + geo.endW / 2} y={top + (GUESS_H + ROW_H) / 2 + 6} textAnchor="middle" fontSize={15} className="k-light">
          {k + 1}
        </text>
        <rect x={geo.tilesX} y={top + 2} width={L * geo.step - 5} height={GUESS_H + ROW_H - 2} rx={8} fill="none" stroke={C.tileLine} strokeWidth={1.5} strokeDasharray="6 5" />
      </g>,
    );
  }
  const height = slotTop(state.max_guesses) + 2;

  const board = (
    <Board width={W} height={height} label={`Strand ${p.number}: guesses and complementary rows`}>
      <text x={16} y={26} fontSize={16} fontWeight={800}>
        {`Strand ${p.number} · ${L} bases · written ${dirText(p.direction)}`}
      </text>
      {pieces}
      <RivalColumn p={p} max={state.max_guesses} />
    </Board>
  );

  const mismatch = pending?.mismatch;
  const instruction = pending
    ? mismatch
      ? `Position ${mismatch.position} is mispaired: ${mismatch.base} pairs with ${mismatch.pairs_with}. Check the rest of the row too, then click Fix row.`
      : "The bases are right. Check the end labels, then click Fix row."
    : `Type a guess (${dirText(p.direction)}), then build its complementary row underneath${given ? "." : " and click its ends to label them 5′ or 3′."}`;

  const side = (
    <Panel title={pending ? "Fix the row" : `Guess ${p.guesses + 1} of ${state.max_guesses}`} note={`Level ${state.level.number}`}>
      <div style={{ display: "grid", gap: 10 }}>
        <p className="k-small k-muted" style={{ margin: 0 }}>
          {state.level.goal}
        </p>
        <p style={{ margin: 0 }}>{instruction}</p>
        <Row>
          {state.alphabet.map((b) => (
            <button key={b} className="ghost small" onClick={() => put(b)} disabled={!active}>
              {b}
            </button>
          ))}
          <button className="ghost small" onClick={erase} disabled={!active} aria-label="Erase">
            ⌫
          </button>
        </Row>
        <Row>
          <button className="big" onClick={submit} disabled={!ready || !active}>
            {busy ? "…" : pending ? "Fix row" : "Check row"}
          </button>
          {pending && (
            <button className="ghost" onClick={() => act({ type: "show_row" })} disabled={!active}>
              Show the row
            </button>
          )}
        </Row>
        <div>
          <div className="k-small k-muted">Complement bases so far</div>
          <Row style={{ marginTop: 4 }}>
            {state.alphabet.map((b) => {
              const t = p.tracker[b];
              return (
                <span
                  key={b}
                  className="k-swatch"
                  title={t ?? "not seen yet"}
                  style={{ minWidth: 38, height: 22, borderRadius: 11, fontSize: "0.8rem", background: t ? COLOR[t] : "transparent", color: t ? "#fff" : C.ink, border: `1px solid ${C.line}` }}
                >
                  {b} {t ? MARK[t] : "?"}
                </span>
              );
            })}
          </Row>
        </div>
      </div>
    </Panel>
  );
  const legend = (
    <Legend
      items={[
        { label: "Right base, right place", color: C.good, symbol: "✓" },
        { label: "In the hidden row, elsewhere", color: C.warn, symbol: "~" },
        { label: "Not in the hidden row", color: C.muted, symbol: "×" },
        { label: "Your row right first try", color: C.good, symbol: "✓" },
      ]}
    />
  );

  return <Layout view={view} act={act} busy={busy} error={error} state={state} board={board} side={side} legend={legend} />;
}

// --------------------------------------------------------------------------- replication round

type StrandMark = "H" | "L" | null;

function TubePlay({ view, act, busy, error, state, p }: GameProps & { state: State; p: TubePuzzle }) {
  const [marks, setMarks] = useState<Record<string, StrandMark>>({});
  const [numerator, setNumerator] = useState("");
  const [denominator, setDenominator] = useState("");
  const [percents, setPercents] = useState<Record<string, number>>(() => Object.fromEntries(p.positions.map((k) => [k, 0])));
  const [picked, setPicked] = useState<string | null>(null);
  const [cer, setCer] = useState(emptyReasoning);
  const active = !view.over && !busy;
  const bands = p.ask === "band_percent";
  const total = Object.values(percents).reduce((a, b) => a + b, 0);
  const n = Number(numerator);
  const d = Number(denominator);
  const fractionOk = numerator !== "" && denominator !== "" && Number.isInteger(n) && Number.isInteger(d) && d >= 1 && n >= 0 && n <= d;
  const ready = (bands ? total === 100 : fractionOk) && reasoningReady(view, cer);
  const started = bands ? total > 0 : numerator !== "" || denominator !== "";

  function cycle(key: string) {
    const now = marks[key] ?? null;
    setMarks({ ...marks, [key]: now === null ? "H" : now === "H" ? "L" : null });
  }

  function commit() {
    if (!ready || !active) return;
    act(withReasoning(view, bands ? { type: "tube", percents } : { type: "commit", numerator: n, denominator: d }, cer));
  }

  // The sorting sketch: one row per generation, 2^k double helices in row k. Ungraded and kept
  // on this screen only: the student marks each new strand heavy or light.
  const gens = p.rounds + 1;
  const rowH = Math.min(150, Math.floor(420 / gens));
  const areaX = 92;
  const areaW = 360;
  const heavy = category(0);
  const light = category(4);
  const sketch: ReactElement[] = [];
  for (let k = 0; k < gens; k++) {
    const y = 64 + k * rowH;
    const count = 2 ** k;
    const spacing = areaW / count;
    const w = Math.max(6, Math.min(22, spacing * 0.28));
    const gap = Math.max(3, w * 0.5);
    const h = Math.max(30, rowH - 40);
    sketch.push(
      <text key={`l${k}`} x={16} y={y + h / 2 + 5} fontSize={13} className="k-light">
        {k === 0 ? "Start" : `Round ${k}`}
      </text>,
    );
    for (let j = 0; j < count; j++) {
      const cx = areaX + spacing * (j + 0.5);
      [0, 1].forEach((s) => {
        const x = s === 0 ? cx - gap / 2 - w : cx + gap / 2;
        if (k === 0) {
          sketch.push(<rect key={`s${k}-${j}-${s}`} x={x} y={y} width={w} height={h} rx={w / 2} fill={heavy} stroke={C.outline} strokeWidth={1} />);
          return;
        }
        const key = `${k}-${j}-${s}`;
        const mark = marks[key] ?? null;
        sketch.push(
          <Target key={`s${key}`} label={`Round ${k}, helix ${j + 1}, strand ${s + 1}: ${mark === "H" ? "heavy" : mark === "L" ? "light" : "not sorted"}`} onSelect={() => active && cycle(key)}>
            <rect
              className="k-hit"
              x={x}
              y={y}
              width={w}
              height={h}
              rx={w / 2}
              fill={mark === "H" ? heavy : mark === "L" ? C.tile : "transparent"}
              stroke={mark === "L" ? light : mark === "H" ? C.outline : C.tileLine}
              strokeWidth={mark === "L" ? 3 : 1.2}
              strokeDasharray={mark ? undefined : "3 3"}
            />
          </Target>,
        );
      });
    }
  }

  // The tube: light DNA bands high, heavy DNA bands low (the order of the positions list).
  const tubeX = 478;
  const tubeW = 84;
  const ys: Record<string, number> = { [p.positions[2]]: 170, [p.positions[1]]: 270, [p.positions[0]]: 370 };
  const tubeShape = (
    <path
      d={`M${tubeX} 60 L${tubeX} 430 Q${tubeX} 476 ${tubeX + tubeW / 2} 476 Q${tubeX + tubeW} 476 ${tubeX + tubeW} 430 L${tubeX + tubeW} 60`}
      fill={C.tile}
      stroke={C.tileLine}
      strokeWidth={2}
    />
  );
  const tubeMarks = p.positions.map((pos) => {
    const y = ys[pos];
    const pct = percents[pos] ?? 0;
    const thick = pct > 0 ? 4 + (pct / 100) * 18 : 0;
    const inner = (
      <>
        <rect className={bands ? "k-hit" : undefined} x={tubeX + 4} y={y - 24} width={tubeW - 8} height={48} rx={6} fill="transparent" stroke={bands ? C.tileLine : "none"} strokeDasharray="4 3" />
        {bands && pct > 0 && <rect x={tubeX + 8} y={y - thick / 2} width={tubeW - 16} height={thick} rx={3} fill={category(2)} />}
        {bands && pct > 0 && (
          <text x={tubeX + tubeW / 2} y={y - thick / 2 - 4} textAnchor="middle" fontSize={13} fontWeight={800}>
            {`${pct}%`}
          </text>
        )}
        {!bands && (
          <text x={tubeX + tubeW / 2} y={y + 5} textAnchor="middle" fontSize={14} className="k-light">
            ?
          </text>
        )}
      </>
    );
    return (
      <g key={pos}>
        <line x1={tubeX + tubeW + 4} x2={tubeX + tubeW + 12} y1={y} y2={y} stroke={C.tileLine} strokeWidth={2} />
        <text x={tubeX + tubeW + 16} y={y + 5} fontSize={14} fontWeight={700}>
          {pos}
        </text>
        {bands ? (
          <Target label={`${pos} position: ${pct}% of the DNA`} selected={picked === pos} onSelect={() => active && setPicked(pos)}>
            {inner}
          </Target>
        ) : (
          inner
        )}
      </g>
    );
  });

  const board = (
    <Board width={W} height={500} label={`Tube ${p.number}: ${p.model} model, ${plural(p.rounds, "round")} in ${p.moved_to}`}>
      <text x={16} y={29} fontSize={15} fontWeight={800}>
        {`Tube ${p.number} · ${p.model} model · ${plural(p.rounds, "round")} in ${p.moved_to}`}
      </text>
      <text x={16} y={50} fontSize={13} className="k-light">
        Sort the new strands if it helps (click: heavy, light, clear). Not graded.
      </text>
      {sketch}
      {tubeShape}
      {tubeMarks}
      <text x={tubeX + tubeW / 2} y={494} textAnchor="middle" fontSize={13} className="k-light">
        density gradient
      </text>
    </Board>
  );

  const side = (
    <Panel title={bands ? "Place the bands" : "Hybrid fraction"} note={`Level ${state.level.number}`}>
      <div style={{ display: "grid", gap: 10 }}>
        <p style={{ margin: 0 }}>
          DNA grown in <strong>{p.grown_in}</strong> moves to <strong>{p.moved_to}</strong> for <strong>{plural(p.rounds, "round")}</strong> of <strong>{p.model}</strong> replication.{" "}
          {bands ? "Click a position on the tube and set the percent of the DNA there." : "What fraction of the DNA is hybrid (at the intermediate position)?"}
        </p>
        {bands ? (
          <>
            {picked ? (
              <Choices
                label={`Percent of DNA at ${picked}`}
                options={PERCENTS.map((v) => ({ value: v, label: `${v}%` }))}
                value={String(percents[picked] ?? 0)}
                onChange={(v) => setPercents({ ...percents, [picked]: Number(v) })}
                disabled={!active}
              />
            ) : (
              <span className="k-small k-muted">Pick a position on the tube first.</span>
            )}
            <span className="k-small" style={{ color: total === 100 ? C.good : C.muted }}>
              Total {total}% {total === 100 ? "✓" : "(must be 100%)"}
            </span>
          </>
        ) : (
          <Row>
            <input aria-label="numerator" type="number" min={0} value={numerator} onChange={(e) => setNumerator(e.target.value)} style={{ width: 70, font: "inherit", padding: "6px 8px", borderRadius: 10, border: `1.5px solid ${C.line}`, background: C.panel2, color: C.ink }} />
            <strong>/</strong>
            <input aria-label="denominator" type="number" min={1} value={denominator} onChange={(e) => setDenominator(e.target.value)} style={{ width: 70, font: "inherit", padding: "6px 8px", borderRadius: 10, border: `1.5px solid ${C.line}`, background: C.panel2, color: C.ink }} />
          </Row>
        )}
        {started && <Reasoning view={view} value={cer} onChange={setCer} />}
        <Row>
          <button className="big" onClick={commit} disabled={!ready || !active}>
            {busy ? "…" : bands ? "Commit tube" : "Commit"}
          </button>
        </Row>

      </div>
    </Panel>
  );

  const legend = (
    <Legend
      items={[
        { label: `Heavy strand (${p.grown_in})`, color: heavy, symbol: "■" },
        { label: `Light strand (${p.moved_to}), outlined`, color: light, symbol: "□" },
        { label: "Not sorted yet (dashed)", color: C.muted, symbol: "?" },
        ...(bands ? [{ label: "Your band (thicker: more DNA)", color: category(2), symbol: "▬" }] : []),
      ]}
    />
  );

  return <Layout view={view} act={act} busy={busy} error={error} state={state} board={board} side={side} legend={legend} showLast={!started} />;
}

// --------------------------------------------------------------------------- shared layout

function LastResult({ view, state }: { view: EngineView; state: State }) {
  const last = state.last;
  const p = state.puzzle;
  const fresh = p.kind === "replication" || (p.kind === "strand" && p.guesses === 0);
  if (!last || last.abandoned || !fresh) return null;
  if (last.kind === "strand") {
    return (
      <Panel title="Last strand" note={last.bonus === "student" ? `bonus +${view.rules.round_bonus}` : undefined}>
        <p style={{ margin: 0 }}>
          It was <strong>{last.hidden?.replace(/'/g, "′")}</strong>.
        </p>
        <p className="k-small k-muted" style={{ margin: "4px 0 0" }}>
          You: {last.cracked ? `cracked in ${last.guesses}` : "not cracked"} · Rival: {last.rival_cracked ? `cracked in ${last.rival_guesses}` : "not cracked"}
        </p>
      </Panel>
    );
  }
  return (
    <Panel title="Last tube" note={`${last.model}, ${plural(last.rounds ?? 0, "round")}`}>
      <div style={{ display: "grid", gap: 4 }}>
        <span className="k-small">
          {last.ask === "hybrid_fraction" ? `You said ${last.answer}; the hybrid fraction is ${last.tube?.hybrid_fraction}.` : `You placed ${percentsText(last.answer)}.`}{" "}
          <strong style={{ color: last.correct ? C.good : C.bad }}>{last.correct ? "✓ right" : "✗ not quite"}</strong>
        </span>
        <span className="k-small">
          Tube: <strong>{percentsText(last.tube?.dna_percent ?? null)}</strong> ({plural(last.tube?.band_count ?? 0, "band")})
        </span>
        <span className="k-small k-muted">
          Rival said {percentsText(last.rival_answer)} {last.rival_correct ? "✓" : "✗"}
        </span>
      </div>
    </Panel>
  );
}

function LevelStrip({ state }: { state: State }) {
  return (
    <Row style={{ marginTop: 8 }}>
      <span className="k-muted k-small">Levels (✓ mastered):</span>
      {state.levels.map((l) => {
        const current = l.number === state.level.number;
        const color = l.mastered ? C.good : current ? C.accent : l.unlocked ? C.muted : "transparent";
        return (
          <span key={l.id} className="k-small" title={`${l.number}. ${l.name}: ${l.mastered ? "mastered" : l.unlocked ? "unlocked" : "locked"}`} style={{ display: "inline-flex", alignItems: "center", gap: 4, fontWeight: current ? 800 : 500 }}>
            <span className="k-swatch" style={{ background: color, minWidth: 18, height: 18, borderRadius: 9, color: l.unlocked || l.mastered ? "#fff" : C.muted, border: `1px solid ${C.line}` }}>
              {l.mastered ? "✓" : current ? "●" : l.number}
            </span>
            {current ? l.name : ""}
            {current && !l.mastered ? ` (${Math.min(l.streak, l.needed)}/${l.needed})` : ""}
          </span>
        );
      })}
    </Row>
  );
}

function coachLine(view: EngineView, state: State): { tone: "info" | "good" | "bad" | "warn"; text: string } {
  const p = state.puzzle;
  const mastered = lastEvent(view, { actor: "system", kind: "mastered" });
  const prefix = mastered && mastered.round === view.round - 1 ? `Level ${mastered.data.level} mastered! ` : "";
  const opened = state.level.opened ? " (opened by the teacher menu)" : state.level.review ? " (review)" : "";
  if (p.kind === "strand") {
    if (p.pending) {
      return { tone: "bad", text: `${prefix}Not yet: the row under guess ${p.rows.length} has a mistake. Fix it, or show the row.` };
    }
    const r = p.rows[p.rows.length - 1];
    if (r) {
      const v = r.violation;
      if (v) {
        const why = v.kind === "green" ? `position ${v.position} was green there, so the hidden strand has ${v.strand_base} there` : `${v.base} was gray there, so your row may hold no more ${v.base} than that row marked green or yellow`;
        return { tone: "warn", text: `${prefix}Your guess ignored row ${v.row} (unfolded and circled): ${why}.` };
      }
      if (r.first_try) return { tone: "good", text: `${prefix}Row right, +${view.rules.row_points}. Read the colors on the complementary row.` };
      if (r.how === "fixed") return { tone: "info", text: `${prefix}Row fixed. Read the colors on the complementary row.` };
      const ends = p.retry === "show" ? " The strands run in opposite directions, so the end under the guess's 5′ end is a 3′ end." : "";
      return { tone: "bad", text: `${prefix}Here is the right row: compare it with yours.${ends}` };
    }
  }
  const last = state.last;
  if (last && !last.abandoned) {
    if (last.kind === "strand") {
      const bonus = last.bonus === "student" ? ` You win the bonus, +${view.rules.round_bonus}.` : last.bonus === "opponent" ? " The rival wins the bonus." : "";
      return {
        tone: last.cracked ? "good" : "bad",
        text: `${prefix}${last.cracked ? `Cracked in ${last.guesses}!` : "Not cracked."}${bonus} Now: level ${state.level.number}, ${state.level.name}${opened}.`,
      };
    }
    return {
      tone: last.correct ? "good" : "bad",
      text: `${prefix}${last.correct ? `Right! +${view.rules.replication_points}.` : "Not quite: compare your answer with the tube."} Now: level ${state.level.number}, ${state.level.name}${opened}.`,
    };
  }
  return { tone: "info", text: `${prefix}Level ${state.level.number}, ${state.level.name}${opened}. ${p.kind === "strand" ? "Type a guess, then build its complementary row." : "Make your prediction for the tube."}` };
}

function Layout({
  view,
  act,
  busy,
  error,
  state,
  board,
  side,
  legend,
  showLast = true,
}: {
  view: EngineView;
  act: GameProps["act"];
  busy: boolean;
  error: string | null;
  state: State;
  board: ReactElement;
  side: ReactElement;
  legend: ReactElement;
  showLast?: boolean;
}) {
  const [open, setOpen] = useState<string>("");
  const p = state.puzzle;
  const mastered = state.levels.filter((l) => l.mastered).length;
  const move = coachLine(view, state);
  const rivalStat = p.kind === "strand" ? (p.rival.cracked ? "cracked ✓" : `${p.rival.rows.length} ${p.rival.rows.length === 1 ? "guess" : "guesses"}`) : "on the tube";
  const others = state.levels.filter((l) => l.number !== state.level.number);
  return (
    <Screen
      hud={
        <Hud
          view={view}
          title="Helixle"
          student={`Level ${state.level.number}${state.level.opened ? " (opened)" : ""}`}
          opponent={rivalStat}
          progress={[{ label: `Mastered ${mastered}/${state.levels.length}`, value: mastered, max: state.levels.length }]}
        />
      }
      coach={
        <>
          <ErrorNote error={error} />
          <Coach tone={move.tone}>{move.text}</Coach>
        </>
      }
      board={
        <Panel title={`Level ${state.level.number} · ${state.level.name}`} note={state.level.opened ? "opened (practice)" : state.level.review ? "review" : undefined}>
          {board}
          {legend}
          <LevelStrip state={state} />
        </Panel>
      }
      side={
        <>
          {side}
          {showLast && <LastResult view={view} state={state} />}
          <Row>
            <button className="ghost" onClick={() => act({ type: "pass" })} disabled={busy}>
              Pass this round
            </button>
            <span className="k-small k-muted">Teacher:</span>
            <select aria-label="Level to open" value={open} onChange={(e) => setOpen(e.target.value)} style={{ font: "inherit", borderRadius: 10, padding: "4px 6px", background: C.panel2, color: C.ink, border: `1px solid ${C.line}` }}>
              <option value="">level…</option>
              {others.map((l) => (
                <option key={l.number} value={String(l.number)}>
                  {l.number}. {l.name}
                </option>
              ))}
            </select>
            <button className="ghost small" disabled={busy || !open} onClick={() => act({ type: "open_level", level: Number(open) })}>
              Open level
            </button>
          </Row>
        </>
      }
    />
  );
}

// --------------------------------------------------------------------------- the season (game over)

/** The season at game over, on the board: each skill as a bar with its count, then every level as a card. */
function SeasonBoard({ state }: { state: State }) {
  const s = state.summary;
  const skills: [string, number, number][] = [
    ["Complementary rows right on the first try", s.rows_first_try, s.rows],
    ["Later guesses that kept the translated feedback", s.translated_ok, s.translated],
    ["Replication predictions right", s.replication_right, s.replication],
    ["Strands cracked", s.cracked, s.strands],
  ];
  const barW = 520;
  const levelsTop = 24 + skills.length * 74 + 30;
  const n = Math.max(1, state.levels.length);
  const gap = 10;
  const cardW = (W - 32 - gap * (n - 1)) / n;
  const cardH = 120;
  const height = levelsTop + 14 + cardH + 14;
  return (
    <Board width={W} height={height} label="Your season: skills and levels">
      {skills.map(([label, got, of], k) => {
        const y = 24 + k * 74;
        const share = of > 0 ? Math.max(0, Math.min(1, (got ?? 0) / of)) : 0;
        return (
          <g key={label}>
            <text x={16} y={y + 18} fontSize={16} fontWeight={800}>
              {label}
            </text>
            <rect x={16} y={y + 30} width={barW} height={28} rx={8} fill={C.tile} stroke={C.tileLine} strokeWidth={1.5} />
            {share > 0 && <rect x={16} y={y + 30} width={Math.max(16, barW * share)} height={28} rx={8} fill={C.good} />}
            <text x={W - 16} y={y + 52} textAnchor="end" fontSize={24} fontWeight={800}>
              {`${got ?? 0} of ${of ?? 0}`}
            </text>
          </g>
        );
      })}
      <text x={16} y={levelsTop} fontSize={16} fontWeight={800}>
        Levels
      </text>
      {state.levels.map((l, i) => {
        const x = 16 + i * (cardW + gap);
        const y = levelsTop + 14;
        const status = l.mastered ? "✓ mastered" : l.unlocked ? "unlocked" : "locked";
        return (
          <g key={l.id}>
            <rect x={x} y={y} width={cardW} height={cardH} rx={10} fill={l.unlocked || l.mastered ? C.tile : C.tileAlt} stroke={l.mastered ? C.good : C.tileLine} strokeWidth={l.mastered ? 3 : 1.5} strokeDasharray={l.unlocked || l.mastered ? undefined : "5 4"} />
            <circle cx={x + 20} cy={y + 22} r={12} fill={l.mastered ? C.good : C.tileAlt} stroke={l.mastered ? "none" : C.tileLine} />
            <text x={x + 20} y={y + 27} textAnchor="middle" fontSize={14} fontWeight={800} style={l.mastered ? { fill: "#fff" } : undefined}>
              {l.mastered ? "✓" : l.number}
            </text>
            <TextLines x={x + 10} y={y + 52} text={l.name} max={Math.max(6, Math.floor((cardW - 20) / (14 * 0.58)))} size={14} weight={700} lineHeight={16} />
            <text x={x + 10} y={y + cardH - 10} fontSize={13} fontWeight={800} className={l.mastered ? undefined : "k-light"} style={l.mastered ? { fill: C.good } : undefined}>
              {status}
            </text>
          </g>
        );
      })}
    </Board>
  );
}

// --------------------------------------------------------------------------- the game

export default function Game({ view, act, busy, error, passage }: GameProps) {
  const state = view.state as State;
  if (view.over) {
    const mastered = state.levels.filter((l) => l.mastered);
    return (
      <Screen
        hud={<Hud view={view} title="Helixle" student={`${plural(mastered.length, "level")} mastered`} opponent="season over" />}
        coach={<ErrorNote error={error} />}
        board={
          <Panel title="Your season" note="what you showed, apart from points">
            <SeasonBoard state={state} />
            <Legend
              items={[
                { label: "Share right", color: C.good, symbol: "▬" },
                { label: "Level mastered", color: C.good, symbol: "✓" },
                { label: "Level locked (dashed)", color: C.muted, symbol: "–" },
              ]}
            />
          </Panel>
        }
        side={
          <GameOver view={view}>
            <div style={{ display: "grid", gap: 8, marginTop: 14, textAlign: "left" }}>
              <strong>Levels mastered</strong>
              {mastered.length ? (
                mastered.map((l) => (
                  <span key={l.id} style={{ display: "flex", alignItems: "center", gap: 8 }}>
                    <span className="k-swatch" style={{ background: C.good, minWidth: 22, height: 22, borderRadius: 11, color: "#fff" }}>
                      ✓
                    </span>
                    {l.number}. {l.name}
                  </span>
                ))
              ) : (
                <span className="k-muted">none</span>
              )}
            </div>
          </GameOver>
        }
      />
    );
  }
  const p = state.puzzle;
  const props = { view, act, busy, error, passage, state };
  if (p.kind === "strand") {
    return <StrandPlay key={`${p.id}:${p.rows.length}:${p.pending?.tries ?? 0}`} {...props} p={p} />;
  }
  return <TubePlay key={p.id} {...props} p={p} />;
}
