import { test } from "node:test";
import assert from "node:assert/strict";
import {
  GENES,
  conditionPools,
  describeCondition,
  ageFactor,
  alleleStatuses,
  breed,
  configErrors,
  createRun,
  crowdingProbability,
  crossDistribution,
  environmentalEventFor,
  frequencies,
  matchesTarget,
  matchesGeneFilter,
  mutateGenome,
  nextRound,
  preset as levelPreset,
  offspringRange,
  random,
  resolveRound,
  restoreRun,
  isSavedRun,
  survivalProbability,
  targetProbability,
  validatePairs,
  weatherFor,
  WEATHERS,
  ENVIRONMENT_EVENTS,
  NAMES,
  tutorialParents,
  journal,
} from "../src/game/engine.ts";
import type { Config, Genome, LevelId } from "../src/game/engine.ts";
import { selectionExample } from "../src/game/selection.ts";
import { offspringPreview, previewSummary } from "../src/game/preview.ts";

// Existing stochastic-model tests use free play. Test the actual guided preset
// separately so fixed teaching outcomes cannot mask inheritance regressions.
function preset(level: LevelId, seed?: string): Config {
  const config = levelPreset(level, seed);
  return level === "basics"
    ? {
        ...config,
        tutorialEnabled: false,
        startingPopulation: 8,
        offspringPerPair: 3,
        maxRounds: 8,
        breederLimit: 8,
      }
    : config;
}

const het: Genome = { A: "Aa", B: "Bb", C: "Cc", D: "Dd", E: "Ee" };
const upper: Genome = { A: "AA", B: "BB", C: "CC", D: "DD", E: "EE" };
const lower: Genome = { A: "aa", B: "bb", C: "cc", D: "dd", E: "ee" };

test("guided level reaches a surviving target in exactly two fixed seasons across seeds", () => {
  for (let seed = 0; seed < 25; seed++) {
    let run = createRun(levelPreset("basics", `tutorial-${seed}`));
    assert.deepEqual(
      run.population.map((m) => m.genome.A),
      ["AA", "aa"],
    );
    assert.equal(run.phase, "planning"); // A target founder is not a win.
    const [first, second] = tutorialParents(run);
    run = resolveRound(run, [{ first: second, second: first }]);
    assert.equal(run.phase, "results");
    assert.deepEqual(
      run.reports[0].offspring.map((o) => o.mouse.genome.A),
      ["Aa", "Aa"],
    );
    assert.ok(run.reports[0].offspring.every((o) => o.survived));
    run = nextRound(restoreRun(JSON.parse(JSON.stringify(run)))!);
    assert.ok(validatePairs(run, [{ first, second }])); // Follow offspring, not founders.
    const [a, b] = tutorialParents(run);
    assert.deepEqual(
      offspringRange(run.config, weatherFor(run.config, 2), null, 2),
      [4, 4],
    );
    run = resolveRound(run, [{ first: a, second: b }]);
    assert.equal(run.phase, "won");
    assert.equal(run.round, 2);
    assert.deepEqual(
      run.reports[1].offspring.map((o) => o.mouse.genome.A),
      ["AA", "Aa", "Aa", "aa"],
    );
    assert.ok(run.population.every((m) => m.available));
    assert.match(
      JSON.parse(journal(run, {}, "Useful tutorial")).tutorial,
      /fixed litters/,
    );
    assert.equal(
      JSON.parse(journal(run, {}, "Useful tutorial")).feedback,
      "Useful tutorial",
    );
  }
  assert.ok(
    configErrors({ ...levelPreset("basics"), mutationRate: 0.01 }).length,
  );
});

test("version 3 expeditions retain their free-play rules and progress", () => {
  const run = resolveRound(createRun(preset("basics")), [
    { first: "mouse-0", second: "mouse-1" },
  ]);
  const old = JSON.parse(JSON.stringify(run));
  old.version = 3;
  delete old.config.tutorialEnabled;
  const restored = restoreRun(old)!;
  assert.equal(restored.version, 5);
  assert.equal(restored.config.tutorialEnabled, false);
  assert.equal(restored.population.length, run.population.length);
  assert.equal(restored.reports.length, 1);
  assert.equal(restored.phase, run.phase);
});

