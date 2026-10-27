import {
  GENES,
  TRAITS,
  alleleStatuses,
  crowdingProbability,
} from "./game/engine.ts";
import type {
  Config,
  Gene,
  GeneFilterRule,
  Run,
  Weather,
} from "./game/engine.ts";
import { Icon, Percent } from "./components.tsx";

export function GenePoolPanel({
  run,
  tracked,
  onTrack,
  onInspect,
}: {
  run: Run;
  tracked: Gene[];
  onTrack: (gene: Gene) => void;
  onInspect: (gene: Gene, rule: GeneFilterRule) => void;
}) {
  const statuses = alleleStatuses(run);
  const alerts = statuses.filter((s) => s.status !== "present");
  return (
    <section className="surface gene-pool-panel">
      {alerts.length > 0 && (
        <div className="allele-alerts" role="status" aria-live="polite">
          <div className="allele-alert-heading">
            <Icon name="info" size={19} />
            <strong>Keep an eye on your gene pool</strong>
          </div>
          <div className="allele-alert-list">
            {alerts.map((s) => (
              <div className={`allele-alert allele-${s.status}`} key={s.allele}>
                <p>
                  <strong>
                    {TRAITS[s.gene].shortName} · {s.allele}
                  </strong>{" "}
                  {s.status === "lost"
                    ? "is absent from the living population."
                    : s.status === "declining"
                      ? "is declining and becoming uncommon."
                      : `has only ${s.carriers} living carrier${s.carriers === 1 ? "" : "s"} (${(s.frequency * 100).toFixed(1)}% of allele copies).`}
                  {s.neededForTarget && " Needed for your target."}
                  {s.status === "lost"
                    ? run.config.mutationRate > 0
                      ? " Mutation could restore it, but is not guaranteed."
                      : " Mutation is off, so breeding cannot restore it."
                    : s.availableCarriers === 0
                      ? " All its carriers are resting this season."
                      : " Consider preserving carriers in your breeding plan."}
                </p>
                <button
                  className="inspect-carriers"
                  onClick={() =>
                    onInspect(
                      s.gene,
                      s.allele === s.gene ? "dominant" : "lowerCarrier",
                    )
                  }
                >
                  Find {s.allele} carriers
                  <Icon name="arrow" size={13} />
                </button>
              </div>
            ))}
          </div>
        </div>
      )}
      <details className="gene-tracker" open>
        <summary>
          Gene pool tracker <span>Choose the traits to follow</span>
        </summary>
        <div className="tracked-gene-options">
          {GENES.slice(0, run.config.loci).map((g) => (
            <label key={g}>
              <input
                type="checkbox"
                checked={tracked.includes(g)}
                onChange={() => onTrack(g)}
              />
              {TRAITS[g].name}
            </label>
          ))}
        </div>
        <div className="gene-tracker-grid">
          {GENES.slice(0, run.config.loci)
            .filter((g) => tracked.includes(g))
            .map((g) => {
              const upper = statuses.find((s) => s.allele === g);
              const lower = statuses.find((s) => s.allele === g.toLowerCase());
              return (
                <article key={g}>
                  <h3>
                    {TRAITS[g].name}{" "}
                    <span>
                      {g}/{g.toLowerCase()}
                    </span>
                  </h3>
                  {upper && lower ? (
                    <>
                      <div className="allele-bar" aria-hidden="true">
                        <i style={{ width: `${upper.frequency * 100}%` }} />
                      </div>
                      {[upper, lower].map((s) => (
                        <div className="tracked-allele" key={s.allele}>
                          <strong>
                            {s.allele} <Percent value={s.frequency} />
                          </strong>
                          <span>
                            {s.copies} copies · {s.carriers} carriers
                          </span>
                          <small>
                            {s.availableCarriers} available to breed
                            {s.change !== null
                              ? ` · ${s.change >= 0 ? "+" : ""}${(s.change * 100).toFixed(1)} pp since last census`
                              : ""}
                          </small>
                        </div>
                      ))}
                      <div className="tracked-genotypes">
                        {[
                          g + g,
                          g + g.toLowerCase(),
                          g.toLowerCase().repeat(2),
                        ].map((genotype) => (
                          <span key={genotype}>
                            {genotype}:{" "}
                            <b>
                              {
                                run.population.filter(
                                  (m) => m.genome[g] === genotype,
                                ).length
                              }
                            </b>
                          </span>
                        ))}
                      </div>
                    </>
                  ) : (
                    <p>No living mice; allele frequencies are undefined.</p>
                  )}
                </article>
              );
            })}
        </div>
        {!tracked.some((g) => GENES.slice(0, run.config.loci).includes(g)) && (
          <p className="small muted">
            Select a trait above to track both of its alleles and genotype
            counts.
          </p>
        )}
        <p className="tracker-footnote">
          Frequencies count allele copies, not expressed traits. Warnings flag
          absent alleles, alleles at 15% or less, two or fewer carriers, or a
          drop of at least 15 percentage points to 30% or less. Checks use the
          entire living population, even when the cards are filtered.
        </p>
      </details>
    </section>
  );
}

