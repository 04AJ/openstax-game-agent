import { useEffect, useState } from "react";
import { api } from "../api";
import type { EngineSuggestions as Suggestions } from "../types";
import { ProblemBanner, StatusBadge, estimatedCost, useAction } from "./common";

/**
 * On the Generate page: rank existing engines by how well they fit a section, chapter, unit, or
 * topic (instant, from the book index), optionally with Claude's reasons and a new-game idea.
 */
export default function EngineSuggestions({
  section,
  claudeAvailable,
  onUse,
  onNew,
  onSection,
}: {
  section: string;
  claudeAvailable: boolean;
  onUse: (engineId: string) => void;
  onNew: (idea?: { name: string; description: string }) => void;
  onSection: (number: string) => void;
}) {
  const [query, setQuery] = useState(section);
  const [edited, setEdited] = useState(false);
  const [askClaude, setAskClaude] = useState(false);
  const [result, setResult] = useState<Suggestions | null>(null);
  const [busy, problem, run, clear] = useAction();

  useEffect(() => {
    if (!edited) setQuery(section);
  }, [section, edited]);

  function search() {
    setResult(null);
    run(async () => setResult(await api.instructor.suggestEngines(query.trim(), askClaude && claudeAvailable)));
  }

  const idea = result?.claude?.new_game ?? undefined;
  const usage = result?.claude?.usage;
  const covered = result?.scope.sections.filter((s) => s.patterns.length > 0) ?? [];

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

          {!result.note && (
            <ol className="suggest-list">
              {result.engines.map((e, i) => (
                <li key={e.id} className={i === 0 ? "best" : ""}>
                  <div className="suggest-head">
                    <strong>{e.name}</strong> <StatusBadge status={e.status} />
                    {i === 0 && <span className="tag computed">best fit</span>}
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
              {usage && Object.keys(usage).length > 0 && <span className="muted small-text">Claude's ranking cost about ${estimatedCost(usage).toFixed(2)}</span>}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