test("graphical preview accounts for every genotype and the target chance including mutation", () => {
  for (const level of ["basics", "wild", "mutation"] as const) {
    const config = preset(level);
    const all = offspringPreview(het, het, config);
    assert.equal(all.length, 3 ** config.loci);
    assert.ok(
      Math.abs(all.reduce((sum, o) => sum + o.probability, 0) - 1) < 1e-12,
    );
    assert.ok(
      Math.abs(
        all.filter((o) => o.target).reduce((sum, o) => sum + o.probability, 0) -
          targetProbability(het, het, config),
      ) < 1e-12,
    );
    const summary = previewSummary(het, het, config);
    assert.ok(summary.shown.some((o) => o.target));
    assert.ok(
      Math.abs(
        summary.other +
          summary.shown.reduce((sum, o) => sum + o.probability, 0) -
          1,
      ) < 1e-12,
    );
  }
  assert.deepEqual(
    offspringPreview(upper, lower, preset("basics")).map((o) => [
      o.genome.A,
      o.probability,
    ]),
    [["Aa", 1]],
  );
});

test("known Mendelian crosses have the correct exact genotype probabilities", () => {
  assert.deepEqual(crossDistribution("Aa", "Aa"), {
    AA: 0.25,
    Aa: 0.5,
    aa: 0.25,
  });
  assert.deepEqual(crossDistribution("AA", "aa"), { Aa: 1 });
  assert.deepEqual(crossDistribution("Aa", "aa"), { Aa: 0.5, aa: 0.5 });
  assert.deepEqual(crossDistribution("aa", "aa"), { aa: 1 });
});
test("the five-locus wildcard target has probability 9/1024 for two heterozygotes", () => {
  const config = preset("wild");
  assert.equal(targetProbability(het, het, config), 9 / 1024);
  assert.equal(matchesTarget({ ...lower, A: "AA", B: "Bb" }, config), true);
  assert.equal(matchesTarget({ ...lower, A: "Aa", B: "BB" }, config), true);
  assert.equal(matchesTarget(lower, config), false);
});
test("every allele in an offspring comes from its actual parent at that locus", () => {
  const rng = random("inheritance");
  for (let i = 0; i < 1000; i++) {
    assert.deepEqual(breed(upper, lower, rng), het);
    const child = breed(het, lower, rng);
    for (const g of GENES)
      assert.ok(
        [g + g.toLowerCase(), g.toLowerCase().repeat(2)].includes(child[g]),
      );
  }
});
test("random inheritance approaches expected proportions over many independent births", () => {
  const rng = random("large-sample");
  const counts = { AA: 0, Aa: 0, aa: 0 };
  for (let i = 0; i < 20000; i++)
    counts[breed(het, het, rng).A as keyof typeof counts]++;
  assert.ok(Math.abs(counts.AA / 20000 - 0.25) < 0.02);
  assert.ok(Math.abs(counts.Aa / 20000 - 0.5) < 0.02);
  assert.ok(Math.abs(counts.aa / 20000 - 0.25) < 0.02);
});
test("age decay starts at maturity and affects survival and availability independently", () => {
  assert.equal(ageFactor(0.2, 0), 1);
  assert.equal(ageFactor(0.2, 1), 1);
  assert.equal(ageFactor(0.2, 4), Math.exp(-0.2 * 3));
  assert.equal(ageFactor(0, 100), 1);
  const a = preset("combinations");
  const b = { ...a, ageSurvivalDecay: 0.8, ageAvailabilityDecay: 0.9 };
  assert.equal(a.offspringPerPair, b.offspringPerPair);
});
test("a dominant phenotype has no universal survival advantage", () => {
  const config = preset("wild");
  const heat = WEATHERS.find((w) => w.id === "heat")!;
  const cold = WEATHERS.find((w) => w.id === "cold")!;
  assert.ok(
    survivalProbability(lower, config, heat) >
      survivalProbability(upper, config, heat),
  );
  assert.ok(
    survivalProbability(upper, config, cold) >
      survivalProbability(lower, config, cold),
  );
  assert.equal(
    survivalProbability(het, config, heat),
    survivalProbability(upper, config, heat),
  );
});
test("a target born but killed by environmental survival does not win", () => {
  let config = {
    ...preset("wild"),
    loci: 1,
    baseSurvival: 0.1,
    selectionStrength: 0,
  };
  config.target.A = "heterozygous";
  for (let i = 0; ; i++) {
    config.seed = `death-test-${i}`;
    if (weatherFor(config, 1).id === "heat") break;
  }
  const run = createRun(config);
  run.population[0].genome = upper;
  run.population[1].genome = lower;
  const result = resolveRound(run, [
    { first: run.population[0].id, second: run.population[1].id },
  ]);
  assert.ok(
    result.reports[0].offspring.every((o) => o.mouse.genome.A === "Aa"),
  );
  assert.ok(result.reports[0].offspring.every((o) => !o.survived));
  assert.equal(result.phase, "lost");
  assert.equal(result.reports[0].winningMouse, null);
  assert.equal(result.history.at(-1)!.frequencies, null);
});

