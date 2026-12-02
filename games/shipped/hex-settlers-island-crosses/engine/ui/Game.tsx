import { useState } from "react";
import type { GameProps } from "./bridge";
import {
  AnswerGrid,
  Board,
  C,
  COATS,
  Card,
  Choices,
  Coach,
  Creature,
  CreatureShape,
  ErrorNote,
  GameOver,
  Hud,
  Legend,
  Meter,
  Panel,
  Reasoning,
  Row,
  Screen,
  Tag,
  Target,
  boardWidth,
  category,
  emptyReasoning,
  reasoningAsked,
  reasoningReady,
  topicColor,
  useBoardSpace,
  withReasoning,
  type CreaturePart,
  type Look,
} from "./kit";

// Hex Settlers' screen, built with the screen kit (./kit).
// The board is the island: a slim strip of region tabs on top (one per inheritance pattern, short
// names, locked ones dimmed behind a padlock), and the region being viewed as a honeycomb of colored
// hexes below it. An open hex is filled with the color of the phenotype it accepts and carries that
// phenotype's mark (the legend explains both); a settled hex is tinted with its owner's color with
// the animal on it (the student's animals keep their genotype tag, '?' when hidden); hexes that open
// later are a plain neutral fill. The student clicks two of their colonies, then a dashed open hex;
// the chosen ones get a thick white ring and a numbered badge. The side panel then holds the cross:
// gametes to place, the Punnett square to fill, and the chance steppers.
// The screen shows only what view.state holds: it never works out a cross or an answer.

type Sex = "female" | "male";
interface Need {
  phenotype: string;
  sex: Sex | null;
}
interface Cell {
  id: string;
  index: number;
  status: "open" | "colony" | "wild";
  near: string[];
  need?: Need;
  owner?: "student" | "opponent";
  phenotype?: string;
  genotype?: string;
  hidden?: boolean;
  settled?: boolean;
  sex?: Sex | null;
}
type CoatName = keyof typeof COATS;
interface LookSpec {
  color?: CoatName;
  marks?: CoatName;
  pattern?: Look["pattern"];
  body?: Look["body"];
  legs?: Look["legs"];
  tail?: Look["tail"];
  ears?: Look["ears"];
  badge?: string;
}
interface Region {
  id: string;
  name: string;
  concept: string;
  cols: number;
  rows: number;
  unlocked: boolean;
  mastered: boolean;
  gene: { name: string; alleles: string[]; genotypes: string[]; phenotypes: string[]; x_linked: boolean; lethal: boolean };
  looks: Record<string, LookSpec>;
  trait_part: CreaturePart;
  cells: Cell[];
  testers?: { genotype: string; phenotype: string }[];
  test_target?: string;
}
interface Level {
  id: string;
  index: number;
  name: string;
  concept: string;
  region: string;
  kind: "breed" | "test";
  task: string;
  streak: number;
  target: number;
  worked_example: boolean;
  needs: { id: string; label: string; met: boolean }[];
  cer: string;
  asks: boolean;
  opened_by_teacher: boolean;
}
interface LevelItem {
  id: string;
  name: string;
  concept: string;
  region: string;
  kind: string;
  status: "mastered" | "opened" | "current" | "locked";
}
interface LastBreed {
  kind: "breed";
  region: string;
  hex: string;
  need: Need;
  parents: string[];
  top: string[];
  side: string[];
  boxes: string[];
  truth_boxes: string[];
  first_diff: number | null;
  chance: string;
  truth: string;
  square_right: boolean;
  chance_right: boolean;
  correct: boolean;
  founder: { genotype: string; phenotype: string; sex: Sex | null } | null;
  counted: string;
  level_up: string | null;
}
interface LastTest {
  kind: "test_cross";
  colony: string;
  region: string;
  phenotype: string;
  tester: string;
  right_tester: boolean;
  target: string;
  if_homozygous: string;
  if_heterozygous: string;
  truth_homozygous: string;
  truth_heterozygous: string;
  litter: [string, number][];
  revealed: string;
  correct: boolean;
  counted: string;
  level_up: string | null;
}
type Last = LastBreed | LastTest | { kind: "pass" } | null;
interface State {
  species: { name: string; description: string };
  level: Level | null;
  levels: LevelItem[];
  mastered: number;
  regions: Region[];
  last: Last;
  rival_last: { hex: string; phenotype: string; contested: boolean } | null;
  regrown: string | null;
  history: { kind: string; correct: boolean; level: string | null }[];
  not_born: string;
  max_denominator: number;
  settled: { student: number; opponent: number };
}

// The board's coordinates: at least 560 units tall (one unit is about one pixel in the play page's
// frame), taller when the space is taller than wide so no table is left empty, and as wide as the
// space allows (boardWidth). Region tabs fill a slim top strip; the viewed region's honeycomb fills
// the rest, its hex size chosen to fit both ways.
const BASE_H = 560;
const STRIP = 66;
const SQRT3 = Math.sqrt(3);
const SEX_MARK: Record<Sex, string> = { female: "♀", male: "♂" };
const SEX_GROUP: Record<Sex, string> = { female: "daughters", male: "sons" };
// Fills of settled and not-yet-open hexes: kit colors mixed light, so the animal and its tag stay readable.
const TINT = { student: `color-mix(in srgb, ${C.student} 30%, ${C.tile})`, opponent: `color-mix(in srgb, ${C.opponent} 30%, ${C.tile})` };
const NEUTRAL = `color-mix(in srgb, ${C.tileLine} 70%, ${C.tile})`;

