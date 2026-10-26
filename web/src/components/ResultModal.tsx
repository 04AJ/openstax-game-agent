import { useEffect } from "react";
import type { Explanation, GameEvent, GameView } from "../types";
import { Genotype } from "./Alleles";
import { PredictionCompare, SkillChecks } from "./BreedResult";
import Critter from "./Critter";
import { ExplanationBubble, FeedItem, HIDDEN_KINDS } from "./OpponentFeed";
import Punnett from "./Punnett";

interface Props {
  view: GameView;
  /** The events the last action produced. */
  events: GameEvent[];
  onClose: () => void;
}

/** What happened after a round-ending action, shown big and visual. */
export default function ResultModal({ view, events, onClose }: Props) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const main = events.find((e) => e.actor === "student" && (e.kind === "breed" || e.kind === "test_cross"));
  const explanation = main ? events.find((e) => e.kind === "explanation" && e.seq > main.seq) : undefined;
  const rest = events.filter((e) => e !== main && e !== explanation && !HIDDEN_KINDS.has(e.kind));
  const over = events.find((e) => e.kind === "game_over");

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal" role="dialog" aria-modal="true" aria-label="Round results" onClick={(e) => e.stopPropagation()}>
        {main?.kind === "breed" && <BreedReveal view={view} e={main} />}
        {main?.kind === "test_cross" && <TestCrossReveal view={view} e={main} />}
        {!main && <h2 className="modal-title">Round {events[0]?.round ?? view.round - 1} recap</h2>}

        {explanation && (
          <div className="modal-section">
            <h3>Your rival explains</h3>
            <ExplanationBubble view={view} explanation={explanation.data as Explanation} source={explanation.source} />
          </div>
        )}

        {rest.length > 0 && (
          <div className="modal-section">
            <h3>Meanwhile on the island</h3>
            <ol className="feed-list meanwhile">
              {rest.map((e) => (
                <FeedItem key={e.seq} view={view} e={e} />
              ))}
            </ol>
          </div>
        )}

        <div className="modal-actions">
          <button className="big" onClick={onClose} autoFocus>
            {over ? "See the final board" : "Next round →"}
          </button>
        </div>
      </div>
    </div>
  );
}

function BreedReveal({ view, e }: { view: GameView; e: GameEvent }) {
  const d = e.data;
  const gene = view.genes[d.gene];
  const habitat = view.habitats.find((h) => h.id === d.habitat);
  const ok = d.evaluation.correct;
  const parents = (d.parents as string[]).map((id) => view.colonies.find((c) => c.id === id));
  const r = d.result;

  return (
    <>
      <div className={`reveal-banner ${ok ? "good" : "bad"}`}>
        <span className="reveal-icon">{ok ? "🎉" : "🤔"}</span>
        <div>
          <h2>{ok ? "Correct prediction!" : "Not quite!"}</h2>
          <p>
            {ok
              ? `You earned +${d.bonus} supplies.`
              : `Your rival gains ${view.rules.contest_reward} supplies${d.settled ? ` and contests this settlement for ${view.rules.contest_rounds} rounds` : ""}.${d.bonus > 0 ? ` You still earned +${d.bonus} for your reasoning.` : ""}`}
          </p>
        </div>
      </div>

      <div className="family">
        {parents.map((p, i) => (
          <div key={i} className="family-member">
            {p && <Critter phenotype={p.phenotype} size={88} flip={i === 1} highlight />}
            <Genotype gene={gene} genotype={r.parents[i]} />
            <span className="muted">Parent {i + 1}</span>
          </div>
        ))}
        <span className="family-arrow">→</span>
        <div className="family-member baby">
          <div className="baby-pop">
            <Critter phenotype={d.offspring.phenotype} size={120} highlight />
          </div>
          <Genotype gene={gene} genotype={d.offspring.genotype} size="lg" />
          <strong>{d.offspring.phenotype}</strong>
          <span className={`destination ${d.settled ? "good" : ""}`}>
            {d.settled ? `🏡 Settled ${habitat?.name}` : `⚓ Back to harbor · ${habitat?.name} needs ${habitat?.required_phenotype}`}
          </span>
        </div>
      </div>

      <SkillChecks evaluation={d.evaluation} />

      <div className="modal-grid">
        <div className="modal-section">
          <h3>The real Punnett square</h3>
          <Punnett gene={gene} top={r.gametes[0]} side={r.gametes[1]} cells={r.square} topLabel="Parent 1" sideLabel="Parent 2" />
        </div>
        <div className="modal-section">
          <h3>Your prediction vs. the real odds</h3>
          <PredictionCompare gene={gene} predicted={d.evaluation.predicted} actual={d.evaluation.actual} />
          <p className="muted small-text">The offspring is one random draw from the real odds, so even a likely look can miss.</p>
        </div>
      </div>
    </>
  );
}

function TestCrossReveal({ view, e }: { view: GameView; e: GameEvent }) {
  const d = e.data;
  const colony = view.colonies.find((c) => c.id === d.colony);
  const gene = colony ? view.genes[colony.gene] : undefined;
  const solved = d.consistent.length === 1;
  return (
    <>
      <div className={`reveal-banner ${solved ? "good" : "neutral"}`}>
        <span className="reveal-icon">🔬</span>
        <div>
          <h2>Test cross results</h2>
          <p>
            {solved ? "Genotype revealed!" : "Not conclusive yet: every offspring looked the same."}
          </p>
        </div>
      </div>
      <div className="family">
        <div className="family-member">
          {colony && <Critter phenotype={colony.phenotype} size={88} highlight />}
          <span className="muted">Your colony</span>
        </div>
        <span className="family-arrow">×</span>
        <div className="family-member">
          {gene && <Genotype gene={gene} genotype={d.tester} />}
          <span className="muted">Recessive tester</span>
        </div>
        <span className="family-arrow">→</span>
        <div className="observed big">
          {d.observed.map((ph: string, i: number) => (
            <div key={i} className="baby-pop" style={{ animationDelay: `${i * 120}ms` }}>
              <Critter phenotype={ph} size={64} />
              <span className="small-text">{ph}</span>
            </div>
          ))}
        </div>
      </div>
      <p className="center">
        Genotype{solved ? " is" : " could be"}{" "}
        {gene
          ? (d.consistent as string[]).map((g, i) => (
              <span key={g}>
                {i > 0 && " or "}
                <Genotype gene={gene} genotype={g} />
              </span>
            ))
          : d.consistent.join(" or ")}
      </p>
    </>
  );
}
