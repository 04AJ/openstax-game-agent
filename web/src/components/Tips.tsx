import { useCallback, useEffect, useRef, useState } from "react";
import type { GameEvent } from "../types";

/**
 * Action tips (core/instructions.py `tips`): one short pop-up the first time the student makes
 * each kind of move, and for a few moments of a game (start, the rival's first turn, the first
 * wrong answer, the end). Each tip shows once per engine; "Turn off tips" stops them all.
 * Previews never remember what they showed, so an instructor sees every tip each time.
 */

const OFF_KEY = "tips.off";
const seenKey = (scope: string) => `tips.seen.${scope}`;
const SHOW_MS = 9000;

function stored(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

function store(key: string, value: string | null) {
  try {
    if (value === null) localStorage.removeItem(key);
    else localStorage.setItem(key, value);
  } catch {
    /* storage unavailable; tips still show for this visit */
  }
}

/** A student event that a wrong answer logged: `correct: false`, or Founders' `evaluation.correct: false`. */
function isWrong(e: GameEvent): boolean {
  const data = (e.data ?? {}) as { correct?: unknown; evaluation?: { correct?: unknown } };
  return e.actor === "student" && (data.correct === false || data.evaluation?.correct === false);
}

interface Options {
  scope: string; // which game's tips these are (an engine id): each shows once per scope
  tips: Record<string, string> | undefined;
  events: GameEvent[] | undefined;
  gameId: string | undefined;
  paused: boolean; // while the startup tutorial is open
  preview?: boolean;
}

export function useTips({ scope, tips, events, gameId, paused, preview = false }: Options) {
  const [queue, setQueue] = useState<string[]>([]);
  const [off, setOff] = useState(() => stored(OFF_KEY) === "1");
  const seen = useRef<Set<string>>(new Set());
  const lastSeq = useRef<number | null>(null);
  const lastGame = useRef<string | undefined>(undefined);

  useEffect(() => {
    seen.current = new Set(preview ? [] : JSON.parse(stored(seenKey(scope)) ?? "[]"));
  }, [scope, preview]);

  const show = useCallback(
    (key: string) => {
      const text = tips?.[key];
      if (!text || off || seen.current.has(key)) return;
      seen.current.add(key);
      if (!preview) store(seenKey(scope), JSON.stringify([...seen.current]));
      setQueue((q) => [...q, text]);
    },
    [tips, off, scope, preview],
  );

  /** The student sent a move: its tip, the first time. */
  const onMove = useCallback((type: unknown) => typeof type === "string" && show(type), [show]);

  // New events: the first wrong answer, the rival's first turn, the end. A game opened again
  // (resumed) starts from its latest event, so old events don't replay tips.
  useEffect(() => {
    if (!events || !gameId) return;
    if (lastGame.current !== gameId) {
      lastGame.current = gameId;
      const fresh = !events.some((e) => e.actor === "student");
      lastSeq.current = fresh ? 0 : Math.max(0, ...events.map((e) => e.seq));
      if (fresh) show("start");
      return;
    }
    const since = events.filter((e) => e.seq > (lastSeq.current ?? 0));
    lastSeq.current = Math.max(lastSeq.current ?? 0, ...events.map((e) => e.seq));
    if (since.some(isWrong)) show("wrong");
    if (since.some((e) => e.actor === "opponent")) show("rival");
    if (since.some((e) => e.kind === "game_over")) show("end");
  }, [events, gameId, show]);

  const dismiss = useCallback(() => setQueue((q) => q.slice(1)), []);
  const turnOff = useCallback(() => {
    store(OFF_KEY, "1");
    setOff(true);
    setQueue([]);
  }, []);

  const current = paused || off ? null : queue[0] ?? null;
  return { current, dismiss, turnOff, onMove };
}

/** The current tip, beside the game: closes by itself after a few seconds, or on a click. */
export function TipPopup({ text, onClose, onTurnOff }: { text: string | null; onClose: () => void; onTurnOff: () => void }) {
  useEffect(() => {
    if (!text) return;
    const timer = window.setTimeout(onClose, SHOW_MS);
    return () => window.clearTimeout(timer);
  }, [text, onClose]);
  if (!text) return null;
  return (
    <div className="tip-popup" role="status" aria-live="polite">
      <span className="tip-icon" aria-hidden="true">
        💡
      </span>
      <p>{text}</p>
      <div className="tip-actions">
        <button className="small" onClick={onClose}>
          Got it
        </button>
        <button className="small ghost" onClick={onTurnOff}>
          Turn off tips
        </button>
      </div>
    </div>
  );
}
