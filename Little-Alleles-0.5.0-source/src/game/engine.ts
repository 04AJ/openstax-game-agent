export const GENES = ["A", "B", "C", "D", "E"] as const;
export type Gene = (typeof GENES)[number];
export type Genome = Record<Gene, string>;
export type TargetRule =
  "any" | "dominant" | "homoDominant" | "heterozygous" | "recessive";
export type Target = Record<Gene, TargetRule>;
export type LevelId =
  "basics" | "combinations" | "wild" | "mutation" | "ecosystem";
export interface Config {
  level: LevelId;
  tutorialEnabled: boolean;
  loci: number;
  target: Target;
  seed: string;
  startingPopulation: number;
  offspringPerPair: number;
  birthVariation: number;
  maxRounds: number;
  capacity: number;
  densityEnabled: boolean;
  breederLimit: number;
  environmentEnabled: boolean;
  dualEventsEnabled: boolean;
  conditionPool: "classic" | "expanded";
  mutationRate: number;
  baseSurvival: number;
  selectionStrength: number;
  ageSurvivalDecay: number;
  ageAvailabilityDecay: number;
}
export interface Mouse {
  id: string;
  name: string;
  genome: Genome;
  age: number;
  birthRound: number;
  parents: [string, string] | null;
  available: boolean;
  mutations: Mutation[];
}
export interface Mutation {
  gene: Gene;
  from: string;
  to: string;
  changedCopies: number;
}
export interface Pair {
  first: string;
  second: string;
}
export interface Weather {
  id: string;
  title: string;
  icon: string;
  description: string;
  offspringBonus: number;
  survivalShift: number;
  favors: string;
  kind?: "weather" | "habitat";
  mood?: "bright" | "calm" | "harsh";
  weight?: number;
  advantages?: { gene: Gene; rule: "dominant" | "recessive"; bonus: number }[];
}
export interface Outcome {
  mouse: Mouse;
  survived: boolean;
  reason: "environment" | "aging" | "crowding" | "capacity" | null;
  environmentalChance: number;
  agingChance: number;
  crowdingChance: number;
}
export interface HistoryPoint {
  round: number;
  size: number;
  frequencies: Record<Gene, number> | null;
  newbornFrequencies: Record<Gene, number> | null;
  survivingNewbornFrequencies: Record<Gene, number> | null;
}
export interface RoundReport {
  round: number;
  survivalModel: "density" | "legacy-capacity";
  weather: Weather;
  environmentalEvent: Weather | null;
  pairs: Pair[];
  offspring: Outcome[];
  adults: Outcome[];
  survivorCount: number;
  startingSize: number;
  crowdingChance: number;
  winningMouse: Mouse | null;
}
export interface Run {
  version: 5;
  config: Config;
  round: number;
  population: Mouse[];
  nextId: number;
  phase: "planning" | "results" | "won" | "lost";
  lostReason: string | null;
  reports: RoundReport[];
  history: HistoryPoint[];
}

export const TRAITS: Record<
  Gene,
  {
    name: string;
    shortName: string;
    description: string;
    dominant: string;
    recessive: string;
  }
> = {
  A: {
    name: "Fur color",
    shortName: "Fur",
    description:
      "Controls the mouse's fur pigment. AA and Aa express amber fur; aa expresses silver fur.",
    dominant: "Amber fur",
    recessive: "Silver fur",
  },
  B: {
    name: "Ear shape",
    shortName: "Ears",
    description:
      "Controls ear shape. BB and Bb express round ears; bb expresses pointed ears.",
    dominant: "Round ears",
    recessive: "Pointed ears",
  },
  C: {
    name: "Tail shape",
    shortName: "Tail",
    description:
      "Controls tail shape. CC and Cc express a curled tail; cc expresses a straight tail.",
    dominant: "Curled tail",
    recessive: "Straight tail",
  },
  D: {
    name: "Coat pattern",
    shortName: "Coat",
    description:
      "Controls coat markings. DD and Dd express a spotted coat; dd expresses a plain coat.",
    dominant: "Spotted coat",
    recessive: "Plain coat",
  },
  E: {
    name: "Paw color",
    shortName: "Paws",
    description:
      "Controls paw pigment. EE and Ee express dark paws; ee expresses pink paws.",
    dominant: "Dark paws",
    recessive: "Pink paws",
  },
};

