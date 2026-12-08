// The screen kit: the app's look (web/src/styles.css), as pieces a generated engine's
// ui/Game.tsx builds with.
//
//   import { Screen, Hud, Panel, Board, Target, Creature, Choices, Reasoning, ... } from "./kit";
//
// Styles are in kit.css (main.tsx imports it for every screen). Colors are CSS variables, so a
// screen works in light and dark: use C.student, C.opponent, category(i), never a hex color.
// The board's stage stays light in dark mode: draw on it with C.tile,
// C.tileAlt and C.tileLine, and its text stays dark; C.panel and C.line are for HTML panels.
// Nothing here knows a subject: a screen maps its own state onto these pieces (a phenotype onto
// a Creature's look, a card onto a Target), and it never works out an answer.

import { useCallback, useId, useRef, useState, type CSSProperties, type KeyboardEvent, type ReactNode } from "react";
import type { EngineView } from "./bridge";

/** The theme's colors, as CSS variables (they follow light and dark mode). */
export const C = {
  student: "var(--student)",
  studentSoft: "var(--student-soft)",
  opponent: "var(--opponent)",
  opponentSoft: "var(--opponent-soft)",
  good: "var(--good)",
  goodSoft: "var(--good-soft)",
  bad: "var(--bad)",
  badSoft: "var(--bad-soft)",
  warn: "var(--warn)",
  warnSoft: "var(--warn-soft)",
  accent: "var(--accent)",
  ink: "var(--ink)",
  muted: "var(--muted)",
  line: "var(--line)",
  panel: "var(--panel)",
  panel2: "var(--panel-2)",
  stage: "var(--stage)",
  /** Fills and lines for things drawn on the board: they stay light in dark mode, like the stage. */
  tile: "var(--tile)",
  tileAlt: "var(--tile-alt)",
  tileLine: "var(--tile-line)",
  outline: "var(--outline)",
} as const;

/** The topic palette's names, in the order core/topic_colors.py hands them out (kit.css --topic-<name>). */
export const PALETTE = ["amber", "teal", "violet", "pink", "sky", "olive", "lime", "cyan", "plum", "forest", "gold", "brown"] as const;

/** One color per category of content that isn't a topic (a kind of card, a gene): category(0) ... category(11), then repeats.
 * For the section's topics use topicColor, so a topic has the same color in every game. */
export function category(index: number): string {
  return `var(--topic-${PALETTE[((index % PALETTE.length) + PALETTE.length) % PALETTE.length]})`;
}

/**
 * The color of one of the section's topics (a concept id), the same in every game: the view's topics
 * dictionary gives each concept its own palette color. Use it for anything that belongs to a topic
 * (a zone, a card's band, a legend entry); an id the dictionary doesn't know gets a steady color of its own.
 */
export function topicColor(view: EngineView, concept: string): string {
  const named = view.topics?.[concept]?.color;
  if (named && (PALETTE as readonly string[]).includes(named)) return `var(--topic-${named})`;
  let h = 0;
  for (const ch of concept) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  return category(h);
}

/** The name of one of the section's topics, from the view's topics dictionary. */
export function topicName(view: EngineView, concept: string): string {
  return view.topics?.[concept]?.name ?? concept;
}

export type Side = "student" | "opponent";
export type Tone = "info" | "good" | "bad" | "warn";

// --------------------------------------------------------------------------- layout

/** The whole screen: the HUD, an optional coach line, then the board beside one side panel. */
export function Screen({ hud, coach, board, side, children }: { hud?: ReactNode; coach?: ReactNode; board?: ReactNode; side?: ReactNode; children?: ReactNode }) {
  return (
    <div className="k-screen">
      {hud}
      {coach}
      {(board || side) && (
        <div className="k-main">
          <div className="k-stack">{board}</div>
          <div className="k-stack">{side}</div>
        </div>
      )}
      {children}
    </div>
  );
}

/** A card-like panel with a title and an optional note on the right. */
export function Panel({ title, note, children, style }: { title?: ReactNode; note?: ReactNode; children?: ReactNode; style?: CSSProperties }) {
  return (
    <section className="k-panel" style={style}>
      {(title || note) && (
        <div className="k-panel-head">
          {title && <h2>{title}</h2>}
          {note && <span className="k-muted">{note}</span>}
        </div>
      )}
      {children}
    </section>
  );
}

