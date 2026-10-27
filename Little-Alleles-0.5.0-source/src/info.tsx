import { useState } from "react";
import type { ReactNode } from "react";
import { Icon, MouseArt } from "./components.tsx";

export function InfoView({ biology }: { biology: ReactNode }) {
  const [tab, setTab] = useState<"game" | "biology">("game");
  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">THE MEADOW HANDBOOK</div>
          <h1>Info</h1>
          <p>
            The rules, the visual clues, and the biology behind your choices.
          </p>
        </div>
      </div>
      <div
        className="info-tabs"
        role="tablist"
        aria-label="Info sections"
        onKeyDown={(event) => {
          if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key))
            return;
          event.preventDefault();
          const next =
            event.key === "Home"
              ? "game"
              : event.key === "End"
                ? "biology"
                : tab === "game"
                  ? "biology"
                  : "game";
          setTab(next);
          document
            .getElementById(`${next === "game" ? "game" : "biology"}-info-tab`)
            ?.focus();
        }}
      >
        <button
          role="tab"
          id="game-info-tab"
          aria-controls="game-info-panel"
          aria-selected={tab === "game"}
          tabIndex={tab === "game" ? 0 : -1}
          onClick={() => setTab("game")}
        >
          Game basics
        </button>
        <button
          role="tab"
          id="biology-info-tab"
          aria-controls="biology-info-panel"
          aria-selected={tab === "biology"}
          tabIndex={tab === "biology" ? 0 : -1}
          onClick={() => setTab("biology")}
        >
          Biology & sources
        </button>
      </div>
      <div
        role="tabpanel"
        id={tab === "game" ? "game-info-panel" : "biology-info-panel"}
        aria-labelledby={tab === "game" ? "game-info-tab" : "biology-info-tab"}
      >
        {tab === "biology" ? (
          biology
        ) : (
          <div className="guide-grid game-info-grid">
            <section className="surface guide-card">
              <span className="tiny-icon">
                <Icon name="mouse" />
              </span>
              <h2>Read a mouse</h2>
              <p>
                Every active genotype stays visible. Each mouse carries two
                allele copies per gene; a newborn inherits one from each parent.
              </p>
              <div className="info-inheritance">
                <span>A from one parent</span>
                <strong>+</strong>
                <span>a from the other</span>
                <strong>→</strong>
                <b>Aa</b>
              </div>
              <p>
                Uppercase and lowercase letters identify allele forms. AA and Aa
                share the dominant phenotype; aa expresses the recessive
                phenotype. The trait atlas connects those symbols to pictures.
              </p>
            </section>
            <section className="surface guide-card">
              <span className="tiny-icon">
                <Icon name="check" />
              </span>
              <h2>Read the target clues</h2>
              <p>
                Example target: <strong>aa</strong>
              </p>
              <div className="info-chip-legend">
                <span>Aa</span>
                <span className="meets-target">aa ✓</span>
              </div>
              <p>
                Green genotype chips meet that gene's target requirement. A
                mouse must match <strong>all active requirements</strong> to
                match the complete target. A_ accepts AA or Aa. Green is a
                target cue, not a survival advantage.
              </p>
              <p>
                One <strong>newborn</strong> must match the target and survive
                the season to win. A target founder alone does not win.
              </p>
            </section>
            <section className="surface guide-card">
              <span className="tiny-icon">
                <Icon name="flask" />
              </span>
              <h2>Read offspring probabilities</h2>
              <p>
                The pictures and target-at-birth percentage describe each
                newborn <strong>before survival</strong>. They include the
                configured newborn mutation chance. Omitted genotype
                combinations are counted in the preview's “Other” total.
              </p>
              <p>
                A 25% chance does not guarantee one matching newborn in every
                litter of four. The guided first level deliberately uses fixed
                litters; free play and later levels sample births independently.
              </p>
            </section>
            <section className="surface guide-card">
              <span className="tiny-icon">
                <Icon name="leaf" />
              </span>
              <h2>Follow inheritance through survival</h2>
              <div className="info-stages">
                <span>Inherit</span>
                <b>→</b>
                <span>Mutate, if enabled</span>
                <b>→</b>
                <span>Survive</span>
              </div>
              <p>
                Condition effects modify environmental survival. Add the
                baseline, shared condition changes and matching trait bonuses;
                keep the result between 0% and 100%. When two conditions apply,
                combine them before limiting that result.
              </p>
              <p>
                Then multiply condition survival × age survival × crowding
                survival. For example, 80% × 90% × 75% ={" "}
                <strong>54% overall survival</strong>. Weather, aging and
                resource pressure can cause losses after birth.
              </p>
            </section>
            <section className="surface guide-card">
              <span className="tiny-icon">
                <Icon name="chart" />
              </span>
              <h2>Plan and compare evidence</h2>
              <p>
                Select two available mice to form a pair. Each mouse can join
                one pair per season. Compare target chances, survival prospects
                and useful alleles before breeding.
              </p>
              <p>
                The field journal separates all newborns from surviving
                newborns. Compare these groups to investigate selection, then
                consider chance and small sample sizes before drawing a
                conclusion. Resting adults remain alive and retain their
                alleles.
              </p>
            </section>
            <section className="surface guide-card">
              <span className="tiny-icon">
                <Icon name="book" />
              </span>
              <h2>A fictional meadow model</h2>
              <div className="info-mice">
                <MouseArt
                  genome={{ A: "Aa", B: "Bb", C: "Cc", D: "Dd", E: "Ee" }}
                />
                <MouseArt
                  genome={{ A: "aa", B: "bb", C: "cc", D: "dd", E: "ee" }}
                />
              </div>
              <p>
                The mice, trait advantages and event effects are teaching
                examples. These independent genes follow complete dominance.
                Mutation switches between two allele forms in newborns only; it
                is not a real mouse mutation-rate estimate.
              </p>
              <p>
                Linkage, migration, sex restrictions and inbreeding effects are
                outside this model. Open <strong>Biology & sources</strong> for
                the scientific concepts and textbook links.
              </p>
            </section>
          </div>
        )}
      </div>
    </>
  );
}