/** A short mark (one or two letters) for each phenotype of a region: the initials of the words that
 * tell them apart (numbers if two would clash). Drawn on open hexes and explained in the legend. */
function phenoMarks(region: Region): Record<string, string> {
  const phs = region.gene.phenotypes;
  const words = phs.map((p) => p.split(/\s+/).filter(Boolean));
  const common = words.length > 1 ? words[0].filter((w) => words.every((ws) => ws.includes(w))) : [];
  let marks = words.map((ws) => {
    const keep = ws.filter((w) => !common.includes(w));
    return (keep.length ? keep : ws)
      .map((w) => w[0])
      .join("")
      .slice(0, 2)
      .toUpperCase();
  });
  if (new Set(marks).size !== marks.length) marks = phs.map((_, i) => String(i + 1));
  return Object.fromEntries(phs.map((p, i) => [p, marks[i]]));
}

/** A region's short name for its tab: its first word (the full name is in the tooltip). */
function shortName(name: string): string {
  return name.split(/\s+/)[0] ?? name;
}

function hexPoints(cx: number, cy: number, r: number): string {
  return Array.from({ length: 6 }, (_, k) => {
    const a = (Math.PI / 180) * (60 * k - 30);
    return `${(cx + r * Math.cos(a)).toFixed(1)},${(cy + r * Math.sin(a)).toFixed(1)}`;
  }).join(" ");
}

function lookOf(region: Region, phenotype: string | undefined): Look {
  const s = (phenotype && region.looks[phenotype]) || {};
  return {
    color: s.color ? COATS[s.color] : COATS.sand,
    marks: s.marks ? COATS[s.marks] : undefined,
    pattern: s.pattern,
    body: s.body,
    legs: s.legs,
    tail: s.tail,
    ears: s.ears,
  };
}

function phenoColor(region: Region, phenotype: string): string {
  return category(Math.max(0, region.gene.phenotypes.indexOf(phenotype)));
}

const isNotBorn = (box: string | null, mark: string) => !!box && box.startsWith(mark);
const genotypeOf = (box: string, mark: string) => (box.startsWith(mark) ? box.slice(mark.length) : box);

/** A box of a square, as text: a not-born box is gray with a dash. */
function BoxText({ box, mark }: { box: string | null; mark: string }) {
  if (box === null) return <span className="k-muted">?</span>;
  if (isNotBorn(box, mark))
    return (
      <span style={{ color: C.muted }} title="never born">
        — {genotypeOf(box, mark)}
      </span>
    );
  return <strong>{box}</strong>;
}

/** Numerator and denominator steppers for a chance n/d. */
function ChanceStepper({ num, den, max, onChange, disabled, label }: { num: number; den: number; max: number; onChange: (n: number, d: number) => void; disabled: boolean; label: string }) {
  const step = (n: number, d: number) => {
    const dd = Math.min(max, Math.max(1, d));
    onChange(Math.min(dd, Math.max(0, n)), dd);
  };
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }} role="group" aria-label={label}>
      <button className="ghost" onClick={() => step(num - 1, den)} disabled={disabled || num <= 0} aria-label="numerator down">
        −
      </button>
      <strong style={{ minWidth: 22, textAlign: "center" }}>{num}</strong>
      <button className="ghost" onClick={() => step(num + 1, den)} disabled={disabled || num >= den} aria-label="numerator up">
        +
      </button>
      <span className="k-muted">/</span>
      <button className="ghost" onClick={() => step(num, den - 1)} disabled={disabled || den <= 1} aria-label="denominator down">
        −
      </button>
      <strong style={{ minWidth: 22, textAlign: "center" }}>{den}</strong>
      <button className="ghost" onClick={() => step(num, den + 1)} disabled={disabled || den >= max} aria-label="denominator up">
        +
      </button>
    </div>
  );
}

/** A small read-only square (gametes on the edges, boxes inside, one box outlined), so two fit side by side. */
function SmallSquare({ top, side, boxes, mark, outline, label }: { top: string[]; side: string[]; boxes: string[]; mark: string; outline: number | null; label: string }) {
  const head = { fontWeight: 800, color: C.muted, textAlign: "center" as const, alignSelf: "center" as const };
  return (
    <div role="table" aria-label={label} className="k-small" style={{ display: "grid", gridTemplateColumns: "auto auto auto", gap: 5, alignItems: "stretch" }}>
      <span />
      {top.map((g, c) => (
        <span key={`t${c}`} role="columnheader" style={head}>
          {g}
        </span>
      ))}
      {[0, 1].map((r) => (
        <div key={r} role="row" style={{ display: "contents" }}>
          <span role="rowheader" style={{ ...head, paddingRight: 2 }}>
            {side[r]}
          </span>
          {[0, 1].map((c) => {
            const i = r * 2 + c;
            return (
              <span
                key={c}
                role="cell"
                style={{
                  minWidth: 48,
                  padding: "3px 5px",
                  textAlign: "center",
                  borderRadius: 8,
                  background: C.panel2,
                  border: outline === i ? `2.5px solid ${C.accent}` : `1.5px solid ${C.line}`,
                }}
              >
                <BoxText box={boxes[i]} mark={mark} />
              </span>
            );
          })}
        </div>
      ))}
    </div>
  );
}

function needText(need: Need): string {
  return need.sex ? `${need.phenotype} (${SEX_GROUP[need.sex]})` : need.phenotype;
}

// --------------------------------------------------------------------------- the island board