export function ConditionCards({
  weather,
  event,
  range,
  config,
}: {
  weather: Weather;
  event: Weather | null;
  range: [number, number];
  config: Config;
}) {
  return (
    <div className="season-conditions">
      {[weather, ...(event ? [event] : [])].map((condition, i) => (
        <section
          className={`weather-card weather-${condition.id} mood-${condition.mood ?? (condition.survivalShift < 0 ? "harsh" : condition.survivalShift > 0 ? "bright" : "calm")}`}
          key={i}
        >
          <div className="weather-heading">
            <span className="weather-icon">
              <Icon name={condition.icon} size={24} />
            </span>
            <div>
              <span className="eyebrow">
                {event
                  ? i === 0
                    ? "WEATHER"
                    : "ENVIRONMENT EVENT"
                  : "CURRENT CONDITIONS"}
              </span>
              <h3>{condition.title}</h3>
            </div>
          </div>
          <p>{condition.description}</p>
          <div className="weather-effect">{condition.favors}</div>
        </section>
      ))}
      <div className="conditions-total">
        <strong>
          {range[0] === range[1] ? range[0] : `${range[0]}–${range[1]}`}
        </strong>{" "}
        offspring per pair
      </div>
      {config.mutationRate > 0 && (
        <div className="mutation-rate-note">
          <strong>
            Newborn mutation: <Percent value={config.mutationRate} /> per allele
            copy
          </strong>
          <p>
            After inheritance, before survival. Adults do not mutate. This is a
            teaching rate.
          </p>
        </div>
      )}
    </div>
  );
}

export function GrowthLesson({
  config,
  openSource,
}: {
  config: Config;
  openSource: (url: string) => void;
}) {
  const initial = Math.min(
    config.startingPopulation,
    Math.max(1, Math.round(config.capacity * 0.05)),
  );
  const points = [initial];
  for (let i = 0; i < 10; i++) {
    const n = points.at(-1)!;
    points.push(
      n *
        (1 + config.offspringPerPair / 2) *
        crowdingProbability({ ...config, densityEnabled: true }, n),
    );
  }
  const left = 38,
    right = 730,
    top = 20,
    bottom = 165;
  const maximum = Math.max(config.capacity, ...points) * 1.15;
  const x = (i: number) => left + (i / 10) * (right - left);
  const y = (n: number) => bottom - (n / maximum) * (bottom - top);
  return (
    <div className="growth-lesson">
      <div>
        <h3>Read the S curve</h3>
        <p>
          <strong>Early growth:</strong> births outpace deaths when there are
          few competitors. <strong>Later growth:</strong> limited food and space
          reduce survival, so net growth slows. The population approaches
          habitat support K under stable conditions.
        </p>
        <p className="small muted">
          This illustration starts with {initial} mice and assumes every adult
          breeds, fixed litters, and no weather or aging losses. Your expedition
          can fluctuate, overshoot K, or settle below it. It is an expected
          trend, not a prediction of your next litter.
        </p>
        <button
          className="concept-source"
          onClick={() =>
            openSource(
              "https://openstax.org/books/biology-2e/pages/45-3-environmental-limits-to-population-growth",
            )
          }
        >
          OpenStax 45.3 · Population growth
          <Icon name="arrow" size={13} />
        </button>
      </div>
      <svg
        className="growth-curve"
        viewBox="0 0 770 200"
        role="img"
        aria-label={`Illustrative expected population growth from ${initial} mice toward habitat support ${config.capacity} under ideal conditions`}
      >
        <line x1={left} x2={right} y1={bottom} y2={bottom} stroke="#cbd8c1" />
        <line x1={left} x2={left} y1={top} y2={bottom} stroke="#cbd8c1" />
        <line
          x1={left}
          x2={right}
          y1={y(config.capacity)}
          y2={y(config.capacity)}
          stroke="#b68745"
          strokeDasharray="5 4"
        />
        <text x={right} y={y(config.capacity) - 8} textAnchor="end">
          K = {config.capacity}
        </text>
        <polyline
          points={points.map((n, i) => `${x(i)},${y(n)}`).join(" ")}
          fill="none"
          stroke="#487c5a"
          strokeWidth="3"
        />
        {points.map((n, i) => (
          <circle key={i} cx={x(i)} cy={y(n)} r="3" fill="#487c5a">
            <title>
              Ideal season {i}: {n.toFixed(1)} mice in expectation
            </title>
          </circle>
        ))}
        <text x={left} y={bottom + 22}>
          Start
        </text>
        <text x={right} y={bottom + 22} textAnchor="end">
          Seasons →
        </text>
        <text x={left + 10} y={top}>
          Population
        </text>
      </svg>
    </div>
  );
}