/** A row of controls that wraps. */
export function Row({ children, style }: { children?: ReactNode; style?: CSSProperties }) {
  return (
    <div className="k-row" style={style}>
      {children}
    </div>
  );
}

// --------------------------------------------------------------------------- the HUD

function Player({ side, name, score, stats }: { side: Side; name: string; score: number; stats?: ReactNode }) {
  return (
    <div className={`k-player ${side}`}>
      <span className="k-avatar" aria-hidden>
        {side === "student" ? "You" : "AI"}
      </span>
      <span className="k-player-info">
        <strong>{name}</strong>
        {stats && <span>{stats}</span>}
      </span>
      <span className="k-player-score" aria-label={`${name}: ${score} points`}>
        {score}
      </span>
    </div>
  );
}

/** A progress meter (value out of max). */
export function Meter({ value, max, tone }: { value: number; max: number; tone?: "good" }) {
  const width = max > 0 ? Math.max(0, Math.min(1, value / max)) * 100 : 0;
  return (
    <div className={`k-meter${tone ? ` ${tone}` : ""}`} role="progressbar" aria-valuenow={value} aria-valuemin={0} aria-valuemax={max}>
      <span style={{ width: `${width}%` }} />
    </div>
  );
}

/**
 * The top bar, one slim line: both players with their scores, and the round. `student` and
 * `opponent` add a short line of stats under each name; `progress` adds meters (a level, a
 * track) beside the round. The play page above the screen already shows the game's name and
 * section, so the HUD doesn't: `title` only names the screen for screen readers.
 */
export function Hud({
  view,
  title,
  student,
  opponent,
  progress = [],
}: {
  view: EngineView;
  title?: string;
  student?: ReactNode;
  opponent?: ReactNode;
  progress?: { label: ReactNode; value: number; max: number }[];
}) {
  const round = Math.min(view.round, view.rounds);
  return (
    <header className="k-hud" aria-label={title ? `${title}: scores and round` : "Scores and round"}>
      <div className="k-players">
        <Player side="student" name="You" score={view.scores.student} stats={student} />
        <span className="k-vs">vs</span>
        <Player side="opponent" name="Rival" score={view.scores.opponent} stats={opponent} />
      </div>
      <div className="k-progress">
        <div className="k-meter-row">
          <span>
            Round <strong>{round}</strong> / {view.rounds}
          </span>
          <Meter value={round} max={view.rounds} />
        </div>
        {progress.map((p, i) => (
          <div className="k-meter-row" key={i}>
            <span>{p.label}</span>
            <Meter value={p.value} max={p.max} tone="good" />
          </div>
        ))}
      </div>
    </header>
  );
}

// --------------------------------------------------------------------------- messages

/** One line telling the student what is happening: whose turn, what to do, the last result. */
export function Coach({ tone = "info", children }: { tone?: Tone; children?: ReactNode }) {
  return (
    <div className={`k-coach${tone === "info" ? "" : ` ${tone}`}`} role="status">
      {children}
    </div>
  );
}

/** The bridge's error, if any. */
export function ErrorNote({ error }: { error: string | null }) {
  return error ? (
    <Coach tone="bad">
      <span role="alert">{error}</span>
    </Coach>
  ) : null;
}

/** The end of the game: who won and the final score. */
export function GameOver({ view, children }: { view: EngineView; children?: ReactNode }) {
  const { student, opponent } = view.scores;
  const winner = view.winner ?? (student > opponent ? "student" : opponent > student ? "opponent" : "tie");
  const headline = winner === "student" ? "You win!" : winner === "opponent" ? "The rival wins" : "It's a tie";
  return (
    <Panel>
      <div className="k-over">
        <h2>{headline}</h2>
        <p className="k-muted" style={{ margin: 0 }}>
          Final score: you {student}, rival {opponent}
        </p>
        {children}
      </div>
    </Panel>
  );
}

/** The latest event that matches (newest first), for a "last move" line. */
export function lastEvent(view: EngineView, match: { actor?: string; kind?: string | string[] } = {}) {
  const kinds = match.kind === undefined ? null : Array.isArray(match.kind) ? match.kind : [match.kind];
  for (let i = view.events.length - 1; i >= 0; i--) {
    const e = view.events[i];
    if ((match.actor === undefined || e.actor === match.actor) && (!kinds || kinds.includes(e.kind))) return e;
  }
  return null;
}