function IslandBoard({
  state,
  view,
  region,
  W,
  H,
  spaceRef,
  parents,
  hex,
  testId,
  reachable,
  busy,
  onTab,
  onCell,
}: {
  state: State;
  view: GameProps["view"];
  region: Region;
  W: number;
  H: number;
  spaceRef: (el: Element | null) => void;
  parents: string[];
  hex: string | null;
  testId: string | null;
  reachable: Set<string>;
  busy: boolean;
  onTab: (id: string) => void;
  onCell: (cell: Cell) => void;
}) {
  const n = state.regions.length;
  const tabW = W / n;
  const tabR = Math.min(17, tabW * 0.2);
  const current = state.level?.region;
  const marks = phenoMarks(region);
  // The honeycomb: odd rows shifted right by half a hex, as big as the space below the tabs allows.
  const top = STRIP + 8;
  const availW = W - 16;
  const availH = H - top - 8;
  const R = Math.min(availW / ((region.cols + 0.5) * SQRT3), availH / ((region.rows - 1) * 1.5 + 2));
  const hw = SQRT3 * R;
  const patchW = (region.cols + 0.5) * hw;
  const patchH = ((region.rows - 1) * 1.5 + 2) * R;
  const ox = (W - patchW) / 2 + hw / 2;
  const oy = top + (availH - patchH) / 2 + R;
  const at = (i: number) => {
    const col = i % region.cols;
    const row = Math.floor(i / region.cols);
    return { x: ox + col * hw + (row % 2 ? hw / 2 : 0), y: oy + row * 1.5 * R };
  };
  const s = R / 92; // creature scale: its drawing is about 92 x 63 of its 120 x 84 box
  const art = 63 * s;
  const TAG = 14;
  const markR = Math.max(19, R * 0.27);
  // The chosen pieces, drawn last so their rings sit on top: two parents (1, 2), the target hex, or the colony to test.
  const chosen: { id: string; badge: string; what: string }[] = [
    ...parents.map((id, i) => ({ id, badge: String(i + 1), what: `parent ${i + 1}` })),
    ...(hex ? [{ id: hex, badge: "◎", what: "target hex" }] : []),
    ...(testId ? [{ id: testId, badge: "?", what: "colony to test" }] : []),
  ];

  return (
    <Board width={W} height={H} label={`The island: ${region.name}`} spaceRef={spaceRef}>
      {/* region tabs: a hex in the topic's color with a symbol, the short name under it */}
      {state.regions.map((r, i) => {
        const cx = tabW * (i + 0.5);
        const symbol = !r.unlocked ? "🔒" : r.mastered ? "✓" : r.id === current ? "●" : "";
        const status = !r.unlocked ? " (locked)" : r.mastered ? " (mastered)" : r.id === current ? " (current level)" : "";
        return (
          <Target key={r.id} selected={r.id === region.id} disabled={!r.unlocked} onSelect={() => onTab(r.id)} label={`${r.name}${status}`}>
            <title>{`${r.name}${status}`}</title>
            <polygon
              className="k-hit"
              points={hexPoints(cx, 6 + tabR, tabR)}
              fill={topicColor(view, r.concept)}
              opacity={r.unlocked ? 1 : 0.35}
              stroke={r.id === current ? C.outline : C.tileLine}
              strokeWidth={r.id === current ? 3 : 1.5}
            />
            <text x={cx} y={6 + tabR + 5} textAnchor="middle" fontSize={13} fontWeight={800} style={{ fill: C.tile }}>
              {symbol}
            </text>
            <text x={cx} y={6 + 2 * tabR + 22} textAnchor="middle" fontSize={14} fontWeight={r.id === region.id ? 800 : 600} className={r.unlocked ? undefined : "k-light"}>
              {shortName(r.name).slice(0, Math.max(4, Math.floor(tabW / (14 * 0.6))))}
            </text>
          </Target>
        );
      })}
      <line x1={12} x2={W - 12} y1={STRIP} y2={STRIP} stroke={C.tileLine} strokeWidth={1.5} />

      {/* the viewed region */}
      <g opacity={region.unlocked ? 1 : 0.35}>
        {region.cells.map((cell) => {
          const { x, y } = at(cell.index);
          const mine = cell.status === "colony" && cell.owner === "student";
          const isParent = parents.includes(cell.id);
          const canReach = cell.status === "open" && reachable.has(cell.id);
          const clickable = region.unlocked && !busy && !view.over && (mine || canReach);
          const fill =
            cell.status === "open" && cell.need ? phenoColor(region, cell.need.phenotype) : cell.status === "colony" ? TINT[cell.owner ?? "opponent"] : NEUTRAL;
          const stroke = cell.status === "colony" ? (cell.owner === "student" ? C.student : C.opponent) : canReach ? C.outline : C.tileLine;
          const label =
            cell.status === "open"
              ? `Open hex: needs ${needText(cell.need!)}${canReach ? " (reachable)" : ""}`
              : cell.status === "colony"
                ? `${cell.owner === "student" ? "Your" : "Rival"} colony: ${cell.phenotype}${cell.owner === "student" && cell.genotype ? `, ${cell.genotype}` : ""}`
                : "Not open yet: a colony joins here at a later level";
          const badge = cell.status === "colony" ? region.looks[cell.phenotype ?? ""]?.badge : undefined;
          // A student's animal stands over its genotype tag (12 units apart); a rival's animal is centered.
          // A '⏱' badge (from the region's looks) marks a phenotype that has no look of its own: on the tag, or alone under a rival's animal.
          const tag = mine ? `${badge ? "⏱ " : ""}${cell.genotype ?? "?"}` : badge ? "⏱" : null;
          const block = tag ? art + 12 + 2 * TAG : art;
          const artTop = y - block / 2;
          const body = (
            <>
              <polygon
                className="k-hit"
                points={hexPoints(x, y, R - 2)}
                style={{ fill }}
                stroke={stroke}
                strokeWidth={cell.status === "colony" ? 3.5 : canReach ? 4.5 : 1.5}
                strokeDasharray={canReach ? "10 6" : undefined}
              />
              {cell.status === "open" && cell.need && (
                <>
                  <circle cx={x} cy={y} r={markR} fill={C.tile} stroke={C.outline} strokeWidth={1.5} />
                  <text x={x} y={y + 6} textAnchor="middle" fontSize={17} fontWeight={900}>
                    {marks[cell.need.phenotype] ?? "?"}
                  </text>
                  {cell.need.sex && (
                    <>
                      <circle cx={x} cy={y + markR + 28} r={14} fill={C.tile} stroke={C.outline} strokeWidth={1.5} />
                      <text x={x} y={y + markR + 34} textAnchor="middle" fontSize={16} fontWeight={900}>
                        {SEX_MARK[cell.need.sex]}
                      </text>
                    </>
                  )}
                </>
              )}
              {cell.status === "colony" && (
                <>
                  <CreatureShape
                    look={lookOf(region, cell.phenotype)}
                    x={x - 54 * s}
                    y={artTop - 17 * s}
                    scale={s}
                    flip={cell.owner === "opponent"}
                    highlight={isParent ? region.trait_part : undefined}
                    title={`${cell.phenotype}`}
                  />
                  {tag && <Tag x={x} y={artTop + art + 12 + TAG} size={TAG} color={C.tile} text={tag} />}
                </>
              )}
            </>
          );
          return clickable ? (
            <Target key={cell.id} selected={isParent || cell.id === hex || cell.id === testId} onSelect={() => onCell(cell)} label={label}>
              {body}
            </Target>
          ) : (
            <g key={cell.id} aria-label={label}>
              {body}
            </g>
          );
        })}
      </g>

      {/* the selection: a thick white ring with a dark edge (unlike any colony's border) and a badge */}
      <g pointerEvents="none">
        {chosen.map(({ id, badge, what }) => {
          const cell = region.cells.find((c) => c.id === id);
          if (!cell) return null;
          const { x, y } = at(cell.index);
          const bx = x;
          const by = y - R + 6; // on the ring's top corner, clear of the animal
          return (
            <g key={`sel-${id}`} className="k-pop" aria-label={`Chosen: ${what}`}>
              <polygon points={hexPoints(x, y, R - 7)} fill="none" stroke={C.outline} strokeWidth={11} strokeLinejoin="round" />
              <polygon points={hexPoints(x, y, R - 7)} fill="none" stroke={C.tile} strokeWidth={5} strokeLinejoin="round" />
              <circle cx={bx} cy={by} r={14} fill={C.outline} stroke={C.tile} strokeWidth={2.5} />
              <text x={bx} y={by + 5} textAnchor="middle" fontSize={14} fontWeight={900} style={{ fill: C.tile }}>
                {badge}
              </text>
            </g>
          );
        })}
      </g>
      {!region.unlocked && (
        <text x={W / 2} y={top + availH / 2} textAnchor="middle" fontSize={16} fontWeight={800}>
          🔒 Locked: master the levels before it to open {region.name}
        </text>
      )}
    </Board>
  );
}