export const LEVELS = [
  {
    id: "basics" as const,
    number: "01",
    title: "First crosses",
    subtitle: "One gene. A new beginning.",
    objective: "Breed one surviving silver-furred mouse.",
    lesson: "Apply segregation: each parent contributes one allele.",
    conceptTitle: "Segregation & dominance",
    concepts: [
      {
        title: "Genotype → phenotype",
        text: "A genotype is an allele pair, such as Aa. Its expressed trait is the phenotype: here, Aa has amber fur because A is dominant. Dominant does not mean more common or better for survival.",
      },
      {
        title: "Alleles separate",
        text: "Each Aa parent passes on A or a with equal probability. An Aa × Aa cross has a 25% chance of aa per offspring; a small litter may differ from that prediction.",
      },
    ],
    thinkingPrompt:
      "Which cross gives the best chance of silver fur? Explain your choice using the alleles each parent can pass on.",
    source: "OpenStax 12.2 · Characteristics and Traits",
    sourceUrl:
      "https://openstax.org/books/biology-2e/pages/12-2-characteristics-and-traits",
  },
  {
    id: "combinations" as const,
    number: "02",
    title: "Better together",
    subtitle: "Three traits. Limited resources.",
    objective: "Breed an amber mouse with round ears and a straight tail.",
    lesson:
      "Plan crosses across independent genes and preserve useful alleles.",
    conceptTitle: "Independent assortment & S-shaped growth",
    concepts: [
      {
        title: "Combine probabilities",
        text: "These fictional genes assort independently. Multiply the per-gene chances: AaBbCc × AaBbCc gives A_ B_ cc with probability 3/4 × 3/4 × 1/4 = 9/64 per offspring.",
      },
      {
        title: "Plan an intermediate cross",
        text: "In this level's default preset, the starting mice cannot produce the target in one cross. AABBCC × aabbcc makes AaBbCc carriers for a later generation. Parents can also return, but aging lowers their future survival and breeding availability.",
      },
      {
        title: "Why the S curve bends",
        text: "A small population can grow quickly when resources are plentiful. As it grows, competition lowers survival, so net growth slows toward habitat support K. Under stable conditions this gives a sigmoid (S-shaped) trend. K is a resource reference, not a hard population limit.",
      },
    ],
    thinkingPrompt:
      "A pair has 0% chance of the target now. Could its offspring be useful next season? Identify the alleles you need to preserve.",
    source: "Builds on 12.2 · Independent assortment (12.3); growth (45.3)",
    sourceUrl:
      "https://openstax.org/books/biology-2e/pages/12-3-laws-of-inheritance",
  },
  {
    id: "wild" as const,
    number: "03",
    title: "Into the wild",
    subtitle: "Five genes. A changing meadow.",
    objective:
      "Reach the target while weather, competition, and aging affect the population.",
    lesson: "Evaluate breeding plans under environmental selection and chance.",
    conceptTitle: "Selection, chance & population regulation",
    concepts: [
      {
        title: "Selection acts on inherited traits",
        text: "A mouse inherits its genotype before it encounters the season's pressures. In our heat-wave example, silver aa mice have a higher survival chance than amber AA or Aa mice. Heat does not turn A into a or change an Aa parent's 50:50 allele transmission. If survivors reproduce, their alleles can become more common across generations.",
      },
      {
        title: "An advantage is not a guarantee",
        text: "Survival is a separate chance for each mouse. A favored mouse can die, while a less-favored mouse survives. A food shortage affects all phenotypes equally, yet random losses can still change allele frequencies: genetic drift. Small populations are especially vulnerable to losing rare alleles. One season alone cannot establish that selection caused an observed change.",
      },
      {
        title: "Evaluate a cross in its environment",
        text: "A high target-at-birth probability may come with low survival. Compare the offspring's traits with the condition, then consider aging and crowding. Crowding affects all traits equally and grows with population size. Preserve useful carriers as alternatives: a recessive target can conflict with the phenotype favored this season. Your choice of parents is artificial selection; trait-dependent environmental survival models part of natural selection.",
      },
    ],
    thinkingPrompt:
      "Is an allele-frequency change consistent with a weather advantage, or could chance explain it? Compare newborns with surviving newborns in the journal.",
    source: "Extends 12.2 · Selection (19.1) and population growth (45.3)",
    sourceUrl:
      "https://openstax.org/books/biology-2e/pages/45-3-environmental-limits-to-population-growth",
  },
  {
    id: "mutation" as const,
    number: "04",
    title: "New variations",
    subtitle: "Rare changes. New possibilities.",
    objective: "Plan crosses while new alleles can appear in newborns.",
    lesson:
      "Distinguish inherited alleles from new mutation and track their descendants.",
    conceptTitle: "Mutation introduces variation",
    concepts: [
      {
        title: "Inheritance, then a rare change",
        text: "Newborns inherit alleles as before. By default, each active allele copy then has a 1% chance of switching between its two forms (for example, C → c). Parents do not mutate. The current rate is shown with the conditions. This configurable rate is chosen for a short teaching game, not a real mouse mutation estimate.",
      },
      {
        title: "Chance creates; selection filters",
        text: "Mutation is random with respect to the target and the organism's needs. It can help, harm, or leave the expressed phenotype unchanged. A lost allele can reappear through mutation, but this is never a guaranteed rescue. Marked newborns let you follow the change into later generations.",
      },
    ],
    thinkingPrompt:
      "Did a useful allele come from a parent or appear through mutation? How would you preserve it in the next generation?",
    source: "Extends 12.2 · Genetic variation and mutation (19.2)",
    sourceUrl:
      "https://openstax.org/books/biology-2e/pages/19-2-population-genetics",
  },
  {
    id: "ecosystem" as const,
    number: "05",
    title: "A changing world",
    subtitle: "Weather + environment, together.",
    objective: "Evaluate a breeding plan against two simultaneous pressures.",
    lesson:
      "Compare tradeoffs across weather, habitat events, mutation and crowding.",
    conceptTitle: "Multiple pressures & adaptive tradeoffs",
    concepts: [
      {
        title: "Two conditions each season",
        text: "One weather condition and one environmental event are drawn independently and revealed before breeding. A cold snap may arrive with abundant food or a predator visit. Both affect the same season; future conditions remain uncertain.",
      },
      {
        title: "Evaluate the whole organism",
        text: "A phenotype that helps under one condition may conflict with another condition or with your target. Compare the combined survival chance and offspring count, preserve rare alleles, and revise your next cross using the evidence. Crowding and mutation still apply.",
      },
    ],
    thinkingPrompt:
      "Which parent pair best balances target probability, survival under both conditions, and useful alleles for an uncertain next season?",
    source: "Extends 12.2 · Adaptive evolution (19.3)",
    sourceUrl:
      "https://openstax.org/books/biology-2e/pages/19-3-adaptive-evolution",
  },
];

const BASE_TARGET: Target = {
  A: "dominant",
  B: "dominant",
  C: "recessive",
  D: "recessive",
  E: "recessive",
};
export function preset(level: LevelId, seed = "meadow-42"): Config {
  const outdoor = !["basics", "combinations"].includes(level);
  return {
    level,
    tutorialEnabled: level === "basics",
    seed,
    loci: level === "basics" ? 1 : level === "combinations" ? 3 : 5,
    target:
      level === "basics"
        ? { ...BASE_TARGET, A: "recessive" }
        : { ...BASE_TARGET },
    startingPopulation: level === "basics" ? 2 : 8,
    offspringPerPair: level === "basics" ? 2 : 3,
    birthVariation: outdoor ? 1 : 0,
    maxRounds: level === "basics" ? 2 : 8,
    capacity: 40,
    densityEnabled: level !== "basics",
    breederLimit: level === "basics" ? 2 : 8,
    environmentEnabled: outdoor,
    dualEventsEnabled: level === "ecosystem",
    conditionPool: "expanded",
    mutationRate: ["mutation", "ecosystem"].includes(level) ? 0.01 : 0,
    baseSurvival: outdoor ? 0.84 : 1,
    selectionStrength: 1,
    ageSurvivalDecay: level === "basics" ? 0 : 0.12,
    ageAvailabilityDecay: level === "basics" ? 0 : 0.18,
  };
}

