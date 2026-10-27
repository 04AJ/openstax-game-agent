import { useState } from "react";
import { GENES, TRAITS, WEATHERS, crowdingProbability } from "./game/engine.ts";
import type { Config, Genome } from "./game/engine.ts";
import { selectionExample } from "./game/selection.ts";
import { GeneDot, Icon, MouseArt, Percent } from "./components.tsx";

const NEUTRAL: Genome = { A: "Aa", B: "Bb", C: "Cc", D: "dd", E: "ee" };
export function VisualTraitKey({ loci }: { loci: number }) {
  return (
    <details className="surface trait-key visual-trait-key" open>
      <summary>
        Trait atlas <span>Match the picture to the genotype</span>
      </summary>
      <div className="trait-key-grid">
        {GENES.slice(0, loci).map((gene) => (
          <section key={gene} aria-label={TRAITS[gene].name}>
            <h3>
              <GeneDot gene={gene} />
              {TRAITS[gene].name}
            </h3>
            <div className="trait-portraits">
              {[true, false].map((upper) => (
                <figure key={String(upper)}>
                  <MouseArt
                    genome={{
                      ...NEUTRAL,
                      [gene]: upper
                        ? gene.repeat(2)
                        : gene.toLowerCase().repeat(2),
                    }}
                    loci={5}
                    focusTrait={gene}
                  />
                  <figcaption>
                    <strong>
                      {upper
                        ? `${gene}${gene} / ${gene}${gene.toLowerCase()}`
                        : gene.toLowerCase().repeat(2)}
                    </strong>
                    <span>
                      {upper ? TRAITS[gene].dominant : TRAITS[gene].recessive}
                    </span>
                  </figcaption>
                </figure>
              ))}
            </div>
          </section>
        ))}
      </div>
    </details>
  );
}

export function CrowdingNote({
  config,
  populationSize,
  chance,
  past = false,
}: {
  config: Config;
  populationSize: number;
  chance?: number;
  past?: boolean;
}) {
  const factor = chance ?? crowdingProbability(config, populationSize);
  const r = config.offspringPerPair / 2;
  const pressure = (r * populationSize) / config.capacity;
  const compact = (value: number) => Number(value.toFixed(4));
  return (
    <div className="crowding-note calculation-note">
      <Icon name="leaf" size={19} />
      <div>
        <strong>
          Resource survival factor{past ? " this season" : ""}:{" "}
          <Percent value={factor} />
        </strong>
        <p className="crowding-equation" aria-label="Crowding calculation">
          1 ÷ (1 + {compact(r)} × {populationSize} ÷ {config.capacity}) ≈ 1 ÷{" "}
          {compact(1 + pressure)} ≈ <Percent value={factor} />
        </p>
        <details>
          <summary>What goes into this calculation?</summary>
          <dl>
            <div>
              <dt>N = {populationSize}</dt>
              <dd>Living mice at the start of the season.</dd>
            </div>
            <div>
              <dt>K = {config.capacity}</dt>
              <dd>Habitat support, a resource reference.</dd>
            </div>
            <div>
              <dt>r = {compact(r)}</dt>
              <dd>
                Base litter size {config.offspringPerPair} ÷ 2. Seasonal litter
                bonuses do not change r.
              </dd>
            </div>
          </dl>
          <p>
            The model uses 1 ÷ (1 + rN/K). Multiply each mouse's condition
            survival and age survival by this factor. It affects parents and
            newborns equally; it does not remove mice to enforce a population
            cap.
          </p>
        </details>
      </div>
    </div>
  );
}

export function SelectionLesson({ config }: { config: Config }) {
  const [conditionId, setConditionId] = useState("heat");
  const condition = WEATHERS.find((w) => w.id === conditionId)!;
  const example = selectionExample(config, condition);
  return (
    <div className="selection-lesson" aria-label="Selection worked example">
      <div className="selection-example-heading">
        <div>
          <div className="eyebrow">
            WORKED EXAMPLE · CONDITION SURVIVAL ONLY
          </div>
          <h3>Same mice. A different pressure.</h3>
        </div>
        <div
          className="selection-scenarios"
          role="group"
          aria-label="Example condition"
        >
          {["heat", "cold", "competition"].map((id) => (
            <button
              key={id}
              aria-pressed={conditionId === id}
              className={conditionId === id ? "active" : ""}
              onClick={() => setConditionId(id)}
            >
              {WEATHERS.find((w) => w.id === id)!.title}
            </button>
          ))}
        </div>
      </div>
      <p>
        Begin with 10 AA mice and 10 aa mice: half the allele copies are a. All
        other genotypes are identical. Switch the condition to compare their
        survival chances.
      </p>
      <div className="selection-comparison">
        {[
          {
            genome: example.amber,
            chance: example.amberChance,
            count: example.amberSurvivors,
            label: "Amber · AA",
          },
          {
            genome: example.silver,
            chance: example.silverChance,
            count: example.silverSurvivors,
            label: "Silver · aa",
          },
        ].map((group) => (
          <div className="selection-group" key={group.label}>
            <MouseArt genome={group.genome} loci={5} />
            <div>
              <strong>{group.label}</strong>
              <span>
                Condition survival:{" "}
                <b>
                  <Percent value={group.chance} />
                </b>
              </span>
              <div className="selection-bar" aria-hidden="true">
                <i style={{ width: `${group.chance * 100}%` }} />
              </div>
              <span>
                10 × {Number(group.chance.toFixed(3))} ={" "}
                <b>{Number(group.count.toFixed(2))}</b> survivors in expectation
              </span>
            </div>
          </div>
        ))}
      </div>
      <div className="selection-evidence">
        <strong>
          a copies: 50% before →{" "}
          {example.lowerFrequency === null ? (
            "undefined (no expected survivors)"
          ) : (
            <Percent value={example.lowerFrequency} />
          )}{" "}
          from expected survivors
        </strong>
        <p>
          {example.lowerFrequency === null
            ? "With no expected survivors, there is no surviving gene pool to measure."
            : Math.abs(example.amberChance - example.silverChance) < 1e-10
              ? "Neither fur type has an advantage here. Their expected proportions stay the same, but a small real population can still change through random losses."
              : "Different survival chances change the proportions in this calculation. Actual counts are random; even a favored mouse may not survive. Survivors must reproduce for their alleles to reach the next generation."}
        </p>
      </div>
      <p className="selection-assumptions">
        This illustration uses your baseline survival and selection strength
        with the example condition enabled. It isolates one survival stage;
        aging and crowding are omitted. Decimal mice are expected counts, not
        literal animals. The trait advantages are fictional teaching rules.
      </p>
    </div>
  );
}