// --------------------------------------------------------------------------- the cross panel

/** A parent in the side panel: a small picture over its genotype. */
function ParentPic({ region, cell, flip, n }: { region: Region; cell: Cell; flip?: boolean; n: number }) {
  return (
    <div style={{ textAlign: "center" }}>
      <Creature size={56} flip={flip} look={lookOf(region, cell.phenotype)} highlight={region.trait_part} label={`parent ${n}: ${cell.phenotype}, ${cell.genotype}`} />
      <div className="k-small">
        {n}. {cell.sex ? SEX_MARK[cell.sex] + " " : ""}
        <strong>{cell.genotype}</strong>
      </div>
    </div>
  );
}

function CrossPanel({
  view,
  state,
  region,
  p1,
  p2,
  hexCell,
  busy,
  onCancel,
  onSend,
}: {
  view: GameProps["view"];
  state: State;
  region: Region;
  p1: Cell;
  p2: Cell;
  hexCell: Cell;
  busy: boolean;
  onCancel: () => void;
  onSend: (action: Record<string, unknown>, asked: boolean, cer: typeof emptyReasoning) => void;
}) {
  const mark = state.not_born;
  const a1 = (p1.genotype ?? "").split("/");
  const a2 = (p2.genotype ?? "").split("/");
  const [topUsed, setTopUsed] = useState<number[]>([]);
  const [sideUsed, setSideUsed] = useState<number[]>([]);
  const [boxes, setBoxes] = useState<(string | null)[]>([null, null, null, null]);
  const [active, setActive] = useState(0);
  const [num, setNum] = useState(0);
  const [den, setDen] = useState(4);
  const [writing, setWriting] = useState(false);
  const [cer, setCer] = useState(emptyReasoning);
  const top = topUsed.map((i) => a1[i]);
  const side = sideUsed.map((i) => a2[i]);
  const need = hexCell.need!;
  const asked = !!view.cer.ask && state.level?.kind === "breed" && state.level.region === region.id;
  const ready = top.length === 2 && side.length === 2 && boxes.every((b) => b !== null);
  const action = { type: "breed", parents: [p1.id, p2.id], hex: hexCell.id, top, side, boxes, chance: `${num}/${den}` };

  function fill(value: string) {
    const keep = isNotBorn(boxes[active], mark);
    const next = boxes.map((b, i) => (i === active ? (keep ? mark + value : value) : b));
    setBoxes(next);
    const empty = next.findIndex((b, i) => b === null && i > active);
    setActive(empty >= 0 ? empty : Math.max(0, next.indexOf(null)));
  }
  function toggleBorn() {
    const b = boxes[active];
    if (b === null) return;
    setBoxes(boxes.map((x, i) => (i === active ? (isNotBorn(b, mark) ? genotypeOf(b, mark) : mark + b) : x)));
  }

  const square = (
    <AnswerGrid
      label={`Punnett square for ${p1.genotype} × ${p2.genotype}`}
      cols={[0, 1].map((c) => <strong key={c}>{top[c] ?? "?"}</strong>)}
      rows={[0, 1].map((r) => <strong key={r}>{side[r] ?? "?"}</strong>)}
      corner={<span className="k-muted k-small">♦</span>}
      cell={(r, c) => {
        const i = r * 2 + c;
        return {
          filled: boxes[i] !== null,
          active: i === active && !writing,
          label: `Box ${top[c] ?? "?"} and ${side[r] ?? "?"}: ${boxes[i] ?? "empty"}`,
          onClick: writing || busy ? undefined : () => setActive(i),
          content: (
            <span style={{ display: "inline-block", padding: "4px 8px" }}>
              <BoxText box={boxes[i]} mark={mark} />
            </span>
          ),
        };
      }}
    />
  );

  if (writing)
    return (
      <Panel title="Explain your cross" note={needText(need)}>
        <div style={{ display: "grid", gap: 14 }}>
          <div style={{ display: "flex", gap: 16, alignItems: "center", flexWrap: "wrap" }}>
            <SmallSquare top={top} side={side} boxes={boxes as string[]} mark={mark} outline={null} label="Your square" />
            <span>
              Chance: <strong>{num}/{den}</strong>
            </span>
          </div>
          <Reasoning view={view} value={cer} onChange={setCer} asked={asked} />
          <Row>
            <button className="big" onClick={() => onSend(action, asked, cer)} disabled={!ready || busy || !reasoningReady(view, cer, asked)}>
              {busy ? "…" : "Breed and settle"}
            </button>
            <button className="ghost" onClick={() => setWriting(false)} disabled={busy}>
              Back to the square
            </button>
          </Row>
        </div>
      </Panel>
    );

  return (
    <Panel title="Breed and settle" note={`hex needs ${needText(need)}`}>
      <div style={{ display: "grid", gap: 14 }}>
        {/* the parents, and step 1: their gametes on the square's edges */}
        <div style={{ display: "flex", alignItems: "center", gap: 14, flexWrap: "wrap" }}>
          <ParentPic region={region} cell={p1} n={1} />
          <strong style={{ color: C.muted }}>×</strong>
          <ParentPic region={region} cell={p2} n={2} flip />
          <div style={{ display: "grid", gap: 6, flex: "1 1 190px" }}>
            <span className="k-small">1. Put each parent's gametes on the edges:</span>
            <Row style={{ gap: 10 }}>
              <span className="k-small k-muted">Top</span>
              {a1.map((g, i) => (
                <button key={i} className="k-chip" onClick={() => topUsed.length < 2 && setTopUsed([...topUsed, i])} disabled={busy || topUsed.includes(i)}>
                  {g}
                </button>
              ))}
              <span className="k-small k-muted">Side</span>
              {a2.map((g, i) => (
                <button key={i} className="k-chip" onClick={() => sideUsed.length < 2 && setSideUsed([...sideUsed, i])} disabled={busy || sideUsed.includes(i)}>
                  {g}
                </button>
              ))}
              <button
                className="ghost small"
                onClick={() => {
                  setTopUsed([]);
                  setSideUsed([]);
                }}
                disabled={busy || (topUsed.length === 0 && sideUsed.length === 0)}
              >
                Clear
              </button>
            </Row>
          </div>
        </div>
        {/* step 2: the square, with the genotype buttons beside it */}
        <div style={{ display: "flex", gap: 14, alignItems: "flex-start", flexWrap: "wrap" }}>
          {square}
          <div style={{ display: "grid", gap: 8, flex: "1 1 150px", minWidth: 150 }}>
            <span className="k-small">2. Click a box, then its offspring's genotype:</span>
            <Choices label="Genotype of this box" options={region.gene.genotypes} value={boxes[active] === null ? null : genotypeOf(boxes[active] as string, mark)} onChange={fill} disabled={busy} />
            {region.gene.lethal && (
              <button className="ghost small" onClick={toggleBorn} disabled={busy || boxes[active] === null}>
                {isNotBorn(boxes[active], mark) ? "Mark as born" : "Not born"}
              </button>
            )}
          </div>
        </div>
        {/* step 3: the chance */}
        <div style={{ display: "flex", gap: 14, alignItems: "center", flexWrap: "wrap" }}>
          <span className="k-small" style={{ flex: "1 1 160px" }}>
            3. Chance that {need.sex ? `a ${need.sex === "female" ? "daughter" : "son"}` : region.gene.lethal ? "a surviving offspring" : "one offspring"} has <strong>{need.phenotype}</strong>:
          </span>
          <ChanceStepper num={num} den={den} max={state.max_denominator} onChange={(n, d) => (setNum(n), setDen(d))} disabled={busy} label="Chance" />
        </div>
        <Row>
          {reasoningAsked(view, asked) ? (
            <button className="big" onClick={() => setWriting(true)} disabled={!ready || busy}>
              Next: explain
            </button>
          ) : (
            <button className="big" onClick={() => onSend(action, asked, cer)} disabled={!ready || busy}>
              {busy ? "…" : "Breed and settle"}
            </button>
          )}
          <button className="ghost" onClick={onCancel} disabled={busy}>
            Pick another
          </button>
        </Row>
      </div>
    </Panel>
  );
}

