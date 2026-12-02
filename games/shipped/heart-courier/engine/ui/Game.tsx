import { useEffect, useId, useState, type ReactNode } from "react";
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
  Piece,
  Reasoning,
  Row,
  Screen,
  TextLines,
  boardWidth,
  category,
  emptyReasoning,
  lastEvent,
  reasoningAsked,
  reasoningReady,
  topicColor,
  topicName,
  useBoardSpace,
  withReasoning,
  wrapWords,
} from "./kit";

// Heart Courier's screen, built with the screen kit (./kit).
// The board is the level's loop of stops. When the pack gives the loop a picture (the circulation),
// the board is one schematic drawing: the heart in the middle (its right side on the viewer's left,
// as textbook figures draw it), split by the septum and the wall between atria and ventricles into
// four chambers, the ventricles bigger than the atria; the lungs above it as two lobes, with the
// pulmonary arteries running into them and a pulmonary vein back to the left atrium; the aorta
// arching over to the arteries down the right, the veins coming home up the left, and a capillary
// bed, a mesh of fine vessels, in a block of tissue at the bottom. Every stretch of the loop is a
// vessel (between a chamber and the next: the opening with its valve); each stop is a place in the
// drawing, where the student's cell and the rival's cell sit, and the stretch your cell has
// travelled this loop is lit on the vessels.
// Every place's name has its own spot, measured in the board's font and laid out so no two names,
// valve-gate badges or cells overlap (a chamber's name inside its chamber). Text is at least as big
// on screen as the side panel's. Without a picture, the stops are stations round the edge of the stage.
// A stop shows its name only once the cell has reached it (and never while its name would give the
// current answer away: the engine leaves it out of view.state). The drawing shows shapes, never
// names or arrows ahead of the cell. Valve gates sit by their valves once a level adds them: the AV
// valves' just outside the heart at the wall, the semilunar valves' above the heart where the
// great arteries leave.
// The race is counted in answers (view.state race): the HUD shows each side's count of this loop's goal.
// The side panel holds the textbook's sentence after a wrong answer (a few lines, the rest on
// request), the one question with any picture it names, its choices (or, for a typed question, a box in
// the textbook's sentence; for a match, a pick for each part), and the Answer button.
// In a narrow frame the side panel comes first.
// The screen shows only what view.state holds: it never works out an answer.

type Ask = "next" | "from" | "choose" | "fill" | "type" | "match";
type Picture = "thick-wall" | "thin-wall" | "thin-wall-valve" | "away-from-heart" | "toward-heart";

interface Stop {
  name: string | null; // null: not reached yet, or hidden for this question
  reached: boolean;
  place: string | null; // where the stop sits in the route's picture
}

interface Gate {
  id: string;
  at: number; // the gate sits on the stretch from stop `at` to the next
  label: string | null; // named once passed
  current: boolean;
  concept: string;
}

interface Question {
  id: string;
  ask: Ask;
  concept: string;
  choices: string[];
  reasoning: boolean;
  gate: boolean;
  counts: boolean; // false: on the way between the level's stops, or asked again after a mistake
  again: boolean; // asked again after a mistake
  prompt?: string;
  before?: string; // fill, type: the textbook's sentence around the blank
  after?: string;
  left?: string[]; // match: the parts to match, each to one of `choices`
  picture?: Picture;
}

type Mastery =
  | { kind: "streak"; have: number; need: number }
  | { kind: "loop"; misses: number; max_misses: number; left: number }
  | { kind: "walk"; left: number };

interface State {
  levels: { id: string; title: string; concept: string }[];
  level: number;
  cleared: number;
  cer: "none" | "end" | "each";
  mastery: Mastery;
  route: { stops: Stop[]; lit: number[]; gates: Gate[]; concept: string; diagram?: string | null };
  cell: number;
  rival: number;
  loop_start: number;
  question: Question;
  // the loop race, counted in answers: right answers that moved your cell, and the rival's one-stop steps, out of `goal`
  race: { loop: number; steps: { student: number; opponent: number }; answers: { student: number; opponent: number }; goal: number; loops: { student: number; opponent: number } };
  last: { correct: boolean; ask: Ask; cleared: boolean; level_title: string; quote: { text: string; passage: string }[]; moved?: number } | null;
  history: { level: number; correct: boolean }[];
  done: boolean;
}

const ASK_NAME: Record<Ask, string> = { next: "Next stop", from: "Came from", choose: "Choose", fill: "Fill in", type: "Type it", match: "Match" };
const LETTERS = ["A", "B", "C", "D"];
const BUTTON = "Answer"; // move_names.answer
const H = 540; // the board's height in board units
const PANEL_TEXT = 17; // the side panel's body text, in px: names on the board are at least this big on screen
const TO_LUNGS = category(4); // vessels and chambers whose blood is on its way to the lungs
const FROM_LUNGS = category(3); // ... and whose blood comes from the lungs

/** Whether the frame is narrow enough for the kit to stack the board and the side panel. */
function useNarrow(query = "(max-width: 720px)") {
  const [narrow, setNarrow] = useState(() => typeof window !== "undefined" && !!window.matchMedia?.(query).matches);
  useEffect(() => {
    const m = window.matchMedia?.(query);
    if (!m) return;
    const on = () => setNarrow(m.matches);
    on();
    m.addEventListener("change", on);
    return () => m.removeEventListener("change", on);
  }, [query]);
  return narrow;
}

// ------------------------------------------------------------------------- the circulation picture

interface P {
  x: number;
  y: number;
}

interface Box {
  x0: number;
  y0: number;
  x1: number;
  y1: number;
}

interface NameSpot {
  box: Box; // where the stop's name goes, sized for the place's usual name
  max: number; // characters per line
}

interface Vessel {
  pts: P[]; // the cell's path along this stretch
  tube: P[]; // the vessel drawn for it (inside the heart: the opening in the wall)
  core: number; // the vessel's width (0: an opening between two chambers)
  wall: number; // its wall: thicker for arteries, thinner for veins, finest for capillaries
  side: "to" | "from";
}

let measurer: CanvasRenderingContext2D | null | undefined;
const measured = new Map<string, number>();

/** A line's width on the board at `size`, measured in the board's own bold font (estimated where it can't be). */
function textWidth(text: string, size: number): number {
  const key = `${size.toFixed(2)}|${text}`;
  const known = measured.get(key);
  if (known !== undefined) return known;
  let w = text.length * size * 0.6;
  try {
    if (measurer === undefined) measurer = document.createElement("canvas").getContext("2d");
    if (measurer) {
      measurer.font = `800 ${size}px ${getComputedStyle(document.body).fontFamily || "sans-serif"}`;
      w = measurer.measureText(text).width * 1.04;
    }
  } catch {
    // keep the estimate
  }
  measured.set(key, w);
  return w;
}

function boxAt(x: number, y: number, w: number, h: number, ax: "start" | "middle" | "end", ay: "top" | "middle" | "bottom"): Box {
  const x0 = ax === "start" ? x : ax === "end" ? x - w : x - w / 2;
  const y0 = ay === "top" ? y : ay === "bottom" ? y - h : y - h / 2;
  return { x0, y0, x1: x0 + w, y1: y0 + h };
}

function meets(a: Box, b: Box, pad = 0) {
  return a.x0 < b.x1 + pad && b.x0 < a.x1 + pad && a.y0 < b.y1 + pad && b.y0 < a.y1 + pad;
}

function around(p: P, rad: number): Box {
  return { x0: p.x - rad, y0: p.y - rad, x1: p.x + rad, y1: p.y + rad };
}

function inside(p: P, poly: P[]) {
  let hit = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const a = poly[i];
    const b = poly[j];
    if (a.y > p.y !== b.y > p.y && p.x < ((b.x - a.x) * (p.y - a.y)) / (b.y - a.y) + a.x) hit = !hit;
  }
  return hit;
}