test("the combinations level requires an intermediate and then permits the target", () => {
  const run = createRun(preset("combinations"));
  for (let i = 0; i < run.population.length; i++)
    for (let j = i + 1; j < run.population.length; j++) {
      assert.equal(
        targetProbability(
          run.population[i].genome,
          run.population[j].genome,
          run.config,
        ),
        0,
      );
    }
  const result = resolveRound(run, [{ first: "mouse-0", second: "mouse-1" }]);
  assert.equal(result.phase, "results");
  const children = result.population.filter((m) => m.parents !== null);
  assert.ok(
    children.every(
      (m) => m.genome.A === "Aa" && m.genome.B === "Bb" && m.genome.C === "Cc",
    ),
  );
  assert.equal(
    targetProbability(children[0].genome, children[1].genome, run.config),
    9 / 64,
  );
});

test("resting adults stay alive and can become available in a later season", () => {
  const run = createRun(preset("basics"));
  run.population.forEach((m) => {
    m.available = false;
  });
  const result = resolveRound(run, []);
  assert.equal(result.population.length, 8);
  assert.equal(result.reports[0].offspring.length, 0);
  assert.ok(nextRound(result).population.every((m) => m.available));
});
test("parents can return, offspring mature, and the previous run is not mutated", () => {
  const run = createRun({ ...preset("basics"), capacity: 80 });
  const before = JSON.stringify(run);
  const result = resolveRound(run, [{ first: "mouse-0", second: "mouse-1" }]);
  assert.equal(JSON.stringify(run), before);
  assert.equal(result.phase, "results");
  assert.equal(result.population.filter((m) => m.parents === null).length, 8);
  assert.ok(
    result.population
      .filter((m) => m.parents === null)
      .every((m) => m.age === 2),
  );
  assert.ok(
    result.population
      .filter((m) => m.parents !== null)
      .every((m) => m.age === 1),
  );
  assert.ok(result.population.every((m) => m.available));
  assert.equal(nextRound(result).round, 2);
});
test("the same seed and actions reproduce the full run, and pair order is irrelevant", () => {
  const config = preset("wild", "replay");
  const pairs = [
    { first: "mouse-0", second: "mouse-1" },
    { first: "mouse-2", second: "mouse-3" },
  ];
  assert.deepEqual(
    resolveRound(createRun(config), pairs),
    resolveRound(
      createRun(config),
      [...pairs].reverse().map((p) => ({ first: p.second, second: p.first })),
    ),
  );
  const onePair = resolveRound(createRun(config), pairs.slice(0, 1));
  const twoPairs = resolveRound(createRun(config), pairs);
  assert.deepEqual(
    weatherFor(onePair.config, 2),
    weatherFor(twoPairs.config, 2),
  );
});
test("pair rules reject reuse, self-pairing, unavailable mice, and over-budget plans", () => {
  const run = createRun(preset("basics"));
  assert.ok(validatePairs(run, [{ first: "mouse-0", second: "mouse-0" }]));
  assert.ok(
    validatePairs(run, [
      { first: "mouse-0", second: "mouse-1" },
      { first: "mouse-1", second: "mouse-2" },
    ]),
  );
  run.population[0].available = false;
  assert.ok(validatePairs(run, [{ first: "mouse-0", second: "mouse-1" }]));
  run.config.breederLimit = 2;
  assert.ok(
    validatePairs(run, [
      { first: "mouse-2", second: "mouse-3" },
      { first: "mouse-4", second: "mouse-5" },
    ]),
  );
});
test("crowding lowers survival continuously and resources are not a hard cap", () => {
  const config = {
    ...preset("basics"),
    densityEnabled: true,
    capacity: 8,
    offspringPerPair: 2,
  };
  assert.ok(crowdingProbability(config, 4) > crowdingProbability(config, 8));
  assert.ok(crowdingProbability(config, 8) > crowdingProbability(config, 20));
  assert.equal(
    crowdingProbability({ ...config, densityEnabled: false }, 100),
    1,
  );
  let overshoots = 0,
    undershoots = 0,
    losses = 0;
  for (let seed = 0; seed < 100; seed++) {
    const run = createRun({ ...config, seed: `crowding-${seed}` });
    const result = resolveRound(run, [
      { first: "mouse-0", second: "mouse-1" },
      { first: "mouse-2", second: "mouse-3" },
      { first: "mouse-4", second: "mouse-5" },
      { first: "mouse-6", second: "mouse-7" },
    ]);
    const outcomes = [
      ...result.reports[0].adults,
      ...result.reports[0].offspring,
    ];
    assert.equal(outcomes.length, 16);
    assert.equal(
      outcomes.filter((o) => o.survived).length,
      result.population.length,
    );
    assert.ok(
      outcomes.every((o) => o.reason === null || o.reason === "crowding"),
    );
    assert.equal(result.reports[0].crowdingChance, 0.5);
    assert.ok(isSavedRun(result), "above-K populations must save successfully");
    if (result.population.length > config.capacity) overshoots++;
    if (result.population.length < config.capacity) undershoots++;
    losses += outcomes.filter((o) => o.reason === "crowding").length;
  }
  assert.ok(overshoots > 20 && undershoots > 20);
  assert.ok(losses > 650 && losses < 950);
});