// --------------------------------------------------------------------------- the test-cross panel

function TestPanel({
  view,
  state,
  region,
  colony,
  busy,
  onCancel,
  onSend,
}: {
  view: GameProps["view"];
  state: State;
  region: Region;
  colony: Cell;
  busy: boolean;
  onCancel: () => void;
  onSend: (action: Record<string, unknown>, asked: boolean, cer: typeof emptyReasoning) => void;
}) {
  const [tester, setTester] = useState<string | null>(null);
  const [hom, setHom] = useState<[number, number]>([0, 2]);
  const [het, setHet] = useState<[number, number]>([0, 2]);
  const [writing, setWriting] = useState(false);
  const [cer, setCer] = useState(emptyReasoning);
  const target = region.test_target ?? "";
  const asked = !!view.cer.ask && state.level?.kind === "test" && state.level.region === region.id;
  const action = { type: "test_cross", colony: colony.id, tester, if_homozygous: `${hom[0]}/${hom[1]}`, if_heterozygous: `${het[0]}/${het[1]}` };
  const ready = tester !== null;
  const send = () => onSend(action, asked, cer);

  if (writing)
    return (
      <Panel title="Explain your test cross" note={`${colony.phenotype} ?`}>
        <div style={{ display: "grid", gap: 14 }}>
          <p style={{ margin: 0 }}>
            Partner <strong>{tester}</strong>. If homozygous: <strong>{hom[0]}/{hom[1]}</strong>; if heterozygous: <strong>{het[0]}/{het[1]}</strong> with {target}.
          </p>
          <Reasoning view={view} value={cer} onChange={setCer} asked={asked} />
          <Row>
            <button className="big" onClick={send} disabled={!ready || busy || !reasoningReady(view, cer, asked)}>
              {busy ? "…" : "Test cross"}
            </button>
            <button className="ghost" onClick={() => setWriting(false)} disabled={busy}>
              Back
            </button>
          </Row>
        </div>
      </Panel>
    );

  const stepRow = (label: string, value: [number, number], set: (v: [number, number]) => void) => (
    <div style={{ display: "flex", alignItems: "center", gap: 14, flexWrap: "wrap" }}>
      <span className="k-small" style={{ minWidth: 110 }}>
        {label}
      </span>
      <ChanceStepper num={value[0]} den={value[1]} max={state.max_denominator} onChange={(n, d) => set([n, d])} disabled={busy} label={label} />
    </div>
  );

  return (
    <Panel title="Test cross" note={`costs ${view.rules.test_cost}`}>
      <div style={{ display: "grid", gap: 12 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
          <Creature size={56} look={lookOf(region, colony.phenotype)} highlight={region.trait_part} label={`colony with ${colony.phenotype}, genotype hidden`} />
          <span>
            This colony has <strong>{colony.phenotype}</strong>, genotype <strong>?</strong>
          </span>
        </div>
        <span className="k-small">1. Choose its partner from the pen:</span>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: 14 }}>
          {(region.testers ?? []).map((t) => (
            <Card key={t.genotype} selected={tester === t.genotype} onClick={() => setTester(t.genotype)} disabled={busy} label={`tester ${t.genotype}, ${t.phenotype}`}>
              <div style={{ textAlign: "center" }}>
                <Creature size={52} look={lookOf(region, t.phenotype)} label={t.phenotype} />
                <div className="k-small">
                  <strong>{t.genotype}</strong>
                </div>
              </div>
            </Card>
          ))}
        </div>
        <span className="k-small">
          2. Chance of an offspring with <strong>{target}</strong>:
        </span>
        {stepRow("If homozygous", hom, setHom)}
        {stepRow("If heterozygous", het, setHet)}
        <Row>
          {reasoningAsked(view, asked) ? (
            <button className="big" onClick={() => setWriting(true)} disabled={!ready || busy}>
              Next: explain
            </button>
          ) : (
            <button className="big" onClick={send} disabled={!ready || busy}>
              {busy ? "…" : "Test cross"}
            </button>
          )}
          <button className="ghost" onClick={onCancel} disabled={busy}>
            Cancel
          </button>
        </Row>
      </div>
    </Panel>
  );
}