/** Whether a box touches the polygon (or comes within `pad` of it). */
function touches(b: Box, poly: P[], pad = 0) {
  const g = { x0: b.x0 - pad, y0: b.y0 - pad, x1: b.x1 + pad, y1: b.y1 + pad };
  for (let i = 0; i <= 8; i++)
    for (let j = 0; j <= 4; j++) if (inside({ x: g.x0 + ((g.x1 - g.x0) * i) / 8, y: g.y0 + ((g.y1 - g.y0) * j) / 4 }, poly)) return true;
  return poly.some((p) => p.x > g.x0 && p.x < g.x1 && p.y > g.y0 && p.y < g.y1);
}

/**
 * The schematic drawing's geometry for a board W x H whose names are `f` units tall: the heart in
 * the middle (its right side on the viewer's left), the lungs above it, the arteries down the right,
 * the veins down the left and the capillary bed in a block of tissue at the bottom. Every place has
 * a spot for the cell (and one for the second cell when both share it) and a box for its name,
 * laid out so no two names, badges or cells overlap.
 */
function circulation(W: number, f: number) {
  const M = 12;
  const G = 12;
  const r = Math.min(18, Math.max(13, f * 0.8));
  const lh = f * 1.2;
  const padX = 6;
  const padY = 6;
  const size = (text: string, max: number) => {
    const lines = wrapWords(text, max);
    return { w: Math.max(...lines.map((l) => textWidth(l, f))) + 2 * padX, h: lines.length * lh + padY, max };
  };
  const longest = (text: string) => Math.max(...text.split(/\s+/).map((s) => s.length));
  const one = (text: string) => size(text, text.length);
  const two = (text: string) => size(text, longest(text));
  const name = (place: string) => place.replace(/-/g, " "); // the place's usual name, to make room for it
  const bw = textWidth("4✓", f) + 14; // a valve gate's badge
  const bh = f + 10;

  const cx = W / 2;
  const xL = M + r + 4; // the veins coming home, up the left
  const xR = W - xL; // the arteries going out, down the right
  const tr = Math.max(14, f * 0.7); // the two great arteries rise this far either side of the septum
  const R = 16; // a vessel's bends

  // the heart's widths: room for each chamber's name (and an atrium's cell beside it)
  const wv0 = 4 + 8 + two("right ventricle").w + 8;
  const wa0 = tr + 14 + two("right atrium").w + 10 + 2 * r + 8;
  const room = cx - xL - 6 - 2 * G;
  const wa = Math.min(room, Math.max(wa0, wv0));
  // the ventricles: as wide as the room at the wall allows (the AV-valve badges sit just outside it, clear of the veins)
  const wb = Math.min(wa, Math.max(wv0, cx - xL - 8 - G - bw - 8));
  const wv = wb;

  // the lungs: two lobes at the top, taller than wide; the pulmonary arteries reach them at yBr
  const lobeW = Math.max(2 * r + 8, Math.min(0.09 * W, 2.6 * f));
  const lobeH = Math.max(1.45 * lobeW, 3.1 * f);
  const lobes = [
    { x0: M + 2, x1: M + 2 + lobeW, y0: M, y1: M + lobeH },
    { x0: W - M - 2 - lobeW, x1: W - M - 2, y0: M, y1: M + lobeH },
  ];
  const yBr = M + lobeH * 0.45;
  const archY = Math.max(M + lobeH + G + 11, yBr + 7 + 6 + one("aorta").h + 6 + 11); // the aorta arches over the left atrium
  const hTop = archY + 11 + 8;

  // the heart's outline: two rounded tops (the atria), straight sides, and a point at the bottom
  const Rl = Math.max(16, Math.min(0.28 * (wa / 2), f));
  const arcY = (dx: number) => {
    // the outline's top at dx from the middle (0 <= dx <= wa)
    const c = Math.max(-1, Math.min(1, (dx - wa / 2) / (wa / 2)));
    return hTop + Rl - Rl * Math.sqrt(1 - c * c);
  };
  const cellCol = wa - 8 - r; // an atrium's cell: by the outer wall
  const yAV = Math.max(hTop + Rl + 6 + two("right atrium").h + 10, arcY(cellCol + r * 0.7) + 8 + 4 * r + 6 + 10); // the wall between atria and ventricles
  const vTop = yAV + 16; // a ventricle's name, under the wall
  const ySide = vTop + two("right ventricle").h + G + r; // the ventricles' cells, where the heart starts to narrow to its point
  const ease = (a: number, b: number, t: number) => a + (b - a) * t * t * (3 - 2 * t);
  const shape = (apex: number) => {
    const half = (y: number) => {
      const y1 = yAV - 4; // the atria keep their width down to the wall
      const y2 = yAV + 16; // the AV-valve badges, just outside
      if (y <= y1) return wa;
      if (y <= y2) return ease(wa, wb, (y - y1) / (y2 - y1));
      if (y <= ySide) return wb;
      return wb * Math.pow(Math.max(0, 1 - (y - ySide) / (apex - ySide)), 0.85);
    };
    const pts: P[] = [];
    for (let k = 0; k <= 28; k++) {
      const a = Math.PI - (Math.PI * k) / 28;
      pts.push({ x: cx + wa / 2 + (wa / 2) * Math.cos(a), y: hTop + Rl - Rl * Math.sin(a) });
    }
    for (let y = hTop + Rl + 4; y < apex; y += 4) pts.push({ x: cx + half(y), y });
    pts.push({ x: cx, y: apex });
    const right = pts.slice(0, -1);
    for (let k = right.length - 1; k > 0; k--) pts.push({ x: 2 * cx - right[k].x, y: right[k].y });
    return { half, pts };
  };

  // the body: three stops down each side, the first beside the heart's point, the last near the bottom
  const yD = H - M - 4; // the vessels into and out of the capillary bed
  const yC = yD - r - 6;
  const firstFree = (outline: P[], wl: number, wr: number, h: number) => {
    for (let y = ySide; y < yC; y += 2) {
      const left = boxAt(xL + r + G, y, wl, h, "start", "middle");
      const right = boxAt(xR - r - G, y, wr, h, "end", "middle");
      if (!touches(left, outline, G) && !touches(right, outline, G)) return y;
    }
    return yC;
  };
  // the ventricles go as deep as the body's names leave room for (two rows of two-line names above the last stops)
  const two2 = two(name("major-arteries")).h;
  let apex = ySide + r + 1.6 * f;
  let heart = shape(apex);
  let yA = firstFree(heart.pts, two(name("major-veins")).w, two(name("major-arteries")).w, two2);
  for (const d of [4.2, 3.6, 3, 2.4]) {
    const tryApex = ySide + d * f;
    const h = shape(tryApex);
    const y = firstFree(h.pts, two(name("major-veins")).w, two(name("major-arteries")).w, two2);
    if (y <= yC - 2 * (two2 + 6) && tryApex > apex) {
      apex = tryApex;
      heart = h;
      yA = y;
      break;
    }
  }
  const outline = heart.pts;
  const half = heart.half;
  const exitY = arcY(wa / 2 - tr); // where the great arteries leave, at the top

  // the spots: where a cell sits in each place, and where the second cell goes
  const spot: Record<string, { at: P; pair: P }> = {};
  const side = 2 * r + 6;
  const raCell = { x: cx - cellCol, y: yAV - 10 - r - 2 };
  spot["right-atrium"] = { at: raCell, pair: { x: 0, y: -side } };
  spot["left-atrium"] = { at: { x: 2 * cx - raCell.x, y: raCell.y }, pair: { x: 0, y: -side } };
  spot["right-ventricle"] = { at: { x: cx - (4 + 8 + r), y: ySide }, pair: { x: -side, y: 0 } };
  spot["left-ventricle"] = { at: { x: cx + (4 + 8 + r), y: ySide }, pair: { x: side, y: 0 } };
  const pc = { x: cx - tr, y: yBr };
  spot["pulmonary-circuit"] = { at: pc, pair: { x: side, y: 0 } };
  const lungs = { x: (lobes[1].x0 + lobes[1].x1) / 2, y: yBr };
  spot.lungs = { at: lungs, pair: { x: 0, y: side } };
  const aorticBadge = { x: cx + tr + R + 4 + bw / 2, y: archY };
  const aorta = { x: Math.min(xR - R - side - r, aorticBadge.x + bw / 2 + 8 + r), y: archY };
  spot.aorta = { at: aorta, pair: { x: side, y: 0 } };

  // the valve gates' badges: the AV valves just outside the heart at the wall, the semilunar ones
  // above the heart where the great arteries leave
  const badgeAt: Record<string, P> = {
    "right-atrium>right-ventricle": { x: cx - wb - 8 - bw / 2, y: yAV + 16 },
    "left-atrium>left-ventricle": { x: cx + wb + 8 + bw / 2, y: yAV + 16 },
    "right-ventricle>pulmonary-circuit": { x: cx - tr, y: archY },
    "left-ventricle>aorta": aorticBadge,
  };
  const badgeBox = (p: P): Box => boxAt(p.x, p.y, bw, bh, "middle", "middle");

  // the names: chambers inside their own chamber; the rest placed clear of each other
  const names: Record<string, NameSpot> = {};
  const fixed = (place: string, s: { w: number; h: number; max: number }, x: number, y: number, ax: "start" | "middle" | "end", ay: "top" | "middle" | "bottom") => {
    names[place] = { box: boxAt(x, y, s.w, s.h, ax, ay), max: s.max };
  };
  {
    const s = two(name("right-atrium"));
    const lo = tr + 14; // clear of the great artery rising by the septum
    const hi = cellCol - r - 10; // clear of the cell
    fixed("right-atrium", s, cx - Math.max(lo + s.w / 2, (lo + hi) / 2), yAV - 10, "middle", "bottom");
    fixed("left-atrium", s, cx + Math.max(lo + s.w / 2, (lo + hi) / 2), yAV - 10, "middle", "bottom");
    const v = two(name("right-ventricle"));
    fixed("right-ventricle", v, cx - (4 + 8 + (wv - 20 - v.w) / 2 + v.w / 2), vTop, "middle", "top");
    fixed("left-ventricle", v, cx + (4 + 8 + (wv - 20 - v.w) / 2 + v.w / 2), vTop, "middle", "top");
  }

  const yB = (yA + yC) / 2;
  const col: [string, number, "L" | "R"][] = [
    ["major-arteries", yA, "R"],
    ["minor-arteries", yB, "R"],
    ["arterioles", yC, "R"],
    ["major-veins", yA, "L"],
    ["minor-veins", yB, "L"],
    ["venules", yC, "L"],
  ];
  for (const [place, y] of col) spot[place] = { at: { x: col.find((c) => c[0] === place)![2] === "R" ? xR : xL, y }, pair: { x: 0, y: -side } };

  // the capillary bed's block needs at least room for its name on two lines
  const capTwo = two(name("capillary-beds"));
  const capZone = capTwo.w + 2 * 8;
  const blockTop = apex + G;
  const taken: Box[] = Object.values(names).map((n) => n.box);
  const cells: Box[] = [];
  for (const k of Object.keys(spot)) {
    cells.push(around(spot[k].at, r));
    cells.push(around({ x: spot[k].at.x + spot[k].pair.x, y: spot[k].at.y + spot[k].pair.y }, r));
  }
  const badges = Object.values(badgeAt).map(badgeBox);
  const clear = (b: Box, pad: number) =>
    b.x0 >= 2 && b.x1 <= W - 2 && b.y0 >= 2 && b.y1 <= H - 2 && !taken.some((t) => meets(b, t, pad)) && !cells.some((c) => meets(b, c, pad / 2)) && !badges.some((c) => meets(b, c, pad / 2));
  const lobeHit = (b: Box) => lobes.some((l) => meets(b, l));
  const choose = (place: string, options: Box[], max: number[], soft: (b: Box) => boolean = () => false) => {
    let pick = -1;
    for (const strict of [true, false])
      for (const pad of [G, 6, 0]) if (pick < 0) pick = options.findIndex((b) => clear(b, pad) && !touches(b, outline, pad / 2) && !(strict && soft(b)));
    if (pick < 0) pick = 0;
    names[place] = { box: options[pick], max: max[pick] };
    taken.push(options[pick]);
  };

  for (const [place, y, s] of col) {
    const text = name(place);
    const opts = [one(text), two(text)];
    const x = s === "R" ? xR - r - G : xL + r + G;
    const boxes = opts.map((o) => boxAt(x, y, o.w, o.h, s === "R" ? "end" : "start", "middle"));
    const inZone = (b: Box) => b.y1 > blockTop - G && b.x1 > cx - capZone / 2 - G + 0.5 && b.x0 < cx + capZone / 2 + G - 0.5;
    choose(place, boxes, opts.map((o) => o.max), inZone);
  }

  // the block of tissue fills the room the body's names leave
  let bx0 = xL + 24;
  let bx1 = xR - 24;
  const by1 = yD + 10;
  for (const [place, , s] of col) {
    const b = names[place].box;
    if (b.y1 <= blockTop) continue;
    if (s === "L") bx0 = Math.max(bx0, b.x1 + G);
    else bx1 = Math.min(bx1, b.x0 - G);
  }
  bx0 = Math.min(bx0, cx - capZone / 2);
  bx1 = Math.max(bx1, cx + capZone / 2);
  const block = { x0: bx0, y0: blockTop, x1: bx1, y1: by1 };
  {
    const c1 = one(name("capillary-beds"));
    const s = c1.w <= bx1 - bx0 - 16 ? c1 : capTwo;
    fixed("capillary-beds", s, cx, blockTop + 8, "middle", "top");
    taken.push(names["capillary-beds"].box);
  }
  const mesh = { x0: bx0 + 10, y0: names["capillary-beds"].box.y1 + 10, x1: bx1 - 10, y1: yD - 6 };
  const cap = { x: cx, y: Math.min(mesh.y0 + r + 4, (mesh.y0 + mesh.y1) / 2) };
  spot["capillary-beds"] = { at: cap, pair: { x: side, y: 0 } };
  cells.push(around(cap, r), around({ x: cap.x + side, y: cap.y }, r));

  // the names up top: the pulmonary circuit's beside its trunk, the aorta's over its arch, the lungs' on the lungs
  {
    const text = name("pulmonary-circuit");
    const opts = [one(text), two(text)];
    const right = Math.min(pc.x - r - G, badgeAt["right-ventricle>pulmonary-circuit"].x - bw / 2 - 6);
    const top = yBr + 7 + 6;
    const boxes = opts.map((o) => boxAt(right, top, o.w, o.h, "end", "top"));
    choose("pulmonary-circuit", boxes, opts.map((o) => o.max), lobeHit);
  }
  {
    const o = one(name("aorta"));
    const lo = cx + tr + 8 + G;
    const hi = lobes[1].x0 - G;
    const x = Math.max(lo + o.w / 2, Math.min(hi - o.w / 2, aorta.x));
    choose("aorta", [boxAt(x, archY - 11 - 6, o.w, o.h, "middle", "bottom"), boxAt(aorta.x, archY + 11 + 6, o.w, o.h, "middle", "top")], [o.max, o.max]);
  }
  {
    const o = one(name("lungs"));
    const lx = (lobes[0].x0 + lobes[0].x1) / 2;
    const x = Math.max(4 + o.w / 2, lx);
    // under the left lung where there is room, else on it (a name may lie over a lung, never over another name)
    choose("lungs", [boxAt(x, lobes[0].y1 + 6, o.w, o.h, "middle", "top"), boxAt(x, M, o.w, o.h, "middle", "top")], [o.max, o.max], (b) => b.y0 < lobes[0].y1);
  }

  // the vessels, one for each stretch of the loop (an opening in the wall between a chamber and the next)
  const raIn = { x: cx - half(raCell.y) + 2, y: raCell.y };
  const laTop = { x: 2 * cx - raCell.x, y: arcY(cellCol) + 4 };
  const avL = { x: cx - wb + 28, y: yAV };
  const avR = { x: cx + wb - 28, y: yAV };
  const capIn = { x: bx1 + 2, y: yD };
  const capOut = { x: bx0 - 2, y: yD };
  const at = (k: string) => spot[k].at;
  const vessels: Record<string, Vessel> = {
    "right-atrium>right-ventricle": { pts: [at("right-atrium"), avL, at("right-ventricle")], tube: [avL], core: 0, wall: 0, side: "to" },
    "right-ventricle>pulmonary-circuit": {
      pts: [at("right-ventricle"), { x: cx - tr, y: yAV + 8 }, { x: cx - tr, y: exitY }, pc],
      tube: [{ x: cx - tr, y: exitY }, pc],
      core: 12,
      wall: 3,
      side: "to",
    },
    "pulmonary-circuit>lungs": { pts: [pc, { x: lobes[1].x0 + 4, y: yBr }, lungs], tube: [pc, lungs], core: 9, wall: 2.5, side: "to" },
    "lungs>left-atrium": {
      pts: [lungs, { x: lungs.x, y: lobes[1].y1 - 6 }, laTop, at("left-atrium")],
      tube: [{ x: lungs.x, y: lobes[1].y1 - 8 }, laTop],
      core: 9,
      wall: 1.5,
      side: "from",
    },
    "left-atrium>left-ventricle": { pts: [at("left-atrium"), avR, at("left-ventricle")], tube: [avR], core: 0, wall: 0, side: "from" },
    "left-ventricle>aorta": {
      pts: [at("left-ventricle"), { x: cx + tr, y: yAV + 8 }, { x: cx + tr, y: exitY }, { x: cx + tr, y: archY + R }, { x: cx + tr + R, y: archY }, aorta],
      tube: [{ x: cx + tr, y: exitY }, { x: cx + tr, y: archY + R }, { x: cx + tr + R, y: archY }, aorta],
      core: 15,
      wall: 3.5,
      side: "from",
    },
    "aorta>major-arteries": {
      pts: [aorta, { x: xR - R, y: archY }, { x: xR, y: archY + R }, at("major-arteries")],
      tube: [aorta, { x: xR - R, y: archY }, { x: xR, y: archY + R }, at("major-arteries")],
      core: 13,
      wall: 3.5,
      side: "from",
    },
    "major-arteries>minor-arteries": { pts: [at("major-arteries"), at("minor-arteries")], tube: [at("major-arteries"), at("minor-arteries")], core: 10, wall: 3, side: "from" },
    "minor-arteries>arterioles": { pts: [at("minor-arteries"), at("arterioles")], tube: [at("minor-arteries"), at("arterioles")], core: 7, wall: 2.5, side: "from" },
    "arterioles>capillary-beds": { pts: [at("arterioles"), { x: xR, y: yD }, capIn, cap], tube: [at("arterioles"), { x: xR, y: yD }, capIn], core: 5, wall: 1.5, side: "from" },
    "capillary-beds>venules": { pts: [cap, capOut, { x: xL, y: yD }, at("venules")], tube: [capOut, { x: xL, y: yD }, at("venules")], core: 5, wall: 1, side: "to" },
    "venules>minor-veins": { pts: [at("venules"), at("minor-veins")], tube: [at("venules"), at("minor-veins")], core: 8, wall: 1.2, side: "to" },
    "minor-veins>major-veins": { pts: [at("minor-veins"), at("major-veins")], tube: [at("minor-veins"), at("major-veins")], core: 10, wall: 1.5, side: "to" },
    "major-veins>right-atrium": { pts: [at("major-veins"), { x: xL, y: raCell.y }, raIn, at("right-atrium")], tube: [at("major-veins"), { x: xL, y: raCell.y }, raIn], core: 12, wall: 1.5, side: "to" },
  };
  // drawn with the picture whatever the loop: the pulmonary artery to the other lung, and the great
  // arteries' way up from each ventricle beside the septum
  const extra: Vessel[] = [{ pts: [], tube: [pc, { x: lobes[0].x1 - 4, y: yBr }], core: 9, wall: 2.5, side: "to" }];
  const outflow: Vessel[] = [
    { pts: [], tube: [{ x: cx - tr, y: yAV - 2 }, { x: cx - tr, y: exitY }], core: 8, wall: 2, side: "to" },
    { pts: [], tube: [{ x: cx + tr, y: yAV - 2 }, { x: cx + tr, y: exitY }], core: 8, wall: 2, side: "from" },
  ];
  const valves = [
    { at: avL, dir: "down" as const, wall: true },
    { at: avR, dir: "down" as const, wall: true },
    { at: { x: cx - tr, y: exitY - 2 }, dir: "up" as const, wall: false },
    { at: { x: cx + tr, y: exitY - 2 }, dir: "up" as const, wall: false },
  ];
  return { M, r, cx, wa, wv, hTop, yAV, apex, tr, lobes, outline, spot, names, vessels, extra, outflow, valves, badgeAt, bw, bh, block, mesh, H };
}

