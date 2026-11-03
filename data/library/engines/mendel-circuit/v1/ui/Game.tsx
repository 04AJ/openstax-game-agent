import { useEffect, useRef, useState } from "react";
import type { CSSProperties, ReactElement } from "react";
import type { GameProps } from "./bridge";

// Mendel Circuit's screen: the standings strip, the oval circuit where champions race, one side
// panel (a hound, the breeding panel, or the test-cross panel; never two at once), the kennel of
// hound cards drawn from their phenotypes, the rival kennel, and a legend. Everything shown comes
// from view.state; the screen never works out a cross. The play page shows the rival's explanations.

interface TraitInfo {
  id: string;
  name: string;
  pattern: string;
  draw: string;
  arrives: number;
  arrived: boolean;
  phenotypes: string[];
  viable: string[];
  x_linked: boolean;
  tester: { genotype: string; phenotype: string } | null;
}
interface HoundTrait {
  phenotype: string;
  level: number;
  levels: number;
  genotype?: string | null;
  gametes?: string[] | null;
  testable?: boolean;
}
interface Hound {
  id: string;
  name: string;
  sex: "female" | "male";
  age: number;
  puppy: boolean;
  traits: Record<string, HoundTrait>;
  race: Record<string, number>;
  retires_in?: number;
}
interface RaceSide {
  id: string;
  name: string;
  score: number;
}
interface Race {
  round: number;
  event: string;
  student: RaceSide | null;
  rival: RaceSide | null;
  winner: "student" | "opponent" | "tie";
  photo_finish: boolean;
}
interface State {
  species: { name: string; description: string };
  events: { id: string; name: string }[];
  event: { id: string; name: string } | null;
  traits: TraitInfo[];
  kennel: Hound[];
  rival: Hound[];
  champion: string | null;
  retires_next: string | null;
  arrivals: { round: number; trait: string }[];
  joining: { round: number; name: string }[];
  last: any;
  races: Race[];
}

const YOU = "#2f6fed";
const RIVAL = "#d9822b";
const INK = "#1f2933";
const MUTED = "#6b7280";
const LINE = "#d7d2c6";
const PAPER = "#fbfaf6";
const COAT_A = "#b5523b";
const COAT_B = "#f4f1ea";
const NEUTRAL = "#cfc8b8";
const SHORT: Record<string, string> = { legs: "Legs", body: "Build", coat: "Coat", chest: "Lungs", tail: "Tail", mark: "Fade" };

function shortPhenotype(p: string): string {
  const words = p.split(" ");
  return words.length > 1 ? words[words.length - 2] : p;
}

function wrap(text: string, width: number): string[] {
  const out: string[] = [];
  let line = "";
  for (const w of text.split(" ")) {
    if ((line + " " + w).trim().length > width && line) {
      out.push(line);
      line = w;
    } else line = (line + " " + w).trim();
  }
  if (line) out.push(line);
  return out.slice(0, 3);
}

function eventName(state: State, id: string): string {
  return state.events.find((e) => e.id === id)?.name ?? id;
}

// ------------------------------------------------------------------------------- hound drawing