// --------------------------------------------------------------------------- the turn panel

const COUNTED: Record<string, string> = {
  worked: "Worked example: doesn't count.",
  seen: "Seen before: doesn't count.",
  streak: "Streak +1.",
  reset: "Streak starts again.",
  practice: "Practice: doesn't count.",
};

function LastResult({ state }: { state: State }) {
  const last = state.last;
  if (!last || last.kind === "pass") return null;
  const region = state.regions.find((r) => r.id === last.region)!;
  const head = <strong style={{ color: last.correct ? C.good : C.bad }}>{last.correct ? "✓ Right" : "✗ Not quite"}</strong>;
  if (last.kind === "test_cross")
    return (
      <div style={{ display: "grid", gap: 8 }}>
        <span className="k-small">
          {head} · partner {last.tester} {last.right_tester ? "✓" : "✗"} · homozygous {last.if_homozygous} (answer {last.truth_homozygous}) · heterozygous {last.if_heterozygous} (answer{" "}
          {last.truth_heterozygous})
        </span>
        <Row>
          <span className="k-small k-muted">Litter:</span>
          {last.litter.map(([ph, n]) => (
            <span key={ph} className="k-small" style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
              <Creature size={40} look={lookOf(region, ph)} label={ph} /> {n} {ph}
            </span>
          ))}
        </Row>
        <span className="k-small">
          The colony's tag now reads <strong>{last.revealed}</strong>. {COUNTED[last.counted]}
        </span>
      </div>
    );
  return (
    <div style={{ display: "grid", gap: 8 }}>
      <span className="k-small">
        {head} · square {last.square_right ? "✓" : "✗"} · your chance {last.chance}, answer <strong>{last.truth}</strong> · {COUNTED[last.counted]}
      </span>
      <div style={{ display: "flex", gap: 14, flexWrap: "wrap", alignItems: "flex-end" }}>
        <div style={{ display: "grid", gap: 4 }}>
          <span className="k-small k-muted">Yours</span>
          <SmallSquare top={last.top} side={last.side} boxes={last.boxes} mark={state.not_born} outline={last.first_diff} label="Your square" />
        </div>
        <div style={{ display: "grid", gap: 4 }}>
          <span className="k-small k-muted">Calculator</span>
          <SmallSquare top={last.top} side={last.side} boxes={last.truth_boxes} mark={state.not_born} outline={last.first_diff} label="The calculator's square" />
        </div>
        {last.founder && (
          <div style={{ display: "grid", justifyItems: "center", gap: 4 }}>
            <span className="k-small k-muted">Founder</span>
            <Creature size={52} look={lookOf(region, last.founder.phenotype)} label={last.founder.phenotype} />
            <div className="k-small">
              {last.founder.sex ? SEX_MARK[last.founder.sex] + " " : ""}
              <strong>{last.founder.genotype}</strong>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

function TurnPanel({ view, state, busy, onPass }: { view: GameProps["view"]; state: State; busy: boolean; onPass: () => void }) {
  const level = state.level;
  const region = level ? state.regions.find((r) => r.id === level.region) : null;
  return (
    <Panel title="Your turn" note={level ? `Level ${level.index + 1} of ${state.levels.length}` : "Every level mastered"}>
      <div style={{ display: "grid", gap: 14 }}>
        {level && region && (
          <div style={{ display: "grid", gap: 6, borderLeft: `6px solid ${topicColor(view, level.concept)}`, paddingLeft: 12 }}>
            <strong>
              {region.name}: {level.name}
            </strong>
            <span className="k-small">{level.task}</span>
            <div className="k-meter-row">
              <span className="k-small">
                Streak {level.streak} / {level.target}
              </span>
              <Meter value={level.streak} max={level.target} tone="good" />
            </div>
            {level.needs.length > 0 && (
              <span className="k-small">
                Must include:{" "}
                {level.needs.map((n) => (
                  <span key={n.id} style={{ marginRight: 14 }}>
                    {n.met ? "✓" : "○"} {n.label}
                  </span>
                ))}
              </span>
            )}
            {(level.worked_example || level.opened_by_teacher) && (
              <span className="k-small k-muted">
                {level.worked_example ? "First cross here: a worked example (doesn't count). " : ""}
                {level.opened_by_teacher ? "Opened by your teacher." : ""}
              </span>
            )}
          </div>
        )}
        <LastResult state={state} />
        <Row>
          <button className="ghost" onClick={onPass} disabled={busy}>
            Pass this round
          </button>
        </Row>
      </div>
    </Panel>
  );
}

// --------------------------------------------------------------------------- the screen

/** The result of the last move (and what the rival did), then what to do now. */
function coachLine(view: GameProps["view"], state: State): { tone: "info" | "good" | "bad"; text: string } {
  const last = state.last;
  const rival = state.rival_last ? (state.rival_last.contested ? " The rival took the hex you missed." : ` Rival settled a hex (+${view.rules.hex_points}).`) : "";
  const regrow = state.regrown ? " A hex near your colonies reopened." : "";
  const up = last && last.kind !== "pass" && last.level_up ? ` Level mastered! ${state.level ? `Next: ${state.level.name}.` : "The whole island is open."}` : "";
  const next = state.level?.kind === "test" ? " Pick a '?' colony to test, or two colonies to breed." : " Pick two of your colonies.";
  if (!last) return { tone: "info", text: `Your turn: pick two of your ${state.species.name} colonies, then a dashed hex next to one.` };
  if (last.kind === "pass") return { tone: "info", text: `You passed.${rival}${regrow}${next}` };
  if (last.kind === "test_cross")
    return { tone: last.correct ? "good" : "bad", text: `${last.correct ? "Right!" : "Not quite."} The colony is ${last.revealed} (−${view.rules.test_cost}).${up}${rival}${regrow}${next}` };
  if (!last.correct) return { tone: "bad", text: `Not quite: the hex stays open, rival +${view.rules.wrong_points}.${rival}${regrow}${next}` };
  if (last.founder) return { tone: "good", text: `Right! A founder settled the hex: +${view.rules.settle_points}.${up}${rival}${regrow}${next}` };
  return { tone: "good", text: `Right! No offspring could live there, so the hex stays open.${up}${rival}${regrow}${next}` };
}

export default function Game({ view, act, busy, error }: GameProps) {
  const state = view.state as State;
  const [viewId, setViewId] = useState<string | null>(null);
  const [parents, setParents] = useState<string[]>([]);
  const [hex, setHex] = useState<string | null>(null);
  const [testId, setTestId] = useState<string | null>(null);
  const [spaceRef, space] = useBoardSpace();
  const H = Math.min(760, Math.max(BASE_H, Math.round((700 * space.height) / space.width)));
  const W = boardWidth(space, H);

  const fallback = state.regions.find((r) => r.id === state.level?.region) ?? state.regions.find((r) => r.unlocked) ?? state.regions[0];
  const region = state.regions.find((r) => r.id === viewId && r.unlocked) ?? fallback;
  const cellById = (id: string | null) => (id ? region.cells.find((c) => c.id === id) ?? null : null);
  const [c1, c2] = [cellById(parents[0] ?? null), cellById(parents[1] ?? null)];
  const pairOk = !!c1 && !!c2 && (!region.gene.x_linked || c1.sex !== c2.sex);
  const reachable = new Set<string>(
    pairOk ? [...c1!.near, ...c2!.near].filter((id) => region.cells.find((c) => c.id === id)?.status === "open") : [],
  );
  const hexCell = cellById(hex);
  const testCell = cellById(testId);
  const marks = phenoMarks(region);

  function clear() {
    setParents([]);
    setHex(null);
    setTestId(null);
  }
  function onTab(id: string) {
    setViewId(id);
    clear();
  }
  function onCell(cell: Cell) {
    if (cell.status === "open") {
      if (reachable.has(cell.id)) setHex(cell.id === hex ? null : cell.id);
      return;
    }
    if (cell.owner !== "student") return;
    if (cell.hidden) {
      setParents([]);
      setHex(null);
      setTestId(cell.id === testId ? null : cell.id);
      return;
    }
    setTestId(null);
    setHex(null);
    if (parents.includes(cell.id)) setParents(parents.filter((p) => p !== cell.id));
    else setParents(parents.length < 2 ? [...parents, cell.id] : [parents[0], cell.id]);
  }
  function send(action: Record<string, unknown>, asked: boolean, cer: typeof emptyReasoning) {
    act(withReasoning(view, action, cer, asked));
    clear();
  }

  // The Coach line follows the student's clicks step by step; with nothing chosen it shows the last result.
  const step = testCell
    ? "Choose the tester, give both chances, then click Test cross."
    : !c1
      ? null
      : !c2
        ? "Pick a second colony."
        : !pairOk
          ? "Pick one female and one male: this gene is on the X."
          : reachable.size === 0
            ? "No open hex next to these two: pick another pair."
            : !hexCell
              ? "Now pick a dashed hex next to one of them."
              : "Fill in the square and the chance, then click Breed and settle.";
  const move = step ? { tone: "info" as const, text: step } : coachLine(view, state);

  const legend = [
    { label: "Your colonies", color: C.student },
    { label: "Rival", color: C.opponent },
    ...region.gene.phenotypes.map((ph) => ({ label: `${ph}${region.looks[ph]?.badge ? " (⏱ on animals)" : ""}`, color: phenoColor(region, ph), symbol: marks[ph] })),
    { label: "Chosen", color: C.outline, symbol: "1" },
    { label: "Reachable (dashed)", color: C.outline, symbol: "┅" },
    { label: "Not open yet", color: NEUTRAL },
    ...(region.cells.some((c) => c.hidden) ? [{ label: "Genotype hidden", color: C.muted, symbol: "?" }] : []),
    ...(region.gene.x_linked ? [{ label: "Hex for daughters / sons only", color: C.muted, symbol: "♀♂" }] : []),
    ...(region.gene.alleles.length > 2 ? [{ label: `Most dominant first: ${region.gene.alleles.join(" > ")}`, color: C.muted, symbol: ">" }] : []),
  ];

  const board = (
    <Panel title={region.name} note={region.gene.name}>
      <IslandBoard
        state={state}
        view={view}
        region={region}
        W={W}
        H={H}
        spaceRef={spaceRef}
        parents={parents}
        hex={hex}
        testId={testId}
        reachable={reachable}
        busy={busy}
        onTab={onTab}
        onCell={onCell}
      />
      <Legend items={legend} />
    </Panel>
  );

  const side = view.over ? (
    <GameOver view={view}>
      <p className="k-small">
        You mastered {state.mastered} of {state.levels.length} levels and settled {state.settled.student} hexes; the rival settled {state.settled.opponent}.
      </p>
    </GameOver>
  ) : testCell ? (
    <TestPanel key={testCell.id} view={view} state={state} region={region} colony={testCell} busy={busy} onCancel={clear} onSend={send} />
  ) : c1 && c2 && hexCell && pairOk ? (
    <CrossPanel key={`${c1.id}-${c2.id}-${hexCell.id}`} view={view} state={state} region={region} p1={c1} p2={c2} hexCell={hexCell} busy={busy} onCancel={clear} onSend={send} />
  ) : (
    <TurnPanel view={view} state={state} busy={busy} onPass={() => act({ type: "pass" })} />
  );

  return (
    <Screen
      hud={
        <Hud
          view={view}
          title="Hex Settlers"
          student={`${state.settled.student} hexes · level ${Math.min(state.mastered + 1, state.levels.length)}/${state.levels.length}`}
          opponent={`${state.settled.opponent} hexes`}
          progress={state.level ? [{ label: `Streak`, value: state.level.streak, max: state.level.target }] : []}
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