export function random(seed: string): () => number {
  let hash = 2166136261;
  for (const char of seed) {
    hash ^= char.charCodeAt(0);
    hash = Math.imul(hash, 16777619);
  }
  return () => {
    hash += 0x6d2b79f5;
    let value = hash;
    value = Math.imul(value ^ (value >>> 15), value | 1);
    value ^= value + Math.imul(value ^ (value >>> 7), value | 61);
    return ((value ^ (value >>> 14)) >>> 0) / 4294967296;
  };
}
const clamp = (n: number) => Math.max(0, Math.min(1, n));
export function canonical(alleles: string): string {
  return [...alleles].sort().join("");
}
export function dominant(genome: Genome, gene: Gene): boolean {
  return genome[gene].includes(gene);
}
export function ruleLabel(gene: Gene, rule: TargetRule): string {
  const low = gene.toLowerCase();
  return rule === "any"
    ? "Any"
    : rule === "dominant"
      ? `${gene}_`
      : rule === "homoDominant"
        ? gene + gene
        : rule === "heterozygous"
          ? gene + low
          : low + low;
}
export function genotypeMatches(
  gene: Gene,
  genotype: string,
  rule: TargetRule,
): boolean {
  return (
    rule === "any" ||
    (rule === "dominant"
      ? genotype.includes(gene)
      : genotype === ruleLabel(gene, rule))
  );
}
export function matchesTarget(genome: Genome, config: Config): boolean {
  return GENES.slice(0, config.loci).every((g) =>
    genotypeMatches(g, genome[g], config.target[g]),
  );
}
export function crossDistribution(
  first: string,
  second: string,
  mutationRate = 0,
): Record<string, number> {
  const probabilities: Record<string, number> = {};
  for (const a of first)
    for (const b of second) {
      for (const [mutatedA, chanceA] of [
        [a, 1 - mutationRate],
        [flipAllele(a), mutationRate],
      ] as const)
        for (const [mutatedB, chanceB] of [
          [b, 1 - mutationRate],
          [flipAllele(b), mutationRate],
        ] as const) {
          const chance = 0.25 * chanceA * chanceB;
          if (!chance) continue;
          const child = canonical(mutatedA + mutatedB);
          probabilities[child] = (probabilities[child] ?? 0) + chance;
        }
    }
  return probabilities;
}
export function targetProbability(
  first: Genome,
  second: Genome,
  config: Config,
): number {
  return GENES.slice(0, config.loci).reduce((product, gene) => {
    const chance = Object.entries(
      crossDistribution(first[gene], second[gene], config.mutationRate),
    )
      .filter(([genotype]) =>
        genotypeMatches(gene, genotype, config.target[gene]),
      )
      .reduce((sum, [, probability]) => sum + probability, 0);
    return product * chance;
  }, 1);
}
export function breed(
  first: Genome,
  second: Genome,
  rng: () => number,
): Genome {
  return Object.fromEntries(
    GENES.map((g) => [
      g,
      canonical(first[g][rng() < 0.5 ? 0 : 1] + second[g][rng() < 0.5 ? 0 : 1]),
    ]),
  ) as Genome;
}
function flipAllele(allele: string): string {
  return allele === allele.toUpperCase()
    ? allele.toLowerCase()
    : allele.toUpperCase();
}
export function mutateGenome(
  genome: Genome,
  loci: number,
  rate: number,
  rng: () => number,
): { genome: Genome; mutations: Mutation[] } {
  const changed = { ...genome };
  const mutations: Mutation[] = [];
  if (rate === 0) return { genome: changed, mutations };
  for (const gene of GENES.slice(0, loci)) {
    let changedCopies = 0;
    changed[gene] = canonical(
      [...genome[gene]]
        .map((allele) => {
          if (rng() >= rate) return allele;
          changedCopies++;
          return flipAllele(allele);
        })
        .join(""),
    );
    if (changedCopies)
      mutations.push({
        gene,
        from: genome[gene],
        to: changed[gene],
        changedCopies,
      });
  }
  return { genome: changed, mutations };
}
export function ageFactor(rate: number, age: number): number {
  // age 1 is the first breeding season; t is seasons elapsed since maturity.
  return Math.exp(-rate * Math.max(0, age - 1));
}

export function crowdingProbability(
  config: Config,
  populationSize: number,
): number {
  if (!config.densityEnabled) return 1;
  // Beverton–Holt (discrete logistic) regulation. With full breeding, no other
  // mortality and fixed litters, R = 1 + offspringPerPair/2 and
  // E[N_next] = R*N / (1 + (R - 1)*N/K). K is never a truncation limit.
  // Weather, aging and limited breeding can move the realized equilibrium.
  const recruitment = config.offspringPerPair / 2;
  return (
    1 / (1 + (recruitment * Math.max(0, populationSize)) / config.capacity)
  );
}