test("stable full breeding gives an expected sigmoid approaching habitat support", () => {
  const config = {
    ...preset("basics"),
    densityEnabled: true,
    capacity: 80,
    offspringPerPair: 2,
  };
  const sizes = [4];
  for (let season = 0; season < 12; season++) {
    const n = sizes.at(-1)!;
    sizes.push(n * 2 * crowdingProbability(config, n));
  }
  const increases = sizes.slice(1).map((n, i) => n - sizes[i]);
  assert.ok(increases[2] > increases[0], "growth initially accelerates");
  assert.ok(increases[10] < increases[5], "growth slows near K");
  assert.ok(sizes.at(-1)! > 79 && sizes.at(-1)! < 80);
  const aboveK = 120;
  assert.ok(aboveK * 2 * crowdingProbability(config, aboveK) < aboveK);
});

test("target newborns must also survive crowding to count as a win", () => {
  let observedFailure = false;
  for (let seed = 0; seed < 100 && !observedFailure; seed++) {
    const config = {
      ...preset("basics", `crowding-target-${seed}`),
      densityEnabled: true,
      capacity: 8,
      offspringPerPair: 1,
    };
    config.target.A = "heterozygous";
    const run = createRun(config);
    run.population[0].genome = upper;
    run.population[1].genome = lower;
    const result = resolveRound(run, [{ first: "mouse-0", second: "mouse-1" }]);
    const child = result.reports[0].offspring[0];
    assert.equal(child.mouse.genome.A, "Aa");
    if (!child.survived) {
      assert.equal(child.reason, "crowding");
      assert.equal(result.reports[0].winningMouse, null);
      assert.notEqual(result.phase, "won");
      observedFailure = true;
    }
  }
  assert.ok(observedFailure);
});