// --------------------------------------------------------------------------- controls

/** A legend: every color or symbol on the board, with a short label. */
export function Legend({ items }: { items: { label: ReactNode; color?: string; symbol?: ReactNode }[] }) {
  return (
    <ul className="k-legend">
      {items.map((item, i) => (
        <li key={i}>
          <span className="k-swatch" style={{ background: item.color ?? C.muted }}>
            {item.symbol}
          </span>
          {item.label}
        </li>
      ))}
    </ul>
  );
}

/** Pill buttons for picking one option (an answer, a trait). */
export function Choices({
  options,
  value,
  onChange,
  disabled,
  label,
}: {
  options: (string | { value: string; label: ReactNode })[];
  value: string | null;
  onChange: (value: string) => void;
  disabled?: boolean;
  label?: string;
}) {
  return (
    <div className="k-chips" role="radiogroup" aria-label={label}>
      {options.map((o) => {
        const v = typeof o === "string" ? o : o.value;
        return (
          <button key={v} type="button" role="radio" aria-checked={value === v} className="k-chip" disabled={disabled} onClick={() => onChange(v)}>
            {typeof o === "string" ? o : o.label}
          </button>
        );
      })}
    </div>
  );
}

/** A selectable tile outside the board (a hand of cards, a list of choices). */
export function Card({ selected, disabled, onClick, label, children }: { selected?: boolean; disabled?: boolean; onClick?: () => void; label?: string; children?: ReactNode }) {
  return (
    <button type="button" className={`k-card${selected ? " selected" : ""}`} disabled={disabled} onClick={onClick} aria-pressed={selected} aria-label={label}>
      {children}
    </button>
  );
}

/**
 * A grid with row and column headers whose cells the student can fill (a Punnett square, a
 * table to complete). `cell(r, c)` says what each cell shows; give it onClick to make it a button.
 */
