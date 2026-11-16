import type { EventSource, Explanation, GameEvent, GameView } from "../types";
import { resourceIcon } from "../traits";
import { Genotype } from "./Alleles";
import { PredictionCompare, SkillChecks } from "./BreedResult";
import Citations from "./Citations";
import Critter from "./Critter";
import Punnett from "./Punnett";

export function AiAvatar({ size = 36 }: { size?: number }) {
  return (
    <span className="avatar ai" style={{ width: size, height: size }} aria-hidden>
      <Critter phenotype="silver ears" size={size * 1.15} />
    </span>
  );
}

/** Event kinds that are bookkeeping for the log, not something to show the student. */
export const HIDDEN_KINDS = new Set(["start", "grounding", "llm_turn"]);

const SOURCES: Record<EventSource, { label: string; title: string }> = {
  llm: { label: "✨ Claude · textbook-checked", title: "Written by Claude; every citation, ratio, and claim passed the grounding check." },
  scripted: { label: "📜 Scripted", title: "Templated explanation built from the genetics adapter." },
  fallback: {
    label: "↩ Template",
    title: "Claude's explanation failed the grounding check or the AI was unavailable, so the templated explanation is shown.",
  },
};

export function SourceBadge({ source }: { source?: EventSource }) {
  if (!source) return null;
  return (
    <span className={`source-badge ${source}`} title={SOURCES[source].title}>
      {SOURCES[source].label}
    </span>
  );
}

export function ExplanationBubble({ view, explanation, source }: { view: GameView; explanation: Explanation; source?: EventSource }) {
  const habitat = view.habitats.find((h) => h.id === explanation.habitat);
  return (
    <div className="bubble ai">
      <div className="bubble-head">
        {habitat && <span className="bubble-tag">{habitat.concept_name}</span>}
        <SourceBadge source={source} />
      </div>
      <p>{explanation.text}</p>
      <Citations gameId={view.id} ids={explanation.citations} section={view.section.number} />
    </div>
  );
}