type Geo = ReturnType<typeof circulation>;

function line(pts: P[]) {
  return pts.map((p, i) => `${i ? "L" : "M"} ${p.x} ${p.y}`).join(" ");
}

/** A small arrow on the longest piece of a path, pointing the way the blood went. */
function chevron(pts: P[], size: number) {
  let best = 0;
  let k = 0;
  for (let i = 0; i + 1 < pts.length; i++) {
    const d = Math.hypot(pts[i + 1].x - pts[i].x, pts[i + 1].y - pts[i].y);
    if (d > best) [best, k] = [d, i];
  }
  if (best < size * 3) return null;
  const a = pts[k];
  const b = pts[k + 1];
  const ux = (b.x - a.x) / best;
  const uy = (b.y - a.y) / best;
  const mx = (a.x + b.x) / 2;
  const my = (a.y + b.y) / 2;
  return `M ${mx + ux * size} ${my + uy * size} L ${mx - ux * size * 0.7 - uy * size} ${my - uy * size * 0.7 + ux * size} L ${mx - ux * size * 0.7 + uy * size} ${my - uy * size * 0.7 - ux * size} Z`;
}

/** Two flaps across a vessel or a wall: a valve, opening the way the blood goes. */
function Flaps({ at, dir, size, color, width }: { at: P; dir: "down" | "up"; size: number; color: string; width: number }) {
  const s = dir === "down" ? 1 : -1;
  return (
    <g aria-hidden>
      <path d={`M ${at.x - size} ${at.y} L ${at.x - size * 0.2} ${at.y + s * size * 0.9}`} stroke={color} strokeWidth={width} strokeLinecap="round" fill="none" />
      <path d={`M ${at.x + size} ${at.y} L ${at.x + size * 0.2} ${at.y + s * size * 0.9}`} stroke={color} strokeWidth={width} strokeLinecap="round" fill="none" />
    </g>
  );
}

