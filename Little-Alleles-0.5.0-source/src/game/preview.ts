import { GENES, crossDistribution, matchesTarget } from "./engine.ts";
import type { Config, Genome } from "./engine.ts";

export interface PossibleOffspring {
  genome: Genome;
  probability: number;
  target: boolean;
}

// Enumerate at most 3^5 exact genotypes; sum omitted outcomes in the UI rather
// than presenting a few pictures as the whole distribution.
export function offspringPreview(
  first: Genome,
  second: Genome,
  config: Config,
) {
  let outcomes: PossibleOffspring[] = [
    { genome: { ...first }, probability: 1, target: false },
  ];
  for (const gene of GENES.slice(0, config.loci)) {
    const distribution = crossDistribution(
      first[gene],
      second[gene],
      config.mutationRate,
    );
    outcomes = outcomes.flatMap((outcome) =>
      Object.entries(distribution).map(([genotype, chance]) => ({
        genome: { ...outcome.genome, [gene]: genotype },
        probability: outcome.probability * chance,
        target: false,
      })),
    );
  }
  return outcomes
    .map((outcome) => ({
      ...outcome,
      target: matchesTarget(outcome.genome, config),
    }))
    .sort(
      (a, b) =>
        b.probability - a.probability ||
        GENES.map((g) => a.genome[g])
          .join("")
          .localeCompare(GENES.map((g) => b.genome[g]).join("")),
    );
}

export function previewSummary(first: Genome, second: Genome, config: Config) {
  const all = offspringPreview(first, second, config);
  const shown = all.slice(0, 3);
  const target = all.find((outcome) => outcome.target);
  // Include a reachable target even when it is less common than other outcomes.
  if (target && !shown.includes(target)) shown[2] = target;
  return {
    shown,
    other: Math.max(0, 1 - shown.reduce((sum, o) => sum + o.probability, 0)),
    count: all.length,
  };
}