test("old saved expeditions migrate without losing population or history", () => {
  const run = resolveRound(createRun(preset("basics")), [
    { first: "mouse-0", second: "mouse-1" },
  ]);
  const legacy = JSON.parse(JSON.stringify(run));
  legacy.version = 1;
  delete legacy.config.densityEnabled;
  for (const report of legacy.reports) {
    delete report.crowdingChance;
    delete report.startingSize;
    for (const outcome of [...report.adults, ...report.offspring])
      delete outcome.crowdingChance;
  }
  const restored = restoreRun(legacy)!;
  assert.equal(restored.version, 5);
  assert.deepEqual(restored.population, run.population);
  assert.deepEqual(restored.history, run.history);
  assert.equal(restored.reports[0].crowdingChance, 1);
  assert.equal(restored.reports[0].survivalModel, "legacy-capacity");
  assert.equal(restored.config.densityEnabled, false);
  assert.equal(restored.config.mutationRate, 0);
  assert.equal(restored.config.dualEventsEnabled, false);
  assert.deepEqual(restoreRun(restored), restored);
  assert.equal(restoreRun({ version: 1, config: {} }), null);
});
test("allele frequencies count copies rather than dominant phenotypes", () => {
  const run = createRun(preset("basics"));
  const mice = run.population.slice(0, 3);
  mice[0].genome = upper;
  mice[1].genome = het;
  mice[2].genome = lower;
  for (const g of GENES) assert.equal(frequencies(mice)[g], 0.5);
});
test("invalid settings are rejected before a run starts", () => {
  assert.ok(
    configErrors({ ...preset("basics"), ageSurvivalDecay: -0.1 }).length,
  );
  assert.equal(
    configErrors({ ...preset("basics"), capacity: 8, startingPopulation: 12 })
      .length,
    0,
  );
  assert.ok(configErrors({ ...preset("basics"), capacity: 0 }).length);
  const anyTarget = {
    ...preset("basics"),
    target: { A: "any", B: "any", C: "any", D: "any", E: "any" },
  } as Config;
  assert.ok(configErrors(anyTarget).length);
  assert.throws(() => createRun({ ...preset("basics"), seed: "" }));
});

test("mutation-aware probabilities match a known two-copy mutation model", () => {
  const distribution = crossDistribution("AA", "AA", 0.01);
  assert.ok(Math.abs(distribution.AA - 0.9801) < 1e-12);
  assert.ok(Math.abs(distribution.Aa - 0.0198) < 1e-12);
  assert.ok(Math.abs(distribution.aa - 0.0001) < 1e-12);
  for (const first of ["AA", "Aa", "aa"])
    for (const second of ["AA", "Aa", "aa"]) {
      assert.ok(
        Math.abs(
          Object.values(crossDistribution(first, second, 0.03)).reduce(
            (sum, p) => sum + p,
            0,
          ) - 1,
        ) < 1e-12,
      );
    }
  const config = { ...preset("mutation"), loci: 1 };
  config.target.A = "recessive";
  assert.ok(Math.abs(targetProbability(upper, upper, config) - 0.0001) < 1e-12);
  assert.equal(
    targetProbability(upper, upper, { ...config, mutationRate: 0 }),
    0,
  );
});

test("mutation records active-locus changes without changing the inherited genome", () => {
  const before = structuredClone(het);
  const result = mutateGenome(het, 1, 1, () => 0);
  assert.deepEqual(het, before);
  assert.deepEqual(
    result.genome,
    het,
    "two allele flips can preserve a heterozygous genotype",
  );
  assert.deepEqual(result.mutations, [
    { gene: "A", from: "Aa", to: "Aa", changedCopies: 2 },
  ]);
  assert.deepEqual(mutateGenome(upper, 2, 1, () => 0).genome, {
    ...upper,
    A: "aa",
    B: "bb",
  });
  assert.deepEqual(
    mutateGenome(upper, 5, 0, () => {
      throw new Error("zero mutation should not draw RNG");
    }),
    { genome: upper, mutations: [] },
  );
});

test("sampled mutation outcomes approach the displayed post-mutation probabilities", () => {
  const rng = random("mutation-sampling");
  const counts: Record<string, number> = { AA: 0, Aa: 0, aa: 0 };
  for (let i = 0; i < 50000; i++)
    counts[mutateGenome(upper, 1, 0.05, rng).genome.A]++;
  const expected = crossDistribution("AA", "AA", 0.05);
  for (const genotype of Object.keys(counts))
    assert.ok(Math.abs(counts[genotype] / 50000 - expected[genotype]) < 0.005);
});

