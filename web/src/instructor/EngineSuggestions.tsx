import { useEffect, useState } from "react";
import { api } from "../api";
import type { GameProposal, GameResearch as Research, EngineSuggestions as Suggestions } from "../types";
import { ProblemBanner, StatusBadge, estimatedCost, useAction } from "./common";
import GameResearch from "./GameResearch";

type Section = Suggestions["scope"]["sections"][number];

/**
 * On the Generate page: rank existing engines by how well they fit a section, chapter, unit, or
 * topic (instant, from the book index), optionally with Claude's reasons. When no engine fits,
 * Claude can research a new kind of game on the web; approving a design starts a new-engine run.
 */
export default function EngineSuggestions({
  section,
  claudeAvailable,
  onUse,
  onNew,
  onSection,
  onApprove,
  onEdit,
}: {
  section: string;
  claudeAvailable: boolean;
  onUse: (engineId: string) => void;
  onNew: (idea?: { name: string; description: string }) => void;
  onSection: (number: string) => void;
  onApprove: (proposal: GameProposal, section: Section) => Promise<void>;
  onEdit: (proposal: GameProposal, section: Section) => void;
}) {
  const [query, setQuery] = useState(section);
  const [edited, setEdited] = useState(false);
  const [askClaude, setAskClaude] = useState(false);
  const [result, setResult] = useState<Suggestions | null>(null);
  const [busy, problem, run, clear] = useAction();
  const [research, setResearch] = useState<Research | null>(null);
  const [researching, researchProblem, runResearch, clearResearch] = useAction();
  const [approving, approveProblem, runApprove, clearApprove] = useAction();

  useEffect(() => {
    if (!edited) setQuery(section);
  }, [section, edited]);

  function search() {
    setResult(null);
    setResearch(null);
    clearResearch();
    run(async () => setResult(await api.instructor.suggestEngines(query.trim(), askClaude && claudeAvailable)));
  }

  const idea = result?.claude?.new_game ?? undefined;
  const usage = result?.claude?.usage;
  const covered = result?.scope.sections.filter((s) => s.patterns.length > 0) ?? [];

  function startResearch() {
    setResearch(null);
    clear();
    runResearch(async () => setResearch(await api.instructor.researchGame(query.trim())));
  }

  const researchButton = (label: string, primary: boolean) => (
    <button className={primary ? "small" : "small ghost"} onClick={startResearch} disabled={researching || !claudeAvailable} title={claudeAvailable ? undefined : "Needs Claude on the server"}>
      {researching ? "Researching on the web…" : label}
    </button>
  );

  return (
    <div className="suggest">
      <p className="muted small-text">Not sure which kind of game fits? Rank the engines for a section, a chapter, a unit, or a topic.</p>
      <div className="row">
        <label className="field grow">
          <span>Part of the book</span>
          <input
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setEdited(true);
            }}
            onKeyDown={(e) => e.key === "Enter" && query.trim() && search()}
            placeholder="12.2, chapter 12, unit 3, or a topic like blood types"
          />
        </label>
        <button className="ghost" onClick={search} disabled={busy || !query.trim()}>
          {busy ? (askClaude ? "Asking Claude…" : "Ranking…") : "Rank engines"}
        </button>
      </div>
      <label className="small-text check">
        <input type="checkbox" checked={askClaude && claudeAvailable} disabled={!claudeAvailable} onChange={(e) => setAskClaude(e.target.checked)} /> Ask Claude to
        explain the ranking (takes about a minute and costs a few cents){!claudeAvailable && " — unavailable on this server"}
      </label>
      <ProblemBanner problem={problem} onDismiss={clear} />

      {result && (
        <div className="suggest-result">
          <p>
            <strong>{result.scope.label}</strong>{" "}
            <span className="muted">
              · {result.scope.sections.length} section{result.scope.sections.length === 1 ? "" : "s"}
              {covered.length > 0 && `, ${covered.length} teaching patterns a game can compute`}
            </span>
          </p>
          {result.scope.patterns.length > 0 && (
            <p className="small-text">
              Patterns taught, most emphasized first:{" "}
              {result.scope.patterns.map((p) => (
                <span key={p.adapter} className="tag computed pattern-tag">
                  {p.label}
                </span>
              ))}
            </p>
          )}
          {covered.length > 1 && (
            <p className="small-text muted">
              A game covers one section. Use:{" "}
              {covered.map((s) => (
                <button key={s.number} className="link section-link" onClick={() => onSection(s.number)} title={s.title} aria-label={`§${s.number} ${s.title}`}>
                  §{s.number}
                </button>
              ))}
            </p>
          )}
          {result.note && <p className="banner warn-banner">{result.note}</p>}
          {!result.note && !result.fits && (
            <div className="banner warn-banner no-fit">
              <p>
                <strong>No existing engine fits this well.</strong> The best scores {result.engines[0]?.score ?? 0}; an engine fits at {result.fit_score} or more.
                Claude can search the web for game genres and gameplay that suit these sections and propose 2 or 3 designs for a new kind of game. It takes a minute
                or two; the cost is shown afterwards.
              </p>
              {researchButton("Research a new kind of game", true)}
              {!claudeAvailable && <span className="small-text"> Needs Claude credentials on the server.</span>}
            </div>
          )}

          {!result.note && (
            <ol className="suggest-list">
              {result.engines.map((e, i) => (
                <li key={e.id} className={i === 0 ? "best" : ""}>
                  <div className="suggest-head">
                    <strong>{e.name}</strong> <StatusBadge status={e.status} />
                    {i === 0 && e.fits && <span className="tag computed">best fit</span>}
                    <span className="fit" aria-label={`fit ${e.score} out of 100`}>
                      <span className="fit-bar">
                        <span style={{ width: `${e.score}%` }} />
                      </span>
                      {e.score}
                    </span>
                  </div>
                  {e.description && <p className="muted small-text">{e.description}</p>}
                  {e.claude_reason && <p className="claude-reason">{e.claude_reason}</p>}
                  <p className="small-text">{e.reason}</p>
                  {e.missing.length > 0 && e.covers.length > 0 && (
                    <p className="small-text muted">Hasn't played yet: {e.missing.map((a) => result.scope.patterns.find((p) => p.adapter === a)?.label ?? a).join(", ")}</p>
                  )}
                  <button className="small" onClick={() => onUse(e.id)}>
                    Use this engine
                  </button>
                </li>
              ))}
            </ol>
          )}

          {!result.note && (
            <div className="row">
              <button className="small ghost" onClick={() => onNew(idea)}>
                {idea ? `Describe a new kind of game instead (start from Claude's idea, "${idea.name}")` : "Describe a new kind of game instead"}
              </button>
              {result.fits && researchButton("Research a new kind of game anyway", false)}
              {usage && Object.keys(usage).length > 0 && <span className="muted small-text">Claude's ranking cost about ${estimatedCost(usage).toFixed(2)}</span>}
            </div>
          )}

          {researching && <p className="muted small-text">Claude is searching for game genres and designs that fit {result.scope.label}…</p>}
          <ProblemBanner problem={researchProblem} onDismiss={clearResearch} />
          <ProblemBanner problem={approveProblem} onDismiss={clearApprove} />
          {research && (
            <GameResearch
              research={research}
              busy={approving}
              onApprove={(proposal, s) => runApprove(() => onApprove(proposal, s))}
              onEdit={onEdit}
            />
          )}
        </div>
      )}
    </div>
  );
}