const NURSERY: Weather = {
  id: "nursery",
  title: "Sheltered nursery",
  icon: "leaf",
  mood: "calm",
  description:
    "A warm nest and steady food supply give your mice a gentle start.",
  offspringBonus: 0,
  survivalShift: 0,
  favors: "No phenotype has an environmental advantage.",
};
export const WEATHERS: Weather[] = [
  {
    id: "mild",
    title: "Mild skies",
    icon: "sun",
    kind: "weather",
    mood: "calm",
    description:
      "Soft sunshine warms the paths between the grasses. Foraging is unhurried, and the meadow settles into a quiet rhythm.",
    offspringBonus: 0,
    survivalShift: 0,
    favors: "",
  },
  {
    id: "bloom",
    title: "Summer bloom",
    icon: "leaf",
    kind: "habitat",
    mood: "bright",
    description:
      "The meadow is bursting with flowers! Seeds spill along the trails, the mice return with full cheeks, and well-fed parents can raise larger litters.",
    offspringBonus: 2,
    survivalShift: 0.02,
    favors: "",
  },
  {
    id: "heat",
    weight: 3,
    title: "Heat wave",
    icon: "sun",
    kind: "weather",
    mood: "harsh",
    description:
      "The sun beats down on the meadow. Shaded patches shrink, and every trip away from the nest becomes more demanding.",
    offspringBonus: 0,
    survivalShift: -0.36,
    favors: "",
    advantages: [{ gene: "A", rule: "recessive", bonus: 0.28 }],
  },
  {
    id: "cold",
    weight: 3,
    title: "Cold snap",
    icon: "snow",
    kind: "weather",
    mood: "harsh",
    description:
      "Frost stiffens the grass overnight. Keeping warm takes precious energy, and the nests grow quieter as food runs stretch longer.",
    offspringBonus: -1,
    survivalShift: -0.36,
    favors: "",
    advantages: [
      { gene: "A", rule: "dominant", bonus: 0.2 },
      { gene: "B", rule: "dominant", bonus: 0.1 },
    ],
  },
  {
    id: "competition",
    weight: 2,
    title: "Poor seed harvest",
    icon: "leaf",
    kind: "habitat",
    mood: "harsh",
    description:
      "The seed heads are thin this season. Mice search the same bare patches again, finding less to bring home to their young.",
    offspringBonus: -1,
    survivalShift: -0.24,
    favors: "",
  },
  {
    id: "rain",
    weight: 3,
    title: "Heavy rain",
    icon: "rain",
    kind: "weather",
    mood: "harsh",
    description:
      "Rain drums on the leaves and pools across familiar trails. Wet fur and difficult crossings make a routine forage much harder.",
    offspringBonus: 0,
    survivalShift: -0.26,
    favors: "",
    advantages: [{ gene: "C", rule: "dominant", bonus: 0.2 }],
  },
  {
    id: "thaw",
    title: "Spring thaw",
    icon: "sun",
    kind: "weather",
    mood: "bright",
    description:
      "The last ice melts from the meadow edges. Fresh shoots appear, warm nesting spots open up, and the mice have a little more energy for growing families.",
    offspringBonus: 1,
    survivalShift: 0.03,
    favors: "",
  },
  {
    id: "wind",
    title: "Gusty winds",
    icon: "wind",
    kind: "weather",
    mood: "harsh",
    description:
      "Sharp gusts flatten the grass and buffet the exposed paths. Reaching a feeding patch takes more effort than usual.",
    offspringBonus: 0,
    survivalShift: -0.24,
    favors: "",
    advantages: [{ gene: "B", rule: "recessive", bonus: 0.18 }],
  },
  {
    id: "fog",
    title: "Meadow fog",
    icon: "fog",
    kind: "weather",
    mood: "calm",
    description:
      "A pale mist wraps the meadow in silence. Familiar landmarks fade, and foraging trips become slower for every mouse.",
    offspringBonus: 0,
    survivalShift: -0.12,
    favors: "",
  },
  {
    id: "drought",
    title: "Dry spell",
    icon: "sun",
    kind: "weather",
    mood: "harsh",
    description:
      "The soil cracks and the grasses stop growing. Water and seeds are harder to find, leaving less energy for survival and raising young.",
    offspringBonus: -1,
    survivalShift: -0.22,
    favors: "",
  },
];
export const ENVIRONMENT_EVENTS: Weather[] = [
  {
    id: "bounty",
    title: "Seed abundance",
    icon: "leaf",
    kind: "habitat",
    mood: "bright",
    description:
      "A generous seed crop has arrived! Little stores fill up around the meadow, and the well-fed colony can support more young.",
    offspringBonus: 2,
    survivalShift: 0.04,
    favors: "",
  },
  {
    id: "shortage",
    title: "Food shortage",
    icon: "leaf",
    kind: "habitat",
    mood: "harsh",
    description:
      "The usual feeding patches are nearly empty. Each mouthful takes longer to find, and there is less to share when the mice return home.",
    offspringBonus: -1,
    survivalShift: -0.1,
    favors: "",
  },
  {
    id: "predators",
    title: "Predator visit",
    icon: "mouse",
    kind: "habitat",
    mood: "harsh",
    description:
      "An unfamiliar shadow moves above the grass. The mice must cross feeding grounds carefully; a moment in the open can be costly.",
    offspringBonus: 0,
    survivalShift: -0.12,
    favors: "",
    advantages: [{ gene: "D", rule: "dominant", bonus: 0.08 }],
  },
  {
    id: "brush",
    title: "Dense undergrowth",
    icon: "leaf",
    kind: "habitat",
    mood: "harsh",
    description:
      "Thick brush closes over the old trails. Mice take awkward detours through a patchwork of light and shadow to reach their food.",
    offspringBonus: 0,
    survivalShift: -0.05,
    favors: "",
    advantages: [{ gene: "D", rule: "recessive", bonus: 0.08 }],
  },
  {
    id: "shelter",
    title: "New shelter",
    icon: "home",
    kind: "habitat",
    mood: "bright",
    description:
      "A fallen log reveals a snug, dry hollow. There is room for more nests, and the mice settle into their sheltered new corner of the meadow.",
    offspringBonus: 1,
    survivalShift: 0.06,
    favors: "",
  },
  {
    id: "tangle",
    title: "Tangled grasses",
    icon: "leaf",
    kind: "habitat",
    mood: "harsh",
    description:
      "Long grass knots across the feeding trails. Getting through the tangle costs time and energy, and some mice struggle to reach the best patches.",
    offspringBonus: 0,
    survivalShift: -0.12,
    favors: "",
    advantages: [{ gene: "C", rule: "recessive", bonus: 0.12 }],
  },
  {
    id: "darksoil",
    title: "Dark-soil clearing",
    icon: "leaf",
    kind: "habitat",
    mood: "harsh",
    description:
      "The grass has worn away around a rich feeding patch. Crossing the exposed, dark ground brings extra risk while the mice forage.",
    offspringBonus: 0,
    survivalShift: -0.1,
    favors: "",
    advantages: [{ gene: "E", rule: "dominant", bonus: 0.12 }],
  },
  {
    id: "nestdamage",
    title: "Damaged nests",
    icon: "home",
    kind: "habitat",
    mood: "harsh",
    description:
      "Several nest entrances have collapsed. Time spent finding cover and rebuilding leaves less energy to search for food and raise young.",
    offspringBonus: -1,
    survivalShift: -0.08,
    favors: "",
  },
];

export function conditionPools(config: Config): {
  weather: Weather[];
  habitat: Weather[];
} {
  const expanded = config.conditionPool === "expanded";
  const weather = expanded ? WEATHERS : WEATHERS.slice(0, 6);
  const habitat = expanded
    ? ENVIRONMENT_EVENTS
    : ENVIRONMENT_EVENTS.slice(0, 4);
  return {
    // Earlier outdoor levels draw one condition from a mixed season pool.
    // Level 5 separates weather from habitat and draws one of each.
    weather: config.dualEventsEnabled
      ? weather.filter((w) => w.kind === "weather")
      : [...weather, ...(expanded ? habitat : [])],
    habitat,
  };
}