test("only newborns mutate and a missing target allele can reappear", () => {
  let observedMutant = false;
  for (let seed = 0; seed < 100 && !observedMutant; seed++) {
    const config = {
      ...preset("mutation", `mutation-rescue-${seed}`),
      loci: 1,
      mutationRate: 0.05,
      densityEnabled: false,
      environmentEnabled: false,
      baseSurvival: 1,
      ageSurvivalDecay: 0,
      ageAvailabilityDecay: 0,
    };
    config.target.A = "heterozygous";
    const run = createRun(config);
    run.population.forEach((m) => {
      m.genome = structuredClone(upper);
    });
    const result = resolveRound(run, [{ first: "mouse-0", second: "mouse-1" }]);
    assert.ok(
      result.reports[0].adults.every(
        (o) => o.mouse.genome.A === "AA" && o.mouse.mutations.length === 0,
      ),
    );
    assert.ok(
      result.reports[0].offspring.every((o) => o.mouse.genome.B === "BB"),
      "inactive genes do not mutate",
    );
    if (result.reports[0].offspring.some((o) => o.mouse.genome.A === "Aa")) {
      assert.equal(result.phase, "won");
      assert.equal(result.reports[0].winningMouse!.mutations[0].from, "AA");
      observedMutant = true;
    } else
      assert.equal(
        result.phase,
        "results",
        "missing allele does not end a mutation-enabled run",
      );
    assert.ok(isSavedRun(result));
  }
  assert.ok(observedMutant);
  const noMutation = { ...preset("basics"), mutationRate: 0 };
  noMutation.target.A = "heterozygous";
  const blocked = createRun(noMutation);
  blocked.population.forEach((m) => {
    m.genome.A = "AA";
  });
  assert.equal(
    resolveRound(blocked, [{ first: "mouse-0", second: "mouse-1" }]).phase,
    "lost",
  );
});

test("rare and lost allele reminders count resting carriers in the entire population", () => {
  const run = createRun(preset("wild"));
  run.population.forEach((m) => {
    m.genome.C = "CC";
  });
  run.population[7].genome.C = "Cc";
  run.population[7].available = false;
  const c = alleleStatuses(run).find((s) => s.allele === "c")!;
  assert.equal(c.frequency, 1 / 16);
  assert.equal(c.copies, 1);
  assert.equal(c.carriers, 1);
  assert.equal(c.availableCarriers, 0);
  assert.equal(c.status, "rare");
  assert.equal(c.neededForTarget, true);
  run.population[7].genome.C = "CC";
  assert.equal(
    alleleStatuses(run).find((s) => s.allele === "c")!.status,
    "lost",
  );
  run.population = [];
  assert.deepEqual(alleleStatuses(run), []);
});

test("population gene filters distinguish carrying an allele from an exact genotype", () => {
  const mouse = createRun(preset("wild")).population[0];
  mouse.genome.C = "Cc";
  assert.equal(matchesGeneFilter(mouse, "C", "lowerCarrier"), true);
  assert.equal(matchesGeneFilter(mouse, "C", "dominant"), true);
  assert.equal(matchesGeneFilter(mouse, "C", "heterozygous"), true);
  assert.equal(matchesGeneFilter(mouse, "C", "recessive"), false);
  assert.equal(matchesGeneFilter(mouse, "C", "homoDominant"), false);
  mouse.genome.C = "cc";
  assert.equal(matchesGeneFilter(mouse, "C", "recessive"), true);
  assert.equal(matchesGeneFilter(mouse, "C", "dominant"), false);
  assert.equal(matchesGeneFilter(mouse, "all", "homoDominant"), true);
});

test("dual-event seasons have one weather and one habitat event with reproducible independent draws", () => {
  for (let seed = 0; seed < 50; seed++) {
    const config = preset("ecosystem", `dual-${seed}`);
    const weather = weatherFor(config, 2);
    const event = environmentalEventFor(config, 2)!;
    assert.ok(
      conditionPools(config).weather.some(
        (w) => w.id === weather.id && w.kind === "weather",
      ),
    );
    assert.ok(ENVIRONMENT_EVENTS.some((e) => e.id === event.id));
    assert.deepEqual(
      weatherFor({ ...config, mutationRate: 0, startingPopulation: 20 }, 2),
      weather,
    );
    assert.deepEqual(
      environmentalEventFor(
        { ...config, mutationRate: 0, startingPopulation: 20 },
        2,
      ),
      event,
    );
  }
  const run = createRun(preset("ecosystem"));
  const one = resolveRound(run, [{ first: "mouse-0", second: "mouse-1" }]);
  const two = resolveRound(run, [
    { first: "mouse-0", second: "mouse-1" },
    { first: "mouse-2", second: "mouse-3" },
  ]);
  assert.deepEqual(one.reports[0].weather, two.reports[0].weather);
  assert.deepEqual(
    one.reports[0].environmentalEvent,
    two.reports[0].environmentalEvent,
  );
  assert.equal(environmentalEventFor(preset("wild"), 1), null);
  assert.equal(
    environmentalEventFor(
      { ...preset("ecosystem"), environmentEnabled: false },
      1,
    ),
    null,
  );
  assert.equal(
    weatherFor({ ...preset("ecosystem"), environmentEnabled: false }, 1).id,
    "nursery",
  );
});