/** A lung's lobe: rounded, taller than wide, its side toward the heart flattened. */
function lobePath(l: { x0: number; x1: number; y0: number; y1: number }, inner: "left" | "right") {
  const w = l.x1 - l.x0;
  const h = l.y1 - l.y0;
  const flat = inner === "right" ? l.x1 : l.x0; // the flattened side
  const round = inner === "right" ? l.x0 : l.x1;
  const s = inner === "right" ? -1 : 1; // from the flat side toward the round one
  return [
    `M ${flat} ${l.y0 + h * 0.22}`,
    `C ${flat} ${l.y0 + h * 0.02} ${flat + s * w * 0.35} ${l.y0} ${flat + s * w * 0.5} ${l.y0}`,
    `C ${round} ${l.y0} ${round} ${l.y0 + h * 0.3} ${round} ${l.y0 + h * 0.62}`,
    `C ${round} ${l.y1} ${flat + s * w * 0.55} ${l.y1} ${flat + s * w * 0.2} ${l.y1 - h * 0.04}`,
    `C ${flat + s * w * 0.04} ${l.y1 - h * 0.06} ${flat} ${l.y1 - h * 0.14} ${flat} ${l.y1 - h * 0.24}`,
    "Z",
  ].join(" ");
}

// ------------------------------------------------------------------------- the side panel's pieces