export function describeCondition(condition: Weather, config: Config): Weather {
  const points = Math.round(condition.survivalShift * 100);
  const effects = [
    points === 0
      ? "No shared change to condition survival."
      : `${points > 0 ? "+" : "−"}${Math.abs(points)} percentage points to condition survival for all mice.`,
  ];
  const active = (condition.advantages ?? []).filter(
    (a) => GENES.indexOf(a.gene) < config.loci && config.selectionStrength > 0,
  );
  effects.push(
    ...active.map(
      (a) =>
        `${a.rule === "dominant" ? TRAITS[a.gene].dominant : TRAITS[a.gene].recessive} (${ruleLabel(a.gene, a.rule)}): +${Math.round(a.bonus * config.selectionStrength * 100)} percentage points.`,
    ),
  );
  if (!active.length) effects.push("No active trait advantage.");
  if (condition.offspringBonus)
    effects.push(
      `${condition.offspringBonus > 0 ? "+" : "−"}${Math.abs(condition.offspringBonus)} offspring per pair.`,
    );
  return { ...condition, favors: effects.join(" ") };
}

function pickCondition(config: Config, pool: Weather[], seed: string): Weather {
  // Preserve the original uniform index mapping for existing expeditions.
  // Expanded pools keep severe seasons frequent enough that added mild habitat
  // events do not erase the planning challenge.
  const drawPool =
    config.conditionPool === "expanded"
      ? pool.flatMap((condition) =>
          Array.from({ length: condition.weight ?? 1 }, () => condition),
        )
      : pool;
  return describeCondition(
    drawPool[Math.floor(random(seed)() * drawPool.length)],
    config,
  );
}

export function environmentalEventFor(
  config: Config,
  round: number,
): Weather | null {
  if (!config.environmentEnabled || !config.dualEventsEnabled) return null;
  const pool = conditionPools(config).habitat;
  return pickCondition(config, pool, `${config.seed}:habitat-event:${round}`);
}
export function weatherFor(config: Config, round: number): Weather {
  if (!config.environmentEnabled) return NURSERY;
  const pool = conditionPools(config).weather;
  return pickCondition(config, pool, `${config.seed}:weather:${round}`);
}
export function survivalProbability(
  genome: Genome,
  config: Config,
  weather: Weather,
  environmentalEvent: Weather | null = null,
): number {
  const bonus = config.environmentEnabled
    ? [weather, ...(environmentalEvent ? [environmentalEvent] : [])]
        .flatMap((condition) => condition.advantages ?? [])
        .filter(
          (a) =>
            GENES.indexOf(a.gene) < config.loci &&
            genotypeMatches(a.gene, genome[a.gene], a.rule),
        )
        .reduce((sum, a) => sum + a.bonus, 0)
    : 0;
  return clamp(
    config.baseSurvival +
      weather.survivalShift +
      (environmentalEvent?.survivalShift ?? 0) +
      bonus * config.selectionStrength,
  );
}
export function offspringRange(
  config: Config,
  weather: Weather,
  environmentalEvent: Weather | null = null,
  round = 1,
): [number, number] {
  if (config.tutorialEnabled) return round === 1 ? [2, 2] : [4, 4];
  const base = Math.max(
    1,
    config.offspringPerPair +
      weather.offspringBonus +
      (environmentalEvent?.offspringBonus ?? 0),
  );
  return [
    Math.max(1, base - config.birthVariation),
    base + config.birthVariation,
  ];
}
export function frequencies(population: Mouse[]): Record<Gene, number> {
  return Object.fromEntries(
    GENES.map((g) => [
      g,
      population.length === 0
        ? 0
        : population.reduce(
            (sum, m) => sum + [...m.genome[g]].filter((a) => a === g).length,
            0,
          ) /
          (2 * population.length),
    ]),
  ) as Record<Gene, number>;
}

export type GeneFilterRule = TargetRule | "lowerCarrier";
export function matchesGeneFilter(
  mouse: Mouse,
  gene: Gene | "all",
  rule: GeneFilterRule,
): boolean {
  return (
    gene === "all" ||
    (rule === "lowerCarrier"
      ? mouse.genome[gene].includes(gene.toLowerCase())
      : genotypeMatches(gene, mouse.genome[gene], rule))
  );
}
export interface AlleleStatus {
  gene: Gene;
  allele: string;
  copies: number;
  carriers: number;
  availableCarriers: number;
  frequency: number;
  change: number | null;
  status: "lost" | "rare" | "declining" | "present";
  neededForTarget: boolean;
}
export function alleleStatuses(run: Run): AlleleStatus[] {
  if (!run.population.length) return [];
  const previous = run.history.at(-2)?.frequencies;
  return GENES.slice(0, run.config.loci).flatMap((gene) =>
    [gene, gene.toLowerCase()].map((allele) => {
      const lower = allele !== gene;
      const carrying = run.population.filter((m) =>
        m.genome[gene].includes(allele),
      );
      const copies = carrying.reduce(
        (sum, m) =>
          sum + [...m.genome[gene]].filter((a) => a === allele).length,
        0,
      );
      const frequency = copies / (2 * run.population.length);
      const change = previous
        ? frequency - (lower ? 1 - previous[gene] : previous[gene])
        : null;
      const rule = run.config.target[gene];
      return {
        gene,
        allele,
        copies,
        carriers: carrying.length,
        availableCarriers: carrying.filter((m) => m.available).length,
        frequency,
        change,
        status:
          copies === 0
            ? "lost"
            : frequency <= 0.15 || carrying.length <= 2
              ? "rare"
              : change !== null && change <= -0.15 && frequency <= 0.3
                ? "declining"
                : "present",
        neededForTarget:
          rule === "heterozygous" ||
          (lower
            ? rule === "recessive"
            : ["dominant", "homoDominant"].includes(rule)),
      };
    }),
  );
}

