// The iframe side of a generated engine's UI. The play page (web/src/pages/EngineGame.tsx)
// owns the game: it sends the game's view down and performs actions for the engine's UI.
// The iframe is sandboxed without same-origin access, so it never calls the server itself.

export interface Passage {
  id: string;
  kind: string;
  heading_path: string[];
  text: string;
  attribution: string;
}

/** Game.view() from core/engine_base.py: state is the engine's own part; student_moves are the legal actions. */
export interface EngineView {
  id: string;
  engine: string;
  round: number;
  rounds: number;
  over: boolean;
  /** Who won, once the game is over: "student", "opponent", "tie", or null. */
  winner?: string | null;
  rules: Record<string, number | string>;
  /** ask: whether this turn's question asks for CER (the engine tiers it by level); prompt: what it asks about. */
  cer: { mode: "off" | "optional" | "mandatory"; min_chars: number; bonus: number; ask?: boolean; prompt?: string | null };
  /** The section's topics (concept id -> name and a palette color name): color topics with topicColor(view, id). */
  topics?: Record<string, { name: string; color: string }>;
  section: { number: string; title: string };
  scores: { student: number; opponent: number };
  opponent?: { mode: string; label: string };
  student_moves: Record<string, unknown>[];
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  state: any;
  events: { seq: number; round: number; actor: string; kind: string; data: Record<string, unknown>; source?: string }[];
}

export interface GameProps {
  view: EngineView;
  act: (action: Record<string, unknown>) => void;
  passage: (id: string) => Promise<Passage>;
  busy: boolean;
  error: string | null;
}

type Incoming =
  | { type: "view"; view: EngineView }
  | { type: "status"; busy: boolean; error: string | null }
  | { type: "passage"; request: number; passage?: Passage; error?: string };

const pending = new Map<number, { resolve: (p: Passage) => void; reject: (e: Error) => void }>();
let nextRequest = 1;

export function connect(onView: (view: EngineView) => void, onStatus: (busy: boolean, error: string | null) => void): void {
  window.addEventListener("message", (event: MessageEvent<Incoming>) => {
    if (event.source !== window.parent) return;
    const msg = event.data;
    if (msg.type === "view") onView(msg.view);
    else if (msg.type === "status") onStatus(msg.busy, msg.error);
    else if (msg.type === "passage") {
      const waiting = pending.get(msg.request);
      pending.delete(msg.request);
      if (msg.passage) waiting?.resolve(msg.passage);
      else waiting?.reject(new Error(msg.error ?? "passage not found"));
    }
  });
  window.parent.postMessage({ type: "ready" }, "*");
}

export function act(action: Record<string, unknown>): void {
  window.parent.postMessage({ type: "act", action }, "*");
}

export function passage(id: string): Promise<Passage> {
  const request = nextRequest++;
  return new Promise((resolve, reject) => {
    pending.set(request, { resolve, reject });
    window.parent.postMessage({ type: "passage", request, id }, "*");
  });
}