test("two condition effects combine once in survival and in the displayed litter range", () => {
  const config = preset("ecosystem");
  const cold = WEATHERS.find((w) => w.id === "cold")!;
  const shortage = ENVIRONMENT_EVENTS.find((e) => e.id === "shortage")!;
  const predators = ENVIRONMENT_EVENTS.find((e) => e.id === "predators")!;
  assert.ok(
    Math.abs(survivalProbability(upper, config, cold, shortage) - 0.68) < 1e-12,
  );
  assert.ok(
    survivalProbability(upper, config, cold, predators) >
      survivalProbability({ ...upper, D: "dd" }, config, cold, predators),
  );
  assert.deepEqual(offspringRange(config, cold, shortage), [1, 2]);
  const veryGood = { ...cold, id: "mild", survivalShift: 0.5 };
  assert.equal(
    survivalProbability(upper, config, veryGood, shortage),
    1,
    "clamp only after combining all shifts",
  );
});

test("version-2 saves migrate without introducing mutation or extra events", () => {
  const run = createRun(preset("combinations"));
  const old = JSON.parse(JSON.stringify(run));
  old.version = 2;
  delete old.config.mutationRate;
  delete old.config.dualEventsEnabled;
  old.population.forEach((m: { mutations?: unknown }) => {
    delete m.mutations;
  });
  const restored = restoreRun(old)!;
  assert.equal(restored.version, 5);
  assert.deepEqual(restored.population, run.population);
  assert.equal(restored.config.mutationRate, 0);
  assert.equal(restored.config.dualEventsEnabled, false);
  assert.equal(restored.config.densityEnabled, old.config.densityEnabled);
  assert.deepEqual(restoreRun(restored), restored);
  assert.ok(NAMES.length >= 80);
  assert.equal(new Set(NAMES).size, NAMES.length);
  assert.ok(configErrors({ ...preset("mutation"), mutationRate: -0.1 }).length);
  assert.ok(configErrors({ ...preset("mutation"), mutationRate: 0.06 }).length);
});

test("new names remain distinct from creatures retained in older saves", () => {
  const run = createRun(preset("basics"));
  run.population[0].name = "Biscuit";
  run.nextId = 24;
  const result = resolveRound(run, [{ first: "mouse-0", second: "mouse-1" }]);
  const newbornNames = result.reports[0].offspring.map((o) => o.mouse.name);
  assert.equal(newbornNames[0], "Biscuit 2");
  assert.equal(
    new Set(result.population.map((m) => m.name)).size,
    result.population.length,
  );
});

test("expanded condition pools keep weather and habitat draws distinct and reachable", () => {
  const wild = preset("wild");
  const dual = preset("ecosystem");
  assert.equal(conditionPools(wild).weather.length, 18);
  assert.equal(conditionPools(dual).weather.length, 8);
  assert.equal(conditionPools(dual).habitat.length, 8);
  assert.ok(conditionPools(dual).weather.every((w) => w.kind === "weather"));
  assert.ok(conditionPools(dual).habitat.every((w) => w.kind === "habitat"));
  assert.equal(
    new Set([...WEATHERS, ...ENVIRONMENT_EVENTS].map((w) => w.id)).size,
    18,
  );
  const weatherSeen = new Set<string>(),
    habitatSeen = new Set<string>();
  for (let seed = 0; seed < 500; seed++) {
    const config = { ...dual, seed: `expanded-${seed}` };
    weatherSeen.add(weatherFor(config, 1).id);
    habitatSeen.add(environmentalEventFor(config, 1)!.id);
  }
  assert.equal(weatherSeen.size, 8);
  assert.equal(habitatSeen.size, 8);
  assert.equal(
    conditionPools({ ...dual, conditionPool: "classic" }).weather.length,
    4,
  );
  assert.equal(
    conditionPools({ ...dual, conditionPool: "classic" }).habitat.length,
    4,
  );
});