export function AnswerGrid({
  rows,
  cols,
  cell,
  corner,
  label,
  large,
  compact,
}: {
  rows: ReactNode[];
  cols: ReactNode[];
  cell: (row: number, col: number) => { content?: ReactNode; filled?: boolean; active?: boolean; onClick?: () => void; label?: string };
  corner?: ReactNode;
  label?: string;
  /** Bigger cells and headers, for a grid that is the main task on screen (a Punnett square to fill in). */
  large?: boolean;
  /** Smaller cells, for a read-only copy beside something else (the square while explaining it). */
  compact?: boolean;
}) {
  return (
    <table className={["k-grid", large && "large", compact && "compact"].filter(Boolean).join(" ")} aria-label={label}>
      <thead>
        <tr>
          <th>{corner}</th>
          {cols.map((c, i) => (
            <th key={i} scope="col">
              {c}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((r, ri) => (
          <tr key={ri}>
            <th scope="row">{r}</th>
            {cols.map((_, ci) => {
              const it = cell(ri, ci);
              return (
                <td key={ci} className={[it.filled && "filled", it.active && "active"].filter(Boolean).join(" ")}>
                  {it.onClick ? (
                    <button type="button" onClick={it.onClick} aria-label={it.label}>
                      {it.content}
                    </button>
                  ) : (
                    it.content
                  )}
                </td>
              );
            })}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** Claim, evidence and reasoning boxes, shown when the settings turn them on. */
export interface ReasoningValue {
  claim: string;
  evidence: string;
  reasoning: string;
}

export const emptyReasoning: ReasoningValue = { claim: "", evidence: "", reasoning: "" };

const CER_KEYS = ["claim", "evidence", "reasoning"] as const;

/** Whether a question asks for claim-evidence-reasoning: the settings turn CER on, and the engine asks for
 * it (engines tier it by level or difficulty). The turn's answer is view.cer.ask; an engine that asks
 * question by question says so in its own view_state, and the screen passes that as `asked`. */
export function reasoningAsked(view: EngineView, asked?: boolean): boolean {
  return view.cer.mode !== "off" && (asked ?? view.cer.ask !== false);
}

/** Whether the student may send the action: always, unless reasoning is asked for, mandatory and too short. */
export function reasoningReady(view: EngineView, value: ReasoningValue, asked?: boolean): boolean {
  return !reasoningAsked(view, asked) || view.cer.mode !== "mandatory" || CER_KEYS.every((k) => value[k].trim().length >= view.cer.min_chars);
}

/** The action with the student's reasoning attached, when this question asks for it. */
export function withReasoning(view: EngineView, action: Record<string, unknown>, value: ReasoningValue, asked?: boolean): Record<string, unknown> {
  return reasoningAsked(view, asked) ? { ...action, reasoning: value } : action;
}

/** The claim-evidence-reasoning boxes, shown only on questions that ask for them. */
export function Reasoning({ view, value, onChange, asked }: { view: EngineView; value: ReasoningValue; onChange: (value: ReasoningValue) => void; asked?: boolean }) {
  if (!reasoningAsked(view, asked)) return null;
  return (
    <div style={{ display: "grid", gap: 10 }}>
      {view.cer.prompt && <strong className="k-small">{view.cer.prompt}</strong>}
      <span className="k-muted k-small">
        {view.cer.mode === "mandatory" ? "Required" : "Optional"}: explain your thinking ({view.cer.min_chars}+ characters each, +{view.cer.bonus})
      </span>
      {CER_KEYS.map((k) => (
        <textarea key={k} placeholder={k[0].toUpperCase() + k.slice(1)} aria-label={k} value={value[k]} rows={2} onChange={(e) => onChange({ ...value, [k]: e.target.value })} />
      ))}
    </div>
  );
}

// --------------------------------------------------------------------------- the board (SVG)

/** The play area: an SVG drawn in its own coordinates (viewBox), scaled to the panel's width. */
export function Board({
  width,
  height,
  label,
  spaceRef,
  children,
}: {
  width: number;
  height: number;
  label: string;
  /** From useBoardSpace(), to lay the board out for the space it has on screen. */
  spaceRef?: (el: Element | null) => void;
  children?: ReactNode;
}) {
  return (
    <svg ref={spaceRef} className="k-board" viewBox={`0 0 ${width} ${height}`} role="group" aria-label={label}>
      {children}
    </svg>
  );
}

export interface BoardSpace {
  /** The board's size on screen, in px. */
  width: number;
  height: number;
}

/**
 * The board's size on screen, so a screen can lay its board out to fill it: pass `spaceRef` to
 * `<Board>`, then give the board coordinates of the same shape (for example a width of
 * `boardWidth(space, height)`). Until the board is measured, the space is 700 x 520.
 */
export function useBoardSpace(): [(el: Element | null) => void, BoardSpace] {
  const [space, setSpace] = useState<BoardSpace>({ width: 700, height: 520 });
  const observer = useRef<ResizeObserver | null>(null);
  const spaceRef = useCallback((el: Element | null) => {
    observer.current?.disconnect();
    observer.current = null;
    if (!el || typeof ResizeObserver === "undefined") return;
    observer.current = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      if (width < 1 || height < 1) return;
      setSpace((s) => (Math.abs(s.width - width) < 2 && Math.abs(s.height - height) < 2 ? s : { width, height }));
    });
    observer.current.observe(el);
  }, []);
  return [spaceRef, space];
}

/**
 * A board width (in board units) with the space's shape for a board `height` units tall, between
 * `min` and `max`: the board then fills the space edge to edge, and a wide space spreads the
 * board out instead of leaving empty table at the sides.
 */
export function boardWidth(space: BoardSpace, height: number, min = 700, max = 1500): number {
  return Math.round(Math.min(max, Math.max(min, (height * space.width) / space.height)));
}

export interface GridFit {
  cols: number;
  rows: number;
  /** The board's coordinates: give these to <Board>. */
  width: number;
  height: number;
  /** Each cell's width in board units (its height is the `row` asked for). */
  cell: number;
  /** The top-left corner of cell i, in board units. */
  at: (i: number) => { x: number; y: number };
}

/**
 * Lay `count` same-sized items (cards, spaces) out on the board in the number of columns that
 * shows them biggest in this space: one column in a narrow space, more in a wide one. Each item
 * is `row` units tall and between `minCell` and `maxCell` units wide.
 */
export function fitGrid(
  space: BoardSpace,
  count: number,
  { row, minCell, maxCell = minCell * 1.5, gap = 18, pad = 16, maxCols = 3 }: { row: number; minCell: number; maxCell?: number; gap?: number; pad?: number; maxCols?: number },
): GridFit {
  const n = Math.max(1, count);
  let best: (GridFit & { scale: number }) | null = null;
  for (let cols = 1; cols <= Math.min(maxCols, n); cols++) {
    const rows = Math.ceil(n / cols);
    const height = pad * 2 + rows * row + (rows - 1) * gap;
    const across = pad * 2 + (cols - 1) * gap;
    const width = Math.round(Math.min(across + cols * maxCell, Math.max(across + cols * minCell, (height * space.width) / space.height)));
    const scale = Math.min(space.width / width, space.height / height);
    if (!best || scale > best.scale * 1.02) {
      const cell = (width - across) / cols;
      best = { cols, rows, width, height, cell, scale, at: (i) => ({ x: pad + (i % cols) * (cell + gap), y: pad + Math.floor(i / cols) * (row + gap) }) };
    }
  }
  const { scale: _scale, ...fit } = best!;
  return fit;
}

/**
 * Something on the board the student can click (a space, a card, a piece). Give the shape that
 * should light up when selected the class "k-hit". Enter and Space work too.
 */
export function Target({
  selected,
  disabled,
  onSelect,
  label,
  children,
  transform,
}: {
  selected?: boolean;
  disabled?: boolean;
  onSelect?: () => void;
  label: string;
  children?: ReactNode;
  transform?: string;
}) {
  const act = () => !disabled && onSelect?.();
  return (
    <g
      className={`k-target${selected ? " selected" : ""}${disabled ? " disabled" : ""}`}
      transform={transform}
      role="button"
      aria-label={label}
      aria-pressed={selected}
      aria-disabled={disabled}
      tabIndex={disabled ? -1 : 0}
      onClick={act}
      onKeyDown={(e: KeyboardEvent) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          act();
        }
      }}
    >
      {children}
    </g>
  );
}

/** A round piece on the board for a player (or neutral), with a short label inside. */
export function Piece({ x, y, r = 14, side, label, title }: { x: number; y: number; r?: number; side?: Side; label?: string; title?: string }) {
  const fill = side === "student" ? C.student : side === "opponent" ? C.opponent : C.muted;
  return (
    <g className="k-piece" style={{ transform: `translate(${x}px, ${y}px)` }}>
      {title && <title>{title}</title>}
      <circle r={r} fill={fill} stroke="#fff" strokeWidth={2.5} />
      {label && (
        <text textAnchor="middle" dominantBaseline="central" fontSize={r * 0.85} fontWeight={800} style={{ fill: "#fff" }}>
          {label}
        </text>
      )}
    </g>
  );
}

/** A label on a rounded tag, for the board (a genotype, a name, a count). */
export function Tag({ x, y, text, color = C.tile, ink, size = 12 }: { x: number; y: number; text: string; color?: string; ink?: string; size?: number }) {
  const width = Math.max(24, text.length * size * 0.62 + 14);
  return (
    <g transform={`translate(${x} ${y})`}>
      <rect x={-width / 2} y={-size} width={width} height={size * 2} rx={size} fill={color} stroke={C.tileLine} />
      <text textAnchor="middle" dominantBaseline="central" fontSize={size} fontWeight={800} style={ink ? { fill: ink } : undefined}>
        {text}
      </text>
    </g>
  );
}

/** Words split into lines of at most `max` characters (a longer word gets a line of its own). */
export function wrapWords(text: string, max: number): string[] {
  const lines: string[] = [];
  for (const word of text.split(/\s+/).filter(Boolean)) {
    const last = lines[lines.length - 1];
    if (last !== undefined && last.length + 1 + word.length <= max) lines[lines.length - 1] = `${last} ${word}`;
    else lines.push(word);
  }
  return lines;
}

/**
 * Text on the board that wraps: SVG text never does, so anything from view.state (a name, a
 * question) goes through this. About `max` characters fit per line: width / (size * 0.58).
 * The first line's baseline is at y; each line adds lineHeight (default size * 1.25).
 */
export function TextLines({
  x,
  y,
  text,
  max,
  size = 14,
  weight,
  lineHeight,
  anchor = "start",
  className,
}: {
  x: number;
  y: number;
  text: string;
  max: number;
  size?: number;
  weight?: number;
  lineHeight?: number;
  anchor?: "start" | "middle" | "end";
  className?: string;
}) {
  const step = lineHeight ?? size * 1.25;
  return (
    <text x={x} y={y} fontSize={size} fontWeight={weight} textAnchor={anchor} className={className}>
      {wrapWords(text, max).map((line, i) => (
        <tspan key={i} x={x} dy={i === 0 ? 0 : step}>
          {line}
        </tspan>
      ))}
    </text>
  );
}

// --------------------------------------------------------------------------- creatures

export interface Look {
  /** Body color: a category(i) variable or one of a few named coats. */
  color?: string;
  /** Second color for the pattern; defaults to a darker shade. */
  marks?: string;
  pattern?: "plain" | "stripes" | "spots" | "patches";
  body?: "round" | "long" | "stocky";
  legs?: "short" | "long";
  tail?: "none" | "short" | "long" | "curly";
  ears?: "round" | "pointed" | "floppy" | "none";
  eye?: string;
}

/** Plain coat colors that read well on the stage in both themes. */
export const COATS = {
  sand: "#e3c08d",
  brown: "#a8714a",
  cream: "#f4e6c8",
  gray: "#9aa3ad",
  black: "#3a3330",
  white: "#fbfaf6",
  rust: "#d0743c",
  gold: "#e9b949",
} as const;

const BODY = { round: { rx: 30, ry: 20 }, long: { rx: 37, ry: 16 }, stocky: { rx: 32, ry: 24 } };
const PART = { body: 0, ears: 1, tail: 2, legs: 3, eye: 4 } as const;
export type CreaturePart = keyof typeof PART;

/**
 * A made-up four-legged creature drawn from a look, as an SVG group in a 120 x 84 box (place it
 * with x, y and scale). A screen maps each phenotype it shows onto one part of the look, and says
 * the phenotype in a label too: never color alone.
 */
export function CreatureShape({
  look = {},
  x = 0,
  y = 0,
  scale = 1,
  flip,
  faded,
  crossed,
  highlight,
  title,
}: {
  look?: Look;
  x?: number;
  y?: number;
  scale?: number;
  flip?: boolean;
  /** Not here yet (an offspring still to be predicted): dashed and pale. */
  faded?: boolean;
  /** Can't live or doesn't count (a lethal combination): crossed out. */
  crossed?: boolean;
  /** Glow behind the part that shows the trait being asked about. */
  highlight?: CreaturePart;
  title?: string;
}) {
  const { color = COATS.sand, pattern = "plain", body = "round", legs = "short", tail = "short", ears = "round", eye = "#2b1d14" } = look;
  const marks = look.marks ?? "rgba(45, 28, 18, 0.5)";
  const b = BODY[body];
  const legLen = legs === "long" ? 20 : 9;
  const ground = 78;
  const cx = 52;
  const cy = ground - legLen - b.ry + 6;
  const hx = cx + b.rx - 2;
  const hy = cy - b.ry * 0.55;
  const sx = cx - b.rx + 3;
  const sy = cy - 3;
  const legXs = [cx - b.rx * 0.62, cx - b.rx * 0.3, cx + b.rx * 0.3, cx + b.rx * 0.62];
  const clip = `k-body-${useId().replace(/:/g, "")}`;
  const glowAt: Record<CreaturePart, [number, number, number]> = {
    body: [cx, cy, b.rx * 0.9],
    ears: [hx + 1, hy - 15, 12],
    tail: [sx - 10, sy - 8, 14],
    legs: [cx, ground - legLen / 2, b.rx * 0.9],
    eye: [hx + 5, hy - 3, 8],
  };
  const transform = `translate(${x} ${y}) scale(${scale})` + (flip ? " translate(120 0) scale(-1 1)" : "");

  return (
    <g transform={transform} opacity={faded ? 0.6 : 1}>
      {title && <title>{title}</title>}
      <defs>
        <clipPath id={clip}>
          <ellipse cx={cx} cy={cy} rx={b.rx} ry={b.ry} />
        </clipPath>
      </defs>
      <ellipse cx={cx + 2} cy={ground + 1} rx={b.rx + 4} ry={4} fill="rgba(0,0,0,0.13)" />
      {highlight && <circle className="k-glow" cx={glowAt[highlight][0]} cy={glowAt[highlight][1]} r={glowAt[highlight][2]} />}
      <g stroke={C.outline} strokeWidth={1.6} strokeLinejoin="round" strokeLinecap="round" strokeDasharray={faded ? "3 3" : undefined}>
        {/* tail */}
        {tail === "short" && <path d={`M${sx} ${sy} q -9 -1 -11 -8`} fill="none" stroke={color} strokeWidth={5} />}
        {tail === "long" && <path d={`M${sx} ${sy} C ${sx - 14} ${sy + 2}, ${sx - 22} ${sy - 10}, ${sx - 17} ${sy - 24}`} fill="none" stroke={color} strokeWidth={4} />}
        {tail === "curly" && <path d={`M${sx} ${sy} c -11 1 -15 -10 -9 -15 c 5 -4 10 1 6 6`} fill="none" stroke={color} strokeWidth={4} />}
        {/* far legs */}
        {[legXs[0], legXs[2]].map((lx) => (
          <rect key={lx} x={lx - 3.5 + 3} y={cy + b.ry - 8} width={7} height={ground - (cy + b.ry - 8)} rx={3.5} fill={color} opacity={0.8} />
        ))}
        {/* body and its pattern */}
        <ellipse cx={cx} cy={cy} rx={b.rx} ry={b.ry} fill={color} />
        <g clipPath={`url(#${clip})`} stroke="none" fill={marks}>
          {pattern === "stripes" &&
            [-0.55, -0.2, 0.15, 0.5].map((f) => (
              <path key={f} d={`M${cx + b.rx * f} ${cy - b.ry} q 5 ${b.ry} 0 ${b.ry * 1.5}`} fill="none" stroke={marks} strokeWidth={5} />
            ))}
          {pattern === "spots" &&
            [
              [-0.55, -0.2],
              [-0.25, -0.55],
              [0.05, -0.15],
              [0.35, -0.5],
              [-0.1, 0.35],
              [0.4, 0.2],
              [0.68, -0.15],
            ].map(([fx, fy]) => <circle key={`${fx}${fy}`} cx={cx + b.rx * fx} cy={cy + b.ry * fy} r={3.2} />)}
          {pattern === "patches" && (
            <>
              <ellipse cx={cx - b.rx * 0.35} cy={cy - b.ry * 0.35} rx={b.rx * 0.38} ry={b.ry * 0.55} />
              <ellipse cx={cx + b.rx * 0.45} cy={cy + b.ry * 0.3} rx={b.rx * 0.3} ry={b.ry * 0.45} />
            </>
          )}
        </g>
        {/* near legs */}
        {[legXs[1], legXs[3]].map((lx) => (
          <rect key={lx} x={lx - 3.5} y={cy + b.ry - 8} width={7} height={ground - (cy + b.ry - 8)} rx={3.5} fill={color} />
        ))}
        {/* ears behind the head */}
        {ears === "pointed" && <path d={`M${hx - 6} ${hy - 9} L${hx - 1} ${hy - 27} L${hx + 7} ${hy - 10} Z`} fill={color} />}
        {ears === "round" && <ellipse cx={hx + 1} cy={hy - 14} rx={6.5} ry={7.5} fill={color} />}
        {/* head and snout */}
        <circle cx={hx} cy={hy} r={14} fill={color} />
        <ellipse cx={hx + 12} cy={hy + 4} rx={8} ry={6} fill={color} />
        {ears === "floppy" && <ellipse cx={hx - 5} cy={hy + 3} rx={5} ry={11} transform={`rotate(14 ${hx - 5} ${hy + 3})`} fill={color} />}
      </g>
      {/* face */}
      <circle cx={hx + 5} cy={hy - 3} r={3.6} fill={eye} />
      <circle cx={hx + 6.2} cy={hy - 4.3} r={1.1} fill="#fff" />
      <circle cx={hx + 19} cy={hy + 2} r={2.3} fill="#e8868a" stroke={C.outline} strokeWidth={1} />
      {crossed && (
        <g>
          <circle cx={cx} cy={cy} r={13} fill="#fff1f1" stroke="#d63d3d" strokeWidth={2.5} />
          <path d={`M${cx - 6} ${cy - 6} l12 12 M${cx + 6} ${cy - 6} l-12 12`} stroke="#d63d3d" strokeWidth={3} strokeLinecap="round" />
        </g>
      )}
    </g>
  );
}

/** A creature as its own small picture, for a card or a panel. */
export function Creature({ size = 96, label, ...props }: Parameters<typeof CreatureShape>[0] & { size?: number; label?: string }) {
  return (
    <svg viewBox="0 0 120 84" width={size} height={(size * 84) / 120} role="img" aria-label={label ?? props.title ?? "creature"}>
      <CreatureShape {...props} />
    </svg>
  );
}