function HoundFigure({ hound, traits, color }: { hound: Hound; traits: TraitInfo[]; color: string }) {
  const level = (draw: string): [number, number] | null => {
    const t = traits.find((x) => x.draw === draw && x.arrived);
    const h = t && hound.traits[t.id];
    return h ? [h.level, Math.max(1, h.levels - 1)] : null;
  };
  const coatTrait = traits.find((x) => x.draw === "coat" && x.arrived);
  const legs = level("legs");
  const body = level("body");
  const coat = level("coat");
  const chest = level("chest");
  const tail = level("tail");
  const mark = level("mark");
  const share = (l: [number, number] | null, strong: number, weak: number, mid: number) => (l ? strong + ((weak - strong) * l[0]) / l[1] : mid);
  const rx = share(body, 27, 18, 22);
  const ry = share(body, 13, 9, 11);
  const legLen = share(legs, 24, 11, 17);
  const chestR = share(chest, 12, 7, 9);
  let fill = NEUTRAL;
  let spots = false;
  if (coat) {
    if (coat[0] === 0) fill = COAT_A;
    else if (coat[0] === coat[1]) fill = COAT_B;
    else if (coatTrait?.pattern === "codominance") {
      fill = COAT_A;
      spots = true;
    } else fill = "#d99a82";
  }
  const cx = 48;
  const cy = 34;
  const footY = cy + ry - 2 + legLen;
  const kinked = tail ? tail[0] === 0 : false;
  return (
    <g>
      {[cx - rx + 7, cx - rx + 13, cx + rx - 13, cx + rx - 7].map((x, i) => (
        <line key={i} x1={x} y1={cy + ry - 3} x2={x + (i % 2 ? 2 : -1)} y2={footY} stroke={INK} strokeWidth={3} strokeLinecap="round" style={{ transition: "all 300ms" }} />
      ))}
      {kinked ? (
        <polyline points={`${cx - rx + 3},${cy - 4} ${cx - rx - 6},${cy - 12} ${cx - rx - 9},${cy - 5} ${cx - rx - 16},${cy - 14}`} fill="none" stroke={INK} strokeWidth={2.5} strokeLinejoin="round" />
      ) : (
        <line x1={cx - rx + 3} y1={cy - 4} x2={cx - rx - 14} y2={cy - 14} stroke={INK} strokeWidth={2.5} strokeLinecap="round" />
      )}
      <ellipse cx={cx} cy={cy} rx={rx} ry={ry} fill={fill} stroke={INK} strokeWidth={1.5} style={{ transition: "all 300ms" }} />
      {spots &&
        [
          [-12, -3],
          [-4, 4],
          [5, -5],
          [12, 3],
          [-16, 5],
          [0, -8],
        ].map(([dx, dy], i) => <circle key={i} cx={cx + dx} cy={cy + dy} r={2.2} fill={COAT_B} />)}
      <circle cx={cx + rx - 6} cy={cy + 1} r={chestR} fill={fill} stroke={INK} strokeWidth={1.5} style={{ transition: "all 300ms" }} />
      <line x1={cx + rx - 4} y1={cy - 6} x2={cx + rx + 3} y2={cy - 14} stroke={INK} strokeWidth={7} strokeLinecap="round" />
      <line x1={cx + rx - 4} y1={cy - 6} x2={cx + rx + 3} y2={cy - 14} stroke={fill} strokeWidth={4.5} strokeLinecap="round" />
      <ellipse cx={cx + rx + 7} cy={cy - 17} rx={8} ry={6.5} fill={fill} stroke={INK} strokeWidth={1.5} />
      <ellipse cx={cx + rx + 15} cy={cy - 14.5} rx={6} ry={3.6} fill={fill} stroke={INK} strokeWidth={1.3} />
      <circle cx={cx + rx + 20.5} cy={cy - 15.5} r={1.6} fill={INK} />
      <path d={`M ${cx + rx + 2} ${cy - 22} q -6 3 -4 12 q 4 -2 6 -9 z`} fill={coat && coat[0] !== coat[1] ? COAT_A : "#a89f8c"} stroke={INK} strokeWidth={1.1} />
      <circle cx={cx + rx + 9} cy={cy - 19} r={1.3} fill={INK} />
      {mark && mark[0] === 0 && (
        <g transform={`translate(${cx - 6}, ${cy - ry - 13})`}>
          <polygon points="0,0 10,0 5,5" fill="#7c6f9e" />
          <polygon points="0,10 10,10 5,5" fill="#7c6f9e" />
        </g>
      )}
      <text x={4} y={12} fontSize={13} fill={color} fontWeight={700}>
        {hound.sex === "female" ? "♀" : "♂"}
      </text>
    </g>
  );
}

// ------------------------------------------------------------------------------- kennel cards

const CARD_W = 108;
const CARD_H = 188;

