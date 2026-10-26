import { useState } from "react";
import { api } from "../api";
import type { Passage } from "../types";

const cache = new Map<string, Promise<Passage>>();

function load(gameId: string, id: string): Promise<Passage> {
  const key = `${gameId}/${id}`;
  if (!cache.has(key)) {
    const p = api.passage(gameId, id);
    p.catch(() => cache.delete(key));
    cache.set(key, p);
  }
  return cache.get(key)!;
}

/** Citation chips; opening one shows the cited textbook passage word for word. */
export default function Citations({ gameId, ids, section }: { gameId: string; ids: string[]; section: string }) {
  const [open, setOpen] = useState<string | null>(null);
  const [passage, setPassage] = useState<Passage | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function toggle(id: string) {
    if (open === id) {
      setOpen(null);
      return;
    }
    setOpen(id);
    setPassage(null);
    setError(null);
    try {
      setPassage(await load(gameId, id));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  return (
    <div className="citations">
      <div className="chip-row">
        <span className="muted small-text">📖 Textbook sources:</span>
        {ids.map((id, i) => (
          <button key={id} className={`cite${open === id ? " on" : ""}`} onClick={() => toggle(id)} title={id}>
            §{section} [{i + 1}]
          </button>
        ))}
      </div>
      {open && (
        <figure className="passage">
          {error ? (
            <p className="error">{error}</p>
          ) : !passage ? (
            <p className="muted">Loading passage…</p>
          ) : (
            <>
              <figcaption>
                Biology 2e §{section} › {passage.heading_path.join(" › ") || "Introduction"} <code>{passage.id}</code>
              </figcaption>
              <blockquote>{passage.text}</blockquote>
              <p className="attribution">{passage.attribution}</p>
            </>
          )}
        </figure>
      )}
    </div>
  );
}
