import { survivalProbability } from "./engine.ts";
import type { Config, Genome, Weather } from "./engine.ts";

// Hold every other locus constant to isolate an environmental effect on fur.
// These are expected counts, not a sampled litter or E[frequency] for a small
// random population. A shared crowding factor would cancel in this ratio.
export function selectionExample(config: Config, condition: Weather) {
  const amber: Genome = { A: "AA", B: "Bb", C: "Cc", D: "Dd", E: "Ee" };
  const silver: Genome = { ...amber, A: "aa" };
  const demoConfig = { ...config, environmentEnabled: true };
  const amberChance = survivalProbability(amber, demoConfig, condition);
  const silverChance = survivalProbability(silver, demoConfig, condition);
  const amberSurvivors = 10 * amberChance;
  const silverSurvivors = 10 * silverChance;
  const total = amberSurvivors + silverSurvivors;
  return {
    amber,
    silver,
    amberChance,
    silverChance,
    amberSurvivors,
    silverSurvivors,
    lowerFrequency: total > 0 ? silverSurvivors / total : null,
  };
}