export const NAMES = [
  "Poppy",
  "Milo",
  "Clover",
  "Pip",
  "Hazel",
  "Fern",
  "Maple",
  "Pebble",
  "Willow",
  "Bean",
  "Juniper",
  "Mochi",
  "Acorn",
  "Coco",
  "Olive",
  "Nettle",
  "Lumi",
  "Bramble",
  "Daisy",
  "Wren",
  "Basil",
  "Aster",
  "Sprout",
  "Sunny",
  "Biscuit",
  "Marigold",
  "Chai",
  "Tansy",
  "Tumble",
  "Sage",
  "Saffron",
  "Nori",
  "Toffee",
  "Fable",
  "Cricket",
  "Dewdrop",
  "Hickory",
  "Ivy",
  "Thistle",
  "Mallow",
  "Pudding",
  "Fennel",
  "Truffle",
  "Dandelion",
  "Cedar",
  "Sorrel",
  "Boba",
  "Fig",
  "Tulip",
  "Patch",
  "Cinnamon",
  "Meadow",
  "Chestnut",
  "Cloverleaf",
  "Clementine",
  "Lark",
  "Pumpkin",
  "Comet",
  "Dottie",
  "Oat",
  "Buttercup",
  "Nibbles",
  "Chicory",
  "Zinnia",
  "Twinkle",
  "Taffy",
  "Burr",
  "Pecan",
  "Moss",
  "Cress",
  "Frost",
  "Honey",
  "Blossom",
  "Walnut",
  "Nugget",
  "Ribbon",
  "Rosehip",
  "Petal",
  "Peanut",
  "Puddle",
  "Sparrow",
  "Kiki",
  "Cobalt",
  "Flax",
  "Sesame",
  "Plum",
  "Briar",
  "Waffle",
  "Pistachio",
  "Mango",
  "Silverleaf",
  "Cloverbell",
  "Bonbon",
  "Cosmo",
  "Sprig",
  "Lichen",
];
function makeMouse(
  index: number,
  genome: Genome,
  birthRound: number,
  parents: [string, string] | null,
  reservedNames?: Set<string>,
): Mouse {
  const baseName = NAMES[index % NAMES.length];
  let nameNumber = Math.floor(index / NAMES.length) + 1;
  let name = baseName + (nameNumber > 1 ? ` ${nameNumber}` : "");
  while (reservedNames?.has(name)) name = `${baseName} ${++nameNumber}`;
  reservedNames?.add(name);
  return {
    id: `mouse-${index}`,
    name,
    genome,
    age: parents ? 0 : 1,
    birthRound,
    parents,
    available: true,
    mutations: [],
  };
}
export function configErrors(config: Config): string[] {
  const errors: string[] = [];
  if (!LEVELS.some((level) => level.id === config.level))
    errors.push("Choose a valid level.");
  const ranges: [keyof Config, number, number, boolean][] = [
    ["loci", 1, 5, true],
    ["startingPopulation", 2, 20, true],
    ["offspringPerPair", 1, 8, true],
    ["birthVariation", 0, 2, true],
    ["maxRounds", 2, 12, true],
    ["capacity", 8, 80, true],
    ["breederLimit", 2, 20, true],
    ["baseSurvival", 0.1, 1, false],
    ["selectionStrength", 0, 2, false],
    ["ageSurvivalDecay", 0, 1, false],
    ["ageAvailabilityDecay", 0, 1, false],
    ["mutationRate", 0, 0.05, false],
  ];
  for (const [key, min, max, integer] of ranges) {
    const value = config[key];
    if (
      typeof value !== "number" ||
      !Number.isFinite(value) ||
      value < min ||
      value > max ||
      (integer && !Number.isInteger(value))
    )
      errors.push(`Invalid ${key}.`);
  }
  if (
    typeof config.seed !== "string" ||
    !config.seed.trim() ||
    config.seed.length > 80
  )
    errors.push("Enter a seed between 1 and 80 characters.");
  if (typeof config.environmentEnabled !== "boolean")
    errors.push("Invalid environment setting.");
  if (typeof config.densityEnabled !== "boolean")
    errors.push("Invalid density setting.");
  if (typeof config.dualEventsEnabled !== "boolean")
    errors.push("Invalid dual event setting.");
  if (!["classic", "expanded"].includes(config.conditionPool))
    errors.push("Invalid condition pool.");
  if (typeof config.tutorialEnabled !== "boolean")
    errors.push("Invalid tutorial setting.");
  if (config.tutorialEnabled) {
    const fixed = preset("basics", config.seed);
    const keys: (keyof Config)[] = [
      "level",
      "loci",
      "startingPopulation",
      "offspringPerPair",
      "birthVariation",
      "maxRounds",
      "breederLimit",
      "densityEnabled",
      "environmentEnabled",
      "dualEventsEnabled",
      "mutationRate",
      "baseSurvival",
      "ageSurvivalDecay",
      "ageAvailabilityDecay",
    ];
    if (
      keys.some((key) => config[key] !== fixed[key]) ||
      config.target?.A !== "recessive"
    )
      errors.push(
        "Use the level 1 defaults for the guided example, or turn it off to experiment.",
      );
  }
  const rules = [
    "any",
    "dominant",
    "homoDominant",
    "heterozygous",
    "recessive",
  ];
  if (!config.target || GENES.some((g) => !rules.includes(config.target[g])))
    errors.push("Invalid target.");
  else if (GENES.slice(0, config.loci).every((g) => config.target[g] === "any"))
    errors.push("The target needs at least one constrained gene.");
  return errors;
}
export function createRun(config: Config): Run {
  const errors = configErrors(config);
  if (errors.length) throw new Error(errors.join(" "));
  const rng = random(`${config.seed}:initial`);
  const population = Array.from(
    { length: config.startingPopulation },
    (_, i) => {
      let genome = Object.fromEntries(
        GENES.map((g) => [
          g,
          canonical(
            (rng() < 0.5 ? g : g.toLowerCase()) +
              (rng() < 0.5 ? g : g.toLowerCase()),
          ),
        ]),
      ) as Genome;
      // Two heterozygous founders retain both alleles at every locus.
      if (i < 2)
        genome = Object.fromEntries(
          GENES.map((g) => [g, g + g.toLowerCase()]),
        ) as Genome;
      if (config.level === "basics") genome.A = i % 3 === 0 ? "AA" : "Aa";
      if (config.tutorialEnabled) genome.A = i === 0 ? "AA" : "aa";
      if (
        config.level === "combinations" &&
        config.loci === 3 &&
        config.target.A === "dominant" &&
        config.target.B === "dominant" &&
        config.target.C === "recessive"
      ) {
        // c initially occurs only in aa bb mice. Introducing it into an A_ B_
        // background requires a useful intermediate before the target is possible.
        const founders = [
          ["AA", "BB", "CC"],
          ["aa", "bb", "cc"],
          ["AA", "bb", "CC"],
          ["aa", "BB", "CC"],
          ["Aa", "BB", "CC"],
          ["aa", "bb", "Cc"],
          ["AA", "Bb", "CC"],
          ["aa", "bb", "cc"],
        ];
        const [A, B, C] = founders[i % founders.length];
        genome = { ...genome, A, B, C };
      }
      return makeMouse(i, genome, 0, null);
    },
  );
  return {
    version: 5,
    config: structuredClone(config),
    round: 1,
    population,
    nextId: population.length,
    phase: "planning",
    lostReason: null,
    reports: [],
    history: [
      {
        round: 0,
        size: population.length,
        frequencies: frequencies(population),
        newbornFrequencies: null,
        survivingNewbornFrequencies: null,
      },
    ],
  };
}