export function FeedItem({ view, e }: { view: GameView; e: GameEvent }) {
  const d = e.data;
  const habitat = (id: string) => view.habitats.find((h) => h.id === id);

  switch (e.kind) {
    case "explanation":
      return (
        <li className="feed-row ai">
          <AiAvatar />
          <ExplanationBubble view={view} explanation={d as Explanation} source={e.source} />
        </li>
      );
    case "trade_offer":
      return (
        <li className="feed-row ai">
          <AiAvatar />
          <div className="bubble ai trade-bubble">
            <span className="bubble-tag">🤝 Trade offer</span>
            <div className="inline-critter">
              <Critter phenotype={d.phenotype} size={48} highlight />
              <p>"{d.text}"</p>
            </div>
          </div>
        </li>
      );
    case "breed": {
      if (e.actor === "opponent") {
        const h = habitat(d.habitat);
        return (
          <li className="feed-row ai">
            <AiAvatar />
            <div className="bubble ai compact">
              <div className="inline-critter">
                <Critter phenotype={d.phenotype} size={44} flip />
                <p>
                  I bred a <strong>{d.phenotype}</strong> shorehopper for {h?.name ?? d.habitat}.{" "}
                  {d.settled ? <span className="good-text">It settled.</span> : <span className="muted">It didn't fit, so it stays at my harbor.</span>}
                </p>
              </div>
            </div>
          </li>
        );
      }
      const gene = view.genes[d.gene];
      const r = d.result;
      const ok = d.evaluation.correct;
      const h = habitat(d.habitat);
      return (
        <li className="feed-row you">
          <div className={`bubble you ${ok ? "good" : "bad"}`}>
            <div className="inline-critter">
              <Critter phenotype={d.offspring.phenotype} size={56} highlight />
              <div>
                <strong>{ok ? "✓ Correct prediction" : "✗ Wrong prediction"}</strong>
                {d.bonus > 0 && <span className="bonus-chip on">+{d.bonus}</span>}
                <p className="muted">
                  Offspring: {d.offspring.phenotype} <Genotype gene={gene} genotype={d.offspring.genotype} size="sm" />.{" "}
                  {d.settled ? `Settled in ${h?.name}.` : "Went to your harbor."}
                </p>
              </div>
            </div>
            <details>
              <summary>Show the cross</summary>
              <SkillChecks evaluation={d.evaluation} />
              <Punnett gene={gene} top={r.gametes[0]} side={r.gametes[1]} cells={r.square} compact />
              <PredictionCompare gene={gene} predicted={d.evaluation.predicted} actual={d.evaluation.actual} />
            </details>
          </div>
        </li>
      );
    }
    case "test_cross": {
      const colony = view.colonies.find((c) => c.id === d.colony);
      const gene = colony ? view.genes[colony.gene] : undefined;
      return (
        <li className="feed-row you">
          <div className="bubble you">
            <strong>🔬 Test cross</strong>{" "}
            <span className="muted">
              with a {gene ? <Genotype gene={gene} genotype={d.tester} size="sm" /> : d.tester} tester
            </span>
            <div className="observed">
              {d.observed.map((ph: string, i: number) => (
                <Critter key={i} phenotype={ph} size={40} />
              ))}
            </div>
          </div>
        </li>
      );
    }
    case "recruit":
      return e.actor === "student" ? (
        <li className="feed-row you">
          <div className="bubble you compact inline-critter">
            <Critter phenotype={d.phenotype} size={40} /> You recruited a certified <strong>{d.phenotype}</strong> breeder.
          </div>
        </li>
      ) : (
        <li className="feed-row ai">
          <AiAvatar />
          <div className="bubble ai compact inline-critter">
            <Critter phenotype={d.phenotype} size={40} flip /> I recruited a <strong>{d.phenotype}</strong> breeder.
          </div>
        </li>
      );
    case "trade":
      return (
        <li className="feed-row you">
          <div className="bubble you compact">{d.accepted ? `🤝 You traded for a ${d.phenotype} colony.` : "🙅 You declined the trade."}</div>
        </li>
      );
    case "production": {
      const fmt = (side: Record<string, number> = {}) =>
        Object.entries(side)
          .map(([res, n]) => `${resourceIcon(res)}×${n}`)
          .join(" ");
      const mine = fmt(d.student);
      const theirs = fmt(d.opponent);
      return (
        <li className="feed-row system">
          <span className="system-pill">
            🌱 Harvest · you {mine || "nothing"} · AI {theirs || "nothing"}
          </span>
        </li>
      );
    }
    case "opponent_fallback":
      return (
        <li className="feed-row system">
          <span className="system-pill notice" title={d.reason}>
            ↩ The AI rival couldn't finish its turn, so the scripted rival played it.
          </span>
        </li>
      );
    case "opponent_mode":
      return (
        <li className="feed-row system">
          <span className="system-pill notice">{d.mode === "llm" ? "✨ Claude is now your rival." : "📜 The scripted rival is now playing."}</span>
        </li>
      );
    case "onset":
      return (
        <li className="feed-row system">
          <span className="system-pill warn">
            💀 {d.owner === "student" ? "One of your colonies" : "An opponent colony"} was lost to late-onset wasting.
          </span>
        </li>
      );
    case "pass":
      return e.actor === "student" ? (
        <li className="feed-row you">
          <div className="bubble you compact">⏭ You passed.</div>
        </li>
      ) : null;
    case "game_over":
      return (
        <li className="feed-row system">
          <span className="system-pill big">
            🏁 Game over · you {d.scores.student} : AI {d.scores.opponent} ·{" "}
            {d.winner === "student" ? "You win! 🎉" : d.winner === "tie" ? "Tie." : "The opponent wins."}
          </span>
        </li>
      );
    default:
      return null;
  }
}

export default function OpponentFeed({ view }: { view: GameView }) {
  const rounds = new Map<number, GameEvent[]>();
  for (const e of view.events) {
    if (HIDDEN_KINDS.has(e.kind)) continue;
    rounds.set(e.round, [...(rounds.get(e.round) ?? []), e]);
  }
  const ordered = [...rounds.entries()].sort((x, y) => y[0] - x[0]);

  return (
    <section className="panel feed">
      <div className="panel-head">
        <h2>
          <AiAvatar size={28} /> Rival & game log
        </h2>
        <span className="muted">Newest first</span>
      </div>
      {ordered.length === 0 ? (
        <div className="feed-empty">
          <AiAvatar size={48} />
          <p>"I'm your rival on this island. Breed a colony and I'll explain how the cross really worked, straight from the textbook."</p>
        </div>
      ) : (
        <ol className="feed-list">
          {ordered.map(([round, events]) => (
            <li key={round} className="feed-round">
              <span className="round-divider">Round {round}</span>
              <ol>
                {events.map((e) => (
                  <FeedItem key={e.seq} view={view} e={e} />
                ))}
              </ol>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