function HoundCard(props: { hound: Hound; state: State; x: number; selected: boolean; onClick: () => void; fresh: boolean }) {
  const { hound, state, x, selected, onClick, fresh } = props;
  const [shown, setShown] = useState(!fresh);
  useEffect(() => {
    if (fresh) {
      const t = setTimeout(() => setShown(true), 30);
      return () => clearTimeout(t);
    }
  }, [fresh]);
  const champion = state.champion === hound.id;
  const arrived = state.traits.filter((t) => t.arrived);
  const ev = state.event?.id;
  return (
    <g onClick={onClick} style={{ cursor: "pointer", transform: `translate(${x}px, ${shown ? 0 : 30}px)`, opacity: shown ? 1 : 0, transition: "transform 450ms ease, opacity 450ms ease" }}>
      <rect width={CARD_W - 6} height={CARD_H} rx={10} fill="#fff" stroke={selected ? YOU : champion ? "#b8901c" : LINE} strokeWidth={selected ? 3 : 1.5} />
      <g transform="translate(6, 6)">
        <HoundFigure hound={hound} traits={state.traits} color={YOU} />
      </g>
      <text x={7} y={86} fontSize={12} fontWeight={700} fill={INK}>
        {hound.name}
      </text>
      <text x={CARD_W - 11} y={86} fontSize={9.5} textAnchor="end" fill={champion ? "#8a6a10" : MUTED}>
        {champion ? "★ champ" : hound.puppy ? `age ${hound.age}` : "founder"}
      </text>
      {arrived.map((t, i) => {
        const h = hound.traits[t.id];
        if (!h) return null;
        return (
          <text key={t.id} x={7} y={100 + i * 11.5} fontSize={9.5} fill={INK}>
            <tspan fill={MUTED}>{SHORT[t.draw] ?? t.name}: </tspan>
            {shortPhenotype(h.phenotype)}
            <tspan fill={h.genotype ? YOU : MUTED} fontWeight={700}>
              {" "}
              {h.genotype ?? "?"}
            </tspan>
          </text>
        );
      })}
      <text x={7} y={CARD_H - 19} fontSize={9.5} fill={MUTED}>
        {state.events.map((e) => (
          <tspan key={e.id} fontWeight={e.id === ev ? 700 : 400} fill={e.id === ev ? INK : MUTED}>
            {e.id.slice(0, 1).toUpperCase() + e.id.slice(1, 3)} {hound.race[e.id]}{"  "}
          </tspan>
        ))}
      </text>
      <text x={7} y={CARD_H - 6} fontSize={9.5} fill="#7c6f9e">
        {hound.retires_in !== undefined ? (hound.retires_in === 0 ? "⧗ retires this round" : `⧗ retires in ${hound.retires_in}`) : state.retires_next === hound.id ? "oldest: retires next" : ""}
      </text>
    </g>
  );
}

// ------------------------------------------------------------------------------- the circuit

const TRACK = { cx: 270, cy: 128, rx: 228, ry: 98 };

function lanePoint(t: number, lane: number): [number, number] {
  const a = -Math.PI / 2 + 2 * Math.PI * t;
  return [TRACK.cx + (TRACK.rx + lane) * Math.cos(a), TRACK.cy + (TRACK.ry + lane) * Math.sin(a)];
}