function coachLine(view: GameProps["view"], state: State) {
  const loop = lastEvent(view, { kind: "loop" });
  const loopNow = loop && loop.round === view.round - 1 ? ((loop.data as { winner?: string }).winner === "student" ? " You won that loop!" : " The rival won that loop.") : "";
  const move = lastEvent(view, { actor: "opponent", kind: "move" });
  const moved = move && move.round === view.round - 1 ? Number((move.data as { steps?: number }).steps ?? 1) : 0;
  const last = state.last;
  if (!last) {
    return state.mastery.kind === "walk"
      ? { tone: "info" as const, text: "Walk-through: follow the blood stop by stop. Pick where it goes next." }
      : { tone: "info" as const, text: "Answer the question about the stop where your cell waits." };
  }
  if (last.cleared) return { tone: "good" as const, text: `Level cleared: ${last.level_title}! Next: ${state.levels[state.level].title}.${loopNow}` };
  if (last.correct) {
    const far = (last.moved ?? 1) > 1 ? ` ${last.moved} stops, to this level's next stop` : "";
    return { tone: "good" as const, text: `Right! Your cell moves on${far}.${loopNow}` };
  }
  // the race is counted in answers: the rival's cell moves one stop for each wrong answer
  const rival = moved ? `the rival's cell moves ${moved} stop${moved === 1 ? "" : "s"}${loopNow ? "." : `: ${state.race.answers.opponent} of the ${state.race.goal} it needs to win this loop.`}` : "the rival's cell stays put.";
  return { tone: "bad" as const, text: `Not quite: ${rival}${loopNow}` };
}

function masteryText(m: Mastery): string {
  if (m.kind === "walk") return `Walk-through: ${m.left} stop${m.left === 1 ? "" : "s"} to go`;
  if (m.kind === "loop") return `Mistakes: ${m.misses} (up to ${m.max_misses} to clear) · ${m.left} stops to go`;
  return `In a row: ${m.have} of ${m.need}`;
}

