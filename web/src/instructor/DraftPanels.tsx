import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import type { EngineOverview, GeneratedOrigin, LibraryEntry, PackOverview, Ref } from "../types";
import { ProblemBanner, kindLabel, toProblem, type Problem } from "./common";

// Loaded when a panel first opens, then kept for the page (versions never change).
const cache = new Map<string, Promise<unknown>>();

function cached<T>(key: string, load: () => Promise<T>): Promise<T> {
  if (!cache.has(key)) {
    const p = load();
    p.catch(() => cache.delete(key));
    cache.set(key, p);
  }
  return cache.get(key) as Promise<T>;
}

function useOverview<T>(key: string, load: () => Promise<T>): [T | null, Problem | null] {
  const [data, setData] = useState<T | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  useEffect(() => {
    let stop = false;
    cached(key, load).then(
      (d) => !stop && setData(d),
      (e) => !stop && setProblem(toProblem(e)),
    );
    return () => {
      stop = true;
    };
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps
  return [data, problem];
}

/** What an engine is: its gameplay loop, win condition, where it came from, and how to play (core/overview.py). */
export function EnginePanel({ entry, settings }: { entry: LibraryEntry; settings?: Ref }) {
  const key = `engine/${entry.id}/${entry.version}/${settings ? `${settings.id}/${settings.version}` : ""}`;
  const [o, problem] = useOverview<EngineOverview>(key, () => api.library.engineOverview(entry.id, entry.version, settings));
  if (problem) return <ProblemBanner problem={problem} />;
  if (!o) return <div className="spinner" />;
  const missing = (
    <span className="muted">
      Not written yet. Use <strong>Add instructions</strong> in the Library.
    </span>
  );
  return (
    <div className="draft-panel">
      <h4>Gameplay loop</h4>
      <p>{o.gameplay_loop ?? missing}</p>
      <h4>Win condition</h4>
      <p>{o.win_condition ?? missing}</p>
      <h4>Where it came from</h4>
      <Origin origin={o.origin} />
      <h4>How to play</h4>
      {o.how_to_play.length ? (
        <ol className="howto-list">
          {o.how_to_play.map((s, i) => (
            <li key={i}>
              <strong>{s.title}.</strong> {s.body}
            </li>
          ))}
        </ol>
      ) : (
        <p>{missing}</p>
      )}
      {Object.keys(o.tips ?? {}).length > 0 && (
        <>
          <h4>Tips while playing</h4>
          <ul className="howto-list">
            {Object.entries(o.tips).map(([when, text]) => (
              <li key={when}>
                <strong>{TIP_LABELS[when] ?? `First ${when}`}.</strong> {text}
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}

/** When each moment's tip shows (core/instructions.py MOMENTS); a move's tip shows the first time the student makes it. */
const TIP_LABELS: Record<string, string> = { start: "First turn", rival: "Rival's first turn", wrong: "First wrong answer", end: "Game over" };

function Origin({ origin: from }: { origin: EngineOverview["origin"] }) {
  if (from.kind === "built-in" || from.kind === "hand-written") {
    return (
      <p>
        <span className="tag">{from.kind === "built-in" ? "Built in" : "Written by hand"}</span> {"description" in from && from.description}
      </p>
    );
  }
  const origin = from as GeneratedOrigin;
  const brief = origin.brief;
  const notes = origin.notes && (
    <>
      <p className="muted small-text">Notes for the builder:</p>
      <blockquote className="origin-text">{origin.notes}</blockquote>
    </>
  );
  if (origin.kind === "described" || !brief) {
    return (
      <>
        <p>
          <span className="tag">Described by the instructor</span>
          {origin.run && (
            <>
              {" "}
              in <Link to={`/instructor/runs/${origin.run}`}>its run</Link>
            </>
          )}
          :
        </p>
        <blockquote className="origin-text">{origin.gameplay}</blockquote>
        {notes}
      </>
    );
  }
  const madeOf = [...brief.content.fact_kinds.map((k) => `${kindLabel(k)} facts`), ...brief.content.calculators];
  return (
    <>
      <p>
        <span className="tag cited">From research</span> {brief.genre}
        {brief.design?.name && brief.design.name !== origin.name && <> · researched as “{brief.design.name}”</>}
      </p>
      {origin.edited && brief.design ? (
        <>
          <p className="muted small-text">The researched design:</p>
          <blockquote className="origin-text">{brief.design.description}</blockquote>
          <p className="muted small-text">Edited to:</p>
          <blockquote className="origin-text">{origin.gameplay}</blockquote>
        </>
      ) : (
        <blockquote className="origin-text">{origin.gameplay}</blockquote>
      )}
      <dl className="origin-facts">
        {brief.inspirations.length > 0 && (
          <>
            <dt>Inspired by</dt>
            <dd>{brief.inspirations.join(", ")}</dd>
          </>
        )}
        {brief.why && (
          <>
            <dt>Why it fits</dt>
            <dd>{brief.why}</dd>
          </>
        )}
        {madeOf.length > 0 && (
          <>
            <dt>Made of</dt>
            <dd>{madeOf.join(", ")}</dd>
          </>
        )}
        {brief.sources.length > 0 && (
          <>
            <dt>Sources</dt>
            <dd>
              {brief.sources.map((s, i) => (
                <span key={s.url}>
                  {i > 0 && " · "}
                  <a href={s.url} target="_blank" rel="noreferrer">
                    {s.title}
                  </a>
                </span>
              ))}
            </dd>
          </>
        )}
      </dl>
      {notes}
    </>
  );
}

/** What a pack is built from: the concepts applied to the engine and every passage it cites (core/overview.py). */
export function PackPanel({ entry }: { entry: LibraryEntry }) {
  const [o, problem] = useOverview<PackOverview>(`pack/${entry.id}/${entry.version}`, () => api.library.packOverview(entry.id, entry.version));
  if (problem) return <ProblemBanner problem={problem} />;
  if (!o) return <div className="spinner" />;
  const engineKinds = new Set(o.engine_content?.fact_kinds ?? []);
  const conceptName = new Map(o.concepts.map((c) => [c.id, c.name]));
  return (
    <div className="draft-panel">
      <h4>
        Concepts applied to the engine ({o.counts.concepts_used} of {o.counts.concepts_total}, in {o.counts.items} pack items)
      </h4>
      <div className="table-wrap">
        <table className="table compact">
          <thead>
            <tr>
              <th>Concept</th>
              <th>Pack items</th>
              <th>Facts used</th>
              <th>Made of</th>
            </tr>
          </thead>
          <tbody>
            {o.concepts.map((c) => (
              <tr key={c.id}>
                <td>
                  {c.name}
                  {c.selected && c.items.length === 0 && <span className="tag bad">selected, not used</span>}
                  {!c.selected && <span className="tag">not selected</span>}
                </td>
                <td title={c.items.join(", ")}>{c.items.length}</td>
                <td>{c.facts_total ? `${c.facts_used} of ${c.facts_total}` : "—"}</td>
                <td>
                  {c.fact_kinds.map((k) => (
                    <span key={k} className={`tag${engineKinds.has(k) ? " facts" : ""}`} title={engineKinds.has(k) ? "This engine's packs use this kind of fact" : undefined}>
                      {kindLabel(k)}
                    </span>
                  ))}
                  {c.calculator && <span className="tag computed">calculator: {c.calculator.replace(/_/g, " ")}</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {o.unselected.length > 0 && <p className="muted small-text">Not in this pack: {o.unselected.map((c) => c.name).join(", ")}.</p>}

      <h4>
        {o.counts.passages_cited} passages cited, of {o.counts.passages_total} in §{o.section}
      </h4>
      <p className="muted small-text">
        The textbook's own words, in book order. {o.counts.passages_cited_by_items} are cited by pack items; the rest are passages of the concepts it applies.
      </p>
      <div className="passage-list">
        {o.passages.map((p) => (
          <details key={p.id} className="passage-fold">
            <summary>
              <span className="passage-where">
                {p.heading_path.join(" › ") || "Introduction"} <code>{p.id}</code>
              </span>
              <span className="passage-first">{p.text}</span>
            </summary>
            <figure className="passage">
              <blockquote>{p.text}</blockquote>
            </figure>
            <p className="small-text muted">
              Cited by: {[...p.cited_by.items, ...p.cited_by.concepts.map((c) => `the concept “${conceptName.get(c) ?? c}”`)].join(", ")}
            </p>
          </details>
        ))}
      </div>
      <p className="attribution">Passages from OpenStax Biology 2e, licensed CC BY-NC-SA 4.0.</p>
    </div>
  );
}
