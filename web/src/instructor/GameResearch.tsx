import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api";
import type { EngineSuggestions, GameProposal, GameResearch as Research, ScreenDesign } from "../types";
import { type Problem, estimatedCost, finishJob, kindLabel, useAction } from "./common";

/** A researched screen design's parts, in the order the cards show them. */
const SCREEN_PARTS: [keyof ScreenDesign, string][] = [
  ["layout", "Layout"],
  ["board", "Board"],
  ["pieces", "Pieces"],
  ["interaction", "Clicks"],
  ["focus", "Focus"],
  ["encoding", "Colors and symbols"],
];

type Section = EngineSuggestions["scope"]["sections"][number];

/**
 * Research a new kind of game for a part of the book. The server researches in the background
 * (a minute or two) and the page polls it. Starting again, clearing, or leaving the page stops
 * the polling; the server keeps researching, and asking again for the same sections joins it.
 */
export function useResearch(): {
  research: Research | null;
  researching: boolean;
  problem: Problem | null;
  start: (query: string) => void;
  clear: () => void;
} {
  const [research, setResearch] = useState<Research | null>(null);
  const [researching, problem, run, clearProblem] = useAction();
  const token = useRef(0);
  useEffect(
    () => () => {
      token.current++;
    },
    [],
  );

  function start(query: string) {
    const mine = ++token.current;
    setResearch(null);
    run(async () => {
      const job = await finishJob(await api.instructor.researchGame(query), api.instructor.researchJob, () => token.current === mine);
      if (job?.research) setResearch(job.research);
    });
  }

  function clear() {
    token.current++;
    setResearch(null);
    clearProblem();
  }

  return { research, researching, problem, start, clear };
}

/**
 * Researched briefs for a new kind of game: gameplay, content, how answers are derived, the
 * learning objectives it teaches, the screen, and sources. Approving one starts a new-engine
 * run for the chosen section that carries the brief.
 */
export default function GameResearch({
  research,
  busy,
  onApprove,
  onEdit,
  editLabel = "Edit it in the form first",
}: {
  research: Research;
  busy: boolean;
  onApprove: (proposal: GameProposal, section: Section) => void;
  onEdit: (proposal: GameProposal, section: Section) => void;
  editLabel?: string;
}) {
  const labels = useMemo(() => Object.fromEntries(research.scope.patterns.map((p) => [p.adapter, p.label])), [research]);
  const sections = research.scope.sections.filter((s) => s.facts > 0 || s.patterns.length > 0);

  return (
    <div className="research">
      <p className="small-text muted">
        Claude ran {research.searches} web search{research.searches === 1 ? "" : "es"} and proposes {research.proposals.length} brief
        {research.proposals.length === 1 ? "" : "s"} for a new engine, best first · about ${estimatedCost(research.usage).toFixed(2)}
      </p>
      <ol className="suggest-list">
        {research.proposals.map((p, i) => (
          <Proposal key={p.name} proposal={p} best={i === 0} sections={sections} labels={labels} busy={busy} onApprove={onApprove} onEdit={onEdit} editLabel={editLabel} />
        ))}
      </ol>
    </div>
  );
}

function Proposal({
  proposal,
  best,
  sections,
  labels,
  busy,
  onApprove,
  onEdit,
  editLabel,
}: {
  proposal: GameProposal;
  best: boolean;
  sections: Section[];
  labels: Record<string, string>;
  busy: boolean;
  onApprove: (proposal: GameProposal, section: Section) => void;
  onEdit: (proposal: GameProposal, section: Section) => void;
  editLabel: string;
}) {
  // Default to the section that states the most of this design's objectives and content (then the most facts).
  const ranked = [...sections].sort((a, b) => overlap(b, proposal) - overlap(a, proposal) || b.facts - a.facts);
  const [number, setNumber] = useState(ranked[0]?.number ?? "");
  const section = sections.find((s) => s.number === number) ?? ranked[0];

  return (
    <li className={best ? "best" : ""}>
      <div className="suggest-head">
        <strong>{proposal.name}</strong>
        <span className="tag cited">{proposal.genre}</span>
        {best && <span className="tag computed">recommended</span>}
      </div>
      <p>{proposal.description}</p>
      <p className="claude-reason small-text">{proposal.why}</p>
      <dl className="brief small-text">
        <dt>Made of</dt>
        <dd>
          {proposal.content.fact_kinds.map((k) => (
            <span key={k} className="tag facts pattern-tag">
              {kindLabel(k)} facts
            </span>
          ))}
          {proposal.content.calculators.map((a) => (
            <span key={a} className="tag computed pattern-tag">
              {labels[a] ?? a}
            </span>
          ))}
        </dd>
        <dt>Answers</dt>
        <dd>{proposal.answers}</dd>
        <dt>Teaches</dt>
        <dd>
          <ul>
            {proposal.objectives.map((o) => (
              <li key={o}>{o}</li>
            ))}
          </ul>
        </dd>
        <dt>Screen</dt>
        <dd>
          {proposal.ui}
          {proposal.screen && (
            <details className="small-text">
              <summary>Screen design</summary>
              <dl className="screen-design">
                {SCREEN_PARTS.map(([key, label]) => (
                  <div key={key}>
                    <dt>{label}</dt>
                    <dd>{proposal.screen![key]}</dd>
                  </div>
                ))}
              </dl>
            </details>
          )}
        </dd>
      </dl>
      {proposal.inspirations.length > 0 && <p className="small-text muted">Inspired by {proposal.inspirations.join(", ")}</p>}
      <details className="small-text">
        <summary>
          {proposal.sources.length} source{proposal.sources.length === 1 ? "" : "s"}
        </summary>
        <ul>
          {proposal.sources.map((s) => (
            <li key={s.url}>
              <a href={s.url} target="_blank" rel="noopener noreferrer">
                {s.title || s.url}
              </a>
            </li>
          ))}
        </ul>
      </details>
      {section && (
        <div className="row approve-row">
          {sections.length > 1 && (
            <label className="field build-for">
              <span>Build it for</span>
              <select value={section.number} onChange={(e) => setNumber(e.target.value)}>
                {sections.map((s) => (
                  <option key={s.number} value={s.number}>
                    §{s.number} {s.title}
                  </option>
                ))}
              </select>
            </label>
          )}
          <button className="small" disabled={busy} onClick={() => onApprove(proposal, section)}>
            {busy ? "Starting…" : `Approve and generate for §${section.number}`}
          </button>
          <button className="small ghost" disabled={busy} onClick={() => onEdit(proposal, section)}>
            {editLabel}
          </button>
        </div>
      )}
    </li>
  );
}

function overlap(section: Section, proposal: GameProposal): number {
  const objectives = proposal.objectives.filter((o) => section.learning_objectives.includes(o)).length;
  const kinds = proposal.content.fact_kinds.filter((k) => (section.kinds[k] ?? 0) > 0).length;
  const calculators = proposal.content.calculators.filter((a) => section.patterns.includes(a)).length;
  return 10 * objectives + kinds + calculators;
}