test("new condition advantages use active genes and combine once with selection strength", () => {
  const config = preset("ecosystem");
  const wind = WEATHERS.find((w) => w.id === "wind")!;
  const tangle = ENVIRONMENT_EVENTS.find((w) => w.id === "tangle")!;
  const soil = ENVIRONMENT_EVENTS.find((w) => w.id === "darksoil")!;
  const close = (actual: number, expected: number) =>
    assert.ok(Math.abs(actual - expected) < 1e-12, `${actual} ≠ ${expected}`);
  close(survivalProbability(lower, config, wind), 0.78);
  close(survivalProbability(upper, config, wind), 0.6);
  close(survivalProbability(lower, { ...config, loci: 1 }, wind), 0.6);
  close(survivalProbability(lower, config, wind, tangle), 0.78);
  close(
    survivalProbability(
      lower,
      { ...config, selectionStrength: 1.5 },
      wind,
      tangle,
    ),
    0.93,
  );
  close(survivalProbability(upper, config, WEATHERS[0], soil), 0.86);
  close(survivalProbability(lower, config, WEATHERS[0], soil), 0.74);
  close(
    survivalProbability(upper, { ...config, loci: 4 }, WEATHERS[0], soil),
    0.74,
  );
  assert.doesNotMatch(
    describeCondition(wind, { ...config, loci: 1 }).favors,
    /Pointed ears/,
  );
  assert.match(
    describeCondition(wind, { ...config, selectionStrength: 0 }).favors,
    /No active trait advantage/,
  );
  assert.match(
    describeCondition(wind, config).favors,
    /Pointed ears \(bb\): \+18/,
  );
});

test("selection worked example isolates fur, uses expected counts and handles extinction", () => {
  const config = preset("wild");
  const heat = selectionExample(
    config,
    WEATHERS.find((w) => w.id === "heat")!,
  );
  assert.ok(Math.abs(heat.amberChance - 0.48) < 1e-12);
  assert.ok(Math.abs(heat.silverChance - 0.76) < 1e-12);
  assert.ok(Math.abs(heat.amberSurvivors - 4.8) < 1e-12);
  assert.ok(Math.abs(heat.lowerFrequency! - 7.6 / 12.4) < 1e-12);
  for (const gene of GENES.slice(1))
    assert.equal(heat.amber[gene], heat.silver[gene]);
  const cold = selectionExample(
    config,
    WEATHERS.find((w) => w.id === "cold")!,
  );
  assert.ok(cold.amberChance > cold.silverChance);
  assert.ok(cold.lowerFrequency! < 0.5);
  const shortage = selectionExample(
    config,
    WEATHERS.find((w) => w.id === "competition")!,
  );
  assert.equal(shortage.lowerFrequency, 0.5);
  const extinction = selectionExample(
    { ...config, baseSurvival: 0.1, selectionStrength: 0 },
    WEATHERS.find((w) => w.id === "heat")!,
  );
  assert.equal(extinction.lowerFrequency, null);
});

test("version 4 saves keep classic draws and preserve their population and historical reports", () => {
  const config = { ...preset("wild"), conditionPool: "classic" as const };
  const result = resolveRound(createRun(config), [
    { first: "mouse-0", second: "mouse-1" },
  ]);
  const old = JSON.parse(JSON.stringify(result));
  old.version = 4;
  delete old.config.conditionPool;
  const restored = restoreRun(old)!;
  assert.equal(restored.version, 5);
  assert.equal(restored.config.conditionPool, "classic");
  assert.deepEqual(restored.population, old.population);
  assert.deepEqual(restored.reports, old.reports);
  assert.deepEqual(restored.history, old.history);
  assert.equal(
    weatherFor({ ...restored.config, seed: "meadow-42" }, 1).id,
    "bloom",
  );
  assert.equal(
    configErrors({
      ...config,
      conditionPool: "invalid" as Config["conditionPool"],
    }).length,
    1,
  );
});