/** The textbook's sentence that answers the last question, after a wrong answer: two lines, the rest on request. */
function TextbookNote({ quotes, open, setOpen }: { quotes: { text: string; passage: string }[]; open: boolean; setOpen: (open: boolean) => void }) {
  const long = quotes.length > 1 || quotes[0].text.length > 110;
  const clamp = !open && long;
  return (
    <div style={{ display: "grid", gap: 6, borderLeft: `6px solid ${C.bad}`, paddingLeft: 14 }} aria-label="The textbook's sentence for the last question">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: 12 }}>
        <span className="k-small k-muted">From the textbook</span>
        {long && (
          <button type="button" className="ghost k-small" style={{ padding: "2px 10px" }} onClick={() => setOpen(!open)} aria-expanded={open}>
            {open ? "Show less" : "Show all"}
          </button>
        )}
      </div>
      {(clamp ? quotes.slice(0, 1) : quotes).map((q, i) => (
        <p
          key={i}
          className="k-small"
          title={clamp ? quotes.map((x) => x.text).join(" … ") : undefined}
          style={{ margin: 0, lineHeight: 1.4, ...(clamp ? { display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical" as const, overflow: "hidden" } : {}) }}
        >
          “{q.text}”
        </p>
      ))}
    </div>
  );
}

/** A small drawing of what the question's own words describe: an unnamed vessel, cut across or beside the heart. */
function VesselPicture({ kind }: { kind: Picture }) {
  const W = 120;
  const Hh = 92;
  const wall = C.muted;
  const lumen = C.panel2;
  const blood = category(3);
  let body: ReactNode;
  let caption: string;
  if (kind === "away-from-heart" || kind === "toward-heart") {
    const away = kind === "away-from-heart";
    const hx = 26;
    const hy = 46;
    const tip = away ? 112 : 58;
    const s = away ? 1 : -1;
    body = (
      <>
        <path
          d={`M ${hx} ${hy - 10} C ${hx - 4} ${hy - 24} ${hx - 24} ${hy - 20} ${hx - 20} ${hy - 4} C ${hx - 18} ${hy + 6} ${hx - 6} ${hy + 14} ${hx} ${hy + 22} C ${hx + 6} ${hy + 14} ${hx + 18} ${hy + 6} ${hx + 20} ${hy - 4} C ${hx + 24} ${hy - 20} ${hx + 4} ${hy - 24} ${hx} ${hy - 10} Z`}
          fill={lumen}
          stroke={C.ink}
          strokeWidth={2}
        />
        <text x={hx} y={hy + 40} textAnchor="middle" fontSize={13} fill="currentColor">
          heart
        </text>
        <line x1={hx + 22} y1={hy} x2={116} y2={hy} stroke={wall} strokeWidth={14} strokeLinecap="round" />
        <line x1={hx + 22} y1={hy} x2={116} y2={hy} stroke={blood} strokeWidth={8} strokeLinecap="round" />
        <path d={`M ${tip} ${hy} L ${tip - s * 16} ${hy - 11} L ${tip - s * 16} ${hy + 11} Z`} fill={C.ink} />
      </>
    );
    caption = "An unnamed vessel: the arrow is the blood's way";
  } else {
    const thick = kind === "thick-wall";
    const R = 40;
    const inner = thick ? 20 : 34;
    body = (
      <>
        <circle cx={W / 2} cy={Hh / 2} r={R} fill={wall} stroke={C.ink} strokeWidth={1.5} />
        <circle cx={W / 2} cy={Hh / 2} r={inner} fill={lumen} stroke={C.ink} strokeWidth={1.2} />
        {kind === "thin-wall-valve" && (
          <g aria-hidden>
            <path d={`M ${W / 2 - inner} ${Hh / 2 - 8} Q ${W / 2 - 6} ${Hh / 2 - 2} ${W / 2 - 2} ${Hh / 2 + 16}`} stroke={C.ink} strokeWidth={3} fill="none" strokeLinecap="round" />
            <path d={`M ${W / 2 + inner} ${Hh / 2 - 8} Q ${W / 2 + 6} ${Hh / 2 - 2} ${W / 2 + 2} ${Hh / 2 + 16}`} stroke={C.ink} strokeWidth={3} fill="none" strokeLinecap="round" />
          </g>
        )}
      </>
    );
    caption = kind === "thin-wall-valve" ? "An unnamed vessel, cut across: its wall, and a valve inside" : "An unnamed vessel, cut across: its wall";
  }
  return (
    <figure style={{ margin: 0, display: "grid", gap: 4, justifyItems: "center", width: 132, flex: "none" }}>
      <svg viewBox={`0 0 ${W} ${Hh}`} width={W} height={Hh} role="img" aria-label={caption} style={{ color: "var(--ink)" }}>
        {body}
      </svg>
      <figcaption className="k-small k-muted" style={{ textAlign: "center", lineHeight: 1.25 }}>
        {caption}
      </figcaption>
    </figure>
  );
}

/** The question: its words (or the textbook's sentence with a blank), any picture it names, and its choices
 * (a typed question: a box in the blank; a match: a letter for each part). */
function QuestionCard({
  view,
  q,
  answer,
  setAnswer,
  matches,
  setMatches,
  disabled,
}: {
  view: GameProps["view"];
  q: Question;
  answer: string | null;
  setAnswer: (a: string) => void;
  matches: (string | null)[];
  setMatches: (m: (string | null)[]) => void;
  disabled: boolean;
}) {
  const words =
    q.ask === "type" ? (
      <p style={{ margin: 0, lineHeight: 2 }}>
        {q.before}
        <input
          type="text"
          aria-label="The missing words"
          value={answer ?? ""}
          onChange={(e) => setAnswer(e.target.value)}
          disabled={disabled}
          maxLength={120}
          autoComplete="off"
          spellCheck={false}
          style={{ font: "inherit", fontWeight: 800, width: 190, maxWidth: "100%", padding: "2px 8px", margin: "0 4px", border: "none", borderBottom: `3px solid ${C.accent}`, borderRadius: 4, background: C.tileAlt, color: "inherit" }}
        />
        {q.after}
      </p>
    ) : q.ask === "fill" ? (
      <p style={{ margin: 0, lineHeight: 1.6 }}>
        {q.before}
        <span style={{ display: "inline-block", minWidth: 110, padding: "0 8px", borderBottom: `3px solid ${C.accent}`, fontWeight: 800, textAlign: "center" }}>{answer ?? " "}</span>
        {q.after}
      </p>
    ) : (
      <p style={{ margin: 0, fontWeight: 700 }}>{q.prompt}</p>
    );
  return (
    <div style={{ display: "grid", gap: 12, borderLeft: `6px solid ${topicColor(view, q.concept)}`, paddingLeft: 14 }}>
      <span className="k-small k-muted">
        {ASK_NAME[q.ask]}
        {q.gate ? " · Valve gate" : ""} · {topicName(view, q.concept)}
        {q.counts ? "" : q.again ? " · asked again (doesn't count)" : " · on the way (doesn't count)"}
      </span>
      {q.picture ? (
        <div style={{ display: "flex", gap: 16, alignItems: "center" }}>
          <VesselPicture kind={q.picture} />
          {words}
        </div>
      ) : (
        words
      )}
      {q.ask === "type" ? (
        <span className="k-small k-muted">Type the missing words in the box, as the textbook says them.</span>
      ) : q.ask === "match" ? (
        <MatchPicks q={q} matches={matches} setMatches={setMatches} disabled={disabled} />
      ) : (
        <>
          <span className="k-small k-muted">{q.ask === "fill" ? "Choose the missing words:" : "Choose one:"}</span>
          <Choices label="Choices" options={q.choices} value={answer} onChange={setAnswer} disabled={disabled} />
        </>
      )}
    </div>
  );
}

/** A match: the lettered list of what to match, then each part with a letter to pick (a letter used once). */
function MatchPicks({ q, matches, setMatches, disabled }: { q: Question; matches: (string | null)[]; setMatches: (m: (string | null)[]) => void; disabled: boolean }) {
  return (
    <div style={{ display: "grid", gap: 12 }}>
      <ol style={{ margin: 0, paddingLeft: 0, listStyle: "none", display: "grid", gap: 6 }}>
        {q.choices.map((c, i) => (
          <li key={c}>
            <strong>{LETTERS[i]}.</strong> {c}
          </li>
        ))}
      </ol>
      {(q.left ?? []).map((part, t) => (
        <Row key={part}>
          <strong style={{ minWidth: 130 }}>{part}</strong>
          <Choices
            label={`Match for ${part}`}
            options={q.choices.map((c, i) => ({ value: c, label: LETTERS[i] }))}
            value={matches[t] ?? null}
            onChange={(c) => setMatches((q.left ?? []).map((_, i) => (i === t ? c : matches[i] === c ? null : matches[i] ?? null)))}
            disabled={disabled}
          />
        </Row>
      ))}
    </div>
  );
}

// ------------------------------------------------------------------------- the ring (no picture)

/** Stations round the edge of a grid of `cols` x `rows` cells, clockwise from the top left. */
function perimeter(cols: number, rows: number): { col: number; row: number }[] {
  const out: { col: number; row: number }[] = [];
  for (let c = 0; c < cols; c++) out.push({ col: c, row: 0 });
  for (let r = 1; r < rows - 1; r++) out.push({ col: cols - 1, row: r });
  for (let c = cols - 1; c >= 0; c--) out.push({ col: c, row: rows - 1 });
  for (let r = rows - 2; r > 0; r--) out.push({ col: 0, row: r });
  return out;
}

/** The station grid for n stops on a board W x H whose names are `font` units: the shape that shows them biggest. */
function layout(n: number, W: number, font: number) {
  const M = 14;
  const sum = Math.max(4, Math.ceil((n + 4) / 2));
  const needW = 9 * font * 0.6 + 16;
  const needH = 2.6 * font + 14;
  let best = { cols: 2, rows: sum - 2, fit: -1 };
  for (let cols = 2; cols <= sum - 2; cols++) {
    const rows = sum - cols;
    const fit = Math.min((W - 2 * M) / cols / needW, (H - 2 * M) / rows / needH);
    if (fit > best.fit) best = { cols, rows, fit };
  }
  const cellW = (W - 2 * M) / best.cols;
  const cellH = (H - 2 * M) / best.rows;
  const w = cellW - Math.max(24, cellW * 0.15);
  const h = Math.min(cellH - Math.max(30, cellH * 0.26), font * 3.7);
  const slots = perimeter(best.cols, best.rows);
  const pts = Array.from({ length: n }, (_, i) => {
    const s = slots[i];
    return { x: M + cellW * (s.col + 0.5), y: M + cellH * (s.row + 0.5) };
  });
  return { pts, w, h };
}

// ------------------------------------------------------------------------- the screen

export default function Game({ view, act, busy, error }: GameProps) {
  const state = view.state as State;
  const q = state.question;
  const [answer, setAnswer] = useState<string | null>(null);
  const [matches, setMatches] = useState<(string | null)[]>([]); // a match: the pick for each part
  const [cer, setCer] = useState(emptyReasoning);
  const [writing, setWriting] = useState(false); // the second step of a question that asks for reasoning
  const [quoteOpen, setQuoteOpen] = useState(false);
  const [asked, setAsked] = useState<string | null>(null);
  const narrow = useNarrow();
  const clipId = useId().replace(/:/g, "");
  const turn = `${view.round}:${q.id}`;
  if (asked !== turn) {
    // a new question: start its answer afresh
    setAsked(turn);
    setAnswer(null);
    setMatches((q.left ?? []).map(() => null));
    setWriting(false);
    setQuoteOpen(false);
    setCer(emptyReasoning);
  }
  const level = state.levels[state.level];
  const needsReasoning = reasoningAsked(view, q.reasoning);
  const coach = coachLine(view, state);

  // ----------------------------------------------------------------------- the board
  const [spaceRef, space] = useBoardSpace();
  const stops = state.route.stops;
  const n = stops.length;
  const pictured = state.route.diagram === "circulation" && stops.every((s) => s.place);
  const W = boardWidth(space, H, pictured ? 420 : 380);
  const px = Math.min(space.width / W, space.height / H); // screen pixels per board unit
  const font = Math.min(26, Math.max(14, PANEL_TEXT / px));
  const lit = new Set(state.route.lit);
  const trip = new Set(state.route.lit.flatMap((i) => [i, (i + 1) % n])); // stops your cell has travelled through in this loop
  const gates = [...state.route.gates].sort((a, b) => ((a.at - state.loop_start + n) % n) - ((b.at - state.loop_start + n) % n));
  const gateNo = new Map(gates.map((g, i) => [g.id, i + 1]));
  const pieceR = Math.min(18, Math.max(13, font * 0.8));

  /** A stop's name in its place on the board, on a light backing so it reads over the drawing; never smaller than `font`. */
  function nameLabel(key: string, spot: NameSpot, name: string) {
    const lines = wrapWords(name, spot.max);
    const step = font * 1.2;
    const w = Math.max(spot.box.x1 - spot.box.x0, Math.max(...lines.map((l) => textWidth(l, font))) + 12);
    const h = Math.max(spot.box.y1 - spot.box.y0, lines.length * step + 6);
    const mx = (spot.box.x0 + spot.box.x1) / 2;
    return (
      <g key={key} aria-hidden>
        <rect x={mx - w / 2} y={spot.box.y0} width={w} height={h} rx={7} fill={C.tile} opacity={0.94} stroke={C.tileLine} strokeWidth={1} />
        <TextLines x={mx} y={spot.box.y0 + 3 + font * 0.95} text={name} max={spot.max} size={font} weight={800} lineHeight={step} anchor="middle" />
      </g>
    );
  }

  function gateBadge(g: Gate, x: number, y: number, w = textWidth("4✓", font) + 14, h = font + 10) {
    const passed = g.label !== null;
    const no = gateNo.get(g.id);
    const text = `${no}${passed ? "✓" : "?"}`;
    return (
      <g key={g.id} aria-label={passed ? `Valve gate ${no}: ${g.label}` : `Valve gate ${no}${g.current ? " (this question)" : ""}`}>
        <title>{passed ? `Valve gate ${no}: ${g.label}` : `Valve gate ${no}`}</title>
        <rect x={x - w / 2} y={y - h / 2} width={w} height={h} rx={8} fill={passed ? C.good : C.tile} stroke={g.current ? C.accent : passed ? C.good : C.tileLine} strokeWidth={g.current ? 4 : 2.5} />
        <text x={x} y={y + font * 0.36} textAnchor="middle" fontSize={font} fontWeight={900} style={passed ? { fill: C.tile } : undefined}>
          {text}
        </text>
      </g>
    );
  }

  function pieces(at: (i: number) => P, pair: (i: number) => P) {
    const same = state.rival === state.cell;
    const you = at(state.cell);
    const off = pair(state.cell);
    const rv = same ? { x: you.x + off.x, y: you.y + off.y } : at(state.rival);
    return (
      <>
        {rv && <Piece x={rv.x} y={rv.y} r={pieceR} side="opponent" label="AI" title="The rival's cell" />}
        {you && <Piece x={you.x} y={you.y} r={pieceR} side="student" label="You" title="Your cell" />}
      </>
    );
  }

  let drawing: ReactNode;
  if (pictured) {
    const g = circulation(W, font);
    const place = (i: number) => stops[i].place as string;
    const spot = (i: number) => g.spot[place(i)];
    const key = (i: number) => `${place(i)}>${place((i + 1) % n)}`;
    const stretch = (i: number): Vessel => {
      const a = spot(i).at;
      const b = spot((i + 1) % n).at;
      return g.vessels[key(i)] ?? { pts: [a, b], tube: [a, b], core: 8, wall: 2, side: "from" };
    };
    const sideColor = (s: "to" | "from") => (s === "to" ? TO_LUNGS : FROM_LUNGS);
    const reachedAt = (k: string) => stops.some((s) => s.place === k && s.reached);
    const tube = (v: Vessel, k: string) => (
      <g key={k} aria-hidden>
        <path d={line(v.tube)} stroke={C.tileLine} strokeWidth={v.core + 2 * v.wall} strokeLinecap="round" strokeLinejoin="round" fill="none" />
        <path d={line(v.tube)} stroke={sideColor(v.side)} strokeWidth={v.core} strokeLinecap="round" strokeLinejoin="round" fill="none" />
      </g>
    );
    // every stretch between two places is a vessel; the aorta crosses over the vein from the lungs, so it goes last
    const tubes = Array.from({ length: n }, (_, i) => ({ i, v: stretch(i) })).filter((t) => t.v.core > 0);
    tubes.sort((a, b) => Number(place(a.i) === "left-ventricle" || place(a.i) === "aorta") - Number(place(b.i) === "left-ventricle" || place(b.i) === "aorta"));
    const heart = `${line(g.outline)} Z`;
    const { cx, wa, hTop, yAV, apex } = g;
    const chambers: { key: string; x: number; y: number; w: number; h: number; side: "to" | "from" }[] = [
      { key: "right-atrium", x: cx - wa - 10, y: hTop - 10, w: wa + 10, h: yAV - hTop + 10, side: "to" },
      { key: "left-atrium", x: cx, y: hTop - 10, w: wa + 10, h: yAV - hTop + 10, side: "from" },
      { key: "right-ventricle", x: cx - wa - 10, y: yAV, w: wa + 10, h: apex - yAV + 10, side: "to" },
      { key: "left-ventricle", x: cx, y: yAV, w: wa + 10, h: apex - yAV + 10, side: "from" },
    ];
    // the capillary bed: a mesh of fine vessels over the block, under its name
    const capLines: ReactNode[] = [];
    {
      const { x0, y0, x1, y1 } = g.mesh;
      const rows = Math.max(2, Math.round((y1 - y0) / 14));
      for (let k = 0; k <= rows; k++) {
        const y = y0 + ((y1 - y0) * k) / rows;
        const wave = Array.from({ length: 9 }, (_, j) => `${j ? "L" : "M"} ${x0 + ((x1 - x0) * j) / 8} ${y + (j % 2 ? 4 : -4) * (k % 2 ? 1 : -1)}`).join(" ");
        capLines.push(<path key={`h${k}`} d={wave} stroke={k % 2 ? TO_LUNGS : FROM_LUNGS} strokeWidth={2.2} fill="none" strokeLinejoin="round" />);
      }
      const cols = Math.max(3, Math.round((x1 - x0) / 20));
      for (let k = 0; k <= cols; k++) {
        const x = x0 + ((x1 - x0) * k) / cols;
        capLines.push(<line key={`v${k}`} x1={x} y1={y0} x2={x} y2={y1} stroke={C.tileLine} strokeWidth={1.4} />);
      }
    }
    drawing = (
      <>
        <defs>
          <clipPath id={`${clipId}-heart`}>
            <path d={heart} />
          </clipPath>
        </defs>
        {/* the body: a block of tissue with its capillary bed */}
        <rect x={g.block.x0} y={g.block.y0} width={g.block.x1 - g.block.x0} height={g.block.y1 - g.block.y0} rx={16} fill={reachedAt("capillary-beds") ? C.tile : C.tileAlt} stroke={C.tileLine} strokeWidth={2.5} />
        <g aria-hidden>{capLines}</g>
        {/* the lungs: two lobes */}
        <path d={lobePath(g.lobes[0], "right")} fill={reachedAt("lungs") ? C.tile : C.tileAlt} stroke={C.tileLine} strokeWidth={2.5} />
        <path d={lobePath(g.lobes[1], "left")} fill={reachedAt("lungs") ? C.tile : C.tileAlt} stroke={C.tileLine} strokeWidth={2.5} />
        {/* the vessels: a dark wall (thicker for arteries) round the blood's color */}
        {g.extra.map((v, k) => tube(v, `x${k}`))}
        {tubes.map((t) => tube(t.v, `t${t.i}`))}
        {/* the heart: four chambers, the septum between the sides, the wall between atria and ventricles */}
        <path d={heart} fill={C.tile} />
        <g clipPath={`url(#${clipId}-heart)`}>
          {chambers.map((c) => (
            <g key={c.key}>
              <rect x={c.x} y={c.y} width={c.w} height={c.h} fill={reachedAt(c.key) ? C.tile : C.tileAlt} />
              <rect x={c.x} y={c.y} width={c.w} height={c.h} fill={sideColor(c.side)} opacity={0.18} />
            </g>
          ))}
          <line x1={cx - wa - 10} y1={yAV} x2={cx + wa + 10} y2={yAV} stroke={C.tileLine} strokeWidth={6} />
          <line x1={cx} y1={hTop} x2={cx} y2={apex} stroke={C.tileLine} strokeWidth={8} />
          {g.outflow.map((v, k) => tube(v, `o${k}`))}
        </g>
        <path d={heart} fill="none" stroke={C.tileLine} strokeWidth={4} />
        {/* the valves: between each atrium and its ventricle, and where each ventricle's artery leaves */}
        {g.valves.map((v, k) => (
          <g key={`v${k}`} aria-hidden>
            {v.wall && <rect x={v.at.x - 14} y={v.at.y - 4} width={28} height={8} fill={C.tile} />}
            <Flaps at={v.at} dir={v.dir} size={11} color={C.outline} width={3.5} />
          </g>
        ))}
        {/* your cell's trip this loop, lit on the vessels, with the way the blood went */}
        {[...lit].map((i) => {
          const pts = stretch(i).pts;
          const arrow = chevron(pts, 9);
          return (
            <g key={`l${i}`} aria-hidden>
              <path d={line(pts)} stroke={C.student} strokeWidth={6} strokeLinecap="round" strokeLinejoin="round" fill="none" opacity={0.9} />
              {arrow && <path d={arrow} fill={C.tile} stroke={C.student} strokeWidth={2} />}
            </g>
          );
        })}
        {/* the stops: a ring where the cell has been this loop, a dot where it hasn't */}
        {stops.map((s, i) => {
          const p = spot(i).at;
          return (
            <g key={`s${i}`} aria-label={s.name ? `Stop: ${s.name}${i === state.cell ? " (your cell)" : ""}` : `Stop not shown${i === state.cell ? " (your cell)" : ""}`}>
              <circle cx={p.x} cy={p.y} r={trip.has(i) ? 8 : 5} fill={trip.has(i) ? C.student : C.tile} stroke={trip.has(i) ? C.tile : C.tileLine} strokeWidth={2} />
            </g>
          );
        })}
        {/* names of the stops the cell has reached, each in its own place */}
        {stops.map((s, i) => (s.name ? nameLabel(`n${i}`, g.names[place(i)], s.name) : null))}
        {/* valve gates, by their valves */}
        {state.route.gates.map((gt) => {
          const v = stretch(gt.at);
          const p = g.badgeAt[key(gt.at)] ?? v.tube[Math.floor(v.tube.length / 2)];
          return gateBadge(gt, p.x, p.y, g.bw, g.bh);
        })}
        {pieces(
          (i) => spot(i).at,
          (i) => spot(i).pair,
        )}
      </>
    );
  } else {
    const { pts, w, h } = layout(n, W, font);
    const color = topicColor(view, state.route.concept);
    drawing = (
      <>
        {pts.map((p, i) => {
          const q2 = pts[(i + 1) % n];
          return (
            <g key={`s${i}`}>
              <line x1={p.x} y1={p.y} x2={q2.x} y2={q2.y} stroke={C.tileLine} strokeWidth={14} strokeLinecap="round" />
              {lit.has(i) ? (
                <line x1={p.x} y1={p.y} x2={q2.x} y2={q2.y} stroke={C.student} strokeWidth={24} strokeLinecap="round" />
              ) : (
                <line x1={p.x} y1={p.y} x2={q2.x} y2={q2.y} stroke={C.tile} strokeWidth={3} strokeDasharray="8 9" />
              )}
            </g>
          );
        })}
        {pts.map((p, i) => {
          const stop = stops[i];
          const here = i === state.cell;
          return (
            <g key={`n${i}`} aria-label={stop.name ? `Stop: ${stop.name}${here ? " (your cell)" : ""}` : `Stop not shown${here ? " (your cell)" : ""}`}>
              <rect x={p.x - w / 2} y={p.y - h / 2} width={w} height={h} rx={12} fill={stop.reached ? C.tile : C.tileAlt} stroke={here || trip.has(i) ? C.student : color} strokeWidth={here ? 6 : trip.has(i) ? 4 : 3} />
              {stop.name ? (
                <TextLines x={p.x} y={p.y + font * 0.35} text={stop.name} max={Math.max(6, Math.floor((w - 16) / (font * 0.6)))} size={font} weight={800} anchor="middle" />
              ) : (
                <text x={p.x} y={p.y + font * 0.4} textAnchor="middle" fontSize={font * 1.1} fontWeight={900} style={{ fill: C.muted }}>
                  ?
                </text>
              )}
            </g>
          );
        })}
        {state.route.gates.map((gt) => {
          const p = pts[gt.at];
          const q2 = pts[(gt.at + 1) % n];
          return gateBadge(gt, (p.x + q2.x) / 2, (p.y + q2.y) / 2);
        })}
        {pieces(
          (i) => ({ x: pts[i].x - w / 2 + 4, y: pts[i].y - h / 2 + 2 }),
          () => ({ x: w - 8, y: 0 }),
        )}
      </>
    );
  }

  const gateText = gates.map((g) => `${gateNo.get(g.id)} ${g.label ? "✓" : "?"}`).join("  ");
  const board = (
    <Panel>
      <Board width={W} height={H} label={pictured ? "The circulation: the heart, the lungs and the body's vessels, with your cell and the rival's" : "The loop of stops, with your cell and the rival's"} spaceRef={spaceRef}>
        {drawing}
      </Board>
      <Legend
        items={[
          { label: "Your cell, its trip", color: C.student },
          { label: "Rival's cell", color: C.opponent },
          ...(pictured
            ? [
                { label: "To the lungs", color: TO_LUNGS },
                { label: "From the lungs", color: FROM_LUNGS },
              ]
            : [{ label: "Not reached, or hidden", color: C.muted, symbol: "?" }]),
          ...(gates.length ? [{ label: `Gates: ${gateText}`, color: C.good, symbol: "✓" }] : []),
        ]}
      />
    </Panel>
  );

  // ----------------------------------------------------------------------- the side panel
  const ready = q.ask === "match" ? matches.length > 0 && matches.every((m) => m !== null) : !!answer?.trim();
  const given = q.ask === "match" ? (q.left ?? []).map((part, i) => `${part}: ${matches[i]}`).join("; ") : answer?.trim();

  function send() {
    if (!ready) return;
    const action = q.ask === "match" ? { type: "answer", question: q.id, matches } : { type: "answer", question: q.id, choice: answer!.trim() };
    act(withReasoning(view, action, cer, q.reasoning));
  }

  const levelsRow = (
    <Row>
      {state.levels.map((lv, i) => (
        <span
          key={lv.id}
          className="k-swatch"
          title={`Level ${i + 1}: ${lv.title}`}
          style={{ background: topicColor(view, lv.concept), minWidth: 26, height: 26, borderRadius: 13, opacity: i <= state.level ? 1 : 0.4, outline: i === state.level ? `3px solid ${C.accent}` : undefined }}
        >
          {i < state.cleared ? "✓" : i + 1}
        </span>
      ))}
    </Row>
  );

  const wrongNote = state.last && !state.last.correct && state.last.quote?.length ? <TextbookNote quotes={state.last.quote} open={quoteOpen} setOpen={setQuoteOpen} /> : null;

  const side = view.over ? (
    <GameOver view={view}>
      <p>
        Levels cleared: {state.cleared} of {state.levels.length}. Loops won: you {state.race.loops.student}, rival {state.race.loops.opponent}.
      </p>
    </GameOver>
  ) : writing ? (
    // a question that asks for reasoning: the answer first, then the reasoning
    <Panel title="Explain your answer" note={level.title}>
      <div style={{ display: "grid", gap: 16 }}>
        <p style={{ margin: 0 }}>
          Your answer: <strong>{given}</strong>
        </p>
        <Reasoning view={view} value={cer} onChange={setCer} asked={q.reasoning} />
        <Row>
          <button className="big" onClick={send} disabled={!ready || busy || !reasoningReady(view, cer, q.reasoning)}>
            {busy ? "…" : BUTTON}
          </button>
          <button className="ghost" onClick={() => setWriting(false)} disabled={busy}>
            Back
          </button>
        </Row>
      </div>
    </Panel>
  ) : (
    <Panel title={`Level ${state.level + 1} of ${state.levels.length}: ${level.title}`} note={masteryText(state.mastery)}>
      <div style={{ display: "grid", gap: 16 }}>
        {!wrongNote && levelsRow}
        {wrongNote}
        <QuestionCard view={view} q={q} answer={answer} setAnswer={setAnswer} matches={matches} setMatches={setMatches} disabled={busy} />
        <Row>
          {needsReasoning ? (
            <button className="big" onClick={() => setWriting(true)} disabled={!ready || busy}>
              Next: explain
            </button>
          ) : (
            <button className="big" onClick={send} disabled={!ready || busy}>
              {busy ? "…" : BUTTON}
            </button>
          )}
        </Row>
      </div>
    </Panel>
  );

  return (
    <Screen
      hud={
        <Hud
          view={view}
          title="Heart Courier"
          student={`loop ${state.race.answers.student}/${state.race.goal}`}
          opponent={`loop ${state.race.answers.opponent}/${state.race.goal}`}
          progress={state.mastery.kind === "streak" ? [{ label: "In a row", value: state.mastery.have, max: state.mastery.need }] : []}
        />
      }
      coach={
        <>
          <ErrorNote error={error} />
          {!view.over && <Coach tone={coach.tone}>{coach.text}</Coach>}
        </>
      }
      board={narrow ? side : board}
      side={narrow ? board : side}
    />
  );
}