function Circuit({ state, round, rounds }: { state: State; round: number; rounds: number }) {
  const race = state.races.length ? state.races[state.races.length - 1] : null;
  const [t, setT] = useState(1);
  const seen = useRef(state.races.length);
  useEffect(() => {
    if (state.races.length === seen.current) return;
    seen.current = state.races.length;
    let frame = 0;
    const start = performance.now();
    const step = (now: number) => {
      const p = Math.min(1, (now - start) / 1600);
      setT(1 - Math.pow(1 - p, 3));
      if (p < 1) frame = requestAnimationFrame(step);
    };
    setT(0);
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [state.races.length]);
  const target = (side: "student" | "opponent") => {
    if (!race) return 0;
    if (race.winner === "tie" || race.winner === side) return 1;
    const mine = side === "student" ? race.student : race.rival;
    const other = side === "student" ? race.rival : race.student;
    const gap = mine && other ? Math.min(0.2, 0.05 + 0.03 * Math.abs(other.score - mine.score)) : 0.25;
    return 1 - gap;
  };
  const [sx, sy] = lanePoint(t * target("student"), -12);
  const [rx, ry] = lanePoint(t * target("opponent"), 12);
  const [fx1, fy1] = lanePoint(0, -28);
  const [fx2, fy2] = lanePoint(0, 28);
  const champ = state.kennel.find((h) => h.id === state.champion);
  return (
    <svg viewBox="0 0 540 256" width="100%" style={{ display: "block", maxHeight: 256 }}>
      <ellipse cx={TRACK.cx} cy={TRACK.cy} rx={TRACK.rx} ry={TRACK.ry} fill="none" stroke="#e7e1d3" strokeWidth={56} />
      <ellipse cx={TRACK.cx} cy={TRACK.cy} rx={TRACK.rx} ry={TRACK.ry} fill="none" stroke="#fff" strokeWidth={1.5} strokeDasharray="6 6" />
      <ellipse cx={TRACK.cx} cy={TRACK.cy} rx={TRACK.rx - 28} ry={TRACK.ry - 28} fill="#eef3e6" stroke={LINE} />
      <line x1={fx1} y1={fy1} x2={fx2} y2={fy2} stroke={INK} strokeWidth={3} strokeDasharray="4 3" />
      <text x={TRACK.cx + 8} y={TRACK.cy - TRACK.ry + 4} fontSize={10} fill={MUTED}>
        start / finish
      </text>
      <text x={TRACK.cx} y={TRACK.cy - 34} textAnchor="middle" fontSize={12} fill={MUTED}>
        Round {Math.min(round, rounds)} of {rounds}
      </text>
      <text x={TRACK.cx} y={TRACK.cy - 16} textAnchor="middle" fontSize={20} fontWeight={700} fill={INK}>
        {state.event ? state.event.name : "Season over"}
      </text>
      <text x={TRACK.cx} y={TRACK.cy + 6} textAnchor="middle" fontSize={12} fill={YOU}>
        {champ && state.event ? `Your champion: ${champ.name} (${champ.race[state.event.id]})` : "Pick a champion from your kennel"}
      </text>
      {race && (
        <g>
          <text x={TRACK.cx} y={TRACK.cy + 26} textAnchor="middle" fontSize={11} fill={MUTED}>
            Last race (round {race.round}, {eventName(state, race.event)})
          </text>
          <text x={TRACK.cx} y={TRACK.cy + 42} textAnchor="middle" fontSize={12} fill={INK}>
            <tspan fill={YOU}>{race.student ? `${race.student.name} ${race.student.score}` : "no runner"}</tspan>
            {"  vs  "}
            <tspan fill={RIVAL}>{race.rival ? `${race.rival.name} ${race.rival.score}` : "no runner"}</tspan>
          </text>
          <text x={TRACK.cx} y={TRACK.cy + 58} textAnchor="middle" fontSize={12} fontWeight={700} fill={race.winner === "student" ? YOU : race.winner === "opponent" ? RIVAL : MUTED}>
            {race.winner === "tie" ? "Dead heat: no points" : `${race.winner === "student" ? "You win" : "Rival wins"}${race.photo_finish ? " (photo finish)" : ""}`}
          </text>
        </g>
      )}
      <g style={{ transition: "opacity 200ms" }}>
        <circle cx={sx} cy={sy} r={10} fill={YOU} stroke="#fff" strokeWidth={2} />
        <text x={sx} y={sy + 4} textAnchor="middle" fontSize={10} fontWeight={700} fill="#fff">
          Y
        </text>
        <circle cx={rx} cy={ry} r={10} fill={RIVAL} stroke="#fff" strokeWidth={2} />
        <text x={rx} y={ry + 4} textAnchor="middle" fontSize={10} fontWeight={700} fill="#fff">
          R
        </text>
      </g>
    </svg>
  );
}

// ------------------------------------------------------------------------------- panels

const panelBox: CSSProperties = { background: "#fff", border: `1px solid ${LINE}`, borderRadius: 12, padding: 12, display: "grid", gap: 8, alignContent: "start" };
const primary: CSSProperties = { padding: "7px 16px", borderRadius: 999, border: "none", background: YOU, color: "#fff", fontWeight: 700, cursor: "pointer" };
const ghost: CSSProperties = { padding: "6px 12px", borderRadius: 999, border: `1.5px solid ${YOU}`, background: "transparent", color: YOU, cursor: "pointer" };
const chip = (on: boolean): CSSProperties => ({ padding: "4px 10px", borderRadius: 999, border: `1.5px solid ${YOU}`, background: on ? YOU : "transparent", color: on ? "#fff" : YOU, cursor: "pointer", fontSize: 12 });

function MiniHound({ hound, state, small }: { hound: Hound; state: State; small?: boolean }) {
  return (
    <div style={{ textAlign: "center" }}>
      <svg viewBox="0 0 106 78" width={small ? 66 : 96} height={small ? 48 : 70}>
        <HoundFigure hound={hound} traits={state.traits} color={YOU} />
      </svg>
      <div style={{ fontSize: 12, fontWeight: 700 }}>
        {hound.name} {hound.sex === "female" ? "♀" : "♂"}
      </div>
    </div>
  );
}

function PunnettGrid(props: { top: string[]; side: string[]; cells: (string | null)[]; options: string[]; onCell: (i: number) => void }) {
  const { top, side, cells, options, onCell } = props;
  const size = 60;
  return (
    <svg viewBox={`0 0 ${30 + 2 * size} ${24 + 2 * size}`} width={30 + 2 * size} height={24 + 2 * size}>
      {top.map((g, i) => (
        <text key={`t${i}`} x={30 + i * size + size / 2} y={16} textAnchor="middle" fontSize={13} fontWeight={700} fill={INK}>
          {g}
        </text>
      ))}
      {side.map((g, i) => (
        <text key={`s${i}`} x={14} y={24 + i * size + size / 2 + 4} textAnchor="middle" fontSize={13} fontWeight={700} fill={INK}>
          {g}
        </text>
      ))}
      {cells.map((c, i) => {
        const col = i % 2;
        const row = Math.floor(i / 2);
        const x = 30 + col * size;
        const y = 24 + row * size;
        return (
          <g key={i} onClick={() => onCell(i)} style={{ cursor: "pointer" }}>
            <rect x={x + 2} y={y + 2} width={size - 4} height={size - 4} rx={8} fill={c === null ? "#f3f1ea" : "#e8efff"} stroke={c === null ? LINE : YOU} strokeWidth={1.5} style={{ transition: "fill 200ms" }} />
            {c === null ? (
              <text x={x + size / 2} y={y + size / 2 + 4} textAnchor="middle" fontSize={11} fill={MUTED}>
                click
              </text>
            ) : (
              wrap(c, 10).map((line, j, all) => (
                <text key={j} x={x + size / 2} y={y + size / 2 + 4 + (j - (all.length - 1) / 2) * 12} textAnchor="middle" fontSize={9.5} fill={INK}>
                  {line}
                </text>
              ))
            )}
          </g>
        );
      })}
    </svg>
  );
}

// ------------------------------------------------------------------------------- the game

export default function Game({ view, act, busy, error }: GameProps) {
  const state = view.state as State;
  const moves = view.student_moves as any[];
  const [selected, setSelected] = useState<string[]>([]);
  const [mode, setMode] = useState<"auto" | "test">("auto");
  const [trait, setTrait] = useState<string | null>(null);
  const [cells, setCells] = useState<(string | null)[]>([null, null, null, null]);
  const [cer, setCer] = useState({ claim: "", evidence: "", reasoning: "" });
  const [showCer, setShowCer] = useState(false);
  const known = useRef<Set<string> | null>(null);
  const [fresh, setFresh] = useState<Set<string>>(new Set());

  useEffect(() => {
    const ids = new Set(state.kennel.map((h) => h.id));
    if (known.current) setFresh(new Set([...ids].filter((id) => !known.current!.has(id))));
    known.current = ids;
    setSelected((s) => s.filter((id) => ids.has(id)));
    setMode("auto");
    setTrait(null);
    setCells([null, null, null, null]);
  }, [view.round]);

  const kennel = state.kennel;
  const pick = selected.map((id) => kennel.find((h) => h.id === id)).filter(Boolean) as Hound[];
  const mother = pick.find((h) => h.sex === "female");
  const father = pick.find((h) => h.sex === "male");
  const breeding = pick.length === 2 && mother && father;
  const single = pick.length === 1 ? pick[0] : null;
  const traitOf = (id: string | null) => state.traits.find((t) => t.id === id) ?? null;
  const breedTraits = breeding ? [...new Set(moves.filter((m) => m.type === "breed" && m.mother === mother!.id && m.father === father!.id).map((m) => m.trait as string))] : [];
  const testTraits = single ? moves.filter((m) => m.type === "test_cross" && m.hound === single.id).map((m) => m.trait as string) : [];
  const canEnter = single ? moves.some((m) => m.type === "enter" && m.hound === single.id) : false;
  const needCer = view.cer.mode === "mandatory";
  const cerDone = (["claim", "evidence", "reasoning"] as const).every((k) => cer[k].trim().length >= view.cer.min_chars);

  function toggle(id: string) {
    const h = kennel.find((x) => x.id === id)!;
    setMode("auto");
    setTrait(null);
    setCells([null, null, null, null]);
    setSelected((s) => {
      if (s.includes(id)) return s.filter((x) => x !== id);
      const others = s.map((x) => kennel.find((k) => k.id === x)!).filter((k) => k && k.sex !== h.sex);
      return [...others.slice(0, 1).map((k) => k.id), id];
    });
  }

  function cycle(i: number) {
    const t = traitOf(trait);
    if (!t) return;
    setCells((c) => {
      const next = [...c];
      const at = next[i] === null ? -1 : t.phenotypes.indexOf(next[i]!);
      next[i] = t.phenotypes[(at + 1) % t.phenotypes.length];
      return next;
    });
  }

  function breed() {
    if (!breeding || !trait || cells.some((c) => c === null)) return;
    const prediction: Record<string, number> = {};
    for (const c of cells) prediction[c!] = (prediction[c!] ?? 0) + 1;
    act({ type: "breed", mother: mother!.id, father: father!.id, trait, prediction, ...(view.cer.mode !== "off" && { reasoning: cer }) });
    setSelected([]);
    setCer({ claim: "", evidence: "", reasoning: "" });
  }

  const last = state.last ?? {};
  const lastLine = (() => {
    const bits: string[] = [];
    const s = last.student;
    if (s?.kind === "breed") {
      bits.push(s.correct ? `Your Punnett grid was right (+${s.points})` : "Your Punnett grid was not right");
      const pup = kennel.find((h) => h.id === s.puppy);
      bits.push(s.puppy ? `${pup ? pup.name : "a puppy"} was born` : "the puppy was not born: that line ends");
    } else if (s?.kind === "test_cross") {
      const h = kennel.find((x) => x.id === s.hound);
      bits.push(`Test cross: ${h ? h.name : "your hound"} is ${s.genotype} for ${traitOf(s.trait)?.name ?? s.trait}`);
    } else if (s?.kind === "rest") bits.push("You just raced");
    if (last.rival?.kind === "breed") bits.push(last.rival.lost ? "the rival lost a litter" : "the rival bred a puppy");
    for (const h of last.left ?? []) if (h.side === "student") bits.push(`${h.name} retired${h.why === "fade" ? " (faded)" : ""}`);
    for (const h of last.joined ?? []) if (h.side === "student") bits.push(`${h.name} joined`);
    return bits.length ? `Round ${last.round}: ${bits.join(" · ")}.` : "Pick a champion, then breed, test cross, or just race.";
  })();

  const t = traitOf(trait);
  const motherTrait = breeding && t ? mother!.traits[t.id] : null;
  const fatherTrait = breeding && t ? father!.traits[t.id] : null;

  let panel: ReactElement;
  if (view.over) {
    panel = (
      <div style={panelBox}>
        <strong>Season over</strong>
        <span>
          You {view.scores.student} · Rival {view.scores.opponent}
        </span>
      </div>
    );
  } else if (single && mode === "test") {
    const tt = traitOf(trait);
    panel = (
      <div style={panelBox}>
        <strong>Test cross</strong>
        <MiniHound hound={single} state={state} />
        <span style={{ fontSize: 12, color: MUTED }}>Pick the trait to test:</span>
        <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
          {testTraits.map((id) => (
            <button key={id} style={chip(trait === id)} onClick={() => setTrait(id)}>
              {traitOf(id)?.name}
            </button>
          ))}
        </div>
        {tt && (
          <div style={{ fontSize: 13 }}>
            {single.name} shows <b>{single.traits[tt.id]?.phenotype}</b>. Partner: a tester hound <b>{tt.tester?.genotype}</b> ({tt.tester?.phenotype}) from the circuit stud.
          </div>
        )}
        <div style={{ display: "flex", gap: 8 }}>
          <button style={primary} disabled={!tt || busy} onClick={() => tt && act({ type: "test_cross", hound: single.id, trait: tt.id })}>
            {busy ? "…" : "Test cross"}
          </button>
          <button style={ghost} onClick={() => setMode("auto")}>
            Back
          </button>
        </div>
      </div>
    );
  } else if (breeding) {
    panel = (
      <div style={panelBox}>
        <strong>Breeding</strong>
        <div style={{ display: "flex", justifyContent: "space-around" }}>
          <MiniHound hound={mother!} state={state} small />
          <span style={{ alignSelf: "center", fontSize: 18 }}>×</span>
          <MiniHound hound={father!} state={state} small />
        </div>
        {breedTraits.length === 0 ? (
          <span style={{ fontSize: 13, color: MUTED }}>You don't know both parents' genotypes for any trait yet. Test cross one of them first, or pick another pair.</span>
        ) : (
          <>
            <span style={{ fontSize: 12, color: MUTED }}>Trait to predict:</span>
            <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
              {breedTraits.map((id) => (
                <button
                  key={id}
                  style={chip(trait === id)}
                  onClick={() => {
                    setTrait(id);
                    setCells([null, null, null, null]);
                  }}
                >
                  {traitOf(id)?.name}
                </button>
              ))}
            </div>
          </>
        )}
        {t && motherTrait?.gametes && fatherTrait?.gametes && (
          <>
            <span style={{ fontSize: 11.5, color: MUTED }}>
              <b style={{ color: INK }}>{t.name}</b> ({t.pattern}). Top: {mother!.name} {motherTrait.genotype}. Side: {father!.name} {fatherTrait.genotype}. Click each box to choose what that puppy shows.
            </span>
            <div style={{ display: "flex", justifyContent: "center" }}>
              <PunnettGrid top={motherTrait.gametes} side={fatherTrait.gametes} cells={cells} options={t.phenotypes} onCell={cycle} />
            </div>
            {view.cer.mode !== "off" && (needCer || showCer) ? (
              <div style={{ display: "grid", gap: 3 }}>
                <span style={{ fontSize: 11, color: MUTED }}>
                  {needCer ? "Required" : "Optional"}: your claim, evidence, and reasoning ({view.cer.min_chars}+ characters each, +{view.cer.bonus})
                </span>
                {(["claim", "evidence", "reasoning"] as const).map((k) => (
                  <input key={k} placeholder={k} value={cer[k]} onChange={(e) => setCer({ ...cer, [k]: e.target.value })} style={{ fontSize: 12, padding: "3px 6px" }} />
                ))}
              </div>
            ) : null}
            <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
              <button style={primary} disabled={busy || cells.some((c) => c === null) || (needCer && !cerDone)} onClick={breed}>
                {busy ? "…" : "Breed"}
              </button>
              {view.cer.mode === "optional" && !showCer && (
                <button style={{ background: "none", border: "none", color: YOU, cursor: "pointer", fontSize: 12 }} onClick={() => setShowCer(true)}>
                  Explain your thinking (+{view.cer.bonus})
                </button>
              )}
            </div>
          </>
        )}
      </div>
    );
  } else if (single) {
    panel = (
      <div style={panelBox}>
        <strong>{single.name}</strong>
        <MiniHound hound={single} state={state} />
        <div style={{ fontSize: 12, color: MUTED }}>
          Racing score (game rule):{" "}
          {state.events.map((e) => (
            <span key={e.id} style={{ marginRight: 6, fontWeight: e.id === state.event?.id ? 700 : 400, color: e.id === state.event?.id ? INK : MUTED }}>
              {e.name} {single.race[e.id]}
            </span>
          ))}
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          {canEnter && (
            <button style={primary} disabled={busy} onClick={() => act({ type: "enter", hound: single.id })}>
              Enter as champion
            </button>
          )}
          {state.champion === single.id && <span style={{ color: "#8a6a10", fontSize: 13 }}>★ Your champion this round</span>}
          {testTraits.length > 0 && (
            <button
              style={ghost}
              onClick={() => {
                setMode("test");
                setTrait(testTraits[0]);
              }}
            >
              Test cross…
            </button>
          )}
        </div>
        <span style={{ fontSize: 12, color: MUTED }}>Select a hound of the other sex to open the breeding panel.</span>
      </div>
    );
  } else {
    panel = (
      <div style={panelBox}>
        <strong>Your turn</strong>
        <span style={{ fontSize: 13 }}>Click a hound to enter it as champion or test cross it. Select a female and a male to breed them.</span>
        <span style={{ fontSize: 12, color: MUTED }}>Rival kennel ({state.rival.length}):</span>
        <svg viewBox={`0 0 ${Math.max(1, state.rival.length) * 70} 74`} width="100%" style={{ maxHeight: 74 }}>
          {state.rival.map((h, i) => (
            <g key={h.id} transform={`translate(${i * 70}, 0) scale(0.62)`}>
              <HoundFigure hound={h} traits={state.traits} color={RIVAL} />
              <text x={10} y={104} fontSize={15} fill={RIVAL} fontWeight={700}>
                {h.name}
              </text>
            </g>
          ))}
        </svg>
        <button style={{ ...ghost, justifySelf: "start" }} disabled={busy} onClick={() => act({ type: "rest" })}>
          Just race
        </button>
      </div>
    );
  }

  const coatInfo = state.traits.find((x) => x.draw === "coat");
  const nextArrival = state.arrivals[0];
  const nextJoin = state.joining[0];
  return (
    <div style={{ background: PAPER, color: INK, padding: 10, display: "grid", gap: 8, fontFamily: "system-ui, sans-serif", maxWidth: 900, margin: "0 auto", minHeight: "100vh", boxSizing: "border-box", alignContent: "start" }}>
      <header style={{ display: "flex", gap: 14, alignItems: "center", flexWrap: "wrap", background: "#fff", border: `1px solid ${LINE}`, borderRadius: 12, padding: "8px 12px" }}>
        <strong>
          Round {Math.min(view.round, view.rounds)} of {view.rounds}
        </strong>
        <span>Event: {state.event ? state.event.name : "—"}</span>
        <span style={{ color: YOU, fontWeight: 700 }}>■ You {view.scores.student}</span>
        <span style={{ color: RIVAL, fontWeight: 700 }}>■ Rival {view.scores.opponent}</span>
        <span style={{ color: MUTED, fontSize: 12 }}>{view.over ? "Season over" : "Your turn"}</span>
        <span style={{ color: MUTED, fontSize: 12, marginLeft: "auto" }}>
          {nextArrival ? `Round ${nextArrival.round}: ${nextArrival.trait} arrives` : ""}
          {nextJoin ? `${nextArrival ? " · " : ""}round ${nextJoin.round}: ${state.joining.filter((j) => j.round === nextJoin.round).map((j) => j.name).join(" and ")} join` : ""}
        </span>
      </header>
      <div style={{ fontSize: 13, color: INK }}>{lastLine}</div>
      {error && <div style={{ color: "#c0392b", fontSize: 13 }}>{error}</div>}
      <div style={{ display: "grid", gridTemplateColumns: "minmax(0, 1fr) 320px", gap: 10, alignItems: "start" }}>
        <div style={{ background: "#fff", border: `1px solid ${LINE}`, borderRadius: 12 }}>
          <Circuit state={state} round={view.round} rounds={view.rounds} />
        </div>
        {panel}
      </div>
      <svg viewBox={`0 0 ${Math.max(7, kennel.length) * CARD_W} ${CARD_H + 4}`} width="100%" style={{ display: "block" }}>
        {kennel.map((h, i) => (
          <HoundCard key={h.id} hound={h} state={state} x={i * CARD_W + 2} selected={selected.includes(h.id)} onClick={() => toggle(h.id)} fresh={fresh.has(h.id)} />
        ))}
      </svg>
      <footer style={{ fontSize: 10.5, color: MUTED, display: "flex", columnGap: 10, rowGap: 2, flexWrap: "wrap", alignItems: "center", lineHeight: 1.35 }}>
        <span>
          <b style={{ color: YOU }}>Y ■</b> you · <b style={{ color: RIVAL }}>R ■</b> rival · ♀ female · ♂ male · <b style={{ color: YOU }}>L/l</b> genotype known · <b>?</b> not known yet · ★ champion · ⧗ fades and retires
        </span>
        <span>
          Coat: <span style={{ color: COAT_A }}>●</span> {coatInfo?.viable[0] ?? "first color"} · <span style={{ color: COAT_A }}>●</span>
          <span style={{ color: "#aaa" }}>○</span> {coatInfo && coatInfo.viable.length > 2 ? coatInfo.viable[1] : "both"} · <span style={{ color: "#aaa" }}>○</span> {coatInfo?.viable.slice(-1)[0] ?? "second color"} · grey: trait not arrived yet
        </span>
        <span>
          Patterns:{" "}
          {state.traits.map((tr, i) => (
            <span key={tr.id}>
              {i ? " · " : ""}
              {SHORT[tr.draw] ?? tr.name} {tr.pattern}
              {tr.arrived ? "" : ` (round ${tr.arrives})`}
            </span>
          ))}
        </span>
        <span>Racing scores are a game rule, not science.</span>
      </footer>
    </div>
  );
}