// Prescribe the cross, not hidden availability rules. Parents remain alive and
// visible while the guided second season follows their two Aa offspring.
export function tutorialParents(run: Run): string[] {
  if (!run.config.tutorialEnabled) return [];
  return run.round === 1
    ? run.population.filter((m) => m.parents === null).map((m) => m.id)
    : (run.reports[0]?.offspring.map((o) => o.mouse.id) ?? []);
}

export function validatePairs(run: Run, pairs: Pair[]): string | null {
  if (run.phase !== "planning")
    return "Continue to the next season before breeding.";
  if (run.config.tutorialEnabled) {
    const expected = tutorialParents(run).sort().join(":");
    if (
      pairs.length !== 1 ||
      [pairs[0].first, pairs[0].second].sort().join(":") !== expected
    )
      return "Follow the highlighted pair for this worked example.";
  }
  if (pairs.length * 2 > run.config.breederLimit)
    return `Use at most ${Math.floor(run.config.breederLimit / 2)} pairs this season.`;
  const used = new Set<string>();
  for (const pair of pairs) {
    for (const id of [pair.first, pair.second]) {
      if (used.has(id)) return "Each mouse can join only one pair per season.";
      const mouse = run.population.find((m) => m.id === id);
      if (!mouse || !mouse.available)
        return "Only living, available mice can breed.";
      used.add(id);
    }
  }
  if (!pairs.length && run.population.filter((m) => m.available).length >= 2)
    return "Choose at least one pair.";
  return null;
}
function missingAllele(population: Mouse[], config: Config): string | null {
  for (const gene of GENES.slice(0, config.loci)) {
    const rule = config.target[gene];
    const needed =
      rule === "any"
        ? []
        : rule === "heterozygous"
          ? [gene, gene.toLowerCase()]
          : rule === "recessive"
            ? [gene.toLowerCase()]
            : [gene];
    for (const allele of needed)
      if (!population.some((m) => m.genome[gene].includes(allele)))
        return allele;
  }
  return null;
}
export function resolveRound(run: Run, pairs: Pair[]): Run {
  const error = validatePairs(run, pairs);
  if (error) throw new Error(error);
  const config = run.config;
  const weather = weatherFor(config, run.round);
  const environmentalEvent = environmentalEventFor(config, run.round);
  const crowdingChance = crowdingProbability(config, run.population.length);
  const orderedPairs = pairs
    .map((p) => [p.first, p.second].sort())
    .sort((a, b) => a.join(":").localeCompare(b.join(":")));
  let nextId = run.nextId;
  const newborns: Mouse[] = [];
  const reservedNames = new Set([
    ...run.population.map((m) => m.name),
    ...run.reports.flatMap((r) =>
      [...r.adults, ...r.offspring].map((o) => o.mouse.name),
    ),
  ]);
  for (const ids of orderedPairs) {
    const first = run.population.find((m) => m.id === ids[0])!;
    const second = run.population.find((m) => m.id === ids[1])!;
    const rng = random(`${config.seed}:birth:${run.round}:${ids.join(":")}`);
    const [min, max] = offspringRange(
      config,
      weather,
      environmentalEvent,
      run.round,
    );
    const count = min + Math.floor(rng() * (max - min + 1));
    for (let i = 0; i < count; i++) {
      const child = makeMouse(
        nextId++,
        breed(first.genome, second.genome, rng),
        run.round,
        [first.id, second.id],
        reservedNames,
      );
      // This labelled worked example illustrates the four Punnett cells once
      // each. Normal expeditions always sample each birth independently.
      if (config.tutorialEnabled && run.round === 2)
        child.genome.A = ["AA", "Aa", "Aa", "aa"][i];
      const mutated = mutateGenome(
        child.genome,
        config.loci,
        config.mutationRate ?? 0,
        random(`${config.seed}:mutation:${run.round}:${child.id}`),
      );
      newborns.push({ ...child, ...mutated });
    }
  }
  const evaluate = (mouse: Mouse): Outcome => {
    const environmentalChance = survivalProbability(
      mouse.genome,
      config,
      weather,
      environmentalEvent,
    );
    const agingChance = ageFactor(config.ageSurvivalDecay, mouse.age);
    const survivesEnvironment =
      random(`${config.seed}:environment:${run.round}:${mouse.id}`)() <
      environmentalChance;
    const survivesAge =
      random(`${config.seed}:aging:${run.round}:${mouse.id}`)() < agingChance;
    const survivesCrowding =
      random(`${config.seed}:crowding:${run.round}:${mouse.id}`)() <
      crowdingChance;
    const reason = !survivesEnvironment
      ? "environment"
      : !survivesAge
        ? "aging"
        : !survivesCrowding
          ? "crowding"
          : null;
    return {
      mouse: structuredClone(mouse),
      survived: !reason,
      reason,
      environmentalChance,
      agingChance,
      crowdingChance,
    };
  };
  const offspring = newborns.map(evaluate);
  const adults = run.population.map(evaluate);
  const population = [...offspring, ...adults]
    .filter((o) => o.survived)
    .map(({ mouse }) => {
      const age = mouse.age + 1;
      const available =
        random(`${config.seed}:available:${run.round + 1}:${mouse.id}`)() <
        ageFactor(config.ageAvailabilityDecay, age);
      return { ...mouse, age, available };
    })
    .sort((a, b) => a.age - b.age || a.name.localeCompare(b.name));
  const winningMouse =
    offspring.find((o) => o.survived && matchesTarget(o.mouse.genome, config))
      ?.mouse ?? null;
  const missing = missingAllele(population, config);
  let lostReason: string | null = null;
  if (!winningMouse) {
    if (population.length < 2)
      lostReason =
        "Fewer than two mice remain. The population can no longer reproduce.";
    else if (missing && config.mutationRate === 0)
      lostReason = `The ${missing} allele has been lost from the living population. The target is now unreachable: mutation is off and migration is outside this model.`;
    else if (run.round >= config.maxRounds)
      lostReason =
        "The expedition has reached its season limit. Compare your plans and results in the field journal, then try another strategy.";
  }
  const report: RoundReport = {
    round: run.round,
    survivalModel: "density",
    weather,
    environmentalEvent,
    pairs: orderedPairs.map((p) => ({ first: p[0], second: p[1] })),
    offspring,
    adults,
    survivorCount: population.length,
    startingSize: run.population.length,
    crowdingChance,
    winningMouse,
  };
  return {
    ...run,
    nextId,
    population,
    phase: winningMouse ? "won" : lostReason ? "lost" : "results",
    lostReason,
    reports: [...run.reports, report],
    history: [
      ...run.history,
      {
        round: run.round,
        size: population.length,
        frequencies: population.length ? frequencies(population) : null,
        newbornFrequencies: newborns.length ? frequencies(newborns) : null,
        survivingNewbornFrequencies: offspring.some((o) => o.survived)
          ? frequencies(offspring.filter((o) => o.survived).map((o) => o.mouse))
          : null,
      },
    ],
  };
}
export function nextRound(run: Run): Run {
  if (run.phase !== "results")
    throw new Error("This expedition cannot advance.");
  return { ...run, round: run.round + 1, phase: "planning" };
}
export function journal(
  run: Run,
  reflections: Record<number, string>,
  feedback = "",
): string {
  return JSON.stringify(
    {
      application: "Little Alleles",
      model:
        "Independent diploid loci; complete dominance; fictional mouse traits; configurable newborn-only symmetric two-allele mutation; no migration",
      tutorial: run.config.tutorialEnabled
        ? "Guided worked example: AA × aa gives two Aa offspring; Aa × Aa then displays AA, Aa, Aa, aa. These fixed litters illustrate possibilities, not guaranteed ratios in a random litter. Survival is certain."
        : null,
      mutation:
        "After inheritance, each active newborn allele copy independently flips between its two forms with config.mutationRate. Adults do not mutate; changes are recorded even if two flips preserve the genotype. This is an illustrative teaching rate, not a real mouse rate.",
      conditions:
        "In dual-event mode, weather and habitat events have independent seeded draws. Their survival shifts and active trait bonuses are added to baseline survival then clamped once to [0,1]; litter modifiers are added before variation and the minimum litter of one.",
      aging: "exp(-rate * max(age - 1, 0)); age 1 is first breeding season",
      density:
        "Beverton–Holt survival factor 1/(1 + (offspringPerPair/2)*N/K), using beginning-of-season population N. No hard population cap. Independent environment, aging and crowding survival draws.",
      run,
      reflections,
      feedback,
    },
    null,
    2,
  );
}
export function isSavedRun(value: unknown): value is Run {
  if (!value || typeof value !== "object") return false;
  const r = value as Run;
  try {
    return (
      r.version === 5 &&
      configErrors(r.config).length === 0 &&
      Number.isInteger(r.round) &&
      r.round >= 1 &&
      r.round <= r.config.maxRounds &&
      ["planning", "results", "won", "lost"].includes(r.phase) &&
      Number.isInteger(r.nextId) &&
      Array.isArray(r.population) &&
      r.population.every(
        (m) =>
          typeof m.id === "string" &&
          typeof m.name === "string" &&
          Number.isInteger(m.age) &&
          m.age >= 0 &&
          typeof m.available === "boolean" &&
          Array.isArray(m.mutations) &&
          GENES.every((g) =>
            [
              g + g,
              g + g.toLowerCase(),
              g.toLowerCase() + g.toLowerCase(),
            ].includes(m.genome[g]),
          ),
      ) &&
      Array.isArray(r.reports) &&
      Array.isArray(r.history) &&
      r.history.length > 0
    );
  } catch {
    return false;
  }
}

