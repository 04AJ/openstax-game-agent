import { GENES, tutorialParents } from "./game/engine.ts";
import type { Config, Genome, Pair, Run } from "./game/engine.ts";
import { previewSummary } from "./game/preview.ts";
import { MouseArt, Percent } from "./components.tsx";

export function OffspringPreview({
  first,
  second,
  config,
  example = false,
}: {
  first: Genome;
  second: Genome;
  config: Config;
  example?: boolean;
}) {
  const { shown, other, count } = previewSummary(first, second, config);
  return (
    <div
      className="offspring-preview"
      aria-label={
        example ? "Example offspring preview" : "Possible offspring preview"
      }
    >
      <strong>{example ? "Example: Aa × Aa" : "Possible offspring"}</strong>
      <div
        className="outcome-thumbnails"
        style={{
          gridTemplateColumns: `repeat(${shown.length}, minmax(0, 1fr))`,
        }}
      >
        {shown.map((outcome) => (
          <div
            key={GENES.slice(0, config.loci)
              .map((g) => outcome.genome[g])
              .join(" ")}
            className={outcome.target ? "preview-target" : ""}
          >
            <MouseArt genome={outcome.genome} loci={config.loci} />
            <span className="preview-genotype">
              {GENES.slice(0, config.loci)
                .map((g) => outcome.genome[g])
                .join(" · ")}
            </span>
            <b>
              <Percent value={outcome.probability} />
            </b>
            {outcome.target && !example && <small>Meets target</small>}
          </div>
        ))}
      </div>
      {count > shown.length && (
        <p>
          Other {count - shown.length} genotype combinations:{" "}
          <Percent value={other} />.
        </p>
      )}
      <p>
        {example
          ? "Choose two mice for their live preview."
          : `Per newborn, before survival.${config.mutationRate > 0 ? " Includes mutation." : ""}`}
      </p>
    </div>
  );
}

function tutorialProgress(run: Run, pairs: Pair[], pending: string | null) {
  const parents = tutorialParents(run).map((id) =>
    run.population.find((m) => m.id === id)!,
  );
  const names = parents.map((m) => `${m.name} (${m.genome.A})`).join(" and ");
  const partner = parents.find((mouse) => mouse.id !== pending)?.name;
  const step =
    run.phase !== "planning" ? 3 : pairs.length ? 2 : pending ? 1 : 0;
  const steps =
    run.round === 1
      ? [
          [
            "Choose the first parent",
            `Select ${parents[0]?.name ?? "a mouse"}. AA has two A alleles; aa has two a alleles.`,
          ],
          [
            "Add a partner",
            `Select ${partner ?? "another mouse"}. Each newborn receives one allele from each parent.`,
          ],
          [
            "Preview, then breed",
            "AA × aa gives Aa with 100% probability. Check the pictures in your breeding plan, then choose Breed & discover.",
          ],
          [
            "Follow the a allele",
            "Both newborns are Aa. They carry a, but A is dominant, so their fur is amber. Choose Plan season 2 to cross the offspring.",
          ],
        ]
      : [
          [
            "Choose an offspring",
            `Select ${parents[0]?.name ?? "an Aa offspring"}, an Aa offspring from season 1. The founders stay visible for comparison.`,
          ],
          [
            "Cross the two carriers",
            `Select ${partner ?? "the other Aa offspring"}. Two amber Aa mice can produce a silver aa mouse.`,
          ],
          [
            "Read the possibilities",
            "Aa × Aa has AA 25%, Aa 50%, aa 25% per birth. Choose Breed & discover to reveal this example's four newborns.",
          ],
          [
            "Goal reached",
            "The aa newborn has silver fur and meets the target. A recessive trait can reappear when two carriers each pass on a.",
          ],
        ];
  return { names, step, steps };
}

export function TutorialHint({
  run,
  pairs,
  pending,
}: {
  run: Run;
  pairs: Pair[];
  pending: string | null;
}) {
  const { step, steps } = tutorialProgress(run, pairs, pending);
  return (
    <div className="tutorial-hint" role="status">
      <strong>
        Step {step + 1} · {steps[step][0]}
      </strong>
      <p>{steps[step][1]}</p>
    </div>
  );
}

export function FirstLevelHelp({
  run,
  pairs,
  pending,
  onFreePlay,
  onTutorial,
}: {
  run: Run;
  pairs: Pair[];
  pending: string | null;
  onFreePlay: () => void;
  onTutorial: () => void;
}) {
  const { names, step, steps } = tutorialProgress(run, pairs, pending);
  if (!run.config.tutorialEnabled)
    return (
      <section className="first-level-help surface">
        <div className="eyebrow">LEVEL 01 · HOW TO PLAY</div>
        <h2>Choose. Compare. Breed. Observe.</h2>
        <p>
          Select two available mice to make a pair. Read their possible
          offspring and target chance, then breed. Compare newborn genotypes
          with your prediction and select parents for the next season. One
          surviving target offspring wins.
        </p>
        <button className="text-button" onClick={onTutorial}>
          Start the guided two-season example
        </button>
      </section>
    );
  return (
    <section className="first-level-help surface" aria-label="Level 1 tutorial">
      <div className="tutorial-heading">
        <div>
          <div className="eyebrow">NEW CONCEPTS · SEGREGATION & DOMINANCE</div>
          <h2>How to play: follow the recessive allele.</h2>
        </div>
        <span className="tutorial-badge">
          Guided example · season {run.round} of 2
        </span>
      </div>
      <p className="tutorial-model">
        This is a fixed worked example. Season 1 produces two Aa mice; season 2
        shows AA, Aa, Aa, aa. Everyone survives. In later levels, births are
        sampled independently: a litter of four is{" "}
        <strong>not guaranteed</strong> to have these ratios.
      </p>
      <ol className="tutorial-steps">
        {steps.map(([title, description], index) => (
          <li
            key={title}
            className={
              step === index ? "current" : step > index ? "complete" : ""
            }
            aria-current={step === index ? "step" : undefined}
          >
            <span>{step > index ? "✓" : index + 1}</span>
            <div>
              <strong>{title}</strong>
              {step === index && <p>{description}</p>}
            </div>
          </li>
        ))}
      </ol>
      <div className="tutorial-bottom">
        <p aria-live="polite">
          {run.phase === "planning"
            ? `This season's cross: ${names}. Highlighted mice are your next parents.`
            : run.phase === "won"
              ? "Ready to combine more traits? Choose level 2, Better together."
              : "Your Aa offspring will be the highlighted parents in season 2."}
        </p>
        <button className="text-button" onClick={onFreePlay}>
          Try level 1 freely
        </button>
      </div>
    </section>
  );
}