export function restoreRun(value: unknown): Run | null {
  if (!value || typeof value !== "object") return null;
  try {
    const old = structuredClone(value) as Omit<Run, "version"> & {
      version: number;
    };
    if ((value as { version?: number }).version === 1) {
      old.version = 2;
      old.config.densityEnabled = old.config.level === "wild";
      // Keep the student's population, plans and chosen settings. Past capacity
      // losses remain historical; subsequent seasons use smooth crowding.
      old.reports = old.reports.map((report, i) => ({
        ...report,
        survivalModel: "legacy-capacity",
        startingSize: old.history[i]?.size ?? report.adults.length,
        crowdingChance: 1,
        adults: report.adults.map((o) => ({ ...o, crowdingChance: 1 })),
        offspring: report.offspring.map((o) => ({ ...o, crowdingChance: 1 })),
      }));
    }
    if (old.version === 2) {
      old.version = 3;
      old.config.mutationRate = 0;
      old.config.dualEventsEnabled = false;
      const upgradeMouse = (mouse: Mouse) => ({ ...mouse, mutations: [] });
      old.population = old.population.map(upgradeMouse);
      old.reports = old.reports.map((report) => ({
        ...report,
        environmentalEvent: null,
        adults: report.adults.map((o) => ({
          ...o,
          mouse: upgradeMouse(o.mouse),
        })),
        offspring: report.offspring.map((o) => ({
          ...o,
          mouse: upgradeMouse(o.mouse),
        })),
        winningMouse: report.winningMouse
          ? upgradeMouse(report.winningMouse)
          : null,
      }));
    }
    if (old.version === 3) {
      old.version = 4;
      // Existing expeditions keep their probability-based rules and progress.
      old.config.tutorialEnabled = false;
    }
    if (old.version === 4) {
      old.version = 5;
      old.config.conditionPool = "classic";
    }
    return isSavedRun(old) ? old : null;
  } catch {
    return null;
  }
}
